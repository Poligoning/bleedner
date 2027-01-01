-- A stand-in for Roblox Studio for characters: runs the .luau that `bleedner eval --roblox` or --r15 writes, and plays its
-- KeyframeSequences by a reader of our own, after Roblox's reference:
--   a Pose named N under a Pose named M turns the joint from part M to part N (Motor6D, AnimationConstraint: Part1 = Part0 * C0 * Transform * C1^-1)
--   or the Bone N under M (Bone: its CFrame * Transform, under the moved parent). Between keys CFrame:Lerp: a slerp and a straight line.
-- It is no proof of what Studio does. usage: lua rigged.lua SCRIPT.luau LISTING TIMES ; see test_rig.py for the two lists and the variables.
local script, listing, times = arg[1], arg[2], arg[3]
local function env(n, d) local v = os.getenv(n); if v == nil or v == "" then return d end; return v end
local SHAPE, SCALE, TURN, BONETURN, RUNS, HUMANOID, R15 = env("SHAPE", "one"), tonumber(env("SCALE", "1")), math.rad(tonumber(env("TURN", "0"))), env("BONETURN", "0") == "1", tonumber(env("RUNS", "1")), env("HUMANOID", "0") == "1", env("R15", "")
local unpack = table.unpack or unpack
table.find = function(t, x) for i, v in ipairs(t) do if v == x then return i end end end
math.clamp = function(x, a, b) return math.max(a, math.min(b, x)) end
-- ---------------------------------------------------------------- Vector3, CFrame
local V, C = {}, {}
local function vec(x, y, z) assert(x and y and z, "Vector3.new needs three numbers"); return setmetatable({ X = x, Y = y, Z = z }, V) end
V.__index = function(v, k)
  if k == "Magnitude" then return math.sqrt(v.X ^ 2 + v.Y ^ 2 + v.Z ^ 2) end
  if k == "Cross" then return function(a, b) return vec(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X) end end
  error("Vector3 has no " .. tostring(k))
end
V.__add = function(a, b) return vec(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
V.__sub = function(a, b) return vec(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
V.__unm = function(a) return vec(-a.X, -a.Y, -a.Z) end
V.__mul = function(a, k) if type(k) == "table" then return vec(a.X * k.X, a.Y * k.Y, a.Z * k.Z) end return vec(a.X * k, a.Y * k, a.Z * k) end
V.__div = function(a, k) return vec(a.X / k, a.Y / k, a.Z / k) end
Vector3 = { new = vec }
local function cf(p, x, y, z) return setmetatable({ p = p, x = x, y = y, z = z }, C) end
local function rot(c, v) return c.x * v.X + c.y * v.Y + c.z * v.Z end
local function back(c, v) return vec(v.X * c.x.X + v.Y * c.x.Y + v.Z * c.x.Z, v.X * c.y.X + v.Y * c.y.Y + v.Z * c.y.Z, v.X * c.z.X + v.Y * c.z.Y + v.Z * c.z.Z) end
local function inverse(c)
  local x, y, z = vec(c.x.X, c.y.X, c.z.X), vec(c.x.Y, c.y.Y, c.z.Y), vec(c.x.Z, c.y.Z, c.z.Z)
  return cf(-back(c, c.p), x, y, z)
end
local function quat(c)
  local a, b, d = c.x, c.y, c.z
  local t, x, y, z, w = a.X + b.Y + d.Z
  if t > 0 then local s = math.sqrt(t + 1) * 2; w, x, y, z = s / 4, (b.Z - d.Y) / s, (d.X - a.Z) / s, (a.Y - b.X) / s
  elseif a.X > b.Y and a.X > d.Z then local s = math.sqrt(1 + a.X - b.Y - d.Z) * 2; w, x, y, z = (b.Z - d.Y) / s, s / 4, (b.X + a.Y) / s, (d.X + a.Z) / s
  elseif b.Y > d.Z then local s = math.sqrt(1 + b.Y - a.X - d.Z) * 2; w, x, y, z = (d.X - a.Z) / s, (b.X + a.Y) / s, s / 4, (d.Y + b.Z) / s
  else local s = math.sqrt(1 + d.Z - a.X - b.Y) * 2; w, x, y, z = (a.Y - b.X) / s, (d.X + a.Z) / s, (d.Y + b.Z) / s, s / 4 end
  return x, y, z, w
end
local function turned(p, x, y, z, w)
  local l = math.sqrt(x * x + y * y + z * z + w * w); assert(math.abs(l - 1) < 1e-3, "not a unit quaternion"); x, y, z, w = x / l, y / l, z / l, w / l
  return cf(p, vec(1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)), vec(2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)), vec(2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)))
end
local function lerp(a, b, k)
  local x, y, z, w = quat(a); local X, Y, Z, W = quat(b); local d = x * X + y * Y + z * Z + w * W
  if d < 0 then X, Y, Z, W, d = -X, -Y, -Z, -W, -d end
  local p, q = 1 - k, k
  if d < 0.99999 then local t = math.acos(d); p, q = math.sin((1 - k) * t) / math.sin(t), math.sin(k * t) / math.sin(t) end
  x, y, z, w = x * p + X * q, y * p + Y * q, z * p + Z * q, w * p + W * q
  local l = math.sqrt(x * x + y * y + z * z + w * w)
  return turned(a.p + (b.p - a.p) * k, x / l, y / l, z / l, w / l)
end
C.__index = function(c, k)
  if k == "Position" then return c.p elseif k == "RightVector" then return c.x elseif k == "UpVector" then return c.y elseif k == "LookVector" then return -c.z
  elseif k == "Inverse" then return inverse elseif k == "Lerp" then return lerp end
  error("CFrame has no " .. tostring(k))
end
C.__mul = function(a, b)
  if getmetatable(b) == V then return rot(a, b) + a.p end
  return cf(rot(a, b.p) + a.p, rot(a, b.x), rot(a, b.y), rot(a, b.z))
end
local X, Y, Z = vec(1, 0, 0), vec(0, 1, 0), vec(0, 0, 1)
CFrame = {
  new = function(a, b, c, x, y, z, w)
    if a == nil then a = vec(0, 0, 0) elseif b then a = vec(a, b, c) end
    if w then return turned(a, x, y, z, w) end
    return cf(a, X, Y, Z)
  end,
  Angles = function(x, y, z)
    local function s(a) return math.sin(a / 2), math.cos(a / 2) end
    local o = vec(0, 0, 0); local sx, cx = s(x); local sy, cy = s(y); local sz, cz = s(z)
    return turned(o, sx, 0, 0, cx) * turned(o, 0, sy, 0, cy) * turned(o, 0, 0, sz, cz)
  end,
  fromMatrix = function(p, x, y, z) return cf(p, x, y, z) end,
}
Color3 = { fromHex = function(h) assert(#h == 6); return h end }
local function enum(name, list) local t = {}; for w in list:gmatch("%S+") do t[w] = name .. "." .. w end; return setmetatable(t, { __index = function(_, k) error(name .. " has no " .. tostring(k)) end }) end
Enum = { Material = enum("Material", "SmoothPlastic Plastic Neon Glass Metal Fabric"), FinishRecordingOperation = enum("FinishRecordingOperation", "Commit Cancel Append"),
  NormalId = enum("NormalId", "Front Back Left Right Top Bottom"), AnimationPriority = enum("AnimationPriority", "Idle Movement Action Action2 Action3 Action4 Core"),
  PoseEasingStyle = enum("PoseEasingStyle", "Linear Constant Elastic Cubic Bounce CubicV2"), HumanoidRigType = enum("HumanoidRigType", "R6 R15"), RunContext = enum("RunContext", "Legacy Server Client Plugin") }
-- ---------------------------------------------------------------- instances
local ANY = {}
local PART = { Size = ANY, CFrame = ANY, Anchored = false, Transparency = 0, CastShadow = true, CanCollide = true, Massless = false, PivotOffset = CFrame.new() }
local function with(t, more) local o = {}; for k, v in pairs(t) do o[k] = v end; for k, v in pairs(more) do o[k] = v end; return o end
local CLASS = {
  Part = PART, MeshPart = with(PART, { Color = "A3A2A5", Material = "Plastic", Reflectance = 0, TextureID = "", MeshId = "" }),
  Model = { WorldPivot = ANY, PrimaryPart = ANY }, Folder = {}, Workspace = {}, SurfaceAppearance = { ColorMap = "" },
  Bone = { CFrame = ANY }, Attachment = { CFrame = ANY },
  Motor6D = { Part0 = ANY, Part1 = ANY, C0 = CFrame.new(), C1 = CFrame.new() }, Weld = { Part0 = ANY, Part1 = ANY, C0 = CFrame.new(), C1 = CFrame.new() },
  AnimationConstraint = { Part0 = ANY, Part1 = ANY, C0 = CFrame.new(), C1 = CFrame.new() },
  KeyframeSequence = { Loop = false, Priority = "AnimationPriority.Action", AuthoredHipHeight = 1.35 }, Keyframe = { Time = 0 }, KeyframeMarker = { Value = "" },
  Pose = { CFrame = CFrame.new(), EasingStyle = "PoseEasingStyle.Linear", Weight = 1 },
  AnimationController = {}, Animator = {}, Humanoid = { RigType = ANY, AutomaticScalingEnabled = true, RequiresNeck = true, HipHeight = 0 },
  ObjectValue = { Value = ANY }, ModuleScript = { Source = "" }, Script = { Source = "", RunContext = "RunContext.Legacy" }, LocalScript = { Source = "" }, Animation = { AnimationId = "" },
  ReplicatedStorage = {}, StarterPlayer = {}, StarterPlayerScripts = {},
}
local I, M, open_ = {}, {}, true
local function make(class, name) assert(CLASS[class], "no class " .. tostring(class)); return setmetatable({ _c = class, _k = {}, _a = {}, _s = {}, _v = { Name = name or class }, _scale = 1 }, I) end
local UP = { Part = "BasePart", MeshPart = "BasePart", Bone = "Attachment" }
function M.IsA(o, c) return o._c == c or UP[o._c] == c end
function M.GetChildren(o) local t = {}; for i, k in ipairs(o._k) do t[i] = k end; return t end
function M.GetDescendants(o) local t = {}; local function go(x) for _, k in ipairs(x._k) do t[#t + 1] = k; go(k) end end; go(o); return t end
function M.FindFirstChild(o, n) assert(type(n) == "string"); for _, k in ipairs(o._k) do if k.Name == n then return k end end end
function M.FindFirstChildWhichIsA(o, n) assert(CLASS[n] or n == "BasePart"); for _, k in ipairs(o._k) do if k:IsA(n) then return k end end end
function M.WaitForChild(o, n) return o:FindFirstChild(n) or error(o.Name .. " waits for ever for " .. n) end
function M.GetFullName(o) return o.Name end
function M.GetScale(o) return o._scale end
function M.GetAttribute(o, n) return o._a[n] end
function M.SetAttribute(o, n, v) assert(open_, "change outside a recording"); assert(n:match("^[%w_]+$")); o._a[n] = v; for _, f in ipairs(o._s[n] or {}) do f() end end
function M.GetAttributeChangedSignal(o, n) return { Connect = function(_, f) o._s[n] = o._s[n] or {}; table.insert(o._s[n], f) end } end
local joints = {}
local function linked() local t = {}; local function go(o) for _, k in ipairs(o._k) do if k._c == "Motor6D" or k._c == "Weld" or k._c == "AnimationConstraint" then t[#t + 1] = k end; go(k) end end; go(workspace); return t end
function M.GetConnectedParts(o, all)
  assert(all); local seen, list, all_ = { [o] = true }, { o }, linked(); local i = 1
  while list[i] do for _, j in ipairs(all_) do for _, p in ipairs({ { j._v.Part0, j._v.Part1 }, { j._v.Part1, j._v.Part0 } }) do if p[1] == list[i] and p[2] and not seen[p[2]] then seen[p[2]] = true; list[#list + 1] = p[2] end end end; i = i + 1 end
  return list
end
function M.ScaleTo(o, s)
  assert(open_); local f = s / o._scale; o._scale = s; local pin = vec(3, 1, 2)
  local function at(c, p) return cf(p, c.x, c.y, c.z) end
  for _, d in ipairs(o:GetDescendants()) do
    if d:IsA("BasePart") then d._v.Size = d._v.Size * f; d._v.CFrame = at(d._v.CFrame, pin + (d._v.CFrame.p - pin) * f)
    elseif d._c == "Bone" then d._v.CFrame = at(d._v.CFrame, d._v.CFrame.p * f)
    elseif d._v.C0 then d._v.C0 = at(d._v.C0, d._v.C0.p * f); if d._v.C1 then d._v.C1 = at(d._v.C1, d._v.C1.p * f) end end
  end
end
I.__index = function(o, k)
  if k == "_p" then return nil end
  if M[k] then return M[k] end
  if k == "Parent" then return rawget(o, "_p") end
  if k == "Position" then return o.CFrame.Position end
  if k == "WorldCFrame" and o._c == "Bone" then local u = o._p; return (u._c == "Bone" and u.WorldCFrame or u.CFrame) * o.CFrame end
  if o._v[k] ~= nil then return o._v[k] end
  local d = CLASS[o._c][k]
  if d == nil then
    for _, c in ipairs(o._k) do if c.Name == k then return c end end
    error(o._c .. " has no " .. tostring(k), 2)
  end
  if d ~= ANY then return d end
end
I.__newindex = function(o, k, v)
  assert(open_, "change outside a recording: " .. tostring(k))
  if k == "Parent" then
    if rawget(o, "_p") then for i, c in ipairs(o._p._k) do if c == o then table.remove(o._p._k, i) break end end end
    rawset(o, "_p", v); if v then table.insert(v._k, o) end
    return
  end
  if k ~= "Name" then
    local d = CLASS[o._c][k]
    if d == nil then error(o._c .. " has no " .. tostring(k), 2) end
    if d ~= ANY then assert(type(v) == type(d), o._c .. "." .. k .. " cannot be a " .. type(v)) end
  end
  o._v[k] = v
end
Instance = { new = function(c) return make(c) end }
workspace = make("Workspace", "Workspace")
local storage, starter = make("ReplicatedStorage"), make("StarterPlayer")
make("StarterPlayerScripts").Parent = starter
local server = false
local playing, commits, registered, tracks = false, 0, {}, {}
local function signal() local fs = {}; return { Connect = function(_, f) fs[#fs + 1] = f end, fire = function(...) for _, f in ipairs(fs) do f(...) end end } end
local input, player = signal(), {}
local services = {
  ReplicatedStorage = storage, StarterPlayer = starter, Players = { LocalPlayer = player }, UserInputService = { InputBegan = input },
  RunService = { IsRunning = function() return playing end, IsServer = function() return server end, IsStudio = function() return env("LIVE", "0") == "0" end }, Selection = { Get = function() return {} end },
  AnimationClipProvider = { RegisterAnimationClip = function(_, clip) assert(clip._c == "KeyframeSequence"); registered[#registered + 1] = clip; return "temp://" .. #registered end },
  ChangeHistoryService = {
    TryBeginRecording = function() assert(not open_); open_ = true; return "id" end, IsRecordingInProgress = function() return open_ end, SetWaypoint = function() error("waypoint") end,
    FinishRecording = function(_, id, how) assert(id == "id" and open_); open_ = false; if how == Enum.FinishRecordingOperation.Commit then commits = commits + 1 end end },
}
game = { GetService = function(_, n) return assert(services[n], "no service " .. n) end }
warn = function(...) io.write("WARN ", table.concat({ ... }, " "), "\n") end
-- ---------------------------------------------------------------- what the importer makes
local found = {}
local lines = {}
for line in io.lines(listing) do local f = {}; for w in line:gmatch("%S+") do f[#f + 1] = tonumber(w) or w end; f[2] = tostring(f[2]); lines[#lines + 1] = f end
local world = CFrame.new(20, 3, -7) * CFrame.Angles(0, TURN, 0)
local top
if R15 == "" then
  top = make("Model", "import"); top.Parent = workspace
  local first
  for _, f in ipairs(lines) do if f[1] == "MESH" then
    local node = top
    if SHAPE ~= "flat" then node = make("Model", f[2] .. "_Node"); node.Parent = top end
    local m = make("MeshPart", f[2]); m.Size = vec(f[3], f[4], f[5]) * SCALE; m.CFrame = world * CFrame.new(vec(f[6], f[7], f[8]) * SCALE); m.TextureID = f[9] == 1 and "rbxassetid://1" or ""; m.Parent = node
    first = first or m; found[#found + 1] = m
  end end
  -- one: the bones are in the first mesh; root: in a small part of their own, to which the meshes are joined; each: every mesh has all of them.
  local hosts = { first }
  if SHAPE == "root" then
    local r = make("Part", "RootPart"); r.Size = vec(0.1, 0.1, 0.1); r.CFrame = world * CFrame.new(0, 0.5, 0); r.Parent = top; hosts = { r }
    for _, m in ipairs(found) do local w = make("Motor6D", m.Name); w.Part0 = r; w.Part1 = m; w.C0 = r.CFrame:Inverse() * m.CFrame; w.Parent = m end
    local c = make("AnimationController"); c.Parent = top
  elseif SHAPE == "each" then hosts = found end
  for n, h in ipairs(hosts) do
    local made = {}
    for i, f in ipairs(lines) do if f[1] == "BONE" and (f[7] == 1 or env("KEEP", "0") == "1") then
      -- the nearest one above it that was not dropped
      local up = f[3]
      while up ~= "-" and not made[up] do for _, g in ipairs(lines) do if g[1] == "BONE" and g[2] == up then up = g[3]; break end end end
      local b = make("Bone", f[2]); local parent = made[up] or h
      local way = BONETURN and CFrame.Angles(0.3 * i, 1.1 * i, -0.7 * i) or CFrame.new()
      b.Parent = parent
      b.CFrame = (parent._c == "Bone" and parent.WorldCFrame or parent.CFrame):Inverse() * (world * CFrame.new(vec(f[4], f[5], f[6]) * SCALE) * way)
      made[f[2]] = b
    end end
  end
else
  top = make("Model", "Player"); top.Parent = workspace
  local parts = {}
  local root = make("Part", "HumanoidRootPart"); root.CFrame = CFrame.new(20, 3, -7) * CFrame.Angles(0, TURN, 0); root.Size = vec(2, 2, 1); root.Parent = top; parts.HumanoidRootPart = root
  world = root.CFrame
  for _, f in ipairs(lines) do if f[1] == "PART" then -- name parent, and the joint in the space of the parent's joint
    local p = make("MeshPart", f[2]); p.Parent = top; parts[f[2]] = p
    local j = make(R15, f[2]); j.Part0 = parts[f[3]]; j.Part1 = p; j.C0 = CFrame.new(f[4], f[5], f[6]); p.CFrame = j.Part0.CFrame * j.C0; p.Size = vec(1, 1, 1); j.Parent = p
  end end
  make("Animator").Parent = (function() local h = make("Humanoid"); h.Parent = top; return h end)()
  player.Character = top
end
open_ = false
local text = (function() local f = assert(io.open(script)); local s = f:read("a"); f:close(); return s end)()
if env("JOINED", "0") == "1" then text = text:gsub("\n", " ") end
if HUMANOID then text = text:gsub("local HUMANOID = false", "local HUMANOID = true") end
for _ = 1, RUNS do local f = assert((loadstring or load)(text, "=luau")); f(); assert(not open_, "recording left open") end
-- ---------------------------------------------------------------- playing
local function at_time(seq, t)
  local frames = {}; for _, k in ipairs(seq:GetChildren()) do assert(k._c == "Keyframe"); frames[#frames + 1] = k end
  table.sort(frames, function(a, b) return a.Time < b.Time end)
  local curves, seen = {}, {}
  for _, k in ipairs(frames) do
    local function go(p, up) for _, q in ipairs(p:GetChildren()) do if q._c == "Pose" then
      local key = (up or "") .. ">" .. q.Name; assert(q._v.EasingStyle == "PoseEasingStyle.Linear")
      if q.Weight > 0 then curves[key] = curves[key] or {}; table.insert(curves[key], { k.Time, q.CFrame }) end
      go(q, q.Name) end end end
    go(k, nil)
  end
  local out = {}
  for key, c in pairs(curves) do
    local a, b = c[1], c[#c]
    for i = 1, #c do if c[i][1] <= t then a = c[i] end end
    for i = #c, 1, -1 do if c[i][1] >= t then b = c[i] end end
    if a[1] == b[1] then b = a end -- each mesh may have a skeleton of its own, and then both have this pose
    out[key] = a == b and a[2] or a[2]:Lerp(b[2], math.max(0, math.min(1, (t - a[1]) / (b[1] - a[1]))))
  end
  return out, frames[#frames].Time
end
local function play(model, root, seq, t)
  local pose = at_time(seq, t); local used = 0
  local frame, bones = { [root] = root.CFrame }, {}
  local function T(a, b) local x = pose[a .. ">" .. b]; if x then used = used + 1 end; return x or CFrame.new() end
  local all, more = linked(), true
  while more do more = false; for _, j in ipairs(all) do local a, b = j.Part0, j.Part1; if frame[a] and not frame[b] then
    frame[b] = frame[a] * j.C0 * (j._c == "Weld" and CFrame.new() or T(a.Name, b.Name)) * j.C1:Inverse(); more = true end end end
  local function go(o, at) for _, b in ipairs(o:GetChildren()) do if b._c == "Bone" then local w = at * b.CFrame * T(o.Name, b.Name); bones[#bones + 1] = { b, w, o }; go(b, w) end end end
  for p, c in pairs(frame) do go(p, c) end
  return frame, bones, used
end
local function nums(c) local t = {}; for _, v in ipairs({ c.p, c.x, c.y, c.z }) do for _, k in ipairs({ "X", "Y", "Z" }) do t[#t + 1] = string.format("%.6f", v[k]) end end; return table.concat(t, " ") end
local root = top:FindFirstChild("HumanoidRootPart")
local folder = R15 == "" and top:FindFirstChild("Clips") or storage.BleednerEmotes.Clips
-- The file's space, when the script has scaled the model: from the root part, which it puts by the file.
local file = world
if R15 == "" then
  for _, m in ipairs(found) do for _, f in ipairs(lines) do if f[1] == "MESH" and f[2] == m.Name then file = cf((m.CFrame * CFrame.new(-f[6], -f[7], -f[8])).p, world.x, world.y, world.z) end end break end
  for _, m in ipairs(found) do print("MESH", m.Name, tostring(m.Anchored), tostring(m.CanCollide), m._p == top and 1 or 0, m.Size.Y) end
  print("ROOT", nums(file:Inverse() * root.CFrame), root.Size.X, root.Size.Y, root.Size.Z, tostring(root.Anchored), top:FindFirstChildWhichIsA("Humanoid") and top.Humanoid.HipHeight or -1)
end
for _, s in ipairs(folder:GetChildren()) do local _, e = at_time(s, 0); print("CLIP", s.Name, tostring(s.Loop), s.Priority, e, #s:GetChildren(), s:GetAttribute("StudsPerSecond"), tostring(s:GetAttribute("Stays")), #s:GetDescendants()) end
for line in io.lines(times) do
  local name, t = line:match("(%S+) (%S+)"); local parts, bones, used = play(top, root, folder:FindFirstChild(name), tonumber(t))
  if R15 == "" then for _, b in ipairs(bones) do print("AT", name, t, b[1].Name, nums(file:Inverse() * b[2]), nums(file:Inverse() * b[1].WorldCFrame)) end
  else for p, c in pairs(parts) do print("AT", name, t, p.Name, nums(world:Inverse() * c)) end end
  print("USED", name, t, used)
end
-- ---------------------------------------------------------------- the scripts for a game
open_, playing = true, true
function M.LoadAnimation(o, a)
  assert(o._c == "Animator"); local clip = registered[tonumber(a.AnimationId:match("temp://(%d+)"))]
  local stay = signal()
  local t = { Looped = false, Priority = 0, IsPlaying = false, name = clip and clip.Name or a.AnimationId }
  function t.Play(s, fade, weight, speed) s.IsPlaying = true; print("PLAY", s.name) end
  function t.Stop(s) s.IsPlaying = false; print("STOP", s.name) end
  function t.AdjustSpeed(s, x) s.speed = x end
  function t.GetMarkerReachedSignal(s, n) assert(n == "Stay"); return stay end
  tracks[#tracks + 1] = t; return t
end
local modules = {}
local function run(s) local f = assert((loadstring or load)(s.Source, "=" .. s.Name)); local old = _G.script; _G.script = s; local r = f(); _G.script = old; return r end
require = function(s) assert(s._c == "ModuleScript"); if modules[s] == nil then modules[s] = run(s) end; return modules[s] end
if R15 == "" then
  local n = 0
  task = { wait = function(dt) n = n + 1
    if n == 3 then root.CFrame = CFrame.new(0, 0, 0.2) * root.CFrame elseif n == 5 then top:SetAttribute("Play", "attack") elseif n == 7 then error("end of play", 0) end
    return dt end }
  local ok, e = pcall(run, top.Animate); print("PLAYED", tostring(e))
  require(top.Animations).stop("attack")
  -- The server only says what to play, and takes it back.
  assert(top.Animate.RunContext == Enum.RunContext.Client and top.PlayOnce.RunContext == Enum.RunContext.Server)
  rawset(top, "_s", {}); top:SetAttribute("Play", ""); server = true; -- the server hears nothing of what runs at the players
  local said; task.wait = function() said = top:GetAttribute("Play") end
  run(top.PlayOnce); local first = folder:GetChildren()[1].Name
  for _ = 1, 2 do said = nil; assert(require(top.Animations).play(first) == nil); print("SAID", said, "[" .. top:GetAttribute("Play") .. "]") end
else
  run(starter.StarterPlayerScripts.BleednerEmoteKeys)
  input.fire({ KeyCode = { Name = "One" } }, false); input.fire({ KeyCode = { Name = "Two" } }, false); input.fire({ KeyCode = { Name = "Q" } }, false); input.fire({ KeyCode = { Name = "Zero" } }, false)
end
print("DONE", commits, #top:GetDescendants())
