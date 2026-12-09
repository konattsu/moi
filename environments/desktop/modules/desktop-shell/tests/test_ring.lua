local Ring = dofile("environments/desktop/modules/desktop-shell/files/ring.lua")
local function near(a, b) assert(math.abs(a - b) < 1e-7, a .. " ~= " .. b) end
local r, widths = Ring.new(), { A = .5, B = 1, C = .5, D = .5 }
for _, id in ipairs({ "A", "B", "C", "D" }) do r:insert(id) end
r.anchor = "C"
r:fit("C", widths, 1, 1)
local x = r:positions(widths)
near(x.C, 0); near(x.D, .5)
r:fit("D", widths, 1, 1)
near(r:positions(widths).C, 0)
r:fit("A", widths, 1, 1)
x = r:positions(widths); near(x.D, 0); near(x.A, .5)
r:fit("D", widths, 1, -1); near(r:positions(widths).D, 0)
r:fit("B", widths, 1, 1); near(r:positions(widths).B, 0)

-- Variable widths, both directions, nonadjacent search, resize, one and two windows.
math.randomseed(913)
for count = 1, 10 do
    for trial = 1, 20 do
        local ring, sizes = Ring.new(), {}
        for i = 1, count do ring:insert(i); sizes[i] = math.random(1, 12) / 12 end
        local selected = 1
        for step = 1, 100 do
            local direction = math.random(0, 2) - 1
            if direction == 0 then selected = math.random(count)
            else selected = ring:neighbor(selected, direction) end
            if step % 7 == 0 then sizes[selected] = math.random(1, 12) / 12 end
            local before = ring:positions(sizes)
            local visible = before[selected] >= 0 and before[selected] + sizes[selected] <= 1
            ring:fit(selected, sizes, 1, direction ~= 0 and direction or nil)
            local positions = ring:positions(sizes)
            assert(positions[selected] >= -1e-7 and positions[selected] + sizes[selected] <= 1 + 1e-7,
                string.format("count=%d trial=%d step=%d direction=%d selected=%d x=%.4f size=%.4f anchor=%s offset=%.4f",
                    count, trial, step, direction, selected, positions[selected], sizes[selected], tostring(ring.anchor), ring.offset))
            if visible then
                for id, value in pairs(before) do near(value, positions[id]) end
            end
            local seen = {}
            for id in pairs(positions) do assert(not seen[id]); seen[id] = true end
        end
    end
end
print("PASS: ring seam, stationary focus and 20000 variable-width focus/resize transitions")

-- Animation goals must preserve signed scrolling across every cyclic boundary.
-- Validate the compositor's starting and ending positions, not just final fit.
for _, direction in ipairs({ -1, 1 }) do
    local ring, sizes = Ring.new(), { A = .5, B = 1, C = .5, D = .5 }
    for _, id in ipairs({ "A", "B", "C", "D" }) do ring:insert(id) end
    ring.focus = "A"
    local rendered = ring:positions(sizes)
    local rebased = false
    for step = 1, 24 do
        ring.focus = ring:neighbor(ring.focus, direction)
        local delta = ring:fit(ring.focus, sizes, 1, direction)
        assert(delta * direction >= -1e-9)
        local goals, rebases = ring:motion(sizes, rendered, delta)
        for id, goal in pairs(goals) do
            local start = rebases[id] or rendered[id]
            if rebases[id] then
                rebased = true
                assert(start >= 1 - 1e-9 or start + sizes[id] <= 1e-9, "Rebase must stay offscreen")
            end
            near(goal - start, -delta)
        end
        local canonical = ring:positions(sizes)
        for id, x in pairs(canonical) do
            if x < 1 - 1e-9 and x + sizes[id] > 1e-9 then near(goals[id], x) end
        end
        rendered = goals
    end
    assert(rebased, "Repeated navigation must exercise the cyclic seam")
end
print("PASS: signed animation paths and offscreen rebases in both directions")
