# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-cb8a23a52b54606d653f
"""Desktop API keys: only what the player typed, kept in the system credential store."""
import json
import sys

import client.ai_profiles as aip


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, service, name):
        return self.store.get((service, name))

    def set_password(self, service, name, value):
        self.store[(service, name)] = value


def test_keys_live_in_keyring_and_old_file_is_migrated(tmp_path, monkeypatch):
    fake = FakeKeyring()
    monkeypatch.setitem(sys.modules, "keyring", fake)
    legacy = tmp_path / "ai_keys.json"
    legacy.write_text(json.dumps({"openrouter": "k1"}), encoding="utf-8")
    monkeypatch.setattr(aip, "LEGACY_KEYS_FILE", str(legacy))
    monkeypatch.setattr(aip, "_migrated", False)
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")

    assert aip.get_key("openrouter") == "k1"
    assert not legacy.exists(), "the plain-text key file must be removed after migration"
    assert aip.get_key("openai") is None, "no environment-variable fallback"
    aip.set_key("openai", "  k2  ")
    assert fake.store[(aip.KEYRING_SERVICE, "openai")] == "k2"
    assert aip.masked_key("openai") == "key saved"


def test_missing_credential_store_means_no_key(monkeypatch):
    class Broken:
        def get_password(self, *a):
            raise RuntimeError("no backend")

        def set_password(self, *a):
            raise RuntimeError("no backend")

    monkeypatch.setitem(sys.modules, "keyring", Broken())
    monkeypatch.setattr(aip, "_migrated", True)
    assert aip.get_key("openai") is None
    try:
        aip.set_key("openai", "k")
        raise AssertionError("set_key must report the failure")
    except RuntimeError as exc:
        assert "credential store" in str(exc)


def test_desktop_server_mode_sends_the_cloud_profile_key(tmp_path, monkeypatch):
    from dataclasses import asdict

    from client.app import ClientApp, ClientConfig
    monkeypatch.setitem(sys.modules, "keyring", FakeKeyring())
    monkeypatch.setattr(aip, "_migrated", True)
    monkeypatch.setattr(aip, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    p = aip.add_cloud_profile("openai", "m1")
    aip.set_key("openai", "k9-desktop")
    app = ClientApp.__new__(ClientApp)          # no window needed for this method
    app.web, app.cfg = False, ClientConfig(mode="server", ai=p.id)
    assert app._player_llm() == {"preset": "openai", "model": "m1", "api_key": "k9-desktop"}
    assert "k9-desktop" not in json.dumps(asdict(app.cfg)), "the key must never be in the config (run reports)"


def test_browser_key_prompt_keeps_the_key_in_memory_only(monkeypatch):
    from client import transport_js
    from client.app import ClientApp
    answers = iter(["OpenAI", "some-model", "sk-browser-secret-1234"])
    monkeypatch.setattr(transport_js, "ask", lambda msg, default="": next(answers))
    app = ClientApp.__new__(ClientApp)
    app.web, app.player_llm, app.note = True, None, ""
    app._ask_player_llm()
    assert app.player_llm == {"preset": "openai", "model": "some-model", "api_key": "sk-browser-secret-1234"}
    assert "1234" in app.note and "sk-browser-secret" not in app.note
    assert app._player_llm() is app.player_llm

    answers = iter(["ollama"])                  # local servers are not reachable from the game server
    monkeypatch.setattr(transport_js, "ask", lambda msg, default="": next(answers))
    app.player_llm = None
    app._ask_player_llm()
    assert app.player_llm is None and "unknown provider" in app.note


def test_every_cloud_preset_builds_an_engine_with_the_saved_key(monkeypatch):
    """Regression: engine_for passed a removed make_engine argument (key_file), so every
    non-custom cloud profile failed with TypeError before any request was made."""
    fake = FakeKeyring()
    monkeypatch.setitem(sys.modules, "keyring", fake)
    monkeypatch.setattr(aip, "_migrated", True)
    for preset in [p for p in aip.CLOUD_PRESETS if p != "custom"]:
        aip.set_key(preset, f"key-{preset}")
        prof = aip.AIProfile(f"cloud:{preset}:m", preset, "cloud", preset=preset, model="m")
        aip.forget_engine(prof.id)
        eng = aip.engine_for(prof)
        headers = eng._headers
        assert headers.get("Authorization") == f"Bearer key-{preset}" or headers.get("x-api-key") == f"key-{preset}"
    custom = aip.AIProfile("cloud:custom:https://x.example/v1:m", "x", "cloud", preset="custom", model="m",
                           base_url="https://x.example/v1")
    aip.set_key(aip.key_name("custom", custom.base_url), "key-custom")
    aip.forget_engine(custom.id)
    assert aip.engine_for(custom)._headers["Authorization"] == "Bearer key-custom"


def test_provider_errors_are_explained():
    p = aip.AIProfile("cloud:openrouter:m", "x", "cloud", preset="openrouter", model="m")
    assert "refused the API key" in aip.explain_error("ProviderError: HTTP 401: User not found.", p)
    assert "not enabled for your" in aip.explain_error(
        "ProviderError: HTTP 404: Function 'abc': Not found for account 'x'", p)
    assert "did not answer within 60 s" in aip.explain_error("ReadTimeout: The read operation timed out", p)
