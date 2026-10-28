# Bot Psychology and Reinforcement Learning

## 1. Bot Perception
Bots use a multi-modal perception system to sense the environment:
- **FOV (Field of View)**: 120-degree frontal cone. Raycasting determines if targets are within sight.
- **Occlusion**: 3D geometric line-of-sight checks against walls ($Z=4.5$) and logs ($Z=1.5$).
- **Hearing**: Audio-spatial system detects gunfire and footsteps up to 25.0 meters away, with dampening applied when occluded.

## 2. RL System
- **State Space**: 30D vector representing health, ammo, distance to target, cover availability, and recent hit markers.
- **Action Space**: Move, Shoot, Reload, Take Cover, Jump.
- **Reward Function**: 
  - +1.0 for dealing damage
  - -1.0 for taking damage
  - +0.5 for acquiring health packs
  - -0.2 for unnecessary reloading
- **Algorithm**: Q-Learning with $\epsilon$-greedy exploration. Q-table values are dynamically updated during gameplay.

## 3. IRL System (Inverse Reinforcement Learning)
Uses the MaxEnt (Maximum Entropy) algorithm to approximate reward functions from recorded expert player telemetry. This ensures human-like behavior patterns in bot decision-making.

## 4. Bot Personality Profiles
- **Scout**: High mobility, prefers flanking routes, disengages when health < 50%.
- **Tank**: Directly engages, utilizes heavy weaponry, high aggression, low retreat probability.
- **Sniper**: Maintains maximum distance, seeks high ground (e.g., top of logs), high accuracy, low mobility.
- **Medic**: Prioritizes health pack control and proximity to teammates (if applicable).
- **Flanker**: Opportunistic, strikes from the rear/sides, heavily utilizes cover.

## 5. Morale System
Bots maintain a localized morale score `[0, 100]`.
- **Triggers**: Drops significantly upon taking burst damage or teammates dying.
- **Effects**: Low morale triggers retreat or erratic movement (Panic Mode). High morale induces pushing and aggressive tactics.
