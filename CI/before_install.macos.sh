#!/bin/bash -e

DEPS_DIR="/tmp"

source ./CI/macos/deps_versions.sh

brew tap --repair
brew update --quiet

# sevenzip conflicts with p7zip and refuses to extract symlinks to symlinks, which openmw-deps contains
brew unlink sevenzip 2>/dev/null || true
brew install curl p7zip

if [[ "${MACOS_AMD64}" ]]; then
    VCPKG_FILE="vcpkg-x64-osx-dynamic"
else
    VCPKG_FILE="vcpkg-arm64-osx-dynamic"
fi

PIP_BREAK_SYSTEM_PACKAGES=1 python3 -m pip install aqtinstall
python3 -m aqt install-qt -O /tmp/Qt mac desktop $QT_VER && rm aqtinstall.log

curl -fSL "https://github.com/Lezenford/openmw-deps-build/releases/download/${VCPKG_TAG}/${VCPKG_FILE}-${VCPKG_TAG}-manifest.txt" -o $DEPS_DIR/openmw-manifest.txt

{ read -r URL && read -r HASH FILE; } < $DEPS_DIR/openmw-manifest.txt

curl -fSL -R -J $URL -o $DEPS_DIR/$FILE
echo "${HASH:?}  ${FILE:?}" | sha512sum
7z x -y -o$DEPS_DIR/openmw-deps-pre $DEPS_DIR/$FILE && \
    mv $DEPS_DIR/openmw-deps-pre/*/ $DEPS_DIR/openmw-deps/ && \
    rmdir $DEPS_DIR/openmw-deps-pre

command -v cmake >/dev/null 2>&1 || brew install cmake
