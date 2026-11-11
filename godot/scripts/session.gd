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

# What to play (filled by the menu, read by the game scenes)
var config := {}                  # {"mode", "slots": [{"label", "ai": {...}, "team"}], "rules": {...}}
var last_result := {}             # the last match's result table, for the menu
var prefs := {}                   # remembered choices (user://prefs.json)


func _ready() -> void:
	repo = ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
	_load_prefs()
	process_mode = Node.PROCESS_MODE_ALWAYS
	# Full screen by default (project setting); --windowed (tests, screenshots) or the saved choice
	var args := OS.get_cmdline_user_args()
	if "--windowed" in args or "--screenshot" in args or "--tour" in args or bool(prefs.get("windowed", false)):
		set_fullscreen(false)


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
		set_fullscreen(full)
		prefs["windowed"] = not full
		save_prefs()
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
