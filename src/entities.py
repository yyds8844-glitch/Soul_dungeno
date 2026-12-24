"""遊戲實體定義（M2：Player, Bullet, SlashFX, Enemy, Particle, FloatingText）。"""

from __future__ import annotations

import math
import random
from typing import Any, Callable

import pygame

from src.config import (
    BULLET_MAX_LIFETIME,
    COLORS,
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
    PLAYER_SHIELD_REGEN_DELAY,
    PLAYER_SHIELD_REGEN_INTERVAL,
    PLAYER_SPEED,
    SLASH_DURATION,
    WEAPON_ORDER,
    WEAPONS,
    check_melee_arc,
    pattern_aimed,
    pattern_fan,
    pattern_ring,
    pattern_spiral,
    BOSS_CFG,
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

        self.x += self.vx * dt
        self.y += self.vy * dt
        if is_solid_rect(self.rect):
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
class Player:
    """玩家角色：移動、牆壁軸分離碰撞、瞄準、衝刺、護盾回復與 4 把武器攻擊。"""

    def __init__(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0

        self.hitbox_w = PLAYER_HITBOX_W
        self.hitbox_h = PLAYER_HITBOX_H

        # 生命與護盾
        self.max_hp = PLAYER_MAX_HP
        self.hp = self.max_hp
        self.max_shield = PLAYER_MAX_SHIELD
        self.shield = self.max_shield
        self.time_since_hurt = PLAYER_SHIELD_REGEN_DELAY
        self._shield_regen_timer = 0.0
        self.hurt_iframes = 0.0
        self.hit_flash_timer = 0.0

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

        # 武器狀態（初始全持有，1-4 / 滾輪切換）
        self.weapon_index = 0
        self.ammo: dict[str, int] = {
            wid: int(WEAPONS[wid]["mag_size"])
            for wid in WEAPON_ORDER
            if not WEAPONS[wid]["infinite_mag"]
        }
        self.reloading = False
        self.reload_timer = 0.0
        self.reload_duration = 0.0
        self.reload_time_mult = 1.0
        self.fire_rate_mult = 1.0
        self.extra_bullets = 0
        self.melee_radius_mult = 1.0
        self.attack_cooldown = 0.0
        self.recoil_timer = 0.0
        self.perk_counts: dict[str, int] = {}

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
        return WEAPON_ORDER[self.weapon_index]

    @property
    def weapon_cfg(self) -> dict[str, Any]:
        return WEAPONS[self.weapon_id]

    @property
    def is_dashing(self) -> bool:
        return self.dash_timer > 0.0

    @property
    def is_invincible(self) -> bool:
        return self.dash_timer > 0.0 or self.hurt_iframes > 0.0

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

    def switch_weapon(self, index: int) -> bool:
        """切換至指定武器索引；切槍會中斷目前換彈進度。"""
        target = index % len(WEAPON_ORDER)
        if target == self.weapon_index:
            return False
        self.weapon_index = target
        self.reloading = False
        self.reload_timer = 0.0
        self.reload_duration = 0.0
        self.attack_cooldown = 0.0
        return True

    def cycle_weapon(self, delta: int) -> bool:
        if delta == 0:
            return False
        return self.switch_weapon(self.weapon_index + delta)

    def start_reload(self) -> bool:
        cfg = self.weapon_cfg
        if cfg["infinite_mag"] or self.reloading:
            return False
        wid = self.weapon_id
        if self.ammo[wid] >= cfg["mag_size"]:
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

    def try_attack(self) -> tuple[list[Bullet], SlashFX | None, str | None]:
        """嘗試攻擊；回傳 (新子彈列表, 近戰揮砍或 None, 音效名稱或 None)。"""
        if self.reloading or self.attack_cooldown > 0.0:
            return [], None, None

        cfg = self.weapon_cfg
        wid = self.weapon_id
        cd = float(cfg["cooldown"]) / max(0.1, self.fire_rate_mult)

        if cfg["is_melee"]:
            self.attack_cooldown = cd
            self.recoil_timer = 0.09
            slash = SlashFX(
                x=self.x,
                y=self.y,
                aim_angle=self.aim_angle,
                radius=float(cfg["melee_radius"]) * self.melee_radius_mult,
                half_arc_deg=float(cfg["half_arc_deg"]),
                damage=int(cfg["damage"]),
                heal_chance=float(cfg["heal_chance"]),
                heal_amount=int(cfg["heal_amount"]),
                duration=float(cfg["slash_duration"]),
            )
            return [], slash, cfg.get("shoot_sfx")

        # 槍械：檢查彈匣
        if self.ammo[wid] <= 0:
            self.start_reload()
            return [], None, None

        self.ammo[wid] -= 1
        self.attack_cooldown = cd
        self.recoil_timer = 0.07

        dx = math.cos(self.aim_angle)
        dy = math.sin(self.aim_angle)
        muzzle_x = self.x + dx * 10.0
        muzzle_y = self.y + dy * 10.0
        speed = float(cfg["bullet_speed"])
        base_count = int(cfg["bullet_count"])
        count = base_count + self.extra_bullets
        spread = float(cfg["spread_deg"])

        if count <= 1:
            vectors = pattern_aimed(dx, dy, speed, spread_deg=spread)
        elif wid == "rifle" and self.extra_bullets > 0:
            # 步槍額外彈頭帶微幅扇形，同時保留隨機散佈感
            vectors = pattern_fan(
                dx, dy, speed, count=count, total_angle_deg=min(42.0, 6.0 * count)
            )
        else:
            total_angle = spread if base_count > 1 else min(48.0, 9.0 * (count - 1))
            if base_count > 1 and self.extra_bullets > 0:
                total_angle = min(72.0, spread + 5.0 * self.extra_bullets)
            vectors = pattern_fan(dx, dy, speed, count=count, total_angle_deg=total_angle)

        sprite_name = f"bullet_{wid}"
        bullets = [
            Bullet(
                x=muzzle_x,
                y=muzzle_y,
                vx=bvx,
                vy=bvy,
                damage=int(cfg["damage"]),
                radius=float(cfg["bullet_radius"]),
                sprite_name=sprite_name,
                from_player=True,
            )
            for bvx, bvy in vectors
        ]

        # 彈匣歸零自動觸發換彈
        if self.ammo[wid] <= 0:
            self.start_reload()

        return bullets, None, cfg.get("shoot_sfx")

    def heal(self, amount: int) -> int:
        if amount <= 0:
            return 0
        before = self.hp
        self.hp = min(self.max_hp, self.hp + amount)
        return self.hp - before

    def apply_perk(self, perk: dict[str, Any]) -> None:
        """套用 3 選 1 天賦效果至玩家屬性（可重複疊加）。"""
        effect = perk.get("effect", {})
        if "max_hp_bonus" in effect:
            self.max_hp += int(effect["max_hp_bonus"])
        if "heal_amount" in effect:
            self.heal(int(effect["heal_amount"]))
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
        if "max_shield_bonus" in effect:
            self.max_shield += int(effect["max_shield_bonus"])
        if effect.get("refill_shield"):
            self.shield = self.max_shield
        pid = str(perk.get("id", "unknown"))
        self.perk_counts[pid] = self.perk_counts.get(pid, 0) + 1

    def take_damage(self, amount: int) -> bool:
        """受傷先扣護盾再扣血量；無敵中回傳 False。"""
        if amount <= 0 or self.is_invincible:
            return False

        self.time_since_hurt = 0.0
        self._shield_regen_timer = 0.0
        self.hurt_iframes = PLAYER_HURT_IFRAMES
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
        if self.attack_cooldown > 0.0:
            self.attack_cooldown = max(0.0, self.attack_cooldown - dt)
        if self.recoil_timer > 0.0:
            self.recoil_timer = max(0.0, self.recoil_timer - dt)

        # 護盾脫戰回復（未受傷 3 秒後每秒回復 1 點）
        self.time_since_hurt += dt
        if (
            self.shield < self.max_shield
            and self.time_since_hurt >= PLAYER_SHIELD_REGEN_DELAY
        ):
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
                if not cfg["infinite_mag"]:
                    self.ammo[self.weapon_id] = int(cfg["mag_size"])
                reload_finished = True

        # 移動向量（斜向正規化）
        if self.dash_timer > 0.0:
            self.dash_timer = max(0.0, self.dash_timer - dt)
            speed = PLAYER_SPEED * PLAYER_DASH_SPEED_MULT
            self.vx = self.dash_dir_x * speed
            self.vy = self.dash_dir_y * speed
            self.is_moving = True
        else:
            mag = math.hypot(move_x, move_y)
            if mag > 1e-4:
                nx = move_x / mag
                ny = move_y / mag
                self.move_dir_x = nx
                self.move_dir_y = ny
                self.vx = nx * PLAYER_SPEED
                self.vy = ny * PLAYER_SPEED
                self.is_moving = True
            else:
                self.vx = 0.0
                self.vy = 0.0
                self.is_moving = False

        # 軸分離牆壁碰撞
        _move_with_slide(self, self.vx * dt, self.vy * dt, is_solid_rect)

        if self.is_moving:
            self.anim_time += dt * 8.0
        else:
            self.anim_time = 0.0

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

        shadow_rect = pygame.Rect(sx - 5, sy + 4, 10, 4)
        pygame.draw.ellipse(surf, COLORS["shadow"], shadow_rect)

        if self.is_moving:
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
        body_rect = body_surf.get_rect(center=(sx, sy - 2))
        surf.blit(body_surf, body_rect)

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
        self.contact_damage = int(cfg["contact_damage"])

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

    @property
    def rect(self) -> pygame.Rect:
        half = self.hitbox_size * 0.5
        return pygame.Rect(
            int(round(self.x - half)),
            int(round(self.y - half)),
            self.hitbox_size,
            self.hitbox_size,
        )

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
    ) -> list[Bullet]:
        """更新敵人 AI 與位移，回傳本幀新發射的敵方子彈列表。"""
        if not self.alive:
            return []

        if self.hit_flash_timer > 0.0:
            self.hit_flash_timer = max(0.0, self.hit_flash_timer - dt)

        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.hypot(dx, dy)
        nx = dx / dist if dist > 1e-4 else 1.0
        ny = dy / dist if dist > 1e-4 else 0.0
        self.facing_left = dx < 0.0

        bullets: list[Bullet] = []
        speed = float(self.cfg["speed"]) * self.speed_mult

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
                cs = float(self.cfg["charge_speed"]) * self.speed_mult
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
                b_dmg = int(self.cfg["bullet_damage"])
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

        frame = int(self.anim_time) % 2
        sprite_name = f"enemy_{self.enemy_type}_{frame}"
        flash = self.hit_flash_timer > 0.0 or (
            self.enemy_type == "charger"
            and self.charge_state == "windup"
            and int(self.anim_time * 4) % 2 == 0
        )
        img = sprites.get(sprite_name, flip=self.facing_left, flash=flash)
        surf.blit(img, img.get_rect(center=(sx, sy - 1)))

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
        self.contact_damage = int(self.cfg["contact_damage"])
        self.dash_damage = int(self.cfg["dash_damage"])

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

    def take_damage(self, amount: int, kb_x: float = 0.0, kb_y: float = 0.0) -> bool:
        """受到傷害（Boss 抗擊退較強）；於 50% HP 切換 P2。"""
        if not self.alive or amount <= 0:
            return False
        self.hp -= amount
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
        dmg = int(self.cfg["bullet_damage"])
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
                self.spiral_step_timer = float(self.cfg["spiral_step_interval"])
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
                self.attack_timer = float(self.cfg["attack_cooldown_p2"]) * 0.85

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
                self.attack_timer = float(self.cfg["attack_cooldown_p2"]) * 0.8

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
                    self.attack_timer = float(self.cfg["attack_cooldown_p1"])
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
                        self.attack_timer = float(self.cfg["attack_cooldown_p2"])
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
                        self.attack_timer = float(self.cfg["attack_cooldown_p2"])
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
    """清房掉落物：回血球（hp）與護盾片（shield）。"""

    def __init__(self, kind: str, x: float, y: float, value: int = 3) -> None:
        self.kind = kind  # "hp" / "shield"
        self.x = float(x)
        self.y = float(y)
        self.value = int(value)
        self.anim_time = random.uniform(0.0, math.tau)
        self.alive = True

    def update(self, dt: float, px: float, py: float) -> None:
        if not self.alive:
            return
        self.anim_time += dt * 5.0
        dx = px - self.x
        dy = py - self.y
        dist = math.hypot(dx, dy)
        if 1e-4 < dist < 44.0:
            pull = 115.0 * dt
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
        sprite_name = "pickup_hp" if self.kind == "hp" else "pickup_shield"
        img = sprites.get(sprite_name)
        surf.blit(img, img.get_rect(center=(sx, sy)))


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
