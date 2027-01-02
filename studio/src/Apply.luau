--!strict
local AssetService = game:GetService("AssetService")
local EncodingService = game:GetService("EncodingService")

export type Mesh = {
	key: string,
	triangles: number,
	vertices: { number },
	normals: { number },
	uvs: { number }?,
	indices: { number },
}
export type Box = { at: { number }, size: { number }, right: { number }?, up: { number }? }
export type PartData = {
	name: string,
	group: string,
	mesh: number,
	position: { number },
	size: { number },
	pivot: { number },
	color: string,
	material: string,
	transparency: number,
	reflectance: number,
	double: boolean,
	boxes: { Box },
	picture: number?,
}
export type Picture = { key: string, width: number, height: number, rgba: string }
export type LightData = {
	part: string,
	kind: string,
	position: { number },
	direction: { number },
	color: string,
	brightness: number,
	range: number,
	angle: number,
}
export type Group = { path: string, pivot: { number } }
export type Data = {
	session: string,
	id: string,
	rev: number,
	name: string,
	pivot: { number },
	notes: { string },
	groups: { Group },
	lights: { LightData },
	parts: { PartData },
	meshes: { Mesh },
	pictures: { Picture }?,
}
export type History = {
	TryBeginRecording: (any, string, string) -> string?,
	FinishRecording: (any, string, Enum.FinishRecordingOperation) -> (),
}
export type Report = {
	model: Model,
	created: boolean,
	added: number,
	removed: number,
	changes: number,
	notes: { string },
}
type Book = {
	entry: Instance,
	refs: { [string]: ObjectValue },
	mine: { [Instance]: string },
	claimed: { [Instance]: boolean },
	used: { [string]: boolean },
}

local STORE = "BleednerStore"
local SCRIPT = "BleednerScript"
local NAME = "BleednerName"
local KEY = "BleednerKey"
local PART = "BleednerPart"
local AT = "BleednerAt"
local PIVOT = "BleednerPivot"
local LIGHT = "BleednerLight"
local VERTICES = 60000
local TRIANGLES = 20000
local PIXELS = 1024
-- More than any model has that Studio can still show. What answers at the port may be broken, and Studio stands still meanwhile.
local MOST = { parts = 20000, meshes = 20000, pictures = 2000, pixels = 134217728, groups = 20000, lights = 5000, notes = 1000, boxes = 1000, allBoxes = 100000, numbers = 30000000, deep = 32 }

local MATERIALS: { [string]: Enum.Material } = {
	SmoothPlastic = Enum.Material.SmoothPlastic,
	Neon = Enum.Material.Neon,
	Glass = Enum.Material.Glass,
	Metal = Enum.Material.Metal,
	Fabric = Enum.Material.Fabric,
}
local LIGHTS = { PointLight = true, SpotLight = true, SurfaceLight = true }

local Apply = {}
Apply.__index = Apply

export type Applier = typeof(setmetatable(
	{} :: {
		root: Instance,
		store: Instance,
		history: History,
		owner: string,
		samples: { [string]: MeshPart },
		keys: { [any]: string },
		images: { [string]: any },
	},
	Apply
))

function Apply.new(root: Instance, store: Instance, history: History, owner: string): Applier
	return setmetatable(
		{ root = root, store = store, history = history, owner = owner, samples = {}, keys = {}, images = {} },
		Apply
	)
end

local function array(list: any): boolean
	if type(list) ~= "table" then
		return false
	end
	local count = 0
	for key in list do
		if type(key) ~= "number" then
			return false
		end
		count += 1
	end
	return count == #list
end

local function within(x: any, least: number, most: number): boolean
	return type(x) == "number" and x >= least and x <= most
end

local function numbers(list: any, count: number?): boolean
	if not array(list) or count and #list ~= count then
		return false
	end
	for _, x in list do
		if not within(x, -1e7, 1e7) then
			return false
		end
	end
	return true
end

local function lengths(list: any): boolean
	return numbers(list, 3) and math.min(list[1], list[2], list[3]) >= 0
end

local function unit(list: any): boolean
	return numbers(list, 3) and math.abs(Vector3.new(list[1], list[2], list[3]).Magnitude - 1) < 1e-2
end

local function named(text: any): boolean
	return type(text) == "string"
		and #text > 0
		and #text <= 100
		and utf8.len(text) ~= nil
		and string.find(text, "%c") == nil
end

local function color(text: any): boolean
	return type(text) == "string" and string.match(text, "^%x%x%x%x%x%x$") ~= nil
end

local function listed(list: any, fine: (any) -> boolean): boolean
	if not array(list) then
		return false
	end
	for _, item in list do
		if type(item) ~= "table" or not fine(item) then
			return false
		end
	end
	return true
end

local function turned(b: any): boolean
	if b.right == nil and b.up == nil then
		return true
	end
	return unit(b.right)
		and unit(b.up)
		and math.abs(b.right[1] * b.up[1] + b.right[2] * b.up[2] + b.right[3] * b.up[3]) < 1e-2
end

function Apply.wrong(data: any): string?
	if
		type(data) ~= "table"
		or not named(data.name)
		or type(data.rev) ~= "number"
		or type(data.session) ~= "string"
	then
		return "the model has no name, or one that Roblox does not take"
	end
	if type(data.id) ~= "string" or not string.match(data.id, "^%x+$") or #data.id ~= 16 then
		return "it does not say which script it is from. Use the plugin and the program of the same version"
	end
	for _, name in { "parts", "meshes", "pictures", "groups", "lights", "notes" } do
		if type(data[name]) == "table" and #data[name] > (MOST :: any)[name] then
			return "it has more than " .. (MOST :: any)[name] .. " " .. name
		end
	end
	if not numbers(data.pivot, 3) then
		return "the model has no pivot"
	end
	if not array(data.notes) then
		return "the notes are damaged"
	end
	for _, note in data.notes do
		if type(note) ~= "string" or not utf8.len(note) then
			return "the notes are damaged"
		end
	end
	local paths = { [""] = true }
	if
		not listed(data.groups, function(g)
			if type(g.path) ~= "string" or paths[g.path] or not numbers(g.pivot, 3) then
				return false
			end
			local leaves = string.split(g.path, "/")
			if #leaves > MOST.deep then
				return false
			end
			for _, leaf in leaves do
				if not named(leaf) then
					return false
				end
			end
			paths[g.path] = true
			return true
		end)
	then
		return "a group is damaged"
	end
	local keys = {}
	local total, boxes = 0, 0
	if
		not listed(data.meshes, function(m)
			if
				type(m.key) ~= "string"
				or keys[m.key]
				or not array(m.vertices)
				or not array(m.indices)
				or #m.vertices > VERTICES * 3
				or #m.indices > TRIANGLES * 3
				or #m.vertices % 3 ~= 0
				or #m.indices % 3 ~= 0
				or #m.indices == 0
				or not numbers(m.vertices)
				or not numbers(m.normals, #m.vertices)
			then
				return false
			end
			keys[m.key] = true
			total += #m.vertices + #m.indices
			if total > MOST.numbers then
				return false
			end
			local count = #m.vertices / 3
			if m.uvs ~= nil and not numbers(m.uvs, count * 2) then
				return false
			end
			for _, i in m.indices do
				if not within(i, 0, count - 1) or i % 1 ~= 0 then
					return false
				end
			end
			return true
		end)
	then
		return "a mesh is damaged, or larger than Roblox takes"
	end
	local pictures = data.pictures or {}
	local pixels = 0
	if
		not listed(pictures, function(m)
			pixels += if type(m.width) == "number" and type(m.height) == "number" then m.width * m.height else 0
			return pixels <= MOST.pixels
				and type(m.key) == "string"
				and within(m.width, 1, PIXELS)
				and within(m.height, 1, PIXELS)
				and m.width % 1 == 0
				and m.height % 1 == 0
				and type(m.rgba) == "string"
				and #m.rgba == math.ceil(m.width * m.height * 4 / 3) * 4
		end)
	then
		return "a picture is damaged"
	end
	local names = {}
	if
		not listed(data.parts, function(p)
			if
				not named(p.name)
				or names[p.name]
				or type(p.group) ~= "string"
				or not paths[p.group]
				or type(p.mesh) ~= "number"
				or not data.meshes[p.mesh + 1]
				or p.picture ~= nil and (type(p.picture) ~= "number" or not pictures[p.picture + 1])
			then
				return false
			end
			names[p.name] = true
			boxes += if type(p.boxes) == "table" then #p.boxes else 0
			if boxes > MOST.allBoxes or type(p.boxes) == "table" and #p.boxes > MOST.boxes then
				return false
			end
			return numbers(p.position, 3)
				and lengths(p.size)
				and numbers(p.pivot, 3)
				and color(p.color)
				and type(p.material) == "string"
				and MATERIALS[p.material] ~= nil
				and within(p.transparency, 0, 1)
				and within(p.reflectance, 0, 1)
				and type(p.double) == "boolean"
				and listed(p.boxes, function(b)
					return numbers(b.at, 3) and lengths(b.size) and turned(b)
				end)
		end) or #data.parts == 0
	then
		return "a part is damaged"
	end
	if
		not listed(data.lights, function(l)
			return type(l.part) == "string"
				and names[l.part] ~= nil
				and type(l.kind) == "string"
				and LIGHTS[l.kind] ~= nil
				and numbers(l.position, 3)
				and (if l.kind == "PointLight" then numbers(l.direction, 3) else unit(l.direction))
				and color(l.color)
				and within(l.brightness, 0, 1e6)
				and within(l.range, 0, 1e6)
				and within(l.angle, 0, 360)
		end)
	then
		return "a light is damaged"
	end
	return nil
end

local function vector(list: { number }): Vector3
	return Vector3.new(list[1], list[2], list[3])
end

local function vectors(list: { number }): { Vector3 }
	local out: { Vector3 } = table.create(#list // 3) :: any
	for i = 1, #list, 3 do
		table.insert(out, Vector3.new(list[i], list[i + 1], list[i + 2]))
	end
	return out
end

local function corners(ids: { any }, indices: { number }): { { any } }
	local out: { { any } } = table.create(#indices // 3) :: any
	for i = 1, #indices, 3 do
		local a, b, c = indices[i], indices[i + 1], indices[i + 2]
		if a ~= b and b ~= c and a ~= c then
			table.insert(out, { ids[a + 1], ids[b + 1], ids[c + 1] })
		end
	end
	return out
end

local function build(mesh: Mesh): EditableMesh
	local out = AssetService:CreateEditableMesh() :: EditableMesh?
	if not out then
		error("Studio has no memory left for editable meshes", 0)
	end
	local made = out :: any
	local faces = made:BatchAdd(
		Enum.MeshAttribute.Face,
		corners(made:BatchAdd(Enum.MeshAttribute.Vertex, vectors(mesh.vertices)), mesh.indices)
	)
	made:BatchSetFaceAttributes(
		faces,
		corners(made:BatchAdd(Enum.MeshAttribute.Normal, vectors(mesh.normals)), mesh.indices)
	)
	local uvs = mesh.uvs
	if uvs then
		local list = table.create(#uvs // 2)
		for i = 1, #uvs, 2 do
			table.insert(list, Vector2.new(uvs[i], uvs[i + 1]))
		end
		made:BatchSetFaceAttributes(faces, corners(made:BatchAdd(Enum.MeshAttribute.UV, list), mesh.indices))
	end
	made:RemoveUnused()
	return out :: EditableMesh
end

function Apply.keyOf(self: Applier, part: MeshPart): string?
	local content = part.MeshContent
	if content.SourceType ~= Enum.ContentSourceType.Object then
		return nil
	end
	return self.keys[content.Object]
end

function Apply.prepare(self: Applier, data: Data)
	for _, mesh in data.meshes do
		if not self.samples[mesh.key] then
			local made = build(mesh)
			local sample = AssetService:CreateMeshPartAsync(
				Content.fromObject(made),
				{ CollisionFidelity = Enum.CollisionFidelity.Box }
			)
			self.samples[mesh.key] = sample
			self.keys[made] = mesh.key
		end
	end
	for _, picture in data.pictures or {} do
		if not self.images[picture.key] then
			-- Without it the part has its plain colour.
			pcall(function()
				local size = Vector2.new(picture.width, picture.height)
				local image = AssetService:CreateEditableImage({ Size = size }) :: any
				image:WritePixelsBuffer(
					Vector2.zero,
					size,
					EncodingService:Base64Decode(buffer.fromstring(picture.rgba))
				)
				self.images[picture.key] = image
			end)
		end
	end
end

local function paint(report: Report, part: MeshPart, image: any)
	local now = part.TextureContent
	local kind = now.SourceType
	if kind ~= Enum.ContentSourceType.None and kind ~= Enum.ContentSourceType.Object then
		return
	end
	if image ~= (if kind == Enum.ContentSourceType.Object then now.Object else nil) then
		part.TextureContent = if image then Content.fromObject(image) else Content.none
		report.changes += 1
	end
end

local function close(a: any, b: any): boolean
	if a == b then
		return true
	end
	local kind = typeof(a)
	if kind ~= typeof(b) then
		return false
	end
	if kind == "number" then
		return math.abs(a - b) < 1e-4
	elseif kind == "Vector3" then
		return (a - b).Magnitude < 2e-4
	elseif kind == "Color3" then
		return a:ToHex() == b:ToHex()
	elseif kind == "CFrame" then
		return (a.Position - b.Position).Magnitude < 1e-3
			and (a.RightVector - b.RightVector).Magnitude < 1e-4
			and (a.UpVector - b.UpVector).Magnitude < 1e-4
	end
	return false
end

local function put(report: Report, instance: Instance, values: { [string]: any })
	for name, value in values do
		if not close((instance :: any)[name], value) then
			(instance :: any)[name] = value
			report.changes += 1
		end
	end
end

local function mark(report: Report, instance: Instance, name: string, value: any)
	if not close(instance:GetAttribute(name), value) then
		instance:SetAttribute(name, value)
		report.changes += 1
	end
end

local function drop(report: Report, instance: Instance)
	instance.Parent = nil
	report.changes += 1
end

local function keyFor(kind: string, number: number, name: string): string
	return kind .. "/" .. number .. "/" .. name
end

local function parts(key: string): (string, string)
	local kind, name = string.match(key, "^(%a+)/%d+/(.*)$")
	return kind or "", name or ""
end

local function open(entry: Instance, model: Model): Book
	local book: Book = { entry = entry, refs = {}, mine = {}, claimed = {}, used = {} }
	local clash = {}
	for _, ref in entry:GetChildren() do
		local key = ref:GetAttribute(KEY)
		local value = if ref:IsA("ObjectValue") then ref.Value else nil
		if type(key) == "string" and value and value:IsDescendantOf(model) then
			local other = book.refs[key]
			if clash[key] or other and other.Value ~= value then
				clash[key] = true
				if other then
					book.mine[other.Value :: Instance] = nil
					book.refs[key] = nil
				end
			elseif not other and not book.mine[value] then
				book.refs[key] = ref :: ObjectValue
				book.mine[value] = key
			end
		end
	end
	return book
end

local function held(book: Book, key: string, class: string): any
	local ref = book.refs[key]
	local value = if ref then ref.Value else nil
	return if value and value:IsA(class) then value else nil
end

local function claim(report: Report, book: Book, key: string, instance: Instance)
	local ref = book.refs[key]
	if not ref then
		ref = Instance.new("ObjectValue")
		ref.Name = instance.Name
		ref:SetAttribute(KEY, key)
		ref.Value = instance
		ref.Parent = book.entry
		book.refs[key] = ref
		report.changes += 1
	end
	put(report, ref, { Value = instance })
	book.mine[instance] = key
	book.claimed[instance] = true
	book.used[key] = true
end

local function claimAllOf(report: Report, book: Book, name: string)
	for key, ref in table.clone(book.refs) do
		local kind, of = parts(key)
		if of == name and (kind == "part" or kind == "box" or kind == "light" or kind == "holder") then
			claim(report, book, key, ref.Value :: Instance)
		end
	end
end

local function givenName(key: string): string
	local kind, name = parts(key)
	if kind == "group" then
		return string.match(name, "([^/]+)$") or name
	elseif kind == "box" then
		return name .. "_Box"
	elseif kind == "folder" then
		return "BleednerCollision"
	elseif kind == "light" or kind == "holder" then
		return "BleednerLight"
	end
	return name
end

local function touched(book: Book, instance: Instance, key: string): boolean
	if instance.Name ~= givenName(key) or #instance:GetTags() > 0 then
		return true
	end
	for name in instance:GetAttributes() do
		if string.sub(name, 1, 8) ~= "Bleedner" then
			return true
		end
	end
	for _, child in instance:GetChildren() do
		local inner = book.mine[child]
		local kind = if inner then parts(inner) else ""
		if kind ~= "light" and kind ~= "holder" or touched(book, child, inner) then
			return true
		end
	end
	return false
end

local function frameOf(model: Model, parts: { [string]: MeshPart }, scale: number): CFrame
	local pivot = model:GetAttribute(PIVOT)
	local guesses: { CFrame } =
		{ model:GetPivot() * CFrame.new(-(if typeof(pivot) == "Vector3" then pivot else Vector3.zero) * scale) }
	local frames: { CFrame } = {}
	for _, part in parts do
		local at = part:GetAttribute(AT)
		if typeof(at) == "Vector3" then
			local frame = part.CFrame * CFrame.new(-at * scale)
			table.insert(frames, frame)
			if #guesses < 16 then
				table.insert(guesses, frame)
			end
		end
	end
	local best, most = guesses[1], -1
	for _, guess in guesses do
		local count = 0
		for _, frame in frames do
			if
				(guess.Position - frame.Position).Magnitude < 0.02
				and guess.UpVector:Dot(frame.UpVector) > 0.99999
				and guess.RightVector:Dot(frame.RightVector) > 0.99999
			then
				count += 1
			end
		end
		if count > most then
			best, most = guess, count
		end
	end
	return best
end

local function settle(report: Report, model: Model, frame: CFrame, pivot: Vector3, scale: number)
	local old = model:GetAttribute(PIVOT)
	local target = frame * CFrame.new(pivot * scale)
	if typeof(old) ~= "Vector3" then
		model.WorldPivot = target
		report.changes += 1
	elseif not model.PrimaryPart and close(model.WorldPivot, frame * CFrame.new(old * scale)) then
		put(report, model, { WorldPivot = target })
	end
	mark(report, model, PIVOT, pivot)
end

local function groupsIn(
	report: Report,
	book: Book,
	model: Model,
	data: Data,
	frame: CFrame,
	scale: number
): { [string]: Instance }
	local wanted: { Group } = table.clone(data.groups)
	table.sort(wanted, function(a: Group, b: Group)
		return #a.path < #b.path
	end)
	local out: { [string]: Instance } = { [""] = model }
	for _, g in wanted do
		local key = keyFor("group", 0, g.path)
		local found = held(book, key, "Model")
		if not found then
			found = Instance.new("Model")
			found.Name = givenName(key)
			found.Parent = out[string.match(g.path, "^(.*)/[^/]+$") or ""] or model
			report.changes += 1
		end
		claim(report, book, key, found)
		out[g.path] = found
		settle(report, found, frame, vector(g.pivot), scale)
	end
	return out
end

local function sized(list: { number }, scale: number): Vector3
	return (vector(list) * scale):Max(Vector3.one * 0.001):Min(Vector3.one * 2048)
end

local function boxesIn(
	report: Report,
	book: Book,
	model: Model,
	data: Data,
	meshes: { [string]: MeshPart },
	frame: CFrame,
	scale: number
)
	local home = keyFor("folder", 0, "")
	for _, p in data.parts do
		for n, b in if meshes[p.name] then p.boxes else {} do
			local folder = held(book, home, "Folder")
			if not folder then
				folder = Instance.new("Folder")
				folder.Name = givenName(home)
				folder.Parent = model
				report.changes += 1
			end
			claim(report, book, home, folder)
			local key = keyFor("box", n, p.name)
			local box = held(book, key, "Part")
			if not box then
				box = Instance.new("Part")
				box.Name = givenName(key)
				box.Anchored = true
				box.Transparency = 1
				box.CastShadow = false
				box.Parent = folder
				report.changes += 1
			end
			claim(report, book, key, box)
			local at = CFrame.new(vector(b.at) * scale)
			if b.right and b.up then
				local right, up = vector(b.right), vector(b.up)
				at = CFrame.fromMatrix(at.Position, right, up, right:Cross(up))
			end
			put(report, box, { Size = sized(b.size, scale), CFrame = frame * at })
		end
	end
end

local function face(direction: Vector3): Enum.NormalId
	if math.abs(direction.Y) > 0.5 then
		return if direction.Y > 0 then Enum.NormalId.Top else Enum.NormalId.Bottom
	elseif math.abs(direction.X) > 0.5 then
		return if direction.X > 0 then Enum.NormalId.Right else Enum.NormalId.Left
	end
	return if direction.Z > 0 then Enum.NormalId.Back else Enum.NormalId.Front
end

local function shine(
	report: Report,
	book: Book,
	mesh: MeshPart,
	n: number,
	light: LightData,
	part: PartData,
	scale: number
)
	local key, holderKey = keyFor("light", n, part.name), keyFor("holder", n, part.name)
	local flat = light.kind == "SurfaceLight"
	local lamp = held(book, key, light.kind)
	local holder = if flat then nil else held(book, holderKey, "Attachment")
	if lamp and lamp.Parent ~= (if flat then mesh else holder) then
		lamp = nil
	end
	if not flat and not lamp then
		holder = Instance.new("Attachment")
		holder.Name = givenName(holderKey)
		holder.Parent = mesh
	end
	local isNew = lamp == nil
	if not lamp then
		lamp = Instance.new(light.kind) :: any
		lamp.Name = givenName(key)
		lamp.Shadows = false
		lamp.Parent = if flat then mesh else holder
		report.changes += 1
	end
	if holder then
		claim(report, book, holderKey, holder)
	end
	claim(report, book, key, lamp)
	local said = table.concat({
		light.color,
		light.brightness,
		light.range,
		light.angle,
		table.concat(light.position, " "),
		table.concat(light.direction, " "),
		table.concat(part.position, " "),
		scale,
	}, " ")
	if not isNew and lamp:GetAttribute(LIGHT) == said then
		return
	end
	mark(report, lamp, LIGHT, said)
	put(
		report,
		lamp,
		{ Color = Color3.fromHex(light.color), Brightness = light.brightness, Range = light.range * scale }
	)
	local direction = vector(light.direction)
	if flat then
		put(report, lamp, { Face = face(direction), Angle = light.angle })
		return
	end
	local spot = (vector(light.position) - vector(part.position)) * scale
	local at = CFrame.new(spot)
	if light.kind == "SpotLight" then
		local back = -direction.Unit
		local side = (if math.abs(back.Y) > 0.9 then Vector3.xAxis else Vector3.yAxis):Cross(back).Unit
		at = CFrame.fromMatrix(spot, side, back:Cross(side), back)
		put(report, lamp, { Face = Enum.NormalId.Front, Angle = light.angle })
	end
	put(report, holder, { CFrame = at })
end

local function lightsIn(report: Report, book: Book, data: Data, meshes: { [string]: MeshPart }, scale: number)
	local byName: { [string]: PartData } = {}
	for _, p in data.parts do
		byName[p.name] = p
	end
	local counts: { [string]: number } = {}
	for _, light in data.lights do
		local mesh = meshes[light.part]
		if mesh then
			local n = (counts[light.part] or 0) + 1
			counts[light.part] = n
			shine(report, book, mesh, n, light, byName[light.part], scale)
		end
	end
end

local function rename(report: Report, book: Book, from: string, to: string)
	for key, ref in table.clone(book.refs) do
		local kind, name = parts(key)
		local other = string.gsub(key, "/.*$", "") .. "/" .. (string.match(key, "/(%d+)/") or "0") .. "/" .. to
		if name == from and kind ~= "group" and kind ~= "folder" and not book.refs[other] then
			local value = ref.Value :: Instance
			if value.Name == givenName(key) then
				put(report, value, { Name = givenName(other) })
			end
			mark(report, ref, KEY, other)
			book.refs[key] = nil
			book.refs[other] = ref
			book.mine[value] = other
		end
	end
end

local function renames(report: Report, book: Book, data: Data, scale: number)
	local wanted = {}
	for _, p in data.parts do
		wanted[p.name] = true
	end
	for _, p in data.parts do
		if not held(book, keyFor("part", 0, p.name), "MeshPart") then
			local alike = {}
			for instance, key in book.mine do
				local kind, name = parts(key)
				if
					kind == "part"
					and not wanted[name]
					and close(instance:GetAttribute(AT), vector(p.position))
					and close((instance :: BasePart).Size, sized(p.size, scale))
				then
					table.insert(alike, name)
				end
			end
			if #alike == 1 then
				rename(report, book, alike[1], p.name)
			end
		end
	end
end

local function hasOwnMesh(part: MeshPart): boolean
	local content = part.MeshContent
	local uri = if content.SourceType == Enum.ContentSourceType.Uri then content.Uri else nil
	return uri ~= nil and (string.find(uri, "^rbxassetid://%d") ~= nil or string.find(uri, "^https?://") ~= nil)
end

local KEPT = { "TextureContent", "RenderFidelity", "CollisionFidelity", "FluidFidelity" }

local function shape(report: Report, part: MeshPart, sample: MeshPart)
	local before = {}
	for _, name in KEPT do
		before[name] = (part :: any)[name]
	end
	part:ApplyMesh(sample)
	for name, value in before do
		if (part :: any)[name] ~= value then
			pcall(function()
				(part :: any)[name] = value
			end)
		end
	end
	report.changes += 1
end

local function said(names: { string }): string
	table.sort(names)
	local out = table.concat(names, ", ", 1, math.min(#names, 5))
	return if #names > 5 then out .. " and " .. (#names - 5) .. " more" else out
end

local function sweep(report: Report, book: Book, model: Model): { string }
	local left: { [string]: { Instance } } = {}
	for instance, key in book.mine do
		if not book.claimed[instance] then
			local kind = parts(key)
			left[kind] = left[kind] or {}
			table.insert(left[kind], instance)
		end
	end
	local stays = {}
	for _, kind in { "part", "light", "holder", "box", "group", "folder" } do
		local some = left[kind] or {}
		table.sort(some, function(a: Instance, b: Instance)
			return #book.mine[a] > #book.mine[b]
		end)
		for _, instance in some do
			if not book.claimed[instance] and instance:IsDescendantOf(model) then
				local key = book.mine[instance]
				if touched(book, instance, key) then
					if kind ~= "group" and kind ~= "folder" then
						table.insert(stays, instance.Name)
					end
					if kind == "part" then
						local _, name = parts(key)
						claimAllOf(report, book, name)
					elseif not book.used[key] then
						claim(report, book, key, instance)
					end
				else
					if kind == "part" then
						report.removed += 1
					end
					drop(report, instance)
				end
			end
		end
	end
	for _, ref in book.entry:GetChildren() do
		local key = ref:GetAttribute(KEY)
		if type(key) == "string" and not (book.used[key] and book.refs[key] == ref) then
			drop(report, ref)
		end
	end
	return stays
end

local function refresh(self: Applier, report: Report, entry: Instance, model: Model, data: Data, start: CFrame?)
	local scale = model:GetScale()
	local book = open(entry, model)
	local known: { [string]: MeshPart } = {}
	for instance, key in book.mine do
		local kind, name = parts(key)
		if kind == "part" and instance:IsA("MeshPart") then
			known[name] = instance
		end
	end
	local frame = start or frameOf(model, known, scale)
	renames(report, book, data, scale)
	settle(report, model, frame, vector(data.pivot), scale)
	local groups = groupsIn(report, book, model, data, frame, scale)
	local meshes: { [string]: MeshPart } = {}
	local fresh: { [string]: boolean } = {}
	local given = {}
	for _, p in data.parts do
		local key = keyFor("part", 0, p.name)
		local part: MeshPart? = held(book, key, "MeshPart")
		if part and hasOwnMesh(part) then
			claimAllOf(report, book, p.name)
			table.insert(given, part.Name)
			continue
		end
		local home = groups[p.group] or model
		local at = vector(p.position)
		local sample = self.samples[data.meshes[p.mesh + 1].key]
		local mesh: MeshPart
		if part then
			mesh = part
			if self:keyOf(mesh) ~= data.meshes[p.mesh + 1].key then
				shape(report, mesh, sample)
			end
		else
			mesh = Instance.new("MeshPart")
			mesh.Name = p.name
			mesh.Anchored = true
			mesh.CanCollide = false
			mesh:ApplyMesh(sample)
			fresh[p.name] = true
			report.added += 1
			report.changes += 1
		end
		mark(report, mesh, PART, p.name)
		mark(report, mesh, AT, at)
		put(report, mesh, {
			Size = sized(p.size, scale),
			CFrame = frame * CFrame.new(at * scale),
			PivotOffset = CFrame.new((vector(p.pivot) - at) * scale),
			Color = Color3.fromHex(p.color),
			Material = MATERIALS[p.material],
			Transparency = p.transparency,
			Reflectance = p.reflectance,
			DoubleSided = p.double,
		})
		local picture = if p.picture and data.pictures then data.pictures[p.picture + 1] else nil
		paint(report, mesh, if picture then self.images[picture.key] else nil)
		local above = mesh.Parent
		local placed = if above then book.mine[above] else nil
		if above ~= home and (above == nil or above == model or placed and parts(placed) == "group") then
			mesh.Parent = home
			report.changes += 1
		end
		claim(report, book, key, mesh)
		meshes[p.name] = mesh
	end
	local copied = {}
	if not start and next(fresh) then
		for _, d in model:GetDescendants() do
			local name = d:GetAttribute(PART)
			if type(name) == "string" and fresh[name] and not book.mine[d] and not table.find(copied, name) then
				table.insert(copied, name)
			end
		end
	end
	boxesIn(report, book, model, data, meshes, frame, scale)
	lightsIn(report, book, data, meshes, scale)
	local stays = sweep(report, book, model)
	if #stays > 0 then
		table.insert(
			report.notes,
			"No longer in the script, but changed by you, so it stays: "
				.. said(stays)
				.. ". Delete it if you do not need it"
		)
	end
	if #given > 0 then
		table.insert(report.notes, "Has a mesh asset of yours, so it stays as it is: " .. said(given))
	end
	if #copied > 0 then
		table.insert(
			report.notes,
			"The part that Bleedner made is gone, and what is there may be your copy. It stays, and a new part was added: "
				.. said(copied)
		)
	end
end

local function entriesIn(self: Applier, key: string): { ObjectValue }
	local out = {}
	for _, folder in self.store:GetChildren() do
		if folder:GetAttribute(STORE) then
			for _, entry in folder:GetChildren() do
				if entry:IsA("ObjectValue") and entry:GetAttribute(SCRIPT) == key then
					table.insert(out, entry)
				end
			end
		end
	end
	return out
end

local function modelOf(entry: ObjectValue): Model?
	local value = entry.Value
	return if value and value:IsA("Model") and value:IsDescendantOf(game) then value else nil
end

local function entryFor(self: Applier, report: Report, key: string, name: string): (ObjectValue, Model?)
	local alive: ObjectValue? = nil
	local clash = false
	local all = entriesIn(self, key)
	for _, entry in all do
		local model = modelOf(entry)
		if model then
			clash = clash or alive ~= nil and modelOf(alive) ~= model
			alive = alive or entry
		end
	end
	if alive and not clash then
		return alive, modelOf(alive)
	end
	for _, entry in all do
		drop(report, entry)
	end
	local folder: Instance? = nil
	for _, child in self.store:GetChildren() do
		if child:GetAttribute(STORE) and not folder then
			folder = child
		end
	end
	if not folder then
		folder = Instance.new("Folder")
		local made = folder :: Instance
		made.Name = "BleednerSync"
		made:SetAttribute(STORE, true)
		made.Parent = self.store
	end
	local entry = Instance.new("ObjectValue")
	entry.Name = name
	entry:SetAttribute(SCRIPT, key)
	entry.Parent = folder
	return entry, nil
end

local function strangers(self: Applier, report: Report, key: string, name: string)
	local copies, others = false, false
	for _, d in self.root:GetDescendants() do
		if d:IsA("Model") then
			local from = d:GetAttribute(SCRIPT)
			copies = copies or from == key
			others = others or from ~= nil and from ~= key and d:GetAttribute(NAME) == name
		end
	end
	if copies then
		table.insert(
			report.notes,
			"The model that Bleedner made from this script is gone, and what is there may be your copy. It stays, and a new model was added"
		)
	end
	if others then
		table.insert(
			report.notes,
			"Another model named "
				.. name
				.. " is here from another script, place on the disk or person. It stays as it is, and a new model was added"
		)
	end
end

function Apply.apply(self: Applier, data: Data, spot: CFrame): Report?
	local step = self.history:TryBeginRecording("Bleedner sync", "Update " .. data.name .. " from Bleedner")
	if not step then
		return nil
	end
	local report: Report = { model = nil :: any, created = false, added = 0, removed = 0, changes = 0, notes = {} }
	local fine, problem = pcall(function()
		local key = data.id .. "-" .. self.owner
		local entry, model = entryFor(self, report, key, data.name)
		if model then
			mark(report, model, SCRIPT, key)
			mark(report, model, NAME, data.name)
			refresh(self, report, entry, model, data)
			report.model = model
		else
			strangers(self, report, key, data.name)
			local made = Instance.new("Model")
			made.Name = data.name
			made:SetAttribute(SCRIPT, key)
			made:SetAttribute(NAME, data.name)
			report.created = true
			report.changes += 1
			refresh(self, report, entry, made, data, spot * CFrame.new(-vector(data.pivot)))
			made.Parent = self.root
			entry.Value = made
			report.model = made
		end
	end)
	self.history:FinishRecording(
		step,
		if fine and report.changes > 0
			then Enum.FinishRecordingOperation.Commit
			else Enum.FinishRecordingOperation.Cancel
	)
	if not fine then
		error(problem, 0)
	end
	local used = {}
	for _, mesh in data.meshes do
		used[mesh.key] = true
	end
	for made, key in self.keys do
		if not used[key] then
			self.keys[made] = nil
			self.samples[key] = nil
		end
	end
	local seen = {}
	for _, picture in data.pictures or {} do
		seen[picture.key] = true
	end
	for key in self.images do
		if not seen[key] then
			self.images[key] = nil
		end
	end
	return report
end

return Apply
