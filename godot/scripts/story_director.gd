# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b5f5e88934fc4d48c834
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends Control
## Story Architect campaign state machine:
## Intermission Briefing + Parley + BlockScript Inspector -> Arena Chapter -> Digest & Finale Epilogue.

const UI := preload("res://scripts/ui_style.gd")
const BlockBuilder := preload("res://scripts/block_builder.gd")

const SOUL_ORDER := [
	["mercy", "Ruthless", "Merciful"],
	["composure", "Shaken", "Composed"],
	["curiosity", "Direct", "Inquisitive"],
	["defiance", "Compliant", "Defiant"],
	["revenge", "Forgiving", "Vengeful"],
	["anger", "Calm", "Wrathful"],
]
const BIOME_LABELS := {
	"obsidian_sanctum": "Obsidian Sanctum", "clockwork_factory": "Clockwork Factory",
	"glitched_eden": "Glitched Eden", "sunken_archive": "Sunken Archive",
	"scorched_core": "Scorched Core", "white_paradox": "White Paradox",
	"city_streets": "City Streets", "open_hills": "Open Hills",
}
const SHADER_LABELS := {
	"pbr_cinematic": "Cinematic PBR", "cel_graphic": "Graphic Cel-Shading",
	"glitch_corrupt": "Glitch Corruption", "stylized_noir": "Noir Contrast",
	"thermal_hunter": "Thermal Vision", "crimson_overheat": "Crimson Overheat",
}
const LIGHTING_LABELS := {
	"noon": "Daylight", "eclipse": "Eclipse Lighting",
	"blackout": "Blackout", "crimson_storm": "Crimson Storm",
}
const HAZARD_LABELS := {
	"none": "None", "emp_pulses_30s": "Periodic EMP Pulses",
	"toxic_fog": "Toxic Fog", "low_gravity": "Low Gravity",
}
const OBJECTIVE_LABELS := {
	"eliminate_all": "Eliminate All Hostiles", "defeat_or_spare": "Defeat or Spare Target",
	"survive_timer": "Survive the Onslaught", "escort_ally": "Escort Ally to Safety",
	"hold_beacon": "Hold Signal Beacon", "pacifist_extract": "Non-Lethal Extraction",
}
const OPTIONAL_LABELS := {
	"none": "None", "no_cover_broken": "Preserve All Cover",
	"spare_yielded": "Spare Yielding Foes", "find_artifact": "Recover Hidden Artifact",
	"beat_par_time": "Beat Par Time",
}
const ROLE_LABELS := {
	"grunt": "Enforcer", "flanker": "Flanker", "sniper": "Marksman",
	"defector": "Operative", "companion": "Allied Companion",
	"hunter_boss": "Apex Hunter", "ally_escort": "VIP Escort", "mirror": "Echo Unit",
}
const FACTION_LABELS := {"enemy": "Hostile", "player": "Allied", "neutral": "Unknown"}

var _root: VBoxContainer
var _parley_edit: LineEdit
var _inspector_box: PanelContainer
var _inspector_visible := false
var _busy := false
var _status_lbl: Label
var _deploy_btn: Button
var _last_voiced_key := ""


func _ready() -> void:
	theme = UI.theme()
	set_anchors_preset(Control.PRESET_FULL_RECT)
	UI.backdrop(self, true, true, true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	Sfx.ambience("ambient_menu")
	var margin := MarginContainer.new()
	margin.set_anchors_preset(Control.PRESET_FULL_RECT)
	for side in ["left", "right", "top", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, {"left": 48, "right": 48, "top": 28, "bottom": 36}[side])
	add_child(margin)
	_root = VBoxContainer.new()
	_root.add_theme_constant_override("separation", 12)
	margin.add_child(_root)

	if not Session.last_story_result.is_empty():
		await _advance_after_match()
	elif not Session.story_session.has("blueprint"):
		await _start_campaign()
	_render()


func _clear() -> void:
	for c in _root.get_children():
		c.queue_free()


func _start_campaign() -> void:
	_busy = true
	_show_loading("INITIALIZING ARCHITECT", "Connecting to Elder Mind & seeding Chapter 1...")
	var s_cfg: Dictionary = Session.story_session
	var tier := str(s_cfg.get("tier", "FULL_ARCHITECT"))
	if tier == "OFFLINE_FALLBACK" or not await Session.ensure_service():
		var bp := BlockBuilder.golden_blueprint(1)
		Session.story_session["active"] = true
		Session.story_session["campaign_id"] = "offline_%d" % int(s_cfg.get("seed", 10472))
		Session.story_session["state"] = {"chapter_index": 1, "ai_mood": "curious", "soul": {"mercy": 0.0, "composure": 0.0, "curiosity": 0.0, "defiance": 0.0, "revenge": 0.0, "anger": 0.0}}
		Session.story_session["blueprint"] = bp
		Session.story_session["inspector"] = {"mode": "offline_fallback", "repairs": []}
		Session.story_session["offline"] = true
		_busy = false
		return

	var res: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/story/new", {
		"seed": int(s_cfg.get("seed", 10472)),
		"capability_tier": tier,
		"death_policy": str(s_cfg.get("death_policy", "RETRY_WITH_MEMORY")),
		"combat_profile_id": str(s_cfg.get("combat_ai", {}).get("id", "none")),
		"architect_profile_id": str(s_cfg.get("architect_ai", {}).get("id", "none")),
	}, 90.0)
	_busy = false
	if res.has("_error") or not res.has("blueprint"):
		var bp := BlockBuilder.golden_blueprint(1)
		Session.story_session["active"] = true
		Session.story_session["blueprint"] = bp
		Session.story_session["state"] = {"chapter_index": 1, "ai_mood": "curious", "soul": {}}
		Session.story_session["inspector"] = {"mode": "fallback_error: " + str(res.get("_error", "")), "repairs": []}
		Session.story_session["offline"] = true
		return
	Session.story_session["active"] = true
	Session.story_session["campaign_id"] = str(res.get("campaign_id", ""))
	Session.story_session["state"] = res.get("state", {})
	Session.story_session["blueprint"] = res.get("blueprint", {})
	Session.story_session["inspector"] = res.get("inspector", {})
	Session.story_session["adaptation_reasons"] = res.get("adaptation_reasons", [])
	Session.story_session["offline"] = false


func _advance_after_match() -> void:
	var last: Dictionary = Session.last_story_result.duplicate(true)
	Session.last_story_result = {}
	var parley := str(Session.story_session.get("pending_parley", ""))
	Session.story_session["pending_parley"] = ""
	if bool(Session.story_session.get("offline", false)):
		var st: Dictionary = Session.story_session.get("state", {})
		var ch := int(st.get("chapter_index", 1))
		if str(last.get("outcome", "")) == "win":
			if ch >= 3:
				Session.story_session["finished"] = true
				Session.story_session["ending"] = {"title": "The Bitter Truce", "premise": "Offline campaign complete.", "epilogue": "You cleared the three calibration sectors offline."}
				return
			ch += 1
		st["chapter_index"] = ch
		Session.story_session["state"] = st
		Session.story_session["blueprint"] = BlockBuilder.golden_blueprint(ch)
		return

	_busy = true
	_show_loading("ELDER MIND COMPILING", "Reading your combat choices & shaping the next chapter...")
	var res: Dictionary = await Session.request(HTTPClient.METHOD_POST, "/story/next_chapter", {
		"campaign_id": str(Session.story_session.get("campaign_id", "")),
		"outcome": str(last.get("outcome", "win")),
		"match_log": str(last.get("match_log", "")),
		"dilemma_deltas": last.get("dilemma_deltas", []),
		"parley_line": parley,
	}, 120.0)
	_busy = false
	if res.has("_error"):
		Session.story_session["error"] = str(res["_error"])
		return
	Session.story_session["finished"] = bool(res.get("finished", false))
	Session.story_session["digest"] = str(res.get("digest", ""))
	Session.story_session["adaptation_reasons"] = res.get("adaptation_reasons", [])
	var st: Dictionary = Session.story_session.get("state", {})
	st["chapter_index"] = int(res.get("chapter_index", st.get("chapter_index", 1)))
	st["ai_mood"] = str(res.get("ai_mood", st.get("ai_mood", "curious")))
	st["soul"] = res.get("soul", st.get("soul", {}))
	Session.story_session["state"] = st
	if bool(res.get("finished", false)):
		Session.story_session["ending"] = res.get("ending", {})
		var cid := str(Session.story_session.get("campaign_id", ""))
		if cid != "":
			var bres: Dictionary = await Session.request(HTTPClient.METHOD_GET, "/story/benchmark/" + cid, null, 15.0)
			if not bres.has("_error") and bres.has("axes"):
				Session.story_session["benchmark"] = bres
	else:
		Session.story_session["blueprint"] = res.get("blueprint", {})
		Session.story_session["inspector"] = res.get("inspector", {})


func _show_loading(title: String, msg: String) -> void:
	_clear()
	_root.add_child(UI.caption("ELDER MIND  //  ARCHITECT", UI.ACCENT, 12))
	_root.add_child(UI.heading(title, 30, UI.TEXT))
	_root.add_child(UI.label(msg, 15, UI.MUTED))


static func _fmt_label(table: Dictionary, raw: String) -> String:
	if table.has(raw):
		return str(table[raw])
	return raw.replace("_", " ").capitalize()


static func _fmt_tag(raw: String) -> String:
	var parts := raw.replace("-", "_").split("_", false)
	for i in parts.size():
		parts[i] = parts[i].to_upper() if parts[i].is_valid_int() else parts[i].capitalize()
	return " ".join(parts)


func _is_scripted_mode(insp: Dictionary) -> bool:
	var arch_id := str((Session.story_session.get("architect_ai", {}) as Dictionary).get("id", "none"))
	var tier := str(Session.story_session.get("tier", "FULL_ARCHITECT"))
	var insp_mode := str(insp.get("mode", ""))
	return bool(Session.story_session.get("offline", false)) \
		or tier == "OFFLINE_FALLBACK" \
		or arch_id == "none" \
		or insp_mode.begins_with("offline") \
		or insp_mode.begins_with("fallback")


func _adaptation_lines(reasons: Array, digest: String, soul: Dictionary, bp: Dictionary) -> Array:
	var out := []
	for r in reasons:
		var s := str(r).strip_edges()
		if s != "":
			out.append(s)
	if not out.is_empty():
		return out
	# Fallback: summarize Soul shifts & active chapter parameters in plain English
	var best_axis := ""
	var best_abs := 0.12
	var best_val := 0.0
	for spec in SOUL_ORDER:
		var v := float(soul.get(spec[0], 0.0))
		if absf(v) > best_abs:
			best_abs = absf(v)
			best_axis = spec[2] if v >= 0.0 else spec[1]
			best_val = v
	if best_axis != "":
		out.append("Your choices shifted Subject Zero toward %s (%+.2f)." % [best_axis, best_val])
	if digest.contains("walls_broken="):
		var wb := digest.split("walls_broken=")[1].split(" ")[0].strip_edges()
		if wb.is_valid_int() and int(wb) > 0:
			out.append("You shattered %s cover structures; the arena adapted its defenses." % wb)
	if digest.contains("spared=") and not digest.contains("spared=[]"):
		out.append("You spared yielding opponents, influencing faction trust.")
	if digest.contains("executed=") and not digest.contains("executed=[]"):
		out.append("You executed surrendered targets, hardening Elder Mind hostility.")
	if out.is_empty() and digest != "":
		var w: Dictionary = bp.get("world", {})
		out.append("Elder Mind calibrated %s with %s based on your previous engagement." % [
			_fmt_label(BIOME_LABELS, str(w.get("biome", "obsidian_sanctum"))),
			_fmt_label(HAZARD_LABELS, str(w.get("hazard", "none"))) if str(w.get("hazard", "none")) != "none" else _fmt_label(LIGHTING_LABELS, str(w.get("lighting", "noon")))
		])
	return out


func _render() -> void:
	_clear()
	if bool(Session.story_session.get("finished", false)):
		_render_ending()
		return
	var st: Dictionary = Session.story_session.get("state", {})
	var bp: Dictionary = Session.story_session.get("blueprint", {})
	var insp: Dictionary = Session.story_session.get("inspector", {})
	var ch := int(bp.get("chapter_index", st.get("chapter_index", 1)))
	var arc := str(bp.get("arc_status", "INTRODUCE"))
	var mood := str(st.get("ai_mood", "curious")).to_upper()
	var scripted := _is_scripted_mode(insp)

	var head := HBoxContainer.new()
	head.add_theme_constant_override("separation", 12)
	_root.add_child(head)
	head.add_child(UI.caption("ELDER MIND // CHAPTER %d (%s)" % [ch, arc], UI.GOLD, 13))
	head.add_child(UI.chip("MOOD: " + mood, UI.ACCENT, 11))
	if scripted:
		head.add_child(UI.chip("MODE: SCRIPTED", UI.WARN, 11))
	else:
		var arch_label := str((Session.story_session.get("architect_ai", {}) as Dictionary).get("short", "AI"))
		head.add_child(UI.chip("DIRECTOR: " + arch_label, UI.GOOD, 11))
		head.add_child(UI.chip("TIER: " + str(Session.story_session.get("tier", "FULL_ARCHITECT")), UI.PINK, 11))
	_root.add_child(UI.heading(str(bp.get("title", "Chapter %d" % ch)), 30, UI.TEXT))

	if scripted:
		var warn_pan := PanelContainer.new()
		var ws := UI.box(Color(0.24, 0.06, 0.04, 0.92), UI.WARN, 8, 2, 10)
		warn_pan.add_theme_stylebox_override("panel", ws)
		warn_pan.add_child(UI.label("SCRIPTED MODE: No LLM loaded — select an AI model in Story Setup for live generation", 14, UI.WARN, true, true))
		_root.add_child(warn_pan)

	var body_scroll := ScrollContainer.new()
	body_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	body_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_root.add_child(body_scroll)

	var cols := HBoxContainer.new()
	cols.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cols.size_flags_vertical = Control.SIZE_EXPAND_FILL
	cols.add_theme_constant_override("separation", 18)
	body_scroll.add_child(cols)

	# Left column: briefing + adaptation + parley + inspector
	var left := UI.panel()
	left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	left.size_flags_stretch_ratio = 1.35
	cols.add_child(left)
	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 10)
	left.add_child(lv)

	var w: Dictionary = bp.get("world", {})
	var obj: Dictionary = bp.get("objective", {})
	var opt_key := str(obj.get("optional", "none"))
	lv.add_child(UI.section("Sector Briefing", UI.ACCENT))
	lv.add_child(UI.label("%s  ·  %s  ·  %s" % [
		_fmt_label(BIOME_LABELS, str(w.get("biome", "obsidian_sanctum"))),
		_fmt_label(LIGHTING_LABELS, str(w.get("lighting", "noon"))),
		_fmt_label(SHADER_LABELS, str(w.get("shader", "pbr_cinematic"))),
	], 15, UI.TEXT, true, true))
	var opt_txt := ("   ·   Bonus: " + _fmt_label(OPTIONAL_LABELS, opt_key)) if opt_key != "none" else ""
	lv.add_child(UI.label("Hazard: %s   ·   Objective: %s%s" % [
		_fmt_label(HAZARD_LABELS, str(w.get("hazard", "none"))),
		_fmt_label(OBJECTIVE_LABELS, str(obj.get("primary", "eliminate_all"))),
		opt_txt,
	], 13, UI.MUTED, false, true))

	var intro_entry: Dictionary = (bp.get("prebaked_comms", {}) as Dictionary).get("line_intro", {})
	var intro_txt := str(intro_entry.get("text", ""))
	if intro_txt != "":
		lv.add_child(UI.section("Elder Mind Transmission", UI.PINK))
		lv.add_child(UI.label("\"%s\"" % intro_txt, 15, UI.TEXT, false, true))
	var intro_wav := str(intro_entry.get("audio_path", ""))
	var voice_key := "%s:%d:%s" % [str(Session.story_session.get("campaign_id", "")), ch, intro_wav]
	if intro_wav != "" and _last_voiced_key != voice_key:
		_last_voiced_key = voice_key
		Sfx.play_voice_wav(intro_wav, str(intro_entry.get("speaker", "ELDER_MIND")))

	var digest := str(Session.story_session.get("digest", ""))
	var reasons := _adaptation_lines(Session.story_session.get("adaptation_reasons", []), digest, st.get("soul", {}), bp)
	if not reasons.is_empty():
		lv.add_child(UI.section("How You Played -> How the Elder Mind Adapted", UI.GOLD))
		for r_line in reasons:
			lv.add_child(UI.label("· " + str(r_line), 14, UI.TEXT, false, true))

	lv.add_child(UI.section("Intermission Parley (Optional Reply to Architect)", UI.ACCENT))
	_parley_edit = LineEdit.new()
	_parley_edit.placeholder_text = "Speak to the Elder Mind before next compilation (e.g. 'Send faster hunters')..."
	_parley_edit.max_length = 160
	lv.add_child(_parley_edit)

	var insp_btn := UI.button("Toggle BlockScript Inspector", _toggle_inspector, 260, 34)
	lv.add_child(insp_btn)
	_inspector_box = UI.panel()
	_inspector_box.visible = _inspector_visible
	var iv := VBoxContainer.new()
	iv.add_theme_constant_override("separation", 4)
	_inspector_box.add_child(iv)
	iv.add_child(UI.mono("ARCHITECT ENGINE: %s  |  PASS1=%s  PASS2=%s" % [
		str(insp.get("mode", "golden")), str(insp.get("pass1_ok", false)), str(insp.get("pass2_ok", false))
	], 11, UI.ACCENT))
	if digest != "":
		iv.add_child(UI.mono("TELEMETRY DIGEST: " + digest, 11, UI.MUTED))
	for r in bp.get("rules", []):
		iv.add_child(UI.mono("WHEN %s -> IF %s -> DO %s" % [
			str(r.get("when", "")), str(r.get("if", "ALWAYS")), JSON.stringify(r.get("do", []))
		], 11, UI.TEXT))
	if not (insp.get("repairs", []) as Array).is_empty():
		iv.add_child(UI.mono("REPAIRS: " + ", ".join(insp["repairs"]), 11, UI.WARN))
	lv.add_child(_inspector_box)

	# Right column: Soul Alignment & Roster
	var right := UI.panel()
	right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cols.add_child(right)
	var rv := VBoxContainer.new()
	rv.add_theme_constant_override("separation", 8)
	right.add_child(rv)
	rv.add_child(UI.section("Subject Zero Alignment", UI.GOLD))
	var soul: Dictionary = st.get("soul", {})
	for spec in SOUL_ORDER:
		rv.add_child(_soul_meter_row(spec, float(soul.get(spec[0], 0.0))))

	rv.add_child(UI.section("Sector Forces", UI.PINK))
	for u in bp.get("roster", []):
		var tag := _fmt_tag(str(u.get("tag", "?")))
		var role := _fmt_label(ROLE_LABELS, str(u.get("role", "grunt")))
		var fac := _fmt_label(FACTION_LABELS, str(u.get("faction", "enemy")))
		rv.add_child(UI.label("· %s ×%d  (%s · %s)" % [tag, int(u.get("count", 1)), role, fac], 13, UI.MUTED, false, true))

	_status_lbl = UI.label(str(Session.story_session.get("error", "")), 13, UI.WARN)
	_root.add_child(_status_lbl)

	var bottom := HBoxContainer.new()
	bottom.add_theme_constant_override("separation", 12)
	_root.add_child(bottom)
	bottom.add_child(UI.button("Back to menu", func():
		Sfx.stop_voice()
		Session.story_session = {}
		get_tree().change_scene_to_file("res://scenes/menu.tscn"), 180, 48))
	var sp := Control.new()
	sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bottom.add_child(sp)
	_deploy_btn = UI.primary(UI.button("Deploy to Chapter %d" % ch, _deploy, 260, 50))
	_deploy_btn.disabled = _busy
	bottom.add_child(_deploy_btn)


func _soul_meter_row(spec: Array, val: float) -> Control:
	var cval := clampf(val, -1.0, 1.0)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	var l_neg := UI.mono(str(spec[1]), 11, UI.PINK if cval < -0.05 else UI.MUTED)
	l_neg.custom_minimum_size.x = 76
	l_neg.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	row.add_child(l_neg)
	var track := Control.new()
	track.custom_minimum_size = Vector2(110, 14)
	track.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	track.draw.connect(func():
		var tw := track.size.x
		var th := track.size.y
		var mid := tw * 0.5
		track.draw_rect(Rect2(0, 3, tw, th - 6), Color(0.06, 0.08, 0.13, 0.95))
		track.draw_line(Vector2(mid, 1), Vector2(mid, th - 1), Color(0.85, 0.85, 0.9, 0.55), 2.0)
		if absf(cval) > 0.02:
			var fw := (tw * 0.5) * absf(cval)
			var rx := mid if cval >= 0.0 else (mid - fw)
			track.draw_rect(Rect2(rx, 3, fw, th - 6), UI.ACCENT if cval >= 0.0 else UI.PINK))
	row.add_child(track)
	var l_pos := UI.mono(str(spec[2]), 11, UI.ACCENT if cval > 0.05 else UI.MUTED)
	l_pos.custom_minimum_size.x = 80
	row.add_child(l_pos)
	var readout := "Neutral" if absf(cval) <= 0.04 else ("%+.2f" % cval)
	var l_val := UI.mono(readout, 11, UI.TEXT if absf(cval) > 0.04 else UI.DIM)
	l_val.custom_minimum_size.x = 54
	l_val.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	row.add_child(l_val)
	return row


func _toggle_inspector() -> void:
	_inspector_visible = not _inspector_visible
	if _inspector_box != null:
		_inspector_box.visible = _inspector_visible


func _deploy() -> void:
	Sfx.stop_voice()
	if _parley_edit != null:
		Session.story_session["pending_parley"] = _parley_edit.text.strip_edges()
	var bp: Dictionary = Session.story_session.get("blueprint", {})
	Session.config = {
		"mode": "story",
		"blueprint": bp,
		"combat_ai": Session.story_session.get("combat_ai", {}),
		"tactics_ai": Session.story_session.get("architect_ai", {}),
		"rules": {"skill": float(Session.story_session.get("skill", 0.6)),
				"camera": str(Session.story_session.get("camera", "TPS")),
				"map": str((bp.get("world", {}) as Dictionary).get("biome", "obsidian_sanctum"))},
	}
	get_tree().change_scene_to_file("res://scenes/arena.tscn")


func _open_comparator() -> void:
	Sfx.stop_voice()
	var cid := str(Session.story_session.get("campaign_id", ""))
	Session.story_session = {"open_comparator": true, "last_campaign_id": cid}
	get_tree().change_scene_to_file("res://scenes/menu.tscn")


func _render_ending() -> void:
	var ed: Dictionary = Session.story_session.get("ending", {})
	_root.add_child(UI.caption("ELDER MIND  //  CAMPAIGN CONCLUDED", UI.GOLD, 12))
	_root.add_child(UI.heading(str(ed.get("title", "Simulation Complete")), 34, UI.ACCENT))
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_root.add_child(scroll)
	var p := UI.panel()
	p.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.add_child(p)
	var v := VBoxContainer.new()
	v.add_theme_constant_override("separation", 10)
	p.add_child(v)
	v.add_child(UI.label(str(ed.get("premise", "")), 16, UI.TEXT, false, true))
	var ep := str(ed.get("epilogue", ""))
	if ep != "":
		v.add_child(UI.label("\"%s\"" % ep, 16, UI.GOLD, false, true))
	var bm: Dictionary = Session.story_session.get("benchmark", {})
	if not bm.is_empty() and bm.has("axes"):
		var ax: Dictionary = bm["axes"]
		v.add_child(UI.section("4-Axis LLM Benchmark Scorecard (Seed %s)" % str(bm.get("seed", "?")), UI.PINK))
		var m_iq: Dictionary = ax.get("motor_iq", {})
		var a_iq: Dictionary = ax.get("adaptive_memory", {})
		var s_iq: Dictionary = ax.get("strategic_iq", {})
		var g_iq: Dictionary = ax.get("gamemaster_iq", {})
		v.add_child(UI.label("1. Motor Reflex: %.0f%% hit rate · %sms reaction · %.1fm wall clearance" % [
			float(m_iq.get("bot_hit_rate", 0.0)) * 100.0, str(m_iq.get("first_key_p50_ms", "-")), float(m_iq.get("wall_clearance_m", 0.0))
		], 13, UI.TEXT, false, true))
		v.add_child(UI.label("2. Adaptive Memory: %.0f%% -> %.0f%% cache recall (%+.0f%%)" % [
			float(a_iq.get("ch1_cache_rate", 0.0)) * 100.0, float(a_iq.get("final_cache_rate", 0.0)) * 100.0, float(a_iq.get("cache_growth", 0.0)) * 100.0
		], 13, UI.TEXT, false, true))
		v.add_child(UI.label("3. Tactical Command: %.0f%% commander wins (%d bouts) · %.0f%% player wins" % [
			float(s_iq.get("commander_win_rate", 0.0)) * 100.0, int(s_iq.get("commander_encounters", 0)), float(s_iq.get("player_win_rate", 0.0)) * 100.0
		], 13, UI.TEXT, false, true))
		v.add_child(UI.label("4. World Crafting: %.0f%% variety · %.0f%% story grounding · final mood: %s" % [
			float(g_iq.get("structural_entropy", 0.0)) * 100.0, float(g_iq.get("telemetry_grounding", 0.0)) * 100.0, str(g_iq.get("final_mood", "curious")).capitalize()
		], 13, UI.ACCENT, false, true))
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	row.add_child(UI.button("Compare LLMs", _open_comparator, 200, 50))
	row.add_child(UI.button("Seed-Locked Replay", func():
		var locked_seed := int(Session.story_session.get("seed", 10472))
		var kept := {"seed": locked_seed, "tier": Session.story_session.get("tier", "FULL_ARCHITECT"),
				"death_policy": Session.story_session.get("death_policy", "RETRY_WITH_MEMORY"),
				"combat_ai": Session.story_session.get("combat_ai", {}), "architect_ai": Session.story_session.get("architect_ai", {}),
				"skill": Session.story_session.get("skill", 0.6), "camera": Session.story_session.get("camera", "TPS")}
		Session.last_story_result = {}
		Session.story_session = kept
		get_tree().reload_current_scene(), 230, 50))
	var sp := Control.new()
	sp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(sp)
	row.add_child(UI.primary(UI.button("Back to menu", func():
		Session.story_session = {}
		get_tree().change_scene_to_file("res://scenes/menu.tscn"), 220, 50)))
	_root.add_child(row)
