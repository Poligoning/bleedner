-- A small stand-in for Roblox Studio, enough to run the script that `bleedner eval --roblox` writes. It models what the
-- docs say of the importer: model > NAME_Node > MeshPart, unanchored, grey, scaled, turned about the vertical axis.
-- usage: luajit studio.lua SCRIPT.luau PARTS.txt SCALE TURN BAKED RUNS   (prints a report as lines)
local script, listing, scale, turn, baked, runs = arg[1], arg[2], tonumber(arg[3]), math.rad(tonumber(arg[4])), arg[5] == "1", tonumber(arg[6])
local V, C = {}, {}
local function vec(x, y, z) return setmetatable({ X = x, Y = y, Z = z }, V) end
V.__index = function(v, k)
  if k == "Magnitude" then return math.sqrt(v.X ^ 2 + v.Y ^ 2 + v.Z ^ 2) end
  if k == "Unit" then return v * (1 / v.Magnitude) end
  if k == "Cross" then return function(a, b) return vec(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X) end end
  error("Vector3 has no " .. tostring(k))
end
V.__add = function(a, b) return vec(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
V.__sub = function(a, b) return vec(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
V.__unm = function(a) return vec(-a.X, -a.Y, -a.Z) end
V.__mul = function(a, k) return vec(a.X * k, a.Y * k, a.Z * k) end
Vector3 = { new = vec }
-- columns r[1..3], position p
local function cf(p, x, y, z) return setmetatable({ Position = p, RightVector = x, UpVector = y, Back = z, LookVector = -z }, C) end
local function rot(c, v) return c.RightVector * v.X + c.UpVector * v.Y + c.Back * v.Z end
C.__mul = function(a, b)
  if getmetatable(b) == V then return rot(a, b) + a.Position end
  return cf(rot(a, b.Position) + a.Position, rot(a, b.RightVector), rot(a, b.UpVector), rot(a, b.Back))
end
CFrame = {
  new = function(a, b, c) if b then a = vec(a, b, c) end return cf(a, vec(1, 0, 0), vec(0, 1, 0), vec(0, 0, 1)) end,
  Angles = function(x, y, z) assert(x == 0 and z == 0); local c, s = math.cos(y), math.sin(y); return cf(vec(0, 0, 0), vec(c, 0, -s), vec(0, 1, 0), vec(s, 0, c)) end,
  fromMatrix = function(p, x, y, z) return cf(p, x, y, z) end,
}
Color3 = { fromHex = function(h) assert(#h == 6); return h end }
local MATERIALS = { SmoothPlastic = 1, Plastic = 1, Neon = 1, Glass = 1, Metal = 1, Fabric = 1 }
Enum = { Material = setmetatable({}, { __index = function(_, k) assert(MATERIALS[k], "no material " .. k); return k end }), FinishRecordingOperation = { Commit = "Commit", Cancel = "Cancel" },
  NormalId = { Front = "Front", Back = "Back", Left = "Left", Right = "Right", Top = "Top", Bottom = "Bottom" } }
-- instances
local I = {}
local PROPS = {
  Part = { "Size", "CFrame", "Anchored", "Transparency", "CastShadow", "CanCollide" },
  MeshPart = { "Size", "CFrame", "Anchored", "Transparency", "CanCollide", "Color", "Material", "Reflectance", "TextureID", "PivotOffset", "MeshId" },
  Model = { "WorldPivot", "PrimaryPart" }, Folder = {}, Workspace = {}, SurfaceAppearance = { "ColorMap" },
  Attachment = { "CFrame" }, PointLight = { "Color", "Brightness", "Range", "Shadows" },
  SpotLight = { "Color", "Brightness", "Range", "Shadows", "Angle", "Face" }, SurfaceLight = { "Color", "Brightness", "Range", "Shadows", "Angle", "Face" },
}
local open_ = false
local function make(class, name)
  return setmetatable({ _c = class, _k = {}, _v = { Name = name or class }, _scale = 1 }, I)
end
local M = {}
function M.IsA(o, c) return o._c == c or (c == "BasePart" and (o._c == "Part" or o._c == "MeshPart")) end
function M.GetChildren(o) local t = {}; for i, k in ipairs(o._k) do t[i] = k end; return t end
function M.GetDescendants(o) local t = {}; local function go(x) for _, k in ipairs(x._k) do t[#t + 1] = k; go(k) end end; go(o); return t end
function M.FindFirstChild(o, n) for _, k in ipairs(o._k) do if k.Name == n then return k end end end
function M.FindFirstChildWhichIsA(o, n) for _, k in ipairs(o._k) do if k:IsA(n) then return k end end end
function M.Clone(o) local n = make(o._c, o.Name); for k, v in pairs(o._v) do n._v[k] = v end; for _, c in ipairs(o._k) do local d = c:Clone(); rawset(d, "_p", n); table.insert(n._k, d) end; return n end
-- By the docs it copies MeshContent, TextureContent, the fidelities and MeshSize. What becomes of Size they do not say: here it is
-- the other's own, and the part jumps, so that a script that counts on either is found out. NO_APPLY=1: it always fails.
function M.ApplyMesh(o, a)
  assert(open_, "change outside a recording"); assert(o._c == "MeshPart" and a._c == "MeshPart", "ApplyMesh takes a MeshPart")
  if os.getenv("NO_APPLY") == "1" then error("ApplyMesh failed") end
  o._v.MeshId, o._v.TextureID, o._v.Size, o._v.CFrame = a._v.MeshId, a._v.TextureID, a._v.Size * 1.5, o._v.CFrame * CFrame.new(1, 2, 3)
end
function M.GetFullName(o) return o._p and o._p._c ~= "Workspace" and o._p:GetFullName() .. "." .. o.Name or o.Name end
function M.GetScale(o) return o._scale end
function M.ScaleTo(o, s)
  assert(open_, "change outside a recording")
  local f = s / o._scale; o._scale = s
  local pin = o._v.WorldPivot and o._v.WorldPivot.Position or vec(3, 1, 2)
  for _, d in ipairs(o:GetDescendants()) do if d:IsA("BasePart") then
    local c = d._v.CFrame; d._v.Size = d._v.Size * f
    d._v.CFrame = cf(pin + (c.Position - pin) * f, c.RightVector, c.UpVector, c.Back) end end
end
I.__index = function(o, k)
  if k == "_p" then return nil end
  if M[k] then return M[k] end
  if k == "Parent" then return rawget(o, "_p") end
  if k == "Position" then return o._v.CFrame.Position end
  if o._v[k] ~= nil then return o._v[k] end
  for _, p in ipairs(PROPS[o._c]) do if p == k then return nil end end
  error(o._c .. " has no " .. tostring(k))
end
I.__newindex = function(o, k, v)
  assert(open_, "change outside a recording: " .. k)
  if k == "Parent" then
    if rawget(o, "_p") then for i, c in ipairs(o._p._k) do if c == o then table.remove(o._p._k, i) break end end end
    rawset(o, "_p", v); if v then table.insert(v._k, o) end
    return
  end
  local ok = k == "Name"
  for _, p in ipairs(PROPS[o._c]) do ok = ok or p == k end
  assert(ok, o._c .. " has no " .. k); o._v[k] = v
end
Instance = { new = function(c) return make(c) end }
workspace = make("Workspace", "Workspace")
local commits, cancels = 0, 0
-- BETA=1: the multi-line command bar, which holds a recording of its own while it runs a command.
local beta, playing = os.getenv("BETA") == "1", os.getenv("PLAYING") == "1"
local services = {
  RunService = { IsRunning = function() return playing end },
  Selection = { Get = function() return {} end },
  ChangeHistoryService = {
    TryBeginRecording = function(_, n) assert(type(n) == "string"); if beta or playing then return nil end; assert(not open_); open_ = true; return "id" end,
    IsRecordingInProgress = function() return open_ end,
    SetWaypoint = function() error("a waypoint inside a recording") end,
    FinishRecording = function(_, id, how) assert(id == "id" and open_); open_ = false; if how == "Commit" then commits = commits + 1 else cancels = cancels + 1 end end,
  },
}
game = { GetService = function(_, n) return assert(services[n], n) end }
warn = function(...) print("WARN", ...) end
-- the import: lines "name group textured sx sy sz cx cy cz" in studs, as measured in the file
open_ = true
local top = make("Model", "prop"); top.Parent = workspace
local decoy = make("Model", "Other"); decoy.Parent = workspace
local d = make("MeshPart", "Unrelated"); d._v.Size = vec(4, 4, 4); d._v.CFrame = CFrame.new(50, 2, 0); d._v.TextureID = ""; d.Parent = decoy
local models, meshes = {}, 0
local world = CFrame.new(20, 3, -7) * CFrame.Angles(0, turn, 0)
for line in io.lines(listing) do
  local f = {}; for w in line:gmatch("%S+") do f[#f + 1] = w end
  local s, c = vec(tonumber(f[4]), tonumber(f[5]), tonumber(f[6])) * scale, vec(tonumber(f[7]), tonumber(f[8]), tonumber(f[9])) * scale
  local at = top
  if f[2] ~= "-" then
    for seg, path in (function() local p = ""; return f[2]:gmatch("[^/]+") end)() do
      local key = tostring(at) .. seg
      if not models[key] then local g = make("Model", seg); g.Parent = at; models[key] = g end
      at = models[key]
    end
  end
  local node = make("Model", f[1] .. "_Node"); node.Parent = at
  local m = make("MeshPart", f[1]); m.Parent = node
  local place = world * CFrame.new(c)
  if baked then -- the turn went into the points: only for right angles
    if math.floor(math.deg(turn) / 90 + 0.5) % 2 == 1 then s = vec(s.Z, s.Y, s.X) end
    place = CFrame.new(place.Position)
  end
  m._v.Size, m._v.CFrame, m._v.TextureID, m._v.Color = s, place, f[3] == "1" and "rbxassetid://1" or "", "A3A2A5"
  m._v.Anchored, m._v.CanCollide = false, true
  -- Each part comes with a mesh and pictures of its own, also if they are the same. SURFACE=1: pictures as a SurfaceAppearance.
  meshes = meshes + 1; m._v.MeshId = "rbxassetid://" .. 1000 + meshes
  if os.getenv("SURFACE") == "1" and f[3] == "1" then
    m._v.TextureID = ""; local a = make("SurfaceAppearance"); a._v.ColorMap = "rbxassetid://" .. 5000 + meshes; a.Parent = m
  end
end
open_ = false
for _ = 1, runs do
  local f = assert(loadfile(script)); open_ = beta
  f()
  assert(open_ == beta, "recording left open"); open_ = false
end
local function nums(...) local t = {}; for i, x in ipairs({ ... }) do t[i] = string.format("%.4f", x) end; return table.concat(t, " ") end
-- all in the frame of the file, so that turns do not matter to the reader
local function to_file(p) local q = p - world.Position; return vec(q.X * world.RightVector.X + q.Y * world.RightVector.Y + q.Z * world.RightVector.Z, q.X * world.UpVector.X + q.Y * world.UpVector.Y + q.Z * world.UpVector.Z, q.X * world.Back.X + q.Y * world.Back.Y + q.Z * world.Back.Z) end
-- ScaleTo grows about a pivot, so give places from the first mesh
local first
for _, o in ipairs(top:GetDescendants()) do if o._c == "MeshPart" then first = first or o end end
for _, o in ipairs(top:GetDescendants()) do
  if o._c == "MeshPart" then
    local c, v = to_file(o.Position) - to_file(first.Position), o._v
    local pv = to_file((v.CFrame * v.PivotOffset).Position) - to_file(first.Position)
    print("MESH", o.Name, nums(v.Size.X, v.Size.Y, v.Size.Z, c.X, c.Y, c.Z, pv.X, pv.Y, pv.Z), v.Color, v.Material or "-", v.Transparency or 0, v.Reflectance or 0, tostring(v.Anchored), tostring(v.CanCollide))
    local a = o:FindFirstChildWhichIsA("SurfaceAppearance"); print("ID", o.Name, v.MeshId, a and a.ColorMap or v.TextureID)
  elseif o._c == "Part" then
    local v = o._v; local c = to_file(o.Position) - to_file(first.Position)
    local r, u, b = to_file(v.CFrame.RightVector + world.Position), to_file(v.CFrame.UpVector + world.Position), to_file(v.CFrame.Back + world.Position)
    print("BOX", o.Name, nums(v.Size.X, v.Size.Y, v.Size.Z, c.X, c.Y, c.Z, r.X, r.Y, r.Z, u.X, u.Y, u.Z, b.X, b.Y, b.Z), v.Transparency, tostring(v.Anchored))
  elseif o._c == "Model" and o._v.WorldPivot then
    local c = to_file(o._v.WorldPivot.Position) - to_file(first.Position); print("MODEL", o.Name, nums(c.X, c.Y, c.Z))
  elseif o._c:match("Light$") then
    local v, p = o._v, o._p; local at, d = nil, vec(0, 0, 0)
    if p._c == "Attachment" then
      local c = p._p._v.CFrame * p._v.CFrame; at = c.Position
      if v.Face then assert(v.Face == "Front"); d = c.LookVector end
    else
      local m = p._v.CFrame; at = m.Position
      d = ({ Front = m.LookVector, Back = m.Back, Right = m.RightVector, Left = -m.RightVector, Top = m.UpVector, Bottom = -m.UpVector })[v.Face]
    end
    at, d = to_file(at) - to_file(first.Position), to_file(d + world.Position)
    print("LIGHT", o._c, (p._c == "Attachment" and p._p or p).Name, nums(at.X, at.Y, at.Z, d.X, d.Y, d.Z), v.Color, v.Brightness, v.Range, v.Angle or 0)
  elseif o._c == "Folder" then print("FOLDER", o.Name) end
end
print("DONE", commits, cancels, top:GetScale())
