-- Exile Delta 2: PoB(Path of Building Community) headless bootstrap.
-- Based on PoB's src/HeadlessWrapper.lua. Runs inside lupa's LuaJIT.
-- Python sets before loading: _ES_SRC, _ES_USER, _ES_INFLATE(data), _ES_DEFLATE(data), _ES_LOG(msg), _ES_TIME()

local callbackTable = { }
local mainObject
function runCallback(name, ...)
	if callbackTable[name] then
		return callbackTable[name](...)
	elseif mainObject and mainObject[name] then
		return mainObject[name](mainObject, ...)
	end
end
function SetCallback(name, func) callbackTable[name] = func end
function GetCallback(name) return callbackTable[name] end
function SetMainObject(obj) mainObject = obj end

local imageHandleClass = { }
imageHandleClass.__index = imageHandleClass
function NewImageHandle() return setmetatable({ }, imageHandleClass) end
function imageHandleClass:Load(fileName, ...) self.valid = true end
function imageHandleClass:Unload() self.valid = false end
function imageHandleClass:IsValid() return self.valid end
function imageHandleClass:SetLoadingPriority(pri) end
function imageHandleClass:ImageSize() return 1, 1 end

function RenderInit(flag, ...) end
function GetScreenSize() return 1920, 1080 end
function GetScreenScale() return 1 end
function GetVirtualScreenSize() return GetScreenSize() end
function GetDPIScaleOverridePercent() return 1 end
function SetDPIScaleOverridePercent(scale) end
function SetClearColor(r, g, b, a) end
function SetDrawLayer(layer, subLayer) end
function SetViewport(x, y, width, height) end
function SetDrawColor(r, g, b, a) end
function DrawImage(...) end
function DrawImageQuad(...) end
function DrawString(...) end
function DrawStringWidth(height, font, text) return 1 end
function DrawStringCursorIndex(height, font, text, cursorX, cursorY) return 0 end
function StripEscapes(text) return text:gsub("%^%d",""):gsub("%^x%x%x%x%x%x%x","") end
function GetAsyncCount() return 0 end
function NewFileSearch() end
function SetWindowTitle(title) end
function GetCursorPos() return 0, 0 end
function SetCursorPos(x, y) end
function ShowCursor(doShow) end
function IsKeyDown(keyName) end
function Copy(text) end
function Paste() end
function Deflate(data) return _ES_DEFLATE(data) end
function Inflate(data) return _ES_INFLATE(data) end
function GetTime() return _ES_TIME() end
function GetScriptPath() return _ES_SRC end
function GetRuntimePath() return _ES_SRC end
function GetUserPath() return _ES_USER end
function MakeDir(path) end
function RemoveDir(path) end
function SetWorkDir(path) end
function GetWorkDir() return _ES_SRC end
function LaunchSubScript(scriptText, funcList, subList, ...) end
function AbortSubScript(ssID) end
function IsSubScriptRunning(ssID) end
-- PoB 2.68+ 는 자체 LuaJIT 의 복합 대입(a += 1, s ..= "x")을 씀 → 여기 LuaJIT 은 문법 오류
-- 그냥 읽어 보고 실패할 때만 그 줄들을 a = a + (1) 꼴로 바꿔서 다시 읽음
local function es_desugar_line(line)
	local ind, lhs, op, rhs = line:match("^(%s*)([%a_][%w_%.%[%]\"']*)%s*([%+%-%*/%%%^])=%s*([^=].-)%s*$")
	if not ind then
		ind, lhs, rhs = line:match("^(%s*)([%a_][%w_%.%[%]\"']*)%s*%.%.=%s*([^=].-)%s*$")
		op = ".."
	end
	if not ind then return line end
	local code, comment = rhs:match("^(.-)%s*(%-%-[^\"']*)$")
	if code and code ~= "" then rhs = code else comment = nil end
	return ind .. lhs .. " = " .. lhs .. " " .. op .. " (" .. rhs .. ")" .. (comment and (" " .. comment) or "")
end
-- PoB2 0.24+ 는 한 줄 안에서도 씀 (if a then d += 1 elseif b then d -= 1 end)
-- → then/else/elseif/do/end 로 조각내서 조각마다 위 변환 (줄 전체가 대입이면 위에서 이미 처리)
local SPLIT_KW = { ["then"] = true, ["else"] = true, ["elseif"] = true, ["do"] = true, ["end"] = true }
local function es_desugar_inline(line)
	local whole = es_desugar_line(line)
	if whole ~= line then return whole end
	if not (line:find("[%+%-%*/%%%^]=") or line:find("..=", 1, true)) then return line end
	local out, pos, segStart = {}, 1, 1
	while true do
		local s, e = line:find("[%a_][%w_]*", pos)
		if not s then break end
		if SPLIT_KW[line:sub(s, e)] then
			out[#out + 1] = es_desugar_line(line:sub(segStart, s - 1)) .. (line:sub(segStart, s - 1):match("%s*$") or "")
			out[#out + 1] = line:sub(s, e)
			segStart = e + 1
		end
		pos = e + 1
	end
	out[#out + 1] = es_desugar_line(line:sub(segStart))
	return table.concat(out)
end
-- PoB2 0.24+ 는 짧은 함수 |a, b| -> 식 도 씀 → function(a, b) return 식 end
-- 식은 같은 깊이의 , ; 나 닫는 괄호, 줄 끝에서 끝남
local CLOSE = { [")"] = true, ["]"] = true, ["}"] = true }
local OPEN = { ["("] = true, ["["] = true, ["{"] = true }
local function es_desugar_lambda(line)
	for _ = 1, 10 do
		local s, e, params = line:find("|([%w_,%s%.]*)|%s*%->%s*")
		if not s then break end
		local i, depth, len = e + 1, 0, #line
		while i <= len do
			local ch = line:sub(i, i)
			if ch == "\"" or ch == "'" then
				local j = i + 1
				while j <= len and line:sub(j, j) ~= ch do
					if line:sub(j, j) == "\\" then j = j + 1 end
					j = j + 1
				end
				i = j
			elseif line:sub(i, i + 1) == "--" then
				break
			elseif OPEN[ch] then depth = depth + 1
			elseif CLOSE[ch] then
				if depth == 0 then break end
				depth = depth - 1
			elseif (ch == "," or ch == ";") and depth == 0 then
				break
			end
			i = i + 1
		end
		local expr = line:sub(e + 1, i - 1)
		local trail = expr:match("%s*$")
		expr = expr:sub(1, #expr - #trail)
		line = line:sub(1, s - 1) .. "function(" .. params .. ") return " .. expr .. " end" .. trail .. line:sub(i)
	end
	return line
end
-- PoB 2.69+ 는 안전 탐색(a?.b, (x)?.:lower())도 씀 → es_sn / es_sm 호출로 바꿔서 읽음
function es_sn(o, k)
	if o == nil then return nil end
	return o[k]
end
function es_sm(o, k, ...)
	if o == nil then return nil end
	return o[k](o, ...)
end
local SAFE_KW = { ["and"] = true, ["or"] = true, ["not"] = true, ["return"] = true, ["then"] = true, ["do"] = true,
	["else"] = true, ["elseif"] = true, ["in"] = true, ["if"] = true, ["while"] = true, ["until"] = true, ["local"] = true }
local OPEN_OF = { [")"] = "(", ["]"] = "[", ["}"] = "{" }
local CLOSE_OF = { ["("] = ")", ["["] = "]", ["{"] = "}" }
-- ?. 앞의 피연산자 시작 위치를 거꾸로 찾음: 이름, .이름, :이름, [..], (..) 이 이어진 덩어리
local function es_operand_start(line, q)
	local j, start = q - 1, q
	while j >= 1 do
		local ch = line:sub(j, j)
		if OPEN_OF[ch] then
			local depth, k = 0, j
			while k >= 1 do
				local c = line:sub(k, k)
				if OPEN_OF[c] then depth = depth + 1
				elseif CLOSE_OF[c] then
					depth = depth - 1
					if depth == 0 then break end
				end
				k = k - 1
			end
			if k < 1 then return nil end
			start, j = k, k - 1
		elseif ch:match("[%w_]") then
			local k = j
			while k > 1 and line:sub(k - 1, k - 1):match("[%w_]") do k = k - 1 end
			local word = line:sub(k, j)
			if SAFE_KW[word] then break end
			start, j = k, k - 1
			local d = line:sub(j, j)
			if (d == "." or d == ":") and line:sub(j - 1, j - 1) ~= "." then
				j = j - 1
			else
				break
			end
		else
			break
		end
	end
	if start >= q then return nil end
	return start
end
local function es_close(line, i)
	-- line[i] 가 여는 괄호일 때 짝 닫는 괄호 위치
	local depth = 0
	for k = i, #line do
		local c = line:sub(k, k)
		if CLOSE_OF[c] then depth = depth + 1
		elseif OPEN_OF[c] then
			depth = depth - 1
			if depth == 0 then return k end
		end
	end
	return nil
end
local function es_desugar_safe(line)
	if not line:find("?.", 1, true) then return line end
	local from = 1
	for _ = 1, 50 do
		local q = line:find("?.", from, true)
		if not q then break end
		local st = es_operand_start(line, q)
		local after = q + 2
		local rep, rest
		if st then
			local o = line:sub(st, q - 1)
			local m, e = line:match("^:([%a_][%w_]*)%s*%(()", after)
			if m then
				local close = es_close(line, e - 1)
				if close and line:sub(e, close - 1):match("^%s*$") then
					rep, rest = "es_sm(" .. o .. ", \"" .. m .. "\")", close + 1
				else
					rep, rest = "es_sm(" .. o .. ", \"" .. m .. "\", ", e
				end
			elseif line:sub(after, after) == "[" then
				local close = es_close(line, after)
				if close then
					rep, rest = "es_sn(" .. o .. ", " .. line:sub(after + 1, close - 1) .. ")", close + 1
				end
			else
				local f, e = line:match("^([%a_][%w_]*)()", after)
				if f then rep, rest = "es_sn(" .. o .. ", \"" .. f .. "\")", e end
			end
		end
		if rep then
			line = line:sub(1, st - 1) .. rep .. line:sub(rest)
			from = st
		else
			from = q + 2
		end
	end
	return line
end
-- PoB2 0.24+ 는 반복문 안에서 continue 도 씀 → goto es_cN 으로 바꾸고 그 반복문 끝(end/until 바로 앞)에 ::es_cN:: 을 둠
-- 문자열·주석은 건너뛰고 블록(function/if/do/for/while/repeat)을 세면서 파일 전체를 한 번 훑음 (줄 수는 그대로)
local function es_desugar_continue(src)
	if not src:find("%f[%w_]continue%f[^%w_]") then return src end
	local out, stack, pos, last, n = {}, {}, 1, 1, 0
	local pendingDo, len = false, #src
	local function emit(upto) out[#out + 1] = src:sub(last, upto); last = upto + 1 end
	while pos <= len do
		local c = src:sub(pos, pos)
		if c == "-" and src:sub(pos, pos + 1) == "--" then
			local eq = src:match("^%[(=*)%[", pos + 2)
			if eq then
				local _, e = src:find("]" .. eq .. "]", pos, true)
				pos = (e or len) + 1
			else
				local e = src:find("\n", pos, true)
				pos = (e or len) + 1
			end
		elseif c == "\"" or c == "'" then
			local i = pos + 1
			while i <= len do
				local ch = src:sub(i, i)
				if ch == "\\" then i = i + 2
				elseif ch == c or ch == "\n" then break
				else i = i + 1 end
			end
			pos = i + 1
		elseif c == "[" and src:match("^%[=*%[", pos) then
			local eq = src:match("^%[(=*)%[", pos)
			local _, e = src:find("]" .. eq .. "]", pos, true)
			pos = (e or len) + 1
		elseif c:match("[%a_]") then
			local s, e = src:find("^[%a_][%w_]*", pos)
			local w = src:sub(s, e)
			local j = s - 1
			while j > 0 and src:sub(j, j):match("%s") do j = j - 1 end
			local prev = src:sub(j, j)
			if prev == "." or prev == ":" or (j >= 4 and src:sub(j - 3, j) == "goto") then
				-- 필드 이름(t.continue), 라벨(::continue::), 예전 방식 'goto continue' 는 그대로
			elseif w == "function" then stack[#stack + 1] = { k = "f" }
			elseif w == "if" then stack[#stack + 1] = { k = "b" }
			elseif w == "for" or w == "while" then stack[#stack + 1] = { k = "L" }; pendingDo = true
			elseif w == "do" then
				if pendingDo then pendingDo = false else stack[#stack + 1] = { k = "b" } end
			elseif w == "repeat" then stack[#stack + 1] = { k = "L" }
			elseif w == "end" or w == "until" then
				local top = table.remove(stack)
				if top and top.label then
					emit(s - 1)
					out[#out + 1] = "::" .. top.label .. ":: "
				end
			elseif w == "continue" and not src:match("^%s*[=%(%.:%[]", e + 1) then
				for i = #stack, 1, -1 do
					local b = stack[i]
					if b.k == "f" then break end
					if b.k == "L" then
						if not b.label then n = n + 1; b.label = "es_c" .. n end
						emit(s - 1)
						out[#out + 1] = "goto " .. b.label
						last = e + 1
						break
					end
				end
			end
			pos = e + 1
		else
			pos = pos + 1
		end
	end
	emit(len)
	return table.concat(out)
end
-- PoB2 런타임의 'const x = ...' (읽기 전용 지역 변수, v0.27.0~) → 'local x = ...'.
-- 줄 맨 앞의 'const <이름>' 만 (그 꼴은 표준 Lua 문법으로는 올 수 없음; 't.const', 'local const' 등은 그대로)
function es_desugar_const(line)
	return (line:gsub("^(%s*)const(%s+[%a_])", "%1local%2"))
end
function es_loadfile(fileName)
	local func, err = loadfile(fileName)
	if func or not (tostring(err):find("expected near") or tostring(err):find("near '?'", 1, true)
			or tostring(err):find("unexpected symbol near")) then
		return func, err
	end
	local f = io.open(fileName, "rb")
	if not f then return func, err end
	local src = f:read("*a")
	f:close()
	local out = {}
	for line in (src .. "\n"):gmatch("([^\n]*)\n") do out[#out + 1] = es_desugar_lambda(es_desugar_safe(es_desugar_inline(es_desugar_const(line)))) end
	local func2, err2 = loadstring(es_desugar_continue(table.concat(out, "\n")), "@" .. fileName)
	if func2 then return func2 end
	return nil, err2
end
-- PoE2 1.0 베이스 아이템 덮어쓰기 (engine.py _bases10): 원래 자료를 읽은 뒤 같은 id 를 1.0 자료로 바꿈.
-- 이름이 바뀐 베이스는 예전 이름도 남겨 둠(예전 이름을 쓰는 고유 아이템 · 저장된 빌드용, 기본 선택에서는 뒤로)
local function es_apply_bases10(bt, itemBases)
	local src = _ES_BASES10 and _ES_BASES10[bt]
	if not src then return end
	local f, err = loadstring(src, "@bases10/" .. bt .. ".lua")
	if not f then _ES_LOG("bases10 " .. bt .. ": " .. tostring(err)) return end
	local tmp = { }
	local ok, e = pcall(function() f()(tmp) end)
	if not ok then _ES_LOG("bases10 " .. bt .. ": " .. tostring(e)) return end
	for id, base in pairs(tmp) do
		local old = itemBases[id]
		if old and old.name ~= base.name then
			old.hidden = true
			itemBases[id .. "#pre1.0"] = old
		end
		itemBases[id] = base
	end
end
function LoadModule(fileName, ...)
	if not fileName:match("%.lua") then fileName = fileName .. ".lua" end
	local func, err = es_loadfile(fileName)
	local bt = func and _ES_BASES10 and fileName:match("^Data/Bases/([%w_]+)%.lua$")
	if bt and _ES_BASES10[bt] then
		local orig = func(...)
		return function(itemBases, ...)
			orig(itemBases, ...)
			es_apply_bases10(bt, itemBases)
		end
	end
	if func then return func(...) end
	error("LoadModule() error loading '"..fileName.."': "..tostring(err))
end
function PLoadModule(fileName, ...)
	if not fileName:match("%.lua") then fileName = fileName .. ".lua" end
	local func, err = es_loadfile(fileName)
	if func then return PCall(func, ...) end
	error("PLoadModule() error loading '"..fileName.."': "..tostring(err))
end
function PCall(func, ...)
	local ret = { pcall(func, ...) }
	if ret[1] then
		table.remove(ret, 1)
		return nil, unpack(ret)
	else
		return ret[2]
	end
end
function ConPrintf(fmt, ...) _ES_LOG(string.format(fmt, ...)) end
function ConPrintTable(tbl, noRecurse) end
function ConExecute(cmd) end
function ConClear() end
function SpawnProcess(cmdName, args) end
function OpenURL(url) end
function SetProfiling(isEnabled) end
function Restart() end
function Exit() end
function TakeScreenshot() end
function GetCloudProvider(fullPath) return nil, nil, nil end
print = function(...)
	local t = { }
	for i = 1, select("#", ...) do t[#t + 1] = tostring(select(i, ...)) end
	_ES_LOG(table.concat(t, "\t"))
end

-- lua-utf8 (C module) replacement: PoB only needs it for number formatting / text edit (ASCII ok)
package.preload["lua-utf8"] = function()
	return {
		reverse = string.reverse, gsub = string.gsub, find = string.find, sub = string.sub,
		match = string.match, len = string.len, char = string.char, byte = string.byte,
		lower = string.lower, upper = string.upper, gmatch = string.gmatch,
		next = function(s, i) i = (i or 0) + 1; if i <= #s then return i end end,
	}
end
-- require 로 읽는 모듈(Classes.* 등)도 복합 대입을 풀어서 읽게: 기본 Lua 파일 찾기 대신 쓰는 찾기 함수
table.insert(package.loaders, 2, function(name)
	local rel = name:gsub("%.", "/")
	local tried = { }
	for pat in package.path:gmatch("[^;]+") do
		local path = pat:gsub("%?", rel)
		local f = io.open(path, "rb")
		if f then
			f:close()
			local func, err = es_loadfile(path)
			if func then return func end
			error("error loading module '" .. name .. "' from file '" .. path .. "':\n\t" .. tostring(err), 0)
		end
		tried[#tried + 1] = "\n\tno file '" .. path .. "'"
	end
	return table.concat(tried)
end)
local l_require = require
function require(name)
	if name == "lcurl.safe" or name == "lua-profiler" then return nil end
	return l_require(name)
end

arg = arg or { }
assert(es_loadfile("Launch.lua"))()
-- PoB 2.68+: new("Item", raw) 대신 new("Item"):Item(raw) (생성자 인자를 new 에 넘기면 오류). 두 방식 다 되게
-- (판별은 처음 쓸 때: 여기선 아직 Common.lua 가 안 읽혀서 new 가 없음)
function es_newobj(className, ...)
	if ES_NEW_API == nil then
		local probe = new("Item")
		-- PoB2 0.24 는 '아직 생성 안 됨' 메타를 꺼서 메타테이블이 클래스와 같음 → 새 방식이 만드는 _unconstructedMeta 로도 판별
		local cls = common.classes["Item"]
		ES_NEW_API = getmetatable(probe) ~= cls or rawget(cls, "_unconstructedMeta") ~= nil
	end
	if ES_NEW_API then
		local obj = new(className)
		return obj[className](obj, ...)
	end
	return new(className, ...)
end

-- 아이템 복제: 글(BuildRaw)로 다시 읽으면 PoB sanitiseText 가 한글 이름을 '?' 로 바꿈 → 원본 이름을 되살림
function es_copy_item(src)
	local c = es_newobj("Item", src:BuildRaw())
	if type(src.title) == "string" and src.title:find("[\128-\255]") then
		c.title = src.title
		if type(src.name) == "string" and src.name:find("[\128-\255]") then c.name = src.name end
	end
	return c
end
mainObject.continuousIntegrationMode = false
runCallback("OnInit")
runCallback("OnFrame")
if mainObject.promptMsg then
	error("PoB startup failed: " .. tostring(mainObject.promptMsg))
end
build = mainObject.main.modes["BUILD"]

-------------------------------------------------------------------------------
-- 영구 능력치(퀘스트 보상) 1.0 맞춤
-- PoE2 1.0 (2026-12-11) 에서 막간(Interlude 1~3)이 5 · 6막으로 바뀜. PoB2 0.25 자료는 아직 막간 기준이라
-- 막간 보상(일곱 기둥 · 용암 제단 · 리타라)을 빼고 1.0 보상(5막 두 개)을 넣음. 6막에는 영구 능력치 보상 없음.
-- 무기 세트 포인트 항목(useConfig=false)은 PoB 의 액트 · 레벨 추정에 쓰이므로 그대로 둠.
-------------------------------------------------------------------------------
ES_QUEST_10 = {
	{ Act = 5, Description = "Act 5", Area = "The Cisterns", Info = "Mysterious Vial",
	  Stat = "5% increased maximum Life", AreaLevel = 55, useConfig = true },
	{ Act = 5, Description = "Act 5", Area = "Blighted Crypt", Info = "Gemcrust Skull",
	  Stat = "+40 to Spirit", AreaLevel = 56, useConfig = true },
}
-- 정신력은 퀘스트 셋 이상이 같은 수치를 줘서 PoB 판정이 틀림 → 가져오기 뒤 합계로 다시 고름 (es_fix_quest_spirit)
local ES_SPIRIT_QUESTS = {
	{ var = "questAct 1FreythornKing In The Mists", v = 30 },
	{ var = "questAct 3Azak BogIgnagduk", v = 30 },
	{ var = "questAct 5Blighted CryptGemcrust Skull", v = 40 },
}
do
	local ok, e = pcall(function()
		if type(data) ~= "table" or type(data.questRewards) ~= "table" then return end
		local hasInterlude = false
		for _, q in ipairs(data.questRewards) do
			if type(q.Description) == "string" and q.Description:match("^Interlude") then hasInterlude = true end
		end
		if not hasInterlude then return end -- PoB 가 1.0 자료로 바뀌었으면 손대지 않음
		local out = { }
		for _, q in ipairs(data.questRewards) do
			local interludeStat = q.useConfig ~= false and type(q.Description) == "string"
				and q.Description:match("^Interlude")
			if not interludeStat then out[#out + 1] = q end
		end
		for _, q in ipairs(ES_QUEST_10) do out[#out + 1] = q end
		data.questRewards = out
		-- PoB Configuration 탭(Modules.ConfigOptions 는 시작할 때 한 번 읽힘)의 Quest Rewards 칸도 새 자료로
		local fresh = LoadModule("Modules/ConfigOptions")
		local cached = package.loaded["Modules.ConfigOptions"]
		if type(cached) == "table" then
			local function questPart(t)
				local first
				for i, v in ipairs(t) do
					if v.section == "Quest Rewards" then first = i break end
				end
				if not first then return nil end
				local last = #t
				for i = first + 1, #t do
					if t[i].section then last = i - 1 break end
				end
				return first, last
			end
			local a, b = questPart(cached)
			local fa, fb = questPart(fresh)
			if a and fa then
				for i = b, a, -1 do table.remove(cached, i) end
				for i = fb, fa, -1 do table.insert(cached, a, fresh[i]) end
			end
		end
		es_quest_10 = true
	end)
	if not ok then _ES_LOG("quest 1.0 patch: " .. tostring(e)) end
end

-------------------------------------------------------------------------------
-- Exile Delta 2 API (es_*)
-------------------------------------------------------------------------------
local STAT_KEYS = {
	"FullDPS", "CombinedDPS", "TotalDPS", "TotalDot", "WithBleedDPS", "WithIgniteDPS", "WithPoisonDPS",
	"AverageHit", "Speed", "CritChance", "CritMultiplier", "HitChance",
	"TotalEHP", "Life", "LifeUnreserved", "EnergyShield", "Mana", "ManaUnreserved", "Ward",
	"Armour", "Evasion", "PhysicalDamageReduction", "EffectiveSpellSuppressionChance",
	"EffectiveBlockChance", "EffectiveSpellBlockChance", "MeleeEvadeChance",
	"FireResist", "ColdResist", "LightningResist", "ChaosResist",
	"PhysicalMaximumHitTaken", "FireMaximumHitTaken", "ColdMaximumHitTaken",
	"LightningMaximumHitTaken", "ChaosMaximumHitTaken",
	"LifeRegenRecovery", "Str", "Dex", "Int", "MovementSpeedMod",
	"FireResistOverCap", "ColdResistOverCap", "LightningResistOverCap", "ChaosResistOverCap",
	"MissingFireResist", "MissingColdResist", "MissingLightningResist", "MissingChaosResist",
	"ReqStr", "ReqDex", "ReqInt",
	-- 스스로 받는 지속 피해(RF 등)와 회복: PoB 사이드바 Total Degen / Net Life · ES · Mana Recovery / Total Net Recovery
	-- (Net* 는 지속 피해가 있을 때만 PoB 가 계산. 피해는 보호막 재생이 있으면 보호막, 없으면 생명력이 받음)
	"TotalBuildDegen", "NetEnergyShieldRegen", "NetManaRegen", "TotalNetRegen",
	"EnergyShieldRegenRecovery", "ManaRegenRecovery",
	-- PoE2 전용: 정신력(Spirit) · 편향(Deflection) · 회피 확률
	"Spirit", "SpiritUnreserved", "DeflectionRating", "DeflectChance", "EvadeChance",
}

-- 사용 중 체크가 있는 칸: 플라스크 + PoE2 호부(Charm). 호부는 PoB2 계산 override 가 toggleCharm
ES_FLASK_SLOTS = { "Flask 1", "Flask 2", "Flask 3", "Flask 4", "Flask 5", "Charm 1", "Charm 2", "Charm 3" }
function esToggle(slotName, item)
	if not item then return { } end
	if slotName:find("^Charm") then return { toggleCharm = item } end
	return { toggleFlask = item }
end

-- 소환수를 부르는 주 스킬(면죄 · 지배의 일격 · 좀비 등): 소환수 DPS 를 '주 스킬 DPS'(CombinedDPS)에 더할지
-- (PoB Full DPS 는 원래 소환수 DPS 를 포함. Python 쪽 설정 minion_in_main 으로 켜고 끔)
es_minion_in_main = true

local function minionDPS(output)
	local mo = output and output.Minion
	local v = mo and (mo.CombinedDPS or mo.TotalDPS)
	if type(v) == "number" and v == v and v > 0 and v < math.huge then return v end
	return nil
end

-- CombinedDPS 를 소환수 포함으로 바꾸고, 플레이어 몫(PlayerDPS) · 소환수 몫(MinionDPS) 을 따로 남김
local function addMinion(t, output)
	local md = minionDPS(output)
	if not md then return end
	t.MinionDPS = md
	t.PlayerDPS = t.CombinedDPS or 0
	if es_minion_in_main then t.CombinedDPS = (t.CombinedDPS or 0) + md end
end

function es_set_minion_in_main(on)
	es_minion_in_main = on and true or false
	return es_summary()
end

local function pickStats(output)
	local t = { }
	if not output then return t end
	for _, k in ipairs(STAT_KEYS) do
		local v = output[k]
		if type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge then
			t[k] = v
		elseif v == math.huge then
			t[k] = 1e300
		end
	end
	addMinion(t, output)
	-- RF 처럼 스스로 받는 지속 피해(초당)와 그걸 뺀 순 생명력 재생 (PoB Calcs 의 Net Life Regen)
	local degen = 0
	for _, dt in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
		local v = output[dt .. "BuildDegen"]
		if type(v) == "number" and v == v and v < math.huge then degen = degen + v end
	end
	t.LifeDegen = degen
	if degen > 0 and type(output.NetLifeRegen) == "number" then
		t.NetLifeRegen = output.NetLifeRegen
	else
		t.NetLifeRegen = t.LifeRegenRecovery
	end
	return t
end

local function frame() runCallback("OnFrame") end

function es_new()
	mainObject.main:SetMode("BUILD", false, "")
	frame()
	build = mainObject.main.modes["BUILD"]
end

-- 바알 젬(바알 면죄 등)은 스킬이 둘(바알 쪽 · 일반 쪽). 계정에서 가져오면 PoB 가 바알 쪽만 켜서(enableGlobal2 없음)
-- 실제로 피해를 주는 일반 쪽이 Full DPS 에서 빠짐 → 가져온 빌드에선 둘 다 켬 (PoB 에서 젬을 직접 넣을 때와 같음)
local function enableVaalSecondary()
	local changed = false
	for _, g in ipairs(build.skillsTab.socketGroupList) do
		for _, gem in ipairs(g.gemList or { }) do
			if gem.gemData and gem.gemData.vaalGem and gem.enableGlobal2 == nil then
				gem.enableGlobal2 = true
				changed = true
			end
		end
		if changed then build.skillsTab:ProcessSocketGroup(g) end
	end
	if changed then
		build.modFlag = true
		build.buildFlag = true
		frame()
	end
end

-- 바알 젬의 바알 쪽 스킬은 기본으로 끔 (바알 영혼을 모아 잠깐 쓰는 스킬이라 평소 DPS · Full DPS 를 부풀림).
-- keysText: 사용자가 켜 둔 바알 젬 '장착 칸|젬 이름' 을 줄바꿈으로 이은 것 — 그것만 켬.
function es_vaal_defaults(keysText)
	local keep = { }
	for k in tostring(keysText or ""):gmatch("[^\n]+") do keep[k] = true end
	local changed = false
	for _, g in ipairs(build.skillsTab.socketGroupList) do
		local gChanged = false
		for _, gem in ipairs(g.gemList or { }) do
			local gl = gem.gemData and gem.gemData.vaalGem and gem.gemData.grantedEffectList
			if gl and gl[1] and gl[2] and not gl[1].support and not gl[2].support then
				local want = keep[(g.slot or "") .. "|" .. (gem.nameSpec or gl[1].name)] == true
				if gem.enableGlobal1 ~= want then
					gem.enableGlobal1 = want
					gChanged = true
				end
				if gem.enableGlobal2 == nil then gem.enableGlobal2 = true gChanged = true end
			end
		end
		if gChanged then
			build.skillsTab:ProcessSocketGroup(g)
			changed = true
		end
	end
	if changed then
		-- 고른 스킬 순번이 목록 밖이 되면 (바알 쪽이 빠져서) 첫 스킬로
		for _, g in ipairs(build.skillsTab.socketGroupList) do
			local n = g.displaySkillList and #g.displaySkillList or 0
			if (g.mainActiveSkill or 1) > math.max(n, 1) then g.mainActiveSkill = 1 end
		end
		build.modFlag = true
		build.buildFlag = true
		frame()
		if es_fix_main_active then pcall(es_fix_main_active) end
	end
	return changed
end

local function mainDPS()
	local o = build.calcsTab.mainOutput or { }
	return (o.CombinedDPS or 0) + (es_minion_in_main and minionDPS(o) or 0)
end

-- 주 그룹에서 고른 액티브 스킬이 DPS 0 (예: 바알 면죄는 파수꾼을 승천시킬 뿐) 이고 같은 그룹에 다른 액티브가
-- 있으면 DPS 가 가장 높은 쪽으로 (PoB 사이드바 두 번째 드롭다운)
local function fixMainActive()
	local g = build.skillsTab.socketGroupList[build.mainSocketGroup]
	if not g or not g.displaySkillList or #g.displaySkillList < 2 or mainDPS() > 0 then return end
	local cur = g.mainActiveSkill or 1
	local best, bestI = 0, cur
	for i = 1, #g.displaySkillList do
		g.mainActiveSkill = i
		build.modFlag = true
		build.buildFlag = true
		frame()
		local d = mainDPS()
		if d > best then best, bestI = d, i end
	end
	g.mainActiveSkill = bestI
	build.modFlag = true
	build.buildFlag = true
	frame()
end

es_fix_main_active = fixMainActive

-- 처음 가져올 때 주 스킬 고르기. PoB 는 '젬이 가장 많은 그룹'만 봐서 오라 묶음이 뽑히기도 함 →
-- 링크 많은 순으로 후보를 보고 실제 DPS 가 나오는 첫 그룹 (링크 수가 같으면 DPS 높은 쪽). 다 0 이면 PoB 선택 유지.
local function guessMainGroup()
	local list = build.skillsTab.socketGroupList
	local cands = { }
	for i, g in ipairs(list) do
		if g.enabled ~= false and g.displaySkillList and #g.displaySkillList > 0 then
			local n = 0
			for _, gem in ipairs(g.gemList or { }) do
				if gem.enabled ~= false then n = n + 1 end
			end
			cands[#cands + 1] = { i = i, n = n }
		end
	end
	if #cands < 2 then return end
	table.sort(cands, function(a, b) if a.n ~= b.n then return a.n > b.n end return a.i < b.i end)
	local orig = build.mainSocketGroup
	local origActive = list[orig] and list[orig].mainActiveSkill
	local bestIdx, bestN, bestDps, bestActive = nil, -1, 0, nil
	for k = 1, math.min(#cands, 8) do
		local c = cands[k]
		if bestIdx and c.n < bestN then break end
		build.mainSocketGroup = c.i
		build.modFlag = true
		build.buildFlag = true
		frame()
		fixMainActive()
		local d = mainDPS()
		if d > bestDps then
			bestIdx, bestN, bestDps, bestActive = c.i, c.n, d, list[c.i].mainActiveSkill
		end
	end
	if bestIdx then
		build.mainSocketGroup = bestIdx
		list[bestIdx].mainActiveSkill = bestActive
	else
		build.mainSocketGroup = orig
		if list[orig] then list[orig].mainActiveSkill = origActive end
	end
	build.modFlag = true
	build.buildFlag = true
	frame()
end

function es_load_xml(xmlText, name)
	-- 예전에 가져와 저장된 빌드: 바알 젬 일반 쪽이 enableGlobal2="nil" 로 저장돼 있음 → 켬
	xmlText = xmlText:gsub('enableGlobal2="nil"', 'enableGlobal2="true"')
	mainObject.main:SetMode("BUILD", false, name or "", xmlText)
	frame()
	build = mainObject.main.modes["BUILD"]
	pcall(fixMainActive)
	return build.buildFlag ~= nil
end

-- characterJSON: official API style { character = { equipment, passives, jewels, ... } }
-- or legacy pair (items + passives) already merged into that shape by Python.
-------------------------------------------------------------------------------
-- 다시 가져오기 때 사용자가 고른 것 유지: Full DPS·그룹/젬 사용·주 스킬·스킬 파트·계산 설정·플라스크 사용
-- (장비·트리·젬 레벨은 게임 것을 그대로). 소켓 그룹은 '장착 칸 + 젬 이름'으로, 없으면 '젬 이름'만으로 짝지음.
-------------------------------------------------------------------------------
local function gemName(gem)
	return gem.nameSpec or (gem.grantedEffect and gem.grantedEffect.name) or ""
end

local function groupKeys(g)
	local names = { }
	for _, gem in ipairs(g.gemList or { }) do names[#names + 1] = gemName(gem) end
	local n = table.concat(names, ",")
	return (g.slot or "") .. "|" .. n, n
end

local function copyTable(t)
	local o = { }
	for k, v in pairs(t or { }) do o[k] = type(v) == "table" and copyTable(v) or v end
	return o
end

WICKER_SLOTS = { "Head", "Body", "Arm", "Leg" }

function es_get_prefs()
	local p = { groups = { }, config = { }, flasks = { } }
	for gi, g in ipairs(build.skillsTab.socketGroupList) do
		local full, names = groupKeys(g)
		local gems = { }
		for _, gem in ipairs(g.gemList or { }) do
			gems[gemName(gem)] = { enabled = gem.enabled ~= false, skillPart = gem.skillPart,
			                       skillMinion = gem.skillMinion, skillMinionSkill = gem.skillMinionSkill,
			                       skillStageCount = gem.skillStageCount, skillMineCount = gem.skillMineCount,
			                       count = gem.count, g1 = gem.enableGlobal1, g2 = gem.enableGlobal2 }
		end
		p.groups[#p.groups + 1] = { full = full, names = names, slot = g.slot or "", enabled = g.enabled ~= false,
		                            groupCount = g.groupCount,
		                            includeInFullDPS = g.includeInFullDPS and true or false,
		                            mainActiveSkill = g.mainActiveSkill, gems = gems, main = (gi == build.mainSocketGroup) }
	end
	local ct = build.configTab
	p.config = copyTable(ct.configSets[ct.activeConfigSetId].input)
	for _, sname in ipairs(ES_FLASK_SLOTS) do
		local s = build.itemsTab.slots[sname]
		if s then p.flasks[sname] = s.active and true or false end
	end
	-- 버들가지 제웅: 계정 가져오기(공개 API)에 안 들어오므로 앱에서 넣은 것을 그대로 유지
	p.wicker = { }
	for _, name in ipairs(WICKER_SLOTS) do
		local s = build.itemsTab.slots[name]
		local it = s and build.itemsTab.items[s.selItemId]
		if it then p.wicker[name] = it:BuildRaw() end
	end
	return p
end

function es_apply_prefs(p)
	if not p then return end
	local used = { }
	local function find(g)
		local full, names = groupKeys(g)
		for i, pg in ipairs(p.groups) do
			if not used[i] and pg.full == full then used[i] = true return pg end
		end
		for i, pg in ipairs(p.groups) do
			if not used[i] and pg.names == names and names ~= "" then used[i] = true return pg end
		end
		-- 같은 장착 칸에서 액티브 젬이 같은 그룹 (서포트를 더 꽂거나 뺀 경우)
		for i, pg in ipairs(p.groups) do
			if not used[i] and pg.slot == (g.slot or "") then
				for _, gem in ipairs(g.gemList or { }) do
					local pv = pg.gems[gemName(gem)]
					if pv and not (gem.grantedEffect and gem.grantedEffect.support) then used[i] = true return pg end
				end
			end
		end
	end
	for gi, g in ipairs(build.skillsTab.socketGroupList) do
		local pg = find(g)
		if pg then
			g.enabled = pg.enabled
			g.includeInFullDPS = pg.includeInFullDPS
			if pg.mainActiveSkill then g.mainActiveSkill = pg.mainActiveSkill end
			if g.source and pg.groupCount then g.groupCount = pg.groupCount end
			for _, gem in ipairs(g.gemList or { }) do
				local pv = pg.gems[gemName(gem)]
				if pv then
					gem.enabled = pv.enabled
					gem.skillPart = pv.skillPart
					gem.skillMinion = pv.skillMinion
					gem.skillMinionSkill = pv.skillMinionSkill
					if pv.skillStageCount then gem.skillStageCount = pv.skillStageCount end
					if pv.skillMineCount then gem.skillMineCount = pv.skillMineCount end
					if pv.count then gem.count = pv.count end
					if gem.gemData and gem.gemData.vaalGem then
						if pv.g1 ~= nil then gem.enableGlobal1 = pv.g1 end
						if pv.g2 ~= nil then gem.enableGlobal2 = pv.g2 end
					end
				end
			end
			if pg.main then build.mainSocketGroup = gi end
			build.skillsTab:ProcessSocketGroup(g)
		end
	end
	for name, raw in pairs(p.wicker or { }) do
		local s = build.itemsTab.slots[name]
		if s and (s.selItemId or 0) == 0 then
			local ok, e = pcall(es_wicker_put, name, raw)
			if not ok then _ES_LOG("wicker prefs: " .. tostring(e)) end
		end
	end
	local ct = build.configTab
	local input = ct.configSets[ct.activeConfigSetId].input
	-- 저항 페널티는 처음 등록할 때(액트 초반) 추정값이 계속 이어지면 안 됨: 진행은 앞으로만 가니 더 센 쪽을 씀
	local freshPen = input.resistancePenalty or -60
	-- 퀘스트 보상은 게임이 알려 준 값(이번에 가져온 것)이 맞음 → 예전 설정으로 덮지 않음
	local freshQuest
	if es_quest_from_game and not es_keep_quests then
		freshQuest = { }
		for k, v in pairs(input) do
			if type(k) == "string" and k:sub(1, 5) == "quest" then freshQuest[k] = v end
		end
	end
	for k in pairs(input) do input[k] = nil end
	for k, v in pairs(p.config) do input[k] = v end
	if freshQuest then
		for k in pairs(input) do
			if type(k) == "string" and k:sub(1, 5) == "quest" then input[k] = nil end
		end
		for k, v in pairs(freshQuest) do input[k] = v end
	end
	local prevPen = input.resistancePenalty or -60
	if freshPen < prevPen then input.resistancePenalty = freshPen end
	if ct.UpdateControls then ct:UpdateControls() end
	ct:BuildModList()
	for name, active in pairs(p.flasks) do
		local s = build.itemsTab.slots[name]
		if s and build.itemsTab.activeItemSet[name] then
			s.active = active
			if s.controls and s.controls.activate then s.controls.activate.state = active end
			build.itemsTab.activeItemSet[name].active = active
		end
	end
	build.modFlag = true
	build.buildFlag = true
	frame()
end

-- PoE2 카카오/사이트 내부 API 는 장비만 줌 (패시브 · 스킬 없음) → 이전 빌드(트리 · 스킬)에 장비와 레벨만 바꿔 끼움
local function equipOnly(char)
	local p = char.passives
	local hasTree = type(p) == "table" and type(p.hashes) == "table" and #p.hashes > 0
	local hasSkills = type(char.skills) == "table" and #char.skills > 0
	return not hasTree and not hasSkills
end

-- PoB 의 ImportItem 은 비영문 이름을 sanitiseText 로 '???' 로 깨뜨린다. 가져오기 직후, 받은 JSON 에
-- 남아 있는 원본(레어·마법의 한글 생성 이름)을 해당 슬롯 아이템에 되살린다 (유니크는 영문 식별명 유지).
local ES_SLOTMAP = { Weapon = "Weapon 1", Offhand = "Weapon 2", Weapon2 = "Weapon 1 Swap",
	Offhand2 = "Weapon 2 Swap", Helm = "Helmet", BodyArmour = "Body Armour", Gloves = "Gloves",
	Boots = "Boots", Amulet = "Amulet", Ring = "Ring 1", Ring2 = "Ring 2", Ring3 = "Ring 3", Belt = "Belt" }

local function esRestoreItemNames(char)
	local itemsTab = build and build.itemsTab
	if not itemsTab or type(char.equipment) ~= "table" then return end
	itemsTab:PopulateSlots()
	for _, d in ipairs(char.equipment) do
		local nm = d.koName or d.name  -- 원본 한글 이름 (유니크는 koName 에만 있음)
		if type(nm) == "string" and nm ~= "" and nm:find("[\128-\255]") then
			local slotName = ES_SLOTMAP[d.inventoryId or ""]
			local slot = slotName and itemsTab.slots[slotName]
			local it = slot and slot.selItemId and itemsTab.items[slot.selItemId]
			if it then
				it.title = nm
				it.name = nm .. ", " .. (it.baseName or "")
			end
		end
	end
end

function es_update_equipment(json, baseXml)
	local dkjson = require "dkjson"
	local input = dkjson.decode(json)
	local char = input.character or input
	es_load_xml(baseXml, "")
	local it = build.importTab
	local c = it.controls
	local oldItems, oldSkills = c.charImportItemsClearItems.state, c.charImportItemsClearSkills.state
	c.charImportItemsClearItems.state = true   -- 장비는 받은 것으로 바꿈 (트리 주얼은 그대로)
	c.charImportItemsClearSkills.state = false -- 스킬 · 젬 구성은 기존 빌드 그대로
	local ok, e = pcall(function()
		it:ImportItemsAndSkills({ equipment = char.equipment or { }, skills = { }, level = char.level,
			name = char.name, class = char.class, league = char.league })
	end)
	c.charImportItemsClearItems.state, c.charImportItemsClearSkills.state = oldItems, oldSkills
	if not ok then error(e) end
	pcall(esRestoreItemNames, char)
	if tonumber(char.level) then
		build.characterLevelAutoMode = false  -- PoB2 '레벨 자동'(찍은 포인트로 추정)이 실제 레벨을 덮어쓰지 않게
		build.characterLevel = tonumber(char.level)
		if build.controls and build.controls.characterLevel then build.controls.characterLevel:SetText(char.level) end
	end
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_load_character_json(json, prevXml, keepQuests)
	es_keep_quests = keepQuests and true or false
	do
		local dkjson = require "dkjson"
		local input = dkjson.decode(json) or { }
		if equipOnly(input.character or input) then
			if not (prevXml and #prevXml > 0) then
				error("이 캐릭터 정보에는 장비만 있어서 패시브 트리 · 스킬이 담긴 빌드(PoB2 코드)가 먼저 필요합니다")
			end
			es_update_equipment(json, prevXml)
			pcall(fixMainActive)
			return true
		end
	end
	local prefs
	if prevXml and #prevXml > 0 then
		local ok, r = pcall(function() es_load_xml(prevXml, "") return es_get_prefs() end)
		if ok then prefs = r else _ES_LOG("prefs: " .. tostring(r)) end
	end
	es_load_character_json_raw(json)
	if prefs then
		local ok, e = pcall(es_apply_prefs, prefs)
		if not ok then _ES_LOG("apply prefs: " .. tostring(e)) end
	else
		local ok, e = pcall(guessMainGroup)
		if not ok then _ES_LOG("guess main: " .. tostring(e)) end
	end
	pcall(fixMainActive)
	return true
end

-- 게임이 알려 준 영구 정신력 합계로 어느 퀘스트를 받았는지 고름: 합이 맞는 조합 중 퀘스트 수가 적고 앞 막인 쪽
function es_fix_quest_spirit(questStats)
	if not es_quest_10 then return end
	local total = 0
	for _, st in ipairs(questStats) do
		local t = tostring(st)
		if escapeGGGString then t = escapeGGGString(t) end
		local n = t:lower():match("^%s*%+(%d+) to spirit%s*$")
		if n then total = total + tonumber(n) end
	end
	local best, bestCnt, bestCost
	for mask = 0, 2 ^ #ES_SPIRIT_QUESTS - 1 do
		local sum, cnt, cost = 0, 0, 0
		for i, q in ipairs(ES_SPIRIT_QUESTS) do
			if bit.band(mask, bit.lshift(1, i - 1)) ~= 0 then sum, cnt, cost = sum + q.v, cnt + 1, cost + i end
		end
		if sum == total and (not best or cnt < bestCnt or (cnt == bestCnt and cost < bestCost)) then
			best, bestCnt, bestCost = mask, cnt, cost
		end
	end
	if not best then return end
	local ct = build.configTab
	local input = ct.configSets[ct.activeConfigSetId].input
	for i, q in ipairs(ES_SPIRIT_QUESTS) do
		input[q.var] = bit.band(best, bit.lshift(1, i - 1)) ~= 0
	end
	ct:BuildModList()
	build.modFlag = true
	build.buildFlag = true
end

function es_load_character_json_raw(json)
	es_new()
	local dkjson = require "dkjson"
	local input = dkjson.decode(json)
	local char = input.character or input
	-- PoB2 는 OAuth API 형태(passives.specialisations · skills · jewels)를 기대함 → 빠진 칸은 빈 표로
	char.passives = char.passives or { }
	char.passives.hashes = char.passives.hashes or { }
	char.passives.specialisations = char.passives.specialisations or { }
	char.passives.jewel_data = char.passives.jewel_data or { }
	char.passives.mastery_effects = char.passives.mastery_effects or { }
	char.jewels = char.jewels or char.passives.items or { }
	char.equipment = char.equipment or { }
	char.skills = char.skills or { }
	build.importTab:ImportPassiveTreeAndJewels(char, true)
	es_quest_from_game = type(char.passives.quest_stats) == "table"
	if es_quest_from_game then
		local okq, eq = pcall(es_fix_quest_spirit, char.passives.quest_stats)
		if not okq then _ES_LOG("quest spirit: " .. tostring(eq)) end
	end
	frame()
	build.importTab:ImportItemsAndSkills(char, true, true, false)
	pcall(esRestoreItemNames, char)
	frame()
	pcall(enableVaalSecondary)
	-- PoB 와 동일: 주 스킬은 PoB 의 GuessMainSocketGroup(젬이 가장 많은 그룹), Full DPS 포함은 비움
	return true
end

-- If no socket group is flagged for Full DPS, include the main group so FullDPS is meaningful.
function es_ensure_full_dps()
	for _, group in ipairs(build.skillsTab.socketGroupList) do
		if group.includeInFullDPS then return end
	end
	local group = build.skillsTab.socketGroupList[build.mainSocketGroup]
	if group then
		group.includeInFullDPS = true
		build.modFlag = true
		build.buildFlag = true
		frame()
	end
end

function es_pick_best_main_skill()
	local best, bestIdx = -1, build.mainSocketGroup
	for i, group in ipairs(build.skillsTab.socketGroupList) do
		if group.enabled and group.displaySkillList and #group.displaySkillList > 0 then
			build.mainSocketGroup = i
			build.modFlag = true
			build.buildFlag = true
			frame()
			local o = build.calcsTab.mainOutput
			local dps = (o.CombinedDPS or 0) + (es_minion_in_main and minionDPS(o) or 0)
			if dps > best then best, bestIdx = dps, i end
		end
	end
	build.mainSocketGroup = bestIdx
	build.modFlag = true
	build.buildFlag = true
	frame()
end

function es_save_xml()
	return build:SaveDB("code")
end

-- 스스로 받는 지속 피해(TotalBuildDegen)가 어디서 오는지: PoB 와 같은 *Degen BASE 옵션의 출처별 합
-- [{kind="skill"|"item"|"tree"|"other", name=영문 이름, value=초당}] 큰 순 (표시 이름: 정의의 화염 · 피의 격노 등)
local function degenSources(env)
	local modDB = env and env.player and env.player.modDB
	if not modDB then return nil end
	local by, order = { }, { }
	for _, dt in ipairs({ "Physical", "Fire", "Cold", "Lightning", "Chaos" }) do
		for _, row in ipairs(modDB:Tabulate("BASE", nil, dt .. "Degen")) do
			local src = row.mod.source or ""
			local kind, id = src:match("^([^:]+):?(.*)$")
			local name, k = src, "other"
			if kind == "Skill" then
				k = "skill"
				local gd = data.skills[id]
				name = gd and gd.name or id
			elseif kind == "Item" then
				k = "item"
				name = id:match("^%d+:(.+)$") or id
			elseif kind == "Tree" then
				k, name = "tree", "Passive Tree"
			end
			local key = k .. ":" .. name
			if not by[key] then
				by[key] = { kind = k, name = name, value = 0 }
				order[#order + 1] = by[key]
			end
			by[key].value = by[key].value + (tonumber(row.value) or 0)
		end
	end
	local res = { }
	for _, e in ipairs(order) do
		if e.value > 0 then res[#res + 1] = e end
	end
	table.sort(res, function(a, b) return a.value > b.value end)
	return res
end

-- PoB 사이드바 'Stages:' · 'Active Mines:' 칸과 젬 'Count' (토템 스킬) — Build.lua 와 같은 조건 · 같은 기본값
-- 젬 탭과 상단 주 스킬 줄이 같은 srcInstance 값을 읽고 쓰므로 한쪽에서 바꾸면 양쪽 다 바뀜
local function skillKnobs(group, s)
	local ae = s and s.activeEffect
	local src = ae and ae.srcInstance
	if not (ae and src) then return nil end
	local ge = ae.grantedEffect
	local flags = s.skillFlags or { }
	local k = { }
	local parts = ge.parts
	local multiPart = parts and #parts > 1
	local part = multiPart and parts[src.skillPart or 1] or nil
	if (part and part.stages) or (flags.multiStage and not multiPart) then
		local sd = s.skillData or { }
		k.stage = src.skillStageCount or sd.stagesMax or (part and part.stagesMin) or sd.stagesMin or 1
		k.stageMax = sd.stagesMax
		k.stageSet = src.skillStageCount ~= nil
	end
	if flags.mine then
		k.mineShown = true
		k.mine = src.skillMineCount
	end
	-- 젬 Count (PoB 젬 줄의 Count 칸 / 아이템 스킬은 그룹 Count): Full DPS 에 이 스킬을 몇 개로 셀지
	if not (ge.support or flags.disable) then
		k.count = (group and group.source and group.groupCount) or src.count or 1
		k.kind = flags.totem and "totem" or (flags.minion or ge.minionList) and "minion" or "skill"
		if flags.totem then
			k.totem = true
			local env = build.calcsTab.mainEnv
			local o = env and env.player and env.player.mainSkill == s and build.calcsTab.mainOutput or nil
			k.totemLimit = o and o.ActiveTotemLimit or nil
		end
	end
	if next(k) == nil then return nil end
	return k
end

-- 캐릭터 레벨 (PoB 맨 위 Level 칸과 같음: 직접 넣으면 Manual 모드)
function es_set_level(level)
	level = math.min(math.max(math.floor(tonumber(level) or 1), 1), 100)
	build.characterLevel = level
	build.characterLevelAutoMode = false
	if build.controls and build.controls.characterLevel then build.controls.characterLevel:SetText(level) end
	if build.controls and build.controls.levelScalingButton then build.controls.levelScalingButton.label = "Manual" end
	build.configTab:BuildModList()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_set_skill_knob(groupIndex, activeIndex, key, value)
	local group = build.skillsTab.socketGroupList[groupIndex]
	if group and not (activeIndex and activeIndex > 0) then activeIndex = group.mainActiveSkill or 1 end
	local s = group and group.displaySkillList and group.displaySkillList[activeIndex]
	local src = s and s.activeEffect and s.activeEffect.srcInstance
	if not src then return false end
	local v = tonumber(value)
	if key == "stage" then
		src.skillStageCount = v
	elseif key == "mine" then
		src.skillMineCount = v
	elseif key == "count" then
		v = v and math.max(1, math.floor(v)) or 1
		if group.source then group.groupCount = v else src.count = v end
	else
		return false
	end
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_summary()
	local out = { }
	out.className = build.spec.curClassName
	out.ascendClassName = build.spec.curAscendClassName
	out.level = build.characterLevel
	out.mainSocketGroup = build.mainSocketGroup
	out.stats = pickStats(build.calcsTab.mainOutput)
	local mainSkill = build.calcsTab.mainEnv and build.calcsTab.mainEnv.player and build.calcsTab.mainEnv.player.mainSkill
	out.mainSkillName = mainSkill and mainSkill.activeEffect and mainSkill.activeEffect.grantedEffect.name or ""
	-- (바알 젬의 일반 쪽은 계산 단계에서 이름이 변형 젬 이름으로 나올 때가 있어 드롭다운 목록 이름을 우선)
	local mg = build.skillsTab.socketGroupList[build.mainSocketGroup]
	local ds = mg and mg.displaySkillList and mg.displaySkillList[mg.mainActiveSkill or 1]
	if ds and ds.activeEffect and ds.activeEffect.grantedEffect and ds.activeEffect.grantedEffect.name then
		out.mainSkillName = ds.activeEffect.grantedEffect.name
	end
	local menv = build.calcsTab.mainEnv
	out.minionName = menv and menv.minion and menv.minion.minionData and menv.minion.minionData.name or nil
	out.minionInMain = es_minion_in_main
	out.degenSources = degenSources(menv)
	out.groups = { }
	for i, group in ipairs(build.skillsTab.socketGroupList) do
		local gems = { }
		for _, gem in ipairs(group.gemList or { }) do
			local gname = gem.nameSpec
			if not gname or gname == "" then
				gname = (gem.grantedEffect and gem.grantedEffect.name) or (gem.gemData and gem.gemData.name) or "?"
			end
			gems[#gems + 1] = {
				name = gname,
				level = gem.level, quality = gem.quality, enabled = gem.enabled ~= false,
				maxLevel = gem.gemData and gem.gemData.naturalMaxLevel or nil,
				fromItem = gem.fromItem or nil,
				support = gem.gemData and gem.gemData.grantedEffect and gem.gemData.grantedEffect.support or false,
			}
			-- 바알 젬: 스킬이 둘 (1 = 바알 쪽, 2 = 일반 쪽). PoB 젬 칸의 'Enable <스킬>' 체크 두 개와 같음
			local gl = gem.gemData and gem.gemData.vaalGem and gem.gemData.grantedEffectList
			if gl and gl[1] and gl[2] and not gl[1].support and not gl[2].support then
				gems[#gems].vaal = { names = { gl[1].name, gl[2].name },
				                     on = { gem.enableGlobal1 ~= false, gem.enableGlobal2 == true } }
			end
		end
		local actives = { }
		-- 액티브마다 실제로 붙는 보조젬 (PoB canGrantedEffectSupportActiveSkill, 꺼진 보조젬도 포함해 판정)
		-- [{active = gemList 번호, supports = {번호…}}] — 젬 탭에서 '액티브 밑에 그 보조젬들' 로 보여줌
		local links = { }
		local knobs = { }
		for j, s in ipairs(group.displaySkillList or { }) do
			local ge = s.activeEffect and s.activeEffect.grantedEffect
			actives[j] = ge and ge.name or ("Skill " .. j)
			knobs[j] = skillKnobs(group, s) or false
			local ai = 0
			for k, gem in ipairs(group.gemList or { }) do
				if s.activeEffect and gem == s.activeEffect.srcInstance then ai = k break end
			end
			if ai > 0 then
				local sup = { }
				for k, gem in ipairs(group.gemList or { }) do
					local sge = gem.gemData and gem.gemData.grantedEffect or gem.grantedEffect
					if k ~= ai and sge and sge.support then
						local ok, yes = pcall(calcLib.canGrantedEffectSupportActiveSkill, sge, s)
						if ok and yes then sup[#sup + 1] = k end
					end
				end
				-- 아이템이 주는 보조 (엘더 투구의 '장착된 젬이 레벨 N 화상 피해 보조를 받음' 등): 젬 목록에 없고
				-- 계산 때 붙은 효과 목록(effectList)에만 있음 → srcInstance 가 없는 보조 효과
				local itemSup = { }
				for _, eff in ipairs(s.effectList or { }) do
					local ege = eff.grantedEffect
					if eff ~= s.activeEffect and ege and ege.support and not eff.srcInstance then
						itemSup[#itemSup + 1] = { name = ege.name, level = eff.level }
					end
				end
				links[#links + 1] = { active = ai, supports = sup, skill = j, itemSupports = itemSup }
			end
		end
		out.groups[i] = {
			label = group.displayLabel or group.label or "",
			slot = group.slot or "",
			enabled = group.enabled ~= false,
			includeInFullDPS = group.includeInFullDPS == true,
			mainActiveSkill = group.mainActiveSkill or 1,
			actives = actives,
			knobs = knobs,
			links = links,
			gems = gems,
		}
	end
	-- 주 스킬의 파트(예: "All Projectiles") 목록과 선택값
	out.skillParts = { }
	out.skillPart = 0
	local mg = build.skillsTab.socketGroupList[build.mainSocketGroup]
	local ms = mg and mg.displaySkillList and mg.displaySkillList[mg.mainActiveSkill or 1]
	if ms and ms.activeEffect and ms.activeEffect.grantedEffect.parts then
		for j, p in ipairs(ms.activeEffect.grantedEffect.parts) do out.skillParts[j] = p.name or ("Part " .. j) end
		out.skillPart = (ms.activeEffect.srcInstance and ms.activeEffect.srcInstance.skillPart) or 1
	end
	out.mainKnobs = ms and skillKnobs(mg, ms) or nil
	-- 바알 면죄 · 바알 지배: '바알 쪽 = 승천한 파수꾼' 으로 보여주기 위한 정보 (아래쪽에 정의된 전역 함수)
	if es_ascend_info then
		local ok, a = pcall(es_ascend_info)
		if ok then out.ascend = a end
	end
	-- 소환수 / 소환수 스킬 (PoB 사이드바 Minion · Minion skill 드롭다운과 같은 목록)
	out.minions = { }
	out.minionSel = 0
	out.minionSkills = { }
	out.minionSkillSel = 0
	if ms and ms.activeEffect and ms.skillFlags and not ms.skillFlags.disable
		and (ms.activeEffect.grantedEffect.minionList or (ms.minionList and ms.minionList[1])) then
		local src = ms.activeEffect.srcInstance or { }
		if not ms.activeEffect.grantedEffect.minionHasItemSet then
			for j, id in ipairs(ms.minionList or { }) do
				out.minions[j] = data.minions[id] and data.minions[id].name or id
				if id == src.skillMinion then out.minionSel = j end
			end
			if out.minionSel == 0 and #out.minions > 0 then out.minionSel = 1 end
		end
		if ms.minion and ms.minion.activeSkillList then
			for j, sk in ipairs(ms.minion.activeSkillList) do
				out.minionSkills[j] = sk.activeEffect.grantedEffect.name
			end
			out.minionSkillSel = src.skillMinionSkill or 1
		end
	end
	out.pobVersion = mainObject.versionNumber or "?"
	-- 플라스크 활성 여부 (PoB Items 탭의 체크박스)
	out.flasks = { }
	for _, sname in ipairs(ES_FLASK_SLOTS) do
		local slot = build.itemsTab.slots[sname]
		local item = slot and build.itemsTab.items[slot.selItemId]
		if item then
			out.flasks[#out.flasks + 1] = { slot = sname, name = item.name, active = slot.active == true }
		end
	end
	out.config = es_get_config()
	local okq, quests = pcall(es_get_quests)
	out.quests = okq and quests or nil
	out.quest10 = es_quest_10 and true or false
	out.skillDPS = { }
	for i, s in ipairs(build.calcsTab.mainOutput.SkillDPS or { }) do
		out.skillDPS[i] = { name = s.name, dps = s.dps, count = s.count, trigger = s.trigger }
	end
	out.items = { }
	for slotName, slot in pairs(build.itemsTab.slots) do
		local item = build.itemsTab.items[slot.selItemId]
		if item and not slot.inactive then
			out.items[slotName] = { name = item.name, rarity = item.rarity, base = item.baseName }
		end
	end
	return out
end

-------------------------------------------------------------------------------
-- Configuration 탭
-------------------------------------------------------------------------------
local configVarList = LoadModule("Modules/ConfigOptions")
local configVarByName = { }
for _, v in ipairs(configVarList) do
	if v.var then configVarByName[v.var] = v end
end
-- 편집 대상에서 제외하는 섹션: 사용자 정의 모드는 텍스트라 제외 (적 설정은 PoB 처럼 고칠 수 있게)
local LOCKED_SECTIONS = { ["Custom Modifiers"] = true }
-- 따로 탭(영구 능력치)에서 다루는 섹션: 계산 설정 목록 · 기본값 되돌리기에서 빠짐
local OWN_TAB_SECTIONS = { ["Quest Rewards"] = true }
local configVarSection = { }
do
	local sec
	for _, v in ipairs(configVarList) do
		if v.section then sec = v.section elseif v.var then configVarSection[v.var] = sec end
	end
end

local function cleanLabel(s)
	s = StripEscapes(tostring(s or ""))
	return (s:gsub("%s*:%s*$", ""))
end

local function valueText(varData, v)
	if varData.type == "list" then
		for _, o in ipairs(varData.list or { }) do
			if o.val == v then return cleanLabel(o.label) end
		end
	elseif varData.type == "check" then
		return v and "예" or "아니오"
	end
	return tostring(v)
end

-- PoB Configuration 탭과 같은 구성: 섹션별로, PoB 가 현재 빌드에서 보여주는 항목만 (shown 판정은 PoB 자체 로직)
function es_get_config()
	local ct = build.configTab
	local input = ct.configSets[ct.activeConfigSetId].input
	local placeholder = ct.configSets[ct.activeConfigSetId].placeholder
	local res = { sections = { }, locked = { } }
	local secIdx, j, cur = 0, 0, nil
	for _, vd in ipairs(configVarList) do
		if vd.section then
			secIdx = secIdx + 1
			j = 0
			cur = { name = vd.section, col = vd.col, items = { } }
			if not LOCKED_SECTIONS[vd.section] and not OWN_TAB_SECTIONS[vd.section] then res.sections[#res.sections + 1] = cur end
		elseif cur then
			j = j + 1
			local section = ct.sectionList[secIdx]
			local control = section and section.varControlList and section.varControlList[j]
			local ok, shown = pcall(function() return control and control:GetProperty("shown") end)
			shown = ok and shown and true or false
			local v = vd.var and input[vd.var]
			local def = vd.var and ct:GetDefaultState(vd.var, type(v))
			local changed = vd.var and v ~= nil and v ~= def and not (v == false and def == nil)
			if OWN_TAB_SECTIONS[cur.name] then
				-- 영구 능력치 탭에서 보여 줌
			elseif LOCKED_SECTIONS[cur.name] then
				if changed and vd.type ~= "text" then
					res.locked[#res.locked + 1] = { label = cleanLabel(vd.label), value = valueText(vd, v) }
				end
			elseif shown or changed then
				local item = { label = cleanLabel(vd.label), shown = shown,
					parent = type(vd.ifOption) == "string" and vd.ifOption or nil }
				if vd.tooltip and type(vd.tooltip) == "string" then item.tooltip = StripEscapes(vd.tooltip) end
				if vd.var and vd.type ~= "text" then
					item.var = vd.var
					item.type = vd.type
					item.value = v
					item.default = def
					item.changed = changed
					item.placeholder = placeholder[vd.var]
					if vd.type == "list" then
						item.list = { }
						for k, o in ipairs(vd.list or { }) do item.list[k] = { val = o.val, label = cleanLabel(o.label) } end
					end
				elseif not vd.var then
					item.type = "label"
				end
				if item.type then cur.items[#cur.items + 1] = item end
			end
		end
	end
	-- 비어 있는 소제목(label) 정리: 뒤에 옵션이 없는 label 은 제거
	for _, sec in ipairs(res.sections) do
		local out = { }
		for k, it in ipairs(sec.items) do
			local nxt = sec.items[k + 1]
			if it.type ~= "label" or (nxt and nxt.type ~= "label") then out[#out + 1] = it end
		end
		sec.items = out
	end
	return res
end

function es_set_config(var, value)
	if type(var) == "string" and var:sub(1, 10) == "questnode:" then
		es_quest_node_set(tonumber(var:sub(11)), value)
		treeChangedGlobal()
		return true
	end
	local ct = build.configTab
	ct.configSets[ct.activeConfigSetId].input[var] = value
	if ct.UpdateControls then ct:UpdateControls() end
	ct:BuildModList()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

-- 영구 능력치(퀘스트 보상): PoB Data/QuestRewards 그대로, 설정 키는 PoB ConfigOptions 와 같은 규칙
function es_get_quests()
	if type(data.questRewards) ~= "table" then return es_get_quest_nodes() end
	local ct = build.configTab
	local input = ct.configSets[ct.activeConfigSetId].input
	local out = { }
	for _, q in ipairs(data.questRewards or { }) do
		if q.useConfig ~= false then
			local var = "quest" .. q.Description .. q.Area .. q.Info
			local v = input[var]
			local e = { var = var, act = q.Act, desc = q.Description, area = q.Area, info = q.Info }
			if q.Stat then
				e.type = "check"
				e.stat = q.Stat
				if v == nil then v = true end
				e.value = v and true or false
			else
				e.type = "list"
				e.options = { }
				for k, o in ipairs(q.Options or { }) do e.options[k] = o end
				e.value = (type(v) == "string" and v) or "None"
			end
			e.order = #out + 1
			out[#out + 1] = e
		end
	end
	table.sort(out, function(a, b)
		if (a.act or 0) ~= (b.act or 0) then return (a.act or 0) < (b.act or 0) end
		return a.order < b.order
	end)
	return out
end

-- 여러 설정 한 번에 (JSON {var: value}) → 재계산 한 번
function es_set_configs(json)
	local dkjson = require "dkjson"
	local t = dkjson.decode(json) or { }
	local ct = build.configTab
	local input = ct.configSets[ct.activeConfigSetId].input
	local nodes = false
	for k, v in pairs(t) do
		if type(k) == "string" and k:sub(1, 10) == "questnode:" then
			es_quest_node_set(tonumber(k:sub(11)), v)
			nodes = true
		else
			input[k] = v
		end
	end
	if nodes then build.spec:AddUndoState(); build.treeTab.modFlag = true end
	if ct.UpdateControls then ct:UpdateControls() end
	ct:BuildModList()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_reset_config()
	local ct = build.configTab
	local input = ct.configSets[ct.activeConfigSetId].input
	for k in pairs(input) do
		local sec = configVarSection[k] or ""
		if not LOCKED_SECTIONS[sec] and not OWN_TAB_SECTIONS[sec] then input[k] = nil end
	end
	for _, vd in ipairs(configVarList) do
		local sec = vd.var and (configVarSection[vd.var] or "")
		if vd.var and not LOCKED_SECTIONS[sec] and not OWN_TAB_SECTIONS[sec] then
			input[vd.var] = vd.defaultState
			if vd.defaultIndex then input[vd.var] = vd.list[vd.defaultIndex].val end
		end
	end
	if ct.UpdateControls then ct:UpdateControls() end
	ct:BuildModList()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_set_flask(slotName, active)
	local slot = build.itemsTab.slots[slotName]
	if not slot then return false end
	slot.active = active and true or false
	if slot.controls and slot.controls.activate then slot.controls.activate.state = slot.active end
	build.itemsTab.activeItemSet[slotName].active = slot.active
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_set_active_skill(groupIndex, activeIndex)
	local group = build.skillsTab.socketGroupList[groupIndex]
	if not group then return false end
	group.mainActiveSkill = activeIndex
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

function es_set_skill_part(part)
	local group = build.skillsTab.socketGroupList[build.mainSocketGroup]
	local s = group and group.displaySkillList and group.displaySkillList[group.mainActiveSkill or 1]
	if not (s and s.activeEffect and s.activeEffect.srcInstance) then return false end
	s.activeEffect.srcInstance.skillPart = part
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

-- 주 스킬의 소환수 / 소환수 스킬 선택 (PoB 사이드바와 같은 값: srcInstance.skillMinion / skillMinionSkill)
local function mainSrc()
	local g = build.skillsTab.socketGroupList[build.mainSocketGroup]
	local ms = g and g.displaySkillList and g.displaySkillList[g.mainActiveSkill or 1]
	return ms, ms and ms.activeEffect and ms.activeEffect.srcInstance
end

-- 바알 면죄 · 바알 지배: 바알 쪽은 PoB 에서 피해 0 (파수꾼 승천만), 승천한 파수꾼은 일반 쪽 소환수 목록에 있음.
-- → 앱에서는 '바알 면죄' = 일반 면죄 + 승천한 파수꾼, '면죄' = 일반 면죄 + 일반 파수꾼 으로 보여줌.
-- 반환: { vaal = 바알 쪽 순번, normal = 일반 쪽 순번, asc = 승천 소환수 id, base = 일반 소환수 id } 또는 nil
local function ascendPair(g)
	if not g or not g.displaySkillList then return nil end
	local vaalI, normI, ascId, baseId
	for i, sk in ipairs(g.displaySkillList) do
		local ge = sk.activeEffect and sk.activeEffect.grantedEffect
		if ge then
			local asc, base
			for _, id in ipairs(sk.minionList or { }) do
				local m = data.minions[id]
				if m and m.name:match("^Ascended ") then asc = id elseif not base then base = id end
			end
			if asc and base then
				normI, ascId, baseId = i, asc, base
			elseif ge.skillTypes and ge.skillTypes[SkillType.Vaal] and not ge.minionList then
				vaalI = i
			end
		end
	end
	if vaalI and normI then return { vaal = vaalI, normal = normI, asc = ascId, base = baseId } end
	return nil
end

-- es_summary 에서 부름: { vaal, normal, on = 지금 승천 파수꾼인지 }
function es_ascend_info()
	local g = build.skillsTab.socketGroupList[build.mainSocketGroup]
	local p = ascendPair(g)
	if not p then return nil end
	local src = g.displaySkillList[p.normal].activeEffect.srcInstance or { }
	return { vaal = p.vaal, normal = p.normal, on = (src.skillMinion == p.asc) and (g.mainActiveSkill or 1) ~= p.vaal }
end

function es_set_ascend(on)
	local g = build.skillsTab.socketGroupList[build.mainSocketGroup]
	local p = ascendPair(g)
	if p then
		g.mainActiveSkill = p.normal
		local src = g.displaySkillList[p.normal].activeEffect.srcInstance
		local want = on and p.asc or p.base
		if src.skillMinion ~= want then src.skillMinionSkill = nil end
		src.skillMinion = want
		build.modFlag = true
		build.buildFlag = true
		frame()
	end
	return es_summary()
end

function es_set_minion(j)
	local ms, src = mainSrc()
	if ms and src and ms.minionList and ms.minionList[j] then
		if src.skillMinion ~= ms.minionList[j] then src.skillMinionSkill = nil end  -- 소환수가 바뀌면 스킬 목록도 바뀜
		src.skillMinion = ms.minionList[j]
		build.modFlag = true
		build.buildFlag = true
		frame()
	end
	return es_summary()
end

function es_set_minion_skill(j)
	local _, src = mainSrc()
	if src then
		src.skillMinionSkill = j
		build.modFlag = true
		build.buildFlag = true
		frame()
	end
	return es_summary()
end

function es_set_main_group(i)
	build.mainSocketGroup = i
	build.modFlag = true
	build.buildFlag = true
	frame()
	pcall(fixMainActive)  -- 바알 면죄처럼 고른 쪽이 DPS 0 이면 같은 젬의 다른 스킬로
end

function es_set_group(i, enabled, includeInFullDPS)
	local group = build.skillsTab.socketGroupList[i]
	if not group then return false end
	if enabled ~= nil then group.enabled = enabled end
	if includeInFullDPS ~= nil then group.includeInFullDPS = includeInFullDPS end
	build.skillsTab:ProcessSocketGroup(group)
	build.modFlag = true
	build.buildFlag = true
	frame()
	return true
end

-------------------------------------------------------------------------------
-- 패시브 트리 (PoB Tree 탭과 같은 동작: PassiveTreeView / TreeTab 의 클릭 처리)
-------------------------------------------------------------------------------
local function treeChanged()
	build.spec:AddUndoState()
	build.treeTab.modFlag = true
	build.modFlag = true
	build.buildFlag = true
	frame()
end
treeChangedGlobal = treeChanged

-------------------------------------------------------------------------------
-- 영구 능력치(퀘스트 보상) — PoB2 v0.27.0~ : Data/QuestRewards · 설정 'Quest Rewards' 가 없어지고
-- 트리의 퀘스트 보상 노드(isQuestReward, 경로 없이 찍는 노드)로 바뀜. '영구 능력치' 탭은 이 노드를
-- 그대로 찍고/풀고/선택지를 바꿈 → 트리 창과 같은 자료라 어느 쪽에서 바꿔도 서로 따라감.
-- var = "questnode:<노드 id>". 막 · 지역은 PoB 자료에 없어서 노드 이름으로 붙임 (모르는 건 '기타').
-------------------------------------------------------------------------------
local ES_QUEST_NODE_INFO = {
	["Head of the Winter Wolf"] = { 1, "Clearfell", "Beira" },
	["Candlemass' Essence"] = { 1, "Ogham Manor", "Candlemass" },
	["Clan Relics"] = { 2, "Valley of the Titans", "Medallion" },
	["Sisters of Garukhan"] = { 2, "Spires of Deshar", "Sisters of Garukhan Shrine" },
	["Venom Draught"] = { 3, "Venom Crypts", "Venom Draught" },
	["The Flame Core"] = { 3, "Jiquani's Machinarium", "Blackjaw" },
	["Eye of Hinekora"] = { 4, "Eye of Hinekora", "Silent Hall" },
	["Karui Lesson"] = { 4, "Eye of Hinekora", "Tribal Medicine" },
	["Tattoo of Tawhoa"] = { 4, "Halls of the Dead", "Tawhoa's Test" },
	["Tattoo of Tasalio"] = { 4, "Halls of the Dead", "Tasalio's Test" },
	["Tattoo of Ngamahu"] = { 4, "Halls of the Dead", "Ngamahu's Test" },
	["Goddess of Justice"] = { 4, "Abandoned Prison", "Goddess of Justice" },
	["Mysterious Vial"] = { 5, "The Cisterns", "Mysterious Vial" },
	["Gemcrust Skull"] = { 5, "Blighted Crypt", "Gemcrust Skull" },
}

local function questOptText(o)
	return table.concat(o.sd or o.stats or { }, "\n")
end

local function questNodeIds()
	local ids = { }
	for id, n in pairs(build.spec.tree.nodes) do
		if n.isQuestReward then ids[#ids + 1] = id end
	end
	table.sort(ids)
	return ids
end

function es_get_quest_nodes()
	local spec = build.spec
	local out = { }
	for _, id in ipairs(questNodeIds()) do
		local base = spec.tree.nodes[id]
		local cur = spec.nodes[id] or base
		local info = ES_QUEST_NODE_INFO[base.dn]
		local e = { var = "questnode:" .. id, node = id, act = info and info[1] or 99,
			desc = info and ("Act " .. info[1]) or "Other",
			area = info and info[2] or "", info = info and info[3] or base.dn, name = base.dn }
		if base.isMultipleChoiceVariant and base.options then
			e.type = "list"
			e.options = { }
			e.value = "None"
			local ov = spec.hashOverrides[id]
			for k, o in ipairs(base.options) do
				e.options[k] = questOptText(o)
				if cur.alloc and ov and ov.variantEffectId == o.effectId then e.value = e.options[k] end
			end
			if cur.alloc and e.value == "None" and e.options[1] then e.value = e.options[1] end
		else
			e.type = "check"
			e.stat = table.concat(base.sd or { }, "\n")
			e.value = cur.alloc and true or false
		end
		e.order = #out + 1
		out[#out + 1] = e
	end
	table.sort(out, function(a, b)
		if a.act ~= b.act then return a.act < b.act end
		return a.order < b.order
	end)
	return out
end

-- 퀘스트 보상 노드 하나: check 는 true/false, list 는 선택지 문장(questOptText) 또는 "None"
function es_quest_node_set(id, value)
	local spec = build.spec
	local node = id and spec.nodes[id]
	if not node or not node.isQuestReward then return false end
	local want, effectId = value == true, nil
	if node.isMultipleChoiceVariant then
		want = type(value) == "string" and value ~= "None"
		if want then
			for _, o in ipairs(spec.tree.nodes[id].options or { }) do
				if questOptText(o) == value then effectId = o.effectId end
			end
			if not effectId then return false end
		end
	end
	local prevMode = spec.allocMode
	spec.allocMode = 0
	if not want then
		if node.alloc then spec:DeallocNode(node) end
	else
		if effectId then spec:SwitchVariantNode(id, effectId) end
		node = spec.nodes[id]
		if not node.alloc then spec:AllocNode(node) else spec:BuildAllDependsAndPaths() end
	end
	spec.allocMode = prevMode
	return true
end

local function ascendVisible(spec, n)
	if not n.ascendancyName then return true end
	if spec.curAscendClassBaseName and n.ascendancyName == spec.curAscendClassBaseName then return true end
	if spec.curAscendClass and n.ascendancyName == spec.curAscendClass.id then return true end
	if spec.curSecondaryAscendClass and n.ascendancyName == spec.curSecondaryAscendClass.id then return true end
	return false
end

-- 화면에 그릴 노드 배치 (트리 버전 / 클러스터 주얼이 바뀔 때만 다시 받는다)
function es_tree_layout()
	local spec = build.spec
	local tree = spec.tree
	local out = { version = spec.treeVersion, nodes = { }, orbitRadii = tree.orbitRadii }
	for id, n in pairs(spec.nodes) do
		if n.x and n.y and n.group and ascendVisible(spec, n) then
			local linked = { }
			for _, o in ipairs(n.linked or { }) do linked[#linked + 1] = o.id end
			local e = {
				id = id, x = n.x, y = n.y, t = n.type, name = n.dn or n.name or "",
				sd = n.sd or { }, asc = n.ascendancyName, o = n.o, a = n.angle,
				gx = n.group.x, gy = n.group.y, l = linked,
				ascStart = n.isAscendancyStart or nil, cls = n.classStartIndex,
				bloodline = n.isBloodline or nil, cluster = (id >= 65536) or nil,
			}
			if n.type == "Mastery" and n.masteryEffects then
				e.effects = { }
				for _, ef in ipairs(n.masteryEffects) do
					e.effects[#e.effects + 1] = { id = ef.effect, stats = ef.stats }
				end
			end
			out.nodes[#out.nodes + 1] = e
		end
	end
	return out
end

local function layoutKey(spec)
	local n = 0
	for _ in pairs(spec.nodes) do n = n + 1 end
	return tostring(spec.treeVersion) .. ":" .. n .. ":" .. tostring(spec.curAscendClassId) .. ":" .. tostring(spec.curSecondaryAscendClassId or 0)
end

-- 지금 계산에 쓰는 무기 세트 (PoB: 주 스킬 그룹이 쓰는 무기 세트)
local function calcWeaponSet()
	local env = build.calcsTab.mainEnv
	return env and env.weaponSet or 1
end

-- 비교 · 장비 목록에 쓸 무기 세트: PoB 와 같게 (계산 중인 세트, 없으면 화면의 세트).
-- PoB 0.26+ 는 activeItemSet.weaponSet(1~3), 옛 버전은 useSecondWeaponSet(true=2).
local function activeWeaponSet()
	local env = build.calcsTab.mainEnv
	if env and env.weaponSet then return env.weaponSet end
	local s = build.itemsTab.activeItemSet or {}
	return tonumber(s.weaponSet) or (s.useSecondWeaponSet and 2 or 1)
end

local function weaponSlotFor(name, set)
	if set == 1 or not name:match("^Weapon") then return name end
	if weaponSetSlotName then return weaponSetSlotName(name, set) end
	return name .. " Swap"
end

function es_tree_state()
	local spec = build.spec
	local used, ascUsed, secUsed, sockets, ws1, ws2, ws3 = spec:CountAllocNodes()
	ws1, ws2, ws3 = ws1 or 0, ws2 or 0, ws3 or 0
	local out = build.calcsTab.mainOutput or { }
	local extra = out.ExtraPoints or 0
	-- PoB Build:EstimatePlayerProgress 와 같은 계산: 무기 세트 포인트는 가장 많이 쓴 세트만큼만 일반 포인트에서 빠짐
	local wsMax = build.maxWeaponSets or 24
	local shared = ws1 + ws2 + ws3 - math.max(ws1, ws2, ws3)
	local st = {
		key = layoutKey(spec), alloc = { }, mastery = { }, jewels = { }, granted = { }, modes = { },
		used = used - shared, usedMax = 99 + wsMax + extra, ascUsed = ascUsed, ascMax = 8,
		wsUsed = { ws1, ws2 }, wsMax = wsMax + (out.PassivePointsToWeaponSetPoints or 0),
		calcSet = calcWeaponSet(),
		className = spec.curClassName, ascendName = spec.curAscendClassName,
		startId = spec.curClass and spec.curClass.startNodeId,
		snapshot = { classId = spec.curClassId, ascendClassId = spec.curAscendClassId,
			secondaryAscendClassId = spec.curSecondaryAscendClassId or 0, hashList = { }, masteryEffects = { },
			weaponSets = { } },
	}
	for id, node in pairs(spec.allocNodes) do
		st.alloc[#st.alloc + 1] = id
		st.snapshot.hashList[#st.snapshot.hashList + 1] = id
		local m = tonumber(node.allocMode) or 0
		if m > 0 then
			st.modes[tostring(id)] = m
			st.snapshot.weaponSets[tostring(id)] = m
		end
	end
	for nid, eid in pairs(spec.masterySelections) do
		st.mastery[tostring(nid)] = eid
		st.snapshot.masteryEffects[tostring(nid)] = eid
	end
	for nid, slot in pairs(build.itemsTab.sockets or { }) do
		local item = build.itemsTab.items[slot.selItemId]
		if item and spec.allocNodes[nid] then st.jewels[tostring(nid)] = item.name end
	end
	local env = build.calcsTab.mainEnv
	for nid in pairs(env and env.grantedPassives or { }) do st.granted[#st.granted + 1] = nid end
	return st
end

local function idList(t)
	local r = { }
	for _, n in ipairs(t or { }) do r[#r + 1] = n.id end
	return r
end

-- 노드에 마우스를 올렸을 때 (PoB 툴팁의 "Allocating this node will give you" 와 같은 계산)
-- mode: 찍을 때 쓸 무기 세트(0 = 공용). 지금 계산 중인 세트가 아닌 세트 전용 노드는 계산에 안 들어감 → otherSet
function es_tree_preview(id, mode)
	local spec = build.spec
	local node = spec.nodes[id]
	if not node then return { error = "no node" } end
	mode = tonumber(mode) or 0
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator(build)
	local res = { id = id, alloc = node.alloc and true or false, base = pickStats(calcBase) }
	local env = build.calcsTab.mainEnv
	local cset = calcWeaponSet()
	local nmode = node.alloc and (tonumber(node.allocMode) or 0) or mode
	if nmode > 0 and nmode ~= cset and not node.ascendancyName then
		res.otherSet = nmode
	end
	if not node.alloc and mode > 0 and not node.ascendancyName and node.path and spec.GetEffectiveAllocationPath then
		-- 세트 전용으로 찍을 땐 다른 세트 노드 · 핵심 패시브 · 주얼 칸을 지나갈 수 없어서 경로가 달라질 수 있음
		-- (PoB AllocNode 가 쓰는 경로 그대로)
		local prevMode = spec.allocMode
		spec.allocMode = mode
		local ok, p = pcall(spec.GetEffectiveAllocationPath, spec, node)
		spec.allocMode = prevMode
		if not (ok and type(p) == "table" and #p > 0) then
			res.unreachable = true
			res.modeBlocked = true
			return res
		end
		do
			res.pathIds = idList(p)
			if not res.otherSet then
				local add = { }
				for _, d in ipairs(p) do add[d] = true end
				res.node = pickStats(calcFunc({ addNodes = { [node] = true } }))
				if #p > 1 then res.path = pickStats(calcFunc({ addNodes = add })) end
			end
			return res
		end
	end
	if node.alloc then
		res.depends = idList(node.depends)
		res.node = pickStats(calcFunc({ removeNodes = { [node] = true } }))
		if #node.depends > 1 then
			local p = { }
			for _, d in ipairs(node.depends) do p[d] = true end
			res.path = pickStats(calcFunc({ removeNodes = p }))
		end
	elseif env and env.grantedPassives and env.grantedPassives[id] then
		res.granted = true
		res.node = pickStats(calcFunc({ removeNodes = { [id] = true } }))
	elseif node.path then
		res.pathIds = idList(node.path)
		if node.type ~= "Mastery" then
			res.node = pickStats(calcFunc({ addNodes = { [node] = true } }))
		end
		if #node.path > 1 then
			local p = { }
			for _, d in ipairs(node.path) do p[d] = true end
			if node.type == "Mastery" then p[node] = nil end
			res.path = pickStats(calcFunc({ addNodes = p }))
		end
	else
		res.unreachable = true
	end
	return res
end

-- 마스터리: 고를 수 있는 효과마다 찍었을 때의 변화
function es_tree_mastery_preview(id)
	local spec = build.spec
	local node = spec.nodes[id]
	if not (node and node.type == "Mastery" and node.masteryEffects) then return { effects = { } } end
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator(build)
	local res = { id = id, base = pickStats(calcBase), effects = { } }
	local cachedSd, cachedAll = node.sd, node.allMasteryOptions
	local cur = spec.masterySelections[id]
	for _, ef in ipairs(node.masteryEffects) do
		local owner = isValueInTable(spec.masterySelections, ef.effect)
		local e = { id = ef.effect, stats = ef.stats, taken = (owner and owner ~= id) or nil, current = (cur == ef.effect) or nil }
		if not e.taken and not e.current then
			local effect = spec.tree.masteryEffects[ef.effect]
			node.sd = effect.sd
			node.allMasteryOptions = false
			spec.tree:ProcessStats(node)
			local add = { [node] = true }
			if not node.alloc then
				for _, p in ipairs(node.path or { }) do add[p] = true end
			end
			e.stats_out = pickStats(calcFunc({ addNodes = add }))
		end
		res.effects[#res.effects + 1] = e
	end
	node.sd, node.allMasteryOptions = cachedSd, cachedAll
	spec.tree:ProcessStats(node)
	return res
end

-- 클릭: 찍혀 있으면 해제(의존 노드 포함), 아니면 경로 포함해서 찍기. 마스터리는 effectId 필요.
-- mode: 0 = 공용, 1·2 = 그 무기 세트 전용으로 찍기 (PoB 트리 화면의 무기 세트 찍기 모드와 같음)
function es_tree_click(id, effectId, mode)
	local spec = build.spec
	local node = spec.nodes[id]
	if not node then return { error = "노드를 찾을 수 없습니다" } end
	mode = tonumber(mode) or 0
	local isGlobal = node.type == "Keystone" or node.type == "Socket" or node.containJewelSocket
	if mode > 0 and not node.ascendancyName then
		-- PoB 와 같은 제한: 핵심 패시브 · 주얼 칸은 공용으로만, 공용 노드는 공용 모드에서만 해제
		if isGlobal and not node.alloc then
			return { error = "핵심 패시브 · 주얼 칸은 무기 세트 전용으로 찍을 수 없어요 (공용으로 찍어 주세요)" }
		end
		if node.alloc and (tonumber(node.allocMode) or 0) == 0 then
			return { error = "공용으로 찍힌 노드예요. 공용 찍기 모드에서 해제해 주세요" }
		end
	end
	if node.alloc and mode == 0 and (tonumber(node.allocMode) or 0) > 0 and not node.ascendancyName then
		return { error = string.format("무기 세트 %d 전용 노드예요. 무기 세트 %d 찍기 모드에서 해제해 주세요",
			node.allocMode, node.allocMode) }
	end
	local prevMode = spec.allocMode
	spec.allocMode = node.ascendancyName and 0 or mode
	local ok, res = pcall(esTreeClick, spec, node, id, effectId)
	spec.allocMode = prevMode
	if not ok then error(res) end
	return res
end

function esTreeClick(spec, node, id, effectId)
	if node.type == "Mastery" and effectId then
		local effect = spec.tree.masteryEffects[effectId]
		if not effect then return { error = "마스터리 효과를 찾을 수 없습니다" } end
		if not node.alloc and not node.path then return { error = "연결된 경로가 없습니다" } end
		node.sd = effect.sd
		node.allMasteryOptions = false
		node.reminderText = { "Tip: Right click to select a different effect" }
		spec.tree:ProcessStats(node)
		spec.masterySelections[id] = effectId
		if not node.alloc then spec:AllocNode(node) else spec:BuildAllDependsAndPaths() end
	elseif node.alloc then
		spec:DeallocNode(node)
	else
		if not node.path then return { error = "트리에 연결할 경로가 없습니다" } end
		if node.type == "Mastery" then return { error = "마스터리 효과를 골라 주세요" } end
		spec:AllocNode(node)
	end
	treeChanged()
	return { ok = true }
end

function es_tree_restore(snapJson)
	local snap = (require "dkjson").decode(snapJson) or { }
	local spec = build.spec
	local hl, me, ws = { }, { }, { }
	for _, id in ipairs(snap.hashList or { }) do hl[#hl + 1] = tonumber(id) end
	for k, v in pairs(snap.masteryEffects or { }) do me[tonumber(k)] = tonumber(v) end
	if type(snap.weaponSets) == "table" then
		for k, v in pairs(snap.weaponSets) do
			if tonumber(k) and tonumber(v) and tonumber(v) > 0 then ws[tonumber(k)] = tonumber(v) end
		end
	else
		-- 무기 세트 정보가 없는 예전 스냅샷: 지금 같은 노드가 세트 전용이면 그대로 둠
		for _, id in ipairs(hl) do
			local n = spec.nodes[id]
			local m = n and n.alloc and tonumber(n.allocMode) or 0
			if m > 0 then ws[id] = m end
		end
	end
	-- 속성 선택 · 선택형 노드(예: 차율라의 수행자 Choice of Power) 덮어쓰기는 복사해서 넘김:
	-- ImportFromNodeList 안의 ResetNodes 가 spec.hashOverrides 에서 선택형 노드를 지워 버려서 같은 표를 넘기면 선택이 사라짐
	local ov = { }
	for k, v in pairs(spec.hashOverrides or { }) do ov[k] = v end
	-- 인자 순서: className, classId, ascendClassId, secondaryAscendClassId, hashList, weaponSets, hashOverrides, masteryEffects, treeVersion
	spec:ImportFromNodeList(nil, tonumber(snap.classId) or spec.curClassId, tonumber(snap.ascendClassId) or 0,
		tonumber(snap.secondaryAscendClassId) or 0, hl, ws, ov, me, spec.treeVersion)
	treeChanged()
	return { ok = true }
end

function es_tree_reset()
	local spec = build.spec
	spec:ResetNodes()
	spec:BuildAllDependsAndPaths()
	treeChanged()
	return { ok = true }
end

function es_tree_import_url(url)
	local spec = build.spec
	local err = spec:DecodeURL(url)
	if err then return { error = err } end
	spec:BuildAllDependsAndPaths()
	treeChanged()
	return { ok = true }
end

-------------------------------------------------------------------------------
-- 장착 장비 / 주얼 (PoB Items 탭의 슬롯 드롭다운과 같은 동작)
-------------------------------------------------------------------------------
local EQUIP_SLOTS = { "Weapon 1", "Weapon 2", "Helmet", "Body Armour", "Gloves", "Boots", "Amulet",
	"Ring 1", "Ring 2", "Ring 3", "Belt" }

-- PoB 데이터의 키워드 표시 '[Resistances|Fire Resistance]' · '[Spirit]' → 보이는 글자만 (표시·번역용)
local function esCleanLine(s)
	s = s:gsub("%[([^%[%]|]*)|([^%[%]]*)%]", "%2")
	s = s:gsub("%[([^%[%]]*)%]", "%1")
	return s
end

local function itemLines(item)
	local out = { }
	-- PoE2: rune · desecrated 추가 (PoE1 전용 scourge · crucible 은 비어 있어도 무해)
	for _, key in ipairs({ "enchantModLines", "runeModLines", "scourgeModLines", "implicitModLines",
		"explicitModLines", "desecratedModLines", "crucibleModLines" }) do
		for _, ml in ipairs(item[key] or { }) do
			if item:CheckModLineVariant(ml) and ml.line and ml.line ~= "" then
				out[#out + 1] = { line = esCleanLine(ml.line), kind = key:gsub("ModLines", ""),
					crafted = ml.crafted or nil, fractured = ml.fractured or nil }
			end
		end
	end
	return out
end

local function itemInfo(item)
	if not item then return nil end
	return { id = item.id, name = item.name, title = item.title, base = item.baseName, rarity = item.rarity,
		corrupted = item.corrupted or nil, quality = item.quality, lines = itemLines(item) }
end

-- 클러스터 주얼을 빼면 그 안에 찍은 노드가 사라지므로, 다시 끼울 때 복원할 수 있게 기억해 둔다
local clusterMemory = { }

function allocIds()
	local t = { }
	for id in pairs(build.spec.allocNodes) do t[#t + 1] = id end
	return t
end

function reallocIds(ids)
	local spec = build.spec
	for _, id in ipairs(ids) do
		local n = spec.nodes[id]
		if n and not n.alloc then
			n.alloc = true
			spec.allocNodes[id] = n
		end
	end
	spec:BuildAllDependsAndPaths()
end

local function sortedJewelSockets()
	local itemsTab = build.itemsTab
	itemsTab:UpdateSockets()
	local ids = { }
	for nodeId in pairs(itemsTab.sockets) do
		if build.spec.allocNodes[nodeId] then ids[#ids + 1] = nodeId end
	end
	table.sort(ids)
	return ids
end

function es_equipment()
	local itemsTab = build.itemsTab
	itemsTab:PopulateSlots()
	local res = { slots = { } }
	local function add(slotName, slot, kind, label)
		local opts = { }
		for _, id in ipairs(slot.items or { }) do
			local it = itemsTab.items[id]
			if it then opts[#opts + 1] = { id = id, name = it.name, title = it.title, base = it.baseName, rarity = it.rarity } end
		end
		res.slots[#res.slots + 1] = { slot = slotName, kind = kind, label = label, nodeId = slot.nodeId,
			item = itemInfo(itemsTab.items[slot.selItemId]), options = opts }
	end
	local wset = activeWeaponSet()
	for _, name in ipairs(EQUIP_SLOTS) do
		local sname = weaponSlotFor(name, wset)
		local slot = itemsTab.slots[sname]
		if slot and not slot.inactive and (name ~= "Ring 3" or slot.selItemId ~= 0 or (slot.shown and slot.shown())) then
			if name ~= "Ring 3" or slot.selItemId ~= 0 then add(sname, slot, "gear", name) end
			-- 장비에 박힌 심연 주얼
			for i = 1, 6 do
				local ab = itemsTab.slots[sname .. " Abyssal Socket " .. i]
				if ab and not ab.inactive then add(ab.slotName, ab, "abyss", name .. " Abyssal " .. i) end
			end
		end
	end
	for i, nodeId in ipairs(sortedJewelSockets()) do
		add("Jewel " .. nodeId, itemsTab.sockets[nodeId], "jewel", "Socket " .. i)
	end
	return res
end

-- 각 슬롯을 비웠을 때의 계산 결과 (이 장비가 주는 몫)
-- skip/limit: 젬 영향과 같은 방식으로 나눠 계산 (남으면 res.next)
function es_equipment_impact(skip, limit)
	skip, limit = skip or 0, limit or 1e9
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local res = { base = pickStats(calcBase), slots = { } }
	local itemsTab = build.itemsTab
	local eq = es_equipment()
	local light, heavy = { }, { }
	for _, s in ipairs(eq.slots) do
		if s.item then
			local b = s.item.base or ""
			if s.kind == "jewel" and (b:find("Cluster Jewel") or b:find("Timeless Jewel")) then
				heavy[#heavy + 1] = s  -- 트리 자체를 바꾸는 주얼: 실제로 빼서 다시 계산
			else
				light[#light + 1] = s
			end
		end
	end
	-- 이번 범위만 (가벼운 것 → 무거운 것 순서)
	local all = { }
	for _, s in ipairs(light) do all[#all + 1] = { s = s } end
	for _, s in ipairs(heavy) do all[#all + 1] = { s = s, heavy = true } end
	local last = math.min(#all, skip + limit)
	if last < #all then res.next = last end
	light, heavy = { }, { }
	for k = skip + 1, last do
		if all[k].heavy then heavy[#heavy + 1] = all[k].s else light[#light + 1] = all[k].s end
	end
	for _, s in ipairs(light) do
		res.slots[s.slot] = pickStats(calcFunc({ repSlotName = s.slot }))
	end
	for _, s in ipairs(heavy) do
		local slot = itemsTab.slots[s.slot]
		local id = slot.selItemId
		local before = allocIds()
		slot:SetSelItemId(0)
		build.buildFlag = true
		frame()
		res.slots[s.slot] = pickStats(build.calcsTab.mainOutput)
		slot:SetSelItemId(id)
		reallocIds(before)
		build.buildFlag = true
		frame()
	end
	return res
end

function es_set_slot(slotName, itemId)
	local itemsTab = build.itemsTab
	local slot = itemsTab.slots[slotName]
	if not slot then return { error = "슬롯을 찾을 수 없습니다: " .. tostring(slotName) } end
	itemId = tonumber(itemId) or 0
	if itemId ~= 0 and not (itemsTab.items[itemId] and itemsTab:IsItemValidForSlot(itemsTab.items[itemId], slotName)) then
		return { error = "이 슬롯에 넣을 수 없는 아이템입니다" }
	end
	-- 같은 아이템이 다른 슬롯에 끼어 있으면 그 슬롯은 비운다 (실제 게임처럼 한 곳에만)
	if itemId ~= 0 then
		for name, other in pairs(itemsTab.slots) do
			if name ~= slotName and other.selItemId == itemId then other:SetSelItemId(0) end
		end
	end
	local oldId = slot.selItemId
	local before = slot.nodeId and oldId ~= 0 and allocIds()
	slot:SetSelItemId(itemId)
	if before then
		-- 빼면서 사라진 노드(클러스터 안에 찍은 노드)를 기억
		local lost = { }
		for _, id in ipairs(before) do
			if not build.spec.allocNodes[id] then lost[#lost + 1] = id end
		end
		if #lost > 0 then clusterMemory[slotName .. ":" .. oldId] = lost end
	end
	local mem = slot.nodeId and clusterMemory[slotName .. ":" .. itemId]
	if mem then reallocIds(mem) end
	itemsTab:PopulateSlots()
	itemsTab:AddUndoState()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return { ok = true }
end

-------------------------------------------------------------------------------
-- 플라스크 (Items 탭 맨 위와 같은 활성 체크 + 켜고 끌 때 변화)
-------------------------------------------------------------------------------
function es_flasks()
	local itemsTab = build.itemsTab
	itemsTab:PopulateSlots()
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local res = { base = pickStats(calcBase), flasks = { } }
	for _, sname in ipairs(ES_FLASK_SLOTS) do
		local slot = itemsTab.slots[sname]
		if slot then
			local item = itemsTab.items[slot.selItemId]
			local opts = { }
			for _, id in ipairs(slot.items or { }) do
				local it = itemsTab.items[id]
				if it then opts[#opts + 1] = { id = id, name = it.name, title = it.title, base = it.baseName, rarity = it.rarity } end
			end
			local e = { slot = sname, active = slot.active == true, item = itemInfo(item), options = opts }
			if item then
				-- 켜져 있으면 껐을 때, 꺼져 있으면 켰을 때 (PoB 툴팁과 같은 toggleFlask)
				e.toggled = pickStats(calcFunc(esToggle(sname, item)))
			end
			res.flasks[#res.flasks + 1] = e
		end
	end
	return res
end

-------------------------------------------------------------------------------
-- 아이템 만들기 (PoB 의 Craft item / 유니크·레어 DB / 아이템 텍스트 붙여넣기)
-- 작업 중인 아이템(esDraft)을 Lua 쪽에 두고 조금씩 바꾼다.
-------------------------------------------------------------------------------
local esDraft = nil
local CATALYST_NAMES = { "Abrasive", "Accelerating", "Dextral", "Fertile", "Imbued", "Intrinsic", "Noxious", "Prismatic",
	"Sinistral", "Tempering", "Turbulent", "Unstable" }
local esDraftSlot = nil

local function ensureItemDBs()
	local n = 0
	while (main.uniqueDB.loading or main.rareDB.loading) and n < 5000 do
		frame()
		n = n + 1
	end
end

local function makeBaseItem(baseEntry, rarity, title)
	local item = es_newobj("Item")
	item.name = baseEntry.name
	item.base = baseEntry.base
	item.baseName = baseEntry.name
	item.buffModLines = { }
	item.enchantModLines = { }
	item.runeModLines = { }  -- PoB2: 룬 줄 (PoE1 엔 없음) — 초기화 안 하면 BuildAndParseRaw 에서 nil 길이 오류
	item.classRequirementModLines = { }
	item.scourgeModLines = { }
	item.implicitModLines = { }
	item.explicitModLines = { }
	item.crucibleModLines = { }
	local t = baseEntry.base.type
	if t == "Amulet" or t == "Belt" or t == "Jewel" or t == "Quiver" or t == "Ring" or t == "Graft" then
		item.quality = nil
	else
		item.quality = 0
	end
	if (baseEntry.base.flask or t == "Tincture" or (t == "Jewel" and baseEntry.base.subType == "Charm")) and rarity == "RARE" then
		rarity = "MAGIC"
	end
	if rarity == "MAGIC" or rarity == "RARE" then item.crafted = true end
	item.rarity = rarity
	if rarity == "RARE" then item.title = (title and title:match("%S")) and title or "New Item" end
	if baseEntry.base.implicit then
		local i = 1
		for line in baseEntry.base.implicit:gmatch("[^\n]+") do
			local modList, extra = modLib.parseMod(line)
			table.insert(item.implicitModLines, { line = line, extra = extra, modList = modList or { },
				modTags = baseEntry.base.implicitModTypes and baseEntry.base.implicitModTypes[i] or { } })
			i = i + 1
		end
	end
	item:NormaliseQuality()
	item:BuildAndParseRaw()
	if item.crafted then item:Craft() end
	return item
end

local function findBase(name)
	for _, list in pairs(data.itemBaseLists) do
		for _, b in ipairs(list) do
			if b.name == name then return b end
		end
	end
end

-- 슬롯에 넣을 수 있는 유니크 / 레어 템플릿 / 베이스 목록
function es_item_catalog(slotName)
	ensureItemDBs()
	local itemsTab = build.itemsTab
	local allSlots = (slotName == nil or slotName == "")  -- 슬롯 없이 부르면(＋아이템 추가) 전부
	local function valid(it)
		if allSlots then return true end
		local ok, r = pcall(function() return itemsTab:IsItemValidForSlot(it, slotName) end)
		return ok and r
	end
	local res = { uniques = { }, rares = { }, baseTypes = { } }
	for name, it in pairs(main.uniqueDB.list) do
		if valid(it) then
			res.uniques[#res.uniques + 1] = { name = name, base = it.baseName, level = it.requirements and it.requirements.level or 0 }
		end
	end
	for name, it in pairs(main.rareDB.list) do
		if valid(it) then res.rares[#res.rares + 1] = { name = name, base = it.baseName } end
	end
	for _, typeName in ipairs(data.itemBaseTypeList) do
		local list = data.itemBaseLists[typeName]
		local ok, sample = pcall(makeBaseItem, list[1], "NORMAL")
		if ok and sample and valid(sample) then
			local bases = { }
			for _, b in ipairs(list) do
				bases[#bases + 1] = { name = b.name, level = b.base.req and b.base.req.level or 0, implicit = b.base.implicit }
			end
			res.baseTypes[#res.baseTypes + 1] = { type = typeName, bases = bases }
		end
	end
	table.sort(res.uniques, function(a, b) return a.name < b.name end)
	table.sort(res.rares, function(a, b) return a.name < b.name end)
	return res
end

local function lineInfo(item, ml, kind, idx)
	local hasRange = ml.line:match("%(%-?[%d%.]+%-%-?[%d%.]+%)") ~= nil
	local shown = hasRange and itemLib.applyRange(ml.line, ml.range or main.defaultItemAffixQuality or 0.5, ml.valueScalar or 1) or ml.line
	return { kind = kind, idx = idx, line = shown, template = ml.line, hasRange = hasRange or nil,
		range = ml.range, crafted = ml.crafted or nil, prefix = ml.prefix or nil, suffix = ml.suffix or nil,
		active = item:CheckModLineVariant(ml) or nil }
end

local affixCache = { }

-- 접두/접미로 고를 수 있는 옵션 묶음 (PoB UpdateAffixControl 과 같은 묶음: statOrder 가 같은 티어들을 한 줄로)
local function affixGroups(item, affixType)
	local inf = ""
	for _, ii in ipairs((itemLib.influenceInfo and itemLib.influenceInfo.default) or { }) do if item[ii.key] then inf = inf .. ii.key .. "," end end
	local key = tostring(item.baseName) .. "|" .. tostring(item.rarity) .. "|" .. affixType .. "|" .. inf
	if affixCache[key] then return affixCache[key] end
	local list = { }
	for modId, mod in pairs(item.affixes or { }) do
		-- PoB2: CheckIfModIsDelve/CanHaveMod(PoE1) 제거됨 → GetModSpawnWeight 로 그 아이템에 뜰 수 있는 옵션만
		if mod.type == affixType and item:GetModSpawnWeight(mod) > 0 then
			list[#list + 1] = modId
		end
	end
	table.sort(list, function(a, b)
		local ma, mb = item.affixes[a], item.affixes[b]
		for i = 1, math.max(#ma, #mb) do
			if not ma[i] then return true elseif not mb[i] then return false
			elseif ma.statOrder[i] ~= mb.statOrder[i] then return ma.statOrder[i] < mb.statOrder[i] end
		end
		if ma.level ~= mb.level then return ma.level < mb.level end
		return a < b
	end)
	local groups, last, lastOrder = { }, nil, nil
	for _, modId in ipairs(list) do
		local mod = item.affixes[modId]
		local orderKey = table.concat(mod.statOrder, ",")
		if not last or lastOrder ~= orderKey then
			last = { label = table.concat(mod, " / "), group = mod.group, tiers = { } }
			groups[#groups + 1] = last
			lastOrder = orderKey
		end
		last.tiers[#last.tiers + 1] = { modId = modId, text = table.concat(mod, " / "), level = mod.level, affix = mod.affix }
		if #last.tiers == 2 then
			last.label = last.label:gsub("%(%-?[%d%.]+%-%-?[%d%.]+%)", "#"):gsub("%-?%d+%.?%d*", "#")
		end
	end
	affixCache[key] = groups
	return groups
end

-- PoB ItemsTab '모드 추가' 팝업과 같은 특수 모드 소스: 에센스 / 훼손 / 타락.
-- 일반 접두·접미는 affixGroups(접두/접미 편집칸)에, 직접 입력은 자유 입력칸에 이미 있다.
local DESEC_TAGS = { ulaman_mod = true, amanamu_mod = true, kurgal_mod = true, unveiled_mod = true }

local function cleanLines(mod)
	local t = { }
	for _, l in ipairs(mod) do if type(l) == "string" then t[#t + 1] = l end end
	return t
end

local function specialModList(item, source)
	local out = { }
	if not (item and item.affixes) then return out end
	if source == "essence" then
		local itemType = (item.type == "Staff" and item.base.subType) or item.type
		for _, essence in pairs(data.essences or { }) do
			local modId = essence.mods and essence.mods[itemType]
			local mod = modId and ((item.affixes and item.affixes[modId]) or (data.itemMods.Exclusive and data.itemMods.Exclusive[modId]))
			if mod then
				out[#out + 1] = { key = "ess:" .. essence.name, lines = cleanLines(mod), mtype = mod.type or "Suffix",
					modTags = mod.modTags, note = essence.name, sort1 = essence.type or 0, sort2 = essence.tierLevel or 0 }
			end
		end
	elseif source == "desecrated" then
		for modId, mod in pairs((data.itemMods.Desecrated) or { }) do
			local desec = false
			for _, tag in ipairs(mod.modTags or { }) do if DESEC_TAGS[tag] then desec = true break end end
			if desec and item:GetModSpawnWeight(mod) > 0 then
				out[#out + 1] = { key = "des:" .. modId, lines = cleanLines(mod), mtype = mod.type or "Suffix",
					modTags = mod.modTags, note = "", sort1 = 0, sort2 = mod.level or 0 }
			end
		end
	elseif source == "corrupted" then
		for modId, mod in pairs((data.itemMods.Corruption) or { }) do
			if item:GetModSpawnWeight(mod) > 0 then
				out[#out + 1] = { key = "cor:" .. modId, lines = cleanLines(mod), mtype = mod.type or "implicit",
					modTags = mod.modTags, note = "", sort1 = 0, sort2 = mod.level or 0 }
			end
		end
	end
	table.sort(out, function(a, b)
		if a.sort1 ~= b.sort1 then return a.sort1 > b.sort1 end
		if a.sort2 ~= b.sort2 then return a.sort2 > b.sort2 end
		return (a.key or "") < (b.key or "")
	end)
	return out
end

-- 특수 모드 한 가지를 draft 아이템에 추가 옵션 줄로 붙인다 (PoB addModifier 와 동일: explicit + custom).
local function applySpecialMod(item, source, key)
	for _, e in ipairs(specialModList(item, source)) do
		if e.key == key then
			item.explicitModLines = item.explicitModLines or { }
			for _, l in ipairs(e.lines) do
				local ml = { line = l, modTags = e.modTags or { }, custom = true }
				if source == "desecrated" then ml.desecrated = true end
				table.insert(item.explicitModLines, ml)
			end
			item:BuildAndParseRaw()
			return true
		end
	end
	return false
end

local function draftInfo(withAffixes)
	local item = esDraft
	if not item then return { error = "no draft" } end
	local info = { name = item.name, title = item.title, base = item.baseName, rarity = item.rarity,
		crafted = item.crafted or nil, quality = item.quality, raw = item:BuildRaw(), lines = { },
		variants = item.variantList, variant = item.variant, affixLimit = item.affixLimit,
		catalyst = item.catalyst and CATALYST_NAMES[item.catalyst] or nil, catalystQuality = item.catalystQuality, influences = { } }
	for _, ii in ipairs((itemLib.influenceInfo and itemLib.influenceInfo.default) or { }) do
		if item[ii.key] then info.influences[#info.influences + 1] = ii.display end
	end
	for _, key in ipairs({ "enchant", "implicit", "explicit" }) do
		for i, ml in ipairs(item[key .. "ModLines"] or { }) do
			info.lines[#info.lines + 1] = lineInfo(item, ml, key, i)
		end
	end
	if withAffixes and not item.crafted and item.affixes and item.rarity ~= "UNIQUE" and item.rarity ~= "RELIC" then
		-- 게임에서 가져온 일반·마법·희귀 아이템: 줄마다 옵션 목록에서 골라 바꿀 수 있게
		info.prefixGroups = affixGroups(item, "Prefix")
		info.suffixGroups = affixGroups(item, "Suffix")
	end
	if item.crafted and item.affixes then
		local pl = item.prefixes.limit or (item.affixLimit / 2)
		local sl = item.suffixes.limit or (item.affixLimit / 2)
		info.prefixLimit, info.suffixLimit = pl, sl
		info.prefixes, info.suffixes = { }, { }
		for i = 1, pl do local a = item.prefixes[i] or { } info.prefixes[i] = { modId = a.modId or "None", range = a.range } end
		for i = 1, sl do local a = item.suffixes[i] or { } info.suffixes[i] = { modId = a.modId or "None", range = a.range } end
		if withAffixes then
			info.prefixGroups = affixGroups(item, "Prefix")
			info.suffixGroups = affixGroups(item, "Suffix")
		end
	end
	-- 대상 슬롯에 꼈을 때 (지금 장비 대비)
	if esDraftSlot and build.itemsTab.slots[esDraftSlot] then
		local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
		info.base_stats = pickStats(calcBase)
		local ok, out = pcall(calcFunc, { repSlotName = esDraftSlot, repItem = item })
		if ok then info.stats = pickStats(out) end
		info.valid = build.itemsTab:IsItemValidForSlot(item, esDraftSlot) or nil
	end
	return info
end

function es_draft_new(specJson)
	local spec = (require "dkjson").decode(specJson) or { }
	ensureItemDBs()
	esDraftSlot = spec.slot
	local item
	if spec.from == "unique" then
		local src = main.uniqueDB.list[spec.name]
		if not src then return { error = "유니크를 찾을 수 없습니다" } end
		item = es_copy_item(src)
	elseif spec.from == "rare" then
		local src = main.rareDB.list[spec.name]
		if not src then return { error = "템플릿을 찾을 수 없습니다" } end
		item = es_copy_item(src)
	elseif spec.from == "base" then
		local b = findBase(spec.base)
		if not b then return { error = "베이스를 찾을 수 없습니다" } end
		item = makeBaseItem(b, spec.rarity or "RARE", spec.title)
	elseif spec.from == "equipped" then
		local slot = build.itemsTab.slots[spec.slot]
		local src = slot and build.itemsTab.items[slot.selItemId]
		if not src then return { error = "장착된 아이템이 없습니다" } end
		item = es_copy_item(src)
	else
		item = es_newobj("Item", spec.raw or "")
	end
	if not item or not item.base then return { error = "아이템을 해석하지 못했습니다" } end
	item:BuildModList()
	esDraft = item
	return draftInfo(true)
end

function es_draft_edit(specJson)
	local spec = (require "dkjson").decode(specJson) or { }
	local item = esDraft
	if not item then return { error = "no draft" } end
	if spec.slot then esDraftSlot = spec.slot end  -- ＋아이템 추가: 넣을 부위를 바꾸면 '지금 장비 대비' 다시 계산
	if spec.variant then
		item.variant = tonumber(spec.variant)
		item:BuildAndParseRaw()
	end
	if spec.quality ~= nil and item.quality ~= nil then
		item.quality = tonumber(spec.quality) or item.quality
		item:BuildAndParseRaw()
	end
	if spec.title and item.rarity == "RARE" then
		item.title = spec.title
		item:BuildAndParseRaw()
	end
	if spec.range then
		-- {kind, idx, value}: 유동 수치 한 줄
		local ml = (item[spec.range.kind .. "ModLines"] or { })[tonumber(spec.range.idx)]
		if ml then
			ml.range = math.max(0, math.min(1, tonumber(spec.range.value) or 0.5))
			item:BuildAndParseRaw()
		end
	end
	if spec.allRange then
		for _, key in ipairs({ "implicit", "explicit" }) do
			for _, ml in ipairs(item[key .. "ModLines"] or { }) do
				if ml.line:match("%(%-?[%d%.]+%-%-?[%d%.]+%)") then ml.range = tonumber(spec.allRange) end
			end
		end
		item:BuildAndParseRaw()
	end
	if spec.affix and item.crafted then
		local a = spec.affix  -- {table="prefixes"/"suffixes", index, modId, range}
		item[a.table][tonumber(a.index)] = { modId = a.modId or "None", range = tonumber(a.range) or 0.5 }
		item:Craft()
	end
	if spec.line then
		-- 옵션 한 줄 고치기 / 지우기 (text 가 "" 이면 삭제) — 범위 없는 일반 레어·게임에서 가져온 아이템용
		local lines = item[spec.line.kind .. "ModLines"]
		local i = tonumber(spec.line.idx)
		if lines and lines[i] then
			if spec.line.text == nil or spec.line.text == "" then
				table.remove(lines, i)
			else
				lines[i].line = spec.line.text
				lines[i].range = nil
			end
			item:BuildAndParseRaw()
		end
	end
	if spec.setMod then
		-- 옵션 목록에서 고른 옵션으로 한 줄 바꾸기(idx) 또는 추가(idx 없음). 수치는 PoB 와 같은 applyRange
		local s = spec.setMod
		local mod = item.affixes and item.affixes[s.modId]
		if mod then
			local key = (s.kind or "explicit") .. "ModLines"
			item[key] = item[key] or { }
			local lines = item[key]
			local newLines = { }
			for _, l in ipairs(mod) do
				local ml = { line = itemLib.applyRange(l, tonumber(s.range) or 0.5), modTags = mod.modTags or { } }
				if mod.type == "Prefix" then ml.prefix = true elseif mod.type == "Suffix" then ml.suffix = true end
				newLines[#newLines + 1] = ml
			end
			local idx = tonumber(s.idx)
			if idx and lines[idx] then
				table.remove(lines, idx)
				for k = #newLines, 1, -1 do table.insert(lines, idx, newLines[k]) end
			else
				for _, nl in ipairs(newLines) do table.insert(lines, nl) end
			end
			item:BuildAndParseRaw()
		end
	end
	if spec.addLine and spec.addLine.text and spec.addLine.text ~= "" then
		local key = (spec.addLine.kind or "explicit") .. "ModLines"
		item[key] = item[key] or { }
		local ml = { line = spec.addLine.text, modTags = { } }
		if spec.addLine.crafted then ml.crafted = true end
		table.insert(item[key], ml)
		item:BuildAndParseRaw()
	end
	if spec.special and spec.special.source and spec.special.key then
		-- 특수 모드(에센스/훼손/타락) 한 줄 추가. 추가 후엔 보통 옵션 줄처럼 ✕ 로 지우고 수치 조절 가능
		applySpecialMod(item, spec.special.source, spec.special.key)
	end
	if spec.raw then
		local it = es_newobj("Item", spec.raw)
		if it and it.base then item = it esDraft = it end
	end
	item:BuildModList()
	return draftInfo(spec.affix == nil and spec.raw ~= nil)
end

function es_draft_info()
	return draftInfo(true)
end

-- 특수 모드 소스별 목록 (에센스/훼손/타락) — 각 모드: {key, lines(원문 줄들), mtype, note}
function es_draft_specials()
	local item = esDraft
	if not item then return { error = "no draft" } end
	local res = { }
	for _, source in ipairs({ "essence", "desecrated", "corrupted" }) do
		local list = { }
		for _, e in ipairs(specialModList(item, source)) do
			list[#list + 1] = { key = e.key, lines = e.lines, mtype = e.mtype, note = e.note }
		end
		res[source] = list
	end
	return res
end

-------------------------------------------------------------------------------
-- (베타) 슬롯별 DPS 최적 옵션 찾기
--   1) 접두·접미 옵션을 하나씩 붙여 DPS 순으로 줄 세움
--   2) 상위 3+3 으로 시작 → 한 칸씩 다른 후보로 바꿔 보며 더 좋아지면 교체 (시너지·캡 반영)
--   지금 템보다 DPS 가 낮게 나와도 가장 덜 떨어지는 조합을 돌려준다.
-------------------------------------------------------------------------------
local INFLUENCES = { "shaper", "elder", "adjudicator", "basilisk", "crusader", "eyrie" }
local CATALYSTS = { "Abrasive", "Accelerating", "Dextral", "Fertile", "Imbued", "Intrinsic", "Noxious", "Prismatic",
	"Sinistral", "Tempering", "Turbulent", "Unstable" }

function es_optimize(specJson)
	local spec = (require "dkjson").decode(specJson) or { }
	ensureItemDBs()
	local slotName = spec.slot
	local itemsTab = build.itemsTab
	local slot = itemsTab.slots[slotName]
	if not slot then return { error = "슬롯을 찾을 수 없습니다" } end
	local cur = itemsTab.items[slot.selItemId]
	local baseName = (spec.base and spec.base ~= "") and spec.base or (cur and cur.baseName)
	local b = baseName and findBase(baseName)
	if not b then return { error = "베이스를 골라 주세요 (지금 이 슬롯이 비어 있음)" } end
	local item = makeBaseItem(b, "RARE", "DPS Optimized")
	if not item.affixes or not itemsTab:IsItemValidForSlot(item, slotName) then
		return { error = "이 슬롯에 넣을 수 없는 베이스입니다" }
	end
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local key = (calcBase.FullDPS and calcBase.FullDPS > 0) and "FullDPS" or "CombinedDPS"
	local rng = tonumber(spec.range) or 1
	local tierLimit = math.max(1, tonumber(spec.tier) or 1)
	local pl = item.prefixes.limit or (item.affixLimit / 2)
	local sl = item.suffixes.limit or (item.affixLimit / 2)
	local nCalc = 0
	local t = b.base.type
	local jewellery = (t == "Ring" or t == "Amulet" or t == "Belt")
	local canInfluence = spec.influence ~= false and item.base.influenceTags ~= nil
	local useCatalyst = spec.catalyst ~= false and jewellery

	local function setInfluences(list)
		for _, k in ipairs(INFLUENCES) do item[k] = nil end
		for _, k in ipairs(list or { }) do item[k] = true end
	end
	local function setAffixes(pre, suf)
		for i = 1, pl do item.prefixes[i] = { modId = pre[i] or "None", range = rng } end
		for i = 1, sl do item.suffixes[i] = { modId = suf[i] or "None", range = rng } end
		item:Craft()
	end
	local function score(pre, suf)
		setAffixes(pre, suf)
		nCalc = nCalc + 1
		local out = calcFunc({ repSlotName = slotName, repItem = item })
		return out[key] or 0, out
	end
	local function ids(list) local r = { } for i, c in ipairs(list) do r[i] = c.modId end return r end
	local function cands(groups, kind)
		local list = { }
		for _, g in ipairs(groups) do
			if spec.noSocketed and g.label:match("^Socketed Gems") then goto continue end
			do
			local n = #g.tiers
			local idx = math.max(1, n - tierLimit + 1)
			local tt = g.tiers[idx]
			list[#list + 1] = { modId = tt.modId, group = g.group, label = g.label, text = tt.text,
				tier = n - idx + 1, level = tt.level, kind = kind }
			end
			::continue::
		end
		return list
	end
	local function pick(list, n, used)
		local out = { }
		for _, c in ipairs(list) do
			if #out >= n then break end
			if not (c.group and used[c.group]) then
				out[#out + 1] = c
				if c.group then used[c.group] = true end
			end
		end
		return out
	end

	-- 한 가지 영향력 조합(+촉매)에서 최적 6옵션
	local function core(infl)
		setInfluences(infl)
		local preC = cands(affixGroups(item, "Prefix"), "prefix")
		local sufC = cands(affixGroups(item, "Suffix"), "suffix")
		local empty = score({ }, { })
		for _, c in ipairs(preC) do c.solo = score({ c.modId }, { }) - empty end
		for _, c in ipairs(sufC) do c.solo = score({ }, { c.modId }) - empty end
		table.sort(preC, function(x, y) return x.solo > y.solo end)
		table.sort(sufC, function(x, y) return x.solo > y.solo end)
		local used = { }
		local pre = pick(preC, pl, used)
		local suf = pick(sufC, sl, used)
		local best, bestOut = score(ids(pre), ids(suf))
		local K = 14
		for _ = 1, 10 do
			local bestSwap
			for _, side in ipairs({ { list = pre, cand = preC, lim = pl }, { list = suf, cand = sufC, lim = sl } }) do
				local usedG = { }
				for _, c in ipairs(pre) do if c.group then usedG[c.group] = (usedG[c.group] or 0) + 1 end end
				for _, c in ipairs(suf) do if c.group then usedG[c.group] = (usedG[c.group] or 0) + 1 end end
				local positions = #side.list < side.lim and (#side.list + 1) or #side.list
				for p = 1, positions do
					local old = side.list[p]
					for ci = 1, math.min(K, #side.cand) do
						local c = side.cand[ci]
						local inUse = false
						for _, x in ipairs(side.list) do if x.modId == c.modId then inUse = true end end
						local gUsed = c.group and ((usedG[c.group] or 0) - ((old and old.group == c.group) and 1 or 0)) > 0
						if not inUse and not gUsed then
							side.list[p] = c
							local s, out = score(ids(pre), ids(suf))
							side.list[p] = old
							if s > best * 1.0000001 + 1e-9 and (not bestSwap or s > bestSwap.s) then
								bestSwap = { side = side, p = p, c = c, s = s, out = out }
							end
						end
					end
				end
			end
			if not bestSwap then break end
			bestSwap.side.list[bestSwap.p] = bestSwap.c
			best, bestOut = bestSwap.s, bestSwap.out
		end
		return { infl = infl, best = best, out = bestOut, pre = pre, suf = suf, preC = preC, sufC = sufC, empty = empty }
	end

	-- 영향력: 없음 / 하나씩 6가지 → 효과 있던 상위 영향력끼리 2개 조합 (한 아이템 최대 2개)
	local tried = { }
	local function try(infl)
		local r = core(infl)
		tried[#tried + 1] = { infl = infl, best = r.best }
		return r
	end
	local bestR = try({ })
	if canInfluence then
		local singles = { }
		for _, k in ipairs(INFLUENCES) do
			local r = try({ k })
			singles[#singles + 1] = r
			if r.best > bestR.best then bestR = r end
		end
		table.sort(singles, function(x, y) return x.best > y.best end)
		local top = { }
		for i = 1, math.min(4, #singles) do
			if singles[i].best > tried[1].best * 1.0005 then top[#top + 1] = singles[i].infl[1] end
		end
		for i = 1, #top do
			for j = i + 1, #top do
				local r = try({ top[i], top[j] })
				if r.best > bestR.best then bestR = r end
			end
		end
	end

	-- 악세서리: 특수 퀄리티(촉매) 20% 중 가장 좋은 것 → 그 촉매 기준으로 옵션 다시 다듬기
	local bestCat
	if useCatalyst then
		setInfluences(bestR.infl)
		local baseScore = bestR.best
		local bestCatScore = baseScore
		for ci = 1, #CATALYSTS do
			item.catalyst = ci
			item.catalystQuality = 20
			local s = score(ids(bestR.pre), ids(bestR.suf))
			if s > bestCatScore * 1.0000001 then bestCat, bestCatScore = ci, s end
		end
		if bestCat then
			item.catalyst = bestCat
			item.catalystQuality = 20
			local r = core(bestR.infl)
			if r.best >= bestCatScore then bestR = r
			else
				bestR.best = bestCatScore
				bestR.best, bestR.out = score(ids(bestR.pre), ids(bestR.suf))
			end
		else
			item.catalyst = nil
			item.catalystQuality = nil
		end
	end
	setInfluences(bestR.infl)
	local pre, suf, best = bestR.pre, bestR.suf, bestR.best

	-- 고른 옵션마다 기여도 (그 옵션만 뺐을 때 DPS 감소)
	local chosen = { }
	for _, side in ipairs({ pre, suf }) do
		for i, c in ipairs(side) do
			local saved = side[i]
			table.remove(side, i)
			local s = score(ids(pre), ids(suf))
			table.insert(side, i, saved)
			chosen[#chosen + 1] = { modId = c.modId, label = c.label, text = c.text, tier = c.tier, kind = c.kind,
				solo = c.solo, contrib = best - s }
		end
	end
	local _, finalOut = score(ids(pre), ids(suf))
	item:BuildModList()
	esDraft = item
	esDraftSlot = slotName
	local function rank(list)
		local r = { }
		for i, c in ipairs(list) do
			if i > 20 then break end
			r[#r + 1] = { label = c.label, text = c.text, tier = c.tier, solo = c.solo }
		end
		return r
	end
	local inflNames = { }
	for _, k in ipairs(bestR.infl) do
		for _, ii in ipairs((itemLib.influenceInfo and itemLib.influenceInfo.default) or { }) do if ii.key == k then inflNames[#inflNames + 1] = ii.display end end
	end
	return { key = key, empty = bestR.empty, base = pickStats(calcBase), final = pickStats(finalOut),
		current = cur and cur.name or "", baseName = baseName, chosen = chosen,
		mainSlot = (build.skillsTab.socketGroupList[build.mainSocketGroup] or { }).slot,
		influences = inflNames, catalyst = bestCat and CATALYSTS[bestCat] or nil,
		quality = item.quality, jewellery = jewellery or nil, canInfluence = canInfluence or nil,
		tried = #tried, prefixRank = rank(bestR.preC), suffixRank = rank(bestR.sufC), calcs = nCalc, draft = draftInfo(true) }
end
-- 지금 장착된 아이템을 고친 내용으로 바꿔치기 (같은 아이템 id — 빌드 아이템 목록이 늘지 않음)
function es_draft_replace(slotName)
	local item = esDraft
	if not item then return { error = "no draft" } end
	local itemsTab = build.itemsTab
	local slot = itemsTab.slots[slotName]
	local old = slot and itemsTab.items[slot.selItemId]
	if not old then return es_draft_equip(slotName) end
	local fresh = es_copy_item(item)
	fresh.id = old.id
	local before = slot.nodeId and allocIds()
	itemsTab:AddItem(fresh, true)  -- 같은 id 면 교체 (클러스터 주얼이면 PoB 가 트리 다시 구성)
	if before then reallocIds(before) end
	itemsTab:PopulateSlots()
	itemsTab:AddUndoState()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return { ok = true }
end

-- 만든 아이템을 빌드에 추가하고 슬롯에 장착
function es_draft_equip(slotName)
	local item = esDraft
	if not item then return { error = "no draft" } end
	local itemsTab = build.itemsTab
	if not itemsTab:IsItemValidForSlot(item, slotName) then return { error = "이 슬롯에 넣을 수 없는 아이템입니다" } end
	local fresh = es_copy_item(item)
	itemsTab:AddItem(fresh, true)
	return es_set_slot(slotName, fresh.id)
end

-- ＋아이템 추가: 빌드 아이템 목록에만 넣는다 (장착은 안 함 — 각 부위 드롭다운에 선택지로 뜸)
function es_draft_add()
	local item = esDraft
	if not item then return { error = "no draft" } end
	local itemsTab = build.itemsTab
	local fresh = es_copy_item(item)
	itemsTab:AddItem(fresh, true)  -- noAutoEquip = true
	itemsTab:PopulateSlots()
	itemsTab:AddUndoState()
	build.buildFlag = true
	frame()
	return { ok = true, id = fresh.id }
end

-- ＋아이템 추가: 지금 만든 draft 가 들어갈 수 있는 실제 장비 부위들 (라벨·현재 아이템 포함)
function es_draft_slots()
	local item = esDraft
	if not item then return { error = "no draft" } end
	local itemsTab = build.itemsTab
	local eq = es_equipment()
	local out = { }
	for _, s in ipairs(eq.slots) do
		local ok, v = pcall(function() return itemsTab:IsItemValidForSlot(item, s.slot) end)
		if ok and v then
			out[#out + 1] = { slot = s.slot, label = s.label, kind = s.kind,
				current = s.item and s.item.name or nil, title = s.item and s.item.title or nil,
				base = s.item and s.item.base or nil, rarity = s.item and s.item.rarity or nil }
		end
	end
	return { slots = out }
end

-------------------------------------------------------------------------------
-- 버들가지 제웅 (3.30 Wickerman): 머리 / 몸통 / 팔 / 다리 칸
-------------------------------------------------------------------------------
local wickerCatalog
function es_wicker_catalog()
	if wickerCatalog then return wickerCatalog end
	local out, seen = { }, { }
	for _, raw in ipairs(data.viscera or { }) do
		local lines = { }
		for l in raw:gmatch("[^\r\n]+") do
			l = l:gsub("^%s+", ""):gsub("%s+$", "")
			if l ~= "" then lines[#lines + 1] = l end
		end
		local name, base = lines[1], lines[2]
		local b = base and data.itemBases[base]
		local slot
		for tag in pairs(b and b.tags or { }) do
			local s = tag:match("^viscera_(%a+)$")
			if s then slot = s:gsub("^%l", string.upper) end
		end
		local n = tonumber((lines[3] or ""):match("^Implicits: (%d+)")) or 0
		local mods = { }
		for i = 4, 3 + n do mods[#mods + 1] = lines[i] end
		local key = (name or "") .. "\n" .. table.concat(mods, "\n")
		if slot and #mods > 0 and not seen[key] then
			seen[key] = true
			local tier = name:match("^Lesser ") and 1 or name:match("^Greater ") and 3 or 2
			out[#out + 1] = { name = name, base = base, slot = slot, tier = tier, mods = mods }
		end
	end
	wickerCatalog = out
	return out
end

function es_wicker_state()
	local res = { active = build.spec.treeVersion:find("3_30") ~= nil, slots = { } }
	for _, name in ipairs(WICKER_SLOTS) do
		local s = build.itemsTab.slots[name]
		local it = s and build.itemsTab.items[s.selItemId]
		if it then
			local lines = { }
			for _, l in ipairs(it.implicitModLines or { }) do lines[#lines + 1] = l.line end
			for _, l in ipairs(it.explicitModLines or { }) do lines[#lines + 1] = l.line end
			res.slots[name] = { name = it.title or it.name, base = it.baseName, lines = lines }
		end
	end
	return res
end

-- 칸의 제웅 아이템을 빼고(빌드 아이템 목록에서도 지움) raw 가 있으면 새로 만들어 끼움
function es_wicker_put(slotName, raw)
	local itemsTab = build.itemsTab
	local ok = false
	for _, n in ipairs(WICKER_SLOTS) do if n == slotName then ok = true end end
	local slot = ok and itemsTab.slots[slotName]
	if not slot then return { error = "제웅 칸을 찾을 수 없습니다: " .. tostring(slotName) } end
	local item
	if raw and raw ~= "" then
		item = es_newobj("Item", raw)
		if not item.base or item.type ~= "Viscera" or not itemsTab:IsItemValidForSlot(item, slotName) then
			return { error = "이 칸에 넣을 수 없는 제웅 부위입니다" }
		end
	end
	local old = itemsTab.items[slot.selItemId]
	if old then
		slot:SetSelItemId(0)
		itemsTab:DeleteItem(old)
	end
	if item then
		itemsTab:AddItem(item, true)
		slot:SetSelItemId(item.id)
	end
	itemsTab:PopulateSlots()
	itemsTab:AddUndoState()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return { ok = true }
end

-------------------------------------------------------------------------------
-- 스킬 젬 레벨 / 퀄리티 (PoB Skills 탭의 Level / Quality 칸과 같은 처리)
-------------------------------------------------------------------------------
function es_set_gem(groupIdx, gemIdx, level, quality, enabled, side)
	local group = build.skillsTab.socketGroupList[groupIdx]
	local gem = group and group.gemList[gemIdx]
	if not gem then return { error = "젬을 찾을 수 없습니다" } end
	if level then gem.level = math.max(1, math.floor(level)) end
	if quality then gem.quality = math.max(0, math.floor(quality)) end
	if enabled ~= nil and (side == 1 or side == 2) then
		-- 바알 젬의 한쪽 스킬만 (젬 자체를 끄면 두 스킬이 같이 사라짐)
		gem["enableGlobal" .. side] = enabled and true or false
		if enabled then gem.enabled = true end
	elseif enabled ~= nil then
		gem.enabled = enabled and true or false
	end
	build.skillsTab:ProcessSocketGroup(group)
	build.skillsTab:AddUndoState()
	build.modFlag = true
	build.buildFlag = true
	frame()
	return { ok = true }
end

-- 젬마다 레벨 +1 / -1, 퀄리티 +5 했을 때의 결과 (실제로 바꿔 계산하고 되돌림)
-- skip/limit: 앞에서 skip 개를 건너뛰고 limit 개만 (나눠 계산 → 그 사이 Ctrl+C 비교 등이 끼어들 수 있게).
-- 남은 젬이 있으면 res.next = 다음 skip.
function es_gem_impact(skip, limit)
	skip, limit = skip or 0, limit or 1e9
	local res = { base = pickStats(build.calcsTab.mainOutput), gems = { } }
	local k, done = 0, 0
	local function run(group, gem, field, value)
		local old = gem[field]
		gem[field] = value
		build.skillsTab:ProcessSocketGroup(group)
		build.buildFlag = true
		frame()
		local out = pickStats(build.calcsTab.mainOutput)
		gem[field] = old
		build.skillsTab:ProcessSocketGroup(group)
		return out
	end
	for gi, group in ipairs(build.skillsTab.socketGroupList) do
		if group.enabled ~= false then
			for i, gem in ipairs(group.gemList or { }) do
				if gem.enabled ~= false and gem.gemData and not gem.fromItem then
					k = k + 1
					if k > skip then
						if done >= limit then
							res.next = k - 1
							break
						end
						local e = { group = gi, gem = i }
						e.up = run(group, gem, "level", (gem.level or 1) + 1)
						if (gem.level or 1) > 1 then e.down = run(group, gem, "level", gem.level - 1) end
						e.qual = run(group, gem, "quality", (gem.quality or 0) + 5)
						res.gems[#res.gems + 1] = e
						done = done + 1
					end
				end
			end
		end
		if res.next then break end
	end
	if done > 0 then
		build.buildFlag = true
		frame()
	end
	return res
end

-- 방어구 고유 방어력 (방어도 · 회피 · 에너지 보호막 · 수호). item.armourData 는 기본값 + 이 장비의 +수치 · % 증가 ·
-- 퀄리티까지 반영한 값이고 PoB 계산(CalcDefence)은 이 값을 그대로 씀 → 0 으로 만들면 그 장비에서 오는 몫이 통째로 빠짐
-- (다른 곳의 % 증가도 이 장비 몫엔 0 에 곱해짐). RF 처럼 최대치에 비례하는 지속 피해도 같이 줄어듦.
local DEF_KEYS = { "Armour", "Evasion", "EnergyShield", "Ward" }
local function defInfo(item)
	local a = item and item.armourData
	if not a then return nil end
	local t, any = { }, false
	for _, k in ipairs(DEF_KEYS) do
		if (a[k] or 0) > 0 then
			t[k] = a[k]
			any = true
		end
	end
	return any and t or nil
end
local function parseDefs(spec)
	local t, any = { }, false
	for k in tostring(spec or ""):gmatch("%a+") do
		t[k] = true
		any = true
	end
	return t, any
end
local function zeroDefs(item, off)
	if item and item.armourData then
		for k in pairs(off) do
			if item.armourData[k] then item.armourData[k] = 0 end
		end
	end
end

-- 무기 자체 DPS (PoB 아이템 툴팁과 같은 값): (최소+최대)/2 × 초당 공격, 퀄리티 20% 로 했을 때 값도
local function weaponInfo(item)
	local w = item and item.weaponData and item.weaponData[1]
	if not w or not w.AttackRate or (w.TotalDPS or 0) <= 0 then return nil end
	local ranges = { }
	for _, t in ipairs({ "Fire", "Cold", "Lightning" }) do
		if w[t .. "Min"] then ranges[#ranges + 1] = { w[t .. "Min"], w[t .. "Max"], t } end
	end
	local r = { phys = w.PhysicalDPS or 0, ele = w.ElementalDPS or 0, chaos = w.ChaosDPS or 0, total = w.TotalDPS,
		aps = w.AttackRate, crit = w.CritChance, quality = item.quality or 0,
		locked = (item.corrupted or item.mirrored) and true or false,
		phys_range = w.PhysicalMin and { w.PhysicalMin, w.PhysicalMax } or nil, ele_ranges = ranges,
		chaos_range = w.ChaosMin and { w.ChaosMin, w.ChaosMax } or nil }
	if r.phys > 0 and r.quality < 20 and not r.locked then
		local ok, q20 = pcall(function()
			local c = es_copy_item(item)
			c.quality = 20
			c:BuildModList()
			return c.weaponData and c.weaponData[1]
		end)
		if ok and q20 and q20.PhysicalDPS then
			r.q20_phys = q20.PhysicalDPS
			r.q20_total = q20.TotalDPS
		end
	end
	return r
end

-- Compare an item (PoB/game English item text) against every slot it fits.
-- nodef: "EnergyShield,Armour" 처럼 끈 고유 방어력 (그 장비 몫을 0 으로)
function es_compare_item(itemText, nodef)
	local item = es_newobj("Item", itemText)
	if not item.base then
		return { error = "item could not be parsed" }
	end
	item:BuildModList()
	local defences = defInfo(item)
	local weapon = weaponInfo(item)
	zeroDefs(item, (parseDefs(nodef)))
	local itemsTab = build.itemsTab
	itemsTab:UpdateSockets()
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local res = { name = item.name, base = item.baseName, rarity = item.rarity, base_stats = pickStats(calcBase), slots = { },
		defences = defences, weapon = weapon }
	local jewelIndex = { }
	for i, nodeId in ipairs(sortedJewelSockets()) do jewelIndex[nodeId] = i end
	if item.type == "Flask" or item.type == "Charm" then
		-- 플라스크 · 호부(PoE2): 효과는 '사용 중'일 때만 → 지금 것도 켠 상태 vs 이것을 켠 상태로 비교.
		-- 같은 베이스가 장착된 칸이 있으면 그 칸만, 없으면 낄 수 있는 모든 칸.
		local cand, same = { }, { }
		for _, sname in ipairs(ES_FLASK_SLOTS) do
			local slot = itemsTab.slots[sname]
			if slot and itemsTab:IsItemValidForSlot(item, sname) then
				local cur = itemsTab.items[slot.selItemId]
				cand[#cand + 1] = sname
				if cur and cur.baseName == item.baseName then same[#same + 1] = sname end
			end
		end
		for _, sname in ipairs(#same > 0 and same or cand) do
			local slot = itemsTab.slots[sname]
			local cur = itemsTab.items[slot.selItemId]
			local base = res.base_stats
			if cur and not slot.active then base = pickStats(calcFunc(esToggle(sname, cur))) end
			local ov = esToggle(sname, (not slot.active) and item or nil)
			ov.repSlotName, ov.repItem = sname, item
			local stats = pickStats(calcFunc(ov))
			res.slots[#res.slots + 1] = {
				slot = sname, label = slot.label or sname, replacing = cur and cur.name or "",
				stats = stats, base = base, flask = true,
			}
		end
		res.note = "flask"
		return res
	end
	local wset = activeWeaponSet()
	for slotName, slot in pairs(itemsTab.slots) do
		if itemsTab:IsItemValidForSlot(item, slotName) and not slot.inactive
			and (not slot.weaponSet or slot.weaponSet == wset)
			and (slot.weaponSet or slot.shown()) and not slotName:find("^Flask") and not slotName:find("^Charm") then
			local selItem = itemsTab.items[slot.selItemId]
			local output
			local function heavyBase(it) return it and it.baseName and (it.baseName:find("Cluster Jewel") or it.baseName == "Timeless Jewel") end
			if slot.nodeId and (heavyBase(selItem) or item.baseName == "Timeless Jewel") and not item.clusterJewel then
				-- 트리 모양/노드를 바꾸는 주얼(클러스터·무궁한 주얼)이 걸리면 빠른 계산은 틀림 → 실제로 바꿔 끼고 계산
				if not item.id then itemsTab:AddItem(item, true) end
				local oldId = slot.selItemId
				local before = allocIds()
				slot:SetSelItemId(item.id)
				build.buildFlag = true
				frame()
				output = build.calcsTab.mainOutput
				local picked = pickStats(output)
				slot:SetSelItemId(oldId)
				reallocIds(before)
				build.buildFlag = true
				frame()
				output = picked
			else
				output = pickStats(calcFunc({ repSlotName = slotName, repItem = item }))
			end
			res.slots[#res.slots + 1] = {
				slot = slotName,
				label = slot.label or slotName,
				replacing = selItem and selItem.name or "",
				stats = output,
				jewel = slot.nodeId and jewelIndex[slot.nodeId] or nil,
				abyss = slotName:find("Abyssal") and true or nil,
			}
		end
	end
	if item.id then
		-- 계산용으로 잠깐 넣은 아이템 제거 (빌드 아이템 목록에 남기지 않음)
		itemsTab.items[item.id] = nil
		for i, id in ipairs(itemsTab.itemOrderList) do
			if id == item.id then table.remove(itemsTab.itemOrderList, i) break end
		end
	end
	if item.clusterJewel then res.note = "cluster" end
	-- 슬롯 순서 고정 (pairs 순서는 매번 달라서 무기 2 가 먼저 나오기도 함): 무기 1 → 무기 2 → … → 반지 1 → 반지 2 …
	local order = { ["Weapon 1"] = 1, ["Weapon 2"] = 2, ["Weapon 1 Swap"] = 3, ["Weapon 2 Swap"] = 4, ["Helmet"] = 5,
		["Body Armour"] = 6, ["Gloves"] = 7, ["Boots"] = 8, ["Amulet"] = 9, ["Ring 1"] = 10, ["Ring 2"] = 11,
		["Ring 3"] = 12, ["Belt"] = 13 }
	table.sort(res.slots, function(a, b)
		local ra, rb = order[a.slot] or 100 + (a.jewel or 0), order[b.slot] or 100 + (b.jewel or 0)
		if ra ~= rb then return ra < rb end
		return tostring(a.slot) < tostring(b.slot)
	end)
	return res
end

-- '왜 이렇게 바뀌나': 옵션 줄을 하나씩 빼고 다시 계산해서 줄마다 기여도를 구한다.
--  새 아이템 줄: (새 아이템 전체) - (그 줄 뺀 새 아이템)  → 이 줄이 주는 것
--  지금 장비 줄: (지금 상태) - (그 줄 뺀 지금 장비)      → 바꾸면 잃는 것
local EXPLAIN_KEYS = { "FullDPS", "CombinedDPS", "TotalEHP", "Life", "EnergyShield", "Mana",
	-- 재생 / RF 등 지속 피해를 뺀 순 회복 (PoB Net* 는 지속 피해가 있을 때만 있음)
	"LifeRegenRecovery", "EnergyShieldRegenRecovery", "NetLifeRegen", "NetEnergyShieldRegen", "NetManaRegen" }
local function explainPick(o)
	local t = { }
	for _, k in ipairs(EXPLAIN_KEYS) do
		local v = o and o[k]
		if type(v) == "number" and v == v then t[k] = (v == math.huge) and 1e300 or v end
	end
	if es_minion_in_main then
		local md = minionDPS(o)
		if md then t.CombinedDPS = (t.CombinedDPS or 0) + md end
	end
	return t
end
-- 아이템 줄 하나 빼기. 룬 줄은 PoB2 가 "Rune: 이름" 에서 다시 만들어내서 지워도 돌아옴 → disabled 표시로 끔
function es_drop_line(item, listName, i)
	local t = item[listName]
	if not t or not t[i] then return end
	if listName == "runeModLines" then t[i].disabled = true else table.remove(t, i) end
end
local function explainLines(item, slotName, calcFunc, ref, sign)
	local out = { }
	local raw = item:BuildRaw()
	for _, listName in ipairs({ "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }) do
		for i, ml in ipairs(item[listName] or { }) do
			local ok, st = pcall(function()
				local clone = es_newobj("Item", raw)
				es_drop_line(clone, listName, i)
				clone:BuildAndParseRaw()
				clone:BuildModList()
				return explainPick(calcFunc({ repSlotName = slotName, repItem = clone }))
			end)
			if ok and st then
				local d = { }
				for _, k in ipairs(EXPLAIN_KEYS) do
					local a, b = ref[k], st[k]
					if a and b and a < 1e299 and b < 1e299 then d[k] = sign * (a - b) end
				end
				out[#out + 1] = {
					list = listName, idx = i,
					line = ml.line, kind = listName:gsub("ModLines", ""), crafted = ml.crafted or nil,
					unsupported = (ml.extra or (ml.modList and #ml.modList == 0)) and true or nil, d = d,
				}
			end
		end
	end
	return out
end

-- '장착템 옵션 끄고 켜기': 지금 슬롯에 낀 아이템에서 spec("explicitModLines:2,implicitModLines:1") 줄을 뺀
-- 상태로 계산. 줄 목록도 같이 돌려줌 (번호 = PoB 목록 안 순서, 다시 부를 때 그대로 씀)
local VARIANT_LISTS = { "enchantModLines", "runeModLines", "implicitModLines", "explicitModLines" }
function es_slot_variant(slotName, spec, contrib, nodef)
	local itemsTab = build.itemsTab
	local slot = itemsTab.slots[slotName]
	if not slot then return { error = "no slot " .. tostring(slotName) } end
	local cur = itemsTab.items[slot.selItemId]
	if not cur then return { error = "empty" } end
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local res = { slot = slotName, name = cur.name, base_name = cur.baseName, rarity = cur.rarity,
		quality = cur.quality, base = pickStats(calcBase), lines = { }, defences = defInfo(cur) }
	local offDef, anyDef = parseDefs(nodef)
	if contrib and res.defences then
		-- 고유 방어력 하나만 끄면 잃는 양
		res.def_d = { }
		local ref = explainPick(calcBase)
		for k in pairs(res.defences) do
			local ok, st = pcall(function()
				local clone = es_copy_item(cur)
				clone:BuildModList()
				zeroDefs(clone, { [k] = true })
				return explainPick(calcFunc({ repSlotName = slotName, repItem = clone }))
			end)
			if ok and st then
				local d = { }
				for _, key in ipairs(EXPLAIN_KEYS) do
					local a, b = ref[key], st[key]
					if a and b and a < 1e299 and b < 1e299 then d[key] = a - b end
				end
				res.def_d[k] = d
			end
		end
	end
	local off, any = { }, false
	for l, i in tostring(spec or ""):gmatch("(%a+):(%d+)") do
		off[l .. ":" .. i] = true
		any = true
	end
	for _, listName in ipairs(VARIANT_LISTS) do
		for i, ml in ipairs(cur[listName] or { }) do
			if cur:CheckModLineVariant(ml) and ml.line and ml.line ~= "" then
				res.lines[#res.lines + 1] = {
					list = listName, idx = i, line = ml.line, kind = (listName:gsub("ModLines", "")),
					crafted = ml.crafted or nil, fractured = ml.fractured or nil,
					unsupported = (ml.extra or (ml.modList and #ml.modList == 0)) and true or nil,
					off = off[listName .. ":" .. i] or nil,
				}
			end
		end
	end
	if contrib then
		-- 줄마다 '이 줄 하나만 빼면 잃는 양' (전부 켠 지금 장비 기준, 왜 이렇게 바뀌나 와 같은 계산)
		local by = { }
		for _, e in ipairs(explainLines(cur, slotName, calcFunc, explainPick(calcBase), 1)) do
			by[e.list .. ":" .. e.idx] = e.d
		end
		for _, l in ipairs(res.lines) do l.d = by[l.list .. ":" .. l.idx] end
	end
	if any or anyDef then
		local clone = es_copy_item(cur)
		for _, listName in ipairs(VARIANT_LISTS) do
			local t = clone[listName] or { }
			for i = #t, 1, -1 do
				if off[listName .. ":" .. i] then es_drop_line(clone, listName, i) end
			end
		end
		clone:BuildAndParseRaw()
		clone:BuildModList()
		res.defences_now = defInfo(clone)  -- 옵션 줄을 뺀 뒤의 고유 방어력 (끄기 전)
		zeroDefs(clone, offDef)
		res.stats = pickStats(calcFunc({ repSlotName = slotName, repItem = clone }))
	else
		res.stats = res.base
	end
	return res
end

function es_explain_item(itemText, slotName)
	local item = es_newobj("Item", itemText)
	if not item.base then return { error = "item could not be parsed" } end
	item:BuildModList()
	local itemsTab = build.itemsTab
	local slot = itemsTab.slots[slotName]
	if not slot then return { error = "no slot " .. tostring(slotName) } end
	local calcFunc, calcBase = build.calcsTab:GetMiscCalculator()
	local base = explainPick(calcBase)
	local newSt = explainPick(calcFunc({ repSlotName = slotName, repItem = item }))
	local res = { slot = slotName, base = base, new = newSt,
		new_lines = explainLines(item, slotName, calcFunc, newSt, 1), old_lines = { } }
	local cur = itemsTab.items[slot.selItemId]
	if cur then
		res.old_name = cur.name
		res.old_lines = explainLines(cur, slotName, calcFunc, base, 1)
	end
	return res
end
