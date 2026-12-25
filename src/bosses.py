"""多生態精靈對應管理與三層獨立 Boss（深淵守衛／冰霜巨像／熔岩領主）（M8.5）。

整合各樓層 Boss 共用機制：
- 二階白盾（Phase 2 White Shield）：HP 首次降至 50% 以下進入二階時展開白盾，
  優先吸收傷害、白盾期間具霸體減擊退效果，破盾時溢出傷害正常結算至本體並觸發破盾特效。
- 緩速抗性（Slow Resistance）：依 Boss 生態屬性提供對應緩速抗性與移速下限，
  白盾存在期間額外獲得緩速抗性加成，且進階開盾瞬間自動淨化既有緩速。
- M8.5 專屬技能重做：移除共用環彈／扇彈／螺旋／直線衝撞模板，改為三套完全獨立的
  預警線、光束截斷、格擋消彈、可擊碎召喚物與硬直爆發窗口機制。
"""

from __future__ import annotations

import inspect
import math
import random
from typing import Any, Callable

import pygame

from src.config import BOSS_CFG, BOSS_SKILL_CFG, COLORS, TILE_SIZE
from src.entities import Boss, Bullet

# ---------------------------------------------------------------------------
# 生態主題定義（每 3 層循環：1F 深暗地牢 → 2F 冰霜洞窟 → 3F 熔岩遺跡 → 4F 循環）
# ---------------------------------------------------------------------------

BIOMES: list[dict[str, Any]] = [
    {
        "id": "abyss",
        "name": "深暗地牢",
        "bg_color": COLORS.get("bg", (14, 16, 26)),
        "accent": (185, 110, 255),
    },
    {
        "id": "frost",
        "name": "冰霜洞窟",
        "bg_color": (10, 20, 34),
        "accent": (110, 225, 255),
    },
    {
        "id": "magma",
        "name": "熔岩遺跡",
        "bg_color": (24, 11, 13),
        "accent": (255, 130, 60),
    },
]

BIOME_BY_ID: dict[str, dict[str, Any]] = {b["id"]: b for b in BIOMES}


def get_biome_for_floor(floor_num: int) -> dict[str, Any]:
    """依樓層編號取得對應生態主題（1-based，每 3 層循環）。"""
    idx = max(0, int(floor_num) - 1) % len(BIOMES)
    return BIOMES[idx]


# ---------------------------------------------------------------------------
# 生態精靈代理（讓小怪與瓦片直接讀取 sprites.py 對應生態素材，免改 entities.py）
# ---------------------------------------------------------------------------


class BiomeSpriteView:
    """依當前生態將精靈鍵名自動導向對應前綴（例：enemy_charger_0 -> frost_enemy_charger_0）。"""

    def __init__(self, sprites: Any, biome_id: str) -> None:
        self._sprites = sprites
        self._prefix = "" if biome_id == "abyss" else f"{biome_id}_"

    def get(
        self,
        name: str,
        flip: bool = False,
        flash: bool = False,
    ) -> pygame.Surface:
        if self._prefix:
            alt = f"{self._prefix}{name}"
            if self._sprites.has(alt):
                return self._sprites.get(alt, flip=flip, flash=flash)
        return self._sprites.get(name, flip=flip, flash=flash)

    def has(self, name: str) -> bool:
        if self._prefix and self._sprites.has(f"{self._prefix}{name}"):
            return True
        return self._sprites.has(name)


class BiomeTileCache:
    """從 SpriteManager 讀取各生態專屬 16x16 瓦片，並提供對應小怪的精靈代理。"""

    def __init__(self, sprites: Any) -> None:
        self.sprites = sprites
        self._views: dict[str, BiomeSpriteView] = {}

    def get_tile(self, biome_id: str, tile_name: str) -> pygame.Surface:
        if biome_id != "abyss":
            alt = f"{biome_id}_{tile_name}"
            if self.sprites.has(alt):
                return self.sprites.get(alt)
        return self.sprites.get(tile_name)

    def get_sprite_view(self, biome_id: str) -> BiomeSpriteView:
        view = self._views.get(biome_id)
        if view is None:
            view = BiomeSpriteView(self.sprites, biome_id)
            self._views[biome_id] = view
        return view


# ---------------------------------------------------------------------------
# 幾何、射線截斷與繪圖輔助
# ---------------------------------------------------------------------------


def _dist_point_to_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> float:
    dx = x2 - x1
    dy = y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-6:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _angle_diff(a: float, b: float) -> float:
    return (a - b + math.pi) % math.tau - math.pi


def _resolve_bullet_solid_fn(
    is_solid_rect: Callable[[pygame.Rect], bool],
) -> Callable[[pygame.Rect], bool]:
    """若傳入的是 Room.is_solid_rect，光束優先採用 is_solid_for_bullet 截斷於牆/柱/門洞。"""
    owner = getattr(is_solid_rect, "__self__", None)
    if owner is not None and callable(getattr(owner, "is_solid_for_bullet", None)):
        return owner.is_solid_for_bullet
    return is_solid_rect


def _raycast_solid(
    ox: float,
    oy: float,
    dir_x: float,
    dir_y: float,
    max_dist: float,
    solid_fn: Callable[[pygame.Rect], bool],
    step: float = 3.0,
) -> tuple[float, float, bool]:
    """從 (ox, oy) 沿單位向量射線步進並二分逼近，遇到牆面或石柱即精準截斷。"""
    mag = math.hypot(dir_x, dir_y) or 1.0
    nx = dir_x / mag
    ny = dir_y / mag

    prev_d = 0.0
    d = step
    hit = False
    while d <= max_dist:
        px = ox + nx * d
        py = oy + ny * d
        probe = pygame.Rect(int(round(px)) - 1, int(round(py)) - 1, 2, 2)
        if solid_fn(probe):
            hit = True
            lo, hi = prev_d, d
            for _ in range(7):
                mid = (lo + hi) * 0.5
                mx = ox + nx * mid
                my = oy + ny * mid
                mp = pygame.Rect(int(round(mx)) - 1, int(round(my)) - 1, 2, 2)
                if solid_fn(mp):
                    hi = mid
                else:
                    lo = mid
            d = lo
            break
        prev_d = d
        d += step

    final_d = min(d, max_dist)
    return ox + nx * final_d, oy + ny * final_d, hit


def _get_room_bounds(
    ref_x: float,
    ref_y: float,
    is_solid_rect: Callable[[pygame.Rect], bool],
) -> tuple[float, float, float, float]:
    """取得房間內部可行走邊界 (min_x, min_y, max_x, max_y)。"""
    owner = getattr(is_solid_rect, "__self__", None)
    if owner is not None and hasattr(owner, "width") and hasattr(owner, "height"):
        ts = float(TILE_SIZE)
        return (ts, ts, max(ts + 64.0, float(owner.width) - ts), max(ts + 64.0, float(owner.height) - ts))

    solid_fn = _resolve_bullet_solid_fn(is_solid_rect)
    lx, _, lhit = _raycast_solid(ref_x, ref_y, -1.0, 0.0, 480.0, solid_fn, step=6.0)
    rx, _, rhit = _raycast_solid(ref_x, ref_y, 1.0, 0.0, 480.0, solid_fn, step=6.0)
    _, ty, thit = _raycast_solid(ref_x, ref_y, 0.0, -1.0, 320.0, solid_fn, step=6.0)
    _, by, bhit = _raycast_solid(ref_x, ref_y, 0.0, 1.0, 320.0, solid_fn, step=6.0)

    min_x = lx if lhit else ref_x - 160.0
    max_x = rx if rhit else ref_x + 160.0
    min_y = ty if thit else ref_y - 104.0
    max_y = by if bhit else ref_y + 104.0
    if max_x - min_x < 64.0:
        min_x, max_x = ref_x - 160.0, ref_x + 160.0
    if max_y - min_y < 64.0:
        min_y, max_y = ref_y - 104.0, ref_y + 104.0
    return (min_x, min_y, max_x, max_y)


def _get_pillar_anchors(
    is_solid_rect: Callable[[pygame.Rect], bool],
) -> list[tuple[float, float]]:
    """從 Room.grid 擷取 2x2 石柱掩體中心作為鎖鏈／機關錨點。"""
    owner = getattr(is_solid_rect, "__self__", None)
    if owner is None or not hasattr(owner, "grid") or not hasattr(owner, "rows") or not hasattr(owner, "cols"):
        return []
    grid = owner.grid
    rows = int(owner.rows)
    cols = int(owner.cols)
    visited: set[tuple[int, int]] = set()
    anchors: list[tuple[float, float]] = []
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] != 3 or (r, c) in visited:
                continue
            stack = [(r, c)]
            visited.add((r, c))
            sum_x = 0.0
            sum_y = 0.0
            cnt = 0
            while stack:
                cr, cc = stack.pop()
                sum_x += (cc + 0.5) * TILE_SIZE
                sum_y += (cr + 0.5) * TILE_SIZE
                cnt += 1
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = cr + dr, cc + dc
                    if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in visited and grid[nr][nc] == 3:
                        visited.add((nr, nc))
                        stack.append((nr, nc))
            if cnt > 0:
                anchors.append((sum_x / cnt, sum_y / cnt))
    return anchors


def _clamp_pos(
    x: float,
    y: float,
    bounds: tuple[float, float, float, float],
    pad: float = 16.0,
) -> tuple[float, float]:
    min_x, min_y, max_x, max_y = bounds
    return (
        max(min_x + pad, min(max_x - pad, x)),
        max(min_y + pad, min(max_y - pad, y)),
    )


def _find_safe_spot(
    x: float,
    y: float,
    bounds: tuple[float, float, float, float],
    is_solid_rect: Callable[[pygame.Rect], bool],
    half_size: int = 12,
    pad: float = 18.0,
) -> tuple[float, float]:
    cx, cy = _clamp_pos(x, y, bounds, pad=pad)
    if not is_solid_rect(pygame.Rect(int(round(cx - half_size)), int(round(cy - half_size)), half_size * 2, half_size * 2)):
        return cx, cy
    for rad in (16.0, 28.0, 42.0, 56.0):
        for i in range(12):
            ang = math.tau * i / 12.0
            tx, ty = _clamp_pos(cx + math.cos(ang) * rad, cy + math.sin(ang) * rad, bounds, pad=pad)
            if not is_solid_rect(pygame.Rect(int(round(tx - half_size)), int(round(ty - half_size)), half_size * 2, half_size * 2)):
                return tx, ty
    return cx, cy


def _draw_dashed_line(
    surf: pygame.Surface,
    color: tuple[int, ...],
    start: tuple[float, float],
    end: tuple[float, float],
    width: int = 1,
    dash_len: float = 5.0,
    gap_len: float = 4.0,
) -> None:
    x1, y1 = start
    x2, y2 = end
    dx = x2 - x1
    dy = y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1.0:
        return
    ux = dx / dist
    uy = dy / dist
    pos = 0.0
    stride = max(2.0, dash_len + gap_len)
    while pos < dist:
        seg_end = min(dist, pos + dash_len)
        p1 = (int(round(x1 + ux * pos)), int(round(y1 + uy * pos)))
        p2 = (int(round(x1 + ux * seg_end)), int(round(y1 + uy * seg_end)))
        pygame.draw.line(surf, color, p1, p2, width)
        pos += stride


def _draw_beam(
    surf: pygame.Surface,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    outer_col: tuple[int, int, int],
    core_col: tuple[int, int, int],
    half_width: float,
    pulse: float = 0.0,
) -> None:
    outer_w = max(3, int(round(half_width * 2.0 + 2.0 + pulse)))
    core_w = max(1, int(round(max(2.0, half_width * 0.9))))
    p1 = (int(round(x1)), int(round(y1)))
    p2 = (int(round(x2)), int(round(y2)))
    pygame.draw.line(surf, outer_col, p1, p2, outer_w)
    pygame.draw.line(surf, core_col, p1, p2, core_w)
    pygame.draw.circle(surf, core_col, p2, max(2, core_w))


# ---------------------------------------------------------------------------
# 彈幕建立輔助與特殊反彈彈種（直接使用 sprites.py 預渲染霓虹子彈）
# ---------------------------------------------------------------------------

_BULLET_PARAMS = tuple(inspect.signature(Bullet.__init__).parameters.keys())[1:]


def _make_enemy_bullet(
    x: float,
    y: float,
    angle: float,
    speed: float,
    damage: int,
    sprite_name: str = "bullet_boss_ring",
    color: tuple[int, int, int] = (255, 100, 100),
    life: float = 3.2,
    radius: float = 4.0,
) -> Bullet:
    vx = math.cos(angle) * speed
    vy = math.sin(angle) * speed
    pool: dict[str, Any] = {
        "x": x,
        "y": y,
        "vx": vx,
        "vy": vy,
        "damage": damage,
        "sprite_name": sprite_name,
        "color": color,
        "custom_color": color,
        "life": life,
        "lifetime": life,
        "radius": radius,
        "from_player": False,
    }
    kwargs = {k: pool[k] for k in _BULLET_PARAMS if k in pool}
    return Bullet(**kwargs)


class PrismBullet(Bullet):
    """碎冰稜鏡彈：撞牆或石柱反彈 max_bounces 次，每次反彈分裂出 split_count 道冰屑。"""

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        damage: int,
        max_bounces: int = 2,
        split_count: int = 3,
        shard_speed: float = 116.0,
        lifetime: float = 2.8,
        on_split: Callable[[list[Bullet]], None] | None = None,
    ) -> None:
        super().__init__(
            x=x,
            y=y,
            vx=vx,
            vy=vy,
            damage=damage,
            radius=6.0,
            sprite_name="bullet_boss_frost_fan",
            from_player=False,
            lifetime=lifetime,
            custom_color=COLORS["frost_beam"],
        )
        self.max_bounces = max(1, int(max_bounces))
        self.bounces = 0
        self.split_count = max(1, int(split_count))
        self.shard_speed = float(shard_speed)
        self._on_split = on_split
        self._bounce_cd = 0.0
        self.last_split_bullets: list[Bullet] = []

    def _emit_shards(self, normal_x: float, normal_y: float) -> None:
        base_ang = math.atan2(normal_y, normal_x)
        shards: list[Bullet] = []
        n = self.split_count
        spread = math.radians(78.0)
        for i in range(n):
            frac = 0.0 if n == 1 else (i / (n - 1) - 0.5)
            ang = base_ang + frac * spread
            shards.append(
                _make_enemy_bullet(
                    self.x + math.cos(ang) * 5.0,
                    self.y + math.sin(ang) * 5.0,
                    ang,
                    self.shard_speed,
                    damage=self.damage,
                    sprite_name="bullet_boss_frost_shard",
                    color=COLORS["frost_beam_core"],
                    life=2.4,
                    radius=3.5,
                )
            )
        self.last_split_bullets = shards
        if self._on_split is not None:
            self._on_split(shards)

    def update(self, dt: float, is_solid_rect: Callable[[pygame.Rect], bool]) -> bool:
        if not self.alive:
            return True
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False
            return True
        if self._bounce_cd > 0.0:
            self._bounce_cd = max(0.0, self._bounce_cd - dt)

        old_x, old_y = self.x, self.y
        nx, ny = 0.0, 0.0
        hit = False

        self.x += self.vx * dt
        if is_solid_rect(self.rect):
            self.x = old_x
            nx = -1.0 if self.vx > 0.0 else 1.0
            self.vx = -self.vx
            hit = True

        self.y += self.vy * dt
        if is_solid_rect(self.rect):
            self.y = old_y
            ny = -1.0 if self.vy > 0.0 else 1.0
            self.vy = -self.vy
            hit = True

        if hit and self._bounce_cd <= 0.0:
            self._bounce_cd = 0.05
            self.bounces += 1
            norm_len = math.hypot(nx, ny) or 1.0
            self._emit_shards(nx / norm_len, ny / norm_len)
            if self.bounces > self.max_bounces:
                self.alive = False
                return True
        return False

    def draw(self, surf: pygame.Surface, sprites: Any, cam_x: float, cam_y: float) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        pts = [
            (sx, sy - 7),
            (sx + 6, sy),
            (sx, sy + 7),
            (sx - 6, sy),
        ]
        pygame.draw.polygon(surf, COLORS["frost_beam"], pts)
        pygame.draw.polygon(surf, COLORS["frost_beam_core"], pts, 1)
        pygame.draw.circle(surf, (240, 252, 255), (sx, sy), 2)


class MagmaWheelBullet(Bullet):
    """熔核炎輪（P2 迫擊砲追加）：沿牆面與石柱高速彈跳的鋸齒火輪。"""

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        damage: int,
        max_bounces: int = 4,
        lifetime: float = 5.2,
    ) -> None:
        super().__init__(
            x=x,
            y=y,
            vx=vx,
            vy=vy,
            damage=damage,
            radius=7.0,
            sprite_name="bullet_boss_magma_orb",
            from_player=False,
            lifetime=lifetime,
            custom_color=COLORS["magma_ring"],
        )
        self.max_bounces = max(1, int(max_bounces))
        self.bounces = 0
        self._spin = 0.0
        self._bounce_cd = 0.0

    def update(self, dt: float, is_solid_rect: Callable[[pygame.Rect], bool]) -> bool:
        if not self.alive:
            return True
        self.life -= dt
        self._spin += dt * 14.0
        if self.life <= 0.0:
            self.alive = False
            return True
        if self._bounce_cd > 0.0:
            self._bounce_cd = max(0.0, self._bounce_cd - dt)

        old_x, old_y = self.x, self.y
        hit = False
        self.x += self.vx * dt
        if is_solid_rect(self.rect):
            self.x = old_x
            self.vx = -self.vx
            hit = True
        self.y += self.vy * dt
        if is_solid_rect(self.rect):
            self.y = old_y
            self.vy = -self.vy
            hit = True

        if hit and self._bounce_cd <= 0.0:
            self._bounce_cd = 0.05
            self.bounces += 1
            if self.bounces > self.max_bounces:
                self.alive = False
                return True
        return False

    def draw(self, surf: pygame.Surface, sprites: Any, cam_x: float, cam_y: float) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))
        pygame.draw.circle(surf, (175, 42, 22), (sx, sy), 8)
        pygame.draw.circle(surf, COLORS["magma_ring"], (sx, sy), 6, 2)
        for i in range(4):
            a = self._spin + i * math.pi * 0.5
            px = int(round(sx + math.cos(a) * 8))
            py = int(round(sy + math.sin(a) * 8))
            pygame.draw.circle(surf, (255, 225, 110), (px, py), 2)
        pygame.draw.circle(surf, (255, 240, 175), (sx, sy), 3)


# ---------------------------------------------------------------------------
# 共用基底擴充（名稱、二階白盾、緩速抗性、易傷倍率、對接介面與視覺回饋）
# ---------------------------------------------------------------------------


class _BiomeBossBase(Boss):
    """多生態 Boss 共用基底：整合二階白盾、緩速抗性、受傷倍率、格擋／可擊碎物介面。"""

    def __init__(
        self,
        name: str,
        x: float,
        y: float,
        hp_mult: float = 1.0,
        speed_mult: float = 1.0,
        bullet_speed_mult: float = 1.0,
        phase2_shield_ratio: float = 0.40,
        slow_resistance: float = 0.50,
        min_slow_speed_mult: float = 0.65,
        shield_slow_res_bonus: float = 0.25,
        shield_bonus: float = 0.0,
        damage_bonus: int = 0,
        attack_rate_mult: float = 1.0,
    ) -> None:
        super().__init__(
            x=x,
            y=y,
            hp_mult=hp_mult,
            speed_mult=speed_mult,
            bullet_speed_mult=bullet_speed_mult,
            damage_bonus=damage_bonus,
            attack_rate_mult=attack_rate_mult,
        )
        self.name = name
        self._speed_mult = float(speed_mult)
        self._bullet_speed_mult = float(bullet_speed_mult)
        self._anim_t = 0.0
        self._flash_timer = 0.0

        # game.py M8.5 對接狀態
        self.hud_tag: str = ""
        self.damage_taken_mult: float = 1.0
        self.last_damage_taken: int = 0
        self.last_destructible_hit: bool = False
        self._pending_bullets: list[Bullet] = []
        self._p2_ult_queued = False

        # 追蹤玩家移動速度（供冰刺等預判技能使用）
        self._prev_player_pos: tuple[float, float] | None = None
        self._player_vel: tuple[float, float] = (0.0, 0.0)

        # 二階白盾狀態（進入 P2 時一次性觸發，無盡加總上限 60%）
        self.phase2_shield_ratio = min(
            0.60, max(0.0, float(phase2_shield_ratio) + float(shield_bonus))
        )
        self.max_shield = 0
        self.shield = 0
        self._p2_shield_triggered = False
        self._shield_hit_timer = 0.0
        self._shield_activate_timer = 0.0
        self._shield_break_timer = 0.0
        self.last_shield_absorbed = 0
        self.last_shield_broken = False

        # 緩速抗性狀態
        self.slow_resistance = max(0.0, min(1.0, float(slow_resistance)))
        self.min_slow_speed_mult = max(0.25, min(1.0, float(min_slow_speed_mult)))
        self.shield_slow_res_bonus = max(0.0, float(shield_slow_res_bonus))
        self._slow_timer = 0.0
        self._slow_speed_mult = 1.0

    # --- 二階白盾屬性與邏輯 ---

    @property
    def has_white_shield(self) -> bool:
        return self.shield > 0

    @property
    def shield_ratio(self) -> float:
        if self.max_shield <= 0:
            return 0.0
        return max(0.0, min(1.0, self.shield / float(self.max_shield)))

    def _activate_phase2_shield(self) -> None:
        """進入二階時一次性展開白盾、淨化既有緩速並排入 P2 奧義。"""
        if self._p2_shield_triggered or not self.alive or self.hp <= 0:
            return
        self._p2_shield_triggered = True
        self._p2_ult_queued = True
        self.clear_slow()
        if self.phase2_shield_ratio > 0.0:
            self.max_shield = max(1, int(round(self.max_hp * self.phase2_shield_ratio)))
            self.shield = self.max_shield
            self._shield_activate_timer = 0.45

    def _check_phase2_transition(self) -> bool:
        """確保無論透過受傷或外部修改 HP，HP <= 50% 時都會正確進二階並展開白盾。"""
        if not self.alive or self.hp <= 0:
            return False
        p2_ratio = float(self.cfg.get("phase2_hp_ratio", 0.5))
        entered_now = False
        if self.hp <= self.max_hp * p2_ratio and self.phase < 2:
            self.phase = 2
            self.phase_flash_timer = max(self.phase_flash_timer, 0.45)
            self.attack_timer = min(self.attack_timer, 0.45)
            entered_now = True
        if self.phase >= 2 and not self._p2_shield_triggered:
            self._activate_phase2_shield()
            entered_now = True
        return entered_now

    # --- 緩速抗性屬性與介面 ---

    @property
    def effective_slow_resistance(self) -> float:
        bonus = self.shield_slow_res_bonus if self.shield > 0 else 0.0
        return min(1.0, self.slow_resistance + bonus)

    @property
    def is_slowed(self) -> bool:
        return self._slow_timer > 0.0 and self._slow_speed_mult < 0.999

    @property
    def slow_timer(self) -> float:
        return self._slow_timer

    @property
    def slow_speed_mult(self) -> float:
        return self._slow_speed_mult if self._slow_timer > 0.0 else 1.0

    @property
    def effective_speed_mult(self) -> float:
        return self._speed_mult * self.slow_speed_mult

    def apply_slow(self, slow_pct: float, duration: float) -> bool:
        if not self.alive:
            return False
        if not (math.isfinite(slow_pct) and math.isfinite(duration)):
            return False
        if slow_pct <= 0.0 or duration <= 0.0:
            return False

        eff_res = self.effective_slow_resistance
        if eff_res >= 1.0:
            return False

        clamped_pct = min(0.95, float(slow_pct))
        eff_slow = clamped_pct * (1.0 - eff_res)
        eff_mult = max(self.min_slow_speed_mult, 1.0 - eff_slow)
        if eff_mult >= 0.999:
            return False

        eff_dur = max(0.05, float(duration) * (1.0 - eff_res * 0.6))
        self._slow_speed_mult = min(self._slow_speed_mult, eff_mult)
        self._slow_timer = max(self._slow_timer, eff_dur)
        return True

    def clear_slow(self) -> None:
        self._slow_timer = 0.0
        self._slow_speed_mult = 1.0

    def _track_player(self, dt: float, player_x: float, player_y: float) -> None:
        if self._prev_player_pos is not None and dt > 1e-4:
            vx = (player_x - self._prev_player_pos[0]) / dt
            vy = (player_y - self._prev_player_pos[1]) / dt
            spd = math.hypot(vx, vy)
            if spd > 260.0:
                vx, vy = vx / spd * 260.0, vy / spd * 260.0
            self._player_vel = (vx, vy)
        self._prev_player_pos = (player_x, player_y)

    def _drain_pending_bullets(self) -> list[Bullet]:
        if not self._pending_bullets:
            return []
        out = self._pending_bullets
        self._pending_bullets = []
        return out

    # --- 受傷與對接介面 ---

    def _on_hit_taken(self, dealt_dmg: int) -> None:
        """子類別掛鉤：例如真身破陣僵直。"""

    def take_damage(self, amount: int, kb_x: float = 0.0, kb_y: float = 0.0) -> bool:
        """優先扣除二階白盾，溢出傷害再結算至本體血量；套用易傷倍率並記錄 last_damage_taken。"""
        self.last_shield_absorbed = 0
        self.last_shield_broken = False
        self.last_damage_taken = 0
        if not self.alive or amount <= 0:
            return False

        zhi_mult = 1.18 if getattr(self, "zhi_mark_timer", 0.0) > 0.0 else 1.0
        eff_dmg = max(1, int(round(amount * self.damage_taken_mult * zhi_mult)))
        self.last_damage_taken = eff_dmg
        dmg = eff_dmg
        self._flash_timer = 0.08
        self._on_hit_taken(eff_dmg)

        if self.shield > 0:
            absorbed = min(self.shield, dmg)
            self.shield -= absorbed
            self.last_shield_absorbed = absorbed
            self._shield_hit_timer = 0.12
            remaining = dmg - absorbed

            self.kb_vx += kb_x * 0.08
            self.kb_vy += kb_y * 0.08

            if self.shield <= 0:
                self.shield = 0
                self.last_shield_broken = True
                self._shield_break_timer = 0.35

            if remaining <= 0:
                return False
            dmg = remaining
            kb_x *= 0.35
            kb_y *= 0.35

        saved_zhi = getattr(self, "zhi_mark_timer", 0.0)
        if saved_zhi > 0.0:
            self.zhi_mark_timer = 0.0
        try:
            killed = super().take_damage(dmg, kb_x, kb_y)
        finally:
            if saved_zhi > 0.0:
                self.zhi_mark_timer = saved_zhi
        if not killed:
            self._check_phase2_transition()
        return killed

    def get_hazard_damage(self, player_rect: pygame.Rect) -> int:
        return 0

    def try_parry_slash(self, slash: Any) -> list[tuple[float, float]]:
        return []

    def hit_destructible(
        self,
        rect: pygame.Rect,
        damage: int,
        covers_fn: Callable[[float, float], bool] | None = None,
        hit_ids: set[int] | None = None,
    ) -> list[dict[str, Any]]:
        self.last_destructible_hit = False
        return []

    # --- 移動與計時器 ---

    def _move_axis_checked(
        self,
        dx: float,
        dy: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> bool:
        hit_wall = False
        if dx != 0.0:
            old_x = self.x
            self.x += dx
            if is_solid_rect(self.rect):
                self.x = old_x
                hit_wall = True
        if dy != 0.0:
            old_y = self.y
            self.y += dy
            if is_solid_rect(self.rect):
                self.y = old_y
                hit_wall = True
        return hit_wall

    def _tick_status_timers(self, dt: float) -> None:
        if self._flash_timer > 0.0:
            self._flash_timer = max(0.0, self._flash_timer - dt)
        if self._shield_hit_timer > 0.0:
            self._shield_hit_timer = max(0.0, self._shield_hit_timer - dt)
        if self._shield_activate_timer > 0.0:
            self._shield_activate_timer = max(0.0, self._shield_activate_timer - dt)
        if self._shield_break_timer > 0.0:
            self._shield_break_timer = max(0.0, self._shield_break_timer - dt)
        if self._slow_timer > 0.0:
            self._slow_timer = max(0.0, self._slow_timer - dt)
            if self._slow_timer <= 0.0:
                self._slow_speed_mult = 1.0

    def _decay_base_timers(
        self,
        dt: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        self._tick_status_timers(dt)
        for attr in ("hit_flash_timer", "phase_flash_timer", "hit_flash", "flash_timer", "hurt_timer"):
            val = getattr(self, attr, 0.0)
            if isinstance(val, (int, float)) and val > 0.0:
                setattr(self, attr, max(0.0, float(val) - dt))

        for kx_attr, ky_attr in (("kb_vx", "kb_vy"), ("kb_x", "kb_y")):
            if hasattr(self, kx_attr) and hasattr(self, ky_attr):
                kx = float(getattr(self, kx_attr))
                ky = float(getattr(self, ky_attr))
                if abs(kx) > 0.5 or abs(ky) > 0.5:
                    self._move_axis_checked(kx * dt, ky * dt, is_solid_rect)
                    damp = max(0.0, 1.0 - 9.0 * dt)
                    setattr(self, kx_attr, kx * damp)
                    setattr(self, ky_attr, ky * damp)
                else:
                    setattr(self, kx_attr, 0.0)
                    setattr(self, ky_attr, 0.0)

    def _is_flashing(self) -> bool:
        if self._flash_timer > 0.0 or self.hit_flash_timer > 0.0:
            return True
        if self.phase_flash_timer > 0.0 and int(self.phase_flash_timer * 20) % 2 == 0:
            return True
        return False

    # --- 二階白盾與緩速視覺回饋 ---

    def _draw_slow_indicator(self, surf: pygame.Surface, sx: int, sy: int) -> None:
        if not self.is_slowed:
            return
        r = 16
        ring = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        c = r + 2
        pygame.draw.ellipse(ring, (110, 225, 255, 70), (2, c - 3, r * 2, 10))
        pygame.draw.ellipse(ring, (170, 245, 255, 190), (2, c - 3, r * 2, 10), 1)
        surf.blit(ring, (sx - c, sy + 6 - c // 2))

    def _draw_white_shield(self, surf: pygame.Surface, sx: int, sy: int) -> None:
        if self._shield_break_timer > 0.0:
            prog = 1.0 - self._shield_break_timer / 0.35
            br = int(round(18 + prog * 24))
            alpha = max(0, int(230 * (1.0 - prog)))
            b_surf = pygame.Surface((br * 2 + 4, br * 2 + 4), pygame.SRCALPHA)
            c = br + 2
            pygame.draw.circle(b_surf, (255, 255, 255, alpha), (c, c), br, 2)
            for i in range(6):
                ang = (math.tau * i) / 6.0 + prog * 0.6
                px = int(round(c + math.cos(ang) * (br - 2)))
                py = int(round(c + math.sin(ang) * (br - 2)))
                pygame.draw.circle(b_surf, (235, 248, 255, alpha), (px, py), 2)
            surf.blit(b_surf, (sx - c, sy - c))

        if self.shield <= 0:
            return

        pulse = math.sin(self._anim_t * 6.0) * 1.5
        act_boost = (
            (self._shield_activate_timer / 0.45) * 6.0
            if self._shield_activate_timer > 0.0
            else 0.0
        )
        r = int(round(20 + pulse + act_boost))
        size = r * 2 + 6
        c = size // 2
        s_surf = pygame.Surface((size, size), pygame.SRCALPHA)

        hit_bright = self._shield_hit_timer > 0.0
        fill_alpha = 115 if hit_bright else 46
        edge_alpha = 250 if hit_bright else 210
        pygame.draw.circle(s_surf, (240, 248, 255, fill_alpha), (c, c), r)
        pygame.draw.circle(s_surf, (255, 255, 255, edge_alpha), (c, c), r, 2)

        hex_r = max(8, r - 3)
        rot = self._anim_t * 0.9
        hex_pts = [
            (
                int(round(c + math.cos(rot + math.tau * i / 6.0) * hex_r)),
                int(round(c + math.sin(rot + math.tau * i / 6.0) * hex_r)),
            )
            for i in range(6)
        ]
        pygame.draw.polygon(s_surf, (255, 255, 255, 130 if hit_bright else 85), hex_pts, 1)
        surf.blit(s_surf, (sx - c, sy - c))

        bw, bh = 28, 3
        bx = sx - bw // 2
        by = sy - 25
        pygame.draw.rect(surf, (36, 44, 62), (bx, by, bw, bh))
        fw = int(round(bw * self.shield_ratio))
        if fw > 0:
            pygame.draw.rect(surf, (245, 250, 255), (bx, by, fw, bh))
        pygame.draw.rect(surf, (190, 220, 255), (bx, by, bw, bh), 1)

    def _draw_stun_halo(self, surf: pygame.Surface, sx: int, sy: int, col: tuple[int, int, int]) -> None:
        for i in range(3):
            a = self._anim_t * 6.5 + i * math.tau / 3.0
            px = int(round(sx + math.cos(a) * 12))
            py = int(round(sy - 19 + math.sin(a) * 4))
            pygame.draw.circle(surf, col, (px, py), 2)


# ---------------------------------------------------------------------------
# 1F / 4F：深淵守衛（暗影鎖鏈／虛空裂隙斬／深淵審判陣／影分身十字裁決）
# ---------------------------------------------------------------------------


class AbyssWarden(_BiomeBossBase):
    """1F 深暗地牢 Boss：深淵守衛（二階 40% 白盾、緩速抗性 50%、影分身破陣僵直 1.2s）。"""

    def __init__(
        self,
        x: float,
        y: float,
        hp_mult: float = 1.0,
        speed_mult: float = 1.0,
        bullet_speed_mult: float = 1.0,
        shield_bonus: float = 0.0,
        damage_bonus: int = 0,
        attack_rate_mult: float = 1.0,
    ) -> None:
        super().__init__(
            name="深淵守衛",
            x=x,
            y=y,
            hp_mult=hp_mult,
            speed_mult=speed_mult,
            bullet_speed_mult=bullet_speed_mult,
            phase2_shield_ratio=0.40,
            slow_resistance=0.50,
            min_slow_speed_mult=0.65,
            shield_slow_res_bonus=0.25,
            shield_bonus=shield_bonus,
            damage_bonus=damage_bonus,
            attack_rate_mult=attack_rate_mult,
        )
        self._sk = BOSS_SKILL_CFG["abyss"]
        self._state = "stalk"
        self.state = "stalk"
        self._state_timer = 1.0
        self._cycle = 0

        # 技能容器
        self._chains: list[dict[str, Any]] = []
        self._afterimages: list[dict[str, float]] = []
        self._rift: dict[str, Any] | None = None
        self._sigil: dict[str, Any] | None = None
        self._phantoms: list[dict[str, Any]] = []
        self._phantom_beams: list[dict[str, Any]] = []
        self.last_phantom_broken = False

    def _set_state(self, new_state: str, duration: float, hud_tag: str = "") -> None:
        self._state = new_state
        self.state = new_state
        self._state_timer = duration
        self.hud_tag = hud_tag

    def _on_hit_taken(self, dealt_dmg: int) -> None:
        # 影分身十字裁決期間擊中真身 → 立即破陣並僵直 1.2s
        if self._state in ("phantom_warn", "phantom_active"):
            self._phantoms.clear()
            self._phantom_beams.clear()
            self.last_phantom_broken = True
            self._set_state("stunned", float(self._sk["phantom_stun_time"]), "破陣僵直")

    def _start_chains(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        p2 = self.phase >= 2
        count = int(self._sk["chain_count_p2"] if p2 else self._sk["chain_count_p1"])
        warn_t = float(self._sk["chain_warn_time"])
        act_t = float(self._sk["chain_active_time_p2"] if p2 else self._sk["chain_active_time_p1"])
        half_w = float(self._sk["chain_half_width"])
        solid_fn = _resolve_bullet_solid_fn(is_solid_rect)
        anchors = _get_pillar_anchors(is_solid_rect)
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)

        base_ang = math.atan2(player_y - self.y, player_x - self.x)
        offsets = (-0.52, 0.52) if count == 2 else (-0.68, 0.0, 0.68)

        self._chains.clear()
        used_anchors: set[int] = set()
        for idx, off in enumerate(offsets):
            ang = base_ang + off
            # 若場內有石柱且未重複使用，優先將石柱作為機關錨點發射另一端
            chosen_anchor: tuple[float, float] | None = None
            if anchors:
                best_i = -1
                best_score = 1e9
                for ai, (ax, ay) in enumerate(anchors):
                    if ai in used_anchors:
                        continue
                    d_ang = abs(_angle_diff(math.atan2(ay - self.y, ax - self.x), ang))
                    if d_ang < 0.95:
                        if d_ang < best_score:
                            best_score = d_ang
                            best_i = ai
                if best_i >= 0:
                    used_anchors.add(best_i)
                    chosen_anchor = anchors[best_i]

            if chosen_anchor is not None:
                x1, y1 = chosen_anchor
                dx_a = player_x - x1
                dy_a = player_y - y1
                # 從石柱穿過玩家側並延伸至對面牆壁／石柱
                a_dir = math.atan2(dy_a, dx_a) + (0.16 if idx % 2 == 0 else -0.16)
                x2, y2, _ = _raycast_solid(x1 + math.cos(a_dir) * 18.0, y1 + math.sin(a_dir) * 18.0, math.cos(a_dir), math.sin(a_dir), 480.0, solid_fn)
            else:
                # 朝房間兩側牆面繃緊紫鎖鏈
                if idx == 0:
                    x1, y1 = bounds[0] + 2.0, max(bounds[1] + 20.0, min(bounds[3] - 20.0, player_y - 22.0))
                    x2, y2 = bounds[2] - 2.0, max(bounds[1] + 20.0, min(bounds[3] - 20.0, player_y + 22.0))
                elif idx == 1:
                    x1, y1 = bounds[0] + 2.0, max(bounds[1] + 20.0, min(bounds[3] - 20.0, player_y + 30.0))
                    x2, y2 = bounds[2] - 2.0, max(bounds[1] + 20.0, min(bounds[3] - 20.0, player_y - 18.0))
                else:
                    cx = max(bounds[0] + 24.0, min(bounds[2] - 24.0, player_x))
                    x1, y1 = cx, bounds[1] + 2.0
                    x2, y2 = cx, bounds[3] - 2.0

            self._chains.append({
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "half_w": half_w,
                "warn": warn_t,
                "warn_max": warn_t,
                "active": act_t,
                "from_pillar": chosen_anchor is not None,
            })

        self._set_state("chain", warn_t + act_t, "暗影鎖鏈")

    def _start_rift(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        # 記錄瞬移前殘影
        self._afterimages.append({"x": self.x, "y": self.y, "ttl": 0.48, "max_ttl": 0.48})

        # 目標在玩家背後 48px
        fwd_ang = math.atan2(player_y - self.y, player_x - self.x)
        back_dist = float(self._sk["rift_back_dist"])
        tx = player_x + math.cos(fwd_ang) * back_dist
        ty = player_y + math.sin(fwd_ang) * back_dist
        safe_x, safe_y = _find_safe_spot(tx, ty, bounds, is_solid_rect, half_size=13, pad=18.0)
        self.x, self.y = safe_x, safe_y

        aim_ang = math.atan2(player_y - self.y, player_x - self.x)
        warn_t = float(self._sk["rift_warn_time"])
        self._rift = {
            "x": self.x,
            "y": self.y,
            "angle": aim_ang,
            "half_arc": math.radians(float(self._sk["rift_half_arc_deg"])),
            "warn": warn_t,
            "warn_max": warn_t,
            "radius": 14.0,
            "max_radius": float(self._sk["rift_max_radius"]),
            "speed": float(self._sk["rift_speed"]),
            "active": False,
            "parried": False,
            "returned": False,
        }
        self._set_state("rift_warn", warn_t, "虛空裂隙斬")

    def _start_sigil(self, player_x: float, player_y: float) -> None:
        p2 = self.phase >= 2
        warn_t = float(self._sk["sigil_warn_time"])
        contract_t = float(self._sk["sigil_contract_time_p2"] if p2 else self._sk["sigil_contract_time_p1"])
        radius = float(self._sk["sigil_radius_p2"] if p2 else self._sk["sigil_radius_p1"])
        self._sigil = {
            "x": player_x,
            "y": player_y,
            "outer_r": radius,
            "r": radius,
            "warn": warn_t,
            "warn_max": warn_t,
            "contract": contract_t,
            "contract_max": contract_t,
            "active": False,
            "rot": 0.0,
        }
        self._set_state("sigil", warn_t + contract_t, "深淵審判陣")

    def _start_phantom_cross(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        cx = (bounds[0] + bounds[2]) * 0.5
        cy = (bounds[1] + bounds[3]) * 0.5
        rx = min(84.0, (bounds[2] - bounds[0]) * 0.30)
        ry = min(56.0, (bounds[3] - bounds[1]) * 0.30)

        base = random.uniform(0.0, math.tau)
        spots: list[tuple[float, float]] = []
        for i in range(3):
            a = base + math.tau * i / 3.0
            sx, sy = _find_safe_spot(cx + math.cos(a) * rx, cy + math.sin(a) * ry, bounds, is_solid_rect, half_size=13, pad=22.0)
            spots.append((sx, sy))

        real_idx = random.randint(0, 2)
        self._afterimages.append({"x": self.x, "y": self.y, "ttl": 0.42, "max_ttl": 0.42})
        self.x, self.y = spots[real_idx]

        # 正交／斜交紫光束
        self._phantoms.clear()
        beam_mode_diag = random.random() < 0.5
        base_deg = 45.0 if beam_mode_diag else 0.0
        for i, (px, py) in enumerate(spots):
            if i == real_idx:
                continue
            self._phantoms.append({"x": px, "y": py, "base_deg": base_deg})

        self._phantom_beams.clear()
        self._recompute_phantom_beams(is_solid_rect, base_deg)
        warn_t = float(self._sk["phantom_warn_time"])
        self.last_phantom_broken = False
        self._set_state("phantom_warn", warn_t, "影分身裁決")

    def _recompute_phantom_beams(
        self,
        is_solid_rect: Callable[[pygame.Rect], bool],
        base_deg: float,
    ) -> None:
        solid_fn = _resolve_bullet_solid_fn(is_solid_rect)
        emitters: list[tuple[float, float, bool]] = [(self.x, self.y, True)]
        for ph in self._phantoms:
            emitters.append((ph["x"], ph["y"], False))
        self._phantom_beams.clear()
        for ex, ey, is_real in emitters:
            for d in range(4):
                ang = math.radians(base_deg + d * 90.0)
                tx, ty, blocked = _raycast_solid(ex, ey, math.cos(ang), math.sin(ang), 480.0, solid_fn)
                self._phantom_beams.append({
                    "x1": ex, "y1": ey, "x2": tx, "y2": ty,
                    "half_w": 4.5,
                    "is_real": is_real,
                    "blocked": blocked,
                })

    def try_parry_slash(self, slash: Any) -> list[tuple[float, float]]:
        """虛空裂隙斬的暗影半月斬波可被近戰揮砍格擋消彈。"""
        if self._rift is None or not self._rift["active"] or self._rift["parried"]:
            return []
        rift = self._rift
        covers = getattr(slash, "covers", None)
        if not callable(covers):
            return []
        ox, oy = float(rift["x"]), float(rift["y"])
        rad = float(rift["radius"])
        ang0 = float(rift["angle"])
        half = float(rift["half_arc"])
        for i in range(9):
            frac = -1.0 + 2.0 * (i / 8.0)
            a = ang0 + frac * half
            px = ox + math.cos(a) * rad
            py = oy + math.sin(a) * rad
            if covers(px, py):
                rift["parried"] = True
                rift["active"] = False
                self._rift = None
                if self._state == "rift_slash":
                    self._set_state("stalk", 0.72 / self.attack_rate_mult, "")
                return [(px, py)]
        return []

    def update(
        self,
        dt: float,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> list[Bullet]:
        if not self.alive:
            return []

        self._anim_t += dt
        self._track_player(dt, player_x, player_y)
        self._decay_base_timers(dt, is_solid_rect)
        self._check_phase2_transition()
        if self.overdrunk_cd > 0.0:
            self.overdrunk_cd = max(0.0, self.overdrunk_cd - dt)
        if self.zhi_mark_timer > 0.0:
            self.zhi_mark_timer = max(0.0, self.zhi_mark_timer - dt)
        if self.stun_timer > 0.0:
            self.stun_timer = max(0.0, self.stun_timer - dt)
            self.vx = 0.0
            self.vy = 0.0
            return []

        for ai in self._afterimages:
            ai["ttl"] -= dt
        self._afterimages = [ai for ai in self._afterimages if ai["ttl"] > 0.0]

        bullets: list[Bullet] = self._drain_pending_bullets()
        p2 = self.phase >= 2
        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.hypot(dx, dy) or 1.0
        self.facing_left = dx < 0.0
        self._state_timer -= dt

        if self._state == "stunned":
            self.vx = 0.0
            self.vy = 0.0
            if self._state_timer <= 0.0:
                self._set_state("stalk", 0.85 / self.attack_rate_mult, "")

        elif self._state == "stalk":
            spd = (46.0 if p2 else 36.0) * self.effective_speed_mult
            nx, ny = dx / dist, dy / dist
            if dist > 92.0:
                self.vx, self.vy = nx * spd, ny * spd
            elif dist < 50.0:
                self.vx, self.vy = -nx * spd * 0.6, -ny * spd * 0.6
            else:
                self.vx, self.vy = -ny * spd * 0.6, nx * spd * 0.6
            self._move_axis_checked(self.vx * dt, self.vy * dt, is_solid_rect)

            if self._state_timer <= 0.0:
                if self._p2_ult_queued and p2:
                    self._p2_ult_queued = False
                    self._start_phantom_cross(player_x, player_y, is_solid_rect)
                else:
                    seq = ("chain", "rift", "sigil", "phantom") if p2 else ("chain", "rift", "sigil")
                    choice = seq[self._cycle % len(seq)]
                    self._cycle += 1
                    if choice == "chain":
                        self._start_chains(player_x, player_y, is_solid_rect)
                    elif choice == "rift":
                        self._start_rift(player_x, player_y, is_solid_rect)
                    elif choice == "sigil":
                        self._start_sigil(player_x, player_y)
                    else:
                        self._start_phantom_cross(player_x, player_y, is_solid_rect)

        elif self._state == "chain":
            self.vx = 0.0
            self.vy = 0.0
            for ch in self._chains:
                if ch["warn"] > 0.0:
                    ch["warn"] = max(0.0, ch["warn"] - dt)
                else:
                    ch["active"] = max(0.0, ch["active"] - dt)
            self._chains = [ch for ch in self._chains if ch["warn"] > 0.0 or ch["active"] > 0.0]
            if not self._chains or self._state_timer <= 0.0:
                self._chains.clear()
                self._set_state("stalk", (0.95 if p2 else 1.25) / self.attack_rate_mult, "")

        elif self._state == "rift_warn":
            self.vx = 0.0
            self.vy = 0.0
            if self._rift is not None:
                self._rift["warn"] = max(0.0, self._rift["warn"] - dt)
                if self._rift["warn"] <= 0.0:
                    self._rift["active"] = True
                    self._set_state("rift_slash", 0.65, "虛空裂隙斬")
            else:
                self._set_state("stalk", 0.8 / self.attack_rate_mult, "")

        elif self._state == "rift_slash":
            self.vx = 0.0
            self.vy = 0.0
            if self._rift is None or self._rift["parried"]:
                self._rift = None
                self._set_state("stalk", 0.72 / self.attack_rate_mult, "")
            else:
                rift = self._rift
                rift["radius"] += rift["speed"] * dt
                if rift["radius"] >= rift["max_radius"]:
                    # 揮完反向收回 3 道虛空小刃
                    if not rift["returned"]:
                        rift["returned"] = True
                        ret_cnt = int(self._sk["rift_return_blades"])
                        ret_spd = float(self._sk["rift_return_speed"]) * self._bullet_speed_mult
                        for i in range(ret_cnt):
                            frac = 0.0 if ret_cnt == 1 else (i / (ret_cnt - 1) - 0.5)
                            a = rift["angle"] + frac * rift["half_arc"] * 1.15
                            bx = rift["x"] + math.cos(a) * rift["max_radius"]
                            by = rift["y"] + math.sin(a) * rift["max_radius"]
                            inward_ang = a + math.pi
                            bullets.append(
                                _make_enemy_bullet(
                                    bx, by, inward_ang, ret_spd,
                                    damage=self.bullet_damage,
                                    sprite_name="bullet_void_pulse",
                                    color=COLORS["abyss_rift"],
                                    life=2.4,
                                    radius=4.5,
                                )
                            )
                    self._rift = None
                    self._set_state("stalk", (0.85 if p2 else 1.15) / self.attack_rate_mult, "")

        elif self._state == "sigil":
            # 慢步逼近維持壓力
            spd = 22.0 * self.effective_speed_mult
            self._move_axis_checked((dx / dist) * spd * dt, (dy / dist) * spd * dt, is_solid_rect)
            if self._sigil is not None:
                sg = self._sigil
                sg["rot"] += dt * (2.6 if sg["active"] else 1.3)
                if sg["warn"] > 0.0:
                    sg["warn"] = max(0.0, sg["warn"] - dt)
                    if sg["warn"] <= 0.0:
                        sg["active"] = True
                else:
                    sg["contract"] = max(0.0, sg["contract"] - dt)
                    prog = 1.0 - sg["contract"] / max(0.01, sg["contract_max"])
                    sg["r"] = sg["outer_r"] * (1.0 - prog) + 8.0 * prog
                    if sg["contract"] <= 0.0:
                        self._sigil = None
            if self._sigil is None or self._state_timer <= 0.0:
                self._sigil = None
                self._set_state("stalk", (0.95 if p2 else 1.25) / self.attack_rate_mult, "")

        elif self._state == "phantom_warn":
            self.vx = 0.0
            self.vy = 0.0
            if self._state_timer <= 0.0:
                self._set_state("phantom_active", float(self._sk["phantom_active_time"]), "影分身裁決")

        elif self._state == "phantom_active":
            self.vx = 0.0
            self.vy = 0.0
            if self._state_timer <= 0.0:
                self._phantoms.clear()
                self._phantom_beams.clear()
                self._set_state("stalk", 1.05 / self.attack_rate_mult, "")

        self.anim_time += dt * (6.0 if p2 else 4.0)
        return bullets

    def get_hazard_damage(self, player_rect: pygame.Rect) -> int:
        if not self.alive:
            return 0
        px, py = float(player_rect.centerx), float(player_rect.centery)
        pr = max(player_rect.w, player_rect.h) * 0.42

        # 暗影鎖鏈
        for ch in self._chains:
            if ch["warn"] <= 0.0 and ch["active"] > 0.0:
                if _dist_point_to_segment(px, py, ch["x1"], ch["y1"], ch["x2"], ch["y2"]) <= ch["half_w"] + pr * 0.6:
                    return self.bullet_damage

        # 虛空裂隙斬（150° 半月暗影波）
        if self._rift is not None and self._rift["active"] and not self._rift["parried"]:
            rift = self._rift
            dx = px - rift["x"]
            dy = py - rift["y"]
            d = math.hypot(dx, dy)
            if abs(d - rift["radius"]) <= 11.0 + pr * 0.5:
                if abs(_angle_diff(math.atan2(dy, dx), rift["angle"])) <= rift["half_arc"]:
                    return self.bullet_damage

        # 深淵審判陣（由外向內收縮圓環）
        if self._sigil is not None and self._sigil["active"]:
            sg = self._sigil
            d = math.hypot(px - sg["x"], py - sg["y"])
            if abs(d - sg["r"]) <= 6.5 + pr * 0.4:
                return self.bullet_damage

        # 影分身十字裁決光束
        if self._state == "phantom_active":
            for bm in self._phantom_beams:
                if _dist_point_to_segment(px, py, bm["x1"], bm["y1"], bm["x2"], bm["y2"]) <= bm["half_w"] + pr * 0.55:
                    return self.bullet_damage

        return 0

    def draw(
        self,
        surf: pygame.Surface,
        sprites: Any,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        # 瞬移殘影
        for ai in self._afterimages:
            a_frac = max(0.0, ai["ttl"] / max(0.01, ai["max_ttl"]))
            ghost = sprites.get("boss_1", flip=self.facing_left).copy()
            ghost.set_alpha(int(round(130 * a_frac)))
            surf.blit(ghost, ghost.get_rect(center=(int(round(ai["x"] - cam_x)), int(round(ai["y"] - cam_y - 2)))))

        # 深淵審判陣（旋轉六芒陣＋收縮環）
        if self._sigil is not None:
            sg = self._sigil
            gx = int(round(sg["x"] - cam_x))
            gy = int(round(sg["y"] - cam_y))
            r_out = int(round(sg["outer_r"]))
            rot = sg["rot"]
            s_col = COLORS["abyss_sigil"]
            pygame.draw.circle(surf, s_col, (gx, gy), r_out, 1)
            for tri_off in (0.0, math.pi / 3.0):
                pts = [
                    (
                        int(round(gx + math.cos(rot + tri_off + math.tau * i / 3.0) * (r_out - 4))),
                        int(round(gy + math.sin(rot + tri_off + math.tau * i / 3.0) * (r_out - 4))),
                    )
                    for i in range(3)
                ]
                pygame.draw.polygon(surf, s_col, pts, 1)
            if sg["active"]:
                cur_r = max(4, int(round(sg["r"])))
                pygame.draw.circle(surf, (255, 110, 210), (gx, gy), cur_r, 4)
                pygame.draw.circle(surf, (255, 230, 250), (gx, gy), cur_r, 1)

        # 暗影鎖鏈
        for ch in self._chains:
            p1 = (ch["x1"] - cam_x, ch["y1"] - cam_y)
            p2 = (ch["x2"] - cam_x, ch["y2"] - cam_y)
            if ch["warn"] > 0.0:
                _draw_dashed_line(surf, COLORS["abyss_chain"], p1, p2, 1, 5.0, 4.0)
                if ch["from_pillar"]:
                    pygame.draw.circle(surf, COLORS["abyss_chain_core"], (int(round(p1[0])), int(round(p1[1]))), 4, 1)
            else:
                pulse = math.sin(self._anim_t * 22.0) * 1.2
                _draw_beam(surf, p1[0], p1[1], p2[0], p2[1], COLORS["abyss_chain"], COLORS["abyss_chain_core"], ch["half_w"], pulse)
                pygame.draw.circle(surf, COLORS["abyss_chain_core"], (int(round(p1[0])), int(round(p1[1]))), 4)

        # 影分身十字裁決光束
        if self._state in ("phantom_warn", "phantom_active"):
            for bm in self._phantom_beams:
                p1 = (bm["x1"] - cam_x, bm["y1"] - cam_y)
                p2 = (bm["x2"] - cam_x, bm["y2"] - cam_y)
                if self._state == "phantom_warn":
                    col = COLORS["abyss_chain_core"] if bm["is_real"] else COLORS["abyss_chain"]
                    _draw_dashed_line(surf, col, p1, p2, 1, 5.0, 4.0)
                else:
                    pulse = math.sin(self._anim_t * 26.0) * 1.2
                    _draw_beam(surf, p1[0], p1[1], p2[0], p2[1], COLORS["abyss_chain"], COLORS["abyss_chain_core"], bm["half_w"], pulse)

            # 繪製 2 具半透明幻象
            for ph in self._phantoms:
                pimg = sprites.get("boss_1", flip=self.facing_left).copy()
                pimg.set_alpha(125)
                px = int(round(ph["x"] - cam_x))
                py = int(round(ph["y"] - cam_y))
                surf.blit(pimg, pimg.get_rect(center=(px, py - 2)))

        # 虛空裂隙斬預警與 150° 半月波
        if self._rift is not None:
            rf = self._rift
            rx = rf["x"] - cam_x
            ry = rf["y"] - cam_y
            if not rf["active"]:
                # 暗紅十字預警
                arm = 16
                pygame.draw.line(surf, COLORS["abyss_rift"], (int(rx - arm), int(ry - arm)), (int(rx + arm), int(ry + arm)), 2)
                pygame.draw.line(surf, COLORS["abyss_rift"], (int(rx + arm), int(ry - arm)), (int(rx - arm), int(ry + arm)), 2)
                for edge_s in (-1.0, 1.0):
                    ea = rf["angle"] + edge_s * rf["half_arc"]
                    _draw_dashed_line(surf, COLORS["abyss_rift"], (rx, ry), (rx + math.cos(ea) * rf["max_radius"], ry + math.sin(ea) * rf["max_radius"]), 1, 4.0, 4.0)
            else:
                pts = []
                steps = 14
                for i in range(steps + 1):
                    frac = -1.0 + 2.0 * (i / steps)
                    a = rf["angle"] + frac * rf["half_arc"]
                    pts.append((int(round(rx + math.cos(a) * rf["radius"])), int(round(ry + math.sin(a) * rf["radius"]))))
                if len(pts) >= 2:
                    pygame.draw.lines(surf, COLORS["abyss_rift"], False, pts, 9)
                    pygame.draw.lines(surf, (255, 225, 240), False, pts, 3)

        self._draw_slow_indicator(surf, sx, sy)
        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 12, sy + 10, 24, 7))

        # 真身高亮紫芯識別（影分身裁決期間尤為明顯）
        if self._state in ("phantom_warn", "phantom_active"):
            glow_r = int(round(19 + math.sin(self._anim_t * 14.0) * 2.0))
            pygame.draw.circle(surf, COLORS["abyss_chain_core"], (sx, sy - 2), glow_r, 2)

        frame = int(self.anim_time) % 2
        img = sprites.get(f"boss_{frame}", flip=self.facing_left, flash=self._is_flashing())
        surf.blit(img, img.get_rect(center=(sx, sy - 2)))

        if self.zhi_mark_timer > 0.0:
            pygame.draw.circle(surf, COLORS["confucius_zhi"], (sx, sy - 2), 20, 1)
        if self._state == "stunned" or self.stun_timer > 0.0:
            self._draw_stun_halo(surf, sx, sy, (255, 230, 120))
        self._draw_white_shield(surf, sx, sy - 2)


# ---------------------------------------------------------------------------
# 2F / 5F：冰霜巨像（冰晶十字雷射／碎冰稜鏡彈／連環冰刺陣／冰鏡風暴）
# ---------------------------------------------------------------------------


class FrostColossus(_BiomeBossBase):
    """2F 冰霜洞窟 Boss：冰霜巨像（二階 50% 白盾、緩速抗性 85%、石柱截斷旋轉雷射）。"""

    def __init__(
        self,
        x: float,
        y: float,
        hp_mult: float = 1.0,
        speed_mult: float = 1.0,
        bullet_speed_mult: float = 1.0,
        shield_bonus: float = 0.0,
        damage_bonus: int = 0,
        attack_rate_mult: float = 1.0,
    ) -> None:
        super().__init__(
            name="冰霜巨像",
            x=x,
            y=y,
            hp_mult=hp_mult * 1.12,
            speed_mult=speed_mult,
            bullet_speed_mult=bullet_speed_mult,
            phase2_shield_ratio=0.50,
            slow_resistance=0.85,
            min_slow_speed_mult=0.85,
            shield_slow_res_bonus=0.25,
            shield_bonus=shield_bonus,
            damage_bonus=damage_bonus,
            attack_rate_mult=attack_rate_mult,
        )
        self._sk = BOSS_SKILL_CFG["frost"]
        self._state = "stalk"
        self.state = "stalk"
        self._state_timer = 1.0
        self._cycle = 0

        # 十字雷射
        self._beam_base_angle = 0.0
        self._beam_elapsed = 0.0
        self._beam_total_dur = 1.15
        self.active_beams: list[dict[str, Any]] = []

        # 連環冰刺與薄冰
        self._spikes: list[dict[str, Any]] = []
        self._thin_ice: list[dict[str, float]] = []
        self._spike_spawn_left = 0
        self._spike_step_cd = 0.0
        self._spike_origin = (x, y)
        self._spike_dir = (1.0, 0.0)
        self._spike_index = 0

        # 冰鏡風暴與可擊碎小冰錐
        self._icicles: list[dict[str, Any]] = []
        self._sweep_cd = 0.0
        self._icicle_uid = 1
        self._blizzard_bounds: tuple[float, float, float, float] | None = None

    def _set_state(self, new_state: str, duration: float, hud_tag: str = "") -> None:
        self._state = new_state
        self.state = new_state
        self._state_timer = duration
        self.hud_tag = hud_tag

    def _recompute_cross_beams(self, is_solid_rect: Callable[[pygame.Rect], bool]) -> None:
        solid_fn = _resolve_bullet_solid_fn(is_solid_rect)
        half_w = float(self._sk["beam_half_width"])
        self.active_beams.clear()
        for i in range(4):
            ang = self._beam_base_angle + i * math.pi * 0.5
            ex, ey, blocked = _raycast_solid(self.x, self.y, math.cos(ang), math.sin(ang), 500.0, solid_fn, step=2.5)
            self.active_beams.append({
                "x1": self.x, "y1": self.y,
                "x2": ex, "y2": ey,
                "angle": ang,
                "half_w": half_w,
                "blocked": blocked,
                "length": math.hypot(ex - self.x, ey - self.y),
            })

    def _fire_prisms(self, player_x: float, player_y: float) -> list[Bullet]:
        p2 = self.phase >= 2
        count = int(self._sk["prism_count_p2"] if p2 else self._sk["prism_count_p1"])
        speed = float(self._sk["prism_speed_p2"] if p2 else self._sk["prism_speed_p1"]) * self._bullet_speed_mult
        aim = math.atan2(player_y - self.y, player_x - self.x)
        spread = math.radians(34.0)
        out: list[Bullet] = []
        for i in range(count):
            frac = 0.0 if count == 1 else (i / (count - 1) - 0.5)
            ang = aim + frac * spread
            out.append(
                PrismBullet(
                    x=self.x + math.cos(ang) * 16.0,
                    y=self.y + math.sin(ang) * 16.0,
                    vx=math.cos(ang) * speed,
                    vy=math.sin(ang) * speed,
                    damage=self.bullet_damage,
                    max_bounces=int(self._sk["prism_max_bounces"]),
                    split_count=int(self._sk["prism_split_count"]),
                    shard_speed=float(self._sk["prism_shard_speed"]) * self._bullet_speed_mult,
                    lifetime=float(self._sk["prism_ttl"]),
                    on_split=self._pending_bullets.extend,
                )
            )
        return out

    def _start_spikes(self, player_x: float, player_y: float) -> None:
        self._spike_spawn_left = int(self._sk["spike_count"])
        self._spike_step_cd = 0.0
        self._spike_index = 0
        self._spike_origin = (player_x, player_y)
        pvx, pvy = self._player_vel
        p_spd = math.hypot(pvx, pvy)
        if p_spd > 15.0:
            self._spike_dir = (pvx / p_spd, pvy / p_spd)
        else:
            dx = player_x - self.x
            dy = player_y - self.y
            d = math.hypot(dx, dy) or 1.0
            self._spike_dir = (dx / d, dy / d)
        self._set_state("spikes", 1.15, "連環冰刺陣")

    def _start_blizzard(self, is_solid_rect: Callable[[pygame.Rect], bool]) -> None:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        self._blizzard_bounds = bounds
        ic_min = int(self._sk["blizzard_icicles_min"])
        ic_max = int(self._sk["blizzard_icicles_max"])
        ic_cnt = random.randint(ic_min, ic_max)
        ic_hp = int(self._sk["icicle_hp"])

        self._icicles.clear()
        for i in range(ic_cnt):
            ang = math.tau * i / ic_cnt + random.uniform(-0.18, 0.18)
            rad = random.uniform(44.0, 92.0)
            ix, iy = _find_safe_spot(self.x + math.cos(ang) * rad, self.y + math.sin(ang) * rad, bounds, is_solid_rect, half_size=9, pad=22.0)
            self._icicles.append({
                "uid": self._icicle_uid,
                "x": ix,
                "y": iy,
                "hp": ic_hp,
                "max_hp": ic_hp,
                "r": 8.0,
                "alive": True,
                "flash": 0.0,
            })
            self._icicle_uid += 1

        self._sweep_cd = 0.28
        self._set_state("blizzard", float(self._sk["blizzard_duration"]), "冰鏡風暴")

    def is_on_thin_ice(self, rect: pygame.Rect) -> bool:
        """查詢目標是否站在連環冰刺殘留的 3.5s 薄冰帶上。"""
        cx, cy = float(rect.centerx), float(rect.centery)
        for ti in self._thin_ice:
            if (cx - ti["x"]) ** 2 + (cy - ti["y"]) ** 2 <= ti["r"] ** 2:
                return True
        return False

    def hit_destructible(
        self,
        rect: pygame.Rect,
        damage: int,
        covers_fn: Callable[[float, float], bool] | None = None,
        hit_ids: set[int] | None = None,
    ) -> list[dict[str, Any]]:
        """處理子彈或近戰斬擊擊碎冰鏡風暴小冰錐，回傳消彈波事件列表。"""
        self.last_destructible_hit = False
        shatters: list[dict[str, Any]] = []
        if damage <= 0 or not self._icicles:
            return shatters

        clear_r = float(self._sk["icicle_clear_radius"])
        for ic in self._icicles:
            if not ic["alive"]:
                continue
            uid = int(ic["uid"]) + 900000
            if hit_ids is not None and uid in hit_ids:
                continue
            ir = int(round(ic["r"]))
            ic_rect = pygame.Rect(int(round(ic["x"] - ir)), int(round(ic["y"] - ir)), ir * 2, ir * 2)
            hit = ic_rect.colliderect(rect)
            if not hit and covers_fn is not None:
                hit = bool(covers_fn(ic["x"], ic["y"]))
            elif covers_fn is not None and hit:
                hit = bool(covers_fn(ic["x"], ic["y"])) or ic_rect.colliderect(rect)
            if not hit:
                continue

            self.last_destructible_hit = True
            if hit_ids is not None:
                hit_ids.add(uid)
            ic["hp"] -= int(damage)
            ic["flash"] = 0.1
            if ic["hp"] <= 0:
                ic["alive"] = False
                shatters.append({
                    "x": ic["x"],
                    "y": ic["y"],
                    "clear_radius": clear_r,
                    "color": COLORS["frost_beam_core"],
                })
            if covers_fn is None:
                # 單發子彈僅擊中一顆小冰錐
                break

        self._icicles = [ic for ic in self._icicles if ic["alive"]]
        return shatters

    def update(
        self,
        dt: float,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> list[Bullet]:
        if not self.alive:
            return []

        self._anim_t += dt
        self._track_player(dt, player_x, player_y)
        self._decay_base_timers(dt, is_solid_rect)
        self._check_phase2_transition()
        if self.overdrunk_cd > 0.0:
            self.overdrunk_cd = max(0.0, self.overdrunk_cd - dt)
        if self.zhi_mark_timer > 0.0:
            self.zhi_mark_timer = max(0.0, self.zhi_mark_timer - dt)
        if self.stun_timer > 0.0:
            self.stun_timer = max(0.0, self.stun_timer - dt)
            self.vx = 0.0
            self.vy = 0.0
            return []

        # 更新薄冰與冰刺
        for ti in self._thin_ice:
            ti["ttl"] -= dt
        self._thin_ice = [ti for ti in self._thin_ice if ti["ttl"] > 0.0]

        for ic in self._icicles:
            if ic["flash"] > 0.0:
                ic["flash"] = max(0.0, ic["flash"] - dt)

        for sp in self._spikes:
            if sp["warn"] > 0.0:
                sp["warn"] = max(0.0, sp["warn"] - dt)
            else:
                sp["burst"] = max(0.0, sp["burst"] - dt)
                if sp["burst"] <= 0.0 and not sp["iced"]:
                    sp["iced"] = True
                    self._thin_ice.append({
                        "x": sp["x"],
                        "y": sp["y"],
                        "r": float(self._sk["thin_ice_radius"]),
                        "ttl": float(self._sk["thin_ice_duration"]),
                    })
        self._spikes = [sp for sp in self._spikes if sp["warn"] > 0.0 or sp["burst"] > 0.0]

        # 持續依排程生成連環冰刺（即使切換至 stalk 也能完成）
        if self._spike_spawn_left > 0:
            self._spike_step_cd -= dt
            if self._spike_step_cd <= 0.0:
                self._spike_step_cd = float(self._sk["spike_step_interval"])
                bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
                step_d = float(self._sk["spike_spacing"]) * self._spike_index
                sx = self._spike_origin[0] + self._spike_dir[0] * step_d
                sy = self._spike_origin[1] + self._spike_dir[1] * step_d
                sx, sy = _clamp_pos(sx, sy, bounds, pad=16.0)
                if not is_solid_rect(pygame.Rect(int(round(sx - 6)), int(round(sy - 6)), 12, 12)):
                    self._spikes.append({
                        "x": sx, "y": sy,
                        "r": 14.0,
                        "warn": float(self._sk["spike_warn_time"]),
                        "warn_max": float(self._sk["spike_warn_time"]),
                        "burst": float(self._sk["spike_burst_time"]),
                        "iced": False,
                    })
                self._spike_index += 1
                self._spike_spawn_left -= 1

        bullets: list[Bullet] = self._drain_pending_bullets()
        p2 = self.phase >= 2
        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.hypot(dx, dy) or 1.0
        self.facing_left = dx < 0.0
        self._state_timer -= dt

        if self._state == "stalk":
            spd = (42.0 if p2 else 32.0) * self.effective_speed_mult
            nx, ny = dx / dist, dy / dist
            if dist > 98.0:
                self.vx, self.vy = nx * spd, ny * spd
            elif dist < 52.0:
                self.vx, self.vy = -nx * spd * 0.5, -ny * spd * 0.5
            else:
                self.vx, self.vy = -ny * spd * 0.55, nx * spd * 0.55
            self._move_axis_checked(self.vx * dt, self.vy * dt, is_solid_rect)

            if self._state_timer <= 0.0:
                if self._p2_ult_queued and p2:
                    self._p2_ult_queued = False
                    self._start_blizzard(is_solid_rect)
                else:
                    seq = ("beam", "prism", "spikes", "blizzard") if p2 else ("beam", "prism", "spikes")
                    choice = seq[self._cycle % len(seq)]
                    self._cycle += 1
                    if choice == "beam":
                        self._beam_base_angle = math.atan2(dy, dx)
                        self._beam_elapsed = 0.0
                        self._beam_total_dur = float(self._sk["beam_fire_time_p2"] if p2 else self._sk["beam_fire_time_p1"])
                        self._recompute_cross_beams(is_solid_rect)
                        self._set_state("beam_warn", float(self._sk["beam_warn_time"]), "冰晶雷射")
                    elif choice == "prism":
                        bullets.extend(self._fire_prisms(player_x, player_y))
                        self._set_state("stalk", (1.25 if p2 else 1.5) / self.attack_rate_mult, "")
                    elif choice == "spikes":
                        self._start_spikes(player_x, player_y)
                    else:
                        self._start_blizzard(is_solid_rect)

        elif self._state == "beam_warn":
            self.vx = 0.0
            self.vy = 0.0
            self._recompute_cross_beams(is_solid_rect)
            if self._state_timer <= 0.0:
                self._beam_elapsed = 0.0
                self._set_state("beam_fire", self._beam_total_dur, "冰晶雷射")

        elif self._state == "beam_fire":
            self.vx = 0.0
            self.vy = 0.0
            self._beam_elapsed += dt
            if p2:
                # P2 順時針緩慢旋轉 75°（Pygame Y 向下，角度增加即順時針）
                rot_rad = math.radians(float(self._sk["beam_rotate_deg_p2"]))
                self._beam_base_angle += (rot_rad / max(0.01, self._beam_total_dur)) * dt
            self._recompute_cross_beams(is_solid_rect)
            if self._state_timer <= 0.0:
                self.active_beams.clear()
                self._set_state("stalk", (0.95 if p2 else 1.25) / self.attack_rate_mult, "")

        elif self._state == "spikes":
            spd = 24.0 * self.effective_speed_mult
            self._move_axis_checked((dx / dist) * spd * dt, (dy / dist) * spd * dt, is_solid_rect)
            if self._state_timer <= 0.0:
                self._set_state("stalk", (0.95 if p2 else 1.2) / self.attack_rate_mult, "")

        elif self._state == "blizzard":
            self.vx = 0.0
            self.vy = 0.0
            self._sweep_cd -= dt
            if self._sweep_cd <= 0.0:
                self._sweep_cd = 0.42 / self.attack_rate_mult
                bounds = self._blizzard_bounds or _get_room_bounds(self.x, self.y, is_solid_rect)
                # 場邊連線掃射（左右或上下對向發射冰屑）
                horiz = random.random() < 0.6
                spd_s = 108.0 * self._bullet_speed_mult
                if horiz:
                    y_pos = random.uniform(bounds[1] + 18.0, bounds[3] - 18.0)
                    bullets.append(_make_enemy_bullet(bounds[0] + 6.0, y_pos, 0.0, spd_s, self.bullet_damage, "bullet_boss_frost_shard", COLORS["frost_beam"], 3.4, 3.5))
                    bullets.append(_make_enemy_bullet(bounds[2] - 6.0, y_pos, math.pi, spd_s, self.bullet_damage, "bullet_boss_frost_shard", COLORS["frost_beam"], 3.4, 3.5))
                else:
                    x_pos = random.uniform(bounds[0] + 18.0, bounds[2] - 18.0)
                    bullets.append(_make_enemy_bullet(x_pos, bounds[1] + 6.0, math.pi * 0.5, spd_s, self.bullet_damage, "bullet_boss_frost_shard", COLORS["frost_beam"], 3.4, 3.5))
                    bullets.append(_make_enemy_bullet(x_pos, bounds[3] - 6.0, -math.pi * 0.5, spd_s, self.bullet_damage, "bullet_boss_frost_shard", COLORS["frost_beam"], 3.4, 3.5))

            if self._state_timer <= 0.0 or not self._icicles:
                self._icicles.clear()
                self._set_state("stalk", 1.1 / self.attack_rate_mult, "")

        self.anim_time += dt * (5.5 if p2 else 3.8)
        return bullets

    def get_hazard_damage(self, player_rect: pygame.Rect) -> int:
        if not self.alive:
            return 0
        px, py = float(player_rect.centerx), float(player_rect.centery)
        pr = max(player_rect.w, player_rect.h) * 0.42

        if self._state == "beam_fire":
            for bm in self.active_beams:
                if _dist_point_to_segment(px, py, bm["x1"], bm["y1"], bm["x2"], bm["y2"]) <= bm["half_w"] + pr * 0.55:
                    return self.bullet_damage

        for sp in self._spikes:
            if sp["warn"] <= 0.0 and sp["burst"] > 0.0:
                if math.hypot(px - sp["x"], py - sp["y"]) <= sp["r"] + pr * 0.4:
                    return self.bullet_damage

        return 0

    def draw(
        self,
        surf: pygame.Surface,
        sprites: Any,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        # 薄冰帶（3.5s）
        for ti in self._thin_ice:
            tx = int(round(ti["x"] - cam_x))
            ty = int(round(ti["y"] - cam_y))
            r = int(round(ti["r"]))
            alpha = min(145, int(round(145 * (ti["ttl"] / 0.8)))) if ti["ttl"] < 0.8 else 145
            ice_s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(ice_s, (*COLORS["frost_ice_thin"], alpha), (r + 2, r + 2), r)
            pygame.draw.circle(ice_s, (*COLORS["frost_beam_core"], min(210, alpha + 45)), (r + 2, r + 2), r, 1)
            pygame.draw.line(ice_s, (235, 252, 255, alpha), (r - 4, r - 2), (r + 5, r + 3), 1)
            surf.blit(ice_s, (tx - r - 2, ty - r - 2))

        # 連環冰刺裂縫預警與爆發
        for sp in self._spikes:
            px = int(round(sp["x"] - cam_x))
            py = int(round(sp["y"] - cam_y))
            r = int(round(sp["r"]))
            if sp["warn"] > 0.0:
                pygame.draw.circle(surf, COLORS["frost_beam"], (px, py), r, 1)
                pygame.draw.line(surf, COLORS["frost_beam_core"], (px - r + 2, py), (px + r - 2, py), 1)
                pygame.draw.line(surf, COLORS["frost_beam_core"], (px, py - r + 2), (px, py + r - 2), 1)
            else:
                pts = [(px, py - 15), (px + 7, py + 4), (px - 7, py + 4)]
                pygame.draw.polygon(surf, COLORS["frost_beam"], pts)
                pygame.draw.polygon(surf, COLORS["frost_beam_core"], pts, 1)

        # 冰晶十字雷射（石柱截斷）
        if self._state in ("beam_warn", "beam_fire"):
            for bm in self.active_beams:
                p1 = (bm["x1"] - cam_x, bm["y1"] - cam_y)
                p2 = (bm["x2"] - cam_x, bm["y2"] - cam_y)
                if self._state == "beam_warn":
                    _draw_dashed_line(surf, COLORS["frost_beam_core"], p1, p2, 1, 5.0, 4.0)
                else:
                    pulse = math.sin(self._anim_t * 24.0) * 1.3
                    _draw_beam(surf, p1[0], p1[1], p2[0], p2[1], COLORS["frost_beam"], COLORS["frost_beam_core"], bm["half_w"], pulse)

        # 可擊碎小冰錐
        for ic in self._icicles:
            ix = int(round(ic["x"] - cam_x))
            iy = int(round(ic["y"] - cam_y))
            col = (255, 255, 255) if ic["flash"] > 0.0 else COLORS["frost_beam"]
            pts = [(ix, iy - 9), (ix + 6, iy), (ix, iy + 8), (ix - 6, iy)]
            pygame.draw.polygon(surf, col, pts)
            pygame.draw.polygon(surf, COLORS["frost_beam_core"], pts, 1)
            if ic["hp"] < ic["max_hp"]:
                bw = 12
                fw = max(1, int(round(bw * ic["hp"] / max(1, ic["max_hp"]))))
                pygame.draw.rect(surf, (30, 50, 75), (ix - 6, iy - 13, bw, 2))
                pygame.draw.rect(surf, COLORS["frost_beam_core"], (ix - 6, iy - 13, fw, 2))

        self._draw_slow_indicator(surf, sx, sy)
        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 13, sy + 11, 26, 7))

        if self._state == "blizzard":
            pygame.draw.circle(surf, COLORS["frost_beam_core"], (sx, sy - 2), 23, 2)

        flashing = self._is_flashing()
        jitter_x = random.randint(-1, 1) if self._state == "beam_warn" else 0
        body_key = "boss_frost_1" if (self.phase >= 2 or self._state == "beam_fire") else "boss_frost_0"
        body_img = sprites.get(body_key, flash=flashing)
        fist_img = sprites.get("boss_frost_fist", flash=flashing)
        bob = int(round(math.sin(self._anim_t * 3.0) * 1.5))
        bx = sx + jitter_x
        by = sy - 3 + bob
        fist_l = int(round(math.sin(self._anim_t * 4.5) * 3.0))
        fist_r = int(round(math.sin(self._anim_t * 4.5 + math.pi) * 3.0))
        surf.blit(body_img, body_img.get_rect(center=(bx, by)))
        surf.blit(fist_img, fist_img.get_rect(center=(bx - 17, by + 3 + fist_l)))
        surf.blit(sprites.get("boss_frost_fist", flip=True, flash=flashing), fist_img.get_rect(center=(bx + 17, by + 3 + fist_r)))
        if self.zhi_mark_timer > 0.0:
            pygame.draw.circle(surf, COLORS["confucius_zhi"], (bx, by), 21, 1)
        if self.stun_timer > 0.0:
            self._draw_stun_halo(surf, bx, by + 3, (255, 230, 120))
        self._draw_white_shield(surf, sx, sy - 3)


# ---------------------------------------------------------------------------
# 3F / 6F：熔岩領主（躍遷流星砸／地殼噴泉裂縫／煉獄熔渣迫擊砲／超新星過載）
# ---------------------------------------------------------------------------


class MagmaLord(_BiomeBossBase):
    """3F 熔岩遺跡 Boss：熔岩領主（二階 45% 白盾、緩速抗性 65%、過熱硬直 1.8s 受傷 ×1.35）。"""

    def __init__(
        self,
        x: float,
        y: float,
        hp_mult: float = 1.0,
        speed_mult: float = 1.0,
        bullet_speed_mult: float = 1.0,
        shield_bonus: float = 0.0,
        damage_bonus: int = 0,
        attack_rate_mult: float = 1.0,
    ) -> None:
        super().__init__(
            name="熔岩領主",
            x=x,
            y=y,
            hp_mult=hp_mult * 1.2,
            speed_mult=speed_mult,
            bullet_speed_mult=bullet_speed_mult,
            phase2_shield_ratio=0.45,
            slow_resistance=0.65,
            min_slow_speed_mult=0.75,
            shield_slow_res_bonus=0.25,
            shield_bonus=shield_bonus,
            damage_bonus=damage_bonus,
            attack_rate_mult=attack_rate_mult,
        )
        self._sk = BOSS_SKILL_CFG["magma"]
        self._state = "stalk"
        self.state = "stalk"
        self._state_timer = 1.0
        self._cycle = 0

        # 躍遷流星砸
        self._leap_start = (x, y)
        self._leap_target = (x, y)
        self._leap_dur = float(self._sk["meteor_leap_time"])
        self._leap_height = 0.0
        self._shockwaves: list[dict[str, float]] = []

        # 地殼噴泉裂縫與熔岩池
        self._fissures: list[dict[str, Any]] = []
        self._lava_pools: list[dict[str, float]] = []

        # 煉獄熔渣迫擊砲
        self._mortars: list[dict[str, Any]] = []

        # 超新星過載（外圍岩漿縮圈＋2波隕石雨＋超大十字地火）
        self._meltdown_bounds: tuple[float, float, float, float] | None = None
        self._meltdown_border = 0.0
        self._meltdown_wave = 0
        self._meltdown_meteors: list[dict[str, float]] = []
        self._meltdown_cross: dict[str, float] | None = None
        self._meltdown_elapsed = 0.0
        self._meltdown_wave2_spawned = False

    @property
    def current_contact_damage(self) -> int:
        if self._state == "meteor_leap":
            return 0
        return self.contact_damage

    def _set_state(self, new_state: str, duration: float, hud_tag: str = "") -> None:
        self._state = new_state
        self.state = new_state
        self._state_timer = duration
        self.hud_tag = hud_tag
        if new_state == "overheat":
            self.damage_taken_mult = float(self._sk["overheat_dmg_mult"])
        else:
            self.damage_taken_mult = 1.0

    def _start_meteor_leap(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        tx, ty = _find_safe_spot(player_x, player_y, bounds, is_solid_rect, half_size=13, pad=20.0)
        self._leap_start = (self.x, self.y)
        self._leap_target = (tx, ty)
        self._leap_dur = float(self._sk["meteor_leap_time"])
        self._leap_height = 0.0
        self._set_state("meteor_leap", self._leap_dur, "躍遷流星砸")

    def _start_fissure(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        arms = int(self._sk["fissure_arms"])
        segs = int(self._sk["fissure_segments"])
        spacing = float(self._sk["fissure_seg_spacing"])
        warn_base = float(self._sk["fissure_warn_time"])
        step_dt = float(self._sk["fissure_step_interval"])
        erupt_t = float(self._sk["fissure_erupt_time"])
        aim = math.atan2(player_y - self.y, player_x - self.x)

        for a_idx in range(arms):
            ang = aim + math.tau * a_idx / arms
            for s_idx in range(1, segs + 1):
                fx = self.x + math.cos(ang) * (s_idx * spacing)
                fy = self.y + math.sin(ang) * (s_idx * spacing)
                if fx < bounds[0] + 8.0 or fx > bounds[2] - 8.0 or fy < bounds[1] + 8.0 or fy > bounds[3] - 8.0:
                    break
                if is_solid_rect(pygame.Rect(int(round(fx - 5)), int(round(fy - 5)), 10, 10)):
                    break
                self._fissures.append({
                    "x": fx,
                    "y": fy,
                    "r": 13.0,
                    "warn": warn_base + (s_idx - 1) * step_dt,
                    "warn_max": warn_base + (s_idx - 1) * step_dt,
                    "erupt": erupt_t,
                    "pooled": False,
                })

        self._set_state("fissure", warn_base + segs * step_dt + erupt_t * 0.5, "地殼噴泉裂縫")

    def _start_mortar(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> list[Bullet]:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        count = int(self._sk["mortar_count"])
        flight_t = float(self._sk["mortar_flight_time"])
        for i in range(count):
            if i == 0:
                tx, ty = _clamp_pos(player_x, player_y, bounds, pad=18.0)
            else:
                ang = random.uniform(0.0, math.tau)
                rad = random.uniform(28.0, 62.0)
                tx, ty = _clamp_pos(player_x + math.cos(ang) * rad, player_y + math.sin(ang) * rad, bounds, pad=18.0)
            self._mortars.append({
                "sx": self.x, "sy": self.y,
                "tx": tx, "ty": ty,
                "elapsed": 0.0,
                "dur": flight_t + i * 0.08,
            })

        out: list[Bullet] = []
        if self.phase >= 2:
            # P2 追加 1 顆沿牆彈跳「熔核炎輪」
            aim = math.atan2(player_y - self.y, player_x - self.x) + 0.35
            w_spd = float(self._sk["wheel_speed"]) * self._bullet_speed_mult
            out.append(
                MagmaWheelBullet(
                    x=self.x + math.cos(aim) * 18.0,
                    y=self.y + math.sin(aim) * 18.0,
                    vx=math.cos(aim) * w_spd,
                    vy=math.sin(aim) * w_spd,
                    damage=self.bullet_damage,
                    max_bounces=int(self._sk["wheel_max_bounces"]),
                    lifetime=float(self._sk["wheel_ttl"]),
                )
            )

        self._set_state("mortar", flight_t + 0.35, "熔渣迫擊砲")
        return out

    def _spawn_meteor_wave(self, player_x: float, player_y: float, bounds: tuple[float, float, float, float]) -> None:
        cnt = int(self._sk["meltdown_wave_meteors"])
        warn_t = float(self._sk["meltdown_meteor_warn"])
        for i in range(cnt):
            if i == 0:
                tx, ty = _clamp_pos(player_x, player_y, bounds, pad=26.0)
            else:
                tx = random.uniform(bounds[0] + 28.0, bounds[2] - 28.0)
                ty = random.uniform(bounds[1] + 28.0, bounds[3] - 28.0)
            self._meltdown_meteors.append({"x": tx, "y": ty, "r": 20.0, "warn": warn_t, "warn_max": warn_t, "burst": 0.0})

    def _start_meltdown(
        self,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> None:
        bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
        self._meltdown_bounds = bounds
        self._meltdown_border = 0.0
        self._meltdown_elapsed = 0.0
        self._meltdown_wave2_spawned = False
        self._meltdown_meteors.clear()
        self._meltdown_cross = None
        self._spawn_meteor_wave(player_x, player_y, bounds)
        total_dur = float(self._sk["meltdown_meteor_warn"]) * 2.0 + float(self._sk["meltdown_cross_warn"]) + float(self._sk["meltdown_cross_active"]) + 0.15
        self._set_state("meltdown", total_dur, "超新星過載")

    def update(
        self,
        dt: float,
        player_x: float,
        player_y: float,
        is_solid_rect: Callable[[pygame.Rect], bool],
    ) -> list[Bullet]:
        if not self.alive:
            return []

        self._anim_t += dt
        self._track_player(dt, player_x, player_y)
        self._decay_base_timers(dt, is_solid_rect)
        self._check_phase2_transition()
        if self.overdrunk_cd > 0.0:
            self.overdrunk_cd = max(0.0, self.overdrunk_cd - dt)
        if self.zhi_mark_timer > 0.0:
            self.zhi_mark_timer = max(0.0, self.zhi_mark_timer - dt)
        if self.stun_timer > 0.0:
            self.stun_timer = max(0.0, self.stun_timer - dt)
            self.vx = 0.0
            self.vy = 0.0
            return []

        bullets: list[Bullet] = self._drain_pending_bullets()
        p2 = self.phase >= 2
        dx = player_x - self.x
        dy = player_y - self.y
        dist = math.hypot(dx, dy) or 1.0
        self.facing_left = dx < 0.0

        # 更新擴散火環
        for sw in self._shockwaves:
            sw["r"] += sw["speed"] * dt
        self._shockwaves = [sw for sw in self._shockwaves if sw["r"] < sw["max_r"]]

        # 更新熔岩池
        for pool in self._lava_pools:
            pool["ttl"] -= dt
        self._lava_pools = [p for p in self._lava_pools if p["ttl"] > 0.0]

        # 更新裂縫噴泉
        for fs in self._fissures:
            if fs["warn"] > 0.0:
                fs["warn"] = max(0.0, fs["warn"] - dt)
            else:
                fs["erupt"] = max(0.0, fs["erupt"] - dt)
                if fs["erupt"] <= 0.0 and not fs["pooled"]:
                    fs["pooled"] = True
                    self._lava_pools.append({
                        "x": fs["x"], "y": fs["y"], "r": 14.0,
                        "ttl": float(self._sk["fissure_pool_ttl"]),
                        "max_ttl": float(self._sk["fissure_pool_ttl"]),
                    })
        self._fissures = [fs for fs in self._fissures if fs["warn"] > 0.0 or fs["erupt"] > 0.0]

        # 更新迫擊砲熔球
        still_mortars = []
        for mt in self._mortars:
            mt["elapsed"] += dt
            if mt["elapsed"] >= mt["dur"]:
                tx, ty = mt["tx"], mt["ty"]
                sh_spd = float(self._sk["mortar_shard_speed"]) * self._bullet_speed_mult
                for k in range(4):
                    ang = k * math.pi * 0.5
                    bullets.append(
                        _make_enemy_bullet(
                            tx, ty, ang, sh_spd,
                            damage=self.bullet_damage,
                            sprite_name="bullet_boss_magma_fire",
                            color=COLORS["magma_ring"],
                            life=2.5,
                            radius=4.0,
                        )
                    )
                self._lava_pools.append({
                    "x": tx, "y": ty,
                    "r": float(self._sk["mortar_pool_radius"]),
                    "ttl": float(self._sk["mortar_pool_ttl"]),
                    "max_ttl": float(self._sk["mortar_pool_ttl"]),
                })
            else:
                still_mortars.append(mt)
        self._mortars = still_mortars

        # 更新超新星隕石雨
        for mm in self._meltdown_meteors:
            if mm["warn"] > 0.0:
                mm["warn"] = max(0.0, mm["warn"] - dt)
                if mm["warn"] <= 0.0:
                    mm["burst"] = 0.25
                    self._lava_pools.append({"x": mm["x"], "y": mm["y"], "r": 16.0, "ttl": 2.0, "max_ttl": 2.0})
            else:
                mm["burst"] = max(0.0, mm["burst"] - dt)
        self._meltdown_meteors = [mm for mm in self._meltdown_meteors if mm["warn"] > 0.0 or mm["burst"] > 0.0]

        self._state_timer -= dt

        if self._state == "overheat":
            self.vx = 0.0
            self.vy = 0.0
            if self._state_timer <= 0.0:
                self._set_state("stalk", 0.9 / self.attack_rate_mult, "")

        elif self._state == "stalk":
            spd = (40.0 if p2 else 31.0) * self.effective_speed_mult
            nx, ny = dx / dist, dy / dist
            if dist > 86.0:
                self.vx, self.vy = nx * spd, ny * spd
            elif dist < 48.0:
                self.vx, self.vy = -nx * spd * 0.55, -ny * spd * 0.55
            else:
                self.vx, self.vy = -ny * spd * 0.45, nx * spd * 0.45
            self._move_axis_checked(self.vx * dt, self.vy * dt, is_solid_rect)

            if self._state_timer <= 0.0:
                if self._p2_ult_queued and p2:
                    self._p2_ult_queued = False
                    self._start_meltdown(player_x, player_y, is_solid_rect)
                else:
                    seq = ("meteor", "fissure", "mortar", "meltdown") if p2 else ("meteor", "fissure", "mortar")
                    choice = seq[self._cycle % len(seq)]
                    self._cycle += 1
                    if choice == "meteor":
                        self._start_meteor_leap(player_x, player_y, is_solid_rect)
                    elif choice == "fissure":
                        self._start_fissure(player_x, player_y, is_solid_rect)
                    elif choice == "mortar":
                        bullets.extend(self._start_mortar(player_x, player_y, is_solid_rect))
                    else:
                        self._start_meltdown(player_x, player_y, is_solid_rect)

        elif self._state == "meteor_leap":
            prog = 1.0 - max(0.0, self._state_timer) / max(0.01, self._leap_dur)
            self.x = self._leap_start[0] + (self._leap_target[0] - self._leap_start[0]) * prog
            self.y = self._leap_start[1] + (self._leap_target[1] - self._leap_start[1]) * prog
            self._leap_height = math.sin(prog * math.pi) * 34.0
            if self._state_timer <= 0.0:
                self._leap_height = 0.0
                bounds = _get_room_bounds(self.x, self.y, is_solid_rect)
                self.x, self.y = _find_safe_spot(self.x, self.y, bounds, is_solid_rect, half_size=13, pad=18.0)
                self._shockwaves.append({
                    "x": self.x,
                    "y": self.y,
                    "r": 16.0,
                    "max_r": float(self._sk["meteor_ring_max_r"]),
                    "speed": float(self._sk["meteor_ring_speed"]),
                })
                self._set_state("stalk", (0.95 if p2 else 1.25) / self.attack_rate_mult, "")

        elif self._state == "fissure":
            self.vx = 0.0
            self.vy = 0.0
            if self._state_timer <= 0.0:
                self._set_state("stalk", (0.9 if p2 else 1.2) / self.attack_rate_mult, "")

        elif self._state == "mortar":
            self.vx = 0.0
            self.vy = 0.0
            if self._state_timer <= 0.0:
                self._set_state("stalk", (0.9 if p2 else 1.15) / self.attack_rate_mult, "")

        elif self._state == "meltdown":
            self.vx = 0.0
            self.vy = 0.0
            self._meltdown_elapsed += dt
            bounds = self._meltdown_bounds or _get_room_bounds(self.x, self.y, is_solid_rect)
            b_max = float(self._sk["meltdown_border_max"])
            w_warn = float(self._sk["meltdown_meteor_warn"])
            c_warn = float(self._sk["meltdown_cross_warn"])
            c_act = float(self._sk["meltdown_cross_active"])
            self._meltdown_border = min(b_max, (self._meltdown_elapsed / max(0.01, w_warn * 2.0)) * b_max)

            if not self._meltdown_wave2_spawned and self._meltdown_elapsed >= w_warn:
                self._meltdown_wave2_spawned = True
                self._spawn_meteor_wave(player_x, player_y, bounds)

            if self._meltdown_cross is None and self._meltdown_elapsed >= w_warn * 2.0:
                self._meltdown_cross = {
                    "x": self.x, "y": self.y,
                    "warn": c_warn, "active": c_act,
                    "half_w": 14.0,
                }
            elif self._meltdown_cross is not None:
                mc = self._meltdown_cross
                if mc["warn"] > 0.0:
                    mc["warn"] = max(0.0, mc["warn"] - dt)
                else:
                    mc["active"] = max(0.0, mc["active"] - dt)
                    if mc["active"] <= 0.0:
                        self._meltdown_cross = None
                        self._meltdown_border = 0.0
                        # 超新星結束後進入 1.8s 過熱硬直（受傷 ×1.35）
                        self._set_state("overheat", float(self._sk["overheat_duration"]), "過熱 ×1.35")

            if self._state == "meltdown" and self._state_timer <= 0.0:
                self._meltdown_cross = None
                self._meltdown_border = 0.0
                self._set_state("overheat", float(self._sk["overheat_duration"]), "過熱 ×1.35")

        self.anim_time += dt * (5.8 if p2 else 4.0)
        return bullets

    def get_hazard_damage(self, player_rect: pygame.Rect) -> int:
        if not self.alive:
            return 0
        px, py = float(player_rect.centerx), float(player_rect.centery)
        pr = max(player_rect.w, player_rect.h) * 0.42

        # 流星砸擴散火環衝擊波
        for sw in self._shockwaves:
            if abs(math.hypot(px - sw["x"], py - sw["y"]) - sw["r"]) <= 8.5 + pr * 0.4:
                return self.bullet_damage

        # 地殼噴泉裂縫火柱
        for fs in self._fissures:
            if fs["warn"] <= 0.0 and fs["erupt"] > 0.0:
                if math.hypot(px - fs["x"], py - fs["y"]) <= fs["r"] + pr * 0.45:
                    return self.bullet_damage

        # 超新星隕石雨爆發
        for mm in self._meltdown_meteors:
            if mm["warn"] <= 0.0 and mm["burst"] > 0.0:
                if math.hypot(px - mm["x"], py - mm["y"]) <= mm["r"] + pr * 0.45:
                    return self.bullet_damage

        # 超新星超大十字地火
        if self._meltdown_cross is not None and self._meltdown_cross["warn"] <= 0.0 and self._meltdown_cross["active"] > 0.0:
            mc = self._meltdown_cross
            if abs(px - mc["x"]) <= mc["half_w"] + pr * 0.45 or abs(py - mc["y"]) <= mc["half_w"] + pr * 0.45:
                return self.bullet_damage

        # 外圍滲出岩漿縮圈
        if self._state == "meltdown" and self._meltdown_border > 2.0 and self._meltdown_bounds is not None:
            bx0, by0, bx1, by1 = self._meltdown_bounds
            bd = self._meltdown_border
            if px < bx0 + bd or px > bx1 - bd or py < by0 + bd or py > by1 - bd:
                return 1

        # 熔岩殘留池
        for pool in self._lava_pools:
            if math.hypot(px - pool["x"], py - pool["y"]) <= pool["r"] + 2.0:
                return 1

        return 0

    def draw(
        self,
        surf: pygame.Surface,
        sprites: Any,
        cam_x: float,
        cam_y: float,
    ) -> None:
        if not self.alive:
            return
        sx = int(round(self.x - cam_x))
        sy = int(round(self.y - cam_y))

        # 超新星外圍岩漿縮圈
        if self._state == "meltdown" and self._meltdown_border > 1.0 and self._meltdown_bounds is not None:
            bx0, by0, bx1, by1 = self._meltdown_bounds
            bd = int(round(self._meltdown_border))
            x0, y0 = int(round(bx0 - cam_x)), int(round(by0 - cam_y))
            w = max(1, int(round(bx1 - bx0)))
            h = max(1, int(round(by1 - by0)))
            lava_rim = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(lava_rim, (255, 85, 25, 110), (0, 0, w, h), bd * 2)
            pygame.draw.rect(lava_rim, (255, 195, 70, 210), (bd, bd, max(1, w - bd * 2), max(1, h - bd * 2)), 2)
            surf.blit(lava_rim, (x0, y0))

        # 熔岩池
        for pool in self._lava_pools:
            px = int(round(pool["x"] - cam_x))
            py = int(round(pool["y"] - cam_y))
            r = int(round(pool["r"]))
            alpha = min(180, int(round(180 * (pool["ttl"] / 0.8)))) if pool["ttl"] < 0.8 else 180
            p_surf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(p_surf, (195, 48, 22, alpha), (r + 2, r + 2), r)
            pygame.draw.circle(p_surf, (255, 145, 50, min(230, alpha + 35)), (r + 2, r + 2), max(2, r - 4))
            surf.blit(p_surf, (px - r - 2, py - r - 2))

        # 地殼噴泉裂縫
        for fs in self._fissures:
            fx = int(round(fs["x"] - cam_x))
            fy = int(round(fs["y"] - cam_y))
            r = int(round(fs["r"]))
            if fs["warn"] > 0.0:
                pygame.draw.circle(surf, COLORS["magma_fissure"], (fx, fy), r, 1)
                pygame.draw.line(surf, COLORS["magma_ring"], (fx - 5, fy - 5), (fx + 5, fy + 5), 1)
            else:
                pygame.draw.circle(surf, COLORS["magma_ring"], (fx, fy), r)
                pygame.draw.rect(surf, (255, 220, 110), (fx - 6, fy - 24, 12, 24))
                pygame.draw.rect(surf, COLORS["magma_fissure"], (fx - 8, fy - 22, 16, 20), 2)

        # 超新星十字地火
        if self._meltdown_cross is not None:
            mc = self._meltdown_cross
            mx = int(round(mc["x"] - cam_x))
            my = int(round(mc["y"] - cam_y))
            hw = int(round(mc["half_w"]))
            if mc["warn"] > 0.0:
                _draw_dashed_line(surf, COLORS["magma_ring"], (0, my), (480, my), 2, 6.0, 4.0)
                _draw_dashed_line(surf, COLORS["magma_ring"], (mx, 0), (mx, 270), 2, 6.0, 4.0)
            else:
                pygame.draw.rect(surf, COLORS["magma_fissure"], (0, my - hw, 480, hw * 2))
                pygame.draw.rect(surf, COLORS["magma_ring"], (0, my - hw // 2, 480, hw))
                pygame.draw.rect(surf, COLORS["magma_fissure"], (mx - hw, 0, hw * 2, 270))
                pygame.draw.rect(surf, COLORS["magma_ring"], (mx - hw // 2, 0, hw, 270))

        # 躍遷流星砸地面縮緊紅圈預警
        if self._state == "meteor_leap":
            prog = 1.0 - max(0.0, self._state_timer) / max(0.01, self._leap_dur)
            start_r = float(self._sk["meteor_ring_start_r"])
            cur_r = int(round(start_r * (1.0 - prog) + 14.0 * prog))
            tx = int(round(self._leap_target[0] - cam_x))
            ty = int(round(self._leap_target[1] - cam_y))
            pygame.draw.circle(surf, COLORS["boss_telegraph"], (tx, ty), cur_r, 2)
            pygame.draw.circle(surf, COLORS["magma_ring"], (tx, ty), 14, 1)

        # 超新星隕石雨落點
        for mm in self._meltdown_meteors:
            mx = int(round(mm["x"] - cam_x))
            my = int(round(mm["y"] - cam_y))
            r = int(round(mm["r"]))
            if mm["warn"] > 0.0:
                prog = 1.0 - mm["warn"] / max(0.01, mm["warn_max"])
                pygame.draw.circle(surf, COLORS["boss_telegraph"], (mx, my), r, 1)
                pygame.draw.circle(surf, COLORS["magma_ring"], (mx, my), max(3, int(round(r * (1.0 - prog)))), 1)
            else:
                pygame.draw.circle(surf, (255, 225, 130), (mx, my), r)

        # 擴散火環衝擊波
        for sw in self._shockwaves:
            wx = int(round(sw["x"] - cam_x))
            wy = int(round(sw["y"] - cam_y))
            wr = int(round(sw["r"]))
            pygame.draw.circle(surf, COLORS["magma_fissure"], (wx, wy), wr, 6)
            pygame.draw.circle(surf, (255, 230, 145), (wx, wy), wr, 2)

        # 高拋迫擊砲熔球與投影
        for mt in self._mortars:
            prog = min(1.0, mt["elapsed"] / max(0.01, mt["dur"]))
            tx = int(round(mt["tx"] - cam_x))
            ty = int(round(mt["ty"] - cam_y))
            pygame.draw.circle(surf, COLORS["boss_telegraph"], (tx, ty), int(round(self._sk["mortar_pool_radius"])), 1)
            ox = mt["sx"] + (mt["tx"] - mt["sx"]) * prog - cam_x
            oy = mt["sy"] + (mt["ty"] - mt["sy"]) * prog - cam_y - math.sin(prog * math.pi) * 46.0
            pygame.draw.circle(surf, COLORS["magma_fissure"], (int(round(ox)), int(round(oy))), 6)
            pygame.draw.circle(surf, (255, 235, 130), (int(round(ox)), int(round(oy))), 3)

        self._draw_slow_indicator(surf, sx, sy)
        pygame.draw.ellipse(surf, COLORS["shadow"], (sx - 14, sy + 11, 28, 7))

        if self._state == "overheat":
            oh_r = int(round(22 + math.sin(self._anim_t * 16.0) * 2.0))
            pygame.draw.circle(surf, COLORS["magma_overheat"], (sx, sy - 3), oh_r, 2)

        flashing = self._is_flashing()
        use_p2_frame = self.phase >= 2 or self._state in ("meteor_leap", "meltdown")
        body_img = sprites.get("boss_magma_1" if use_p2_frame else "boss_magma_0", flash=flashing)
        fist_img = sprites.get("boss_magma_fist", flash=flashing)
        if self._state == "meteor_leap":
            # 起跳時本體縮小上移
            w, h = body_img.get_size()
            body_img = pygame.transform.scale(body_img, (max(8, int(w * 0.78)), max(8, int(h * 0.78))))

        bob = int(round(math.sin(self._anim_t * 3.2) * 1.5))
        by = sy - 3 + bob - int(round(self._leap_height))
        surf.blit(body_img, body_img.get_rect(center=(sx, by)))
        if self._state != "meteor_leap":
            fb = int(round(math.sin(self._anim_t * 4.5) * 3.0))
            surf.blit(fist_img, fist_img.get_rect(center=(sx - 18, by + 2 + fb)))
            surf.blit(sprites.get("boss_magma_fist", flip=True, flash=flashing), fist_img.get_rect(center=(sx + 18, by + 2 - fb)))
        if self.zhi_mark_timer > 0.0:
            pygame.draw.circle(surf, COLORS["confucius_zhi"], (sx, by), 22, 1)
        if self.stun_timer > 0.0:
            self._draw_stun_halo(surf, sx, by + 3, (255, 230, 120))
        self._draw_white_shield(surf, sx, by)


# ---------------------------------------------------------------------------
# 工廠函式（供 dungeon.py / game.py 依樓層建立對應生態 Boss）
# ---------------------------------------------------------------------------


def create_boss_for_floor(
    floor_num: int,
    x: float,
    y: float,
    hp_mult: float = 1.0,
    speed_mult: float = 1.0,
    bullet_speed_mult: float = 1.0,
    shield_bonus: float = 0.0,
    damage_bonus: int = 0,
    attack_rate_mult: float = 1.0,
) -> Boss:
    """依樓層生態產生對應 Boss（1F 深淵守衛 / 2F 冰霜巨像 / 3F 熔岩領主，4F+ 循環）。"""
    biome_id = get_biome_for_floor(floor_num)["id"]
    if biome_id == "frost":
        return FrostColossus(
            x=x, y=y, hp_mult=hp_mult, speed_mult=speed_mult,
            bullet_speed_mult=bullet_speed_mult, shield_bonus=shield_bonus,
            damage_bonus=damage_bonus, attack_rate_mult=attack_rate_mult,
        )
    if biome_id == "magma":
        return MagmaLord(
            x=x, y=y, hp_mult=hp_mult, speed_mult=speed_mult,
            bullet_speed_mult=bullet_speed_mult, shield_bonus=shield_bonus,
            damage_bonus=damage_bonus, attack_rate_mult=attack_rate_mult,
        )
    return AbyssWarden(
        x=x, y=y, hp_mult=hp_mult, speed_mult=speed_mult,
        bullet_speed_mult=bullet_speed_mult, shield_bonus=shield_bonus,
        damage_bonus=damage_bonus, attack_rate_mult=attack_rate_mult,
    )


if __name__ == "__main__":
    import sys
    from src.sprites import SpriteBank

    pygame.init()
    if sys.platform != "emscripten":
        try:
            pygame.display.set_mode((1, 1), pygame.HIDDEN)
        except Exception:
            pygame.display.set_mode((1, 1))
    else:
        pygame.display.set_mode((1, 1))

    sprites = SpriteBank()
    sprites.load()
    cache = BiomeTileCache(sprites)
    canvas = pygame.Surface((480, 270))

    for b_cfg in BIOMES:
        bid = b_cfg["id"]
        for tname in ("tile_floor_0", "tile_floor_1", "tile_wall", "tile_pillar"):
            t = cache.get_tile(bid, tname)
            assert t.get_size() == sprites.get(tname).get_size()
        view = cache.get_sprite_view(bid)
        for ename in (
            "enemy_charger_0", "enemy_charger_1",
            "enemy_shooter_0", "enemy_shooter_1",
            "enemy_spreader_0", "enemy_spreader_1",
        ):
            assert view.get(ename, flip=True, flash=True).get_size() == (16, 16)

    for fnum, expected_cls in (
        (1, "AbyssWarden"),
        (2, "FrostColossus"),
        (3, "MagmaLord"),
        (4, "AbyssWarden"),
    ):
        boss = create_boss_for_floor(fnum, 200.0, 130.0)
        assert type(boss).__name__ == expected_cls, f"Floor {fnum}: {type(boss).__name__}"
        assert boss.apply_slow(0.5, 2.5) is True
        assert boss.slow_speed_mult >= boss.min_slow_speed_mult - 1e-6

        for step in range(260):
            if step == 60:
                boss.take_damage(10)
            if step == 120:
                boss.hp = max(1, boss.max_hp // 3)
            bullets = boss.update(0.05, 260.0, 160.0, lambda _r: False)
            if step == 120:
                assert boss.phase == 2 and boss.has_white_shield
                assert not boss.is_slowed
            boss.draw(canvas, sprites, 0.0, 0.0)
            _ = boss.current_contact_damage
            _ = boss.get_hazard_damage(pygame.Rect(256, 156, 8, 8))
            for blt in bullets:
                blt.update(0.05, lambda _r: False)
                blt.draw(canvas, sprites, 0.0, 0.0)

    pygame.quit()
    print("bosses.py M8.5 stress-test OK")
