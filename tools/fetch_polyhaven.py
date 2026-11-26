# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-da53a6482dbcf58a76e4
"""Download the CC0 Poly Haven textures and models the maps use (godot/assets/city, godot/assets/wilds).

    .venv\\Scripts\\python.exe tools/fetch_polyhaven.py

Every file is checked against the MD5 the Poly Haven API lists. Files already present and correct
are skipped. Poly Haven assets are CC0 (https://polyhaven.com/license): no attribution required,
but godot/assets/city/CREDITS.md lists them anyway.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.request

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "godot", "assets")
ROOT = os.path.join(ASSETS, "city")
WILDS_ROOT = os.path.join(ASSETS, "wilds")
API = "https://api.polyhaven.com/files/"
RES = "1k"

TEXTURES = [
    "concrete_wall_008", "dark_brick_wall", "brick_wall_02", "exterior_wall_cladding", "grey_plaster_02",
    "concrete_tile_facade", "brushed_concrete", "concrete_floor_worn_001", "asphalt_02", "asphalt_floor",
    "concrete_pavers_02", "herringbone_pavement_04", "rusty_metal_shutter", "painted_metal_shutter",
    "container_side", "metal_plate", "corrugated_iron_02",
]
MAPS = {"Diffuse": "diff", "nor_gl": "nor_gl", "arm": "arm"}
MODELS = [
    "street_lamp_02", "covered_car", "metal_trash_can", "utility_box_01", "Barrel_01", "wooden_crate_02",
    "exterior_aircon_unit", "security_light", "old_tyre", "modular_fire_escape",
]
# the open hills: grass, dirt paths, rock faces, boulders, ruin walls and bark
WILDS_TEXTURES = ["leafy_grass", "rocky_trail", "rock_face_03", "mossy_rock", "mossy_stone_wall", "pine_bark"]


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "elder-mind-capstone/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def _fetch(url: str, md5: str, path: str) -> bool:
    if os.path.exists(path):
        with open(path, "rb") as fh:
            if hashlib.md5(fh.read()).hexdigest() == md5:
                return False
    data = _get(url)
    if hashlib.md5(data).hexdigest() != md5:
        raise RuntimeError(f"MD5 mismatch for {url}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return True


def _download(root: str, title: str, textures: list[str], models: list[str]) -> int:
    got = 0
    credits = [f"# {title} assets", "", "All from [Poly Haven](https://polyhaven.com), licensed CC0 "
               "(https://polyhaven.com/license). Downloaded by tools/fetch_polyhaven.py.", ""]
    for name in textures:
        files = json.loads(_get(API + name))
        for key, short in MAPS.items():
            f = files[key][RES]["jpg"]
            got += _fetch(f["url"], f["md5"], os.path.join(root, "textures", name, f"{name}_{short}_{RES}.jpg"))
        credits.append(f"- texture `{name}`: https://polyhaven.com/a/{name}")
        print("texture", name, flush=True)
    for name in models:
        files = json.loads(_get(API + name))
        g = files["gltf"][RES]["gltf"]
        base = os.path.join(root, "models", name)
        got += _fetch(g["url"], g["md5"], os.path.join(base, f"{name}.gltf"))
        for rel, inc in g.get("include", {}).items():
            got += _fetch(inc["url"], inc["md5"], os.path.join(base, *rel.split("/")))
        credits.append(f"- model `{name}`: https://polyhaven.com/a/{name}")
        print("model", name, flush=True)
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "CREDITS.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(credits) + "\n")
    return got


def main() -> int:
    got = _download(ROOT, "City map", TEXTURES, MODELS)
    got += _download(WILDS_ROOT, "Open hills map", WILDS_TEXTURES, [])
    print(f"done: {got} files downloaded")
    return 0




def fix_imports() -> int:
    """Texture import settings for 3D use: VRAM-compressed with mipmaps (normal maps as normal maps).
    Run after Godot has imported the files once (godot --headless --path godot --import), then import
    again. Without mipmaps distant walls and streets shimmer."""
    n = 0
    walk = [w for root in (ROOT, WILDS_ROOT) for w in os.walk(os.path.join(root, "textures"))]
    for dirpath, _dirs, files in walk:
        for f in files:
            if not f.endswith(".jpg.import"):
                continue
            path = os.path.join(dirpath, f)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            new = (text.replace("compress/mode=0", "compress/mode=2")
                   .replace("mipmaps/generate=false", "mipmaps/generate=true")
                   .replace('"vram_texture": false', '"vram_texture": true'))
            if "_nor_gl_" in f:
                new = new.replace("compress/normal_map=0", "compress/normal_map=1")
            if new != text:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)
                n += 1
    print(f"import settings fixed: {n} files")
    return 0


if __name__ == "__main__":
    sys.exit(fix_imports() if "--fix-imports" in sys.argv else main())
