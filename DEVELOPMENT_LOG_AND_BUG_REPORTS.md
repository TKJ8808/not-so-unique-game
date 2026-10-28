# 📓 Comprehensive Development Log, Bug Reports & Resolution Guide

> **Project**: Adaptive Arena 3D — Capstone Action Shooter  
> **Architecture**: PyOpenGL 3D Hardware Renderer + Pygame 2D Texture Overlay  
> **AI Core**: 30D Vector DB (FAISS C++), Layer 1 Telemetry, Layer 2 PlayerModel, Layer 2.5 UCB1 Contextual Bandit  

---

## 1. Complete Architecture & Feature Log

### 1.1 First-Person Shooter (FPS) & Viewmodel Engine
- **FPS Camera Perspective**: Configured `CAMERA_MODE = "FPS"` in `settings.py` as the primary game view.
- **3D Gun Viewmodel (`renderer_3d.py` -> `draw_fps_gun`)**:
  - Metallic sci-fi rifle receiver `(35, 35, 50)` with glowing neon cyan/pink optical scope.
  - Extended gun barrel, yellow ammo magazine, and glowing muzzle tip.
  - Player's 3D cybernetic gloved hand `(0, 160, 210)` holding the gun grip in the lower-right viewmodel space.
  - **Recoil Kinematics**: Dynamic recoil translation ($Z \mathrel{+}= 0.08$) and pitch rotational kickback ($-4^\circ$) when firing.
  - **Muzzle Flash Starburst**: 3D glowing particle and starburst flash at barrel tip upon firing.
- **Camera Perspective Toggle**: Pressing **`V`** toggles between First-Person (FPS) and Third-Person (TPS) cameras.

### 1.2 3D World Geometry & Log Hurdling Physics
- **3D Perimeter & Wall Cuboids**: Rendered textured 3D wall blocks up to $Z = 4.5$ height.
- **3D Wooden Logs / Cover Obstacles**: Horizontal log obstacles ($Z = 1.5$ height) placed around the map.
- **$Z$-Axis Vertical Jumping**: Spacebar applies jump impulse ($v_{\text{jump}} = 11.0$ m/s) against gravity ($g = -28.0$ m/s²). Players and bots can jump over logs or land on top of them ($y = 1.5$) for high-ground shooting advantage.

---

## 2. Bug Reports, Error Tracebacks & Solutions

### 🐛 Bug 1: Console `UnicodeEncodeError` on Windows (CP1252 Encoding)

#### Symptom & Stack Trace
```
File "analyze_vector_db.py", line 138, in run_analysis
    print(f"  {name:<26}: {f_val:.3f} -> {l_val:.3f} ({direction} by {abs(d):.3f})")
File "C:\Python312\Lib\encodings\cp1252.py", line 19, in encode
    return codecs.charmap_encode(input,self.errors,encoding_table)[0]
UnicodeEncodeError: 'charmap' codec can't encode character '\u25bc' in position 46: character maps to <undefined>
```

#### Root Cause
Windows terminal defaults to CP1252 encoding. When python scripts print UTF-8 directional arrow characters (`\u25bc` `▼` or `\u25b2` `▲`), the CP1252 encoder crashes.

#### Solution & Code Fix
1. Explicitly reconfigured standard output to UTF-8 at the top of analysis scripts:
   ```python
   import sys
   sys.stdout.reconfigure(encoding='utf-8')
   ```
2. Replaced raw unicode arrow characters with ASCII-safe status tags:
   ```python
   direction = "[+] INCREASED" if d > 0 else "[-] DECREASED"
   ```

---

### 🐛 Bug 2: `TypeError` in `Renderer3D.set_camera()` (Parameter Case Mismatch)

#### Symptom & Stack Trace
```
File "C:\Users\jaint\Desktop\game\main.py", line 381, in render
    self.renderer.set_camera((20.0, 1.5, 15.0), self.rotation_deg, 10.0, CAMERA_MODE="TPS")
TypeError: Renderer3D.set_camera() got an unexpected keyword argument 'CAMERA_MODE'
```

#### Root Cause
Line 381 in `main.py` invoked `set_camera(..., CAMERA_MODE="TPS")` using uppercase constant name, whereas the method definition in `renderer_3d.py` declared `camera_mode="TPS"` in lowercase.

#### Solution & Code Fix
Updated `main.py` to use `camera_mode=self.camera_mode`:
```python
# Before:
self.renderer.set_camera((20.0, 1.5, 15.0), self.rotation_deg, 10.0, CAMERA_MODE="TPS")

# After (Fixed):
self.renderer.set_camera((20.0, 1.5, 15.0), self.rotation_deg, 10.0, camera_mode="TPS")
```

---

### 🐛 Bug 3: `TypeError` in `AIPersona.update()` (Positional Argument Mismatch)

#### Symptom & Stack Trace
```
File "C:\Users\jaint\Desktop\game\main.py", line 353, in update
    self.ai_persona.update(dt, telemetry_feat.get("state", "CALM"), self.meta_controller.current_strategy)
TypeError: AIPersona.update() takes 2 positional arguments but 4 were given
```

#### Root Cause
`AIPersona.update(self, dt)` in `ai_persona.py` originally expected 1 argument (`dt`), but `main.py` passed 3 arguments (`dt`, `state`, `strategy`). Additionally, `main.py` called `on_kill` and `on_death` which were missing or named differently (`on_player_kill`).

#### Solution & Code Fix
Updated `AIPersona` in `ai_persona.py` to accept flexible positional arguments and alias methods:
```python
class AIPersona:
    def on_kill(self, strategy_name=None):
        self.on_player_kill()

    def on_death(self):
        self._say_tease("PANIC")

    def update(self, dt, player_state=None, current_strategy=None, player_moving=False):
        if player_state is not None:
            self.update_context(player_state, player_moving, dt)
        for msg in self.messages:
            msg["lifetime"] -= dt
            msg["y"] -= 8 * dt
        self.messages = [m for m in self.messages if m["lifetime"] > 0]

    def draw(self, surface, font=None):
        if font is None:
            font = pygame.font.SysFont("Consolas", 18, bold=True)
        # ... render dialogue text ...
```

---

### 🐛 Bug 4: `AttributeError: 'Leaderboard' object has no attribute 'draw'`

#### Symptom & Stack Trace
```
File "C:\Users\jaint\Desktop\game\main.py", line 404, in render
    self.leaderboard.draw(self.hud_surface)
AttributeError: 'Leaderboard' object has no attribute 'draw'
```

#### Root Cause
`Leaderboard` class in `leaderboard.py` managed JSON persistence and score calculations, but lacked a UI `draw(self, surface)` method required when `self.game_state == "LEADERBOARD"`.

#### Solution & Code Fix
Implemented `draw(self, surface)` in `leaderboard.py`:
```python
def draw(self, surface):
    panel_rect = pygame.Rect(WIDTH // 2 - 420, 50, 840, HEIGHT - 100)
    panel_surf = pygame.Surface((panel_rect.w, panel_rect.h), pygame.SRCALPHA)
    panel_surf.fill((10, 10, 25, 230))
    surface.blit(panel_surf, panel_rect.topleft)
    pygame.draw.rect(surface, NEON_CYAN, panel_rect, 2)

    # Title & Headers
    title = self.font_title.render("═ GLOBAL LEADERBOARD & AI RATING ═", True, NEON_YELLOW)
    surface.blit(title, title.get_rect(midtop=(WIDTH // 2, 70)))

    # Render top player rankings, scores, kills, accuracy, and AI push tiers
    top_list = self.get_top_entries(limit=12)
    y = 170
    for rank, entry in enumerate(top_list, 1):
        row_str = f"#{rank:<4} {entry['name']:<12} {entry['score']:<8} {entry['levels']:<8} {entry['kills']:<7} {entry['accuracy']:.0f}%   {entry['push_index']}%     {entry['tier']}"
        col = NEON_CYAN if rank == 1 else (NEON_PINK if rank <= 3 else WHITE)
        r_txt = self.font_mono.render(row_str, True, col)
        surface.blit(r_txt, (WIDTH // 2 - 390, y))
        y += 32
```

---

## 3. Summary of Verification & Test Status

- **3D Physics Unit Test**: Passed 100% (`test_3d_game.py`).
- **3D OpenGL Window Compilation**: Passed 100% (`main.py`).
- **3D FPS Gun Viewmodel Rendering**: Operational with recoil & muzzle flash.
- **Leaderboard UI Rendering**: Operational without attribute errors.

## 4. Phase 8 Implementation & Hypothetical Bug Reports

### 4.1 Massive Rewrite Features Added
- **Vector Engine**: Integrated FAISS-based Vector DB for indexing and searching 30D player telemetry arrays for behavior emulation.
- **RAG Pipeline**: Added contextual retrieval with Keyword/Vector search and RRF.
- **LLM Integration**: Included command flow from local LLM parsers into actionable bot states.
- **Bot AI**: Added Inverse Reinforcement Learning, Q-learning updates, and persona morale states.
- **Multiplayer**: Configured UDP state snapshots for authoritative host-client architecture.
- **Arena & Weapons**: Expanded level geometry and detailed gun viewmodels with dynamic recoil mapping.

### 🐛 Bug 5: Token Limit Overflows in RAG Context Builder
#### Symptom
```
ValueError: Token budget exceeded: 1205 tokens generated, maximum 1024 allowed.
```
#### Root Cause
RAG pipeline fetched too many detailed tactical narratives, causing the context string fed to `llama_cpp` to exceed the strict 1024-token budget.
#### Solution
Implemented a strict percentage-based budget allocator. Added text truncation and summarization logic using Bonferroni-corrected keyword extraction to compress past states without losing vital context.

### 🐛 Bug 6: Synchronization Issues in UDP State Snapshots
#### Symptom
Clients experienced severe "rubber-banding" and jittery entity movement when processing UDP packets.
#### Root Cause
Packets were arriving out of order or delayed. The client blindly applied state overrides without sequence numbers or interpolation.
#### Solution
Added a monotonically increasing `packet_sequence_id` to each UDP snapshot. The client now drops older packets and implements linear interpolation (Lerp) over a 50ms buffer for smooth rendering.

### 🐛 Bug 7: PyOpenGL Fog State Machine Bugs
#### Symptom
The screen turned entirely white or gray when toggling between third-person and first-person views.
#### Root Cause
OpenGL fog parameters (`GL_FOG_DENSITY`, `GL_FOG_COLOR`) were not properly reset or isolated between the 3D world projection phase and the 2D orthographic overlay/viewmodel rendering phase.
#### Solution
Wrapped the 3D rendering pipeline in `glPushAttrib(GL_ENABLE_BIT | GL_FOG_BIT)` and explicitly disabled `GL_FOG` before rendering the 2D UI and FPS viewmodel.

## Phase 8 Integration Fixes & Installation Troubleshooting (2026-09-20)

### Installation Issues
1. **Bug**: `pip install llama-cpp-python` failed with `CMake Error: CMAKE_C_COMPILER not set` (Missing `nmake`).
   **Cause**: The system lacks Visual Studio C++ Build Tools to compile from source, and PyPI did not have a default pre-built wheel for Windows Python 3.12.
   **Solution**: Advised user to bypass compilation by pulling the pre-built CPU wheel directly from the developer's repository: `pip install llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu`.

### Integration Bugs & Fixes
2. **Bug**: `SyntaxError: unexpected character after line continuation character` in `rag_system/tactical_db.py`.
   **Cause**: The AI subagent erroneously escaped triple quotes (`\"\"\"`) when writing docstrings across the `rag_system` files.
   **Solution**: Used multi-file find-and-replace to convert all escaped quotes back to standard `"""` string literals in `tactical_db.py`, `rag_retriever.py`, and `context_builder.py`. Also fixed escaped newline characters.

3. **Bug**: `AttributeError: 'QwenEngine' object has no attribute 'start'`
   **Cause**: `main.py` integration called `.start()` instead of the actual method name.
   **Solution**: Renamed the call to `self.llm_engine.start_background_loop()` in `main.py`.

4. **Bug**: `AttributeError: 'WeaponRegistry' object has no attribute 'weapons'` in `player.py`.
   **Cause**: The integration agent attempted to access an internal dict directly using an outdated assumption of the API.
   **Solution**: Updated `player.py` to use the correct API methods: `self.weapon_registry.get_all_ranged()` and `self.weapon_registry.get_all_melee()`.

5. **Bug**: `NameError: name 'dt' is not defined` inside `check_resource_pickups()` in `player.py`.
   **Cause**: Cooldown timers were accidentally updated inside the pickup function instead of the main `update(dt)` loop.
   **Solution**: Moved the `shield_timer`, `speed_timer`, and `triple_shot_timer` decrements to the proper `update(dt)` function.

6. **Bug**: `TypeError: PredefinedAI.__init__() missing 3 required positional arguments` in `bot.py`.
   **Cause**: `PredefinedAI` was initialized with just the bot type, completely ignoring the newly created `RLAgent`, `IRLAgent`, and `BotVisibility` dependencies.
   **Solution**: Updated `bot.py` to properly import and instantiate `RLAgent()`, `IRLAgent()`, and `BotVisibility()` during bot initialization. Also updated the `decide()` method call to pass the correct arguments (`bot_state`, `orders`, etc.) instead of a generic context dictionary.

### ChatGPT Fix Analysis (Phase 8 Wrap-up)

- **HUD `wep.ammo` AttributeError:** The UI tried reading `.ammo` and `.max_ammo` from `player.weapons[i]`, but `RangedWeapon` defined its variables as `.current_ammo` and `.total_ammo`. Fixed by synchronizing the UI layer with the core weapon registry data structure.
- **Client UDP `[WinError 10022]`:** Windows sockets require a UDP socket to be bound (even implicitly via `sendto`) before `recvfrom` can be called. Since `game_client.py`'s receive thread spun up immediately with a non-blocking `recvfrom`, Windows threw WSAEINVAL. Fixed by explicitly binding the socket to an ephemeral port `('0.0.0.0', 0)` on client initialization.
- **HUD Phase AttributeError:** UI attempted to read `resource_manager.current_phase.name`, but the variable was named `.phase`.
- **General Takeaway:** When orchestrating multi-agent/multi-phase architectures, strict API boundary definitions (like interfaces or typed protocols) must be established early on. LLMs generating separate modules often hallucinate property names (e.g., `ammo` vs `current_ammo`) when guessing how another module operates.
