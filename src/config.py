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

# M4.5：波次、木箱、備彈、Boss 掩體與專屬武器常數
COMBAT_ROOM_WAVES = 2
CRATE_HP = 1
CRATE_HITBOX_SIZE = 14
CRATE_AMMO_DROP_CHANCE = 0.35
ENEMY_AMMO_DROP_CHANCE = 0.22
CRATE_COUNT_COMBAT_MIN = 3
CRATE_COUNT_COMBAT_MAX = 5
CRATE_COUNT_PASSAGE_MIN = 1
CRATE_COUNT_PASSAGE_MAX = 2
AMMO_DROP_FLOOR_SCALE = 0.15
AMMO_PICKUP_PULL_RADIUS = 48.0

BOSS_PILLAR_COUNT_CHOICES: tuple[int, ...] = (2, 4)
BOSS_EXCLUSIVE_DROP_CHANCE = 0.05
BOSS_EXCLUSIVE_WEAPON_IDS: tuple[str, ...] = (
    "soul_reaper",
    "void_pulse",
    "fams_wine",
    "analects_of_confucius",
)
WEAPON_DROP_MIN_PORTAL_DIST = TILE_SIZE * 2.5
WEAPON_PICKUP_RADIUS = 24.0

# M6：金幣掉落、吸附與商店常數
COIN_ENEMY_DROP_CHANCE = 0.85
COIN_ENEMY_DROP_MIN = 1
COIN_ENEMY_DROP_MAX = 2
COIN_CHEST_DROP_MIN = 8
COIN_CHEST_DROP_MAX = 12
COIN_CHEST_ORB_COUNT = 5
COIN_BOSS_DROP_MIN = 25
COIN_BOSS_DROP_MAX = 40
COIN_BOSS_ORB_MIN = 12
COIN_BOSS_ORB_MAX = 18
COIN_PICKUP_PULL_RADIUS = 64.0
COIN_PICKUP_PULL_SPEED = 165.0

SHOP_INTERACT_RADIUS = 24.0
SHOP_ITEM_SPACING = 66.0
SHOP_MEDKIT_COST = 25
SHOP_MEDKIT_HEAL_HP = 10
SHOP_SHIELD_COST = 40
SHOP_SHIELD_CAP_BONUS = 2
SHOP_LEGENDARY_CHANCE = 0.10

SHOP_WEAPON_POOL: tuple[dict[str, Any], ...] = (
    {
        "id": "shop_rifle",
        "name": "連發步槍",
        "desc": "穩健連發武器",
        "price": 60,
        "sprite": "weapon_rifle",
        "effect": {"weapon_id": "rifle"},
    },
    {
        "id": "shop_shotgun",
        "name": "散彈槍",
        "desc": "扇形穿透緩速",
        "price": 80,
        "sprite": "weapon_shotgun",
        "effect": {"weapon_id": "shotgun"},
    },
    {
        "id": "shop_vampire_blade",
        "name": "吸血鬼刀",
        "desc": "近戰反彈吸血",
        "price": 110,
        "sprite": "weapon_vampire_blade",
        "effect": {"weapon_id": "vampire_blade"},
    },
)

SHOP_LEGENDARY_POOL: tuple[dict[str, Any], ...] = (
    {
        "id": "special_soul_reaper",
        "name": "靈魂收割者",
        "desc": "傳說鐮刀",
        "price": 300,
        "sprite": "weapon_soul_reaper",
        "effect": {"weapon_id": "soul_reaper"},
    },
    {
        "id": "special_void_pulse",
        "name": "虛空脈衝砲",
        "desc": "傳說脈衝砲",
        "price": 300,
        "sprite": "weapon_void_pulse",
        "effect": {"weapon_id": "void_pulse"},
    },
    {
        "id": "special_fams_wine",
        "name": "法姆的酒",
        "desc": "傳說輪盤酒杯",
        "price": 300,
        "sprite": "weapon_fams_wine",
        "effect": {"weapon_id": "fams_wine"},
    },
    {
        "id": "special_analects",
        "name": "孔子的論語",
        "desc": "傳說五常書卷",
        "price": 300,
        "sprite": "weapon_analects_of_confucius",
        "effect": {"weapon_id": "analects_of_confucius"},
    },
)

SHOP_SPECIAL_POOL: tuple[dict[str, Any], ...] = (
    {
        "id": "special_damage",
        "name": "傷害強化",
        "desc": "全傷害 +15%",
        "price": 70,
        "sprite": "pickup_coin",
        "effect": {"damage_mult": 1.15},
    },
    {
        "id": "special_fire_rate",
        "name": "疾射改裝",
        "desc": "射速 +14%",
        "price": 70,
        "sprite": "pickup_coin",
        "effect": {"fire_rate_mult": 1.14},
    },
    {
        "id": "special_ammo_full",
        "name": "全彈補給",
        "desc": "彈匣備彈補滿",
        "price": 45,
        "sprite": "pickup_ammo",
        "effect": {"refill_all_ammo": True},
    },
)

# ==============================================================================
# 玩家常數
# ==============================================================================
PLAYER_SPEED = 112.0
PLAYER_MAX_HP = 25
PLAYER_MIN_MAX_HP = 5
PLAYER_MAX_SHIELD = 5
PLAYER_SHIELD_REGEN_DELAY = 3.0
PLAYER_SHIELD_REGEN_INTERVAL = 1.0
WEAPON_MIN_MAG_SIZE = 3
WEAPON_SWITCH_DELAY = 0.12
WHEEL_SWITCH_DEBOUNCE = 0.06
FLOOR_DAMAGE_GROWTH_MULT = 1.06

# M4.5：天賦總上限與風險池機率
PERK_TOTAL_CAP = 18
PERK_MAX_LEVEL = 4
PERK_COST_POOL_CHANCE = 0.25

# M7：可選角色數值表（共用 Player 類別 + Q 主動技能）
CHARACTER_ORDER: tuple[str, ...] = ("knight", "ranger", "vampire", "gunmu")

CHARACTERS: dict[str, dict[str, Any]] = {
    "knight": {
        "id": "knight",
        "name": "騎士",
        "max_hp": 25,
        "max_shield": 5,
        "unlock_cost": 0,
        "skill_id": "dual_fire",
        "skill_name": "雙持火力",
        "skill_desc": "3 秒內射速 +45%",
        "skill_cooldown": 14.0,
        "skill_duration": 3.0,
        "fire_rate_boost_mult": 1.45,
        "accent_color": (84, 255, 226),
        "tint_color": (255, 255, 255),
    },
    "ranger": {
        "id": "ranger",
        "name": "遊俠",
        "max_hp": 20,
        "max_shield": 5,
        "unlock_cost": 50,
        "skill_id": "shadow_dash",
        "skill_name": "疾影突進",
        "skill_desc": "長距無敵衝刺並重置翻滾",
        "skill_cooldown": 5.0,
        "skill_duration": 0.28,
        "dash_speed_mult": 3.0,
        "accent_color": (96, 236, 132),
        "tint_color": (152, 255, 174),
    },
    "vampire": {
        "id": "vampire",
        "name": "吸血鬼",
        "max_hp": 22,
        "max_shield": 4,
        "unlock_cost": 80,
        "skill_id": "blood_bats",
        "skill_name": "血之蝙蝠",
        "skill_desc": "3 隻追蹤飛彈，命中回 2 HP",
        "skill_cooldown": 8.0,
        "skill_duration": 0.0,
        "bat_count": 3,
        "bat_damage": 6,
        "bat_heal": 2,
        "bat_speed": 185.0,
        "bat_turn_rate": 7.5,
        "bat_radius": 3.5,
        "bat_lifetime": 3.2,
        "accent_color": (255, 76, 128),
        "tint_color": (255, 146, 186),
    },
    "gunmu": {
        "id": "gunmu",
        "name": "棍母",
        "max_hp": 18,
        "max_shield": 6,
        "unlock_cost": 100,
        "skill_id": "void_log",
        "skill_name": "滾木·不可觀測",
        "skill_desc": "不存在1.2s+滾木反彈",
        "skill_cooldown": 10.0,
        "skill_duration": 2.2,
        "stealth_duration": 1.2,
        "ambush_damage_mult": 1.60,
        "log_damage": 8,
        "log_stun": 0.5,
        "log_length": 24,
        "log_speed": 210.0,
        "log_bounces": 1,
        "log_knockback": 140.0,
        "ghost_still_delay": 1.0,
        "ghost_dash_grace": 0.4,
        "ghost_miss_chance": 0.15,
        "extra_invuln": 0.3,
        "reward_log_chance": 0.18,
        "reward_log_delay": 0.8,
        "reward_log_coins": 8,
        "accent_color": (182, 198, 214),
        "tint_color": (182, 198, 214),
    },
}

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
    "bullet_void_pulse": (174, 88, 255),
    # 揮砍、吸血、粒子、木箱、專屬掉落
    "slash_core": (255, 244, 250),
    "slash_edge": (255, 58, 112),
    "parry_spark": (126, 255, 250),
    "vampire_heal": (92, 255, 146),
    "dash_trail": (106, 206, 255),
    "crate_wood": (168, 102, 54),
    "ammo_fill": (96, 224, 128),
    "weapon_drop_glow": (188, 112, 255),
    # HUD 與 UI
    "text": (238, 244, 255),
    "text_dim": (150, 166, 196),
    "text_gold": (255, 214, 88),
    "perk_cost_border": (214, 56, 152),
    "perk_cost_text": (255, 118, 158),
    "perk_5star": (255, 224, 92),
    "hp_fill": (244, 72, 96),
    "hp_bg": (58, 24, 34),
    "shield_fill": (74, 196, 255),
    "shield_bg": (22, 46, 68),
    "reload_fill": (255, 224, 92),
    "reload_bg": (44, 48, 66),
    "boss_hp_fill": (228, 48, 108),
    "boss_hp_p2": (255, 112, 56),
    "boss_shield": (235, 245, 255),
    "slow_frost": (92, 214, 255),
    # M8.5 三大 Boss 專屬技能色盤
    "abyss_chain": (182, 92, 255),
    "abyss_chain_core": (244, 224, 255),
    "abyss_rift": (255, 68, 128),
    "abyss_sigil": (162, 76, 255),
    "frost_beam": (122, 236, 255),
    "frost_beam_core": (242, 255, 255),
    "frost_ice_thin": (146, 226, 255),
    "magma_fissure": (255, 112, 42),
    "magma_ring": (255, 168, 62),
    "magma_overheat": (255, 232, 118),
    # M9 雙傳說武器色盤（法姆的酒 / 孔子的論語）
    "pukey_pink": (255, 108, 186),
    "black_shot": (42, 26, 36),
    "wine_gold": (255, 206, 98),
    "wine_water": (118, 224, 255),
    "wine_hell": (255, 102, 46),
    "drunk_bar": (224, 96, 255),
    "confucius_ren": (255, 212, 94),
    "confucius_yi": (244, 78, 86),
    "confucius_li": (74, 232, 186),
    "confucius_zhi": (92, 178, 255),
    "confucius_xin": (255, 166, 62),
    "bamboo_slip": (222, 198, 128),
    "bamboo_edge": (132, 102, 54),
    "panel_bg": (18, 24, 38),
    "panel_border": (98, 124, 168),
    "panel_selected": (88, 228, 255),
    # 迷你小地圖
    "minimap_bg": (12, 16, 26),
    "minimap_unvisited": (46, 56, 78),
    "minimap_visited": (102, 126, 164),
    "minimap_current": (84, 255, 226),
    "minimap_chest": (255, 210, 74),
    "minimap_shop": (255, 214, 72),
    "minimap_boss": (255, 68, 96),
    "minimap_line": (82, 98, 128),
}

# ==============================================================================
# 武器定義表（初始僅持有手槍，最多 4 格，1-4 或滾輪切換）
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
        "max_reserve": 0,
        "ammo_drop_min": 0,
        "ammo_drop_max": 0,
        "ammo_drop_cap": 0,
        "reload_time": 0.7,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "infinite_reserve": True,
        "exclusive": False,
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
        "max_reserve": 240,
        "ammo_drop_min": 16,
        "ammo_drop_max": 20,
        "ammo_drop_cap": 32,
        "reload_time": 1.3,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "infinite_reserve": False,
        "exclusive": False,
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
        "max_reserve": 48,
        "ammo_drop_min": 4,
        "ammo_drop_max": 6,
        "ammo_drop_cap": 10,
        "reload_time": 1.8,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "infinite_reserve": False,
        "exclusive": False,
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
        "pierce": 1,           # 額外穿透 1 隻敵人（共可命中 2 隻；0 代表不穿透）
        "slow_ratio": 0.55,    # 命中後目標移速變為 55%（緩速 45%）
        "slow_duration": 1.6,  # 緩速持續 1.6 秒（0.0 代表不緩速）
    },
    "vampire_blade": {
        "id": "vampire_blade",
        "name": "吸血鬼刀",
        "key": 4,
        "damage": 7,
        "cooldown": 0.35,
        "mag_size": 0,
        "max_reserve": 0,
        "ammo_drop_min": 0,
        "ammo_drop_max": 0,
        "ammo_drop_cap": 0,
        "reload_time": 0.0,
        "is_melee": True,
        "can_parry": True,
        "infinite_mag": True,
        "infinite_reserve": True,
        "exclusive": False,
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
        # M4.5 微調：約 25% 機率回復 3 HP（單次揮砍最多觸發一次）
        "heal_chance": 0.25,
        "heal_amount": 3,
    },
    # M4.5 Boss 5% 機率掉落專屬武器
    "soul_reaper": {
        "id": "soul_reaper",
        "name": "靈魂收割者",
        "key": 0,
        "damage": 13,
        "cooldown": 0.32,
        "mag_size": 0,
        "max_reserve": 0,
        "ammo_drop_min": 0,
        "ammo_drop_max": 0,
        "ammo_drop_cap": 0,
        "reload_time": 0.0,
        "is_melee": True,
        "can_parry": True,
        "infinite_mag": True,
        "infinite_reserve": True,
        "exclusive": True,
        "bullet_count": 0,
        "spread_deg": 0.0,
        "bullet_speed": 0.0,
        "bullet_radius": 0.0,
        "bullet_color": COLORS["weapon_drop_glow"],
        "core_color": COLORS["slash_core"],
        "shoot_sfx": "slash",
        "melee_radius": 38.0,
        "half_arc_deg": 85.0,
        "slash_duration": 0.14,
        "heal_chance": 0.35,
        "heal_amount": 3,
    },
    "void_pulse": {
        "id": "void_pulse",
        "name": "虛空脈衝砲",
        "key": 0,
        "damage": 6,
        "cooldown": 0.14,
        "mag_size": 18,
        "max_reserve": 180,
        "ammo_drop_min": 18,
        "ammo_drop_max": 24,
        "ammo_drop_cap": 36,
        "reload_time": 1.1,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "infinite_reserve": False,
        "exclusive": True,
        "bullet_count": 2,
        "spread_deg": 6.0,
        "bullet_speed": 350.0,
        "bullet_radius": 3.2,
        "bullet_color": COLORS["bullet_void_pulse"],
        "core_color": COLORS["bullet_core"],
        "shoot_sfx": "shoot_rifle",
        "melee_radius": 0.0,
        "half_arc_deg": 0.0,
        "slash_duration": 0.0,
        "heal_chance": 0.0,
        "heal_amount": 0,
    },
    # M9 雙傳說武器：《法姆的酒》、《孔子的論語》
    "fams_wine": {
        "id": "fams_wine",
        "name": "法姆的酒",
        "key": 0,
        "damage": 9,
        "cooldown": 0.36,
        "mag_size": 6,
        "max_reserve": 60,
        "ammo_drop_min": 6,
        "ammo_drop_max": 12,
        "ammo_drop_cap": 18,
        "reload_time": 1.1,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "infinite_reserve": False,
        "exclusive": True,
        "bullet_count": 1,
        "spread_deg": 1.5,
        "bullet_speed": 300.0,
        "bullet_radius": 4.0,
        "bullet_color": COLORS["pukey_pink"],
        "core_color": COLORS["wine_gold"],
        "shoot_sfx": "wine_clink",
        "melee_radius": 0.0,
        "half_arc_deg": 0.0,
        "slash_duration": 0.0,
        "heal_chance": 0.0,
        "heal_amount": 0,
    },
    "analects_of_confucius": {
        "id": "analects_of_confucius",
        "name": "孔子的論語",
        "key": 0,
        "damage": 8,
        "cooldown": 0.26,
        "mag_size": 10,
        "max_reserve": 120,
        "ammo_drop_min": 10,
        "ammo_drop_max": 18,
        "ammo_drop_cap": 30,
        "reload_time": 1.0,
        "is_melee": False,
        "can_parry": False,
        "infinite_mag": False,
        "infinite_reserve": False,
        "exclusive": True,
        "bullet_count": 1,
        "spread_deg": 0.5,
        "bullet_speed": 290.0,
        "bullet_radius": 5.0,
        "bullet_color": COLORS["confucius_ren"],
        "core_color": COLORS["text_gold"],
        "shoot_sfx": "guqin_pluck",
        "melee_radius": 0.0,
        "half_arc_deg": 0.0,
        "slash_duration": 0.0,
        "heal_chance": 0.0,
        "heal_amount": 0,
    },
}

# M9：法姆的酒＆孔子的論語細部常數
WINE_CUP_TYPES: tuple[str, ...] = ("water", "hell", "pukey")
WINE_CUP_LABELS: dict[str, str] = {
    "water": "水",
    "hell": "地獄酒",
    "pukey": "粉紅特調",
}
WINE_TRICK_CARDS: tuple[str, ...] = (
    "heaven_hell",
    "devil_blessing",
    "breakthrough",
    "reset_shot",
)
WINE_WATER_DAMAGE = 4
WINE_HELL_DAMAGE = 14
WINE_PUKEY_DAMAGE = 9
WINE_WATER_RADIUS = 18.0
WINE_WATER_DURATION = 4.0
WINE_HELL_RADIUS = 26.0
WINE_HELL_DURATION = 2.8
WINE_HELL_TICK_INTERVAL = 0.35
WINE_HELL_TICK_DAMAGE = 4
WINE_HELL_DRUNK_HIT = 16
WINE_HELL_DRUNK_TICK = 6
WINE_PUKEY_DRUNK_HIT = 12
WINE_ENEMY_DRUNK_THRESHOLD = 30
WINE_BOSS_DRUNK_THRESHOLD = 45
WINE_DRUNK_DISPLAY_CAP = 99
WINE_STUN_DURATION = 1.2
WINE_OVERDRUNK_COOLDOWN = 3.0
WINE_OVERDRUNK_COIN_MIN = 2
WINE_OVERDRUNK_COIN_MAX = 3
WINE_RESET_SHOT_CHANCE = 0.30
WINE_CANDLE_CLEAR_RADIUS = 120.0

CONFUCIUS_GLYPHS: tuple[str, ...] = ("ren", "yi", "li", "zhi", "xin")
CONFUCIUS_GLYPH_CHARS: dict[str, str] = {
    "ren": "仁",
    "yi": "義",
    "li": "禮",
    "zhi": "智",
    "xin": "信",
}
CONFUCIUS_GLYPH_COLORS: dict[str, tuple[int, int, int]] = {
    "ren": COLORS["confucius_ren"],
    "yi": COLORS["confucius_yi"],
    "li": COLORS["confucius_li"],
    "zhi": COLORS["confucius_zhi"],
    "xin": COLORS["confucius_xin"],
}
CONFUCIUS_REN_HEAL_CHANCE = 0.25
CONFUCIUS_YI_DAMAGE = 12
CONFUCIUS_YI_SHIELD_MULT = 1.40
CONFUCIUS_LI_CLEAR_RADIUS = 18.0
CONFUCIUS_ZHI_TURN_RATE = 5.5
CONFUCIUS_ZHI_MARK_DURATION = 2.0
CONFUCIUS_XIN_CRIT_MULT = 1.40
CONFUCIUS_XIN_BOUNCE_RANGE = 140.0
CONFUCIUS_WENGU_MAX_STACKS = 3
CONFUCIUS_SLIP_BASE_COUNT = 3
CONFUCIUS_SLIP_DURATION = 2.4
CONFUCIUS_SLIP_ORBIT_RADIUS = 22.0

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
    "hp": 360,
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

# M8.5：三大 Boss 專屬技能參數（集中管理，避免硬編碼散落）
BOSS_SKILL_CFG: dict[str, dict[str, Any]] = {
    "abyss": {
        "chain_count_p1": 2,
        "chain_count_p2": 3,
        "chain_warn_time": 0.65,
        "chain_active_time_p1": 1.35,
        "chain_active_time_p2": 1.55,
        "chain_half_width": 5.0,
        "rift_back_dist": 48.0,
        "rift_warn_time": 0.55,
        "rift_half_arc_deg": 75.0,  # 總寬 150°
        "rift_max_radius": 96.0,
        "rift_speed": 215.0,
        "rift_return_blades": 3,
        "rift_return_speed": 118.0,
        "sigil_warn_time": 0.80,
        "sigil_contract_time_p1": 0.85,
        "sigil_contract_time_p2": 0.78,
        "sigil_radius_p1": 72.0,
        "sigil_radius_p2": 78.0,
        "phantom_warn_time": 0.75,
        "phantom_active_time": 2.25,
        "phantom_stun_time": 1.20,
    },
    "frost": {
        "beam_warn_time": 0.75,
        "beam_fire_time_p1": 1.15,
        "beam_fire_time_p2": 1.65,
        "beam_rotate_deg_p2": 75.0,
        "beam_half_width": 4.5,
        "prism_count_p1": 2,
        "prism_count_p2": 3,
        "prism_speed_p1": 112.0,
        "prism_speed_p2": 126.0,
        "prism_max_bounces": 2,
        "prism_split_count": 3,
        "prism_shard_speed": 116.0,
        "prism_ttl": 2.8,
        "spike_count": 5,
        "spike_spacing": 26.0,
        "spike_step_interval": 0.18,
        "spike_warn_time": 0.45,
        "spike_burst_time": 0.28,
        "thin_ice_duration": 3.5,
        "thin_ice_radius": 14.0,
        "blizzard_duration": 4.2,
        "blizzard_icicles_min": 6,
        "blizzard_icicles_max": 8,
        "icicle_hp": 8,
        "icicle_clear_radius": 62.0,
    },
    "magma": {
        "meteor_leap_time": 0.70,
        "meteor_ring_start_r": 68.0,
        "meteor_ring_max_r": 132.0,
        "meteor_ring_speed": 128.0,
        "fissure_arms": 3,
        "fissure_segments": 4,
        "fissure_seg_spacing": 25.0,
        "fissure_warn_time": 0.50,
        "fissure_step_interval": 0.14,
        "fissure_erupt_time": 0.34,
        "fissure_pool_ttl": 2.6,
        "mortar_count": 3,
        "mortar_flight_time": 0.85,
        "mortar_pool_ttl": 3.0,
        "mortar_pool_radius": 20.0,
        "mortar_shard_speed": 118.0,
        "wheel_speed": 136.0,
        "wheel_max_bounces": 4,
        "wheel_ttl": 5.2,
        "meltdown_waves": 2,
        "meltdown_wave_meteors": 5,
        "meltdown_meteor_warn": 0.65,
        "meltdown_cross_warn": 0.75,
        "meltdown_cross_active": 0.75,
        "meltdown_border_max": 42.0,
        "overheat_duration": 1.80,
        "overheat_dmg_mult": 1.35,
    },
}

# ==============================================================================
# 天賦卡池（M4.5 重構：18 格總上限、單項 Lv.4 上限、5 星無代價、25% 代價風險池）
# ==============================================================================
def format_stars(stars: int) -> str:
    """回傳 1～5 顆星級字串（★/☆）。"""
    clamped = max(1, min(5, int(stars)))
    return "★" * clamped + "☆" * (5 - clamped)


PERKS: list[dict[str, Any]] = [
    # ★★☆☆☆ 普通強化
    {
        "id": "max_hp_up",
        "name": "生命強化",
        "stars": 2,
        "weight": 30,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "最大血量 +5 並回復 5 HP",
        "color": COLORS["hp_fill"],
        "effect": {"max_hp_bonus": 5, "heal_amount": 5},
    },
    {
        "id": "move_speed_up",
        "name": "輕盈步伐",
        "stars": 2,
        "weight": 28,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "移動速度 +10%",
        "color": COLORS["player_visor"],
        "effect": {"move_speed_mult": 1.10},
    },
    {
        "id": "shield_cap_up",
        "name": "護盾擴容",
        "stars": 2,
        "weight": 26,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "護盾上限 +1",
        "color": COLORS["shield_fill"],
        "effect": {"max_shield_bonus": 1},
    },
    # ★★★☆☆ 稀有戰鬥
    {
        "id": "reload_speed_up",
        "name": "快速裝填",
        "stars": 3,
        "weight": 18,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "換彈時間縮短 20%",
        "color": COLORS["reload_fill"],
        "effect": {"reload_time_mult": 0.80},
    },
    {
        "id": "dash_cd_down",
        "name": "暗影步",
        "stars": 3,
        "weight": 18,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "衝刺冷卻縮短 15%",
        "color": COLORS["dash_trail"],
        "effect": {"dash_cd_mult": 0.85},
    },
    {
        "id": "ammo_reserve_up",
        "name": "彈藥背包",
        "stars": 3,
        "weight": 16,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "備彈上限 +25% 並補彈",
        "color": COLORS["ammo_fill"],
        "effect": {"reserve_mult": 1.25, "refill_ammo_pct": 0.25},
    },
    {
        "id": "coin_drop_up",
        "name": "金幣加成",
        "stars": 3,
        "weight": 16,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "金幣掉落量 +25%",
        "color": COLORS["text_gold"],
        "effect": {"coin_drop_mult": 1.25},
    },
    # ★★★★☆ 史詩核心
    {
        "id": "fire_rate_up",
        "name": "疾風扳機",
        "stars": 4,
        "weight": 11,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "全武器射速／揮速 +20%",
        "color": COLORS["bullet_rifle"],
        "effect": {"fire_rate_mult": 1.20},
    },
    {
        "id": "vampire_heal_up",
        "name": "血之渴望",
        "stars": 4,
        "weight": 8,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "吸血近戰回血量 +3",
        "color": COLORS["vampire_heal"],
        "effect": {"vampire_heal_bonus": 3},
    },
    {
        "id": "shield_overload",
        "name": "護盾超載",
        "stars": 4,
        "weight": 8,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "護盾上限 +2",
        "color": COLORS["shield_fill"],
        "effect": {"max_shield_bonus": 2},
    },
    # ★★★★★ 傳說純正面（嚴格無代價，權重極低）
    {
        "id": "extra_projectile",
        "name": "多重彈頭",
        "stars": 5,
        "weight": 3,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "遠程子彈 +1（近戰範圍 +25%）",
        "color": COLORS["perk_5star"],
        "effect": {"extra_bullets": 1, "melee_radius_mult": 1.25},
    },
    {
        "id": "all_damage_up",
        "name": "傳說之力",
        "stars": 5,
        "weight": 4,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": False,
        "is_supply": False,
        "desc": "全武器傷害 +25%",
        "color": COLORS["perk_5star"],
        "effect": {"damage_mult": 1.25},
    },
]

# 獨立代價風險池（限 4 星以下，單次抽卡有 25% 機率將其中 1 張換成紫紅邊框 [代價] 卡）
COST_PERKS: list[dict[str, Any]] = [
    {
        "id": "glass_cannon",
        "name": "玻璃大砲",
        "stars": 4,
        "weight": 10,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": True,
        "is_supply": False,
        "pros": "+ 全武器傷害 +30%",
        "cons": "- 最大血量 -4 (最低 5)",
        "desc": "+ 全武器傷害 +30%\n- 最大血量 -4 (最低 5)",
        "color": COLORS["perk_cost_border"],
        "effect": {"damage_mult": 1.30, "max_hp_delta": -4},
    },
    {
        "id": "frenzy_spread",
        "name": "狂亂散射",
        "stars": 4,
        "weight": 10,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": True,
        "is_supply": False,
        "pros": "+ 額外子彈 +1 (近戰 +20%)",
        "cons": "- 擴散 +10°",
        "desc": "+ 額外子彈 +1 (近戰 +20%)\n- 擴散 +10°",
        "color": COLORS["perk_cost_border"],
        "effect": {
            "extra_bullets": 1,
            "melee_radius_mult": 1.20,
            "spread_bonus_deg": 10.0,
        },
    },
    {
        "id": "blood_frenzy",
        "name": "嗜血狂熱",
        "stars": 4,
        "weight": 10,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": True,
        "is_supply": False,
        "pros": "+ 吸血回血機率 +15%",
        "cons": "- 護盾回復延遲 +1.5 秒",
        "desc": "+ 吸血回血機率 +15%\n- 護盾回復延遲 +1.5 秒",
        "color": COLORS["perk_cost_border"],
        "effect": {"vampire_chance_bonus": 0.15, "shield_regen_delay_bonus": 1.5},
    },
    {
        "id": "overclock_reload",
        "name": "超頻換彈",
        "stars": 4,
        "weight": 10,
        "max_level": PERK_MAX_LEVEL,
        "is_cost": True,
        "is_supply": False,
        "pros": "+ 換彈速度 +35%",
        "cons": "- 彈匣上限 -2 (最低 3 發)",
        "desc": "+ 換彈速度 +35%\n- 彈匣上限 -2 (最低 3 發)",
        "color": COLORS["perk_cost_border"],
        "effect": {"reload_time_mult": 1.0 / 1.35, "mag_size_delta": -2},
    },
]

# 滿 18/18 上限後專用補給卡池（★☆☆☆☆，不計入天賦上限）
SUPPLY_PERKS: list[dict[str, Any]] = [
    {
        "id": "supply_heal",
        "name": "緊急醫療",
        "stars": 1,
        "weight": 10,
        "max_level": 0,
        "is_cost": False,
        "is_supply": True,
        "desc": "立即回復 10 HP",
        "color": COLORS["hp_fill"],
        "effect": {"heal_amount": 10},
    },
    {
        "id": "supply_ammo",
        "name": "緊急補彈",
        "stars": 1,
        "weight": 10,
        "max_level": 0,
        "is_cost": False,
        "is_supply": True,
        "desc": "立即補充 50% 備彈",
        "color": COLORS["ammo_fill"],
        "effect": {"refill_ammo_pct": 0.50},
    },
    {
        "id": "supply_hybrid",
        "name": "戰術補給",
        "stars": 1,
        "weight": 10,
        "max_level": 0,
        "is_cost": False,
        "is_supply": True,
        "desc": "回復 6 HP 並補 30% 備彈",
        "color": COLORS["vampire_heal"],
        "effect": {"heal_amount": 6, "refill_ammo_pct": 0.30},
    },
]

# ==============================================================================
# 樓層難度縮放
# ==============================================================================
def get_floor_scale(floor: int) -> dict[str, Any]:
    """依樓層計算敵人／Boss 血量、數量、傷害、白盾、攻速與速度縮放參數（1 起算）。"""
    safe_floor = max(1, int(floor))
    is_endless = safe_floor > MAIN_FLOORS
    e = max(0, safe_floor - MAIN_FLOORS)

    if not is_endless:
        hp_mult = 1.0 + 0.22 * (safe_floor - 1)
        boss_hp_mult = 1.0 + 0.30 * (safe_floor - 1)
        boss_shield_bonus = 0.0
        boss_damage_bonus = 0
        boss_attack_rate_mult = 1.0
    else:
        hp_mult = 1.44 + 0.25 * e + 0.03 * e * (e - 1) / 2.0
        boss_hp_mult = 1.60 * (1.20 ** e)
        boss_shield_bonus = min(0.15, 0.03 * e)
        boss_damage_bonus = min(6, (e + 1) // 2)
        boss_attack_rate_mult = min(1.35, 1.0 + 0.06 * e)

    extra_enemies = min(4, (safe_floor - 1) // 2)
    enemy_damage_bonus = min(4, (safe_floor - 1) // 2)
    speed_mult = min(1.38, 1.0 + 0.03 * (safe_floor - 1))
    boss_speed_mult = min(1.40, 1.0 + 0.03 * (safe_floor - 1))
    bullet_speed_mult = min(1.45, 1.0 + 0.04 * (safe_floor - 1))

    return {
        "floor": safe_floor,
        "hp_mult": hp_mult,
        "boss_hp_mult": boss_hp_mult,
        "enemy_damage_bonus": enemy_damage_bonus,
        "boss_damage_bonus": boss_damage_bonus,
        "boss_shield_bonus": boss_shield_bonus,
        "boss_attack_rate_mult": boss_attack_rate_mult,
        "extra_enemies": extra_enemies,
        "min_enemies": 3 + extra_enemies,
        "max_enemies": 5 + extra_enemies,
        "speed_mult": speed_mult,
        "boss_speed_mult": boss_speed_mult,
        "bullet_speed_mult": bullet_speed_mult,
        "is_endless": is_endless,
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