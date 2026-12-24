"""地牢生成、房間狀態管理、鎖門／過門與右上角迷你小地圖（M3）。"""

from __future__ import annotations

import random
from typing import Any

import pygame

from src.config import (
    BOSS_ROOM_COLS,
    BOSS_ROOM_ROWS,
    COLORS,
    DOOR_WIDTH_TILES,
    ROOM_COLS,
    ROOM_ROWS,
    TILE_SIZE,
    get_floor_scale,
)
from src.entities import Boss, Chest, Enemy, Pickup, Portal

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

    def __init__(self, coord: GridCoord, room_type: str) -> None:
        self.coord = coord
        self.room_type = room_type  # "start" / "combat" / "chest" / "boss"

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
        self.cleared = room_type in ("start", "chest")
        self.locked = False
        self.spawned = False

        # 房間實體
        self.enemies: list[Enemy] = []
        self.boss: Boss | None = None
        self.chest: Chest | None = None
        self.portal: Portal | None = None
        self.pickups: list[Pickup] = []

        if room_type == "chest":
            self.chest = Chest(self.width * 0.5, self.height * 0.5)

    def build_grid(self) -> None:
        """依已連接的門方向建立瓦片網格（0=地板, 1=牆, 2=門）。"""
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

    def is_solid_rect(self, rect: pygame.Rect) -> bool:
        """檢查矩形是否碰撞牆壁或鎖住的門。"""
        left = rect.left // TILE_SIZE
        right = (rect.right - 1) // TILE_SIZE
        top = rect.top // TILE_SIZE
        bottom = (rect.bottom - 1) // TILE_SIZE

        for r in range(top, bottom + 1):
            for c in range(left, right + 1):
                if r < 0 or r >= self.rows or c < 0 or c >= self.cols:
                    return True
                tile = self.grid[r][c]
                if tile == 1:
                    return True
                if tile == 2 and self.locked:
                    return True
        return False

    def is_solid_for_bullet(self, rect: pygame.Rect) -> bool:
        """子彈碰到牆壁或門洞皆銷毀，避免飛出房外。"""
        left = rect.left // TILE_SIZE
        right = (rect.right - 1) // TILE_SIZE
        top = rect.top // TILE_SIZE
        bottom = (rect.bottom - 1) // TILE_SIZE

        for r in range(top, bottom + 1):
            for c in range(left, right + 1):
                if r < 0 or r >= self.rows or c < 0 or c >= self.cols:
                    return True
                if self.grid[r][c] in (1, 2):
                    return True
        return False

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

    def spawn_encounters(self, floor_scale: dict[str, Any]) -> None:
        """首次進入未清理戰鬥房／Boss 房時生成敵人並鎖門。"""
        if self.cleared or self.spawned:
            return
        self.spawned = True
        self.locked = True

        hp_mult = float(floor_scale["hp_mult"])
        speed_mult = float(floor_scale["speed_mult"])
        b_speed_mult = float(floor_scale["bullet_speed_mult"])

        if self.room_type == "boss":
            self.boss = Boss(
                x=self.width * 0.5,
                y=self.height * 0.36,
                hp_mult=float(floor_scale["boss_hp_mult"]),
                speed_mult=speed_mult,
                bullet_speed_mult=b_speed_mult,
            )
            return

        if self.room_type == "combat":
            min_e = int(floor_scale["min_enemies"])
            max_e = int(floor_scale["max_enemies"])
            count = random.randint(min_e, max_e)
            pool = ("charger", "shooter", "spreader")
            margin = TILE_SIZE * 2.5

            for _ in range(count):
                etype = random.choice(pool)
                # 挑選安全地板位置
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
                    )
                )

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


def generate_floor(floor_num: int) -> Floor:
    """生成 5 間無死路、無孤島的連通房：出生房 → 2 戰鬥房 → 寶箱房 → Boss 房。"""
    floor = Floor(floor_num)

    room_sequence = ["start", "combat", "combat", "chest", "boss"]
    # 隨機挑選向右／上／下推進且不重疊，確保每間房依序相連、絕不孤島
    coords: list[GridCoord] = [(0, 0)]
    occupied: set[GridCoord] = {(0, 0)}

    for idx in range(1, len(room_sequence)):
        cx, cy = coords[-1]
        candidates: list[GridCoord] = []
        for d in ("E", "N", "S"):
            dx, dy = DIR_DELTA[d]
            nc = (cx + dx, cy + dy)
            if nc not in occupied:
                # 稍微偏好往右推進，讓小地圖橫向閱讀更清楚
                weight = 2 if d == "E" else 1
                candidates.extend([nc] * weight)
        nxt = random.choice(candidates)
        coords.append(nxt)
        occupied.add(nxt)

    # 建立房間物件
    for coord, rtype in zip(coords, room_sequence):
        room = Room(coord, rtype)
        floor.rooms[coord] = room
        if rtype == "start":
            floor.start_coord = coord
        elif rtype == "chest":
            floor.chest_coord = coord
        elif rtype == "boss":
            floor.boss_coord = coord

    # 依序連接雙向門洞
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

    # 建置所有房間瓦片網格
    for room in floor.rooms.values():
        room.build_grid()

    floor.current_coord = floor.start_coord
    return floor


def draw_minimap(
    surf: pygame.Surface,
    floor: Floor,
    right_x: int,
    top_y: int,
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

    # 半透明底框
    bg = pygame.Surface((map_w, map_h), pygame.SRCALPHA)
    bg.fill((*COLORS["minimap_bg"], 210))
    surf.blit(bg, (x0, y0))
    pygame.draw.rect(surf, COLORS["panel_border"], (x0, y0, map_w, map_h), 1)

    def center_of(coord: GridCoord) -> tuple[int, int]:
        cx = x0 + pad + (coord[0] - min_x) * step + cell // 2
        cy = y0 + pad + (coord[1] - min_y) * step + cell // 2
        return (cx, cy)

    # 連線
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

    # 房間方塊
    for coord, room in floor.rooms.items():
        rx = x0 + pad + (coord[0] - min_x) * step
        ry = y0 + pad + (coord[1] - min_y) * step
        rect = pygame.Rect(rx, ry, cell, cell)

        if coord == floor.current_coord:
            fill = COLORS["minimap_current"]
        elif room.room_type == "boss":
            fill = COLORS["minimap_boss"]
        elif room.room_type == "chest":
            fill = COLORS["minimap_chest"]
        elif room.visited:
            fill = COLORS["minimap_visited"]
        else:
            fill = COLORS["minimap_unvisited"]

        pygame.draw.rect(surf, fill, rect)
        border = COLORS["text"] if coord == floor.current_coord else COLORS["bg"]
        pygame.draw.rect(surf, border, rect, 1)
