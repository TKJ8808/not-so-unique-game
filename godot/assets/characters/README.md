# Mixamo characters

Without files here the game draws simple box soldiers. With them, the player and the bots use
rigged Mixamo characters and their animations (`scripts/character_visual.gd`).

## Folders

```
godot/assets/characters/
  player/
    character.fbx          the player's character
    anims/idle.fbx  walk.fbx  run.fbx  shoot.fbx  crouch.fbx  death.fbx  jump.fbx  hit.fbx
  bot/
    character.fbx          the bots' character (tinted per bot in the game)
    anims/...              same names
```

Every animation is optional; a missing one falls back to the closest (no `walk` plays `run`,
no `crouch` plays `idle`, and so on). `.glb` and `.gltf` work as well as `.fbx`.

## Download from mixamo.com (free Adobe account)

1. Pick a character, **Download**: Format **FBX Binary**, Pose **T-pose**, Skin **With Skin**.
   Save it as `character.fbx`.
2. With the same character selected, pick each animation and **Download**: Format **FBX Binary**,
   Skin **Without Skin**, 30 fps. For walk and run, tick **In Place** before downloading (the game
   moves the character itself). Save as `anims/run.fbx` and so on.

Suggested animations (search names on Mixamo): idle "Rifle Idle", walk "Walking With Rifle"
(In Place), run "Rifle Run" (In Place), shoot "Firing Rifle", crouch "Crouch Idle" (rifle),
death "Death From The Front", jump "Jump", hit "Hit Reaction".

Animations must come from the same Mixamo character as `character.fbx`, so their bone names match.

## Import

Open the project once in the Godot editor (`.tools/godot/Godot_v4.7.2-stable_win64.exe`, then
import `godot/project.godot`), or run `godot --headless --path godot --import`. Godot 4 imports
FBX by itself. Then run the game as usual.

## Licence

Mixamo characters and animations can generally be used in your own games. Do not redistribute
the raw files on their own, and check Adobe's current Mixamo terms before publishing. These files
are not in git (`.gitignore`), so each developer downloads their own.
