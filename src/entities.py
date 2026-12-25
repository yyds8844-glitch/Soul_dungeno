"""遊戲實體定義（M2：Player, Bullet, SlashFX, Enemy, Particle, FloatingText）。"""

from __future__ import annotations

import math
import random
from typing import Any, Callable

import pygame

from src.config import (
    AMMO_DROP_FLOOR_SCALE,
    AMMO_PICKUP_PULL_RADIUS,
    BOSS_CFG,
    BULLET_MAX_LIFETIME,
    CHARACTERS,
    COIN_PICKUP_PULL_RADIUS,
    COIN_PICKUP_PULL_SPEED,
    COLORS,
    CRATE_HITBOX_SIZE,
    CRATE_HP,
    ENEMIES,
    HIT_FLASH_DURATION,
    PARTICLE_MAX_COUNT,
    PLAYER_DASH_COOLDOWN,
    PLAYER_DASH_DURATION,
    PLAYER_DASH_SPEED_MULT,
    PLAYER_HITBOX_H,
    PLAYER_HITBOX_W,
    PLAYER_HURT_IFRAMES,
    PLAYER_MAX_HP,
    PLAYER_MAX_SHIELD,
    PLAYER_MIN_MAX_HP,
    PLAYER_SHIELD_REGEN_DELAY,
    PLAYER_SHIELD_REGEN_INTERVAL,
    PLAYER_SPEED,
    SLASH_DURATION,
    WEAPON_MIN_MAG_SIZE,
    WEAPON_ORDER,
    WEAPON_SWITCH_DELAY,
    CONFUCIUS_GLYPH_CHARS,
    CONFUCIUS_GLYPH_COLORS,
    CONFUCIUS_GLYPHS,
    CONFUCIUS_LI_CLEAR_RADIUS,
    CONFUCIUS_SLIP_BASE_COUNT,
    CONFUCIUS_SLIP_DURATION,
    CONFUCIUS_SLIP_ORBIT_RADIUS,
    CONFUCIUS_WENGU_MAX_STACKS,
    CONFUCIUS_XIN_BOUNCE_RANGE,
    CONFUCIUS_XIN_CRIT_MULT,
    CONFUCIUS_YI_DAMAGE,
    CONFUCIUS_YI_SHIELD_MULT,
    CONFUCIUS_ZHI_TURN_RATE,
    WEAPONS,
    WINE_BOSS_DRUNK_THRESHOLD,
    WINE_CUP_LABELS,
    WINE_CUP_TYPES,
    WINE_DRUNK_DISPLAY_CAP,
    WINE_ENEMY_DRUNK_THRESHOLD,
    WINE_HELL_DAMAGE,
    WINE_HELL_DRUNK_HIT,
    WINE_OVERDRUNK_COOLDOWN,
    WINE_PUKEY_DAMAGE,
    WINE_PUKEY_DRUNK_HIT,
    WINE_RESET_SHOT_CHANCE,
    WINE_STUN_DURATION,
    WINE_TRICK_CARDS,
    WINE_WATER_DAMAGE,
    check_melee_arc,
    pattern_aimed,
    pattern_fan,
    pattern_ring,
    pattern_spiral,
)
from src.sprites import SpriteBank

SolidCheck = Callable[[pygame.Rect], bool]


# ==============================================================================
# 視覺特效：粒子與浮動文字
# ==============================================================================
class Particle:
    """簡易像素火花／血花／衝刺粒子。"""

    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "size", "color")

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        life: float,
        color: tuple[int, int, int],
        size: int = 2,
    ) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.life = life
        self.max_life = max(1e-4, life)
        self.size = size
        self.color = color

    @property
    def alive(self) -> bool:
        return self.life > 0.0

    def update(self, dt: float) -> None:
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        drag = max(0.0, 1.0 - 5.0 * dt)
        self.vx *= drag
        self.vy *= drag

    def draw(self, surf: pygame.Surface, cam_x: float, cam_y: float) -> None:
        if self.life <= 0.0:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        s = max(1, int(round(self.size * (0.4 + 0.6 * (self.life / self.max_life)))))
        pygame.draw.rect(surf, self.color, (sx - s // 2, sy - s // 2, s, s))


class FloatingText:
    """傷害數字／治療跳字。"""

    __slots__ = ("x", "y", "vy", "text", "color", "life", "max_life")

    def __init__(
        self,
        x: float,
        y: float,
        text: str,
        color: tuple[int, int, int],
        life: float = 0.65,
    ) -> None:
        self.x = x + random.uniform(-3.0, 3.0)
        self.y = y
        self.vy = -28.0
        self.text = text
        self.color = color
        self.life = life
        self.max_life = max(1e-4, life)

    @property
    def alive(self) -> bool:
        return self.life > 0.0

    def update(self, dt: float) -> None:
        self.life -= dt
        self.y += self.vy * dt
        self.vy *= max(0.0, 1.0 - 3.5 * dt)

    def draw(
        self,
        surf: pygame.Surface,
        font: pygame.font.Font,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if self.life <= 0.0:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        shadow = font.render(self.text, True, COLORS["bg"])
        label = font.render(self.text, True, self.color)
        rect = label.get_rect(center=(sx, sy))
        surf.blit(shadow, rect.move(1, 1))
        surf.blit(label, rect)


# ==============================================================================
# 子彈與近戰揮砍特效
# ==============================================================================
class Bullet:
    """高對比霓虹子彈（玩家／敵人共用）。"""

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        damage: int,
        radius: float,
        sprite_name: str,
        from_player: bool,
        lifetime: float = BULLET_MAX_LIFETIME,
        homing: bool = False,
        turn_rate: float = 0.0,
        heal_on_hit: int = 0,
        custom_color: tuple[int, int, int] | None = None,
        pierce: int = 0,
        slow_ratio: float = 1.0,
        slow_duration: float = 0.0,
        wine_cup: str = "",
        drunk_add: int = 0,
        glyph: str = "",
        shield_mult: float = 1.0,
        crit_mult: float = 1.0,
        clear_bullet_radius: float = 0.0,
        bounces_left: int = 0,
        trick_card: str = "",
        is_void_log: bool = False,
        wall_bounces_left: int = 0,
        stun_duration: float = 0.0,
        knockback: float = 110.0,
        spin_angle: float = 0.0,
    ) -> None:
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.damage = int(damage)
        self.radius = float(radius)
        self.sprite_name = sprite_name
        self.from_player = from_player
        self.life = lifetime
        self.alive = True
        self.homing = homing
        self.turn_rate = float(turn_rate)
        self.heal_on_hit = int(heal_on_hit)
        self.custom_color = custom_color
        self.pierce = int(pierce)
        self.slow_ratio = float(slow_ratio)
        self.slow_duration = float(slow_duration)
        self.wine_cup = str(wine_cup)
        self.drunk_add = int(drunk_add)
        self.glyph = str(glyph)
        self.shield_mult = float(shield_mult)
        self.crit_mult = float(crit_mult)
        self.clear_bullet_radius = float(clear_bullet_radius)
        self.bounces_left = int(bounces_left)
        self.trick_card = str(trick_card)
        self.is_void_log = bool(is_void_log)
        self.wall_bounces_left = int(wall_bounces_left)
        self.stun_duration = float(stun_duration)
        self.knockback = float(knockback)
        self.spin_angle = float(spin_angle)
        self.hit_ids: set[int] = set()

    @property
    def rect(self) -> pygame.Rect:
        r = max(2, int(round(self.radius)))
        return pygame.Rect(
            int(round(self.x - r)),
            int(round(self.y - r)),
            r * 2,
            r * 2,
        )

    def update(self, dt: float, is_solid_rect: SolidCheck) -> bool:
        """更新子彈位置；撞牆或逾時則標記死亡並回傳 True（代表撞牆）。"""
        if not self.alive:
            return False
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False
            return False

        if self.is_void_log:
            self.spin_angle = (self.spin_angle + dt * 540.0) % 360.0

        dx = self.vx * dt
        dy = self.vy * dt
        old_x, old_y = self.x, self.y
        self.x += dx
        self.y += dy
        if is_solid_rect(self.rect):
            if self.is_void_log and self.wall_bounces_left > 0:
                self.x, self.y = old_x + dx, old_y
                hit_x = is_solid_rect(self.rect)
                self.x, self.y = old_x, old_y + dy
                hit_y = is_solid_rect(self.rect)
                self.x, self.y = old_x, old_y
                if hit_x:
                    self.vx = -self.vx
                if hit_y:
                    self.vy = -self.vy
                if not hit_x and not hit_y:
                    self.vx = -self.vx
                    self.vy = -self.vy
                self.x += self.vx * dt * 0.5
                self.y += self.vy * dt * 0.5
                self.wall_bounces_left -= 1
                self.hit_ids.clear()
                return False
            self.alive = False
            return True
        return False

    def update_homing(
        self,
        dt: float,
        targets: list[tuple[float, float]],
        is_solid_rect: SolidCheck,
    ) -> bool:
        """追蹤最近存活目標並平滑轉向（撞牆／石柱銷毀）。"""
        if self.homing and targets:
            tx, ty = min(
                targets,
                key=lambda pt: (pt[0] - self.x) ** 2 + (pt[1] - self.y) ** 2,
            )
            spd = math.hypot(self.vx, self.vy) or 1.0
            cur_ang = math.atan2(self.vy, self.vx)
            target_ang = math.atan2(ty - self.y, tx - self.x)
            diff = (target_ang - cur_ang + math.pi) % math.tau - math.pi
            max_turn = self.turn_rate * dt
            if abs(diff) <= max_turn:
                new_ang = target_ang
            else:
                new_ang = cur_ang + (max_turn if diff > 0.0 else -max_turn)
            self.vx = math.cos(new_ang) * spd
            self.vy = math.sin(new_ang) * spd
        return self.update(dt, is_solid_rect)

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        if self.is_void_log:
            log_surf = sprites.get(self.sprite_name)
            angle_deg = -math.degrees(math.atan2(self.vy, self.vx))
            rotated = pygame.transform.rotate(log_surf, angle_deg)
            surf.blit(rotated, rotated.get_rect(center=(sx, sy)))
            return
        if self.wine_cup:
            cup_col = {
                "water": COLORS["wine_water"],
                "hell": COLORS["wine_hell"],
                "pukey": COLORS["pukey_pink"],
            }.get(self.wine_cup, COLORS["wine_gold"])
            r_out = max(3, int(round(self.radius)))
            pygame.draw.circle(surf, cup_col, (sx, sy), r_out)
            pygame.draw.circle(surf, COLORS["wine_gold"], (sx, sy), max(1, r_out - 2))
            pygame.draw.circle(surf, (255, 255, 255), (sx - 1, sy - 1), 1)
            return
        if self.glyph:
            sprite_key = f"bullet_confucius_{self.glyph}"
            try:
                g_img = sprites.get(sprite_key)
                surf.blit(g_img, g_img.get_rect(center=(sx, sy)))
                return
            except KeyError:
                pass
            g_col = CONFUCIUS_GLYPH_COLORS.get(self.glyph, COLORS["text_gold"])
            r_out = max(4, int(round(self.radius)))
            pygame.draw.circle(surf, g_col, (sx, sy), r_out + 1)
            pygame.draw.circle(surf, (24, 20, 32), (sx, sy), max(2, r_out - 1))
            return
        if self.sprite_name == "bullet_blood_bat" or self.custom_color is not None:
            col = self.custom_color or COLORS["slash_edge"]
            # 血之蝙蝠飛彈：小翅 + 血紅核心
            pygame.draw.polygon(
                surf,
                col,
                [(sx - 5, sy - 2), (sx - 1, sy), (sx - 5, sy + 2)],
            )
            pygame.draw.polygon(
                surf,
                col,
                [(sx + 5, sy - 2), (sx + 1, sy), (sx + 5, sy + 2)],
            )
            pygame.draw.circle(surf, col, (sx, sy), 3)
            pygame.draw.circle(surf, COLORS["slash_core"], (sx, sy), 1)
            return
        b_surf = sprites.get(self.sprite_name)
        rect = b_surf.get_rect(center=(sx, sy))
        surf.blit(b_surf, rect)


class SlashFX:
    """吸血鬼刀近戰扇形揮砍判定與血紅色弧光特效。"""

    def __init__(
        self,
        x: float,
        y: float,
        aim_angle: float,
        radius: float,
        half_arc_deg: float,
        damage: int,
        heal_chance: float,
        heal_amount: int,
        duration: float = SLASH_DURATION,
    ) -> None:
        self.x = float(x)
        self.y = float(y)
        self.aim_angle = aim_angle
        self.radius = float(radius)
        self.half_arc_deg = float(half_arc_deg)
        self.damage = int(damage)
        self.heal_chance = float(heal_chance)
        self.heal_amount = int(heal_amount)
        self.duration = max(1e-4, float(duration))
        self.timer = self.duration

        # 單次揮砍最多觸發一次吸血，且每個敵人只受傷一次
        self.hit_enemy_ids: set[int] = set()
        self.heal_rolled = False

    @property
    def alive(self) -> bool:
        return self.timer > 0.0

    def update(self, dt: float, px: float, py: float) -> None:
        self.timer -= dt
        self.x = px
        self.y = py

    def covers(self, tx: float, ty: float) -> bool:
        """使用 config.check_melee_arc 判斷目標是否位於扇形範圍內。"""
        return check_melee_arc(
            px=self.x,
            py=self.y,
            aim_angle=self.aim_angle,
            tx=tx,
            ty=ty,
            radius=self.radius,
            half_arc_deg=self.half_arc_deg,
        )

    def draw(self, surf: pygame.Surface, cam_x: float, cam_y: float) -> None:
        if self.timer <= 0.0:
            return

        progress = 1.0 - max(0.0, self.timer / self.duration)
        alpha = int(235 * (1.0 - progress * 0.72))
        r = int(round(self.radius))
        pad = 6
        size = (r + pad) * 2
        overlay = pygame.Surface((size, size), pygame.SRCALPHA)
        cx = size // 2
        cy = size // 2

        half_rad = math.radians(self.half_arc_deg)
        steps = 18
        outer_pts: list[tuple[int, int]] = []
        inner_pts: list[tuple[int, int]] = []
        inner_r = r * (0.42 + 0.28 * progress)

        for i in range(steps + 1):
            t = i / steps
            ang = self.aim_angle - half_rad + (2.0 * half_rad) * t
            cos_a = math.cos(ang)
            sin_a = math.sin(ang)
            outer_pts.append((int(round(cx + cos_a * r)), int(round(cy + sin_a * r))))
            inner_pts.append(
                (int(round(cx + cos_a * inner_r)), int(round(cy + sin_a * inner_r)))
            )

        # 血紅色半透明扇形光帶
        poly_pts = outer_pts + list(reversed(inner_pts))
        edge_col = (*COLORS["slash_edge"], max(40, alpha))
        core_col = (*COLORS["slash_core"], max(50, int(alpha * 0.9)))
        pygame.draw.polygon(overlay, edge_col, poly_pts)
        # 外緣亮白刃光
        if len(outer_pts) >= 2:
            pygame.draw.lines(overlay, core_col, False, outer_pts, 2)
        # 內緣深紅血光
        if len(outer_pts) >= 2:
            mid_pts: list[tuple[int, int]] = []
            mid_r = r * 0.86
            for i in range(steps + 1):
                t = i / steps
                ang = self.aim_angle - half_rad + (2.0 * half_rad) * t
                mid_pts.append(
                    (
                        int(round(cx + math.cos(ang) * mid_r)),
                        int(round(cy + math.sin(ang) * mid_r)),
                    )
                )
            pygame.draw.lines(
                overlay,
                (255, 110, 148, max(30, int(alpha * 0.85))),
                False,
                mid_pts,
                2,
            )

        sx = int(round(self.x - cam_x)) - cx
        sy = int(round(self.y - cam_y)) - cy
        surf.blit(overlay, (sx, sy))


# ==============================================================================
# 玩家
# ==============================================================================
def tint_surface(surf: pygame.Surface, color: tuple[int, int, int]) -> pygame.Surface:
    """以 RGB 相乘為角色精靈套用輕量外觀色調（白 (255,255,255) 直接回傳）。"""
    if color == (255, 255, 255):
        return surf
    tinted = surf.copy()
    tinted.fill((*color, 255), special_flags=pygame.BLEND_RGBA_MULT)
    return tinted


class Player:
    """玩家角色：移動、牆壁軸分離碰撞、瞄準、衝刺、護盾回復、4 把武器與 Q 主動技。"""

    def __init__(self, x: float, y: float, char_id: str = "knight") -> None:
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0

        self.hitbox_w = PLAYER_HITBOX_W
        self.hitbox_h = PLAYER_HITBOX_H

        # 角色設定（M7）
        if char_id not in CHARACTERS:
            char_id = "knight"
        self.char_id = char_id
        self.char_cfg = CHARACTERS[char_id]

        # 生命與護盾
        self.max_hp = int(self.char_cfg.get("max_hp", PLAYER_MAX_HP))
        self.hp = self.max_hp
        self.max_shield = int(self.char_cfg.get("max_shield", PLAYER_MAX_SHIELD))
        self.shield = self.max_shield
        self.time_since_hurt = PLAYER_SHIELD_REGEN_DELAY
        self._shield_regen_timer = 0.0
        self.hurt_iframes = 0.0
        self.hit_flash_timer = 0.0

        # 主動技能（Q）狀態
        self.skill_id = str(self.char_cfg["skill_id"])
        self.skill_name = str(self.char_cfg["skill_name"])
        self.skill_cooldown_max = float(self.char_cfg["skill_cooldown"])
        self.skill_cooldown_timer = 0.0
        self.skill_buff_duration = float(self.char_cfg.get("skill_duration", 0.0))
        self.skill_buff_timer = 0.0
        self.skill_dash_active = False
        self._tint_cache: dict[tuple[str, bool], pygame.Surface] = {}

        # 移動、朝向與動畫
        self.move_dir_x = 1.0
        self.move_dir_y = 0.0
        self.aim_angle = 0.0
        self.facing_left = False
        self.anim_time = 0.0
        self.is_moving = False

        # 衝刺狀態
        self.dash_timer = 0.0
        self.dash_cooldown_timer = 0.0
        self.dash_dir_x = 1.0
        self.dash_dir_y = 0.0
        self.dash_cd_mult = 1.0

        # 武器狀態（初始僅持有手槍，最多 4 格，1-4 / 滾輪切換，支援商店／掉落替換）
        self.owned_weapons: list[str] = ["pistol"]
        self.weapon_index = 0
        self.ammo: dict[str, int] = {
            wid: int(WEAPONS[wid]["mag_size"])
            for wid in self.owned_weapons
            if not WEAPONS[wid]["infinite_mag"]
        }
        self.reserve_ammo: dict[str, int] = {
            wid: int(WEAPONS[wid]["max_reserve"])
            for wid in self.owned_weapons
            if not WEAPONS[wid].get("infinite_reserve", True)
        }
        self.reloading = False
        self.reload_timer = 0.0
        self.reload_duration = 0.0
        self.reload_time_mult = 1.0
        self.fire_rate_mult = 1.0
        self.extra_bullets = 0
        self.melee_radius_mult = 1.0
        self.move_speed_mult = 1.0
        self.damage_mult = 1.0
        self.spread_bonus_deg = 0.0
        self.vampire_heal_bonus = 0
        self.vampire_chance_bonus = 0.0
        self.shield_regen_delay_bonus = 0.0
        self.mag_size_delta = 0
        self.reserve_mult = 1.0
        self.coin_drop_mult = 1.0
        self.weapon_cooldowns: dict[str, float] = {}
        self.switch_lock_timer = 0.0
        self.attack_cooldown = 0.0
        self.recoil_timer = 0.0
        self.perk_counts: dict[str, int] = {}
        # M9：《法姆的酒》狀態
        self.wine_cup_queue: list[str] = list(WINE_CUP_TYPES)
        self.wine_current_cup: str = self.wine_cup_queue[0]
        self.wine_trick_card: str = ""
        self.wine_shot_counter: int = 0
        self.wine_candle_pulse: bool = False
        self.wine_last_notice: str = ""
        # M9：《孔子的論語》狀態
        self.confucius_glyph_idx: int = 0
        self.wengu_stacks: int = 0
        self.bamboo_slips_timer: float = 0.0
        self.bamboo_slips_angle: float = 0.0
        self.bamboo_slips_count: int = 0
        self.bamboo_slip_hit_cd: dict[int, float] = {}
        # M10：棍母（不可觀測 / 透明人 / 偷襲）狀態
        self.stealth_timer: float = 0.0
        self.still_timer: float = 0.0
        self.post_dash_ghost_timer: float = 0.0
        self.last_visible_pos: tuple[float, float] = (self.x, self.y)
        self.flicker_timer: float = 0.0
        self.last_ambush_triggered: bool = False

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(
            int(round(self.x - self.hitbox_w * 0.5)),
            int(round(self.y - self.hitbox_h * 0.5)),
            self.hitbox_w,
            self.hitbox_h,
        )

    @property
    def weapon_id(self) -> str:
        return self.owned_weapons[self.weapon_index]

    @property
    def weapon_cfg(self) -> dict[str, Any]:
        return WEAPONS[self.weapon_id]

    @property
    def total_perks(self) -> int:
        return sum(self.perk_counts.values())

    def get_mag_size(self, wid: str | None = None) -> int:
        target = wid or self.weapon_id
        cfg = WEAPONS[target]
        if cfg["infinite_mag"] or int(cfg["mag_size"]) <= 0:
            return 0
        return max(WEAPON_MIN_MAG_SIZE, int(cfg["mag_size"]) + self.mag_size_delta)

    def get_max_reserve(self, wid: str | None = None) -> int:
        target = wid or self.weapon_id
        cfg = WEAPONS[target]
        if cfg.get("infinite_reserve", True) or int(cfg.get("max_reserve", 0)) <= 0:
            return 0
        return max(1, int(round(int(cfg["max_reserve"]) * self.reserve_mult)))

    def get_effective_damage(self, base_damage: int) -> int:
        return max(1, int(round(base_damage * self.damage_mult)))

    def has_reserve_for_reload(self, wid: str | None = None) -> bool:
        target = wid or self.weapon_id
        cfg = WEAPONS[target]
        if cfg.get("infinite_reserve", True):
            return True
        return self.reserve_ammo.get(target, 0) > 0

    def needs_ammo(self) -> bool:
        for wid in self.owned_weapons:
            cfg = WEAPONS[wid]
            if cfg["infinite_mag"] or cfg.get("infinite_reserve", True):
                continue
            if self.reserve_ammo.get(wid, 0) < self.get_max_reserve(wid):
                return True
        return False

    def add_ammo_pack(self, floor_num: int) -> dict[str, int]:
        """依樓層縮放補充所有有限備彈武器，回傳 {weapon_id: 實際增加量}。"""
        scale = 1.0 + AMMO_DROP_FLOOR_SCALE * max(0, int(floor_num) - 1)
        added: dict[str, int] = {}
        for wid in self.owned_weapons:
            cfg = WEAPONS[wid]
            if cfg["infinite_mag"] or cfg.get("infinite_reserve", True):
                continue
            max_res = self.get_max_reserve(wid)
            cur_res = self.reserve_ammo.get(wid, 0)
            if cur_res >= max_res:
                continue
            b_min = int(cfg.get("ammo_drop_min", 0))
            b_max = int(cfg.get("ammo_drop_max", 0))
            cap = int(cfg.get("ammo_drop_cap", max_res))
            if b_max <= 0:
                continue
            gain = min(cap, max(1, int(round(random.randint(b_min, b_max) * scale))))
            actual = min(max_res - cur_res, gain)
            if actual > 0:
                self.reserve_ammo[wid] = cur_res + actual
                added[wid] = actual
        return added

    def acquire_weapon(self, new_weapon_id: str, max_slots: int = 4) -> str | None:
        """取得武器：已持有則直接忽略避免重複與誤覆蓋；未滿 max_slots 追加，滿格才替換當前欄位。"""
        if new_weapon_id in self.owned_weapons:
            return None
        if len(self.owned_weapons) < max_slots:
            self.owned_weapons.append(new_weapon_id)
            self.weapon_index = len(self.owned_weapons) - 1
            self.reloading = False
            self.reload_timer = 0.0
            self.reload_duration = 0.0
            self.switch_lock_timer = max(self.switch_lock_timer, WEAPON_SWITCH_DELAY)
            self.attack_cooldown = max(self.weapon_cooldowns.get(new_weapon_id, 0.0), self.switch_lock_timer)

            cfg = WEAPONS[new_weapon_id]
            if not cfg["infinite_mag"]:
                self.ammo[new_weapon_id] = self.get_mag_size(new_weapon_id)
            if not cfg.get("infinite_reserve", True):
                self.reserve_ammo[new_weapon_id] = self.get_max_reserve(new_weapon_id)
            return None
        return self.swap_current_weapon(new_weapon_id)

    def swap_current_weapon(self, new_weapon_id: str) -> str:
        """以地面武器替換當前手持欄位，回傳被換下的舊武器 ID。"""
        old_id = self.owned_weapons[self.weapon_index]
        self.owned_weapons[self.weapon_index] = new_weapon_id
        self.reloading = False
        self.reload_timer = 0.0
        self.reload_duration = 0.0
        self.switch_lock_timer = max(self.switch_lock_timer, WEAPON_SWITCH_DELAY)
        self.attack_cooldown = max(self.weapon_cooldowns.get(new_weapon_id, 0.0), self.switch_lock_timer)

        cfg = WEAPONS[new_weapon_id]
        if not cfg["infinite_mag"]:
            mag_cap = self.get_mag_size(new_weapon_id)
            if new_weapon_id not in self.ammo:
                self.ammo[new_weapon_id] = mag_cap
            else:
                self.ammo[new_weapon_id] = min(self.ammo[new_weapon_id], mag_cap)
        if not cfg.get("infinite_reserve", True):
            max_res = self.get_max_reserve(new_weapon_id)
            if new_weapon_id not in self.reserve_ammo:
                self.reserve_ammo[new_weapon_id] = max_res
            else:
                self.reserve_ammo[new_weapon_id] = min(
                    self.reserve_ammo[new_weapon_id], max_res
                )
        return old_id

    @property
    def is_dashing(self) -> bool:
        return self.dash_timer > 0.0

    @property
    def is_invincible(self) -> bool:
        return self.dash_timer > 0.0 or self.hurt_iframes > 0.0

    @property
    def is_stealthed(self) -> bool:
        return self.stealth_timer > 0.0

    @property
    def is_transparent_passive(self) -> bool:
        if self.char_id != "gunmu":
            return False
        delay = float(self.char_cfg.get("ghost_still_delay", 1.0))
        return self.still_timer >= delay or self.post_dash_ghost_timer > 0.0

    @property
    def dash_cooldown_max(self) -> float:
        return PLAYER_DASH_COOLDOWN * self.dash_cd_mult

    @property
    def dash_cooldown_progress(self) -> float:
        cd_max = self.dash_cooldown_max
        if cd_max <= 0.0:
            return 1.0
        return max(0.0, min(1.0, 1.0 - self.dash_cooldown_timer / cd_max))

    @property
    def reload_progress(self) -> float:
        if not self.reloading or self.reload_duration <= 0.0:
            return 0.0
        return max(0.0, min(1.0, 1.0 - self.reload_timer / self.reload_duration))

    def switch_weapon(self, index: int, wrap: bool = False) -> bool:
        """切換至指定武器索引；切槍會中斷目前換彈進度。"""
        if not self.owned_weapons:
            return False
        if wrap:
            target = index % len(self.owned_weapons)
        else:
            if index < 0 or index >= len(self.owned_weapons):
                return False
            target = index
        if target == self.weapon_index:
            return False
        self.weapon_index = target
        self.reloading = False
        self.reload_timer = 0.0
        self.reload_duration = 0.0
        self.switch_lock_timer = max(self.switch_lock_timer, WEAPON_SWITCH_DELAY)
        self.attack_cooldown = max(self.weapon_cooldowns.get(self.weapon_id, 0.0), self.switch_lock_timer)
        return True

    def cycle_weapon(self, delta: int) -> bool:
        if delta == 0:
            return False
        return self.switch_weapon(self.weapon_index + delta, wrap=True)

    def start_reload(self) -> bool:
        cfg = self.weapon_cfg
        if cfg["infinite_mag"] or self.reloading:
            return False
        wid = self.weapon_id
        if self.ammo[wid] >= self.get_mag_size(wid):
            return False
        if not self.has_reserve_for_reload(wid):
            return False
        self.reloading = True
        self.reload_duration = float(cfg["reload_time"]) * self.reload_time_mult
        self.reload_timer = self.reload_duration
        return True

    def try_dash(self, input_dx: float, input_dy: float) -> bool:
        if self.dash_timer > 0.0 or self.dash_cooldown_timer > 0.0:
            return False

        length = math.hypot(input_dx, input_dy)
        if length > 1e-4:
            self.dash_dir_x = input_dx / length
            self.dash_dir_y = input_dy / length
        else:
            self.dash_dir_x = math.cos(self.aim_angle)
            self.dash_dir_y = math.sin(self.aim_angle)

        self.dash_timer = PLAYER_DASH_DURATION
        self.dash_cooldown_timer = self.dash_cooldown_max
        return True

    @property
    def skill_ready(self) -> bool:
        return self.skill_cooldown_timer <= 0.0

    @property
    def skill_cooldown_progress(self) -> float:
        if self.skill_cooldown_max <= 0.0:
            return 1.0
        return max(0.0, min(1.0, 1.0 - self.skill_cooldown_timer / self.skill_cooldown_max))

    @property
    def skill_buff_active(self) -> bool:
        return self.skill_buff_timer > 0.0

    @property
    def skill_buff_progress(self) -> float:
        if self.skill_buff_duration <= 0.0:
            return 0.0
        return max(0.0, min(1.0, self.skill_buff_timer / self.skill_buff_duration))

    @property
    def effective_fire_rate_mult(self) -> float:
        boost = (
            float(self.char_cfg.get("fire_rate_boost_mult", 1.45))
            if self.skill_id == "dual_fire" and self.skill_buff_timer > 0.0
            else 1.0
        )
        return self.fire_rate_mult * boost

    def try_activate_skill(self, input_dx: float, input_dy: float) -> tuple[bool, list[Bullet]]:
        """觸發 Q 主動技能，回傳 (是否成功觸發, 新生成的追蹤飛彈列表)。"""
        if self.skill_cooldown_timer > 0.0:
            return False, []

        self.skill_cooldown_timer = self.skill_cooldown_max

        if self.skill_id == "dual_fire":
            self.skill_buff_timer = self.skill_buff_duration
            return True, []

        if self.skill_id == "shadow_dash":
            length = math.hypot(input_dx, input_dy)
            if length > 1e-4:
                self.dash_dir_x = input_dx / length
                self.dash_dir_y = input_dy / length
            else:
                self.dash_dir_x = math.cos(self.aim_angle)
                self.dash_dir_y = math.sin(self.aim_angle)
            self.dash_timer = self.skill_buff_duration
            self.skill_dash_active = True
            self.dash_cooldown_timer = 0.0  # 立即重置 Space 翻滾冷卻
            return True, []

        if self.skill_id == "blood_bats":
            count = int(self.char_cfg.get("bat_count", 3))
            spd = float(self.char_cfg.get("bat_speed", 185.0))
            dmg = self.get_effective_damage(int(self.char_cfg.get("bat_damage", 6)))
            heal = int(self.char_cfg.get("bat_heal", 2))
            turn = float(self.char_cfg.get("bat_turn_rate", 7.5))
            rad = float(self.char_cfg.get("bat_radius", 3.5))
            life = float(self.char_cfg.get("bat_lifetime", 3.2))
            vectors = pattern_fan(
                math.cos(self.aim_angle),
                math.sin(self.aim_angle),
                spd,
                count=count,
                total_angle_deg=48.0,
            )
            bats = [
                Bullet(
                    x=self.x + (vx / spd) * 8.0,
                    y=self.y + (vy / spd) * 8.0,
                    vx=vx,
                    vy=vy,
                    damage=dmg,
                    radius=rad,
                    sprite_name="bullet_blood_bat",
                    from_player=True,
                    lifetime=life,
                    homing=True,
                    turn_rate=turn,
                    heal_on_hit=heal,
                    custom_color=COLORS["slash_edge"],
                )
                for vx, vy in vectors
            ]
            return True, bats

        if self.skill_id == "void_log":
            self.skill_buff_timer = float(self.char_cfg.get("skill_duration", 2.2))
            self.stealth_timer = float(self.char_cfg.get("stealth_duration", 1.2))
            self.last_visible_pos = (self.x, self.y)
            spd = float(self.char_cfg.get("log_speed", 210.0))
            dmg = self.get_effective_damage(int(self.char_cfg.get("log_damage", 8)))
            dx = math.cos(self.aim_angle)
            dy = math.sin(self.aim_angle)
            log_bullet = Bullet(
                x=self.x + dx * 10.0,
                y=self.y + dy * 10.0,
                vx=dx * spd,
                vy=dy * spd,
                damage=dmg,
                radius=7.0,
                sprite_name="projectile_void_log",
                from_player=True,
                lifetime=2.4,
                pierce=999,
                clear_bullet_radius=14.0,
                is_void_log=True,
                wall_bounces_left=int(self.char_cfg.get("log_bounces", 1)),
                stun_duration=float(self.char_cfg.get("log_stun", 0.5)),
                knockback=float(self.char_cfg.get("log_knockback", 140.0)),
            )
            return True, [log_bullet]

        return False, []

    def try_attack(self) -> tuple[list[Bullet], SlashFX | None, str | None]:
        """嘗試攻擊；回傳 (新子彈列表, 近戰揮砍或 None, 音效名稱或 None)。"""
        wid = self.weapon_id
        if self.reloading or self.switch_lock_timer > 0.0 or self.weapon_cooldowns.get(wid, 0.0) > 0.0:
            return [], None, None

        cfg = self.weapon_cfg
        cd = float(cfg["cooldown"]) / max(0.1, self.effective_fire_rate_mult)
        eff_dmg = self.get_effective_damage(int(cfg["damage"]))

        def _consume_ambush(base_d: int) -> int:
            if self.stealth_timer > 0.0:
                self.stealth_timer = 0.0
                self.last_ambush_triggered = True
                mult = float(self.char_cfg.get("ambush_damage_mult", 1.60))
                return max(1, int(round(base_d * mult)))
            return base_d

        if cfg["is_melee"]:
            eff_dmg = _consume_ambush(eff_dmg)
            self.weapon_cooldowns[wid] = cd
            self.attack_cooldown = max(cd, self.switch_lock_timer)
            self.recoil_timer = 0.09
            base_hc = float(cfg["heal_chance"])
            base_ha = int(cfg["heal_amount"])
            heal_chance = min(1.0, base_hc + self.vampire_chance_bonus) if base_hc > 0.0 else 0.0
            heal_amount = (base_ha + self.vampire_heal_bonus) if base_ha > 0 else 0
            slash = SlashFX(
                x=self.x,
                y=self.y,
                aim_angle=self.aim_angle,
                radius=float(cfg["melee_radius"]) * self.melee_radius_mult,
                half_arc_deg=float(cfg["half_arc_deg"]),
                damage=eff_dmg,
                heal_chance=heal_chance,
                heal_amount=heal_amount,
                duration=float(cfg["slash_duration"]),
            )
            return [], slash, cfg.get("shoot_sfx")

        # M9 傳說武器：《法姆的酒》
        if wid == "fams_wine":
            if self.ammo[wid] <= 0:
                if self.has_reserve_for_reload(wid):
                    self.start_reload()
                return [], None, None
            cup = self.wine_current_cup if self.wine_current_cup in WINE_CUP_TYPES else random.choice(WINE_CUP_TYPES)
            trick = self.wine_trick_card
            self.wine_trick_card = ""
            if trick == "heaven_hell":
                cup = "hell"
            self.wine_last_notice = ""
            ammo_refund = False
            if trick == "reset_shot":
                ammo_refund = True
                self.wine_last_notice = "戲法：再來一杯！"
            elif random.random() < WINE_RESET_SHOT_CHANCE:
                ammo_refund = True
                self.wine_last_notice = "免費續杯！"

            if not ammo_refund:
                self.ammo[wid] -= 1
            wine_cd = cd * (0.55 if ammo_refund else 1.0)
            self.weapon_cooldowns[wid] = wine_cd
            self.attack_cooldown = max(wine_cd, self.switch_lock_timer)
            self.recoil_timer = 0.08
            self.wine_shot_counter += 1
            if trick == "devil_blessing":
                self.wine_candle_pulse = True
                self.wine_last_notice = "惡魔祝酒：蠟燭清彈！"

            # 抽取下一杯，每 3 發隨機抽戲法卡
            self.wine_current_cup = random.choice(WINE_CUP_TYPES)
            if self.wine_shot_counter % 3 == 0:
                self.wine_trick_card = random.choice(WINE_TRICK_CARDS)

            base_cup_dmg = {
                "water": WINE_WATER_DAMAGE,
                "hell": WINE_HELL_DAMAGE,
                "pukey": WINE_PUKEY_DAMAGE,
            }[cup]
            if trick == "devil_blessing":
                base_cup_dmg = int(round(base_cup_dmg * 1.35))
            drunk_add = {
                "water": 0,
                "hell": WINE_HELL_DRUNK_HIT,
                "pukey": WINE_PUKEY_DRUNK_HIT,
            }[cup]
            dx = math.cos(self.aim_angle)
            dy = math.sin(self.aim_angle)
            muzzle_x = self.x + dx * 10.0
            muzzle_y = self.y + dy * 10.0
            speed = float(cfg["bullet_speed"])
            spread = float(cfg["spread_deg"]) + self.spread_bonus_deg
            vectors = pattern_aimed(dx, dy, speed, spread_deg=spread)
            if self.extra_bullets > 0:
                vectors = pattern_fan(dx, dy, speed, count=1 + self.extra_bullets, total_angle_deg=min(48.0, 7.0 * (1 + self.extra_bullets)))
            pierce_val = 2 if trick == "breakthrough" else 0
            eff_cup_dmg = _consume_ambush(self.get_effective_damage(base_cup_dmg))
            bullets = [
                Bullet(
                    x=muzzle_x,
                    y=muzzle_y,
                    vx=bvx,
                    vy=bvy,
                    damage=eff_cup_dmg,
                    radius=float(cfg["bullet_radius"]) + (1.0 if cup == "hell" else 0.0),
                    sprite_name="bullet_fams_wine",
                    from_player=True,
                    pierce=pierce_val,
                    wine_cup=cup,
                    drunk_add=drunk_add,
                    trick_card=trick,
                )
                for bvx, bvy in vectors
            ]
            if self.ammo[wid] <= 0 and self.has_reserve_for_reload(wid):
                self.start_reload()
            return bullets, None, cfg.get("shoot_sfx")

        # M9 傳說武器：《孔子的論語》
        if wid == "analects_of_confucius":
            if self.ammo[wid] <= 0:
                if self.has_reserve_for_reload(wid):
                    self.start_reload()
                return [], None, None
            glyph = CONFUCIUS_GLYPHS[self.confucius_glyph_idx % len(CONFUCIUS_GLYPHS)]
            self.confucius_glyph_idx = (self.confucius_glyph_idx + 1) % len(CONFUCIUS_GLYPHS)
            if glyph == "xin":
                self.wengu_stacks = min(CONFUCIUS_WENGU_MAX_STACKS, self.wengu_stacks + 1)
                if self.wengu_stacks >= CONFUCIUS_WENGU_MAX_STACKS:
                    self.wengu_stacks = 0
                    self.bamboo_slips_timer = CONFUCIUS_SLIP_DURATION
                    self.bamboo_slips_count = CONFUCIUS_SLIP_BASE_COUNT + max(0, self.extra_bullets // 2)
                    self.wine_last_notice = "溫故知新：竹簡護體！"

            self.ammo[wid] -= 1
            self.weapon_cooldowns[wid] = cd
            self.attack_cooldown = max(cd, self.switch_lock_timer)
            self.recoil_timer = 0.06
            base_g_dmg = CONFUCIUS_YI_DAMAGE if glyph == "yi" else int(cfg["damage"])
            eff_g_dmg = _consume_ambush(self.get_effective_damage(base_g_dmg))
            sh_mult = CONFUCIUS_YI_SHIELD_MULT if glyph == "yi" else 1.0
            cr_mult = CONFUCIUS_XIN_CRIT_MULT if glyph == "xin" else 1.0
            clr_rad = CONFUCIUS_LI_CLEAR_RADIUS if glyph == "li" else 0.0
            bounces = 1 if glyph == "xin" else 0
            is_homing = glyph == "zhi"
            dx = math.cos(self.aim_angle)
            dy = math.sin(self.aim_angle)
            muzzle_x = self.x + dx * 10.0
            muzzle_y = self.y + dy * 10.0
            speed = float(cfg["bullet_speed"])
            spread = float(cfg["spread_deg"]) + self.spread_bonus_deg
            vectors = pattern_aimed(dx, dy, speed, spread_deg=spread)
            if self.extra_bullets > 0:
                vectors = pattern_fan(dx, dy, speed, count=1 + self.extra_bullets, total_angle_deg=min(48.0, 6.0 * (1 + self.extra_bullets)))
            bullets = [
                Bullet(
                    x=muzzle_x,
                    y=muzzle_y,
                    vx=bvx,
                    vy=bvy,
                    damage=eff_g_dmg,
                    radius=float(cfg["bullet_radius"]),
                    sprite_name="bullet_analects_of_confucius",
                    from_player=True,
                    homing=is_homing,
                    turn_rate=CONFUCIUS_ZHI_TURN_RATE if is_homing else 0.0,
                    glyph=glyph,
                    shield_mult=sh_mult,
                    crit_mult=cr_mult,
                    clear_bullet_radius=clr_rad,
                    bounces_left=bounces,
                )
                for bvx, bvy in vectors
            ]
            if self.ammo[wid] <= 0 and self.has_reserve_for_reload(wid):
                self.start_reload()
            return bullets, None, cfg.get("shoot_sfx")

        # 槍械：檢查彈匣與備彈
        if self.ammo[wid] <= 0:
            if self.has_reserve_for_reload(wid):
                self.start_reload()
            return [], None, None

        eff_dmg = _consume_ambush(eff_dmg)
        self.ammo[wid] -= 1
        self.weapon_cooldowns[wid] = cd
        self.attack_cooldown = max(cd, self.switch_lock_timer)
        self.recoil_timer = 0.07

        dx = math.cos(self.aim_angle)
        dy = math.sin(self.aim_angle)
        muzzle_x = self.x + dx * 10.0
        muzzle_y = self.y + dy * 10.0
        speed = float(cfg["bullet_speed"])
        base_count = int(cfg["bullet_count"])
        count = base_count + self.extra_bullets
        spread = float(cfg["spread_deg"]) + self.spread_bonus_deg

        if count <= 1:
            vectors = pattern_aimed(dx, dy, speed, spread_deg=spread)
        elif base_count == 1 and count > 1:
            # 步槍／手槍額外彈頭帶微幅扇形
            vectors = pattern_fan(
                dx,
                dy,
                speed,
                count=count,
                total_angle_deg=min(56.0, 6.0 * count + self.spread_bonus_deg),
            )
        else:
            total_angle = spread if base_count > 1 else min(48.0, 9.0 * (count - 1))
            if base_count > 1 and self.extra_bullets > 0:
                total_angle = min(78.0, spread + 5.0 * self.extra_bullets)
            vectors = pattern_fan(dx, dy, speed, count=count, total_angle_deg=total_angle)

        sprite_name = f"bullet_{wid}"
        bullets = [
            Bullet(
                x=muzzle_x,
                y=muzzle_y,
                vx=bvx,
                vy=bvy,
                damage=eff_dmg,
                radius=float(cfg["bullet_radius"]),
                sprite_name=sprite_name,
                from_player=True,
                pierce=int(cfg.get("pierce", 0)),
                slow_ratio=float(cfg.get("slow_ratio", 1.0)),
                slow_duration=float(cfg.get("slow_duration", 0.0)),
            )
            for bvx, bvy in vectors
        ]

        # 彈匣歸零且仍有備彈才自動觸發換彈
        if self.ammo[wid] <= 0 and self.has_reserve_for_reload(wid):
            self.start_reload()

        return bullets, None, cfg.get("shoot_sfx")

    def heal(self, amount: int) -> int:
        if amount <= 0:
            return 0
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        return self.hp - before

    def apply_perk(self, perk: dict[str, Any]) -> None:
        """套用天賦或補給卡效果至玩家屬性；補給卡不計入 18 格上限。"""
        effect = perk.get("effect", {})
        if "max_hp_bonus" in effect:
            self.max_hp = max(PLAYER_MIN_MAX_HP, self.max_hp + int(effect["max_hp_bonus"]))
        if "max_hp_delta" in effect:
            self.max_hp = max(PLAYER_MIN_MAX_HP, self.max_hp + int(effect["max_hp_delta"]))
            self.hp = min(self.hp, self.max_hp)
        if "heal_amount" in effect:
            self.heal(int(effect["heal_amount"]))
        if "move_speed_mult" in effect:
            self.move_speed_mult *= float(effect["move_speed_mult"])
        if "damage_mult" in effect:
            self.damage_mult *= float(effect["damage_mult"])
        if "spread_bonus_deg" in effect:
            self.spread_bonus_deg += float(effect["spread_bonus_deg"])
        if "vampire_heal_bonus" in effect:
            self.vampire_heal_bonus += int(effect["vampire_heal_bonus"])
        if "vampire_chance_bonus" in effect:
            self.vampire_chance_bonus += float(effect["vampire_chance_bonus"])
        if "shield_regen_delay_bonus" in effect:
            self.shield_regen_delay_bonus += float(effect["shield_regen_delay_bonus"])
        if "fire_rate_mult" in effect:
            self.fire_rate_mult *= float(effect["fire_rate_mult"])
        if "reload_time_mult" in effect:
            self.reload_time_mult *= float(effect["reload_time_mult"])
        if "dash_cd_mult" in effect:
            self.dash_cd_mult *= float(effect["dash_cd_mult"])
        if "extra_bullets" in effect:
            self.extra_bullets += int(effect["extra_bullets"])
        if "melee_radius_mult" in effect:
            self.melee_radius_mult *= float(effect["melee_radius_mult"])
        if "mag_size_delta" in effect:
            self.mag_size_delta += int(effect["mag_size_delta"])
            for wid in list(self.ammo.keys()):
                cap = self.get_mag_size(wid)
                if cap > 0:
                    self.ammo[wid] = min(self.ammo[wid], cap)
        if "reserve_mult" in effect:
            self.reserve_mult *= float(effect["reserve_mult"])
        if "refill_ammo_pct" in effect:
            pct = float(effect["refill_ammo_pct"])
            for wid in self.owned_weapons:
                cfg = WEAPONS[wid]
                if cfg["infinite_mag"] or cfg.get("infinite_reserve", True):
                    continue
                max_res = self.get_max_reserve(wid)
                gain = max(1, int(round(max_res * pct)))
                self.reserve_ammo[wid] = min(max_res, self.reserve_ammo.get(wid, 0) + gain)
        if "max_shield_bonus" in effect:
            self.max_shield += int(effect["max_shield_bonus"])
        if "coin_drop_mult" in effect:
            self.coin_drop_mult *= float(effect["coin_drop_mult"])

        if not perk.get("is_supply", False):
            pid = str(perk.get("id", "unknown"))
            self.perk_counts[pid] = self.perk_counts.get(pid, 0) + 1

    def take_damage(self, amount: int) -> bool:
        """受傷先扣護盾再扣血量；無敵中回傳 False。"""
        if amount <= 0 or self.is_invincible:
            return False

        self.time_since_hurt = 0.0
        self._shield_regen_timer = 0.0
        self.hurt_iframes = PLAYER_HURT_IFRAMES + (
            float(self.char_cfg.get("extra_invuln", 0.3)) if self.char_id == "gunmu" else 0.0
        )
        self.hit_flash_timer = HIT_FLASH_DURATION

        remaining = amount
        if self.shield > 0:
            absorbed = min(self.shield, remaining)
            self.shield -= absorbed
            remaining -= absorbed
        if remaining > 0:
            self.hp = max(0, self.hp - remaining)
        return True

    def update(
        self,
        dt: float,
        move_x: float,
        move_y: float,
        mouse_world_x: float,
        mouse_world_y: float,
        is_solid_rect: SolidCheck,
    ) -> bool:
        """更新玩家狀態；若本幀剛好完成換彈則回傳 True。"""
        dx_aim = mouse_world_x - self.x
        dy_aim = mouse_world_y - self.y
        if abs(dx_aim) > 1e-4 or abs(dy_aim) > 1e-4:
            self.aim_angle = math.atan2(dy_aim, dx_aim)
            self.facing_left = dx_aim < 0.0

        if self.hurt_iframes > 0.0:
            self.hurt_iframes = max(0.0, self.hurt_iframes - dt)
        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.dash_cooldown_timer > 0.0:
            self.dash_cooldown_timer = max(0.0, self.dash_cooldown_timer - dt)
        if self.skill_cooldown_timer > 0.0:
            self.skill_cooldown_timer = max(0.0, self.skill_cooldown_timer - dt)
        if self.skill_buff_timer > 0.0:
            self.skill_buff_timer = max(0.0, self.skill_buff_timer - dt)
        if self.stealth_timer > 0.0:
            self.stealth_timer = max(0.0, self.stealth_timer - dt)
        if self.post_dash_ghost_timer > 0.0:
            self.post_dash_ghost_timer = max(0.0, self.post_dash_ghost_timer - dt)
        if self.char_id == "gunmu":
            self.flicker_timer += dt
        if self.weapon_cooldowns:
            self.weapon_cooldowns = {
                w: v - dt for w, v in self.weapon_cooldowns.items() if v - dt > 0.0
            }
        if self.switch_lock_timer > 0.0:
            self.switch_lock_timer = max(0.0, self.switch_lock_timer - dt)
        self.attack_cooldown = max(
            self.weapon_cooldowns.get(self.weapon_id, 0.0),
            self.switch_lock_timer,
        )
        if self.recoil_timer > 0.0:
            self.recoil_timer = max(0.0, self.recoil_timer - dt)
        if self.bamboo_slips_timer > 0.0:
            self.bamboo_slips_timer = max(0.0, self.bamboo_slips_timer - dt)
            self.bamboo_slips_angle = (self.bamboo_slips_angle + dt * 4.4) % math.tau
            if self.bamboo_slip_hit_cd:
                self.bamboo_slip_hit_cd = {k: v - dt for k, v in self.bamboo_slip_hit_cd.items() if v - dt > 0.0}
        elif self.bamboo_slips_count > 0:
            self.bamboo_slips_count = 0
            self.bamboo_slip_hit_cd.clear()

        # 護盾脫戰回復（未受傷延遲後每秒回復 1 點）
        regen_delay = PLAYER_SHIELD_REGEN_DELAY + self.shield_regen_delay_bonus
        self.time_since_hurt += dt
        if self.shield < self.max_shield and self.time_since_hurt >= regen_delay:
            self._shield_regen_timer += dt
            while (
                self._shield_regen_timer >= PLAYER_SHIELD_REGEN_INTERVAL
                and self.shield < self.max_shield
            ):
                self._shield_regen_timer -= PLAYER_SHIELD_REGEN_INTERVAL
                self.shield += 1
        else:
            self._shield_regen_timer = 0.0

        # 換彈進度
        reload_finished = False
        if self.reloading:
            self.reload_timer -= dt
            if self.reload_timer <= 0.0:
                self.reloading = False
                self.reload_timer = 0.0
                cfg = self.weapon_cfg
                wid = self.weapon_id
                if not cfg["infinite_mag"]:
                    mag_cap = self.get_mag_size(wid)
                    if cfg.get("infinite_reserve", True):
                        self.ammo[wid] = mag_cap
                    else:
                        needed = max(0, mag_cap - self.ammo[wid])
                        take = min(needed, self.reserve_ammo.get(wid, 0))
                        self.reserve_ammo[wid] = self.reserve_ammo.get(wid, 0) - take
                        self.ammo[wid] += take
                reload_finished = True

        # 移動向量（斜向正規化）
        if self.dash_timer > 0.0:
            self.dash_timer = max(0.0, self.dash_timer - dt)
            dash_mult = (
                float(self.char_cfg.get("dash_speed_mult", 3.0))
                if self.skill_dash_active
                else PLAYER_DASH_SPEED_MULT
            )
            speed = PLAYER_SPEED * self.move_speed_mult * dash_mult
            self.vx = self.dash_dir_x * speed
            self.vy = self.dash_dir_y * speed
            self.is_moving = True
            if self.dash_timer <= 0.0:
                self.skill_dash_active = False
                if self.char_id == "gunmu":
                    self.post_dash_ghost_timer = float(self.char_cfg.get("ghost_dash_grace", 0.4))
        else:
            mag = math.hypot(move_x, move_y)
            if mag > 1e-4:
                nx = move_x / mag
                ny = move_y / mag
                self.move_dir_x = nx
                self.move_dir_y = ny
                walk_speed = PLAYER_SPEED * self.move_speed_mult
                self.vx = nx * walk_speed
                self.vy = ny * walk_speed
                self.is_moving = True
            else:
                self.vx = 0.0
                self.vy = 0.0
                self.is_moving = False

        # 軸分離牆壁碰撞
        _move_with_slide(self, self.vx * dt, self.vy * dt, is_solid_rect)

        if self.is_moving:
            self.anim_time += dt * 8.0
            self.still_timer = 0.0
        else:
            self.anim_time = 0.0
            self.still_timer += dt

        return reload_finished

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        # 棍母偶爾閃爍消失 1-2 幀（純視覺詭異感）
        is_gunmu = self.char_id == "gunmu"
        gunmu_flicker_hide = (
            is_gunmu
            and not self.is_stealthed
            and self.hit_flash_timer <= 0.0
            and int(self.flicker_timer * 60.0) % 137 in (0, 1)
        )

        if not self.is_stealthed:
            shadow_rect = pygame.Rect(sx - 5, sy + 4, 10, 4)
            pygame.draw.ellipse(surf, COLORS["shadow"], shadow_rect)

        if is_gunmu:
            frame = int(self.anim_time) % 2 if self.is_moving else (int(self.flicker_timer * 2.5) % 2)
            sprite_name = f"player_gunmu_{frame}"
        elif self.is_moving:
            frame = int(self.anim_time) % 2
            sprite_name = f"player_walk_{frame}"
        else:
            sprite_name = "player_idle"

        flash = self.is_dashing or self.hit_flash_timer > 0.0
        body_surf = sprites.get(
            sprite_name,
            flip=self.facing_left,
            flash=flash,
        )
        if not flash and not is_gunmu:
            cache_key = (sprite_name, self.facing_left)
            cached = self._tint_cache.get(cache_key)
            if cached is None:
                cached = tint_surface(body_surf, self.char_cfg.get("tint_color", (255, 255, 255)))
                self._tint_cache[cache_key] = cached
            body_surf = cached

        # 雙持火力發光提示圈
        if self.skill_id == "dual_fire" and self.skill_buff_timer > 0.0:
            pulse = int(11 + 2 * math.sin(pygame.time.get_ticks() * 0.02))
            aura = pygame.Surface((pulse * 2 + 4, pulse * 2 + 4), pygame.SRCALPHA)
            c = pulse + 2
            pygame.draw.circle(aura, (*self.char_cfg["accent_color"], 75), (c, c), pulse, 2)
            surf.blit(aura, (sx - c, sy - c))

        body_rect = body_surf.get_rect(center=(sx, sy - 2))
        if self.is_stealthed:
            # 不可觀測：褪成半透明虛線空心框
            ghost_surf = body_surf.copy()
            ghost_surf.set_alpha(48)
            surf.blit(ghost_surf, body_rect)
            accent = self.char_cfg.get("accent_color", (182, 198, 214))
            dash_surf = pygame.Surface((16, 18), pygame.SRCALPHA)
            col_a = (*accent, 145)
            for dx_p in (0, 4, 8, 12):
                pygame.draw.line(dash_surf, col_a, (dx_p, 0), (min(15, dx_p + 1), 0), 1)
                pygame.draw.line(dash_surf, col_a, (dx_p, 17), (min(15, dx_p + 1), 17), 1)
            for dy_p in (2, 6, 10, 14):
                pygame.draw.line(dash_surf, col_a, (0, dy_p), (0, min(17, dy_p + 1)), 1)
                pygame.draw.line(dash_surf, col_a, (15, dy_p), (15, min(17, dy_p + 1)), 1)
            surf.blit(dash_surf, (sx - 8, sy - 11))
        elif not gunmu_flicker_hide:
            if self.is_transparent_passive:
                ghost_surf = body_surf.copy()
                ghost_surf.set_alpha(135)
                surf.blit(ghost_surf, body_rect)
            else:
                surf.blit(body_surf, body_rect)

        # 棍母頭頂極小像素 '?'
        if is_gunmu and not gunmu_flicker_hide:
            qc = (224, 236, 248) if not self.is_stealthed else (182, 198, 214)
            qx, qy = sx - 1, sy - 16
            for px_off, py_off in ((0, 0), (1, 0), (2, 1), (1, 2), (1, 4)):
                surf.set_at((qx + px_off, qy + py_off), qc) if (
                    0 <= qx + px_off < surf.get_width() and 0 <= qy + py_off < surf.get_height()
                ) else None

        # 手持武器
        weapon_sprite_name = f"weapon_{self.weapon_id}"
        if sprites.has(weapon_sprite_name):
            angle_deg = math.degrees(self.aim_angle)
            flip_v = abs(angle_deg) > 90.0
            w_surf = sprites.get(weapon_sprite_name)
            if flip_v:
                w_surf = pygame.transform.flip(w_surf, False, True)
            rotated = pygame.transform.rotate(w_surf, -angle_deg)
            recoil = -2.0 if self.recoil_timer > 0.0 else 0.0
            orbit = 6.5 + recoil
            wx = sx + math.cos(self.aim_angle) * orbit
            wy = (sy - 1) + math.sin(self.aim_angle) * orbit
            w_rect = rotated.get_rect(center=(int(round(wx)), int(round(wy))))
            surf.blit(rotated, w_rect)

        # 《孔子的論語》環繞竹簡
        if self.bamboo_slips_timer > 0.0 and self.bamboo_slips_count > 0:
            for i in range(self.bamboo_slips_count):
                ang = self.bamboo_slips_angle + i * (math.tau / self.bamboo_slips_count)
                bx_s = int(round(sx + math.cos(ang) * CONFUCIUS_SLIP_ORBIT_RADIUS))
                by_s = int(round(sy - 1 + math.sin(ang) * CONFUCIUS_SLIP_ORBIT_RADIUS))
                pygame.draw.rect(surf, (222, 198, 128), (bx_s - 2, by_s - 5, 4, 10))
                pygame.draw.rect(surf, (132, 102, 54), (bx_s - 2, by_s - 5, 4, 10), 1)
                pygame.draw.line(surf, (255, 212, 94), (bx_s, by_s - 3), (bx_s, by_s + 3), 1)

        # 換彈中於角色頭頂顯示換彈條
        if self.reloading:
            bw, bh = 18, 3
            bx = sx - bw // 2
            by = sy - 14
            pygame.draw.rect(surf, COLORS["reload_bg"], (bx, by, bw, bh))
            fw = int(round(bw * self.reload_progress))
            if fw > 0:
                pygame.draw.rect(surf, COLORS["reload_fill"], (bx, by, fw, bh))
            pygame.draw.rect(surf, COLORS["panel_border"], (bx, by, bw, bh), 1)


# ==============================================================================
# 小怪（3 種：charger, shooter, spreader）
# ==============================================================================
class Enemy:
    """小怪實體：簡易追蹤／保持距離 AI、撞牆滑動、受擊閃白與擊退。"""

    def __init__(
        self,
        enemy_type: str,
        x: float,
        y: float,
        hp_mult: float = 1.0,
        speed_mult: float = 1.0,
        bullet_speed_mult: float = 1.0,
        damage_bonus: int = 0,
    ) -> None:
        if enemy_type not in ENEMIES:
            raise ValueError(f"未知的敵人類型：{enemy_type}")
        cfg = ENEMIES[enemy_type]
        self.enemy_type = enemy_type
        self.cfg = cfg

        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.kb_vx = 0.0
        self.kb_vy = 0.0

        self.speed_mult = float(speed_mult)
        self.bullet_speed_mult = float(bullet_speed_mult)

        self.hitbox_size = int(cfg["hitbox_size"])
        self.max_hp = max(1, int(round(int(cfg["hp"]) * hp_mult)))
        self.hp = self.max_hp
        self.damage_bonus = max(0, int(damage_bonus))
        self.contact_damage = int(cfg["contact_damage"]) + self.damage_bonus
        base_b_dmg = int(cfg["bullet_damage"])
        self.bullet_damage = base_b_dmg + self.damage_bonus if base_b_dmg > 0 else 0

        self.facing_left = False
        self.anim_time = random.uniform(0.0, 2.0)
        self.hit_flash_timer = 0.0
        self.alive = True

        # 射手／散射怪攻擊冷卻
        base_cd = float(cfg["attack_cooldown"])
        self.attack_timer = random.uniform(0.35, max(0.4, base_cd))

        # 衝鋒怪狀態
        self.charge_state = "chase"  # chase / windup / dash
        self.charge_timer = 0.0
        self.charge_cooldown_timer = random.uniform(0.3, 1.0)
        self.charge_dir_x = 0.0
        self.charge_dir_y = 0.0

        # 緩速狀態
        self.slow_timer = 0.0
        self.slow_factor = 1.0
        # M9 醉意／眩暈／智標記
        self.drunk = 0
        self.stun_timer = 0.0
        self.overdrunk_cd = 0.0
        self.zhi_mark_timer = 0.0

    @property
    def rect(self) -> pygame.Rect:
        half = self.hitbox_size * 0.5
        return pygame.Rect(
            int(round(self.x - half)),
            int(round(self.y - half)),
            self.hitbox_size,
            self.hitbox_size,
        )

    def add_drunk(self, amount: int) -> bool:
        """增加醉意值；達到門檻且非冷卻期則觸發過醉眩暈並回傳 True。"""
        if amount <= 0 or not self.alive:
            return False
        self.drunk = min(WINE_DRUNK_DISPLAY_CAP, self.drunk + int(amount))
        if self.drunk >= WINE_ENEMY_DRUNK_THRESHOLD and self.overdrunk_cd <= 0.0:
            self.drunk = 0
            self.stun_timer = WINE_STUN_DURATION
            self.overdrunk_cd = WINE_OVERDRUNK_COOLDOWN
            return True
        return False

    def apply_slow(self, factor: float, duration: float) -> None:
        """套用緩速效果（保留較強緩速倍率並延長剩餘時間）。"""
        if duration <= 0.0 or factor >= 1.0:
            return
        clamped = max(0.0, float(factor))
        self.slow_factor = min(self.slow_factor, clamped) if self.slow_timer > 0.0 else clamped
        self.slow_timer = max(self.slow_timer, float(duration))

    def take_damage(self, amount: int, kb_x: float = 0.0, kb_y: float = 0.0) -> bool:
        """受到傷害並附加擊退與閃白；若死亡則回傳 True。"""
        if not self.alive or amount <= 0:
            return False
        self.hp -= amount
        self.hit_flash_timer = HIT_FLASH_DURATION
        self.kb_vx += kb_x
        self.kb_vy += kb_y
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False

    def update(
        self,
        dt: float,
        player_x: float,
        player_y: float,
        is_solid_rect: SolidCheck,
        target_visible: bool = True,
    ) -> list[Bullet]:
        """更新敵人 AI 與位移，回傳本幀新發射的敵方子彈列表。"""
        if not self.alive:
            return []

        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.slow_timer > 0.0:
            self.slow_timer = max(0.0, self.slow_timer - dt)
            if self.slow_timer <= 0.0:
                self.slow_factor = 1.0
        if self.overdrunk_cd > 0.0:
            self.overdrunk_cd = max(0.0, self.overdrunk_cd - dt)
        if self.zhi_mark_timer > 0.0:
            self.zhi_mark_timer = max(0.0, self.zhi_mark_timer - dt)
        if self.stun_timer > 0.0:
            self.stun_timer = max(0.0, self.stun_timer - dt)
            self.vx = 0.0
            self.vy = 0.0
            kb_drag = max(0.0, 1.0 - 11.0 * dt)
            _move_with_slide(self, self.kb_vx * dt, self.kb_vy * dt, is_solid_rect)
            self.kb_vx *= kb_drag
            self.kb_vy *= kb_drag
            self.anim_time += dt * 2.5
            return []

        if not target_visible:
            # 目標不可觀測：短暫丟失仇恨、停止鎖定射擊並緩慢衰減擊退
            self.vx = 0.0
            self.vy = 0.0
            if self.enemy_type == "charger" and self.charge_state != "dash":
                self.charge_state = "chase"
            kb_drag = max(0.0, 1.0 - 11.0 * dt)
            _move_with_slide(self, self.kb_vx * dt, self.kb_vy * dt, is_solid_rect)
            self.kb_vx *= kb_drag
            self.kb_vy *= kb_drag
            self.anim_time += dt * 2.0
            return []

        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.hypot(dx, dy)
        nx = dx / dist if dist > 1e-4 else 1.0
        ny = dy / dist if dist > 1e-4 else 0.0
        self.facing_left = dx < 0.0

        bullets: list[Bullet] = []
        speed = float(self.cfg["speed"]) * self.speed_mult * self.slow_factor

        if self.enemy_type == "charger":
            if self.charge_cooldown_timer > 0.0:
                self.charge_cooldown_timer = max(0.0, self.charge_cooldown_timer - dt)

            if self.charge_state == "chase":
                self.vx = nx * speed
                self.vy = ny * speed
                if (
                    dist <= float(self.cfg["charge_trigger_dist"])
                    and self.charge_cooldown_timer <= 0.0
                ):
                    self.charge_state = "windup"
                    self.charge_timer = float(self.cfg["charge_windup"])
                    self.charge_dir_x = nx
                    self.charge_dir_y = ny
            elif self.charge_state == "windup":
                self.vx = 0.0
                self.vy = 0.0
                self.charge_timer -= dt
                if self.charge_timer <= 0.0:
                    self.charge_state = "dash"
                    self.charge_timer = float(self.cfg["charge_duration"])
            else:  # dash
                cs = float(self.cfg["charge_speed"]) * self.speed_mult * self.slow_factor
                self.vx = self.charge_dir_x * cs
                self.vy = self.charge_dir_y * cs
                self.charge_timer -= dt
                if self.charge_timer <= 0.0:
                    self.charge_state = "chase"
                    self.charge_cooldown_timer = float(self.cfg["charge_cooldown"])
        else:
            # shooter / spreader：保持中距離，定期射擊
            pref = float(self.cfg["preferred_dist"])
            if dist > pref + 16.0:
                self.vx = nx * speed
                self.vy = ny * speed
            elif dist < pref - 22.0:
                self.vx = -nx * speed * 0.85
                self.vy = -ny * speed * 0.85
            else:
                # 緩慢橫移增加走位感
                self.vx = -ny * speed * 0.45
                self.vy = nx * speed * 0.45

            self.attack_timer -= dt
            if self.attack_timer <= 0.0:
                self.attack_timer = float(self.cfg["attack_cooldown"])
                b_speed = float(self.cfg["bullet_speed"]) * self.bullet_speed_mult
                b_dmg = self.bullet_damage
                b_rad = float(self.cfg["bullet_radius"])
                count = int(self.cfg["pellet_count"])
                spread = float(self.cfg["spread_deg"])

                if count <= 1:
                    vectors = pattern_aimed(dx, dy, b_speed, spread_deg=spread)
                    b_sprite = "bullet_enemy_purple"
                else:
                    vectors = pattern_fan(
                        dx, dy, b_speed, count=count, total_angle_deg=spread
                    )
                    b_sprite = "bullet_enemy_red"

                for bvx, bvy in vectors:
                    bullets.append(
                        Bullet(
                            x=self.x + nx * 6.0,
                            y=self.y + ny * 6.0,
                            vx=bvx,
                            vy=bvy,
                            damage=b_dmg,
                            radius=b_rad,
                            sprite_name=b_sprite,
                            from_player=False,
                        )
                    )

        # 套用移動與擊退衰減
        total_dx = (self.vx + self.kb_vx) * dt
        total_dy = (self.vy + self.kb_vy) * dt
        _move_with_slide(self, total_dx, total_dy, is_solid_rect)

        kb_drag = max(0.0, 1.0 - 11.0 * dt)
        self.kb_vx *= kb_drag
        self.kb_vy *= kb_drag
        if abs(self.kb_vx) < 1.0:
            self.kb_vx = 0.0
        if abs(self.kb_vy) < 1.0:
            self.kb_vy = 0.0

        self.anim_time += dt * (9.0 if self.enemy_type == "charger" and self.charge_state == "dash" else 5.0)
        return bullets

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 5, sy + 4, 10, 4))
        if self.slow_timer > 0.0:
            pygame.draw.ellipse(surf, COLORS["slow_frost"], (sx - 7, sy + 2, 14, 6), 1)

        frame = int(self.anim_time) % 2
        sprite_name = f"enemy_{self.enemy_type}_{frame}"
        flash = self.hit_flash_timer > 0.0 or (
            self.enemy_type == "charger"
            and self.charge_state == "windup"
            and int(self.anim_time * 4) % 2 == 0
        )
        img = sprites.get(sprite_name, flip=self.facing_left, flash=flash)
        surf.blit(img, img.get_rect(center=(sx, sy - 1)))

        # M9 醉意條與眩暈／智標記
        if self.drunk > 0:
            dw, dh = 14, 2
            dx_b = sx - dw // 2
            dy_b = sy - 14
            dr = max(0.0, min(1.0, self.drunk / max(1, WINE_ENEMY_DRUNK_THRESHOLD)))
            pygame.draw.rect(surf, COLORS["hp_bg"], (dx_b, dy_b, dw, dh))
            dfw = int(round(dw * dr))
            if dfw > 0:
                pygame.draw.rect(surf, COLORS["drunk_bar"], (dx_b, dy_b, dfw, dh))
        if self.stun_timer > 0.0:
            for si in range(3):
                sa = self.anim_time * 5.0 + si * math.tau / 3.0
                pygame.draw.circle(surf, COLORS["wine_gold"], (int(round(sx + math.cos(sa) * 7)), int(round(sy - 13 + math.sin(sa) * 2))), 1)
        if self.zhi_mark_timer > 0.0:
            pygame.draw.circle(surf, COLORS["confucius_zhi"], (sx, sy - 1), 9, 1)

        # 受傷後顯示簡易頭頂小血條
        if self.hp < self.max_hp:
            bw, bh = 14, 2
            bx = sx - bw // 2
            by = sy - 11
            ratio = max(0.0, min(1.0, self.hp / max(1, self.max_hp)))
            pygame.draw.rect(surf, COLORS["hp_bg"], (bx, by, bw, bh))
            fw = int(round(bw * ratio))
            if fw > 0:
                pygame.draw.rect(surf, COLORS["hp_fill"], (bx, by, fw, bh))


# ==============================================================================
# Boss（雙階段 AI：P1 環彈＋扇彈；P2 加速＋螺旋彈＋預警衝撞）
# ==============================================================================
class Boss:
    """地牢守衛 Boss（32x32），支援樓層難度縮放與雙階段彈幕。"""

    def __init__(
        self,
        x: float,
        y: float,
        hp_mult: float = 1.0,
        speed_mult: float = 1.0,
        bullet_speed_mult: float = 1.0,
        damage_bonus: int = 0,
        attack_rate_mult: float = 1.0,
    ) -> None:
        self.cfg = BOSS_CFG
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.kb_vx = 0.0
        self.kb_vy = 0.0

        self.speed_mult = float(speed_mult)
        self.bullet_speed_mult = float(bullet_speed_mult)
        self.hitbox_size = int(self.cfg["hitbox_size"])
        self.max_hp = max(1, int(round(int(self.cfg["hp"]) * hp_mult)))
        self.hp = self.max_hp
        self.damage_bonus = max(0, int(damage_bonus))
        self.attack_rate_mult = max(0.1, float(attack_rate_mult))
        self.contact_damage = int(self.cfg["contact_damage"]) + self.damage_bonus
        self.dash_damage = int(self.cfg["dash_damage"]) + self.damage_bonus
        self.bullet_damage = int(self.cfg["bullet_damage"]) + self.damage_bonus

        self.phase = 1
        self.phase_flash_timer = 0.0
        self.hit_flash_timer = 0.0
        self.anim_time = 0.0
        self.facing_left = False
        self.alive = True

        # 狀態機：idle / spiral / telegraph / dash
        self.state = "idle"
        self.attack_timer = 1.0
        self.pattern_index = 0

        # 螺旋彈幕計數
        self.spiral_steps_left = 0
        self.spiral_step_timer = 0.0
        self.spiral_tick = 0

        # 紅線預警衝撞
        self.dash_timer = 0.0
        self.dash_dir_x = 1.0
        self.dash_dir_y = 0.0
        # M9 醉意／眩暈／智標記
        self.drunk = 0
        self.stun_timer = 0.0
        self.overdrunk_cd = 0.0
        self.zhi_mark_timer = 0.0

    @property
    def rect(self) -> pygame.Rect:
        half = self.hitbox_size * 0.5
        return pygame.Rect(
            int(round(self.x - half)),
            int(round(self.y - half)),
            self.hitbox_size,
            self.hitbox_size,
        )

    @property
    def current_contact_damage(self) -> int:
        return self.dash_damage if self.state == "dash" else self.contact_damage

    def add_drunk(self, amount: int) -> bool:
        """Boss 增加醉意；達門檻且非冷卻則過醉眩暈並回傳 True。"""
        if amount <= 0 or not self.alive:
            return False
        self.drunk = min(WINE_DRUNK_DISPLAY_CAP, self.drunk + int(amount))
        if self.drunk >= WINE_BOSS_DRUNK_THRESHOLD and self.overdrunk_cd <= 0.0:
            self.drunk = 0
            self.stun_timer = WINE_STUN_DURATION
            self.overdrunk_cd = WINE_OVERDRUNK_COOLDOWN
            return True
        return False

    def take_damage(self, amount: int, kb_x: float = 0.0, kb_y: float = 0.0) -> bool:
        """受到傷害（Boss 抗擊退較強）；於 50% HP 切換 P2。"""
        if not self.alive or amount <= 0:
            return False
        eff = max(1, int(round(amount * (1.18 if getattr(self, "zhi_mark_timer", 0.0) > 0.0 else 1.0))))
        self.hp -= eff
        self.hit_flash_timer = HIT_FLASH_DURATION
        self.kb_vx += kb_x * 0.22
        self.kb_vy += kb_y * 0.22

        if (
            self.phase == 1
            and self.hp > 0
            and self.hp <= self.max_hp * float(self.cfg["phase2_hp_ratio"])
        ):
            self.phase = 2
            self.phase_flash_timer = 0.45
            self.attack_timer = min(self.attack_timer, 0.45)

        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False

    def _spawn_bullets(
        self,
        vectors: list[tuple[float, float]],
        sprite_name: str,
        speed_offset: float = 12.0,
    ) -> list[Bullet]:
        dmg = self.bullet_damage
        rad = float(self.cfg["bullet_radius"])
        out: list[Bullet] = []
        for vx, vy in vectors:
            mag = math.hypot(vx, vy) or 1.0
            out.append(
                Bullet(
                    x=self.x + (vx / mag) * speed_offset,
                    y=self.y + (vy / mag) * speed_offset,
                    vx=vx,
                    vy=vy,
                    damage=dmg,
                    radius=rad,
                    sprite_name=sprite_name,
                    from_player=False,
                )
            )
        return out

    def update(
        self,
        dt: float,
        player_x: float,
        player_y: float,
        is_solid_rect: SolidCheck,
    ) -> list[Bullet]:
        if not self.alive:
            return []

        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)
        if self.phase_flash_timer > 0.0:
            self.phase_flash_timer = max(0.0, self.phase_flash_timer - dt)
        if self.overdrunk_cd > 0.0:
            self.overdrunk_cd = max(0.0, self.overdrunk_cd - dt)
        if self.zhi_mark_timer > 0.0:
            self.zhi_mark_timer = max(0.0, self.zhi_mark_timer - dt)
        if self.stun_timer > 0.0:
            self.stun_timer = max(0.0, self.stun_timer - dt)
            self.vx = 0.0
            self.vy = 0.0
            self.anim_time += dt * 2.5
            return []

        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.hypot(dx, dy)
        nx = dx / dist if dist > 1e-4 else 1.0
        ny = dy / dist if dist > 1e-4 else 0.0
        self.facing_left = dx < 0.0

        bullets: list[Bullet] = []
        base_speed = float(self.cfg["speed"]) * self.speed_mult
        if self.phase == 2:
            base_speed *= 1.15

        if self.state == "spiral":
            self.vx = nx * base_speed * 0.35
            self.vy = ny * base_speed * 0.35
            self.spiral_step_timer -= dt
            if self.spiral_step_timer <= 0.0 and self.spiral_steps_left > 0:
                self.spiral_step_timer = float(self.cfg["spiral_step_interval"]) / self.attack_rate_mult
                self.spiral_steps_left -= 1
                vecs = pattern_spiral(
                    speed=float(self.cfg["spiral_speed"]) * self.bullet_speed_mult,
                    count=int(self.cfg["spiral_count"]),
                    tick=self.spiral_tick,
                    spin_rate=float(self.cfg["spiral_spin_rate"]) * 2.2,
                )
                self.spiral_tick += 1
                bullets.extend(self._spawn_bullets(vecs, "bullet_boss_spiral"))
            if self.spiral_steps_left <= 0:
                self.state = "idle"
                self.attack_timer = float(self.cfg["attack_cooldown_p2"]) * 0.85 / self.attack_rate_mult

        elif self.state == "telegraph":
            self.vx = 0.0
            self.vy = 0.0
            self.dash_timer -= dt
            if self.dash_timer <= 0.0:
                self.state = "dash"
                self.dash_timer = float(self.cfg["dash_duration"])

        elif self.state == "dash":
            ds = float(self.cfg["dash_speed"]) * self.speed_mult
            self.vx = self.dash_dir_x * ds
            self.vy = self.dash_dir_y * ds
            self.dash_timer -= dt
            if self.dash_timer <= 0.0:
                self.state = "idle"
                self.attack_timer = float(self.cfg["attack_cooldown_p2"]) * 0.8 / self.attack_rate_mult

        else:  # idle：緩慢逼近與輪替出招
            if dist > 84.0:
                self.vx = nx * base_speed
                self.vy = ny * base_speed
            elif dist < 52.0:
                self.vx = -nx * base_speed * 0.65
                self.vy = -ny * base_speed * 0.65
            else:
                self.vx = -ny * base_speed * 0.55
                self.vy = nx * base_speed * 0.55

            self.attack_timer -= dt
            if self.attack_timer <= 0.0:
                if self.phase == 1:
                    if self.pattern_index % 2 == 0:
                        vecs = pattern_ring(
                            speed=float(self.cfg["ring_speed"]) * self.bullet_speed_mult,
                            count=int(self.cfg["ring_count"]),
                            phase_rad=self.pattern_index * 0.25,
                        )
                        bullets.extend(self._spawn_bullets(vecs, "bullet_boss_ring"))
                    else:
                        vecs = pattern_fan(
                            dx,
                            dy,
                            speed=float(self.cfg["fan_speed"]) * self.bullet_speed_mult,
                            count=int(self.cfg["fan_count"]),
                            total_angle_deg=float(self.cfg["fan_angle_deg"]),
                        )
                        bullets.extend(self._spawn_bullets(vecs, "bullet_boss_fan"))
                    self.pattern_index += 1
                    self.attack_timer = float(self.cfg["attack_cooldown_p1"]) / self.attack_rate_mult
                else:
                    # P2 攻速 +30%，輪替：環彈 -> 螺旋彈 -> 扇彈 -> 紅線預警衝撞
                    choice = self.pattern_index % 4
                    self.pattern_index += 1
                    if choice == 0:
                        vecs = pattern_ring(
                            speed=float(self.cfg["ring_speed"]) * self.bullet_speed_mult * 1.08,
                            count=int(self.cfg["ring_count"]) + 2,
                            phase_rad=self.pattern_index * 0.3,
                        )
                        bullets.extend(self._spawn_bullets(vecs, "bullet_boss_ring"))
                        self.attack_timer = float(self.cfg["attack_cooldown_p2"]) / self.attack_rate_mult
                    elif choice == 1:
                        self.state = "spiral"
                        self.spiral_steps_left = int(self.cfg["spiral_burst_steps"])
                        self.spiral_step_timer = 0.0
                    elif choice == 2:
                        vecs = pattern_fan(
                            dx,
                            dy,
                            speed=float(self.cfg["fan_speed"]) * self.bullet_speed_mult * 1.08,
                            count=int(self.cfg["fan_count"]),
                            total_angle_deg=float(self.cfg["fan_angle_deg"]),
                        )
                        bullets.extend(self._spawn_bullets(vecs, "bullet_boss_fan"))
                        self.attack_timer = float(self.cfg["attack_cooldown_p2"]) / self.attack_rate_mult
                    else:
                        self.state = "telegraph"
                        self.dash_dir_x = nx
                        self.dash_dir_y = ny
                        self.dash_timer = float(self.cfg["dash_telegraph_time"])

        total_dx = (self.vx + self.kb_vx) * dt
        total_dy = (self.vy + self.kb_vy) * dt
        _move_with_slide(self, total_dx, total_dy, is_solid_rect)

        kb_drag = max(0.0, 1.0 - 10.0 * dt)
        self.kb_vx *= kb_drag
        self.kb_vy *= kb_drag
        if abs(self.kb_vx) < 1.0:
            self.kb_vx = 0.0
        if abs(self.kb_vy) < 1.0:
            self.kb_vy = 0.0

        self.anim_time += dt * (6.5 if self.phase == 2 else 4.0)
        return bullets

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        # P2 衝撞紅線預警
        if self.state == "telegraph":
            ex = int(round(sx + self.dash_dir_x * 165))
            ey = int(round(sy + self.dash_dir_y * 165))
            blink = int(self.anim_time * 10) % 2 == 0
            line_col = (255, 210, 120) if blink else COLORS["boss_telegraph"]
            pygame.draw.line(surf, line_col, (sx, sy), (ex, ey), 2)

        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 12, sy + 10, 24, 7))

        frame = int(self.anim_time) % 2
        sprite_name = f"boss_{frame}"
        flash = self.hit_flash_timer > 0.0 or (
            self.phase_flash_timer > 0.0 and int(self.phase_flash_timer * 20) % 2 == 0
        )
        img = sprites.get(sprite_name, flip=self.facing_left, flash=flash)
        surf.blit(img, img.get_rect(center=(sx, sy - 2)))
        if self.zhi_mark_timer > 0.0:
            pygame.draw.circle(surf, COLORS["confucius_zhi"], (sx, sy - 2), 18, 1)
        if self.stun_timer > 0.0:
            for si in range(3):
                sa = self.anim_time * 5.0 + si * math.tau / 3.0
                pygame.draw.circle(surf, COLORS["wine_gold"], (int(round(sx + math.cos(sa) * 12)), int(round(sy - 19 + math.sin(sa) * 4))), 2)


# ==============================================================================
# 互動物件與掉落物：Chest, Portal, Pickup
# ==============================================================================
class Chest:
    """寶箱房寶箱：按 E 開啟，回復生命並補滿護盾（滿血則提升護盾上限 +1）。"""

    def __init__(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        self.opened = False

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 7, sy + 4, 14, 5))
        name = "chest_open" if self.opened else "chest_closed"
        img = sprites.get(name)
        surf.blit(img, img.get_rect(center=(sx, sy)))


class Portal:
    """擊敗 Boss 後出現的傳送門：按 E 進入選天賦／下一層。"""

    def __init__(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        self.anim_time = 0.0

    def update(self, dt: float) -> None:
        self.anim_time += dt * 5.0

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        frame = int(self.anim_time) % 2
        img = sprites.get(f"portal_{frame}")
        surf.blit(img, img.get_rect(center=(sx, sy)))


class Pickup:
    """掉落物：回血球（hp）、護盾片（shield）、備彈包（ammo）與金幣（coin）。"""

    def __init__(self, kind: str, x: float, y: float, value: int = 3) -> None:
        self.kind = kind  # "hp" / "shield" / "ammo" / "coin"
        self.x = float(x)
        self.y = float(y)
        self.value = int(value)
        self.anim_time = random.uniform(0.0, math.tau)
        self.alive = True

    def update(self, dt: float, px: float, py: float, pull_allowed: bool = True) -> None:
        if not self.alive:
            return
        self.anim_time += dt * 5.0
        if not pull_allowed:
            return
        dx = px - self.x
        dy = py - self.y
        dist = math.hypot(dx, dy)
        if self.kind == "coin":
            pull_radius = COIN_PICKUP_PULL_RADIUS
            pull_speed = COIN_PICKUP_PULL_SPEED
        elif self.kind == "ammo":
            pull_radius = AMMO_PICKUP_PULL_RADIUS
            pull_speed = 125.0
        else:
            pull_radius = 44.0
            pull_speed = 125.0
        if 1e-4 < dist < pull_radius:
            pull = pull_speed * dt
            self.x += (dx / dist) * pull
            self.y += (dy / dist) * pull

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        bob = math.sin(self.anim_time) * 2.0
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y + bob))
        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 4, int(round(self.y - cam_y)) + 4, 8, 3))
        if self.kind == "hp":
            sprite_name = "pickup_hp"
        elif self.kind == "shield":
            sprite_name = "pickup_shield"
        elif self.kind == "coin":
            sprite_name = "pickup_coin"
        else:
            sprite_name = "pickup_ammo"
        img = sprites.get(sprite_name)
        surf.blit(img, img.get_rect(center=(sx, sy)))


def spawn_coin_burst(
    pickups: list[Pickup],
    x: float,
    y: float,
    total_amount: int,
    orb_count: int = 1,
    spread_radius: float = 16.0,
) -> None:
    """將 total_amount 枚金幣拆成 orb_count 顆散落於 (x, y) 周圍。"""
    total = int(total_amount)
    if total <= 0:
        return
    n = max(1, min(int(orb_count), total))
    base_val, rem = divmod(total, n)
    for i in range(n):
        val = base_val + (1 if i < rem else 0)
        if n == 1:
            ox, oy = 0.0, 0.0
        else:
            ang = (math.tau * i / n) + random.uniform(-0.25, 0.25)
            dist = random.uniform(spread_radius * 0.45, spread_radius)
            ox = math.cos(ang) * dist
            oy = math.sin(ang) * dist
        pickups.append(Pickup("coin", x + ox, y + oy, value=val))


class ShopItem:
    """商店房商品展示與購買狀態。"""

    def __init__(
        self,
        item_id: str,
        name: str,
        desc: str,
        price: int,
        x: float,
        y: float,
        sprite_name: str,
        color: tuple[int, int, int],
        effect: dict[str, Any],
    ) -> None:
        self.item_id = item_id
        self.name = name
        self.desc = desc
        self.price = int(price)
        self.x = float(x)
        self.y = float(y)
        self.sprite_name = sprite_name
        self.color = color
        self.effect = effect
        self.purchased = False
        self.anim_time = random.uniform(0.0, math.tau)

    def update(self, dt: float) -> None:
        if not self.purchased:
            self.anim_time += dt * 4.0

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        font_sm: pygame.font.Font,
        cam_x: float,
        cam_y: float,
        draw_text: bool = True,
    ) -> None:
        if self.purchased:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        # 底座光圈與陰影
        pygame.draw.ellipse(surf, COLORS["panel_bg"], (sx - 12, sy + 2, 24, 9))
        pygame.draw.ellipse(surf, self.color, (sx - 12, sy + 2, 24, 9), 1)

        bob = math.sin(self.anim_time) * 2.0
        img = sprites.get(self.sprite_name)
        surf.blit(img, img.get_rect(center=(sx, int(round(sy - 4 + bob)))))

        if not draw_text:
            return
        # 地上名稱與價格（直接繪製於傳入畫布時的降級相容路徑）
        name_lbl = font_sm.render(self.name, True, COLORS["text"])
        price_lbl = font_sm.render(f"{self.price}G", True, COLORS["text_gold"])
        nr = name_lbl.get_rect(center=(sx, sy + 18))
        pr = price_lbl.get_rect(center=(sx, sy + 29))
        surf.blit(font_sm.render(self.name, True, COLORS["bg"]), nr.move(1, 1))
        surf.blit(name_lbl, nr)
        surf.blit(font_sm.render(f"{self.price}G", True, COLORS["bg"]), pr.move(1, 1))
        surf.blit(price_lbl, pr)


class Crate:
    """可破壞木箱：受子彈或近戰揮砍即碎裂，機率掉落備彈包。"""

    def __init__(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        self.hp = CRATE_HP
        self.hitbox_size = CRATE_HITBOX_SIZE
        self.alive = True

    @property
    def rect(self) -> pygame.Rect:
        half = self.hitbox_size * 0.5
        return pygame.Rect(
            int(round(self.x - half)),
            int(round(self.y - half)),
            self.hitbox_size,
            self.hitbox_size,
        )

    def take_damage(self, amount: int = 1) -> bool:
        if not self.alive or amount <= 0:
            return False
        self.hp -= amount
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 7, sy + 5, 14, 4))
        img = sprites.get("crate")
        surf.blit(img, img.get_rect(center=(sx, sy)))


class WeaponDrop:
    """地面武器掉落（Boss 5% 專屬武器或換下的武器），帶高對比發光提示。"""

    def __init__(self, weapon_id: str, x: float, y: float) -> None:
        self.weapon_id = weapon_id
        self.x = float(x)
        self.y = float(y)
        self.anim_time = 0.0

    @property
    def weapon_cfg(self) -> dict[str, Any]:
        return WEAPONS[self.weapon_id]

    def update(self, dt: float) -> None:
        self.anim_time += dt * 4.5

    def draw(
        self,
        surf: pygame.Surface,
        sprites: SpriteBank,
        cam_x: float,
        cam_y: float,
    ) -> None:
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        pulse = 0.5 + 0.5 * math.sin(self.anim_time * 1.6)
        glow_r = int(round(10 + pulse * 3))
        glow_surf = pygame.Surface((glow_r * 2 + 4, glow_r * 2 + 4), pygame.SRCALPHA)
        center = glow_r + 2
        glow_col = COLORS["weapon_drop_glow"] if self.weapon_cfg.get("exclusive") else COLORS["text_gold"]
        pygame.draw.circle(glow_surf, (*glow_col, int(55 + pulse * 55)), (center, center), glow_r)
        pygame.draw.circle(glow_surf, (*glow_col, int(130 + pulse * 80)), (center, center), max(5, glow_r - 3), 1)
        surf.blit(glow_surf, (sx - center, sy - center))

        bob = math.sin(self.anim_time) * 2.0
        img = sprites.get(f"weapon_{self.weapon_id}")
        surf.blit(img, img.get_rect(center=(sx, int(round(sy - 2 + bob)))))


# ==============================================================================
# 共用工具函式
# ==============================================================================
def _move_with_slide(
    entity: Player | Enemy | Boss,
    dx: float,
    dy: float,
    is_solid_rect: SolidCheck,
) -> None:
    """軸分離移動（先 X 後 Y），斜向貼牆滑動不卡死。"""
    entity.x += dx
    if is_solid_rect(entity.rect):
        entity.x -= dx
        if dx != 0.0:
            step = 1.0 if dx > 0.0 else -1.0
            for _ in range(int(abs(dx)) + 1):
                entity.x += step
                if is_solid_rect(entity.rect):
                    entity.x -= step
                    break

    entity.y += dy
    if is_solid_rect(entity.rect):
        entity.y -= dy
        if dy != 0.0:
            step = 1.0 if dy > 0.0 else -1.0
            for _ in range(int(abs(dy)) + 1):
                entity.y += step
                if is_solid_rect(entity.rect):
                    entity.y -= step
                    break


def spawn_burst_particles(
    particles: list[Particle],
    x: float,
    y: float,
    color: tuple[int, int, int],
    count: int = 6,
    speed_min: float = 35.0,
    speed_max: float = 95.0,
    life: float = 0.25,
    size: int = 2,
) -> None:
    """產生一小群爆裂／火花粒子並維持總上限。"""
    for _ in range(count):
        ang = random.uniform(0.0, math.tau)
        spd = random.uniform(speed_min, speed_max)
        particles.append(
            Particle(
                x=x,
                y=y,
                vx=math.cos(ang) * spd,
                vy=math.sin(ang) * spd,
                life=life * random.uniform(0.65, 1.2),
                color=color,
                size=size,
            )
        )
    if len(particles) > PARTICLE_MAX_COUNT:
        del particles[: len(particles) - PARTICLE_MAX_COUNT]
