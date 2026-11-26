# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-3823f25e121085056342
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
"""Pre-baked local voice synthesis (Piper TTS / Kokoro ONNX / Windows SAPI) with disk cache and text-only fallback.

Zero-Stall Rule: called only during intermissions inside /story/new and /story/next_chapter.
Outputs 16-bit mono PCM .wav files so Godot 4.7 AudioStreamWAV.load_from_file() loads cleanly.
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
from typing import Any

log = logging.getLogger("brain.story")

# Speaker -> (rate) for Windows SAPI: words per minute
_SAPI_RATES = {
    "ELDER_MIND": -2,    # measured/slow
    "COMMANDER": 2,      # brisk
}
_SAPI_DEFAULT_RATE = 0  # vessel/companion: neutral


def _voice_backend() -> tuple[str, str]:
    piper_model = os.environ.get("ELDER_PIPER_MODEL", "").strip()
    if piper_model and os.path.isfile(piper_model):
        piper_exe = shutil.which("piper") or os.environ.get("ELDER_PIPER_BIN", "")
        if piper_exe:
            return "piper", piper_model
    kokoro_model = os.environ.get("ELDER_KOKORO_MODEL", "").strip()
    if kokoro_model and os.path.isfile(kokoro_model):
        try:
            import kokoro_onnx  # noqa: F401
            return "kokoro", kokoro_model
        except ImportError:
            pass
    if os.name == "nt" and not os.environ.get("ELDER_DISABLE_TTS"):
        return "sapi", ""
    return "none", ""


def _sapi_synthesize(text: str, speaker: str, wav_path: str) -> bool:
    """Use PowerShell System.Speech to write a PCM .wav file. Returns True on success."""
    spkr_up = speaker.upper()
    if "ELDER" in spkr_up:
        rate = _SAPI_RATES["ELDER_MIND"]
    elif "COMMANDER" in spkr_up or "OVERSEER" in spkr_up:
        rate = _SAPI_RATES["COMMANDER"]
    else:
        rate = _SAPI_DEFAULT_RATE

    # Escape quotes in text for PowerShell
    ps_text = text.replace('"', '`"').replace("'", "`'")
    ps_script = (
        "Add-Type -AssemblyName System.Speech;"
        f"$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.Rate={rate};"
        f"$s.SetOutputToWaveFile('{wav_path}');"
        f"$s.Speak('{ps_text}');"
        "$s.SetOutputToDefaultAudioDevice();"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=8.0,
        )
        return result.returncode == 0 and os.path.isfile(wav_path) and os.path.getsize(wav_path) > 44
    except Exception:  # noqa: BLE001
        return False


def synthesize_line(text: str, speaker: str, out_dir: str) -> str | None:
    """Synthesize a single line to a cached .wav file; returns path or None if TTS unavailable."""
    clean = " ".join((text or "").split()).strip()
    if not clean:
        return None
    os.makedirs(out_dir, exist_ok=True)
    digest = hashlib.sha1(f"{speaker}:{clean}".encode("utf-8")).hexdigest()[:16]
    wav_path = os.path.join(out_dir, f"{digest}.wav")
    if os.path.isfile(wav_path) and os.path.getsize(wav_path) > 44:
        return wav_path

    backend, model_path = _voice_backend()
    if backend == "piper":
        piper_exe = shutil.which("piper") or os.environ.get("ELDER_PIPER_BIN", "piper")
        tmp = wav_path + ".tmp.wav"
        try:
            subprocess.run(
                [piper_exe, "--model", model_path, "--output_file", tmp],
                input=clean.encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15.0,
                check=True,
            )
            if os.path.isfile(tmp) and os.path.getsize(tmp) > 44:
                os.replace(tmp, wav_path)
                return wav_path
        except Exception as exc:  # noqa: BLE001
            log.debug("Piper synthesis fallback: %s", exc)
    elif backend == "kokoro":
        try:
            import wave
            import numpy as np
            from kokoro_onnx import Kokoro

            voices = os.environ.get("ELDER_KOKORO_VOICES", "")
            kok = Kokoro(model_path, voices)
            voice_name = "am_adam" if speaker == "ELDER_MIND" else "af_sarah"
            samples, sr = kok.create(clean, voice=voice_name, speed=1.0, lang="en-us")
            pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")
            tmp = wav_path + ".tmp.wav"
            with wave.open(tmp, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(int(sr))
                wf.writeframes(pcm.tobytes())
            os.replace(tmp, wav_path)
            return wav_path
        except Exception as exc:  # noqa: BLE001
            log.debug("Kokoro synthesis fallback: %s", exc)
    elif backend == "sapi":
        tmp = wav_path + ".tmp.wav"
        try:
            if _sapi_synthesize(clean, speaker, tmp):
                os.replace(tmp, wav_path)
                return wav_path
        except Exception as exc:  # noqa: BLE001
            log.debug("SAPI synthesis fallback: %s", exc)
        finally:
            if os.path.isfile(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    return None


def prebake_blueprint_audio(bp_dict: dict[str, Any], campaign_dir: str) -> dict[str, str]:
    """Pre-synthesize all prebaked_comms and dilemma prompts for a chapter during intermission."""
    audio_dir = os.path.join(campaign_dir, "audio")
    out: dict[str, str] = {}
    comms = bp_dict.get("prebaked_comms") or {}
    if isinstance(comms, dict):
        for lid, entry in comms.items():
            if isinstance(entry, dict) and entry.get("text"):
                p = synthesize_line(str(entry["text"]), str(entry.get("speaker", "ELDER_MIND")), audio_dir)
                if p:
                    entry["audio_path"] = p
                    out[lid] = p
    dilemmas = bp_dict.get("dilemmas") or {}
    if isinstance(dilemmas, dict):
        for did, entry in dilemmas.items():
            if isinstance(entry, dict) and entry.get("prompt"):
                p = synthesize_line(str(entry["prompt"]), str(entry.get("speaker", "ELDER_MIND")), audio_dir)
                if p:
                    entry["audio_path"] = p
                    out[did] = p
    return out
