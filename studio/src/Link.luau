--!strict
local HttpService = game:GetService("HttpService")

export type Reply = { Success: boolean, StatusCode: number, Body: string }
export type Ask = (url: string, timeout: number?) -> Reply
export type Told = { text: string, bad: boolean, notes: { string } }

local Link = {}
Link.__index = Link

export type Linked = typeof(setmetatable(
	{} :: {
		address: string,
		ask: Ask,
		applier: any,
		wrong: (any) -> string?,
		spot: () -> CFrame,
		done: (any) -> (),
		alive: boolean,
		shown: string,
		failure: string,
		held: any,
		told: Told,
	},
	Link
))

function Link.new(
	port: number,
	ask: Ask,
	applier: any,
	wrong: (any) -> string?,
	spot: () -> CFrame,
	done: (any) -> ()
): Linked
	return setmetatable({
		address = "http://127.0.0.1:" .. port,
		ask = ask,
		applier = applier,
		wrong = wrong,
		spot = spot,
		done = done,
		alive = true,
		shown = "",
		failure = "",
		held = nil,
		told = { text = "Connecting", bad = false, notes = {} },
	}, Link)
end

local function tell(self: Linked, text: string, bad: boolean, notes: { string }?): Told
	-- What answers may say anything, and a label with megabytes of it stops Studio.
	text = string.sub(text, 1, (utf8.len(text) and utf8.offset(text, 1000) or 1001) - 1)
	self.told = { text = text, bad = bad, notes = notes or self.told.notes }
	return self.told
end

local function get(self: Linked, path: string, timeout: number?): (any, string?)
	local sent, reply = pcall(self.ask, self.address .. path, timeout)
	if not sent then
		return nil, "No answer at " .. self.address .. ": " .. tostring(reply)
	end
	local read, value = pcall(function()
		return HttpService:JSONDecode((reply :: Reply).Body)
	end)
	if not read or type(value) ~= "table" then
		return nil, "What answers at " .. self.address .. " is not bleedner sync"
	end
	if not (reply :: Reply).Success then
		return nil,
			if type(value.error) == "string" then value.error else "The server said " .. (reply :: Reply).StatusCode
	end
	return value, nil
end

function Link.turn(self: Linked): Told
	local state, problem = get(self, "/v1/state", 10)
	if not state then
		return tell(self, problem :: string, true)
	end
	if
		state.program ~= "bleedner"
		or type(state.name) ~= "string"
		or type(state.rev) ~= "number"
		or type(state.session) ~= "string"
		or type(state.error) ~= "string"
	then
		return tell(self, "What answers at " .. self.address .. " is not bleedner sync", true)
	end
	if state.version ~= 1 then
		return tell(self, "This plugin is for another version of Bleedner. Build it again from the folder studio", true)
	end
	local id = state.session .. " " .. state.rev
	if state.rev > 0 and self.shown ~= id then
		local data, missing = self.held, nil
		if not data or data.session ~= state.session or data.rev ~= state.rev then
			data, missing = get(self, "/v1/model?rev=" .. state.rev)
		end
		self.held = nil
		if not data then
			return tell(self, missing :: string, true)
		end
		if
			type(data.session) == "string"
			and type(data.rev) == "number"
			and (data.session ~= state.session or data.rev ~= state.rev)
		then
			return tell(self, self.told.text, self.told.bad)
		end
		local wrong = self.wrong(data)
		if wrong then
			self.shown = id
			self.failure = "The model could not be read: " .. wrong
			return tell(self, self.failure, true)
		end
		local fine, report = pcall(function()
			self.applier:prepare(data)
			if self.alive then
				return self.applier:apply(data, self.spot())
			end
			return nil
		end)
		if not self.alive then
			return self.told
		end
		if not fine then
			self.shown = id
			self.failure = "The model could not be shown: " .. tostring(report)
			return tell(self, self.failure, true)
		end
		if not report then
			self.held = data
			return tell(self, "Studio takes no changes now. Stop the playtest to go on", true)
		end
		self.shown = id
		self.failure = ""
		local notes = table.clone(report.notes)
		table.move(data.notes, 1, #data.notes, #notes + 1, notes)
		tell(self, "", false, notes)
		self.done(report)
	end
	if state.error ~= "" then
		return tell(self, state.error, true)
	end
	if self.failure ~= "" then
		return tell(self, self.failure, true)
	end
	if state.rev == 0 then
		return tell(self, "Waiting for " .. state.name, false)
	end
	return tell(self, "Showing " .. state.name .. ", revision " .. state.rev .. (if state.busy then ", and working on the next" else ""), false)
end

return Link
