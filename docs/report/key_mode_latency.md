# Key Mode: Latency Ideas, What Was Built, and What Was Measured

October–November 2026. In "Presses every key" mode a language model plays an AI fighter by writing
key presses (`client/key_pilot.py`, `godot/scripts/fighter_ai.gd`, `docs/arena_modes.md` §3a).
This report checks a list of proposed latency tricks against the code, records what was changed,
and gives the measured results. The raw results are in `.tools/` (local, not in git):
`keys_ab_qwen15.json`, `gemini_pool_probe.json`; the benches' results are in
`data/ai_duels/key_protocol_bench.json`.

## 1. The proposals and where the game stood

| Proposal | Already in the game? | Verdict |
|---|---|---|
| **Action chunks with a key buffer.** One answer is a timed sequence of keys, played from a queue. | **Yes.** One answer is up to 6 presses (`"N N U+X U U U+S"`), about 0.3–1.8 s of play. Each letter has a fixed hold time in 20 Hz steps (U/D/Q/E 0.30 s, S 0.15 s, C 0.50 s, turns one step). The game queues them and plays them back. | Done. Letting the model choose hold times was tested (§2) and lost. |
| **Overlapping requests** ("conveyor belt"), with stale answers dropped. | **Partly.** The next request goes out before the queue runs dry (at 1.3 × the measured first-key time). A newer answer replaces what is left of the older one. Damage cancels the old answer and asks again. Only one request per fighter is in flight. | Worth it for cloud models, with at most 2–4 in flight (§5). Needs a strict newest-answer-wins check first. |
| **logit_bias or packed keys** (`W3A2F1D4`, max_tokens 8). | **Local models:** a GBNF grammar forces the key format, which is stronger than logit_bias. **Cloud models:** parsed leniently, no constraint. | Skip logit_bias and packing (§2). Switch thinking off instead (built, §3). |
| **Stream keys straight into the game.** | **Yes.** Each key is pressed the moment its letter streams in. The HTTP connection is reused. | Done. Realtime WebSocket APIs do not fit (see below). |
| **Dead reckoning** (aim where the enemy will be) and **last-key inertia**. | **No.** The Godot game described enemies at their current position. Out of keys, the fighter stood still after 0.3 s. | Built (§3). |

Notes on the claims behind the proposals:

- **Lumine** is real: it reads the screen at 5 Hz and outputs keyboard and mouse actions at 30 Hz
  ([arXiv 2511.08892](https://arxiv.org/abs/2511.08892)). It is a 7B vision model trained on
  gameplay, not a prompted API model, which is why chunking works so well there.
- **GameBot's COTA** demo claims under 100 ms responses
  ([AI and Games](https://www.aiandgames.com/p/gamebots-cota-demo-showcases-fps)); its
  architecture is not public. **TaskFrame** could not be found.
- **logit_bias:** OpenAI accepts it
  ([API reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create));
  Groq rejects it with HTTP 400. It only shifts single-token odds, and tokenizers merge text like
  `W3` or `A2F` into multi-character tokens, so it cannot enforce a format.
- **"Under 20 ms" over the internet** is not possible: the network round trip to Gemini alone was
  210–390 ms (`data/ai_duels/gemini_latency_lab.json`).
- **vLLM's `/v1/realtime`** exists ([vLLM blog](https://vllm.ai/blog/2026-01-31-streaming-realtime))
  but is aimed at streaming audio, and it is self-hosted; players bring cloud keys.

## 2. Packed keys with durations: already measured, slower

`tools/key_protocol_bench.py` compared the current format (`now`) with shorter prompts
(`compact`) and packed answers with durations (`compact_packed`, `tight_packed`). 60 situations per
local model, 20 for Gemini. Aim = the answer starts with the hinted turn keys.

| Model | Format | Valid | Aim | First key | Whole answer | Prompt tokens |
|---|---|---|---|---|---|---|
| Qwen2.5 1.5B (local GPU) | now | 60/60 | 13/30 | 0.10 s | 0.30 s | 1,925 |
| | compact | 60/60 | 13/30 | 0.08 s | 0.27 s | 1,238 |
| | compact_packed | 60/60 | 11/30 | 0.21 s | 0.44 s | 1,218 |
| | tight_packed | 60/60 | 13/30 | 0.21 s | 0.52 s | 1,034 |
| Qwen2.5 3B (local GPU) | now | 60/60 | 8/30 | 0.12 s | 0.36 s | 1,925 |
| | compact_packed | 60/60 | 13/30 | 0.21 s | 0.50 s | 1,218 |
| Gemini 3.1 Flash-Lite | now | 20/20 | 10/10 | 1.24 s | 1.28 s | 1,846 |
| | compact | 20/20 | 7/10 | 1.76 s | 1.76 s | 1,174 |
| | tight_packed | 20/20 | 6/10 | 4.28 s | 4.29 s | 959 |

Fewer output tokens did not make answers faster: the packed formats doubled the time to the first
key on local models and tripled it on Gemini, with no better aim.

## 3. What was built

### 3.1 Aim lead for the model's delay (`godot/scripts/fighter_ai.gd`)

For a visible enemy, the situation's aim hint (`aim R R M (+23)`) now points where the enemy will be
when the answer's shot goes out. Both fighters' positions are moved forward by their speed times
`_lead_s()` = measured first-key time (EMA) + 0.15 s, capped at 0.8 s (`LEAD_EXTRA_S`,
`LEAD_MAX_S`). The Godot rifle is hitscan, so this is the whole lead. (The Pygame version already led
by bullet flight time only.)

### 3.2 Keep the last move when out of keys ("glide")

When the key queue is empty, the fighter keeps the last move its keys gave it (a strafe, say) for up
to `GLIDE_S` = 1 s, but only while there are `GLIDE_ROOM_M` = 2 m of room that way. It never
shoots or turns without the model. A press without a move (shoot, wait) ends the glide. Time out of
keys for 0.3 s or more still counts as "not the model" in the results. The results also report
`glide_s` and `lead_s`.

This also fixed a wrong comment: the old one said the playbook moves the fighter when keys run out,
but the Godot fighter only stood still (the Pygame `KeyPilot` does use a playbook stand-in).

### 3.3 Thinking off for cloud models in key mode (`brain/llm/providers.py`)

Streamed requests (only key mode streams) send `reasoning_effort`. On a refusal the engine tries the
next value down `EFFORT_LADDER = ["none", "minimal", "low"]`, picking a value the error lists as
supported when it lists them, and stops sending it when the parameter itself is refused or the
error is unclear. Local servers never get it. Tactics and Commander requests are unchanged. Accepted
values differ by provider: OpenAI GPT-5.1+ and Groq Qwen3 take `none`
([OpenAI model page](https://developers.openai.com/api/docs/models/gpt-5.1),
[Groq API reference](https://console.groq.com/docs/api-reference)), GPT-5 takes `minimal`, and
Groq gpt-oss only `low`/`medium`/`high`.

Checked against simulated provider replies (httpx mock transport):

| Simulated model | Values sent on the first call | Settled on |
|---|---|---|
| GPT-5.1 style (accepts `none`) | `none` | `none` |
| GPT-5 style ("Supported values are: 'minimal', 'low', ...") | `none`, `minimal` | `minimal` |
| Groq gpt-oss style ("must be one of low, medium, or high") | `none`, `low` | `low` |
| No thinking ("Unrecognized request argument: reasoning_effort") | `none`, then nothing | not sent |
| Unclear 400 ("Invalid argument.") | `none`, then nothing | not sent |

### 3.4 `--keys-v1`

An arena command-line option that switches off 3.1 and 3.2, to compare old and new.

## 4. Measured results

### 4.1 A/B: local Qwen2.5 1.5B in key mode vs the built-in playbook

6 seeds (11–16) × 2 versions, 120 s each, city map, `--mode watch --kills 50`, headless.

| | Old (`--keys-v1`) | New |
|---|---|---|
| Model hit rate | 15 / 569 = 2.6% | 23 / 550 = 4.2% |
| Model kills : playbook kills | 0 : 39 | 2 : 42 |
| Damage dealt by the model | 300 | 460 |
| Playbook hit rate (for comparison) | 198 / 477 = 42% | 217 / 449 = 48% |
| Time spent gliding | 0 s | 0.6 s |
| First key (median) | 0.166 s | 0.166 s |
| Errors | 0 | 0 |

- Accuracy rose in 5 of 6 seeds, but 6 seeds cannot rule out chance (sign test p ≈ 0.2).
- The glide almost never happens with a local model: the next request goes out early and answers
  take about 0.67 s, so the queue rarely runs dry. It is meant for slow cloud models.
- The limit is the model's decisions, not its speed: the playbook hits about ten times as often.

### 4.2 Thinking off on Gemini 3.1 Flash-Lite

10 calls each way, real fight situations, 3 s apart: first key p50 0.92 s with the default, 0.98 s
with `reasoning_effort: none` (accepted). The model reported no thinking tokens either way, so this
is noise; the setting is a safeguard for models that think by default.

## 5. Pooling several API keys for one fighter (tested, not built)

The idea: rotate 4–5 keys from separate projects so one fighter can keep 3–4 requests in flight
without being rate limited.

**Probe on one Gemini key** (`gemini-3.1-flash-lite`, 42 real key-mode requests):

| Round | Accepted | First key p50 | Slowest | Cached prompt tokens |
|---|---|---|---|---|
| One at a time, back to back (16) | 16/16 | 1.75 s | 22.5 s | 0 |
| 2 in flight, 0.3 s apart (10) | 10/10 | 1.62 s | 12.4 s | 0 |
| 4 in flight, 0.3 s apart (16) | 15/16 (one 40 s timeout) | 1.23 s | 21.0 s | 0 |

- No HTTP 429 at any concurrency. The 5–22 s stalls came even one request at a time, and 12 requests
  at 4 in flight then came back in about 1 s each. They look like provider load, not a per-key
  limit, so more keys probably would not remove them. (A second key could not be tested: the saved
  OpenRouter key has expired.)
- Prompt caching never happened (0 cached tokens in 41 answers), so there is no "cache warm-up"
  for extra keys to pay.

**Simulation with these measured times** (10 simulated minutes, about 1 s of keys per answer; it
assumes response time does not depend on load, so it is an upper bound):

| Setup | Requests/min | Time the fighter has keys | Age of the keys being pressed |
|---|---|---|---|
| 1 in flight (today) | 12 | 20% | 2.3 s |
| 2 in flight, 0.6 s apart | 27 | 33% | 1.8 s |
| 4 in flight, 0.3 s apart | 57 | 52% | 1.6 s |
| 4 in flight, today's `id !=` check | 57 | 64% | 1.9 s, with 171 older answers replacing newer ones |

A fresh answer every 0.3 s is not a 0.3 s reaction: each answer still describes the game as it was
1.2 s or more earlier. A hedged duplicate request after 2 s without a first key cut answers over
4 s from 34% to 12% in simulation, at 1.35 requests per answer (stalls came in clusters in the
probe, so the real gain is smaller).

**Why key pooling was not built:**
- Google's general [API Terms](https://developers.google.com/terms) (§2d) forbid trying to
  circumvent documented limits; going beyond them needs Google's consent. Several free projects for
  one bot is that kind of workaround. Keys within one project share one quota
  ([Google Cloud docs](https://cloud.google.com/gemini/docs/quotas)), so they would not help.
- Players bring their own keys, so the game would be asking players to do this.
- One key already handled 4 requests in flight.

**What could be built on one key:** 2 requests in flight per cloud fighter (up to 4 as an option),
with strict newest-answer-wins (drop any answer whose id is lower than the one playing; this
changes `fighter_ai.gd` and `server/local_fighters.py`, which refuses a second request today), and
optionally a hedged duplicate after 2 s. Cost: 2–5× more requests per match (about 170 for a
3-minute match at 57/min).

## 6. Other findings

- `gemini-2.5-flash` returns HTTP 404 (retired by Google); the saved OpenRouter key returns HTTP 401
  (expired).
- Local Qwen 1.5B is already faster than any cloud setup above (first key 0.17 s in game, keys
  about 100% of the time) and still loses: aiming, not latency, is the bottleneck. The next lever
  is a stronger model or letting the game finish the aim when the model shoots; the latter is a
  design choice, because key mode is meant to be the model alone.
