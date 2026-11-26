# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b80851b39dd5672a7bae

WIDTH, HEIGHT = 1280, 720
FPS = 60
TILE_SIZE = 40
GRID_COLS = 128
GRID_ROWS = 72

WORLD_WIDTH  = 800.0   # 10x arena width
WORLD_DEPTH  = 600.0   # 10x arena depth
WALL_HEIGHT  = 4.5     # 3D wall height along Z axis
LOG_HEIGHT   = 1.5     # 3D log/obstacle cover height
LOG_RADIUS   = 0.6     # 3D log radius

FOG_DENSITY = 0.05
FOG_COLOR = (0.03, 0.03, 0.07, 1.0)
FOG_START = 80.0
FOG_END = 400.0
RESOURCE_SPAWN_TIMER = 20.0
LAN_PORT = 5555
DISCOVERY_PORT = 5556

GRAVITY      = -28.0   # Z-axis gravitational acceleration
JUMP_FORCE   = 11.0    # Vertical jump velocity impulse

FOV                  = 70.0
NEAR_PLANE           = 0.1
FAR_PLANE            = 1200.0
CAMERA_MODE          = "FPS"    # "FPS" (First-Person) or "TPS" (Third-Person)
CAMERA_OFFSET_DIST   = 5.5      # Distance behind player in TPS
CAMERA_OFFSET_HEIGHT = 2.2      # Height above player in TPS
MOUSE_SENSITIVITY    = 0.15     # Mouse look sensitivity (degrees per pixel)

BG_COLOR       = (8, 8, 18)
GRID_COLOR     = (18, 18, 32)
NEON_CYAN      = (0, 255, 255)
NEON_PINK      = (255, 20, 147)
NEON_GREEN     = (57, 255, 20)
NEON_ORANGE    = (255, 165, 0)
NEON_PURPLE    = (180, 0, 255)
NEON_RED       = (255, 50, 50)
NEON_YELLOW    = (255, 255, 0)
WHITE          = (255, 255, 255)
DARK_GRAY      = (30, 30, 45)
WALL_COLOR     = (40, 40, 70)
WALL_GLOW      = (60, 60, 120)
LOG_COLOR      = (120, 70, 30)
LOG_GLOW       = (180, 110, 50)
HEALTH_GREEN   = (0, 220, 80)
HEALTH_RED     = (220, 40, 40)

PLAYER_SPEED       = 12.0      # 3D units/sec
PLAYER_HEALTH      = 100
PLAYER_FIRE_RATE   = 0.15      # seconds between shots
PLAYER_BULLET_SPEED = 38.0     # 3D units/sec
PLAYER_BULLET_DMG  = 20
PLAYER_AMMO_MAX    = 60
PLAYER_DASH_SPEED  = 26.0
PLAYER_DASH_DUR    = 0.15

BOT_SPEED          = 7.5
BOT_HEALTH         = 80
BOT_FIRE_RATE      = 0.8
BOT_BULLET_SPEED   = 24.0
BOT_BULLET_DMG     = 8
BOT_SIGHT_RANGE    = 90.0      # Limited bot perception range
BOT_MEMORY_TIME    = 4.0       # Seconds bot remembers last seen player position
BOT_EXPLORE_TIME   = 5.0       # Seconds between exploration goals
BOT_MIN_SPAWN_DIST = 180.0     # Bots begin far from the player
BOT_AMMO_MAX       = 20

STRATEGIES = {
    "AGGRESSIVE":   [0.9, 0.7, 0.3, 0.1, 0.2, 8.0],
    "DEFENSIVE":    [0.3, 0.8, 0.7, 0.6, 0.1, 18.0],
    "AMBUSH":       [0.5, 0.9, 0.2, 0.3, 0.8, 14.0],
    "HUNTER":       [0.7, 0.85, 0.5, 0.2, 0.6, 11.0],
    "EVASIVE":      [0.4, 0.6, 0.9, 0.7, 0.3, 16.0],
    "COUNTER":      [0.6, 0.8, 0.6, 0.4, 0.5, 12.0],
}

OBJECTIVE_TYPES = ["ELIMINATE", "SURVIVE"]

EVENT_COOLDOWN = 15  # seconds between environmental events
