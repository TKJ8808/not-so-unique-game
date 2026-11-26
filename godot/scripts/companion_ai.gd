# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c52dd9c8b088c41f7290
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
extends Node
## Co-op companion controller for VEX-09 (or any allied Vessel on team 0).
## Supports follow travel, [F] ping positioning onto co-op switches/terminals, and key-pilot combat.

var arena
var companion = null              # Fighter node (character="operator", team=0)
var mode := "follow"              # follow | hold_anchor | hack_anchor
var anchor_pos := Vector3.ZERO
var _banter_t := 0.0
var _banter_idx := 0

const BANTER_LINES := [
	"Look at those floating conduits... Elder Mind rebuilt this wing from old sectors.",
	"Stay close to cover ahead — Commander squads usually lock the courtyard doors.",
	"Ping [F] whenever you need me to hold a rune plate or crack a terminal.",
]


func attach_companion(p_arena, fighter) -> void:
	arena = p_arena
	companion = fighter
	mode = "follow"
	_banter_t = 6.0


func has_active_companion() -> bool:
	return companion != null and is_instance_valid(companion) and companion.alive \
			and companion.team == 0 and not companion.yielded


func ping_to(target_pos: Vector3, new_mode := "hold_anchor", line := "") -> void:
	if not has_active_companion():
		return
	if mode == new_mode and anchor_pos.distance_to(target_pos) < 3.0:
		mode = "follow"
		companion.say("On your six!", 3.0)
		arena.hud.feed("VEX-09 following Subject Zero", Color(0.25, 0.9, 1.0))
		return
	mode = new_mode
	anchor_pos = target_pos
	var bark := line if line != "" else "Locking the east conduit — cover me!"
	companion.say(bark, 4.0)
	arena.hud.feed("VEX-09 moving to objective point", Color(0.25, 0.9, 1.0))


func _physics_process(delta: float) -> void:
	if arena == null or not arena.running() or companion == null or not is_instance_valid(companion) or not companion.alive:
		return
	if companion.team != 0 or companion.yielded:
		return
	_banter_t += delta
	if _banter_t >= 28.0 and companion.brain != null and companion.brain.visible.is_empty():
		_banter_t = 0.0
		if _banter_idx < BANTER_LINES.size():
			var line: String = BANTER_LINES[_banter_idx]
			_banter_idx += 1
			if arena.comms_hud != null:
				arena.comms_hud.speak_line({"speaker": companion.fname, "text": line})

	if companion.brain == null:
		return
	# When no visible combat target and companion is in tactics mode (or offline), apply smart follow/ping anchor
	if mode != "follow":
		companion.brain.cmd_order = {
			"goal": anchor_pos,
			"hold": companion.global_position.distance_to(anchor_pos) < 1.3,
			"action": "HOLD_COVER",
			"until": arena.t + 1.5,
		}
		companion.brain.control_mode = "commander_squad"
	elif companion.brain.visible.is_empty() and arena.human != null and arena.human.alive:
		var follow_pt: Vector3 = arena.human.global_position + (Basis(Vector3.UP, arena.human.rotation.y) * Vector3(-2.4, 0, 2.8))
		companion.brain.cmd_order = {
			"goal": follow_pt,
			"hold": companion.global_position.distance_to(follow_pt) < 2.2,
			"action": "ADVANCE",
			"until": arena.t + 1.0,
		}
		if not companion.brain.uses_model():
			companion.brain.control_mode = "commander_squad"
	elif not companion.brain.uses_model():
		companion.brain.control_mode = "tactics"
