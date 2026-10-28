# LAN party: play with people on the same network

People on the same Wi-Fi or wired network play in one match, like a Halo LAN party:

- **Free-for-all:** everyone against everyone, people and AIs.
- **Blue vs Red:** any mix on each side. Everyone on Blue against AIs on Red, a team of people
  with AI teammates against another team of people, or anything in between.

Up to 8 fighters in total. The AIs are the same AI fighters as in the other modes
(`docs/arena_modes.md`): any model the host can use (model files, local servers, cloud keys)
or the built-in playbook. Everyone has the same body, speed and weapons.

## 1. How to play

1. **Everyone:** install the same version of this game, start it (`python -m client`) and open
   **LAN party**. Type your name.
2. **One person hosts:** press **Host a game**. The lobby shows the address others can use, for
   example `192.168.1.20 (port 47800)`. The host:
   - chooses free-for-all or Blue vs Red, kills to win, the time limit and the AI difficulty;
   - adds AIs with **+ AI to Blue**, **+ AI to Red** or **+ Add an AI**. Models load in the
     background, and the AI's row shows "loading" until it is ready;
   - can move anyone to the other team with that row's team button.
3. **Everyone else:** the host's game appears under **Games on this network**; click it. If it
   does not appear, type the host's address under **Join by address**. In Blue vs Red you can
   **Switch** team while you wait.
4. **The host presses Start match.** Everyone in the lobby plays, after a 3-second countdown.
5. **After the match:** the host presses Enter for another match with the same people, or Esc to
   go back to the lobby, which brings everyone back to it. Players leave with Esc on the end
   screen, or with Q in the pause screen.

Each player chooses their own camera (first or third person) and graphics (OpenGL or
software). The host's choice of rules applies to everyone.

The pause screen does not stop a LAN match. Your fighter stands still while it is open.

## 2. Network requirements

- **Same network.** All PCs need to reach each other directly. Home Wi-Fi, a wired network, or a
  phone hotspot work. Guest and public Wi-Fi often isolate devices from each other ("client
  isolation"), and then nobody can join.
- **Windows firewall.** The first time a PC hosts, Windows asks whether Python may use the
  network. Allow it on **private** networks. Players who only join do not need to allow anything.
- **Ports (UDP):** 47800 for the game, 47801 for finding games. If 47800 is taken, the host
  uses the next free port up to 47809 and shows it in the lobby.
- **Finding games** uses broadcast on the local network. Routers that block broadcast stop the
  list from filling. Join by address still works then.
- **Not over the internet.** Playing with someone outside your network would need a tunnel or a
  VPN; that is not part of this feature.

## 3. How it works

- **The host decides everything.** The host's PC runs the match (`sim/fighters.py`): movement of
  every fighter, bullets, hits, kills, pickups, respawns and all AI fighters. Players cannot give
  themselves health or hits; they can only send controls.
- **Inputs, 20 times a second.** Each player's PC sends its controls for every 50 ms step:
  - movement keys, view angles, fire, jump, dash and weapon choice;
  - a step number, and the player's current life.

  Each packet repeats the last 5 steps, so a lost packet costs nothing. The host applies each
  player's steps once, in order, and checks every value (range and type).
- **Snapshots, 20 times a second.** After every step the host sends each player the state of the
  match:
  - every fighter, every bullet and pickup;
  - the score, the kill feed, and what each AI is doing and saying;
  - the full state of that player's own fighter, with the last step the host applied.
- **Your own fighter moves at once.** Movement is deterministic. Your PC applies your controls
  immediately with the same code the host runs (prediction). When a snapshot arrives, it puts
  your fighter where the host has it and replays the steps the host has not used yet
  (reconciliation). Small differences fade out over about 80 ms instead of jumping.
- **Everyone else is drawn 100 ms in the past,** between the two snapshots around that time
  (interpolation), so they move smoothly even when a packet is late.
- **Late packets.** If a player's step has not arrived when the host needs it, that fighter
  skips the step entirely. When the late steps arrive, the host applies two in one step until it
  has caught up. The host and the player's PC therefore always apply the same steps in the same
  order.
- **Inputs from a previous life** (sent before a player saw their own death) are ignored.
- **If a player drops out** (no packet for 4 s), the built-in playbook takes over their fighter
  and everyone sees a message. If the player comes back, they take it over again.
- **The same arena everywhere.** The arena is generated from a seed the host sends. Each player
  rebuilds it and checks a fingerprint of the walls; a different game version is refused with a
  clear message.

## 4. Privacy and safety

- Nothing from a LAN match is recorded, and nothing is sent anywhere except between the PCs in
  the match. The brain server is not involved, and no consent or data collection applies.
- Player names are shown to the others in the lobby and the match. The name is saved only on
  your own PC (`data/lan_profile.json`).
- AI models run on the host. A cloud model receives the same short match summaries as in the
  single-player modes.
- **Packet checks:** the host accepts packets only from players it has let in. Each player gets
  a random token in the lobby, and the host checks it on every packet.
- **Limits:** every packet has a size limit, also after decompression. Names are cleaned, and
  every number is clamped to its range.

## 5. Measured (one PC, 127.0.0.1, 2026-10-24)

`python -m tools.lan_smoke` runs a host and two players as three separate programs, with the
playbook at every set of controls. It then compares what the players saw with the host's record.

| Run | Snapshots received | Late or lost | Own-movement corrections | Kills seen = host's |
|---|---|---|---|---|
| Blue (host + AI) vs Red (2 players), clean | 405 and 405 | 0 | 0 | yes, both |
| Same, simulated bad Wi-Fi: 5% loss, 25 ± 15 ms delay each way | 382 and 392 | 24 and 15 | 0 | yes, both |
| Free-for-all with a Qwen2.5-1.5B fighter on the host | 514 and 514 | 0 | 0 | yes, both |

- **Bad Wi-Fi:** on the host, a step's input was missing 20 and 11 times, and it caught up with
  17 and 7 double steps.
- **Before the fixes:** the first version had 12–14 corrections on the bad-Wi-Fi run (mean
  0.3 m, up to 2.2 m). They came from steps the host replaced with "stand still" and from inputs
  sent for a life that had ended. Both are fixed (section 3).
- **Qwen fighter:** answered 10 of 10 times (1.15 s each). The players saw its tactic, its
  lines and its card.
- **Not yet tried on a real Wi-Fi** with two PCs: every test ran on one PC.

## 6. Commands

```powershell
# the normal way: the menu, LAN party
.\.venv\Scripts\python.exe -m client

# host or join from the command line
.\.venv\Scripts\python.exe -m client.lan_host --name Ana --mode teams --ai none --ai <id>   # AIs on Red
.\.venv\Scripts\python.exe -m client.lan_client --join 192.168.1.20 --name Ben --team 0

# tests on one PC (127.0.0.1 only, nothing goes out on the network)
.\.venv\Scripts\python.exe -m tools.lan_smoke
.\.venv\Scripts\python.exe -m tools.lan_smoke --netsim "loss=0.05,delay=25,jitter=15"
.\.venv\Scripts\python.exe -m tools.lan_smoke --mode ffa --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf --frames 3000
```

## 7. Limits

- People join in the lobby only. Someone who joins during a match is told to try again when it
  ends.
- No text or voice chat between players; the AIs' lines and game messages appear in the chat
  area.
- The commander mode (AI squad bots) is single-player; co-op against the commander's squad
  would need the bot simulation to support several players.
- Every PC needs the same version of the game (the arena fingerprint check enforces it).
- The host's PC does the most work: AI models, the simulation and the snapshots. The traffic is
  small: about 0.7 KB per snapshot, 14 KB/s per player (measured: 562 KB to two players in a
  20 s run).

## 8. Files

| File | Contents |
|---|---|
| `client/lan_net.py` | Packets (JSON + zlib), UDP endpoints, discovery, addresses, the bad-Wi-Fi simulator for tests |
| `client/lan_host.py` | Lobby, joins and teams, remote players' controllers, snapshots, catch-up |
| `client/lan_client.py` | Joining, the match rebuilt from snapshots, prediction, reconciliation, interpolation |
| `client/launcher_lan.py` | The LAN party, host lobby and guest lobby screens |
| `client/arena_app.py` | Hooks for a LAN host (`net`), shared by every fighter mode |
| `sim/fighters.py` | `extra_step` for catch-up; `FighterGrid` line of sight |
| `tools/lan_smoke.py` | Host and two players on one PC, compared with each other |
