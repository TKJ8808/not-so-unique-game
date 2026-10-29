# Plug In Any Model (Local, or the Player's Own API Key)

The bots' commander can run on any of these:

- **The local GGUF model** through llama.cpp (default: Qwen2.5-1.5B on the GPU).
- **Any OpenAI-compatible API.** This covers OpenAI, Google Gemini (its OpenAI-compatible endpoint), Groq, OpenRouter, Together, DeepSeek, Mistral and xAI, and local servers such as Ollama, LM Studio, the llama.cpp server and vLLM.
- **The Anthropic API** (native adapter).

You play against the bots as usual; only the model writing their orders changes.

**Cloud API keys always come from the player.** Nothing reads a key from an environment variable or from a file on the server. A player enters their own key, and it is used only for that player's matches, billed to that player.

| Where | Used by | Key |
|---|---|---|
| The desktop menu (`python -m client`, "AI models") | Your own matches on this PC: every mode, including AI fighters | Typed in the menu; saved in the system credential store (Windows Credential Manager) through `keyring`. Profiles: `data/ai_profiles.json`. See `docs/arena_modes.md` |
| Desktop client against a brain server (`python -m client --mode server --ai <profile id>`) | Your matches on that server | The menu's saved key for that profile, sent in `hello.llm` |
| Browser build | Your matches on the server | Press **K** on the consent screen and type provider, model and key. Kept in the tab's memory only |
| The brain server's own model (`tools.llm_connect --save`) | Players who did not enter a key | None: only a local GGUF model or a local server (Ollama, LM Studio, llama.cpp server, vLLM). Cloud models cannot be saved for the server |

## 1. How a player's key reaches the server

1. The client sends `hello` with `"llm": {"preset": "openai", "model": "<model>", "api_key": "<key>"}` over the WebSocket (`wss://` when deployed). See `docs/protocol_v1.md`, section 5.
2. The server accepts only the fixed cloud presets below (`brain/llm/providers.py::CLOUD_PRESETS`). Local servers and custom URLs are refused, so a player cannot make the server connect to an internal address.
3. The server builds an engine for that session (`server/app.py::_player_engine`). The key sits in that engine's request headers, in memory.
4. The commander's requests for that player's matches go to their provider (`brain/llm/scheduler.py`, `LLMRequest.engine`). These matches do not take one of the server model's `llm_max_active` slots.
5. When the session closes (or 30 s after a disconnect that is not resumed) the engine and the key are dropped (`MatchSession.drop_engine`).

The key is never stored, logged, or put in an error message. The scheduler logs only the error class and HTTP status for players' engines, since some providers echo part of the key in their error text. `tests/test_server.py` checks that a key sent in `hello` does not appear in any file the server writes.

`welcome` tells the client what happened: `"llm_source": "player_key"`, or `"llm_error"` with the reason the model was refused. A wrong key is not checked at connect time; the provider refuses each request and the bots keep their template orders.

Settings: `llm_player_keys` (default `true`) in `data/server_config.json` turns players' keys on or off.

## 2. Quick start

**Desktop, your own matches:** `python -m client`, open "AI models", "Add a cloud AI", type your key, pick a model, "Test it".

**Desktop against a brain server:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m client --mode server --ai cloud:openai:<model-name>   # a profile from the menu
```

**Test a cloud model on 8 real game states** (the key is typed hidden, used for this test only, never saved):

```powershell
.\.venv\Scripts\python.exe -m tools.llm_connect --preset openai --model <model-name> --ask-key
.\.venv\Scripts\python.exe -m tools.mock_client --llm openai:<model-name>    # a simulated match on a running server
```

**The server's own model** for players without a key (no key needed):

```powershell
.\.venv\Scripts\python.exe -m tools.llm_connect --local --save                              # the local GGUF model
.\.venv\Scripts\python.exe -m tools.llm_connect --local --model-path models\<file>.gguf --save
.\.venv\Scripts\python.exe -m tools.llm_connect --preset ollama --model <model-name> --save  # a local server
```

Restart the brain server after `--save`. The commander panel in the game shows `ORDERS llm` while the model's orders are in use.

## 3. Presets

| Preset | Kind | Base URL | Who can use it |
|---|---|---|---|
| `openai` | OpenAI-compatible | https://api.openai.com/v1 | Players, with their key |
| `gemini` | OpenAI-compatible | https://generativelanguage.googleapis.com/v1beta/openai | Players, with their key |
| `groq` | OpenAI-compatible | https://api.groq.com/openai/v1 | Players, with their key |
| `openrouter` | OpenAI-compatible | https://openrouter.ai/api/v1 | Players, with their key |
| `together` | OpenAI-compatible | https://api.together.xyz/v1 | Players, with their key |
| `deepseek` | OpenAI-compatible | https://api.deepseek.com/v1 | Players, with their key |
| `mistral` | OpenAI-compatible | https://api.mistral.ai/v1 | Players, with their key |
| `xai` | OpenAI-compatible | https://api.x.ai/v1 | Players, with their key |
| `anthropic` | Anthropic Messages API | https://api.anthropic.com | Players, with their key |
| `ollama` | OpenAI-compatible, local | http://127.0.0.1:11434/v1 | The server's own model; the desktop menu |
| `lmstudio` | OpenAI-compatible, local | http://127.0.0.1:1234/v1 | The server's own model; the desktop menu |
| `llamacpp` | OpenAI-compatible, local | http://127.0.0.1:8080/v1 | The server's own model; the desktop menu |
| `vllm` | OpenAI-compatible, local | http://127.0.0.1:8001/v1 | The server's own model; the desktop menu (vLLM's default port 8000 is the brain server's, so start it on 8001) |

The desktop menu also accepts any OpenAI-compatible URL ("custom"); the brain server does not. Provider URLs and model names change over time; check your provider's documentation if a preset stops working.

## 4. How it works

Every engine has the same call, `chat(system, user, schema)`, so the scheduler, validator and fallbacks are identical for all models (`brain/llm/engine.py`, `brain/llm/providers.py`).

**One order per bot, on any provider.** The local model gets a grammar that forces exactly one order per living bot. Remote models get the same constraint in a form almost every provider accepts: an object with one **required** property per bot (`"bot_<id>": {"action": ..., "target": ...}`), with the allowed actions for that bot's role as an enum. The answer is converted back to the usual list before validation.

**Structured-output ladder.** If a server refuses a mode, the engine steps down and remembers what works: strict JSON schema → JSON schema → JSON object mode → prompt only. It also adapts to two common parameter differences (models that do not accept `temperature`, and models that need `max_completion_tokens`). Weaker modes can only cost validity, never safety: every answer still goes through the validator, then one repair attempt, then the template orders.

**Timing.** Requests time out after `llm_timeout_s` (6 s). Answers older than `llm_max_age_s` (8 s) are dropped. The scheduler runs 8 workers when players' keys are on (1 for a local GPU model alone). If a provider is slow, rate-limited or down, the bots keep playing on template orders.

## 5. Measured results

| Path | Valid orders | Latency | Notes |
|---|---|---|---|
| Local GGUF through `chat()` (Qwen2.5-1.5B, GPU) | 12/12 | median 1.62 s, 95th percentile 2.75 s | `tools.llm_connect --local` |
| OpenAI-compatible path with a real model (the same Qwen served by `tools/openai_compat_local.py`) | 20/20 | median 1.35 s, 95th percentile 2.56 s | Strict JSON schema mode; the earlier array-based schema got 7/12, which is why the per-bot object form is used |
| Brain server using the OpenAI-compatible engine, 60 s real-time match | 10/10 | median 1.66 s, 95th percentile 2.45 s | 4 workers, 0 errors; bots received LLM orders |
| Cloud providers (OpenAI, Gemini, Anthropic, ...) | not measured | | No API key was available in the build session. The request formats, fallbacks and key handling were checked against fake servers (`tools/check_llm_providers.py`, 19 checks). Run `tools.llm_connect` with your key to measure your model |

Every test run is saved in `data/llm_connect/`.

## 6. Privacy

**The player's provider receives game state.** With a cloud model, each LLM-enabled match sends the battlefield summary (bot positions, roles, player health, the chosen plan) to that provider every 8 s. The desktop menu and the browser's key prompt say so. Choosing their own key is the player's decision, so it is allowed for web players too.

**The server's own model and web players.** If the server's own model were a third-party service, consented web players would not use it unless `"llm_allow_third_party_for_web": true` is set and the consent text names the provider. The server's own model normally runs locally, so this rarely applies.

## 7. Cost

At the default cadence the commander makes about 22 requests per 3-minute match. With players' keys, each player pays their own provider for their own matches; the server operator pays nothing for them. `tools.llm_connect` prints the token usage your provider reports in the saved record.

## 8. Settings (`data/server_config.json`)

| Key | Default | Meaning |
|---|---|---|
| `llm_player_keys` | true | Accept players' own keys in `hello.llm` |
| `llm_enabled` | false | Turn on the server's own model (for players without a key) |
| `llm_provider` | `local` | `local`, or a local server preset (`ollama`, `lmstudio`, `llamacpp`, `vllm`), or `openai` with a local `llm_base_url` |
| `llm_preset` | none | Preset for the base URL |
| `llm_base_url` | none | Overrides the preset's URL (must not need a key) |
| `llm_model` | none | Model name for server providers |
| `llm_model_path` | first GGUF found in `models/` | Local model file |
| `llm_timeout_s` | 6.0 | Per-request timeout (players' engines too) |
| `llm_temperature` | 0.2 | Sampling temperature (dropped automatically if a model refuses it) |
| `llm_structured` | `auto` | Starting rung of the ladder; `tools.llm_connect --save` stores what worked |
| `llm_workers` | 0 (auto) | Parallel requests: 8 with players' keys on, else 1 local, 4 remote |
| `llm_max_active` | 4 | Matches that may share the server's own model at once |
| `llm_cadence_s` / `llm_max_age_s` | 8.0 / 8.0 | How often to ask; when an answer is too old to use |
| `llm_allow_third_party_for_web` | false | See section 6 |

`llm_api_key_env` and `data/llm_api_key` are no longer read. The admin dashboard (`/admin/status`) shows the server's engine, how many matches use players' keys, the valid rate, latency and the last provider error.

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `welcome.llm_error`: unknown provider | A local preset or custom URL was sent to the server | Use one of the cloud presets in section 3 |
| `HTTP 401` in `/admin/status` `last_error` (player key) | Wrong or expired key | The player re-enters the key |
| `HTTP 404` | Wrong model name | Use a model name from the provider's model list ("List models" in the desktop menu) |
| `HTTP 429` | Rate limit on the player's account | Raise `llm_cadence_s`, or the player uses a higher tier; bots fall back to templates meanwhile |
| Many stale answers | The model is slower than 8 s | Raise `llm_timeout_s` and `llm_max_age_s`, or pick a faster model |
| Low valid rate | The model ignores the format | Check `first_invalid` in the `llm_connect` output; try a stronger model or a provider with JSON-schema support |
| `server LLM disabled: no API key ...` in the server log | The server's own model was set to a cloud provider | Use a local model; cloud models come from players' keys |
