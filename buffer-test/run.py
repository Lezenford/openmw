"""Compares usual vertex buffer updates with uploading small buffers as a whole. Python 3.8+, no packages needed.

run.py --engine <openmw executable> --config <user config directory of the game> [--series main|limits|smoke]
       [--size 1280x720] [--rounds 2] [--out results] [--data <Data Files>]

The config directory is the one with the openmw.cfg that lists data= and content=. It is only read: every run gets its
own copy of the settings in the output directory. Every run starts in Balmora, turns the camera and takes about a minute.
"""
import argparse, os, platform, re, shutil, statistics, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HINTS = {'lists': 'NO_PREFERENCE', 'vbo': 'VBO', 'vao': 'VAO'}
K = 1024
SERIES = {
    'smoke': [('lists', 0), ('vbo', 1024 * K)],
    'main': [(mode, limit) for mode in HINTS for limit in (0, 1024 * K)],
    'limits': [('vbo', limit) for limit in (0, 64 * K, 256 * K, 512 * K, 1024 * K, 2048 * K, 4096 * K)],
}
WARMUP, MEASURE, LOAD_TIMEOUT = 15, 25, 300


def set_video(text, values):
    if not re.search(r'(?m)^\[Video\]', text):
        text += '\n[Video]\n'
    for key, value in values.items():
        text = re.sub(rf'(?m)^{key} = .*\n?', '', text)
        text = re.sub(r'(?m)^\[Video\][^\n]*', lambda m: f'{m[0]}\n{key} = {value}', text, count=1)
    return text


def read(path):
    return path.read_text(encoding='utf-8', errors='replace') if path.exists() else ''


def without_popups(cfg, home):
    """Zerkish Hotkeys Improved opens a window in a new game and blocks the camera, so the copy goes without it"""
    folders = [Path(m) for m in re.findall(r'(?m)^data\s*=\s*"?([^"\r\n]+)', cfg)]
    for name in re.findall(r'(?mi)^content\s*=\s*([^\r\n]+\.omwscripts)\s*$', cfg):
        for folder in folders:
            lines = read(folder / name).splitlines()
            kept = [line for line in lines if 'zerkishhotkeysimproved' not in line.lower()]
            if len(kept) == len(lines):
                continue
            (home / 'mod').mkdir(exist_ok=True)
            (home / 'mod' / f'test-{name}').write_text('\n'.join(kept) + '\n', encoding='utf-8')
            cfg = cfg.replace(f'content={name}', f'content=test-{name}')
    return cfg + (f'\ndata="{(home / "mod").as_posix()}"\n' if (home / 'mod').exists() else '')


def run(args, name, mode, limit):
    home = args.out / name
    shutil.rmtree(home, ignore_errors=True)
    config, data = home / 'config', home / 'data'
    config.mkdir(parents=True)
    data.mkdir()
    for file in ('input_v3.xml', 'global_storage.bin', 'player_storage.bin', 'shaders.yaml'):
        if (args.config / file).exists():
            shutil.copy(args.config / file, config)
    if (args.config / 'navmesh.db').exists():
        shutil.copy(args.config / 'navmesh.db', data)
    # The game writes the file in UTF-8, unknown bytes must survive the copy
    cfg = (args.config / 'openmw.cfg').read_bytes().decode('utf-8', 'surrogateescape')
    cfg = re.sub(r'(?m)^(user-data|config|replace)\s*=.*$', '', cfg)
    if args.data:
        cfg = re.sub(r'(?m)^data\s*=.*$', '', cfg) + f'\ndata="{args.data.as_posix()}"\n'
    cfg = without_popups(cfg, home)
    cfg += f'\nuser-data="{data.as_posix()}"\ndata="{(HERE / "turnmod").as_posix()}"\ncontent=turn.omwscripts\n'
    (config / 'openmw.cfg').write_bytes(cfg.encode('utf-8', 'surrogateescape'))
    video = {'vsync mode': 0, 'framerate limit': 0}
    if args.size:
        x, y = args.size.split('x')
        video.update({'resolution x': x, 'resolution y': y, 'window mode': 2})
    (config / 'settings.cfg').write_text(set_video(read(args.config / 'settings.cfg'), video), encoding='utf-8')

    env = dict(os.environ, OPENMW_DISABLE_CRASH_CATCHER='1', OPENMW_BUFFER_LIMIT=str(limit),
               OSG_VERTEX_BUFFER_HINT=HINTS[mode], OPENMW_OSG_STATS_FILE=str(home / 'stats.txt'),
               OPENMW_OSG_STATS_LIST='frame_rate')
    log = config / 'openmw.log'
    with open(home / 'output.txt', 'w') as output:
        game = subprocess.Popen([str(args.engine), '--replace', 'config', '--config', str(config), '--skip-menu',
                                 '--start', 'Balmora'], env=env, cwd=args.engine.parent, stdout=output,
                                stderr=subprocess.STDOUT)
        try:
            started = time.time()
            while 'TURN yaw' not in read(log):
                if game.poll() is not None:
                    return f'FAILED: the game closed itself, code {game.returncode}, see {home}'
                if time.time() - started > LOAD_TIMEOUT:
                    return f'FAILED: the game has not loaded in {LOAD_TIMEOUT} s, see {home}'
                time.sleep(1)
            for _ in range(WARMUP + MEASURE):
                time.sleep(1)
                if game.poll() is not None:
                    return f'FAILED: the game closed itself, code {game.returncode}, see {home}'
        finally:
            if game.poll() is None:
                game.kill()
            game.wait()

    text = read(log)
    found = re.search(r'Buffer test: limit (\d+), vertex buffer hint (\d)', text)
    expected = (str(limit), str(list(HINTS).index(mode)))
    if not found or found.groups() != expected:
        return f'FAILED: the engine has not applied the settings: {found and found.groups()}, expected {expected}'
    if args.gpu is None:
        args.gpu = [line.split('] ', 1)[-1] for line in text.splitlines() if re.search(r'OpenGL (Vendor|Renderer|Version)', line)]
    durations = [float(x) * 1000 for x in re.findall(r'Frame duration\t([\d.e+-]+)', read(home / 'stats.txt'))]
    total, frames = 0, []
    while durations and total < (MEASURE - 5) * 1000:
        frames.append(durations.pop())
        total += frames[-1]
    if len(frames) < 50:
        return f'FAILED: only {len(frames)} frames, see {home}'
    frames.sort()
    return dict(fps=len(frames) * 1000 / total, median=statistics.median(frames), p95=frames[int(len(frames) * .95)],
                p99=frames[int(len(frames) * .99)])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--series', choices=SERIES, default='main')
    parser.add_argument('--size', help='window size, for example 1280x720; by default as in the game settings')
    parser.add_argument('--rounds', type=int, default=2)
    parser.add_argument('--data', type=Path, help='game files, if they are not where openmw.cfg says')
    parser.add_argument('--out', type=Path, default=Path('results'))
    args = parser.parse_args()
    args.engine, args.config, args.out, args.gpu = args.engine.resolve(), args.config.resolve(), args.out.resolve(), None
    if not args.engine.is_file():
        sys.exit(f'No engine: {args.engine}')
    if args.data:
        args.data = args.data.resolve()
        if not args.data.is_dir():
            sys.exit(f'No game files: {args.data}')
    if 'content=' not in read(args.config / 'openmw.cfg'):
        sys.exit(f'No openmw.cfg with content= in {args.config}')
    if args.out == args.config or args.config in args.out.parents:
        sys.exit('The output directory must be outside of the game settings')
    args.out = args.out / f'{args.series}-{args.size or "native"}'
    args.out.mkdir(parents=True, exist_ok=True)

    results = {}
    for number in range(args.rounds):
        # Every other round goes backwards, so that heating up does not favour one side
        variants = SERIES[args.series] if number % 2 == 0 else SERIES[args.series][::-1]
        for mode, limit in variants:
            name = f'{mode}-{limit // K}k-{number + 1}'
            result = run(args, name, mode, limit)
            results.setdefault((mode, limit), []).append(result)
            print(name, result if isinstance(result, str) else '  '.join(f'{k}={v:.1f}' for k, v in result.items()), flush=True)

    lines = [f'{platform.system()} {platform.release()} {platform.version()}', *(args.gpu or []), f'Size: {args.size or "native"}', '',
             '| Mode | Limit | FPS in every round | Median, ms | p95, ms | p99, ms |', '|---|---|---|---|---|---|']
    for (mode, limit), rounds in results.items():
        good = [r for r in rounds if not isinstance(r, str)]
        mean = lambda key: f'{statistics.mean(r[key] for r in good):.1f}' if good else '-'
        lines.append(f'| {mode} | {f"{limit // K} KiB" if limit else "off"} | '
                     f'{" / ".join("failed" if isinstance(r, str) else format(r["fps"], ".1f") for r in rounds)} | '
                     f'{mean("median")} | {mean("p95")} | {mean("p99")} |')
    report = '\n'.join(lines) + '\n'
    (args.out / 'summary.md').write_text(report, encoding='utf-8')
    print('\n' + report)


if __name__ == '__main__':
    main()
