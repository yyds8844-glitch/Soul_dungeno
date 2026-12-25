"""地牢生成、房間狀態管理、鎖門／過門與右上角迷你小地圖（M3 / M8）。"""

from __future__ import annotations

import random
from typing import Any, Sequence

import pygame

from src.bosses import create_boss_for_floor
from src.config import (
    BOSS_PILLAR_COUNT_CHOICES,
    BOSS_ROOM_COLS,
    BOSS_ROOM_ROWS,
    COLORS,
    COMBAT_ROOM_WAVES,
    CRATE_COUNT_COMBAT_MAX,
    CRATE_COUNT_COMBAT_MIN,
    CRATE_COUNT_PASSAGE_MAX,
    CRATE_COUNT_PASSAGE_MIN,
    CRATE_HITBOX_SIZE,
    DOOR_WIDTH_TILES,
    ROOM_COLS,
    ROOM_ROWS,
    SHOP_ITEM_SPACING,
    SHOP_LEGENDARY_CHANCE,
    SHOP_LEGENDARY_POOL,
    SHOP_MEDKIT_COST,
    SHOP_MEDKIT_HEAL_HP,
    SHOP_SHIELD_CAP_BONUS,
    SHOP_SHIELD_COST,
    SHOP_SPECIAL_POOL,
    SHOP_WEAPON_POOL,
    TILE_SIZE,
    get_floor_scale,
)
from src.entities import Boss, Chest, Crate, Enemy, Pickup, Portal, ShopItem, WeaponDrop

GridCoord = tuple[int, int]

DIR_DELTA: dict[str, GridCoord] = {
    "N": (0, -1),
    "S": (0, 1),
    "E": (1, 0),
    "W": (-1, 0),
}

OPPOSITE_DIR: dict[str, str] = {
    "N": "S",
    "S": "N",
    "E": "W",
    "W": "E",
}


class Room:
    """單一地牢房間：瓦片網格、門洞狀態、實體列表與探索旗標。"""

    def __init__(
        self,
        coord: GridCoord,
        room_type: str,
        owned_weapons: Sequence[str] | None = None,
    ) -> None:
        self.coord = coord
        self.room_type = room_type  # "start" / "combat" / "chest" / "shop" / "boss"

        if room_type == "boss":
            self.cols = BOSS_ROOM_COLS
            self.rows = BOSS_ROOM_ROWS
        else:
            self.cols = ROOM_COLS
            self.rows = ROOM_ROWS

        self.width = self.cols * TILE_SIZE
        self.height = self.rows * TILE_SIZE

        # 鄰接門：direction -> neighbor coord
        self.doors: dict[str, GridCoord] = {}
        self.door_tiles: dict[str, list[tuple[int, int]]] = {}
        self.grid: list[list[int]] = []

        # 狀態旗標
        self.visited = room_type == "start"
        self.cleared = room_type in ("start", "chest", "shop")
        self.locked = False
        self.spawned = False
        self.wave = 0
        self.total_waves = COMBAT_ROOM_WAVES if room_type == "combat" else 1
        self._floor_scale: dict[str, Any] | None = None

        # 房間實體
        self.enemies: list[Enemy] = []
        self.boss: Boss | None = None
        self.chest: Chest | None = None
        self.portal: Portal | None = None
        self.weapon_drop: WeaponDrop | None = None
        self.shop_items: list[ShopItem] = []
        self.crates: list[Crate] = []
        self.pickups: list[Pickup] = []

        if room_type == "chest":
            self.chest = Chest(self.width * 0.5, self.height * 0.5)
        elif room_type == "shop":
            self._build_shop_items(owned_weapons)

    def _build_shop_items(self, owned_weapons: Sequence[str] | None = None) -> None:
        """商店房橫向等距擺放 4 個商品（間距 66px，避免 E 鍵重疊）。"""
        cx, cy = self.width * 0.5, self.height * 0.5
        owned_set = set(owned_weapons or ())
        unowned_weapons = [
            w for w in SHOP_WEAPON_POOL
            if str(w["effect"].get("weapon_id", "")) not in owned_set
        ]
        weapon_item = random.choice(unowned_weapons if unowned_weapons else SHOP_WEAPON_POOL)

        is_legendary = random.random() < SHOP_LEGENDARY_CHANCE
        special = random.choice(SHOP_LEGENDARY_POOL if is_legendary else SHOP_SPECIAL_POOL)
        special_color = COLORS["weapon_drop_glow"] if is_legendary else COLORS["text_gold"]

        self.shop_items = [
            ShopItem(
                item_id="medkit",
                name="醫療包",
                desc=f"回復 {SHOP_MEDKIT_HEAL_HP} HP",
                price=SHOP_MEDKIT_COST,
                x=cx - SHOP_ITEM_SPACING * 1.5,
                y=cy,
                sprite_name="pickup_hp",
                color=COLORS["hp_fill"],
                effect={"heal_amount": SHOP_MEDKIT_HEAL_HP},
            ),
            ShopItem(
                item_id="shield_boost",
                name="護盾強化",
                desc=f"護盾上限+{SHOP_SHIELD_CAP_BONUS}",
                price=SHOP_SHIELD_COST,
                x=cx - SHOP_ITEM_SPACING * 0.5,
                y=cy,
                sprite_name="pickup_shield",
                color=COLORS["shield_fill"],
                effect={
                    "max_shield_bonus": SHOP_SHIELD_CAP_BONUS,
                },
            ),
            ShopItem(
                item_id=str(weapon_item["id"]),
                name=str(weapon_item["name"]),
                desc=str(weapon_item["desc"]),
                price=int(weapon_item["price"]),
                x=cx + SHOP_ITEM_SPACING * 0.5,
                y=cy,
                sprite_name=str(weapon_item["sprite"]),
                color=COLORS["text"],
                effect=dict(weapon_item["effect"]),
            ),
            ShopItem(
                item_id=str(special["id"]),
                name=str(special["name"]),
                desc=str(special["desc"]),
                price=int(special["price"]),
                x=cx + SHOP_ITEM_SPACING * 1.5,
                y=cy,
                sprite_name=str(special["sprite"]),
                color=special_color,
                effect=dict(special["effect"]),
            ),
        ]

    def build_grid(self) -> None:
        """依已連接的門方向建立瓦片網格（0=地板, 1=牆, 2=門, 3=石柱）。"""
        self.grid = []
        for r in range(self.rows):
            row: list[int] = []
            for c in range(self.cols):
                is_wall = (
                    r == 0 or r == self.rows - 1 or c == 0 or c == self.cols - 1
                )
                row.append(1 if is_wall else 0)
            self.grid.append(row)

        self.door_tiles.clear()
        half = DOOR_WIDTH_TILES // 2
        mid_c = self.cols // 2
        mid_r = self.rows // 2

        for direction in self.doors:
            tiles: list[tuple[int, int]] = []
            if direction == "N":
                for c in range(mid_c - half, mid_c + half + 1):
                    self.grid[0][c] = 2
                    tiles.append((c, 0))
            elif direction == "S":
                for c in range(mid_c - half, mid_c + half + 1):
                    self.grid[self.rows - 1][c] = 2
                    tiles.append((c, self.rows - 1))
            elif direction == "W":
                for r in range(mid_r - half, mid_r + half + 1):
                    self.grid[r][0] = 2
                    tiles.append((0, r))
            elif direction == "E":
                for r in range(mid_r - half, mid_r + half + 1):
                    self.grid[r][self.cols - 1] = 2
                    tiles.append((self.cols - 1, r))
            self.door_tiles[direction] = tiles

        if self.room_type == "boss":
            self._place_boss_pillars()

        self._spawn_crates()

    def _place_boss_pillars(self) -> None:
        """Boss 房對稱生成 2 或 4 個 2x2 石柱掩體，確保不卡出生點、門洞與傳送門。"""
        count = random.choice(BOSS_PILLAR_COUNT_CHOICES)
        if count == 2:
            blocks = [(6, 6), (17, 6)]
        else:
            blocks = [(5, 3), (18, 3), (5, 10), (18, 10)]

        for sc, sr in blocks:
            for dr in range(2):
                for dc in range(2):
                    r = sr + dr
                    c = sc + dc
                    if 1 <= r < self.rows - 1 and 1 <= c < self.cols - 1:
                        self.grid[r][c] = 3

    def _door_centers(self) -> list[tuple[float, float]]:
        centers: list[tuple[float, float]] = []
        for tiles in self.door_tiles.values():
            if not tiles:
                continue
            avg_c = sum(c for c, _ in tiles) / len(tiles)
            avg_r = sum(r for _, r in tiles) / len(tiles)
            centers.append(((avg_c + 0.5) * TILE_SIZE, (avg_r + 0.5) * TILE_SIZE))
        return centers

    def _spawn_crates(self) -> None:
        """在戰鬥房與通道周邊生成可破壞木箱，並避開門洞與房間中心。"""
        self.crates.clear()
        if self.room_type in ("boss", "shop"):
            return

        if self.room_type == "combat":
            target_count = random.randint(CRATE_COUNT_COMBAT_MIN, CRATE_COUNT_COMBAT_MAX)
        else:
            target_count = random.randint(CRATE_COUNT_PASSAGE_MIN, CRATE_COUNT_PASSAGE_MAX)

        door_pts = self._door_centers()
        center_x, center_y = self.width * 0.5, self.height * 0.5

        candidates: list[tuple[int, int]] = []
        for r in range(2, self.rows - 2):
            for c in range(2, self.cols - 2):
                if self.grid[r][c] != 0:
                    continue
                px = (c + 0.5) * TILE_SIZE
                py = (r + 0.5) * TILE_SIZE
                if any((px - dx) ** 2 + (py - dy) ** 2 < (TILE_SIZE * 2.4) ** 2 for dx, dy in door_pts):
                    continue
                if (px - center_x) ** 2 + (py - center_y) ** 2 < (TILE_SIZE * 2.2) ** 2:
                    continue
                near_wall = r <= 2 or r >= self.rows - 3 or c <= 2 or c >= self.cols - 3
                near_passage = any(
                    (px - dx) ** 2 + (py - dy) ** 2 <= (TILE_SIZE * 4.8) ** 2
                    for dx, dy in door_pts
                )
                if self.room_type == "combat":
                    if near_wall or near_passage or random.random() < 0.25:
                        candidates.append((c, r))
                else:
                    if near_passage or near_wall:
                        candidates.append((c, r))

        random.shuffle(candidates)
        half = CRATE_HITBOX_SIZE * 0.5
        for c, r in candidates:
            if len(self.crates) >= target_count:
                break
            px = (c + 0.5) * TILE_SIZE
            py = (r + 0.5) * TILE_SIZE
            crate_rect = pygame.Rect(
                int(round(px - half)),
                int(round(py - half)),
                CRATE_HITBOX_SIZE,
                CRATE_HITBOX_SIZE,
            )
            if self.is_solid_rect(crate_rect):
                continue
            if any((px - cr.x) ** 2 + (py - cr.y) ** 2 < (TILE_SIZE * 1.5) ** 2 for cr in self.crates):
                continue
            self.crates.append(Crate(px, py))

    def is_solid_rect(self, rect: pygame.Rect) -> bool:
        """檢查矩形是否碰撞牆壁、石柱掩體或鎖住的門。"""
        left = rect.left // TILE_SIZE
        right = (rect.right - 1) // TILE_SIZE
        top = rect.top // TILE_SIZE
        bottom = (rect.bottom - 1) // TILE_SIZE

        for r in range(top, bottom + 1):
            for c in range(left, right + 1):
                if r < 0 or r >= self.rows or c < 0 or c >= self.cols:
                    return True
                tile = self.grid[r][c]
                if tile in (1, 3):
                    return True
                if tile == 2 and self.locked:
                    return True
        return False

    def is_solid_for_bullet(self, rect: pygame.Rect) -> bool:
        """子彈碰到牆壁、石柱掩體或門洞皆銷毀。"""
        left = rect.left // TILE_SIZE
        right = (rect.right - 1) // TILE_SIZE
        top = rect.top // TILE_SIZE
        bottom = (rect.bottom - 1) // TILE_SIZE

        for r in range(top, bottom + 1):
            for c in range(left, right + 1):
                if r < 0 or r >= self.rows or c < 0 or c >= self.cols:
                    return True
                if self.grid[r][c] in (1, 2, 3):
                    return True
        return False

    def find_clear_floor_pos(
        self,
        avoid_x: float,
        avoid_y: float,
        min_dist: float,
        radius: int = 8,
    ) -> tuple[float, float]:
        """尋找不撞牆／石柱且與 (avoid_x, avoid_y) 拉開 min_dist 的安全地板座標。"""
        margin = TILE_SIZE * 2.2
        best: tuple[float, float] | None = None
        best_dist_sq = -1.0
        for _ in range(40):
            tx = random.uniform(margin, self.width - margin)
            ty = random.uniform(margin, self.height - margin)
            probe = pygame.Rect(
                int(round(tx - radius)),
                int(round(ty - radius)),
                radius * 2,
                radius * 2,
            )
            if self.is_solid_rect(probe):
                continue
            d_sq = (tx - avoid_x) ** 2 + (ty - avoid_y) ** 2
            if d_sq >= min_dist * min_dist:
                return (tx, ty)
            if d_sq > best_dist_sq:
                best_dist_sq = d_sq
                best = (tx, ty)
        if best is not None:
            return best
        return (self.width * 0.5, max(margin, avoid_y - min_dist))

    def get_triggered_door(self, player_rect: pygame.Rect) -> str | None:
        """當門解鎖且玩家走入邊界門洞時回傳門方向。"""
        if self.locked:
            return None
        px, py = player_rect.centerx, player_rect.centery
        for direction, tiles in self.door_tiles.items():
            for c, r in tiles:
                tile_rect = pygame.Rect(
                    c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE
                )
                if tile_rect.collidepoint(px, py):
                    return direction
        return None

    def get_entry_position(self, from_dir: str) -> tuple[float, float]:
        """從指定方向門進入本房時的玩家安全出生點（避開門洞避免卡門）。"""
        cx = self.width * 0.5
        cy = self.height * 0.5
        offset = TILE_SIZE * 1.85
        if from_dir == "N":
            return (cx, offset)
        if from_dir == "S":
            return (cx, self.height - offset)
        if from_dir == "W":
            return (offset, cy)
        if from_dir == "E":
            return (self.width - offset, cy)
        return (cx, cy)

    def clamp_entity_inside(self, entity: Any) -> None:
        """安全限制：防止玩家／敵人／Boss 被擊退到牆外導致卡死或永遠無法開門。"""
        half = getattr(entity, "hitbox_size", getattr(entity, "hitbox_w", 10)) * 0.5
        min_x = TILE_SIZE + half + 1.0
        max_x = self.width - TILE_SIZE - half - 1.0
        min_y = TILE_SIZE + half + 1.0
        max_y = self.height - TILE_SIZE - half - 1.0
        if entity.x < min_x:
            entity.x = min_x
        elif entity.x > max_x:
            entity.x = max_x
        if entity.y < min_y:
            entity.y = min_y
        elif entity.y > max_y:
            entity.y = max_y

    def _spawn_combat_wave(self, floor_scale: dict[str, Any]) -> None:
        """依樓層難度生成一波戰鬥房小怪。"""
        hp_mult = float(floor_scale["hp_mult"])
        speed_mult = float(floor_scale["speed_mult"])
        b_speed_mult = float(floor_scale["bullet_speed_mult"])
        enemy_dmg_bonus = int(floor_scale.get("enemy_damage_bonus", 0))
        min_e = int(floor_scale["min_enemies"])
        max_e = int(floor_scale["max_enemies"])
        count = random.randint(min_e, max_e)
        pool = ("charger", "shooter", "spreader")
        margin = TILE_SIZE * 2.5

        for _ in range(count):
            etype = random.choice(pool)
            ex = random.uniform(margin, self.width - margin)
            ey = random.uniform(margin, self.height - margin)
            self.enemies.append(
                Enemy(
                    enemy_type=etype,
                    x=ex,
                    y=ey,
                    hp_mult=hp_mult,
                    speed_mult=speed_mult,
                    bullet_speed_mult=b_speed_mult,
                    damage_bonus=enemy_dmg_bonus,
                )
            )

    def spawn_encounters(
        self,
        floor_scale: dict[str, Any],
        floor_num: int = 1,
    ) -> None:
        """首次進入未清理戰鬥房／Boss 房時生成第 1 波敵人並鎖門。"""
        if self.cleared or self.spawned:
            return
        self.spawned = True
        self.locked = True
        self._floor_scale = floor_scale

        speed_mult = float(floor_scale["speed_mult"])
        b_speed_mult = float(floor_scale["bullet_speed_mult"])

        if self.room_type == "boss":
            self.wave = 1
            self.boss = create_boss_for_floor(
                floor_num=floor_num,
                x=self.width * 0.5,
                y=self.height * 0.36,
                hp_mult=float(floor_scale["boss_hp_mult"]),
                speed_mult=float(floor_scale.get("boss_speed_mult", speed_mult)),
                bullet_speed_mult=b_speed_mult,
                shield_bonus=float(floor_scale.get("boss_shield_bonus", 0.0)),
                damage_bonus=int(floor_scale.get("boss_damage_bonus", 0)),
                attack_rate_mult=float(floor_scale.get("boss_attack_rate_mult", 1.0)),
            )
            return

        if self.room_type == "combat":
            self.wave = 1
            self._spawn_combat_wave(floor_scale)

    def spawn_next_wave(self, player_x: float, player_y: float) -> bool:
        """若戰鬥房尚有下一波怪物，生成下一波並回傳 True。"""
        if self.room_type != "combat" or self.wave >= self.total_waves:
            return False
        if self._floor_scale is None:
            return False
        self.wave += 1
        self._spawn_combat_wave(self._floor_scale)
        self.keep_enemies_away_from(player_x, player_y)
        return True

    def keep_enemies_away_from(self, px: float, py: float, min_dist: float = 72.0) -> None:
        """確保剛生成的敵人不會直接貼臉出生在玩家身上。"""
        margin = TILE_SIZE * 2.2
        for e in self.enemies:
            dx = e.x - px
            dy = e.y - py
            dist = (dx * dx + dy * dy) ** 0.5
            if dist < min_dist:
                if dist < 1e-3:
                    dx, dy = 1.0, 0.0
                    dist = 1.0
                push = min_dist - dist + 18.0
                nx = e.x + (dx / dist) * push
                ny = e.y + (dy / dist) * push
                e.x = max(margin, min(self.width - margin, nx))
                e.y = max(margin, min(self.height - margin, ny))

        if self.boss is not None:
            dx = self.boss.x - px
            dy = self.boss.y - py
            if (dx * dx + dy * dy) ** 0.5 < 88.0:
                self.boss.x = self.width * 0.5
                self.boss.y = self.height * 0.5 + (
                    -64.0 if py > self.height * 0.5 else 64.0
                )

    def is_encounter_cleared(self) -> bool:
        if self.room_type not in ("combat", "boss"):
            return True
        if not self.spawned:
            return False
        if self.room_type == "combat" and self.wave < self.total_waves:
            return False
        has_enemies = any(e.alive for e in self.enemies)
        has_boss = self.boss is not None and self.boss.alive
        return not has_enemies and not has_boss


class Floor:
    """單層地牢：保存所有連通房間、當前位置與樓層縮放資訊。"""

    def __init__(self, floor_num: int) -> None:
        self.floor_num = int(floor_num)
        self.scale = get_floor_scale(self.floor_num)
        self.rooms: dict[GridCoord, Room] = {}
        self.start_coord: GridCoord = (0, 0)
        self.chest_coord: GridCoord = (0, 0)
        self.shop_coord: GridCoord | None = None
        self.boss_coord: GridCoord = (0, 0)
        self.current_coord: GridCoord = (0, 0)

    @property
    def current_room(self) -> Room:
        return self.rooms[self.current_coord]

    def move_to_neighbor(self, exit_dir: str) -> tuple[Room, tuple[float, float]] | None:
        """透過目前房間的指定方向門移動至相鄰房間，回傳 (新房間, 出生點)。"""
        room = self.current_room
        next_coord = room.doors.get(exit_dir)
        if next_coord is None or next_coord not in self.rooms:
            return None
        self.current_coord = next_coord
        next_room = self.rooms[next_coord]
        next_room.visited = True
        entry_dir = OPPOSITE_DIR[exit_dir]
        return next_room, next_room.get_entry_position(entry_dir)


def generate_floor(
    floor_num: int,
    owned_weapons: Sequence[str] | None = None,
) -> Floor:
    """生成 5 間無死路、無孤島的連通房：出生房 → 2 戰鬥房 → 寶箱房 → Boss 房，外加分支商店房。"""
    floor = Floor(floor_num)

    room_sequence = ["start", "combat", "combat", "chest", "boss"]
    coords: list[GridCoord] = [(0, 0)]
    occupied: set[GridCoord] = {(0, 0)}

    for idx in range(1, len(room_sequence)):
        cx, cy = coords[-1]
        candidates: list[GridCoord] = []
        for d in ("E", "N", "S"):
            dx, dy = DIR_DELTA[d]
            nc = (cx + dx, cy + dy)
            if nc not in occupied:
                weight = 2 if d == "E" else 1
                candidates.extend([nc] * weight)
        nxt = random.choice(candidates)
        coords.append(nxt)
        occupied.add(nxt)

    for coord, rtype in zip(coords, room_sequence):
        room = Room(coord, rtype)
        floor.rooms[coord] = room
        if rtype == "start":
            floor.start_coord = coord
        elif rtype == "chest":
            floor.chest_coord = coord
        elif rtype == "boss":
            floor.boss_coord = coord

    for i in range(len(coords) - 1):
        a = coords[i]
        b = coords[i + 1]
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        for direction, (ddx, ddy) in DIR_DELTA.items():
            if (dx, dy) == (ddx, ddy):
                floor.rooms[a].doors[direction] = b
                floor.rooms[b].doors[OPPOSITE_DIR[direction]] = a
                break

    branch_parents = [c for c in reversed(coords[:-1]) if floor.rooms[c].room_type in ("chest", "combat", "start")]
    for parent in branch_parents:
        px, py = parent
        placed = False
        dirs = ["N", "S", "E", "W"]
        random.shuffle(dirs)
        for d in dirs:
            ddx, ddy = DIR_DELTA[d]
            sc = (px + ddx, py + ddy)
            if sc not in occupied:
                shop_room = Room(sc, "shop", owned_weapons=owned_weapons)
                floor.rooms[sc] = shop_room
                floor.shop_coord = sc
                floor.rooms[parent].doors[d] = sc
                shop_room.doors[OPPOSITE_DIR[d]] = parent
                occupied.add(sc)
                placed = True
                break
        if placed:
            break

    for room in floor.rooms.values():
        room.build_grid()

    floor.current_coord = floor.start_coord
    return floor


_MINIMAP_FONT: pygame.font.Font | None = None


def _get_minimap_font() -> pygame.font.Font:
    global _MINIMAP_FONT
    if _MINIMAP_FONT is None:
        _MINIMAP_FONT = pygame.font.Font(None, 11)
    return _MINIMAP_FONT


def draw_minimap(
    surf: pygame.Surface,
    floor: Floor,
    right_x: int,
    top_y: int,
    text_cb: Any | None = None,
) -> None:
    """於右上角繪製清晰迷你小地圖（區分未訪、已訪、當前、寶箱與 Boss 房）。"""
    if not floor.rooms:
        return

    xs = [c[0] for c in floor.rooms]
    ys = [c[1] for c in floor.rooms]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    cell = 9
    gap = 4
    step = cell + gap
    pad = 5

    cols = max_x - min_x + 1
    rows = max_y - min_y + 1
    map_w = cols * cell + (cols - 1) * gap + pad * 2
    map_h = rows * cell + (rows - 1) * gap + pad * 2

    x0 = right_x - map_w
    y0 = top_y

    bg = pygame.Surface((map_w, map_h), pygame.SRCALPHA)
    bg.fill((*COLORS["minimap_bg"], 210))
    surf.blit(bg, (x0, y0))
    pygame.draw.rect(surf, COLORS["panel_border"], (x0, y0, map_w, map_h), 1)

    def center_of(coord: GridCoord) -> tuple[int, int]:
        cx = x0 + pad + (coord[0] - min_x) * step + cell // 2
        cy = y0 + pad + (coord[1] - min_y) * step + cell // 2
        return (cx, cy)

    drawn_edges: set[tuple[GridCoord, GridCoord]] = set()
    for coord, room in floor.rooms.items():
        for nb in room.doors.values():
            edge = (min(coord, nb), max(coord, nb))
            if edge in drawn_edges:
                continue
            drawn_edges.add(edge)
            pygame.draw.line(
                surf,
                COLORS["minimap_line"],
                center_of(coord),
                center_of(nb),
                1,
            )

    for coord, room in floor.rooms.items():
        rx = x0 + pad + (coord[0] - min_x) * step
        ry = y0 + pad + (coord[1] - min_y) * step
        rect = pygame.Rect(rx, ry, cell, cell)

        if coord == floor.current_coord:
            fill = COLORS["minimap_current"]
        elif room.room_type == "boss":
            fill = COLORS["minimap_boss"]
        elif room.room_type == "shop":
            fill = COLORS["minimap_bg"]
        elif room.room_type == "chest":
            fill = COLORS["minimap_chest"]
        elif room.visited:
            fill = COLORS["minimap_visited"]
        else:
            fill = COLORS["minimap_unvisited"]

        pygame.draw.rect(surf, fill, rect)
        if room.room_type == "shop":
            border = COLORS["text"] if coord == floor.current_coord else COLORS["minimap_shop"]
            pygame.draw.rect(surf, border, rect, 1)
            d_col = COLORS["minimap_shop"] if coord != floor.current_coord else COLORS["bg"]
            if text_cb is not None:
                text_cb("$", rect.centerx, rect.centery, d_col)
            else:
                mfont = _get_minimap_font()
                dollar = mfont.render("$", True, d_col)
                surf.blit(dollar, dollar.get_rect(center=rect.center))
        else:
            border = COLORS["text"] if coord == floor.current_coord else COLORS["bg"]
            pygame.draw.rect(surf, border, rect, 1)