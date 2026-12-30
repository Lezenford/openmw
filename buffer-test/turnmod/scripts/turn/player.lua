-- Turns the camera evenly, so that every run shows the same scene
local self = require('openmw.self')
local types = require('openmw.types')
local time, nextReport = 0, 2
return { engineHandlers = { onFrame = function(dt)
    -- After 30 idle seconds the game starts to fly around the player, which changes the scene
    types.Player.setControlSwitch(self, types.Player.CONTROL_SWITCH.VanityMode, false)
    self.controls.yawChange = 0.6 * dt
    time = time + dt
    if time > nextReport then
        nextReport = nextReport + 4
        print(string.format('TURN yaw=%.2f', self.rotation:getYaw()))
    end
end } }
