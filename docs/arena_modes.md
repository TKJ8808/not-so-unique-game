# Play against any AI: menu, modes and AI fighters

`python -m client` opens the main menu. You pick a mode, pick the AI for every slot, and play.
Any AI the game can reach works: a model file on this PC, a local model server, or a cloud
model with your own API key. Everything here runs on the desktop; the browser build keeps the
commander mode only (no model files or keys in a web page).

## 1. Modes

| Mode | Who plays | What the AI does |
|---|---|---|
| Duel 1 vs 1 | You against one AI fighter | Calls a tactic every 2.5 s and says a line to you |
| Commander | You against a squad of 4 bots, levels 1–3 | The learning policy picks the plan; the AI you chose writes each bot's order and the callouts |
| Free-for-all | You and 1–5 AI fighters | Every fighter for itself |
| Teams | 2 vs 2 or 3 vs 3; you and AI teammates against an AI team | Teammates and opponents each call their own tactics |
| Watch AI vs AI | 2–6 AIs, free-for-all or two teams | Spectate; Tab or 1–9 picks who the camera follows |
| LAN party | Up to 8 fighters: people on the same network and AIs, free-for-all or Blue vs Red | Same AI fighters, run on the host's PC (`docs/lan_multiplayer.md`) |

Rules for the fighter modes (setup screen): AI aim and reflexes (Easy, Normal, Hard), first to
3, 5 or 10 kills, a 2, 3 or 5 minute limit, first or third person, OpenGL or software graphics.
Most kills wins when time runs out; equal kills is a draw. Dead fighters come back after 3 s.

## 2. Where the AIs come from

The menu lists everything it finds (`client/ai_profiles.py`), and "AI models" shows the same
list with details and a Test button.

| Source | How it is found | Notes |
|---|---|---|
| Built-in playbook | Always there | No language model, instant, offline |
| Model files (GGUF) | `models/`, LM Studio (`~/.lmstudio/models`, `~/.cache/lm-studio/models`), GPT4All, Jan, the Hugging Face cache, folders in `ADAPTIVE_ARENA_MODEL_DIRS`, or "Add a model file" | Run inside the game with llama.cpp, on the GPU when there is one. Vision projectors, embedding models and later parts of split files are skipped |
| Local servers | Ollama (11434), LM Studio (1234), llama.cpp server (8080), vLLM (8001), when running | The model list is read from the server |
| Cloud | "Add a cloud AI": OpenAI, Google Gemini, Anthropic, Groq, OpenRouter, Together, DeepSeek, Mistral, xAI, or any OpenAI-compatible URL | "List models" asks the provider which models your key can use |

Keys are the ones you type in the menu. They are saved in this PC's credential store (Windows
Credential Manager, through `keyring`), never in a file or read from environment variables, and
sent only to their provider. Keys from the old `data/ai_keys.json` are moved there on first use
and the file is deleted. Saved cloud profiles and the last choice per slot are in
`data/ai_profiles.json`. While you play against a
cloud model, a short text summary of the match (positions, health, score) goes to that provider
every few seconds; the setup screen says so. Nothing about the player personally is sent.

"Test it" runs a few real situations for both jobs an AI can have and shows the usable answers
and the time per answer, for example "As a fighter: 3 of 3 answers usable, 0.9 s each" and "As a
commander: 3 of 3 answers usable, 1.3 s each" for Qwen2.5-1.5B on this laptop.

## 3. How an AI fighter works

The setup screen's "How AIs with a model play" picks one of two ways (`--control` on the
command line). The built-in playbook always calls tactics.

### 3a. Presses every key (`client/key_pilot.py`)

The model plays the fighter itself on its own keyboard. Nothing else steers: no scripted aim,
movement or tactics. The only help is what a shooter does by itself (reload an empty gun, switch
to the other weapon when one is out of ammo).

| Key the model writes | Key on screen | Does | Lasts |
|---|---|---|---|
| `U` / `D` | ↑ / ↓ | forward / back | 0.3 s |
| `L` / `R` | ← / → | turn 10° | one step |
| `N` / `M` | ‹ / › | turn 2° (fine aim) | one step |
| `Q` / `E` | Q / E | strafe left / right | 0.3 s |
| `J` | SPACE | jump | one step |
| `X` | SHIFT | dash | 0.2 s |
| `C` | C | crouch | 0.5 s |
| `K` | K | parry | one step (blocks for 0.3 s) |
| `S` | S | shoot | 0.15 s |
| `W` | wait | nothing | 0.25 s |

`U+S` presses two keys together (a move or crouch with shoot, jump or dash).

**One request:**
1. A situation report of about 90 tokens: health, weapon and ammo, crouch and parry state, free
   distance ahead, left, right and back, each enemy's direction as the turn keys that face it
   (with lead for a moving target, for example `aim R R M (+23) 14m, visible, hp 60, aiming at
   you`), incoming bullets, the nearest pickups, and damage dealt and taken in the last 2 s.
2. Twelve fixed few-shot examples go before it. Their aim hints are made by the same function
   as the real ones, so examples and game never disagree.
3. The model answers with up to 6 presses and a newline. On local models a GBNF grammar allows
   nothing else; remote answers are parsed leniently (only the first letter of a word counts).

**Speed:**
- **Streaming:** each key is pressed the moment its token arrives, so the fighter moves after
  the first token, not after the whole answer.
- **Fixed prefix:** the system prompt and examples stay the same, so llama.cpp keeps them in its
  KV cache and only the new situation is processed.
- **Short answers:** at most 20 output tokens.
- **Overlap:** the next request goes out when the queued keys will run out before the model's
  usual first-key time, so a fast model never leaves the fighter idle.
- **Interrupts:** taking damage asks for new keys (at most every 0.6 s). A new answer replaces
  the queued keys of the old one; the press in progress finishes first.
- **Thinking off (cloud models):** key requests send `reasoning_effort` `none`, then `minimal`,
  then `low` if a provider refuses a value, and drop it for models that refuse the parameter
  (`brain/llm/providers.py`). Local servers never get it.

**Covering the model's delay (Godot game, off with `--keys-v1`):**
- **Aim lead:** for a visible enemy, the aim hint points where it will be when the answer's
  shot goes out: both fighters' positions are moved on by their speed times the measured
  first-key time plus 0.15 s (at most 0.8 s). The Godot rifle is hitscan, so this is the whole lead.
- **Glide:** out of keys, the fighter keeps the last move it was given (say a strafe) for up to
  1 s while there are 2 m of room that way. It never shoots or turns without the model. Time
  out of keys for 0.3 s or more still counts as "not the model" in the results.

Why not DPDK or a WebSocket between model and fighter: DPDK speeds up network cards on Linux
servers at millions of packets per second, which is not the bottleneck here. A local model runs
in the game's own process, so its keys reach the fighter through an in-memory queue in
microseconds. A cloud model can only be reached over HTTPS, and its tokens already arrive
streamed (server-sent events). The time that counts is the model's own time to the first token.

### 3b. Calls tactics (`client/pilot.py`)

The model plays like a coach calling plays:

1. Every 2.5 s (sooner when it takes damage) the pilot writes a short situation report: time
   and score, its own health, weapon and ammo, where each enemy is (visible, last seen, or
   unknown), the nearest pickups, damage dealt and taken in the last 5 s, and its own recent
   lines.
2. The model answers with JSON: one of 7 tactics (rush, flank, hold cover, snipe, advance, fall
   back, go for a pickup), a short reason, and one line to say. Local GGUF models are held to
   the format by a grammar; remote models get a JSON schema.
3. The scripted agents from `sim/agents.py` carry the tactic out with human-like aim error,
   reaction time and turn speed. The model's call runs on a worker thread; the game never waits.
4. Before the first answer, or when the model is quiet for more than 8 s, simple rules pick the
   tactic. A model that keeps failing (bad key, rate limit) is asked less often, down to once
   every 15 s, and the card on screen shows the error.

Fairness: every fighter, you included, has the same body (`sim/fighters.py` uses the player's
`SimPlayer`): same speed, health, weapons and hitbox. AI fighters see enemies only with line of
sight, hear them within 15 m, and get a rough position of each enemy every 6 s (a radar ping),
so fights happen instead of endless searching. Enemy name tags are shown to you only when the
enemy is in your line of sight.

Fighter-only control rules (the shared agents stay unchanged for the experiments): inside 10 m
the pilot aims itself, with an error of a few tens of centimetres around the body; it never
fires into low cover it can see over (it jumps or steps around instead); it switches guns when
one is empty, takes the melee weapon when both are, and goes for ammo.

Lines are not repeated: the model sees its last lines and is told not to reuse them, and a line
that is nearly the same as a recent one is not shown.

## 4. The commander's voice

- With a language model, each request now lists the commander's last 5 broadcasts ("write
  something new, not these") and a tone that rotates per decision window (confident, cold and
  tactical, sarcastic, dramatic, and others). A broadcast that nearly repeats a recent one is
  dropped; the bot orders still apply (`server/session.py`).
- Without a model, or when the model has been silent for 30 s, the commander speaks from line
  banks per plan and per player style (`client/chatter.py`). A line is not used again until
  every other line of its group has been used, and never twice in a row. The browser build uses
  the same banks.

## 5. Measured (this laptop, RTX 4060, 2026-10-24)

| Check | Result |
|---|---|
| Playbook vs playbook duels, first to 5, 180 s limit | 12 of 12 decided, in 43–109 s, mostly 5–4 and 5–3. Before the close-range fixes, 2 of 6 matches ended 0–0 (fighters fired into a log or stood blind beside a platform) |
| Qwen2.5-1.5B pilot vs playbook, 32 duels (26 paused while the model thinks, 6 in real time) | Qwen 12, playbook 20 (two-sided binomial p = 0.22); 743 of 744 answers usable; median 0.78–1.1 s paused, 0.93–1.53 s in real time. Details: `docs/ai_play_report.md` section 3.11 |
| The same pilot through the OpenAI-compatible HTTP path (same Qwen on 127.0.0.1) | Test 10 of 10 usable (0.87 s); 6 duels, 185 of 185 usable |
| Qwen2.5-1.5B vs itself (shared model), 2 duels | Both decided (5–3, 5–4) in about 66 s; 102 of 102 answers usable |
| Duel through the menu, real time | 3 of 3 answers usable, median 0.9 s |
| Commander through the menu with Qwen | Order sources `llm` and `template` (LLM orders arrived) |
| Frame rate, 1280x720 | Software renderer 116 FPS (4 fighters); OpenGL 100–116 FPS |
| Browser build, 1024x576, headless Chrome | 18–19 ms per frame (about 54 FPS) with the new renderer |

32 duels show no reliable difference between the 1.5B model and the playbook. Comparing models needs paired seeds and more duels per model: `tools.ai_duel --seed`, then `tools.duel_stats`.

## 6. Commands

```powershell
# the menu
.\.venv\Scripts\python.exe -m client
.\.venv\Scripts\python.exe -m client --menu --fullscreen

# a fighter match straight from the command line (AI ids: python -m tools.ai_duel --list)
.\.venv\Scripts\python.exe -m client.arena_app --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf
.\.venv\Scripts\python.exe -m client.arena_app --mode watch --ai <id> --ai <id> --ai none --split
.\.venv\Scripts\python.exe -m client.arena_app --mode teams --team-size 3 --ai <id> --ai none --ai none --ai none --ai none

# headless AI vs AI, many matches, results in data/ai_duels/
.\.venv\Scripts\python.exe -m tools.ai_duel --ai <id> --ai none --pace pause --matches 10

# smoke test of the menu (screens, model test, one duel, one commander match)
.\.venv\Scripts\python.exe -m tools.menu_smoke
```

`--pace` for `ai_duel`: `realtime` plays at game speed, `pause` stops the clock while a model
thinks (decision quality only), `fast` never waits (slow models fall back to the rules).

## 7. Controls

WASD move, mouse aim, left click fire, Space jump, Shift dash, C crouch (hold), K parry, 1–7
weapons, V first or third person, Esc pause (Q in the pause screen leaves the match), F1 controls. On the end screen,
Enter plays again and Esc goes back to the menu. Watching: Tab or 1–9 changes the fighter.

Every fighter (you and every AI) has the same two extra moves:
- **Crouch:** while held you are a lower, smaller target (hit sphere centre 0.5 m instead of
  0.8 m, radius 0.55 m instead of 0.75 m) and walk at half speed. Your gun is lower too, so
  low cover blocks your shots as well as theirs.
- **Parry:** blocks bullets and melee arriving within 70° of where you face for 0.3 s, once
  every 1.2 s.

## 8. Files

| File | Contents |
|---|---|
| `client/launcher.py` | Main menu: modes, setup, AI picker, cloud form, model file form, loading screen |
| `client/ai_profiles.py` | Finding AIs, keys, saved profiles, engines (shared per model), the Test button |
| `client/arena_app.py` | Fighter match loop, cameras, spectating; `make_slots` builds rosters |
| `client/arena_hud.py` | Scoreboard, AI cards, name tags, speech bubbles, kill feed, chat, end table |
| `client/pilot.py` | The LLM pilot, its worker thread, fighter fire control, `test_pilot` |
| `client/key_pilot.py` | The key pilot: AI keyboard, streaming key parser, key executor, few-shot prompt, situation report, `test_key_pilot` |
| `tools/key_pilot_bench.py` | Time to the first key and aim-following on real situations |
| `sim/fighters.py` | Multi-fighter match with the player's body for everyone; crouch hitbox and parry |
| `client/models.py` | Box models of fighters and bots, shared by both renderers |
| `client/scene_gl.py`, `client/scene_soft.py` | OpenGL and software renderers with the same `draw_world` API |
| `client/chatter.py` | Commander line banks without repeats |
| `tools/ai_duel.py`, `tools/menu_smoke.py` | Headless matches; menu smoke test |

## 9. Limits

- Cloud providers are untested here (no key was available). The OpenAI-compatible and Anthropic
  adapters are the ones the commander already uses (`docs/llm_providers.md`).
- Two large model files may not fit in GPU memory together; the loading screen shows the error.
- No human has played these modes yet; every number above comes from scripted players.
