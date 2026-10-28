# Plug In Any Model (Local or API Key)

The bots' commander can run on any of these:

- **The local GGUF model** through llama.cpp (default: Qwen2.5-1.5B on the GPU).
- **Any OpenAI-compatible API.** This covers OpenAI, Google Gemini (its OpenAI-compatible endpoint), Groq, OpenRouter, Together, DeepSeek, Mistral and xAI, and local servers such as Ollama, LM Studio, the llama.cpp server and vLLM.
- **The Anthropic API** (native adapter).

You play against the bots as usual; only the model writing their orders changes.

**Two places to choose a model:**

| Where | Used by | How |
|---|---|---|
| The desktop menu (`python -m client`, "AI models") | Your own matches on this PC: every mode, including AI fighters | Pick from the list, add a cloud key, "Test it". Keys: `data/ai_keys.json`; profiles: `data/ai_profiles.json`. See `docs/arena_modes.md` |
| `tools.llm_connect --save` (this guide) | The brain server: browser and UE5 players | Saves to `data/server_config.json` and `data/llm_api_key`; restart the server |

The two do not share keys or settings, so a key added in the menu is never sent for web players.

## 1. Quick start (brain server)

```powershell
# 1. see the presets
.\.venv\Scripts\python.exe -m tools.llm_connect --list

# 2. test a model on 8 real game states (nothing is saved). Use a model name your provider lists today.
.\.venv\Scripts\python.exe -m tools.llm_connect --preset openai --model <model-name> --ask-key

# 3. if the result looks good, save it for the brain server (the key goes to data\llm_api_key)
.\.venv\Scripts\python.exe -m tools.llm_connect --preset openai --model <model-name> --ask-key --save

# 4. restart the brain server, then play
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m client --mode server
```

The commander panel in the game shows `ORDERS llm` while the model's orders are in use. Back to the local model at any time:

```powershell
.\.venv\Scripts\python.exe -m tools.llm_connect --local --save
```

More examples:

```powershell
# key from an environment variable instead of typing it
$env:GEMINI_API_KEY = "<your key>"
.\.venv\Scripts\python.exe -m tools.llm_connect --preset gemini --model <model-name> --save

# Anthropic (native adapter)
.\.venv\Scripts\python.exe -m tools.llm_connect --preset anthropic --model <model-name> --ask-key --save

# a local server, no key (start Ollama or LM Studio first and load a model)
.\.venv\Scripts\python.exe -m tools.llm_connect --preset ollama --model <model-name> --save

# any other OpenAI-compatible server
.\.venv\Scripts\python.exe -m tools.llm_connect --base-url http://<host>:<port>/v1 --model <model-name> --save

# another local GGUF file through llama.cpp
.\.venv\Scripts\python.exe -m tools.llm_connect --local --model-path models\<file>.gguf --save
```

## 2. Presets

| Preset | Kind | Base URL | Key |
|---|---|---|---|
| `openai` | OpenAI-compatible | https://api.openai.com/v1 | `OPENAI_API_KEY` |
| `gemini` | OpenAI-compatible | https://generativelanguage.googleapis.com/v1beta/openai | `GEMINI_API_KEY` |
| `groq` | OpenAI-compatible | https://api.groq.com/openai/v1 | `GROQ_API_KEY` |
| `openrouter` | OpenAI-compatible | https://openrouter.ai/api/v1 | `OPENROUTER_API_KEY` |
| `together` | OpenAI-compatible | https://api.together.xyz/v1 | `TOGETHER_API_KEY` |
| `deepseek` | OpenAI-compatible | https://api.deepseek.com/v1 | `DEEPSEEK_API_KEY` |
| `mistral` | OpenAI-compatible | https://api.mistral.ai/v1 | `MISTRAL_API_KEY` |
| `xai` | OpenAI-compatible | https://api.x.ai/v1 | `XAI_API_KEY` |
| `anthropic` | Anthropic Messages API | https://api.anthropic.com | `ANTHROPIC_API_KEY` |
| `ollama` | OpenAI-compatible, local | http://127.0.0.1:11434/v1 | none |
| `lmstudio` | OpenAI-compatible, local | http://127.0.0.1:1234/v1 | none |
| `llamacpp` | OpenAI-compatible, local | http://127.0.0.1:8080/v1 | none |
| `vllm` | OpenAI-compatible, local | http://127.0.0.1:8001/v1 | none (vLLM's default port 8000 is the brain server's, so start vLLM on 8001) |

`--base-url` overrides a preset's URL. Provider URLs and model names change over time; check your provider's documentation if a preset stops working.

## 3. How it works

Every engine has the same call, `chat(system, user, schema)`, so the scheduler, validator and fallbacks are identical for all models (`brain/llm/engine.py`, `brain/llm/providers.py`).

**One order per bot, on any provider.** The local model gets a grammar that forces exactly one order per living bot. Remote models get the same constraint in a form almost every provider accepts: an object with one **required** property per bot (`"bot_<id>": {"action": ..., "target": ...}`), with the allowed actions for that bot's role as an enum. The answer is converted back to the usual list before validation.

**Structured-output ladder.** If a server refuses a mode, the engine steps down and remembers what works: strict JSON schema → JSON schema → JSON object mode → prompt only. It also adapts to two common parameter differences (models that do not accept `temperature`, and models that need `max_completion_tokens`). Weaker modes can only cost validity, never safety: every answer still goes through the validator, then one repair attempt, then the template orders.

**Timing.** Requests time out after `llm_timeout_s` (6 s). Answers older than `llm_max_age_s` (8 s) are dropped. Remote models run with 4 parallel workers (one for a local GPU model). If a provider is slow, rate-limited or down, the bots keep playing on template orders.

## 4. Measured results

| Path | Valid orders | Latency | Notes |
|---|---|---|---|
| Local GGUF through `chat()` (Qwen2.5-1.5B, GPU) | 12/12 | median 1.62 s, 95th percentile 2.75 s | `tools.llm_connect --local` |
| OpenAI-compatible path with a real model (the same Qwen served by `tools/openai_compat_local.py`) | 20/20 | median 1.35 s, 95th percentile 2.56 s | Strict JSON schema mode; the earlier array-based schema got 7/12, which is why the per-bot object form is used |
| Brain server using the OpenAI-compatible engine, 60 s real-time match | 10/10 | median 1.66 s, 95th percentile 2.45 s | 4 workers, 0 errors; bots received LLM orders |
| Cloud providers (OpenAI, Gemini, Anthropic, ...) | not measured | | No API key was available in the build session. The request formats, fallbacks and key handling were checked against fake servers (17 checks). Run `tools.llm_connect` with your key to measure your model |

Every test run is saved in `data/llm_connect/`.

## 5. Keys and privacy

**API keys:**
- Keys are read from `--ask-key` (typed, hidden), an environment variable, or `data/llm_api_key`, which is written only by `--save`.
- `data/` is not in version control.
- Keys are sent only in request headers to the provider you chose. They are never logged and never appear in error messages.
- Local servers (localhost) never receive the key file.

**Third-party providers receive game state.** With a cloud model, each LLM-enabled match sends the battlefield summary (bot positions, roles, player health, the chosen plan) to that provider every 8 s. The server warns about this at startup.

**Web players are protected by default.** Matches from consented web players (role `web`) never use a third-party model unless you set `"llm_allow_third_party_for_web": true` in `data/server_config.json`, and the consent text (`client/consent.py`) must then name the provider.

## 6. Cost

At the default cadence the commander makes about 22 requests per 3-minute match with one LLM-enabled match, and at most 4 matches use the LLM at once (`llm_max_active`). Multiply by your provider's per-request token prices; `tools.llm_connect` prints the token usage your provider reports in the saved record.

## 7. Settings (`data/server_config.json`)

| Key | Default | Meaning |
|---|---|---|
| `llm_enabled` | false | Turn the LLM commander on |
| `llm_provider` | `local` | `local`, `openai` (any OpenAI-compatible API), `anthropic`, or a preset name |
| `llm_preset` | none | Preset for the base URL and key variable |
| `llm_base_url` | none | Overrides the preset's URL |
| `llm_model` | none | Model name for remote providers |
| `llm_model_path` | first GGUF found in `models/` | Local model file |
| `llm_api_key_env` | the preset's variable | Environment variable with the key (else `data/llm_api_key`) |
| `llm_timeout_s` | 6.0 | Per-request timeout |
| `llm_temperature` | 0.2 | Sampling temperature (dropped automatically if a model refuses it) |
| `llm_structured` | `auto` | Starting rung of the ladder; `tools.llm_connect --save` stores what worked |
| `llm_workers` | 0 (auto) | Parallel requests: 1 local, 4 remote |
| `llm_max_active` | 4 | Matches that may use the LLM at once |
| `llm_cadence_s` / `llm_max_age_s` | 8.0 / 8.0 | How often to ask; when an answer is too old to use |
| `llm_allow_third_party_for_web` | false | See section 5 |

The admin dashboard (`/admin/status`) shows the active engine, valid rate, latency and the last provider error.

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `HTTP 401` | Wrong or missing key | Re-run with `--ask-key`, or check the environment variable |
| `HTTP 404` | Wrong model name or base URL | Use a model name from your provider's model list; check `--base-url` |
| `HTTP 429` | Rate limit | Lower `llm_max_active`, raise `llm_cadence_s`, or use a higher tier; bots fall back to templates meanwhile |
| Many stale answers | The model is slower than 8 s | Raise `llm_timeout_s` and `llm_max_age_s`, or pick a faster model |
| Low valid rate | The model ignores the format | Check `first_invalid` in the `llm_connect` output; try a stronger model or a provider with JSON-schema support |
| `LLM disabled: ...` in the server log | Engine could not be created | The message says why (missing key, model name, or URL) |
