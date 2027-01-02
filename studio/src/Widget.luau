--!strict
export type Colors = (item: Enum.StudioStyleGuideColor) -> Color3
export type Told = { text: string, bad: boolean, notes: { string } }
export type Widget = {
	port: TextBox,
	button: TextButton,
	paint: () -> (),
	show: (told: Told, connected: boolean) -> (),
}

local KEEP =
	"This is a live preview. It is not saved with the place. To keep the model, export it with bleedner eval --roblox and import that file."
local Guide = Enum.StudioStyleGuideColor

return function(parent: Instance, colors: Colors): Widget
	local painted: { { object: any, property: string, item: Enum.StudioStyleGuideColor } } = {}
	local function make(
		class: string,
		values: { [string]: any },
		look: { [string]: Enum.StudioStyleGuideColor },
		home: Instance
	): any
		local object = Instance.new(class) :: any
		for name, value in values do
			object[name] = value
		end
		for property, item in look do
			table.insert(painted, { object = object, property = property, item = item })
			object[property] = colors(item)
		end
		object.Parent = home
		return object
	end
	local function line(order: number, home: Instance): TextLabel
		return make("TextLabel", {
			LayoutOrder = order,
			Size = UDim2.new(1, 0, 0, 0),
			AutomaticSize = Enum.AutomaticSize.Y,
			BackgroundTransparency = 1,
			Font = Enum.Font.SourceSans,
			TextSize = 16,
			TextWrapped = true,
			TextXAlignment = Enum.TextXAlignment.Left,
			TextYAlignment = Enum.TextYAlignment.Top,
			Text = "",
		}, { TextColor3 = Guide.MainText }, home)
	end
	local function divider(order: number, home: Instance)
		make(
			"Frame",
			{ LayoutOrder = order, Size = UDim2.new(1, 0, 0, 1), BorderSizePixel = 0 },
			{ BackgroundColor3 = Guide.Border },
			home
		)
	end

	local page = make("ScrollingFrame", {
		Size = UDim2.fromScale(1, 1),
		BorderSizePixel = 0,
		CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 6,
	}, { BackgroundColor3 = Guide.MainBackground, ScrollBarImageColor3 = Guide.ScrollBar }, parent)
	make("UIPadding", {
		PaddingTop = UDim.new(0, 8),
		PaddingBottom = UDim.new(0, 8),
		PaddingLeft = UDim.new(0, 10),
		PaddingRight = UDim.new(0, 10),
	}, {}, page)
	make("UIListLayout", { Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }, {}, page)

	local row = make("Frame", { LayoutOrder = 1, Size = UDim2.new(1, 0, 0, 26), BackgroundTransparency = 1 }, {}, page)
	make("TextLabel", {
		Size = UDim2.new(0, 40, 1, 0),
		BackgroundTransparency = 1,
		Font = Enum.Font.SourceSans,
		TextSize = 16,
		TextXAlignment = Enum.TextXAlignment.Left,
		Text = "Port",
	}, { TextColor3 = Guide.MainText }, row)
	local port = make("TextBox", {
		Position = UDim2.fromOffset(40, 0),
		Size = UDim2.new(1, -140, 1, 0),
		BorderMode = Enum.BorderMode.Inset,
		ClearTextOnFocus = false,
		Font = Enum.Font.SourceSans,
		TextSize = 16,
		Text = "",
	}, { BackgroundColor3 = Guide.InputFieldBackground, BorderColor3 = Guide.Border, TextColor3 = Guide.MainText }, row)
	local button = make("TextButton", {
		AnchorPoint = Vector2.new(1, 0),
		Position = UDim2.fromScale(1, 0),
		Size = UDim2.new(0, 92, 1, 0),
		BorderMode = Enum.BorderMode.Inset,
		Font = Enum.Font.SourceSans,
		TextSize = 16,
		Text = "Connect",
	}, { BackgroundColor3 = Guide.Button, BorderColor3 = Guide.Border, TextColor3 = Guide.MainText }, row)
	divider(2, page)
	local status = line(3, page)
	local notes = line(4, page)
	divider(5, page)
	local keep = line(6, page)
	keep.Text = KEEP

	local bad = false
	local function paint()
		for _, p in painted do
			p.object[p.property] = colors(p.item)
		end
		status.TextColor3 = colors(if bad then Guide.ErrorText else Guide.MainText)
		notes.TextColor3 = colors(Guide.SubText)
		keep.TextColor3 = colors(Guide.SubText)
	end
	local function show(told: Told, connected: boolean)
		bad = told.bad
		status.Text = if told.bad then "Error: " .. told.text else told.text
		notes.Text = table.concat(told.notes, "\n\n")
		notes.Visible = #told.notes > 0
		button.Text = if connected then "Disconnect" else "Connect"
		port.TextEditable = not connected
		port.TextTransparency = if connected then 0.4 else 0
		paint()
	end
	paint()
	return { port = port, button = button, paint = paint, show = show }
end
