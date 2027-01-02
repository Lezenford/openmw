local core = require('openmw.core')
local types = require('openmw.types')
local util = require('openmw.util')

local handlers = {}

local function defaultColor()
    return util.color.commaString(core.getGMST('FontColor_color_normal'))
end

-- Every line starts with its own color tag because a MyGUI color stays in effect until the next one.
-- '#' is the tag marker, so it is doubled in the text.
local function formatLine(line)
    local color = line.color or defaultColor()
    return '#' .. color:asHex():upper() .. line.text:gsub('#', '##')
end

-- Called by the engine every time the tooltip of any object is built.
local function getText(item)
    if not types.Item.objectIsInstance(item) then
        return ''
    end
    local result = {}
    for i = #handlers, 1, -1 do
        local ok, err = pcall(function()
            local formatted = {}
            for _, line in ipairs(handlers[i](item) or {}) do
                formatted[#formatted + 1] = formatLine(line)
            end
            if #formatted > 0 then
                table.insert(result, 1, table.concat(formatted, '\n'))
            end
        end)
        if not ok then
            print('Item tooltip handler is removed because of an error: ' .. tostring(err))
            table.remove(handlers, i)
        end
    end
    return table.concat(result, '\n')
end

---
-- A line added to an item tooltip
-- @type TooltipLine
-- @field #string text The text, in UTF-8
-- @field openmw.util#Color color Text color (optional, the normal text color by default)

return {
    interfaceName = 'ItemTooltips',
    ---
    -- Allows to add lines to the built-in item tooltips, both in the world and in the inventory windows.
    -- Exists only in the MFR fork of OpenMW, so check that it is not nil.
    -- @module ItemTooltips
    -- @context player
    -- @usage local I = require('openmw.interfaces')
    -- if I.ItemTooltips then
    --     I.ItemTooltips.addHandler(function(item)
    --         if types.Weapon.objectIsInstance(item) then
    --             return { { text = 'A weapon', color = util.color.rgb(0, 1, 0) } }
    --         end
    --     end)
    -- end
    interface = {
        --- Interface version
        -- @field [parent=#ItemTooltips] #number version
        version = 1,

        --- Add a handler that is called while the tooltip of an item is shown.
        -- It receives the item and returns a list of @{#TooltipLine} or nil.
        -- The lines are placed at the bottom of the tooltip in the order the handlers were added.
        -- It runs every frame, so it should be fast. A handler that raises an error is removed.
        -- @function [parent=#ItemTooltips] addHandler
        -- @param #function handler The handler.
        addHandler = function(handler)
            handlers[#handlers + 1] = handler
        end,

        _getText = getText,
    },
}
