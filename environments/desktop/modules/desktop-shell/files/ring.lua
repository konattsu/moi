-- Geometry and order only. Coordinates are fractions of a width including one gap.
local Ring = {}
Ring.__index = Ring

function Ring.new()
    return setmetatable({ order = {}, anchor = nil, offset = 0, focus = nil }, Ring)
end

function Ring:index(id)
    for i, value in ipairs(self.order) do
        if value == id then return i end
    end
end

function Ring:neighbor(id, delta)
    local i = self:index(id)
    if not i or #self.order == 0 then return nil end
    return self.order[(i - 1 + delta) % #self.order + 1]
end

function Ring:insert(id, after)
    if self:index(id) then return end
    local i = self:index(after)
    table.insert(self.order, i and i + 1 or #self.order + 1, id)
    self.anchor = self.anchor or id
end

function Ring:remove(id)
    local i = self:index(id)
    if not i then return end
    local next_id = #self.order > 1 and self:neighbor(id, 1) or nil
    if self.anchor == id then self.anchor, self.offset = next_id, 0 end
    if self.focus == id then self.focus = next_id end
    table.remove(self.order, i)
end

function Ring:swap(id, delta)
    local i, j = self:index(id), self:index(self:neighbor(id, delta))
    if i and j then self.order[i], self.order[j] = self.order[j], self.order[i] end
end

function Ring:positions(widths)
    local result, x = {}, -self.offset
    local first = self:index(self.anchor) or 1
    for step = 0, #self.order - 1 do
        local id = self.order[(first + step - 1) % #self.order + 1]
        result[id] = x
        x = x + widths[id]
    end
    return result
end

-- Shift the viewport without changing the cyclic order. Drop fully passed anchors.
function Ring:scroll(delta, widths)
    if #self.order == 0 then return 0 end
    self.offset = self.offset + delta
    while self.offset < -1e-9 do
        self.anchor = self:neighbor(self.anchor, -1)
        self.offset = self.offset + widths[self.anchor]
    end
    while self.offset >= widths[self.anchor] - 1e-9 and self.offset > 1e-9 do
        self.offset = self.offset - widths[self.anchor]
        self.anchor = self:neighbor(self.anchor, 1)
    end
    self.offset = math.max(0, self.offset)
    return delta
end

-- All fitting uses the same rule, whether focus came from keys, mouse or search.
function Ring:fit(id, widths, viewport, direction)
    if not self:index(id) then return 0 end
    viewport = viewport or 1
    local positions = self:positions(widths)
    local x, width = positions[id], widths[id]
    if x >= -1e-9 and x + width <= viewport + 1e-9 then return 0 end
    local total = 0
    for _, value in ipairs(self.order) do total = total + widths[value] end
    if total <= viewport + 1e-9 then
        -- A short ring fits once in the viewport; never expose a second copy.
        local delta = -self.offset
        self.offset = 0
        return delta
    end
    local right = x + width - viewport
    local left = x > 0 and x - total or x
    if direction == -1 then
        return self:scroll(left, widths)
    elseif direction == 1 then
        return self:scroll(x < 0 and x + total + width - viewport or right, widths)
    elseif math.abs(left) < math.abs(right) then
        return self:scroll(left, widths)
    else
        return self:scroll(right, widths)
    end
end

-- Keep outgoing windows on the same copy of the ring until they are offscreen.
-- An incoming window on another copy must first be rebased offscreen, otherwise
-- the compositor interpolates across the viewport in the opposite direction.
function Ring:motion(widths, previous, delta)
    local positions, rebases = self:positions(widths), {}
    local total = 0
    for _, id in ipairs(self.order) do total = total + widths[id] end
    if total <= 1 + 1e-9 then return positions, rebases end
    for id, x in pairs(positions) do
        local old = previous and previous[id]
        if old then
            local copy = math.floor((old - delta - x) / total + .5)
            local candidate = x + copy * total
            local visible = x < 1 - 1e-9 and x + widths[id] > 1e-9
            if not visible and (candidate >= 1 - 1e-9 or candidate + widths[id] <= 1e-9) then
                positions[id] = candidate
            elseif visible and math.abs(old - delta - x) > total / 2 then
                -- Resizing can reveal a neighbor without scrolling. It still
                -- enters at an edge, never by teleporting into the viewport.
                rebases[id] = (delta < 0 or (delta == 0 and old < 0))
                    and math.min(x + delta, -widths[id]) or math.max(x + delta, 1)
            end
        end
    end
    return positions, rebases
end

return Ring
