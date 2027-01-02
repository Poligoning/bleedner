--!strict
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")
local Selection = game:GetService("Selection")
local ServerStorage = game:GetService("ServerStorage")

if not RunService:IsEdit() then
	return
end

local Apply = require(script.Apply)
local Link = require(script.Link)
local Widget = require(script.Widget)

local PORT = 34873
local EVERY = 0.3

local toolbar = plugin:CreateToolbar("Bleedner")
local opener =
	toolbar:CreateButton("BleednerSync", "Show a Bleedner script here and follow its changes", "", "Bleedner")
opener.ClickableWhenViewportHidden = true

local gui = plugin:CreateDockWidgetPluginGuiAsync(
	"BleednerSync",
	DockWidgetPluginGuiInfo.new(Enum.InitialDockState.Right, false, false, 300, 260, 240, 160)
)
gui.Title = "Bleedner"
gui.Name = "BleednerSync"

local studio = (settings() :: any).Studio
local widget = Widget(gui, function(item)
	return studio.Theme:GetColor(item)
end)
local owner = plugin:GetSetting("BleednerOwner")
for _ = 1, 3 do
	-- With two Studios open this can give nothing for a moment, and another name would orphan the models.
	if type(owner) ~= "string" then
		task.wait(0.1)
		owner = plugin:GetSetting("BleednerOwner")
	end
end
if type(owner) ~= "string" then
	owner = string.lower(string.sub(HttpService:GenerateGUID(false), -12))
	plugin:SetSetting("BleednerOwner", owner)
end
local applier = Apply.new(workspace, ServerStorage, ChangeHistoryService, owner)
local link: Link.Linked? = nil

local saved = plugin:GetSetting("BleednerPort")
widget.port.Text = tostring(if type(saved) == "number" then saved else PORT)
widget.show({ text = "Run bleedner sync model.pipe, then connect.", bad = false, notes = {} }, false)

local function ask(url: string, timeout: number?): Link.Reply
	return HttpService:RequestAsync({ Url = url, Method = "GET", Timeout = timeout } :: any) :: any
end

local function spot(): CFrame
	local camera = workspace.CurrentCamera
	local hit = if camera then workspace:Raycast(camera.CFrame.Position, camera.CFrame.LookVector * 500) else nil
	return if hit then CFrame.new(hit.Position) else CFrame.identity
end

local function done(report: Apply.Report)
	if report.created then
		Selection:Set({ report.model })
	end
end

local function disconnect(text: string)
	if link then
		link.alive = false
		link = nil
	end
	widget.show({ text = text, bad = false, notes = {} }, false)
end

local function connect()
	local port = tonumber(widget.port.Text)
	if not port or port % 1 ~= 0 or port < 1024 or port > 65535 then
		widget.show(
			{ text = "The port is a number from 1024 to 65535, the one bleedner sync says.", bad = true, notes = {} },
			false
		)
		return
	end
	plugin:SetSetting("BleednerPort", port)
	local mine = Link.new(port, ask, applier, Apply.wrong, spot, done)
	link = mine
	widget.show(mine.told, true)
	task.spawn(function()
		while mine.alive do
			local told = mine:turn()
			if mine.alive then
				widget.show(told, true)
				task.wait(EVERY)
			end
		end
	end)
end

widget.button.Activated:Connect(function()
	if link then
		disconnect("Disconnected. The model stays as it is.")
	else
		connect()
	end
end)
opener.Click:Connect(function()
	gui.Enabled = not gui.Enabled
end)
gui:GetPropertyChangedSignal("Enabled"):Connect(function()
	opener:SetActive(gui.Enabled)
end)
opener:SetActive(gui.Enabled)
studio.ThemeChanged:Connect(widget.paint)
plugin.Unloading:Connect(function()
	if link then
		link.alive = false
	end
end)
