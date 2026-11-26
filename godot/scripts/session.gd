# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-02d8e5f3503fb8eed175
extends Node
## Autoload "Session": what the menus chose (mode, AIs, rules) and the connection to the local AI
## service. The service is the Python brain server (server/app.py) on 127.0.0.1:8000; its /local
## endpoints list AIs, keep API keys in the system credential store, list models and run "Test it"
## (server/local_api.py). If it is not running, the game starts it and stops it again on exit.

const PORT := 8000

var repo := ""                    # the project root (one level above godot/)
var base_http := "http://127.0.0.1:%d" % PORT
var ws_url := "ws://127.0.0.1:%d/v1/ws" % PORT
var local_key := ""
var service_ok := false
var service_note := ""
var _pid := -1                    # the server process, if this game started it

signal settings_changed()

const GRAPHICS_PRESETS := {
	"low": {"gi": false, "ssao": false, "ssil": false, "ssr": false, "fog": false, "glow": true,
			"shadows": 1, "msaa": 0, "render_scale": 0.75},
	"medium": {"gi": false, "ssao": true, "ssil": false, "ssr": false, "fog": true, "glow": true,
			"shadows": 1, "msaa": 1, "render_scale": 0.85},
	"high": {"gi": false, "ssao": true, "ssil": true, "ssr": false, "fog": true, "glow": true,
			"shadows": 2, "msaa": 1, "render_scale": 1.0},
	"ultra": {"gi": true, "ssao": true, "ssil": true, "ssr": true, "fog": true, "glow": true,
			"shadows": 2, "msaa": 2, "render_scale": 1.0},
}
const SETTING_DEFAULTS := {
	"quality": "high",
	"gi": false, "ssao": true, "ssil": true, "ssr": false, "fog": true, "glow": true,
	"shadows": 2, "msaa": 1, "render_scale": 1.0,
	"window_mode": 0, "vsync": true, "fps_cap": 0,
	"vol_master": 1.0, "vol_sfx": 0.9, "vol_ambience": 0.8, "vol_ui": 0.85,
	"fov": 70.0, "mouse_sens": 1.0, "invert_y": false, "hud_compact": false,
}

# What to play (filled by the menu, read by the game scenes)
var config := {}                  # {"mode", "slots": [{"label", "ai": {...}, "team"}], "rules": {...}}
var last_result := {}             # the last match's result table, for the menu
var story_session := {}           # active Story Architect campaign state & inspector data
var last_story_result := {}       # completed chapter result handed back to story_director.gd
var prefs := {}                   # remembered choices (user://prefs.json)


func _ready() -> void:
	repo = ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
	_load_prefs()
	process_mode = Node.PROCESS_MODE_ALWAYS
	var st := settings()
	prefs["settings"] = st
	var args := OS.get_cmdline_user_args()
	if "--windowed" in args or "--screenshot" in args or "--tour" in args:
		set_fullscreen(false)
	else:
		apply_display()


func settings() -> Dictionary:
	var out := SETTING_DEFAULTS.duplicate()
	var saved = prefs.get("settings", {})
	if typeof(saved) == TYPE_DICTIONARY:
		out.merge(saved, true)
	elif bool(prefs.get("windowed", false)):
		out["window_mode"] = 2
	return out


func get_setting(key: String, fallback = null):
	return settings().get(key, SETTING_DEFAULTS.get(key, fallback))


func set_setting(key: String, value) -> void:
	var st := settings()
	st[key] = value
	if key in ["gi", "ssao", "ssil", "ssr", "fog", "glow", "shadows", "msaa", "render_scale"]:
		st["quality"] = "custom"
	if key == "window_mode":
		prefs["windowed"] = int(value) == 2
	prefs["settings"] = st
	apply_display()
	apply_audio()
	save_prefs()
	settings_changed.emit()


func apply_quality_preset(q: String) -> void:
	var st := settings()
	var p: Dictionary = GRAPHICS_PRESETS.get(q, GRAPHICS_PRESETS["high"])
	st["quality"] = q
	for k in p:
		st[k] = p[k]
	prefs["settings"] = st
	apply_display()
	save_prefs()
	settings_changed.emit()


func recommended_quality(hw: Dictionary) -> String:
	var sys: Dictionary = hw.get("system", hw) if typeof(hw) == TYPE_DICTIONARY else {}
	var vram := float(sys.get("vram_gb", 0.0))
	var gpu := str(sys.get("gpu", ""))
	var backend := str(sys.get("backend", "cpu"))
	if gpu == "" or backend == "cpu":
		return "medium" if float(sys.get("ram_gb", 0.0)) >= 12.0 else "low"
	if backend == "cuda" and vram >= 8.0:
		return "ultra"
	if vram >= 6.0:
		return "high"
	return "medium"


func apply_recommended_settings(hw: Dictionary) -> String:
	var q := recommended_quality(hw)
	apply_quality_preset(q)
	return q


func apply_display() -> void:
	var vp := get_viewport()
	if vp != null:
		var msaa_idx := clampi(int(get_setting("msaa", 1)), 0, 2)
		vp.msaa_3d = [Viewport.MSAA_DISABLED, Viewport.MSAA_2X, Viewport.MSAA_4X][msaa_idx]
		vp.scaling_3d_scale = clampf(float(get_setting("render_scale", 1.0)), 0.5, 1.0)
	if DisplayServer.get_name() == "headless":
		return
	Engine.max_fps = maxi(0, int(get_setting("fps_cap", 0)))
	DisplayServer.window_set_vsync_mode(
			DisplayServer.VSYNC_ENABLED if bool(get_setting("vsync", true)) else DisplayServer.VSYNC_DISABLED)
	var args := OS.get_cmdline_user_args()
	if "--windowed" in args or "--screenshot" in args or "--tour" in args:
		return
	match clampi(int(get_setting("window_mode", 0)), 0, 2):
		0:
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
		1:
			DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN)
		2:
			set_fullscreen(false)


func apply_audio() -> void:
	var sfx := get_node_or_null("/root/Sfx")
	if sfx == null or not sfx.has_method("set_bus_level"):
		return
	sfx.set_bus_level("Master", float(get_setting("vol_master", 1.0)))
	sfx.set_bus_level("SFX", float(get_setting("vol_sfx", 0.9)))
	sfx.set_bus_level("Ambience", float(get_setting("vol_ambience", 0.8)))
	sfx.set_bus_level("UI", float(get_setting("vol_ui", 0.85)))


func set_fullscreen(on: bool) -> void:
	if DisplayServer.get_name() == "headless":
		return
	if on:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
	else:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
		DisplayServer.window_set_size(Vector2i(1280, 720))
		var screen := DisplayServer.screen_get_size()
		DisplayServer.window_set_position((screen - Vector2i(1280, 720)) / 2)


func _unhandled_input(event: InputEvent) -> void:
	# F11 (or Alt+Enter) switches between full screen and a window, and remembers it.
	if event is InputEventKey and event.pressed and not event.echo and (event.physical_keycode == KEY_F11
			or (event.physical_keycode == KEY_ENTER and event.alt_pressed)):
		var full := DisplayServer.window_get_mode() != DisplayServer.WINDOW_MODE_FULLSCREEN
		set_setting("window_mode", 0 if full else 2)
		get_viewport().set_input_as_handled()


func _exit_tree() -> void:
	if _pid > 0:
		OS.kill(_pid)


# ------------------------------------------------------------- service
func ensure_service() -> bool:
	# Make sure the AI service answers; start it if needed (up to ~25 s for the first start).
	if await _health():
		service_ok = true
		_read_key()
		return true
	var py := repo.path_join(".venv/Scripts/python.exe")
	if not FileAccess.file_exists(py):
		service_note = "Python environment not found at %s" % py
		return false
	_pid = OS.create_process(py, ["-m", "uvicorn", "--app-dir", repo, "server.app:app", "--host", "127.0.0.1",
			"--port", str(PORT), "--log-level", "warning"])
	if _pid <= 0:
		service_note = "could not start the AI service"
		return false
	for _i in 50:
		await get_tree().create_timer(0.5).timeout
		if await _health():
			service_ok = true
			_read_key()
			return true
	service_note = "the AI service did not start (see data/logs/server.jsonl)"
	return false


func _health() -> bool:
	var r := await request(HTTPClient.METHOD_GET, "/v1/health", null, 3.0)
	return r.get("_status", 0) == 200


func data_dir() -> String:
	# The server's data folder: BRAIN_DATA_DIR if set (as server/config.py does), else <repo>/data.
	var env := OS.get_environment("BRAIN_DATA_DIR")
	return env if env != "" else repo.path_join("data")


func _read_key() -> void:
	var path := data_dir().path_join("admin.key")
	if FileAccess.file_exists(path):
		local_key = FileAccess.get_file_as_string(path).strip_edges()


func client_key() -> String:
	var path := data_dir().path_join("client_api_key")
	return FileAccess.get_file_as_string(path).strip_edges() if FileAccess.file_exists(path) else ""


func request(method: int, path: String, body = null, timeout := 180.0) -> Dictionary:
	# One HTTP call to the service. The answer's JSON, plus "_status" and "_error" (if it failed).
	var req := HTTPRequest.new()
	req.timeout = timeout
	add_child(req)
	var headers := PackedStringArray(["Content-Type: application/json"])
	if local_key != "":
		headers.append("X-Local-Key: " + local_key)
	var err := req.request(base_http + path, headers, method, "" if body == null else JSON.stringify(body))
	if err != OK:
		req.queue_free()
		return {"_status": 0, "_error": "request failed (%d)" % err}
	var res: Array = await req.request_completed
	req.queue_free()
	var code: int = res[1]
	var text: String = (res[3] as PackedByteArray).get_string_from_utf8()
	var parsed = JSON.parse_string(text) if text != "" else {}
	var data: Dictionary = parsed if typeof(parsed) == TYPE_DICTIONARY else {"_raw": text}
	data["_status"] = code
	if res[0] != HTTPRequest.RESULT_SUCCESS:
		data["_error"] = "no answer from the AI service"
	elif code >= 400:
		data["_error"] = str(data.get("detail", "HTTP %d" % code))
	return data


# --------------------------------------------------------------- prefs
func _load_prefs() -> void:
	if FileAccess.file_exists("user://prefs.json"):
		var p = JSON.parse_string(FileAccess.get_file_as_string("user://prefs.json"))
		if typeof(p) == TYPE_DICTIONARY:
			prefs = p


func save_prefs() -> void:
	var f := FileAccess.open("user://prefs.json", FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(prefs))
