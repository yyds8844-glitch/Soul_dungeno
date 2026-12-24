"""全域設定、數值表、樓層難度縮放與彈幕／近戰純數學函式。"""

from __future__ import annotations

import math
import random
from typing import Any

# ==============================================================================
# 視窗、畫布與系統常數
# ==============================================================================
TITLE = "Soul Dungeon"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
WINDOW_SIZE = (WINDOW_WIDTH, WINDOW_HEIGHT)

VIRTUAL_WIDTH = 480
VIRTUAL_HEIGHT = 270
VIRTUAL_SIZE = (VIRTUAL_WIDTH, VIRTUAL_HEIGHT)

TILE_SIZE = 16
FPS = 60

# ==============================================================================
# 地牢結構與關卡常數
# ==============================================================================
ROOM_COLS = 21
ROOM_ROWS = 13
BOSS_ROOM_COLS = 25
BOSS_ROOM_ROWS = 15
DOOR_WIDTH_TILES = 3

MAIN_FLOORS = 3
MIN_ROOMS_PER_FLOOR = 4
MAX_ROOMS_PER_FLOOR = 5

CHEST_HEAL_HP = 10
CHEST_BONUS_SHIELD_CAP = 1
INTERACT_RADIUS = 26.0
PORTAL_RADIUS = 16.0

# ==============================================================================
# 玩家常數
# ==============================================================================
PLAYER_SPEED = 112.0
PLAYER_MAX_HP = 25
PLAYER_MAX_SHIELD = 5
PLAYER_SHIELD_REGEN_DELAY = 3.0
PLAYER_SHIELD_REGEN_INTERVAL = 1.0

PLAYER_DASH_DURATION = 0.18
PLAYER_DASH_COOLDOWN = 1.2
PLAYER_DASH_SPEED_MULT = 2.4
PLAYER_HURT_IFRAMES = 0.55

PLAYER_HITBOX_W = 10
PLAYER_HITBOX_H = 10
PLAYER_RADIUS = 5.5

# 戰鬥手感常數
HIT_FLASH_DURATION = 0.09
SLASH_DURATION = 0.12
PARTICLE_MAX_COUNT = 180
SCREEN_SHAKE_DECAY = 24.0
BULLET_MAX_LIFETIME = 5.0

# ==============================================================================
# 配色表（地牢石磚深灰藍系 + 高對比霓虹亮色彈幕／UI）
# ==============================================================================
COLORS: dict[str, tuple[int, int, int]] = {
    # 背景與石磚（深灰藍系）
    "bg": (11, 14, 22),
    "void": (8, 10, 16),
    "floor_dark": (26, 33, 48),
    "floor_mid": (33, 42, 60),
    "floor_light": (42, 53, 74),
    "floor_alt": (30, 38, 55),
    "wall_top": (18, 23, 36),
    "wall_face": (52, 64, 88),
    "wall_face_dark": (39, 49, 69),
    "wall_trim": (78, 96, 128),
    "shadow": (10, 12, 20),
    # 門、寶箱、傳送門
    "door_open": (20, 26, 39),
    "door_locked": (176, 62, 82),
    "door_frame": (95, 114, 148),
    "chest_wood": (146, 86, 46),
    "chest_gold": (244, 202, 74),
    "chest_open": (72, 48, 34),
    "portal_outer": (86, 214, 255),
    "portal_mid": (144, 108, 255),
    "portal_core": (240, 252, 255),
    # 角色與敵人
    "player_body": (232, 240, 255),
    "player_cloak": (72, 164, 242),
    "player_visor": (84, 255, 226),
    "enemy_charger": (255, 118, 66),
    "enemy_shooter": (196, 102, 255),
    "enemy_spreader": (255, 78, 148),
    "boss_armor": (70, 52, 112),
    "boss_core": (255, 62, 98),
    "boss_eye": (255, 236, 94),
    "boss_telegraph": (255, 68, 92),
    "hit_flash": (255, 255, 255),
    # 霓虹亮色彈幕（白芯 + 彩邊）
    "bullet_core": (255, 255, 255),
    "bullet_pistol": (92, 242, 255),
    "bullet_rifle": (255, 232, 78),
    "bullet_shotgun": (255, 148, 56),
    "bullet_enemy_single": (255, 68, 184),
    "bullet_enemy_spread": (255, 92, 76),
    "bullet_boss_ring": (192, 84, 255),
    "bullet_boss_fan": (255, 60, 128),
    "bullet_boss_spiral": (58, 255, 198),
    # 揮砍、吸血、粒子
    "slash_core": (255, 244, 250),
    "slash_edge": (255, 58, 112),
    "parry_spark": (126, 255, 250),
    "vampire_heal": (92, 255, 146),
    "dash_trail": (106, 206, 255),
    # HUD 與 UI
    "text": (238, 244, 255),
    "text_dim": (150, 166, 196),
    "text_gold": (255, 214, 88),
    "hp_fill": (244, 72, 96),
    "hp_bg": (58, 24, 34),
    "shield_fill": (74, 196, 255),
    "shield_bg": (22, 46, 68),
    "reload_fill": (255, 224, 92),
    "reload_bg": (44, 48, 66),
    "boss_hp_fill": (228, 48, 108),
    "boss_hp_p2": (255, 112, 56),
    "panel_bg": (18, 24, 38),
    "panel_border": (98, 124, 168),
    "panel_selected": (88, 228, 255),
    # 迷你小地圖
    "minimap_bg": (12, 16, 26),
    "minimap_unvisited": (46, 56, 78),
    "minimap_visited": (102, 126, 164),
    "minimap_current": (84, 255, 226),
    "minimap_chest": (255, 210, 74),
    "minimap_boss": (255, 68, 96),
    "minimap_line": (82, 98, 128),
}

# ==============================================================================
# 武器定義表（初始全持有，1-4 或滾輪切換）
# ==============================================================================
WEAPON_ORDER: tuple[str, ...] = ("pistol", "rifle", "shotgun", "vampire_blade")

WEAPONS: dict[str, dict[str, Any]] = {
    "pistol": {
        "id": "pistol",
        "name": "初始手槍",
        "key": 1,
        "damage": 4,
        "cooldown": 0.25,
        "mag_size": 8,
        "reload_time": 0.7,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "bullet_count": 1,
        "spread_deg": 0.0,
        "bullet_speed": 290.0,
        "bullet_radius": 3.0,
        "bullet_color": COLORS["bullet_pistol"],
        "core_color": COLORS["bullet_core"],
        "shoot_sfx": "shoot_pistol",
        "melee_radius": 0.0,
        "half_arc_deg": 0.0,
        "slash_duration": 0.0,
        "heal_chance": 0.0,
        "heal_amount": 0,
    },
    "rifle": {
        "id": "rifle",
        "name": "連發步槍",
        "key": 2,
        "damage": 3,
        "cooldown": 0.11,
        "mag_size": 24,
        "reload_time": 1.3,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "bullet_count": 1,
        "spread_deg": 8.0,  # 總散佈角 8°（±4°）
        "bullet_speed": 320.0,
        "bullet_radius": 2.6,
        "bullet_color": COLORS["bullet_rifle"],
        "core_color": COLORS["bullet_core"],
        "shoot_sfx": "shoot_rifle",
        "melee_radius": 0.0,
        "half_arc_deg": 0.0,
        "slash_duration": 0.0,
        "heal_chance": 0.0,
        "heal_amount": 0,
    },
    "shotgun": {
        "id": "shotgun",
        "name": "散彈槍",
        "key": 3,
        "damage": 3,
        "cooldown": 0.65,
        "mag_size": 6,
        "reload_time": 1.8,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "bullet_count": 5,
        "spread_deg": 36.0,  # 5 連扇形總角 36°
        "bullet_speed": 260.0,
        "bullet_radius": 2.8,
        "bullet_color": COLORS["bullet_shotgun"],
        "core_color": COLORS["bullet_core"],
        "shoot_sfx": "shoot_shotgun",
        "melee_radius": 0.0,
        "half_arc_deg": 0.0,
        "slash_duration": 0.0,
        "heal_chance": 0.0,
        "heal_amount": 0,
    },
    "vampire_blade": {
        "id": "vampire_blade",
        "name": "吸血鬼刀",
        "key": 4,
        "damage": 7,
        "cooldown": 0.35,
        "mag_size": 0,
        "reload_time": 0.0,
        "is_melee": True,
        "can_parry": True,
        "infinite_mag": True,
        "bullet_count": 0,
        "spread_deg": 0.0,
        "bullet_speed": 0.0,
        "bullet_radius": 0.0,
        "bullet_color": COLORS["slash_edge"],
        "core_color": COLORS["slash_core"],
        "shoot_sfx": "slash",
        "melee_radius": 28.0,
        "half_arc_deg": 70.0,
        "slash_duration": SLASH_DURATION,
        # 吸血鬼刀專屬欄位：每次揮砍命中敵人有 50% 機率回復 5 HP（單次揮砍最多觸發一次）
        "heal_chance": 0.5,
        "heal_amount": 5,
    },
}

# ==============================================================================
# 敵人與 Boss 數值表
# ==============================================================================
ENEMIES: dict[str, dict[str, Any]] = {
    "charger": {
        "id": "charger",
        "name": "近戰衝鋒怪",
        "hp": 14,
        "speed": 56.0,
        "charge_speed": 134.0,
        "charge_trigger_dist": 76.0,
        "charge_windup": 0.25,
        "charge_duration": 0.42,
        "charge_cooldown": 1.6,
        "contact_damage": 3,
        "bullet_damage": 0,
        "bullet_speed": 0.0,
        "bullet_radius": 0.0,
        "pellet_count": 0,
        "spread_deg": 0.0,
        "attack_cooldown": 0.0,
        "preferred_dist": 0.0,
        "hitbox_size": 12,
        "radius": 6.0,
        "color": COLORS["enemy_charger"],
        "bullet_color": COLORS["enemy_charger"],
    },
    "shooter": {
        "id": "shooter",
        "name": "單發射手",
        "hp": 12,
        "speed": 42.0,
        "contact_damage": 2,
        "bullet_damage": 3,
        "bullet_speed": 135.0,
        "bullet_radius": 3.4,
        "pellet_count": 1,
        "spread_deg": 0.0,
        "attack_cooldown": 1.55,
        "preferred_dist": 108.0,
        "hitbox_size": 12,
        "radius": 6.0,
        "color": COLORS["enemy_shooter"],
        "bullet_color": COLORS["bullet_enemy_single"],
    },
    "spreader": {
        "id": "spreader",
        "name": "散射怪",
        "hp": 16,
        "speed": 34.0,
        "contact_damage": 2,
        "bullet_damage": 3,
        "bullet_speed": 118.0,
        "bullet_radius": 3.4,
        "pellet_count": 3,
        "spread_deg": 34.0,
        "attack_cooldown": 1.95,
        "preferred_dist": 96.0,
        "hitbox_size": 13,
        "radius": 6.5,
        "color": COLORS["enemy_spreader"],
        "bullet_color": COLORS["bullet_enemy_spread"],
    },
}

BOSS_CFG: dict[str, Any] = {
    "id": "boss_warden",
    "name": "深淵守衛",
    "hp": 140,
    "speed": 38.0,
    "hitbox_size": 26,
    "sprite_size": 32,
    "radius": 13.0,
    "contact_damage": 4,
    "bullet_damage": 3,
    "bullet_radius": 4.0,
    "phase2_hp_ratio": 0.5,
    "phase2_attack_rate_mult": 1.3,  # P2 攻速 +30%
    "attack_cooldown_p1": 1.65,
    "attack_cooldown_p2": 1.25,
    # P1 招式
    "ring_count": 8,
    "ring_speed": 105.0,
    "fan_count": 5,
    "fan_angle_deg": 60.0,
    "fan_speed": 130.0,
    # P2 新增招式
    "spiral_count": 4,
    "spiral_speed": 102.0,
    "spiral_spin_rate": 0.18,
    "spiral_burst_steps": 6,
    "spiral_step_interval": 0.18,
    "dash_telegraph_time": 0.65,
    "dash_speed": 218.0,
    "dash_duration": 0.45,
    "dash_damage": 5,
}

# ==============================================================================
# 天賦卡池（每層擊敗 Boss 後隨機抽 3 張，可重複疊加）
# ==============================================================================
PERKS: list[dict[str, Any]] = [
    {
        "id": "max_hp_up",
        "name": "生命強化",
        "desc": "血上限 +5 並立即回復 5 HP",
        "color": COLORS["hp_fill"],
        "effect": {"max_hp_bonus": 5, "heal_amount": 5},
    },
    {
        "id": "fire_rate_up",
        "name": "疾風扳機",
        "desc": "所有武器攻速 +15%",
        "color": COLORS["bullet_rifle"],
        "effect": {"fire_rate_mult": 1.15},
    },
    {
        "id": "reload_speed_up",
        "name": "快速裝填",
        "desc": "換彈時間縮短 25%",
        "color": COLORS["reload_fill"],
        "effect": {"reload_time_mult": 0.75},
    },
    {
        "id": "dash_cd_down",
        "name": "暗影步",
        "desc": "衝刺冷卻縮短 25%",
        "color": COLORS["dash_trail"],
        "effect": {"dash_cd_mult": 0.75},
    },
    {
        "id": "extra_projectile",
        "name": "多重彈頭",
        "desc": "遠程額外子彈 +1（近戰半徑 +20%）",
        "color": COLORS["bullet_shotgun"],
        "effect": {"extra_bullets": 1, "melee_radius_mult": 1.2},
    },
    {
        "id": "shield_overload",
        "name": "護盾超載",
        "desc": "護盾上限 +2 並立即補滿",
        "color": COLORS["shield_fill"],
        "effect": {"max_shield_bonus": 2, "refill_shield": True},
    },
]

# ==============================================================================
# 樓層難度縮放
# ==============================================================================
def get_floor_scale(floor: int) -> dict[str, Any]:
    """依樓層計算敵人／Boss 血量、數量與速度縮放參數（1 起算）。"""
    safe_floor = max(1, int(floor))
    hp_mult = 1.0 + 0.18 * (safe_floor - 1)
    extra_enemies = min(4, (safe_floor - 1) // 2)
    speed_mult = min(1.35, 1.0 + 0.03 * (safe_floor - 1))
    bullet_speed_mult = min(1.40, 1.0 + 0.04 * (safe_floor - 1))
    return {
        "floor": safe_floor,
        "hp_mult": hp_mult,
        "boss_hp_mult": hp_mult,
        "extra_enemies": extra_enemies,
        "min_enemies": 3 + extra_enemies,
        "max_enemies": 5 + extra_enemies,
        "speed_mult": speed_mult,
        "bullet_speed_mult": bullet_speed_mult,
        "is_endless": safe_floor > MAIN_FLOORS,
    }


# ==============================================================================
# 彈幕軌跡與近戰判定（純數學函式）
# ==============================================================================
def _safe_angle(dx: float, dy: float) -> float:
    """將向量轉為弧度角；零向量預設朝右（0 rad）。"""
    if dx == 0.0 and dy == 0.0:
        return 0.0
    return math.atan2(dy, dx)


def pattern_aimed(
    dx: float,
    dy: float,
    speed: float,
    spread_deg: float = 0.0,
) -> list[tuple[float, float]]:
    """產生單發瞄準彈速度向量；spread_deg 為總隨機散佈角（±spread_deg/2）。"""
    base_angle = _safe_angle(dx, dy)
    if spread_deg > 0.0:
        half_rad = math.radians(spread_deg * 0.5)
        base_angle += random.uniform(-half_rad, half_rad)
    return [(math.cos(base_angle) * speed, math.sin(base_angle) * speed)]


def pattern_fan(
    dx: float,
    dy: float,
    speed: float,
    count: int,
    total_angle_deg: float,
) -> list[tuple[float, float]]:
    """產生以 (dx, dy) 為中心的扇形彈速度向量列表。"""
    if count <= 0:
        return []
    if count == 1:
        return pattern_aimed(dx, dy, speed, 0.0)

    base_angle = _safe_angle(dx, dy)
    total_rad = math.radians(total_angle_deg)
    start_angle = base_angle - total_rad * 0.5
    step = total_rad / (count - 1)

    vectors: list[tuple[float, float]] = []
    for i in range(count):
        angle = start_angle + i * step
        vectors.append((math.cos(angle) * speed, math.sin(angle) * speed))
    return vectors


def pattern_ring(
    speed: float,
    count: int,
    phase_rad: float = 0.0,
) -> list[tuple[float, float]]:
    """產生 360° 均勻分佈的環形彈速度向量列表。"""
    if count <= 0:
        return []

    step = math.tau / count
    vectors: list[tuple[float, float]] = []
    for i in range(count):
        angle = phase_rad + i * step
        vectors.append((math.cos(angle) * speed, math.sin(angle) * speed))
    return vectors


def pattern_spiral(
    speed: float,
    count: int,
    tick: float,
    spin_rate: float = 0.18,
) -> list[tuple[float, float]]:
    """產生隨 tick 持續旋轉的螺旋彈幕速度向量列表。"""
    phase_rad = tick * spin_rate
    return pattern_ring(speed=speed, count=count, phase_rad=phase_rad)


def check_melee_arc(
    px: float,
    py: float,
    aim_angle: float,
    tx: float,
    ty: float,
    radius: float,
    half_arc_deg: float = 70.0,
) -> bool:
    """判斷目標 (tx, ty) 是否落在以 (px, py) 為圓心、aim_angle（弧度）為中心的近戰扇形內。"""
    if radius < 0.0 or half_arc_deg <= 0.0:
        return False

    dx = tx - px
    dy = ty - py
    dist_sq = dx * dx + dy * dy
    if dist_sq > radius * radius:
        return False
    if dist_sq <= 1e-8:
        return True
    if half_arc_deg >= 180.0:
        return True

    target_angle = math.atan2(dy, dx)
    diff = (target_angle - aim_angle + math.pi) % math.tau - math.pi
    return abs(diff) <= math.radians(half_arc_deg)


if __name__ == "__main__":
    print(f"{TITLE}: window={WINDOW_SIZE}, virtual={VIRTUAL_SIZE}, fps={FPS}")
    print(f"Weapons ({len(WEAPON_ORDER)}): {WEAPON_ORDER}")
    print(f"Enemies ({len(ENEMIES)}): {tuple(ENEMIES.keys())}")
    print(f"Perks ({len(PERKS)}): {[p['id'] for p in PERKS]}")
    print("Floor 1 scale:", get_floor_scale(1))
    print("Floor 5 scale:", get_floor_scale(5))
    assert len(pattern_aimed(1, 0, 100)) == 1
    assert len(pattern_fan(1, 0, 100, 5, 36)) == 5
    assert len(pattern_ring(100, 8)) == 8
    assert len(pattern_spiral(100, 4, 3)) == 4
    assert check_melee_arc(0, 0, 0.0, 20, 5, 28, 70) is True
    assert check_melee_arc(0, 0, 0.0, -20, 0, 28, 70) is False
    print("config.py self-check OK")