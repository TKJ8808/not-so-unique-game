# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-4ca3c0adaf1f0156de0f
"""Local-only AI endpoints for the Godot game on this PC (godot/), mirroring the Pygame menu.

    GET  /local/ais                 every AI found right now (playbook, GGUF files, local servers, cloud profiles)
    POST /local/ais/cloud           add a cloud AI: {preset, model, base_url?, api_key?}
    POST /local/ais/remove          {id}
    POST /local/models              models a provider offers: {preset, base_url?, api_key?}
    POST /local/ais/test            {id, control?} the menu's "Test it" (fighter, commander, key pilot)
    GET  /local/catalog             the model catalog (client/model_catalog.py): models, downloads, this PC
    POST /local/catalog/download    {id} download a catalog model into models/ (one at a time)
    POST /local/catalog/cancel      {id}
    POST /local/catalog/delete      {id} delete a downloaded catalog model

Only direct loopback requests are served (no proxy headers), and every request must carry
X-Local-Key (the value of data/admin.key). A web page cannot add that header without a CORS
preflight, which this server never grants for /local, so other sites in a browser cannot call it.
Keys go into the system credential store (client/ai_profiles.py); they are never returned.
"""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from server.security import is_direct_local


class CloudIn(BaseModel):
    preset: str = Field(..., max_length=40)
    model: str = Field(..., min_length=1, max_length=200)
    base_url: str | None = Field(None, max_length=300)
    api_key: str | None = Field(None, max_length=400)


class ModelsIn(BaseModel):
    preset: str = Field(..., max_length=40)
    base_url: str | None = Field(None, max_length=300)
    api_key: str | None = Field(None, max_length=400)


class IdIn(BaseModel):
    id: str = Field(..., max_length=400)
    control: str = Field("tactics", max_length=20)


def local_guard(request: Request) -> None:
    if not is_direct_local(request.client, request.headers):
        raise HTTPException(404)
    if not request.app.state.hub.secrets.check_admin_key(request.headers.get("x-local-key")):
        raise HTTPException(401, "X-Local-Key required (data/admin.key)")


router = APIRouter(prefix="/local", dependencies=[Depends(local_guard)])


def _profile_dict(p) -> dict:
    d = asdict(p)
    d["short"] = p.short
    d["third_party"] = p.third_party
    return d


def _find(pid: str):
    from client import ai_profiles as aip
    if pid == "none":
        return aip.NONE_PROFILE
    p = next((x for x in aip.discover() if x.id == pid), None)
    if p is None:
        raise HTTPException(404, "no such AI (refresh the list)")
    return p


# Plain "def" endpoints: FastAPI runs them in a worker thread, so slow model calls never block the server.
@router.get("/ais")
def list_ais() -> dict:
    from client import ai_profiles as aip
    return {"ais": [_profile_dict(p) for p in aip.discover()],
            "cloud_presets": aip.CLOUD_PRESETS, "cloud_names": aip.CLOUD_NAMES}


@router.post("/ais/cloud")
def add_cloud(body: CloudIn) -> dict:
    from client import ai_profiles as aip
    if body.preset not in aip.CLOUD_PRESETS:
        raise HTTPException(400, "unknown provider")
    url = (body.base_url or "").strip().rstrip("/") or None
    if body.preset == "custom" and not (url or "").startswith(("http://", "https://")):
        raise HTTPException(400, "the server URL must start with http:// or https://")
    if body.api_key and body.api_key.strip():
        try:
            aip.set_key(aip.key_name(body.preset, url), body.api_key.strip())
        except RuntimeError as exc:
            raise HTTPException(500, str(exc))
    elif body.preset != "custom" and not aip.get_key(body.preset):
        raise HTTPException(400, "enter your API key first")
    p = aip.add_cloud_profile(body.preset, body.model.strip(), url)
    aip.forget_engine(p.id)
    return {"profile": _profile_dict(p)}


@router.post("/ais/remove")
def remove(body: IdIn) -> dict:
    from client import ai_profiles as aip
    aip.remove_profile(body.id)
    aip.forget_engine(body.id)
    return {"ok": True}


@router.post("/models")
def models(body: ModelsIn) -> dict:
    from client import ai_profiles as aip
    url = (body.base_url or "").strip().rstrip("/") or None
    key = (body.api_key or "").strip() or aip.get_key(aip.key_name(body.preset, url))
    if not key and body.preset != "custom":
        raise HTTPException(400, "enter your API key first")
    try:
        return {"models": aip.list_models(body.preset, key, url if body.preset == "custom" else None)}
    except Exception as exc:  # noqa: BLE001 - shown in the menu
        raise HTTPException(502, f"could not list models: {exc}"[:240])


@router.post("/ais/test")
def test(body: IdIn) -> dict:
    from client import ai_profiles as aip
    p = _find(body.id)
    try:
        res = aip.test_profile(p, states=3)
    except Exception as exc:  # noqa: BLE001 - e.g. the model file does not fit in memory
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:240]}
    if body.control == "keys" and p.kind != "none":
        from client.key_pilot import test_key_pilot
        try:
            k = test_key_pilot(aip.engine_for(p), 3)
            k.pop("rows", None)
            k["first_error"] = aip.explain_error(k.get("first_error", ""), p)
            res["keys"] = k
        except Exception as exc:  # noqa: BLE001
            res["keys"] = {"valid": 0, "states": 3, "first_error": f"{type(exc).__name__}: {exc}"[:200]}
    return res


# ------------------------------------------------------------- model catalog
class CatalogIn(BaseModel):
    id: str = Field(..., max_length=80)


@router.get("/catalog")
def catalog() -> dict:
    from client import model_catalog as mc
    return mc.listing()


@router.post("/catalog/download")
def catalog_download(body: CatalogIn) -> dict:
    from client import model_catalog as mc
    try:
        return {"job": mc.start(body.id)}
    except KeyError:
        raise HTTPException(404, "not in the catalog")
    except (RuntimeError, OSError) as exc:
        raise HTTPException(409, str(exc)[:240])


@router.post("/catalog/cancel")
def catalog_cancel(body: CatalogIn) -> dict:
    from client import model_catalog as mc
    mc.cancel(body.id)
    return {"ok": True}


@router.post("/catalog/delete")
def catalog_delete(body: CatalogIn) -> dict:
    from client import model_catalog as mc
    try:
        mc.delete(body.id)
    except KeyError:
        raise HTTPException(404, "not in the catalog")
    except (RuntimeError, OSError) as exc:
        raise HTTPException(409, str(exc)[:240])
    return {"ok": True}


@router.get("/hardware")
def hardware() -> dict:
    from client import model_catalog as mc
    return {"system": mc.system(), "profile": mc.hardware_profile()}


@router.post("/hardware/tune")
def hardware_tune() -> dict:
    from client import model_catalog as mc
    try:
        prof = mc.autotune(run_bench=True)
        return {"ok": True, "system": mc.system(), "profile": prof}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"hardware tune failed: {exc}"[:240])


@router.post("/catalog/install-runner")
def install_runner() -> dict:
    from client import model_catalog as mc
    try:
        return mc.install_llama_server()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"could not install GPU runner: {exc}"[:240])
