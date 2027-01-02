local pages = require("./pages")
local HttpService = game:GetService("HttpService")
local InsertService = game:GetService("InsertService")
local ServerStorage = game:GetService("ServerStorage")

local Link = require("./Link")
local Widget = require("./Widget")

local function check(fine, what)
	if not fine then
		error(what or "wrong", 2)
	end
end

local function same(a, b, what)
	if a ~= b then
		error(`{what or ""}: {a} is not {b}`, 2)
	end
end

local function near(a, b, what)
	local apart = if typeof(a) == "CFrame"
		then (a.Position - b.Position).Magnitude
			+ (a.RightVector - b.RightVector).Magnitude
			+ (a.UpVector - b.UpVector).Magnitude
		elseif typeof(a) == "Vector3" then (a - b).Magnitude
		else math.abs(a - b)
	if apart > 2e-3 then
		error(`{what or ""}: {a} is not {b}`, 2)
	end
end

local function history()
	local out = { steps = {}, open = nil, closed = false }
	function out:TryBeginRecording(name, text)
		check(self.open == nil, "a recording in a recording")
		if self.closed then
			return nil
		end
		self.open = { name = name, text = text }
		return "step"
	end
	function out:FinishRecording(id, how)
		check(id == "step" and self.open, "no recording")
		self.open.how = how.Name
		table.insert(self.steps, self.open)
		self.open = nil
	end
	return out
end

local function data(name)
	return HttpService:JSONDecode(pages[name].model)
end

local function vector(list)
	return Vector3.new(list[1], list[2], list[3])
end

local function fresh(owner)
	local root = Instance.new("Folder")
	root.Parent = workspace
	local store = Instance.new("Folder")
	store.Parent = ServerStorage
	local past = history()
	return root, past, Apply.new(root, store, past, owner or "me"), store
end

local function reopened(root, store, owner)
	local place = Instance.new("Folder")
	root.Parent, store.Parent = place, place
	root.Name, store.Name = "root", "store"
	local copy = place:Clone()
	place:Destroy()
	copy.Parent = workspace
	return copy.root, Apply.new(copy.root, copy.store, history(), owner or "me"), copy.store
end

local function use(applier, d, spot)
	same(Apply.wrong(d), nil, "refused")
	applier:prepare(d)
	return applier:apply(d, spot or CFrame.identity)
end

local function shown(applier, name, spot)
	local d = data(name)
	return use(applier, d, spot), d
end

local function picture(...)
	local out = {}
	local function look(x, depth)
		local line = { string.rep(" ", depth) .. x.ClassName, x.Name }
		for name, value in x:GetAttributes() do
			table.insert(line, `{name}={value}`)
		end
		for _, tag in x:GetTags() do
			table.insert(line, "#" .. tag)
		end
		for _, name in
			{ "CFrame", "Size", "Color", "Material", "Transparency", "CanCollide", "Value", "Range", "WorldPivot" }
		do
			local has, value = pcall(function()
				return x[name]
			end)
			if has then
				table.insert(line, `{name}={value}`)
			end
		end
		table.sort(line)
		table.insert(out, table.concat(line, " "))
		for _, child in x:GetChildren() do
			look(child, depth + 1)
		end
	end
	for _, x in { ... } do
		look(x, 0)
	end
	return table.concat(out, "\n")
end

local function noted(report, text)
	for _, note in report.notes do
		if string.find(note, text, 1, true) then
			return true
		end
	end
	return false
end

local function part(model, name)
	for _, d in model:GetDescendants() do
		if d:GetAttribute("BleednerPart") == name then
			return d
		end
	end
	return nil
end

local function fits(model, d, frame, scale)
	local k = scale or 1
	local count = 0
	for _, x in model:GetDescendants() do
		if x:GetAttribute("BleednerPart") then
			count += 1
		end
	end
	same(count, #d.parts, "parts")
	for _, p in d.parts do
		local x = part(model, p.name)
		check(x and x:IsA("MeshPart"), p.name)
		near(x.CFrame, frame * CFrame.new(vector(p.position) * k), p.name)
		near(x.Size, vector(p.size) * k, p.name)
		near(x:GetPivot(), frame * CFrame.new(vector(p.pivot) * k), p.name .. " pivot")
		same(x.Color:ToHex(), string.lower(p.color), p.name)
		same(x.Material.Name, p.material, p.name)
		near(x.Transparency, p.transparency, p.name)
		near(x.Reflectance, p.reflectance, p.name)
		check(x.Anchored and not x.CanCollide, p.name)
		local group = {}
		local up = x.Parent
		while up ~= model do
			table.insert(group, 1, up.Name)
			up = up.Parent
		end
		same(table.concat(group, "/"), p.group, p.name)
	end
end

local function volume(x)
	local mesh = x.MeshContent.Object
	local out, count = 0, 0
	for _, f in mesh:GetFaces() do
		local v = mesh:GetFaceVertices(f)
		local a, b, c = mesh:GetPosition(v[1]), mesh:GetPosition(v[2]), mesh:GetPosition(v[3])
		out += a:Dot(b:Cross(c)) / 6
		count += 1
		local n = mesh:GetFaceNormals(f)
		local flat = (b - a):Cross(c - a)
		if flat.Magnitude > 1e-6 then
			check(flat.Unit:Dot(mesh:GetNormal(n[1])) > 0.5, "a normal looks the wrong way")
		end
	end
	return out, count
end

local tests = {}

function tests.the_built_file_loads()
	local plugin = InsertService:LoadAsset(101):FindFirstChild("Bleedner", true)
	check(type(require(plugin.Apply).new) == "function")
	check(type(require(plugin.Link).new) == "function")
	check(type(require(plugin.Widget)) == "function")
end

function tests.create()
	local root, past, applier = fresh()
	local spot = CFrame.new(10, 2, -5)
	local report, d = shown(applier, "chair", spot)
	same(#root:GetChildren(), 1, "models")
	local model = root:GetChildren()[1]
	same(model.Name, "chair")
	same(model:GetAttribute("BleednerScript"), d.id .. "-me")
	same(#report.notes, 0, "notes")
	check(report.created and report.added == #d.parts and report.model == model)
	local frame = spot * CFrame.new(-vector(d.pivot))
	fits(model, d, frame)
	near(model:GetPivot(), spot, "pivot of the model")
	near(model.Chair:GetPivot(), frame * CFrame.new(vector(d.groups[1].pivot)), "pivot of the group")
	same(#past.steps, 1)
	same(past.steps[1].how, "Commit")
	for _, p in d.parts do
		local mesh = d.meshes[p.mesh + 1]
		local v, count = volume(part(model, p.name))
		same(count, mesh.triangles, p.name)
		local flat = 0
		for i = 1, #mesh.indices, 3 do
			local function at(k)
				local n = mesh.indices[i + k] * 3
				return Vector3.new(mesh.vertices[n + 1], mesh.vertices[n + 2], mesh.vertices[n + 3])
			end
			flat += at(0):Dot(at(1):Cross(at(2))) / 6
		end
		check(flat > 0, p.name)
		near(v / flat, 1, p.name)
	end
end

function tests.boxes_and_lights()
	local root, _, applier = fresh()
	local _, d = shown(applier, "chair")
	local model = root.chair
	local wanted = 0
	for _, p in d.parts do
		wanted += #p.boxes
	end
	local folder = model.BleednerCollision
	check(wanted > 0)
	same(#folder:GetChildren(), wanted, "boxes")
	local frame = CFrame.new(-vector(d.pivot))
	for _, p in d.parts do
		for _, b in p.boxes do
			local found = false
			for _, box in folder:GetChildren() do
				local there = (box.Position - (frame * vector(b.at))).Magnitude + (box.Size - vector(b.size)).Magnitude
				if box.Name == p.name .. "_Box" and there < 1e-3 then
					found = box.CanCollide and box.Anchored and box.Transparency == 1
				end
			end
			check(found, "no box for " .. p.name)
		end
	end
	same(#d.lights, 1, "lights")
	local bulb = part(model, d.lights[1].part)
	local light = bulb:FindFirstChildWhichIsA("Light", true)
	same(light.ClassName, d.lights[1].kind)
	near(light.Range, d.lights[1].range)
	near(light.Parent.WorldPosition, frame * vector(d.lights[1].position))
	shown(applier, "fewer")
	same(model:FindFirstChildWhichIsA("Light", true), nil, "the light goes with its lamp")
end

function tests.again_changes_nothing()
	local root, past, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local before, changed = {}, {}
	for _, x in model:GetDescendants() do
		before[x] = true
		x.Changed:Connect(function(what)
			table.insert(changed, `{x} {what}`)
		end)
	end
	local report = shown(applier, "chair")
	same(report.changes, 0, "changes")
	task.wait()
	same(table.concat(changed, ", "), "")
	same(past.steps[2].how, "Cancel")
	for _, x in model:GetDescendants() do
		check(before[x], x.Name)
	end
end

function tests.update()
	local root, past, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local seat, leg = part(model, "seat"), part(model, "leg")
	local mesh = seat.MeshContent.Object
	local legs = leg.MeshContent.Object
	local _, d = shown(applier, "wider")
	same(part(model, "seat"), seat, "the seat is the same part")
	check(seat.MeshContent.Object ~= mesh, "a new mesh")
	check(leg.MeshContent.Object == legs, "the mesh of the leg stays")
	fits(model, d, CFrame.new(-vector(data("chair").pivot)))
	same(#past.steps, 2)
end

function tests.rename_keeps_the_part()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local leg = part(root.chair, "leg")
	local mine = Instance.new("Sound")
	mine.Parent = leg
	local report = shown(applier, "renamed")
	same(part(root.chair, "foot"), leg)
	same(leg.Name, "foot")
	same(mine.Parent, leg)
	same(report.added + report.removed, 0)
end

function tests.remove()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local leg, bulb = part(root.chair, "leg"), part(root.chair, "bulb")
	local report, d = shown(applier, "fewer")
	same(part(root.chair, "leg"), nil)
	same(leg.Parent, nil)
	same(bulb.Parent, nil)
	same(report.removed, #data("chair").parts - #d.parts)
	same(#report.notes, 0)
	fits(root.chair, d, CFrame.new(-vector(data("chair").pivot)))
end

function tests.a_part_with_something_of_the_user_stays()
	local changes = {
		child = function(leg)
			Instance.new("Sound").Parent = leg
		end,
		tag = function(leg)
			leg:AddTag("Mine")
		end,
		attribute = function(leg)
			leg:SetAttribute("Price", 3)
		end,
		name = function(leg)
			leg.Name = "Mine"
		end,
		tracked = function(leg, model)
			part(model, "seat").Parent = leg
		end,
	}
	for what, change in changes do
		local root, past, applier = fresh()
		shown(applier, "chair")
		local model = root.chair
		local leg, seat = part(model, "leg"), part(model, "seat")
		change(leg, model)
		local before, boxes = picture(leg), 0
		for _, x in model.BleednerCollision:GetChildren() do
			boxes += if x.Name == "leg_Box" then 1 else 0
		end
		check(boxes > 0)
		local report = shown(applier, "fewer")
		check(leg:IsDescendantOf(model) and seat:IsDescendantOf(model), what)
		same(picture(leg), before, what)
		check(noted(report, "changed by you, so it stays"), what)
		for _, x in model.BleednerCollision:GetChildren() do
			boxes -= if x.Name == "leg_Box" then 1 else 0
		end
		same(boxes, 0, "its boxes stay with it")
		same(shown(applier, "fewer").changes, 0, what)
		local again = shown(applier, "chair")
		same(again.added, 1, "only the bulb is new")
		check(leg:IsDescendantOf(model) and part(model, "leg") == leg, "and is the same part when it is back")
		same(past.open, nil)
	end
end

function tests.groups_change()
	local root, _, applier = fresh()
	shown(applier, "chair")
	check(root.chair:FindFirstChild("Chair"))
	local _, d = shown(applier, "loose")
	same(root.chair:FindFirstChild("Chair"), nil)
	fits(root.chair, d, CFrame.new(-vector(data("chair").pivot)))
	local group = Instance.new("Model")
	_, d = shown(applier, "chair")
	group.Name = "mine"
	group.Parent = root.chair.Chair
	shown(applier, "loose")
	same(group.Parent and group.Parent.Name, "Chair", "a group with a child of the user stays")
end

function tests.moved_model_stays()
	for _, next in { "wider", "renamed", "fewer", "loose", "shifted" } do
		local root, _, applier = fresh()
		local _, d = shown(applier, "chair")
		local model = root.chair
		local place = CFrame.new(70, 12, -33) * CFrame.Angles(0.3, 1.1, -0.4)
		model:PivotTo(place)
		_, d = shown(applier, next)
		fits(model, d, place * CFrame.new(-vector(data("chair").pivot)))
		local report = shown(applier, next)
		same(report.changes, 0, next)
	end
end

function tests.a_moved_part_goes_back()
	local root, _, applier = fresh()
	shown(applier, "chair")
	part(root.chair, "leg").CFrame *= CFrame.new(3, 1, 0)
	local _, d = shown(applier, "chair")
	fits(root.chair, d, CFrame.new(-vector(d.pivot)))
end

function tests.scaled_model_stays()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local place = CFrame.new(5, 6, 7) * CFrame.Angles(0, 0.5, 0)
	model:PivotTo(place)
	model:ScaleTo(2)
	local _, d = shown(applier, "wider")
	fits(model, d, model:GetPivot() * CFrame.new(-vector(d.pivot) * 2), 2)
	near(model:GetPivot(), place)
	same(shown(applier, "wider").changes, 0)
end

function tests.what_the_user_added_stays()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local seat = part(model, "seat")
	local script = Instance.new("Script")
	script.Parent = seat
	local mine = Instance.new("Part")
	mine.Name = "leg"
	mine.Anchored = true
	mine.Position = Vector3.new(9, 9, 9)
	mine.Parent = model
	seat:SetAttribute("Price", 20)
	seat:AddTag("Seat")
	seat.CanCollide = true
	seat.Anchored = false
	seat.CanTouch = false
	seat.Name = "Throne"
	seat.TextureContent = Content.fromAssetId(5)
	model.Name = "Best chair"
	model.Parent = Instance.new("Folder", root)
	shown(applier, "wider")
	same(#root:GetChildren(), 1, "no second model")
	same(part(model, "seat"), seat)
	same(script.Parent, seat)
	same(mine.Parent, model)
	same(mine.Position, Vector3.new(9, 9, 9))
	same(seat:GetAttribute("Price"), 20)
	check(seat:HasTag("Seat") and seat.CanCollide and not seat.Anchored and not seat.CanTouch)
	same(seat.Name, "Throne")
	same(seat.TextureContent.Uri, "rbxassetid://5")
	same(model.Name, "Best chair")
end

function tests.others_are_never_touched()
	local root, _, applier = fresh()
	local other = Instance.new("Model")
	other.Name = "chair"
	local seat = Instance.new("Part")
	seat.Name = "seat"
	seat.Parent = other
	other.Parent = root
	local copy = Instance.new("Model")
	copy:SetAttribute("BleednerScript", "0123456789abcdef-me")
	copy.Parent = root
	for _, name in { "chair", "fewer", "loose" } do
		shown(applier, name)
	end
	same(#root:GetChildren(), 3)
	same(#other:GetChildren(), 1)
	same(#copy:GetChildren(), 0)
	same(seat.Size, Vector3.new(4, 1.2, 2))
end

local function first(copy, original)
	local home = original.Parent
	original.Parent = nil
	copy.Parent = home
	original.Parent = home
end

local function last(copy, original)
	copy.Parent = original.Parent
end

function tests.a_copied_part_is_the_users()
	for _, place in { first, last } do
		for _, saved in { false, true } do
			for _, next in { "fewer", "wider", "renamed", "shifted" } do
				local root, _, applier, store = fresh()
				shown(applier, "chair")
				local leg = part(root.chair, "leg")
				local copy = leg:Clone()
				place(copy, leg)
				copy.Position += Vector3.new(0, 20, 0)
				copy:AddTag("copy")
				if saved then
					root, applier = reopened(root, store)
				end
				local model = root.chair
				local copies, before = {}, nil
				for _, x in model:GetDescendants() do
					if x:HasTag("copy") then
						before = picture(x)
						table.insert(copies, x)
					end
				end
				same(#copies, 1)
				local original
				for _, x in model:GetDescendants() do
					if x:GetAttribute("BleednerPart") == "leg" and x ~= copies[1] then
						original = x
					end
				end
				local report, d = shown(applier, next)
				check(copies[1]:IsDescendantOf(model), next .. ": the copy of the user is gone")
				same(picture(copies[1]), before, next)
				same(original:IsDescendantOf(model), next ~= "fewer", next .. ": the original")
				same(#report.notes, 0, next)
				copies[1].Parent = nil
				fits(model, d, CFrame.new(-vector(data("chair").pivot)))
			end
		end
	end
end

function tests.a_copy_without_its_original()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local leg = part(model, "leg")
	local copy = leg:Clone()
	copy.Parent = leg.Parent
	leg:Destroy()
	local before = picture(copy)
	local report = shown(applier, "wider")
	same(report.added, 1)
	check(noted(report, "may be your copy"))
	same(picture(copy), before)
	same(#shown(applier, "fewer").notes, 0)
	check(copy:IsDescendantOf(model))
end

function tests.copied_boxes_lights_and_groups()
	for _, place in { first, last } do
		for _, saved in { false, true } do
			local root, _, applier, store = fresh()
			shown(applier, "chair")
			local model = root.chair
			local bulb = part(model, "bulb")
			local originals = {
				model.BleednerCollision,
				model.BleednerCollision.leg_Box,
				model.BleednerCollision.seat_Box,
				bulb.BleednerLight,
				model.Chair,
			}
			for _, x in originals do
				x:AddTag("first")
				local copy = x:Clone()
				x:RemoveTag("first")
				copy:RemoveTag("first")
				copy:AddTag("copy")
				place(copy, x)
			end
			if saved then
				root, applier = reopened(root, store)
				model = root.chair
			end
			local before = {}
			for _, x in model:GetDescendants() do
				if x:HasTag("copy") then
					before[x] = picture(x)
				end
			end
			local report = shown(applier, "wider")
			same(#report.notes, 0)
			shown(applier, "fewer")
			shown(applier, "chair")
			for x, was in before do
				check(x:IsDescendantOf(model), x.Name .. " is gone")
				same(picture(x), was, x.Name)
			end
		end
	end
end

function tests.a_copied_model_is_the_users()
	for _, place in { first, last } do
		for _, saved in { false, true } do
			local root, _, applier, store = fresh()
			shown(applier, "chair")
			local copy = root.chair:Clone()
			place(copy, root.chair)
			copy.Name = "copy"
			copy:PivotTo(CFrame.new(40, 0, 0))
			if saved then
				root, applier = reopened(root, store)
			end
			local before = picture(root.copy)
			for _, next in { "wider", "fewer", "loose" } do
				local report, d = shown(applier, next)
				same(report.model, root.chair)
				same(#report.notes, 0, next)
				fits(root.chair, d, CFrame.new(-vector(data("chair").pivot)))
				same(picture(root.copy), before, next)
			end
			same(#root:GetChildren(), 2)
		end
	end
end

function tests.a_copied_model_without_its_original()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local copy = root.chair:Clone()
	copy.Name = "copy"
	copy.Parent = root
	root.chair:Destroy()
	local before = picture(copy)
	local report = shown(applier, "fewer")
	check(report.created and noted(report, "may be your copy"))
	same(picture(copy), before)
	same(#root:GetChildren(), 2)
	same(#shown(applier, "wider").notes, 0)
	same(picture(copy), before)
	same(#root:GetChildren(), 2)
end

function tests.the_store_is_gone()
	local root, _, applier, store = fresh()
	shown(applier, "chair")
	local old = root.chair
	local before = picture(old)
	store:ClearAllChildren()
	local report = shown(applier, "fewer")
	check(report.created and noted(report, "may be your copy"))
	same(picture(old), before)
end

function tests.a_doubled_store()
	local root, _, applier, store = fresh()
	shown(applier, "chair")
	store.BleednerSync:Clone().Parent = store
	local report, d = shown(applier, "wider")
	same(#root:GetChildren(), 1, "two entries that say the same")
	fits(root.chair, d, CFrame.new(-vector(data("chair").pivot)))
	local other = root.chair:Clone()
	other.Parent = root
	store:GetChildren()[2].chair.Value = other
	local before = picture(root)
	report = shown(applier, "fewer")
	check(report.created and noted(report, "may be your copy"))
	report.model.Parent = nil
	same(picture(root), before)
end

function tests.scripts_of_one_name()
	local root, _, applier = fresh()
	local one, two = data("chair"), data("fewer")
	two.id = string.rep("ab", 8)
	use(applier, one)
	local model = root.chair
	local before = picture(model)
	local report = use(applier, two, CFrame.new(30, 0, 0))
	check(report.created and noted(report, "from another script"))
	same(picture(model), before)
	same(#root:GetChildren(), 2)
	same(#use(applier, two).notes, 0)
	local second = picture(report.model)
	local third, d = shown(applier, "wider")
	same(third.model, model)
	fits(model, d, CFrame.new(-vector(one.pivot)))
	same(picture(report.model), second)
end

function tests.two_people_in_one_place()
	local root, past, mine, store = fresh("one")
	shown(mine, "chair")
	local model = root.chair
	local before = picture(model)
	local theirs = Apply.new(root, store, past, "two")
	local report = shown(theirs, "fewer")
	check(report.created and noted(report, "person"))
	same(picture(model), before)
	same(shown(mine, "wider").model, model)
	same(shown(theirs, "wider").model, report.model)
	same(#root:GetChildren(), 2)
end

function tests.a_renamed_script_can_go_on()
	local root, _, applier, store = fresh()
	shown(applier, "chair")
	local old = root.chair
	local leg = part(old, "leg")
	Instance.new("Sound").Parent = leg
	local moved = data("wider")
	moved.id, moved.name = string.rep("cd", 8), "stool"
	local new = use(applier, moved).model
	check(new ~= old)
	local key = store.BleednerSync.stool:GetAttribute("BleednerScript")
	new:Destroy()
	store.BleednerSync.stool:Destroy()
	store.BleednerSync.chair:SetAttribute("BleednerScript", key)
	local report = use(applier, moved)
	same(report.model, old)
	same(part(old, "leg"), leg)
	fits(old, moved, CFrame.new(-vector(data("chair").pivot)))
	same(use(applier, moved).changes, 0)
end

function tests.what_the_user_took_out_or_changed()
	local root, _, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local leg = part(model, "leg")
	leg.Parent = root
	local before = picture(leg)
	shown(applier, "wider")
	same(picture(leg), before, "a part out of the model")
	shown(applier, "fewer")
	same(leg.Parent, root)
	local seat = part(model, "seat")
	local mine = Instance.new("Model")
	mine.Name = "mine"
	mine.Parent = model
	seat.Parent = mine
	local box = model.BleednerCollision.seat_Box
	box.Name = "ramp"
	box.CanCollide = false
	seat.RenderFidelity = Enum.RenderFidelity.Precise
	seat.CollisionFidelity = Enum.CollisionFidelity.Hull
	shown(applier, "wider")
	same(seat.Parent, mine)
	same(box.Name, "ramp")
	check(not box.CanCollide)
	same(seat.RenderFidelity, Enum.RenderFidelity.Precise)
	same(seat.CollisionFidelity, Enum.CollisionFidelity.Hull)
end

function tests.a_mesh_asset_of_the_user_stays()
	headless.meshes = { [77] = { MeshSize = Vector3.new(3, 1, 3) } }
	local root, _, applier = fresh()
	shown(applier, "chair")
	local model = root.chair
	local seat = part(model, "seat")
	seat:ApplyMesh(game:GetService("AssetService"):CreateMeshPartAsync(Content.fromAssetId(77)))
	seat.Size = Vector3.new(9, 9, 9)
	local before = picture(seat)
	for _, name in { "wider", "fewer", "shifted" } do
		check(noted(shown(applier, name), "mesh asset of yours"), name)
		same(picture(seat), before, name)
		same(seat.MeshContent.Uri, "rbxassetid://77")
	end
end

function tests.a_light_the_user_changed()
	local root, _, applier = fresh()
	local d = data("chair")
	use(applier, d)
	local bulb = part(root.chair, "bulb")
	local light = bulb:FindFirstChildWhichIsA("Light", true)
	light.Shadows = true
	light:SetAttribute("Mine", 1)
	d.lights[1].range += 2
	use(applier, d)
	same(bulb:FindFirstChildWhichIsA("Light", true), light)
	check(light.Shadows)
	near(light.Range, d.lights[1].range)
	light.Brightness = 7
	same(use(applier, d).changes, 0)
	same(light.Brightness, 7)
	d.lights[1].kind, d.lights[1].direction = "SpotLight", { 0, -1, 0 }
	check(noted(use(applier, d), "changed by you"))
	check(light:IsDescendantOf(bulb))
	d.lights = {}
	use(applier, d)
	check(light:IsDescendantOf(bulb))
end

function tests.equal_parts_are_not_mixed_up()
	local root, _, applier = fresh()
	local d = data("chair")
	local twin = table.clone(d.parts[2])
	twin.name = "twin"
	table.insert(d.parts, twin)
	use(applier, d)
	local one, two = part(root.chair, d.parts[2].name), part(root.chair, "twin")
	Instance.new("Sound").Parent = one
	Instance.new("Sound").Parent = two
	d.parts[2].name = "new"
	table.remove(d.parts)
	local report = use(applier, d)
	same(report.added, 1)
	check(one:IsDescendantOf(root) and two:IsDescendantOf(root))
end

function tests.another_studio_takes_it_up()
	local root, past, applier, store = fresh()
	shown(applier, "chair")
	local model = root.chair
	local after = Apply.new(root, store, past, "me")
	local report, d = shown(after, "wider")
	check(not report.created)
	fits(model, d, CFrame.new(-vector(data("chair").pivot)))
	root, after = reopened(root, store)
	report, d = shown(after, "shifted")
	same(report.model, root.chair)
	same(report.added, 0)
	fits(root.chair, d, CFrame.new(-vector(data("chair").pivot)))
	same(shown(after, "shifted").changes, 0)
end

function tests.damaged_data()
	local root, past, applier, store = fresh()
	shown(applier, "chair")
	local before, steps = picture(root, store), #past.steps
	local page
	headless.http = function(_, url)
		return if string.find(url, "state", 1, true) then pages.chair.state else page
	end
	local function ask(url)
		return HttpService:RequestAsync({ Url = url, Method = "GET" })
	end
	local function refused(d)
		page = if type(d) == "string" then d else HttpService:JSONEncode(d)
		local told = Link.new(34999, ask, applier, Apply.wrong, function()
			return CFrame.identity
		end, function() end):turn()
		check(told.bad, "it takes " .. string.sub(page, 1, 300))
		same(picture(root, store), before)
		same(#past.steps, steps)
	end
	local function bad(change)
		local d = data("chair")
		change(d)
		check(type(Apply.wrong(d)) == "string", "it takes damaged data")
		return d
	end
	check(Apply.wrong(nil) and Apply.wrong({}) and Apply.wrong("x"))
	local whole = pages.chair.model
	for _, text in
		{
			"",
			"[]",
			"null",
			"{}",
			"[1,2]",
			string.sub(whole, 1, #whole // 2),
			(string.gsub(whole, '"position":%[[^,]+', '"position":[1e999', 1)),
			(string.gsub(whole, '"position":%[[^,]+', '"position":[NaN', 1)),
			(string.gsub(whole, '"id":"%x+",', "", 1)),
		}
	do
		refused(text)
	end
	for _, name in { "", "a\nb", "a\0b", string.rep("x", 101) } do
		refused(bad(function(d)
			d.parts[1].name = name
		end))
		refused(bad(function(d)
			d.name = name
		end))
	end
	refused(bad(function(d)
		d.meshes[1].indices = table.create(1_000_000, 1)
	end))
	refused(bad(function(d)
		d.meshes[1].indices[1] = #d.meshes[1].vertices / 3
	end))
	refused(bad(function(d)
		d.parts[#d.parts].mesh = 99
	end))
	refused(bad(function(d)
		d.parts[#d.parts].boxes = { { at = { 0, 0, 0 }, size = { 1, 1, 1 }, right = { 1, 0, 0 }, up = { 1, 0, 0 } } }
	end))
	bad(function(d)
		d.parts[1].name = d.parts[2].name
	end)
	bad(function(d)
		d.parts[1].name = "\xff"
	end)
	bad(function(d)
		d.parts[1].group = "nowhere"
	end)
	bad(function(d)
		d.parts[1].position[1] = 0 / 0
	end)
	bad(function(d)
		d.parts = {}
	end)
	local odd = data("chair")
	odd.parts[1].name = "Ünï / 1/part/0/%d.*"
	odd.parts[2].name = "..//"
	local other, _, second = fresh()
	use(second, odd)
	fits(other.chair, odd, CFrame.new(-vector(odd.pivot)))
	same(use(second, odd).changes, 0, "odd names")
end

function tests.every_field_damaged()
	local _, _, applier = fresh()
	local worst =
		{ "nil", "x", "", -1, 0.5, 1e300, 1 / 0, 0 / 0, true, {}, { 1 }, { a = 1 }, { 0, 0, 0 }, { -1, -1, -1 } }
	local d = data("chair")
	local refused, taken = 0, 0
	local function try(holder, key, where)
		local was = holder[key]
		for _, value in worst do
			if value == "nil" then
				holder[key] = nil
			else
				holder[key] = value
			end
			local read, wrong = pcall(Apply.wrong, d)
			check(read, `{where}.{key} = {value}: {wrong}`)
			if wrong then
				refused += 1
			else
				local fine, problem = pcall(use, applier, d)
				check(fine, `{where}.{key} = {value}: {problem}`)
				taken += 1
			end
		end
		holder[key] = was
	end
	local function walk(holder, where)
		local keys = {}
		for key in holder do
			if type(key) == "string" or key <= 2 then
				table.insert(keys, key)
			end
		end
		for _, key in keys do
			try(holder, key, where)
			if type(holder[key]) == "table" then
				walk(holder[key], where .. "." .. key)
			end
		end
	end
	walk(d, "model")
	check(refused > 500 and taken > 20, `{refused} refused, {taken} taken`)
	same(Apply.wrong(d), nil)
end

function tests.too_much_is_refused()
	for name, most in { notes = 1000, lights = 5000, groups = 20000, parts = 20000, meshes = 20000 } do
		local d = data("chair")
		d[name] = table.create(most + 1, d[name][1] or "x")
		check(string.find(Apply.wrong(d) or "", "more than", 1, true), name)
	end
	local d = data("chair")
	d.parts[1].boxes = table.create(1001, { at = { 0, 0, 0 }, size = { 1, 1, 1 } })
	check(Apply.wrong(d), "boxes")
	d = data("chair")
	d.pictures = table.create(2001, { key = "a", width = 1, height = 1, rgba = "AAAAAA==" })
	check(string.find(Apply.wrong(d) or "", "more than", 1, true), "pictures")
	d = data("chair")
	d.groups[1].path = string.rep("a/", 40) .. "a"
	check(Apply.wrong(d), "a group too deep")
end

function tests.a_failure_closes_the_step()
	local _, past, applier = fresh()
	local d = data("chair")
	local fine = pcall(function()
		applier:apply(d, CFrame.identity)
	end)
	check(not fine)
	same(past.open, nil)
	same(past.steps[1].how, "Cancel")
end

function tests.pictures()
	local root, _, applier = fresh()
	local d = data("bricks")
	check(#d.pictures == 1, "one picture")
	use(applier, d)
	local seat, leg = part(root.chair, "seat"), part(root.chair, "leg")
	local image = seat.TextureContent.Object
	same(image.Size, Vector2.new(d.pictures[1].width, d.pictures[1].height))
	local pixel = image:ReadPixelsBuffer(Vector2.zero, Vector2.one)
	same(buffer.readu8(pixel, 3), 255, "nothing shows through")
	same(leg.TextureContent.SourceType, Enum.ContentSourceType.None)
	same(use(applier, data("bricks")).changes, 0, "the same again")
	same(seat.TextureContent.Object, image)
	seat.TextureContent = Content.fromAssetId(5)
	use(applier, data("bricks"))
	same(seat.TextureContent.Uri, "rbxassetid://5", "one of the user stays")
	seat.TextureContent = Content.none
	use(applier, data("bricks"))
	check(seat.TextureContent.Object ~= nil)
	local plain = data("wider")
	plain.pictures = {}
	for _, p in plain.parts do
		p.picture = nil
	end
	use(applier, plain)
	same(seat.TextureContent.SourceType, Enum.ContentSourceType.None, "it goes with the pattern")
	same(next(applier.images), nil)
	for _, wrong in {
		function(x)
			x.pictures[1].rgba = "AAAA"
		end,
		function(x)
			x.pictures[1].width = 4096
		end,
		function(x)
			x.pictures = {}
		end,
	} do
		local x = data("bricks")
		wrong(x)
		check(Apply.wrong(x) ~= nil, "a damaged picture")
	end
	local old = data("chair")
	old.pictures = nil
	for _, p in old.parts do
		p.picture = nil
	end
	same(Apply.wrong(old), nil, "a program without pictures")
end

function tests.link()
	local root, past, applier = fresh()
	local now, down = "chair", false
	local asked = {}
	headless.http = function(method, url)
		same(method, "GET")
		if down then
			error("ConnectFail")
		end
		local path = string.match(url, "^http://127%.0%.0%.1:34999(/.*)$")
		table.insert(asked, path)
		local page = pages[now]
		if path == "/v1/state" then
			return page.state
		end
		same(path, "/v1/model?rev=" .. HttpService:JSONDecode(page.state).rev)
		return page.model
	end
	local done = 0
	local function ask(url, timeout)
		return HttpService:RequestAsync({ Url = url, Method = "GET" })
	end
	local link = Link.new(34999, ask, applier, Apply.wrong, function()
		return CFrame.identity
	end, function()
		done += 1
	end)
	local told = link:turn()
	check(not told.bad and string.find(told.text, "revision 1"), told.text)
	same(table.concat(asked, " "), "/v1/state /v1/model?rev=1")
	link:turn()
	same(#asked, 3, "no second model")
	same(#past.steps, 1)
	now = "wider"
	told = link:turn()
	check(string.find(told.text, "revision 2"), told.text)
	fits(root.chair, data("wider"), CFrame.new(-vector(data("chair").pivot)))
	now = "broken"
	local steps = #past.steps
	told = link:turn()
	check(told.bad and string.find(told.text, "bix"), told.text)
	same(#past.steps, steps + (if data("broken").rev == data("wider").rev then 0 else 1))
	check(root.chair.Parent ~= nil)
	down = true
	told = link:turn()
	check(told.bad and string.find(told.text, "No answer at http://127.0.0.1:34999", 1, true), told.text)
	down, now = false, "wider"
	past.closed = true
	now = "renamed"
	told = link:turn()
	check(told.bad and string.find(told.text, "playtest"), told.text)
	local before = #asked
	link:turn()
	same(#asked, before + 1, "the model is not fetched again in a playtest")
	past.closed = false
	told = link:turn()
	check(not told.bad and part(root.chair, "foot"), told.text)
	now = "other"
	pages.other = { state = "<html>hello</html>" }
	told = link:turn()
	check(told.bad and string.find(told.text, "not bleedner sync"), told.text)
	pages.other = { state = '{"program":"rojo"}' }
	check(link:turn().bad)
	pages.other =
		{ state = '{"program":"bleedner","version":1,"session":"2","name":"chair","rev":1,"busy":false,"error":""}' }
	pages.other.model = pages.chair.model
	local seen = #past.steps
	check(
		not string.find(link:turn().text, "revision") and #past.steps == seen,
		"a model of another session waits for the next turn"
	)
	pages.other.model = '{"session":"2","rev":1}'
	check(string.find(link:turn().text, "could not be read", 1, true))
	check(string.find(link:turn().text, "could not be read", 1, true), "the failure stays in view")
	now = "chair"
	check(not link:turn().bad, "and goes with the next model")
	now = "wider"
	link.alive = false
	local count = #past.steps
	link:turn()
	same(#past.steps, count, "nothing after disconnecting")
	same(done, 4)
end

function tests.main()
	local pressed, opened, unloading =
		Instance.new("BindableEvent"), Instance.new("BindableEvent"), Instance.new("BindableEvent")
	local themed, turned = Instance.new("BindableEvent"), Instance.new("BindableEvent")
	local frame = Instance.new("Frame")
	local kept = {}
	local active, asked, chosen, drawn
	local past = history()
	for _, x in workspace:GetChildren() do
		if x:IsA("Folder") then
			x:Destroy()
		end
	end
	local function models()
		local out = {}
		for _, x in workspace:GetChildren() do
			if x:GetAttribute("BleednerScript") then
				table.insert(out, x)
			end
		end
		return out
	end
	local gui = { Enabled = false }
	function gui:GetPropertyChangedSignal(name)
		same(name, "Enabled")
		return turned.Event
	end
	local button = { Click = opened.Event }
	function button:SetActive(on)
		active = on
	end
	local toolbar = {}
	function toolbar:CreateButton(id, tip, icon, text)
		check(type(id) == "string" and type(tip) == "string" and icon == "" and type(text) == "string")
		return button
	end
	local studio = { Unloading = unloading.Event }
	function studio:CreateToolbar(name)
		same(name, "Bleedner")
		return toolbar
	end
	function studio:CreateDockWidgetPluginGuiAsync(id, info)
		same(typeof(info), "DockWidgetPluginGuiInfo")
		return gui
	end
	function studio:GetSetting(name)
		return kept[name]
	end
	function studio:SetSetting(name, value)
		kept[name] = value
	end
	local theme = {}
	function theme:GetColor(item)
		same(typeof(item), "EnumItem")
		return Color3.new(0.2, 0.2, 0.2)
	end
	local services = {
		ChangeHistoryService = past,
		ServerStorage = ServerStorage,
		HttpService = {
			GenerateGUID = function()
				return HttpService:GenerateGUID(false)
			end,
			RequestAsync = function(_, options)
				asked = options.Url
				same(options.Method, "GET")
				local page = pages.chair
				return {
					Success = true,
					StatusCode = 200,
					Body = if string.find(asked, "state") then page.state else page.model,
				}
			end,
		},
		RunService = {
			IsEdit = function()
				return true
			end,
		},
		Selection = {
			Set = function(_, list)
				chosen = list
			end,
		},
	}
	local function need(name)
		if name ~= "Widget" then
			return if name == "Apply" then Apply else Link
		end
		return function(parent, colors)
			same(parent, gui)
			drawn = Widget(frame, colors)
			return { port = drawn.port, button = { Activated = pressed.Event }, paint = drawn.paint, show = drawn.show }
		end
	end
	require("./main")(studio, function()
		return { Studio = { Theme = theme, ThemeChanged = themed.Event } }
	end, {
		GetService = function(_, name)
			return services[name]
		end,
	}, need, { Apply = "Apply", Link = "Link", Widget = "Widget" })
	same(drawn.port.Text, "34873")
	same(active, false)
	opened:Fire()
	task.wait()
	same(gui.Enabled, true)
	drawn.port.Text = "80"
	pressed:Fire()
	task.wait()
	same(asked, nil, "no request to a port that cannot be")
	local function text()
		local out = {}
		for _, x in frame:GetDescendants() do
			if x:IsA("TextLabel") then
				table.insert(out, x.Text)
			end
		end
		return table.concat(out, "\n")
	end
	check(string.find(text(), "Error: The port is a number", 1, true), text())
	drawn.port.Text = "35000"
	pressed:Fire()
	task.wait(1)
	same(kept.BleednerPort, 35000)
	check(string.match(kept.BleednerOwner, "^%x+$") and #kept.BleednerOwner == 12)
	check(string.find(models()[1]:GetAttribute("BleednerScript"), "-" .. kept.BleednerOwner, 1, true))
	check(string.find(asked, "http://127.0.0.1:35000/v1/", 1, true), asked)
	check(string.find(text(), "Showing chair, revision 1", 1, true), text())
	check(string.find(text(), "not saved with the place", 1, true), text())
	same(drawn.button.Text, "Disconnect")
	same(drawn.port.TextEditable, false)
	same(#models(), 1)
	same(chosen[1], models()[1])
	same(#past.steps, 1)
	themed:Fire()
	pressed:Fire()
	task.wait(1)
	asked = nil
	task.wait(2)
	same(asked, nil, "no requests after disconnecting")
	same(drawn.button.Text, "Connect")
	same(#models(), 1)
	unloading:Fire()
end

for name, test in tests do
	local fine, problem = xpcall(test, function(e)
		return tostring(e) .. "\n" .. debug.traceback(nil, 2)
	end)
	print(if fine then "pass" else "FAIL", name, if fine then "" else problem)
end
print("finished")
