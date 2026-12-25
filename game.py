"""遊戲主迴圈、地牢探索流程、多生態 Boss 戰、角色技能、天賦選擇、傳說武器與無盡模式（M3–M9）。"""

from __future__ import annotations

import asyncio
import math
from pathlib import Path
import random
import sys
from typing import Any

import pygame

IS_WEB = sys.platform == "emscripten"
WEB_RES = (640, 360)

from src.audio import SoundManager
from src.bosses import BiomeTileCache, get_biome_for_floor
from src.config import (
    BOSS_EXCLUSIVE_DROP_CHANCE,
    BOSS_EXCLUSIVE_WEAPON_IDS,
    CHARACTER_ORDER,
    CHARACTERS,
    CHEST_BONUS_SHIELD_CAP,
    CHEST_HEAL_HP,
    COIN_BOSS_DROP_MAX,
    COIN_BOSS_DROP_MIN,
    COIN_BOSS_ORB_MAX,
    COIN_BOSS_ORB_MIN,
    COIN_CHEST_DROP_MAX,
    COIN_CHEST_DROP_MIN,
    COIN_CHEST_ORB_COUNT,
    COIN_ENEMY_DROP_CHANCE,
    COIN_ENEMY_DROP_MAX,
    COIN_ENEMY_DROP_MIN,
    COLORS,
    CONFUCIUS_GLYPH_CHARS,
    CONFUCIUS_GLYPH_COLORS,
    CONFUCIUS_GLYPHS,
    CONFUCIUS_REN_HEAL_CHANCE,
    CONFUCIUS_SLIP_ORBIT_RADIUS,
    CONFUCIUS_WENGU_MAX_STACKS,
    CONFUCIUS_XIN_BOUNCE_RANGE,
    CONFUCIUS_ZHI_MARK_DURATION,
    COST_PERKS,
    CRATE_AMMO_DROP_CHANCE,
    ENEMY_AMMO_DROP_CHANCE,
    FLOOR_DAMAGE_GROWTH_MULT,
    FPS,
    INTERACT_RADIUS,
    MAIN_FLOORS,
    PERK_COST_POOL_CHANCE,
    PERK_MAX_LEVEL,
    PERK_TOTAL_CAP,
    PERKS,
    PORTAL_RADIUS,
    SCREEN_SHAKE_DECAY,
    SHOP_INTERACT_RADIUS,
    SUPPLY_PERKS,
    TILE_SIZE,
    TITLE,
    VIRTUAL_HEIGHT,
    VIRTUAL_SIZE,
    VIRTUAL_WIDTH,
    WEAPON_DROP_MIN_PORTAL_DIST,
    WEAPON_PICKUP_RADIUS,
    WEAPONS,
    WHEEL_SWITCH_DEBOUNCE,
    WINDOW_HEIGHT,
    WINDOW_SIZE,
    WINDOW_WIDTH,
    WINE_BOSS_DRUNK_THRESHOLD,
    WINE_CANDLE_CLEAR_RADIUS,
    WINE_CUP_LABELS,
    WINE_HELL_DRUNK_TICK,
    WINE_HELL_DURATION,
    WINE_HELL_RADIUS,
    WINE_HELL_TICK_DAMAGE,
    WINE_HELL_TICK_INTERVAL,
    WINE_OVERDRUNK_COIN_MAX,
    WINE_OVERDRUNK_COIN_MIN,
    WINE_WATER_DURATION,
    WINE_WATER_RADIUS,
    format_stars,
)
from src.dungeon import Floor, draw_minimap, generate_floor
from src.entities import (
    Bullet,
    Crate,
    FloatingText,
    Particle,
    Pickup,
    Player,
    Portal,
    ShopItem,
    SlashFX,
    WeaponDrop,
    spawn_burst_particles,
    spawn_coin_burst,
    tint_surface,
)
from src.save import SaveManager, format_duration
from src.sprites import SpriteBank


def _resource_path(rel_path: str) -> Path:
    """取得資源檔路徑（同時相容原始碼執行與 PyInstaller --onefile 的 sys._MEIPASS）。"""
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base_dir / rel_path


# 方案 A：保留 480×270 像素畫面，文字改畫在 1280×720 視窗並開啟反鋸齒
UI_FONT_REGULAR_FILE = "SoulDungeonTC-Regular.otf"
UI_FONT_BOLD_FILE = "SoulDungeonTC-Bold.otf"
UI_FONT_SM_SIZE = 16
UI_FONT_MD_SIZE = 20
UI_FONT_LG_SIZE = 36
UI_FONT_ROLES: dict[str, tuple[str, int, bool]] = {
    "sm": (UI_FONT_REGULAR_FILE, UI_FONT_SM_SIZE, False),
    "md": (UI_FONT_BOLD_FILE, UI_FONT_MD_SIZE, True),
    "lg": (UI_FONT_BOLD_FILE, UI_FONT_LG_SIZE, True),
}


def _load_cjk_font(
    size: int,
    filename: str = UI_FONT_REGULAR_FILE,
    bold: bool = False,
) -> pygame.font.Font:
    """優先載入內建精簡繁中向量字型（反鋸齒），失敗時降級至系統字型或預設字型。"""
    font_path = _resource_path(f"assets/fonts/{filename}")
    if font_path.is_file():
        try:
            return pygame.font.Font(str(font_path), size)
        except Exception:
            pass
    try:
        font = pygame.font.SysFont(
            "notosanscjktc,microsoftjhengheiui,microsoftjhenghei,pingfangtc,notosanstc,simhei,arialunicode",
            size,
            bold=bold,
        )
        if font is not None:
            return font
    except Exception:
        pass
    return pygame.font.Font(None, size)


def _weighted_sample_perks(
    pool: list[dict[str, Any]],
    k: int,
) -> list[dict[str, Any]]:
    """依權重無放回抽取 k 張天賦卡（5 星低權重）。"""
    available = list(pool)
    picked: list[dict[str, Any]] = []
    while available and len(picked) < k:
        weights = [max(0.1, float(p.get("weight", 1.0))) for p in available]
        chosen = random.choices(available, weights=weights, k=1)[0]
        picked.append(chosen)
        available.remove(chosen)
    return picked


def _wrap_text(font: pygame.font.Font, text: str, max_w: int) -> list[str]:
    """依像素寬度自動換行（支援中文逐字斷行與 \\n 分段）。"""
    lines: list[str] = []
    for para in text.split("\n"):
        if not para:
            continue
        cur = ""
        for ch in para:
            test = cur + ch
            if cur and font.size(test)[0] > max_w:
                lines.append(cur)
                cur = ch
            else:
                cur = test
        if cur:
            lines.append(cur)
    return lines


class Game:
    """完整多房間地牢流程、小地圖、多生態 Boss、角色主動技、3 選 1 天賦、通關與無盡模式。"""

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption(TITLE)
        init_size = WEB_RES if IS_WEB else WINDOW_SIZE
        self.screen = pygame.display.set_mode(init_size)
        self.is_fullscreen = False
        self.canvas = pygame.Surface(VIRTUAL_SIZE)
        self.hud_canvas = pygame.Surface(VIRTUAL_SIZE, pygame.SRCALPHA)
        self.overlay_canvas = pygame.Surface(VIRTUAL_SIZE, pygame.SRCALPHA)
        self.clock = pygame.time.Clock()
        self.running = True

        # 視窗層高解析反鋸齒繁中字型（基準 1280×720 下為 16px / 20px / 36px）
        self._font_cache: dict[tuple[str, int], pygame.font.Font] = {}
        self._text_cache: dict[tuple[str, int, str, tuple[int, int, int]], pygame.Surface] = {}
        self._role_sizes: dict[str, int] = {
            role: base_sz for role, (_, base_sz, _) in UI_FONT_ROLES.items()
        }
        self._present_rect = pygame.Rect(0, 0, init_size[0], init_size[1])
        self._ui_scale: float = init_size[0] / VIRTUAL_WIDTH
        self._touch_cache_size: tuple[int, int] = (0, 0)
        self._touch_btns_surf: pygame.Surface | None = None
        self._touch_move_base_surf: pygame.Surface | None = None
        self._touch_move_knob_surf: pygame.Surface | None = None
        self._touch_aim_base_surf: pygame.Surface | None = None
        self._touch_aim_knob_surf: pygame.Surface | None = None
        self._world_text_cmds: list[tuple[Any, ...]] = []
        self._hud_text_cmds: list[tuple[Any, ...]] = []
        self._overlay_text_cmds: list[tuple[Any, ...]] = []
        self.font_sm = self._get_role_font("sm")
        self.font_md = self._get_role_font("md")
        self.font_lg = self._get_role_font("lg")

        # 精靈快取、生態換皮快取、8-bit 合成音效與局外存檔
        self.sprites = SpriteBank()
        self.sprites.load()
        self.biome_tiles = BiomeTileCache(self.sprites)
        self.audio = SoundManager()
        self.save = SaveManager()
        if self.save.muted != self.audio.muted:
            self.audio.toggle_mute()

        # 遊戲統計與狀態機
        # 狀態：TITLE / CHAR_SELECT / RECORDS / PLAYING / PAUSED / PERK_SELECT / VICTORY_CHOICE / VICTORY_SUMMARY / GAME_OVER
        self.state = "TITLE"
        self.selected_char_id = "knight"
        self.char_select_index = 0
        self.char_select_msg = ""
        self.char_select_msg_timer = 0.0
        self.char_select_msg_color = COLORS["text_gold"]
        self.endless_mode = False
        self.kills = 0
        self.bosses_defeated = 0
        self.elapsed_time = 0.0
        self.run_elapsed_sec = 0.0
        self.run_kills = 0
        self.run_boss_kills = 0
        self.run_coins = 0
        self.recorded_3f_clear = False
        self.run_recorded = False
        self.run_new_record: dict[str, bool] = {
            "new_best_floor": False,
            "new_fastest_clear": False,
        }
        self.title_menu_index = 0
        self.shake_mag = 0.0
        self._empty_warn_timer = 0.0
        self._wheel_switch_cd = 0.0

        # UI 按鈕矩形
        self.perk_choices: list[dict[str, Any]] = []
        self.perk_rects: list[pygame.Rect] = []
        self._reward_log_queue: list[dict[str, float | int]] = []
        self.title_btn_start = pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 122, 128, 26)
        self.title_btn_records = pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 154, 128, 24)
        self.records_btn_back = pygame.Rect(VIRTUAL_WIDTH // 2 - 58, 232, 116, 24)
        self.char_btn_back = pygame.Rect(VIRTUAL_WIDTH // 2 - 58, 234, 116, 22)
        c_w, c_h, c_gap = 108, 158, 8
        c_total = c_w * len(CHARACTER_ORDER) + c_gap * (len(CHARACTER_ORDER) - 1)
        cx0 = (VIRTUAL_WIDTH - c_total) // 2
        self.char_card_rects: list[pygame.Rect] = [
            pygame.Rect(cx0 + i * (c_w + c_gap), 60, c_w, c_h)
            for i in range(len(CHARACTER_ORDER))
        ]
        self._char_previews: dict[str, pygame.Surface] = {}
        base_idle = self.sprites.get("player_idle")
        for cid in CHARACTER_ORDER:
            if cid == "gunmu":
                self._char_previews[cid] = pygame.transform.scale(self.sprites.get("player_gunmu_0"), (32, 32))
            else:
                tinted = tint_surface(base_idle, CHARACTERS[cid].get("tint_color", (255, 255, 255)))
                self._char_previews[cid] = pygame.transform.scale(tinted, (32, 32))
        self.victory_btn_finish = pygame.Rect(VIRTUAL_WIDTH // 2 - 122, 146, 114, 42)
        self.victory_btn_endless = pygame.Rect(VIRTUAL_WIDTH // 2 + 8, 146, 114, 42)
        self.pause_buttons: list[tuple[str, pygame.Rect]] = [
            ("resume", pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 92, 128, 22)),
            ("mute", pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 118, 128, 22)),
            ("restart", pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 144, 128, 22)),
            ("title", pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 170, 128, 22)),
            ("quit", pygame.Rect(VIRTUAL_WIDTH // 2 - 64, 196, 128, 22)),
        ]

        # 玩家與地牢
        self.player = Player(0.0, 0.0)
        self.floor: Floor = generate_floor(1, owned_weapons=self.player.owned_weapons)
        self._place_player_in_start()

        # 瞬態戰鬥實體（換房清空）
        self.player_bullets: list[Bullet] = []
        self.enemy_bullets: list[Bullet] = []
        self.slashes: list[SlashFX] = []
        self.particles: list[Particle] = []
        self.floating_texts: list[FloatingText] = []
        self.wine_puddles: list[dict[str, Any]] = []

        # 鏡頭偏移與滑鼠虛擬座標
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.mouse_vx = VIRTUAL_WIDTH * 0.5
        self.mouse_vy = VIRTUAL_HEIGHT * 0.5
        # 網頁觸控控制狀態（僅 emscripten 啟用）
        self._touch_active = False
        self._touch_move_fid: int | None = None
        self._touch_move_origin = (150.0, 560.0)
        self._touch_move_pos = (150.0, 560.0)
        self._touch_move_vec = (0.0, 0.0)
        self._touch_aim_fid: int | None = None
        self._touch_aim_origin = (1130.0, 560.0)
        self._touch_aim_pos = (1130.0, 560.0)
        self._touch_aim_vec = (1.0, 0.0)
        self._touch_aim_firing = False
        self._touch_btn_rects: list[tuple[str, int, pygame.Rect]] = [
            ("Q", pygame.K_q, pygame.Rect(980, 405, 62, 52)),
            ("衝", pygame.K_SPACE, pygame.Rect(1056, 405, 62, 52)),
            ("R", pygame.K_r, pygame.Rect(1132, 405, 62, 52)),
            ("E", pygame.K_e, pygame.Rect(1204, 405, 62, 52)),
            ("1", pygame.K_1, pygame.Rect(980, 344, 48, 42)),
            ("2", pygame.K_2, pygame.Rect(1036, 344, 48, 42)),
            ("3", pygame.K_3, pygame.Rect(1092, 344, 48, 42)),
            ("4", pygame.K_4, pygame.Rect(1148, 344, 48, 42)),
            ("M", pygame.K_m, pygame.Rect(18, 18, 48, 42)),
            ("II", pygame.K_ESCAPE, pygame.Rect(74, 18, 54, 42)),
        ]
        self._update_camera()

    def _place_player_in_start(self) -> None:
        start = self.floor.current_room
        self.player.x = start.width * 0.5
        self.player.y = start.height * 0.5

    def _clear_combat_fx(self) -> None:
        self.player_bullets.clear()
        self.enemy_bullets.clear()
        self.slashes.clear()
        self.particles.clear()
        self.floating_texts.clear()
        self.wine_puddles.clear()

    def _start_next_floor(self) -> None:
        next_num = self.floor.floor_num + 1
        self.player.damage_mult *= FLOOR_DAMAGE_GROWTH_MULT
        self.floor = generate_floor(next_num, owned_weapons=self.player.owned_weapons)
        if self.save.update_best_floor(next_num):
            self.run_new_record["new_best_floor"] = True
        self._clear_combat_fx()
        self._place_player_in_start()
        self.state = "PLAYING"
        self._update_camera()
        biome = get_biome_for_floor(next_num)
        tag = f"F{next_num} {biome['name']}" + (" (ENDLESS)" if self.floor.scale["is_endless"] else "")
        self.floating_texts.append(
            FloatingText(self.player.x, self.player.y - 18, tag, COLORS["text_gold"], life=1.1)
        )
        growth_pct = int(round((FLOOR_DAMAGE_GROWTH_MULT - 1.0) * 100))
        self.floating_texts.append(
            FloatingText(self.player.x, self.player.y - 31, f"樓層成長：全傷害 +{growth_pct}%", COLORS["vampire_heal"], life=1.25)
        )

    def _open_perk_select(self) -> None:
        if self.player.total_perks >= PERK_TOTAL_CAP:
            self.perk_choices = random.sample(
                SUPPLY_PERKS, k=min(3, len(SUPPLY_PERKS))
            )
        else:
            avail_normal = [
                p
                for p in PERKS
                if self.player.perk_counts.get(p["id"], 0)
                < int(p.get("max_level", PERK_MAX_LEVEL))
            ]
            avail_cost = [
                p
                for p in COST_PERKS
                if int(p.get("stars", 4)) <= 4
                and self.player.perk_counts.get(p["id"], 0)
                < int(p.get("max_level", PERK_MAX_LEVEL))
            ]
            choices = _weighted_sample_perks(avail_normal, min(3, len(avail_normal)))
            if len(choices) < 3 and avail_cost:
                extra = _weighted_sample_perks(avail_cost, 3 - len(choices))
                choices.extend(extra)
            if choices and avail_cost and random.random() < PERK_COST_POOL_CHANCE:
                if not any(c.get("is_cost") for c in choices):
                    cost_pick = _weighted_sample_perks(avail_cost, 1)[0]
                    replace_idx = random.randrange(len(choices))
                    choices[replace_idx] = cost_pick
            self.perk_choices = choices

        self.perk_rects = []
        n_cards = max(1, len(self.perk_choices))
        card_w, card_h, gap = 144, 136, 10
        total_w = card_w * n_cards + gap * (n_cards - 1)
        x0 = (VIRTUAL_WIDTH - total_w) // 2
        y0 = 76
        for i in range(len(self.perk_choices)):
            self.perk_rects.append(
                pygame.Rect(x0 + i * (card_w + gap), y0, card_w, card_h)
            )
        self.state = "PERK_SELECT"

    def _select_perk(self, index: int) -> None:
        if 0 <= index < len(self.perk_choices):
            perk = self.perk_choices[index]
            self.player.apply_perk(perk)
            self._start_next_floor()

    def _reset_game(self, target_state: str = "PLAYING") -> None:
        self.audio.stop_all()
        self.state = target_state
        self.endless_mode = False
        self.kills = 0
        self.bosses_defeated = 0
        self.elapsed_time = 0.0
        self.run_elapsed_sec = 0.0
        self.run_kills = 0
        self.run_boss_kills = 0
        self.run_coins = 0
        self.recorded_3f_clear = False
        self.run_recorded = False
        self.run_new_record = {
            "new_best_floor": False,
            "new_fastest_clear": False,
        }
        self.shake_mag = 0.0
        self._empty_warn_timer = 0.0
        self._wheel_switch_cd = 0.0
        self.perk_choices.clear()
        self._reward_log_queue.clear()
        self.perk_rects.clear()
        self.player = Player(0.0, 0.0, char_id=self.selected_char_id)
        self.floor = generate_floor(1, owned_weapons=self.player.owned_weapons)
        self._clear_combat_fx()
        self._place_player_in_start()
        self._update_camera()

    def _toggle_mute(self) -> None:
        self.audio.toggle_mute()
        self.save.set_muted(self.audio.muted)

    def _finish_run(self, victory: bool) -> None:
        self.state = "VICTORY_SUMMARY" if victory else "GAME_OVER"
        if self.run_recorded:
            return
        self.run_recorded = True
        if victory:
            result = "CLEAR"
        elif self.recorded_3f_clear:
            result = "ENDLESS"
        else:
            result = "DEFEAT"
        rec = self.save.record_run(
            floor=self.floor.floor_num,
            duration_sec=self.run_elapsed_sec,
            kills=self.run_kills,
            boss_kills=self.run_boss_kills,
            coins_earned=self.run_coins,
            cleared=self.recorded_3f_clear or victory,
            result=result,
            char_id=self.selected_char_id,
            already_recorded_clear=self.recorded_3f_clear,
        )
        if rec.get("new_best_floor"):
            self.run_new_record["new_best_floor"] = True
        if rec.get("new_fastest_clear"):
            self.run_new_record["new_fastest_clear"] = True

    def _add_shake(self, amount: float) -> None:
        self.shake_mag = max(self.shake_mag, amount)

    def _toggle_fullscreen(self) -> None:
        self.is_fullscreen = not self.is_fullscreen
        if self.is_fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(WEB_RES if IS_WEB else WINDOW_SIZE)

    def _get_present_rect(self) -> pygame.Rect:
        sw, sh = self.screen.get_size()
        scale = min(sw / VIRTUAL_WIDTH, sh / VIRTUAL_HEIGHT)
        dw = max(1, int(round(VIRTUAL_WIDTH * scale)))
        dh = max(1, int(round(VIRTUAL_HEIGHT * scale)))
        dx = (sw - dw) // 2
        dy = (sh - dh) // 2
        return pygame.Rect(dx, dy, dw, dh)

    def _update_mouse_virtual(self) -> None:
        mx, my = pygame.mouse.get_pos()
        rect = self._get_present_rect()
        self.mouse_vx = max(0.0, min(VIRTUAL_WIDTH - 1.0, (mx - rect.x) * VIRTUAL_WIDTH / rect.w))
        self.mouse_vy = max(0.0, min(VIRTUAL_HEIGHT - 1.0, (my - rect.y) * VIRTUAL_HEIGHT / rect.h))

    def _update_camera(self) -> None:
        room = self.floor.current_room
        if room.width <= VIRTUAL_WIDTH:
            self.cam_x = (room.width - VIRTUAL_WIDTH) * 0.5
        else:
            self.cam_x = max(0.0, min(room.width - VIRTUAL_WIDTH, self.player.x - VIRTUAL_WIDTH * 0.5))

        if room.height <= VIRTUAL_HEIGHT:
            self.cam_y = (room.height - VIRTUAL_HEIGHT) * 0.5
        else:
            self.cam_y = max(0.0, min(room.height - VIRTUAL_HEIGHT, self.player.y - VIRTUAL_HEIGHT * 0.5))

    def _try_interact(self) -> None:
        room = self.floor.current_room
        # 寶箱互動
        if room.chest is not None and not room.chest.opened:
            dist = math.hypot(self.player.x - room.chest.x, self.player.y - room.chest.y)
            if dist <= INTERACT_RADIUS:
                room.chest.opened = True
                self.audio.play("chest_open")
                if self.player.hp < self.player.max_hp:
                    healed = self.player.heal(CHEST_HEAL_HP)
                    self.player.shield = self.player.max_shield
                    label = f"+{healed} HP / SH FULL"
                else:
                    self.player.max_shield += CHEST_BONUS_SHIELD_CAP
                    self.player.shield = self.player.max_shield
                    label = f"MAX SHIELD +{CHEST_BONUS_SHIELD_CAP}"
                self.floating_texts.append(
                    FloatingText(room.chest.x, room.chest.y - 16, label, COLORS["text_gold"], life=1.1)
                )
                spawn_burst_particles(
                    self.particles,
                    room.chest.x,
                    room.chest.y - 4,
                    COLORS["chest_gold"],
                    count=12,
                    speed_min=30.0,
                    speed_max=95.0,
                    life=0.38,
                    size=2,
                )
                chest_coins = max(1, int(round(random.randint(COIN_CHEST_DROP_MIN, COIN_CHEST_DROP_MAX) * self.player.coin_drop_mult)))
                spawn_coin_burst(
                    room.pickups,
                    room.chest.x,
                    room.chest.y + 4,
                    chest_coins,
                    orb_count=COIN_CHEST_ORB_COUNT,
                    spread_radius=22.0,
                )
                self._maybe_queue_reward_log(room.chest.x, room.chest.y)
                return

        # 商店商品購買互動
        for item in room.shop_items:
            if item.purchased:
                continue
            dist = math.hypot(self.player.x - item.x, self.player.y - item.y)
            if dist <= SHOP_INTERACT_RADIUS:
                self._buy_shop_item(room, item)
                return

        # 專屬武器掉落互動（重疊範圍內優先於傳送門，防止誤進下一層）
        if room.weapon_drop is not None:
            dist = math.hypot(
                self.player.x - room.weapon_drop.x,
                self.player.y - room.weapon_drop.y,
            )
            if dist <= WEAPON_PICKUP_RADIUS:
                drop_x = room.weapon_drop.x
                drop_y = room.weapon_drop.y
                new_wid = room.weapon_drop.weapon_id
                if new_wid in self.player.owned_weapons:
                    self.floating_texts.append(
                        FloatingText(
                            drop_x,
                            drop_y - 18,
                            "已持有此武器！",
                            COLORS["text_dim"],
                            life=0.8,
                        )
                    )
                    return
                old_wid = self.player.acquire_weapon(new_wid)
                if old_wid is None:
                    room.weapon_drop = None
                    pickup_label = "獲得"
                else:
                    room.weapon_drop.weapon_id = old_wid
                    pickup_label = "裝備"
                if WEAPONS[new_wid].get("exclusive"):
                    self.save.unlock_weapon(new_wid)
                self.audio.play("chest_open")
                wname = WEAPONS[new_wid]["name"]
                self.floating_texts.append(
                    FloatingText(
                        self.player.x,
                        self.player.y - 18,
                        f"{pickup_label}：{wname}",
                        COLORS["weapon_drop_glow"],
                        life=1.1,
                    )
                )
                spawn_burst_particles(
                    self.particles,
                    drop_x,
                    drop_y,
                    COLORS["weapon_drop_glow"],
                    count=14,
                    speed_min=30.0,
                    speed_max=95.0,
                    life=0.35,
                    size=2,
                )
                return

        # 傳送門互動
        if room.portal is not None:
            dist = math.hypot(self.player.x - room.portal.x, self.player.y - room.portal.y)
            if dist <= PORTAL_RADIUS + 12.0:
                if self.floor.floor_num == MAIN_FLOORS and not self.endless_mode:
                    self.state = "VICTORY_CHOICE"
                else:
                    self._open_perk_select()

    def _open_char_select(self) -> None:
        self.state = "CHAR_SELECT"
        self.char_select_msg = ""
        self.char_select_msg_timer = 0.0
        if self.selected_char_id in CHARACTER_ORDER:
            self.char_select_index = CHARACTER_ORDER.index(self.selected_char_id)
        else:
            self.char_select_index = 0

    def _confirm_char_selection(self, index: int) -> None:
        if not (0 <= index < len(CHARACTER_ORDER)):
            return
        self.char_select_index = index
        cid = CHARACTER_ORDER[index]
        cfg = CHARACTERS[cid]
        if self.save.is_char_unlocked(cid):
            self.selected_char_id = cid
            self._reset_game("PLAYING")
            return
        cost = int(cfg.get("unlock_cost", 0))
        if self.save.unlock_char(cid, cost):
            self.audio.play("chest_open")
            self.char_select_msg = f"已解鎖：{cfg['name']}！再按一次開始"
            self.char_select_msg_color = COLORS["vampire_heal"]
            self.char_select_msg_timer = 2.0
        else:
            self.char_select_msg = "金幣不足！"
            self.char_select_msg_color = COLORS["hp_fill"]
            self.char_select_msg_timer = 1.6

    def _handle_pause_action(self, action: str) -> None:
        if action == "resume":
            self.state = "PLAYING"
        elif action == "mute":
            self._toggle_mute()
        elif action == "restart":
            self._reset_game("PLAYING")
        elif action == "title":
            self._reset_game("TITLE")
        elif action == "quit":
            self.running = False

    def _handle_touch_event(self, event: pygame.event.Event) -> None:
        sw, sh = self.screen.get_size()
        sx = float(event.x) * sw
        sy = float(event.y) * sh
        fid = int(event.finger_id)

        if self.state != "PLAYING":
            if event.type == pygame.FINGERDOWN:
                # 選單畫面保留直接點擊按鈕
                rect = self._present_rect
                if rect.w > 0 and rect.h > 0:
                    vx = max(0.0, min(VIRTUAL_WIDTH - 1.0, (sx - rect.x) * VIRTUAL_WIDTH / rect.w))
                    vy = max(0.0, min(VIRTUAL_HEIGHT - 1.0, (sy - rect.y) * VIRTUAL_HEIGHT / rect.h))
                    self.mouse_vx, self.mouse_vy = vx, vy
                    mx, my = int(round(vx)), int(round(vy))
                    if self.state == "TITLE":
                        if self.title_btn_start.collidepoint(mx, my):
                            self.title_menu_index = 0
                            self._open_char_select()
                        elif self.title_btn_records.collidepoint(mx, my):
                            self.title_menu_index = 1
                            self.state = "RECORDS"
                    elif self.state == "CHAR_SELECT":
                        if self.char_btn_back.collidepoint(mx, my):
                            self.state = "TITLE"
                        else:
                            for i, r in enumerate(self.char_card_rects):
                                if r.collidepoint(mx, my):
                                    self._confirm_char_selection(i)
                                    break
                    elif self.state == "RECORDS":
                        if self.records_btn_back.collidepoint(mx, my):
                            self.state = "TITLE"
                    elif self.state == "PAUSED":
                        for action, r in self.pause_buttons:
                            if r.collidepoint(mx, my):
                                self._handle_pause_action(action)
                                break
                    elif self.state == "PERK_SELECT":
                        for i, r in enumerate(self.perk_rects):
                            if r.collidepoint(mx, my):
                                self._select_perk(i)
                                break
                    elif self.state == "VICTORY_CHOICE":
                        if self.victory_btn_finish.collidepoint(mx, my):
                            self._finish_run(victory=True)
                        elif self.victory_btn_endless.collidepoint(mx, my):
                            self.endless_mode = True
                            self._open_perk_select()
            return

        # 戰鬥中進入觸控模式（之後忽略 SDL2 合成滑鼠事件）
        self._touch_active = True
        scale_x = sw / WINDOW_WIDTH
        scale_y = sh / WINDOW_HEIGHT
        max_r = 68.0 * min(scale_x, scale_y)

        if event.type == pygame.FINGERDOWN:
            for _lbl, key_code, brect in self._touch_btn_rects:
                scaled_r = pygame.Rect(
                    int(brect.x * scale_x), int(brect.y * scale_y),
                    int(brect.w * scale_x), int(brect.h * scale_y),
                )
                if scaled_r.collidepoint(int(sx), int(sy)):
                    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key_code, mod=0))
                    return
            if sx < sw * 0.5 and self._touch_move_fid is None:
                self._touch_move_fid = fid
                self._touch_move_origin = (sx, sy)
                self._touch_move_pos = (sx, sy)
                self._touch_move_vec = (0.0, 0.0)
            elif sx >= sw * 0.5 and self._touch_aim_fid is None:
                self._touch_aim_fid = fid
                self._touch_aim_origin = (sx, sy)
                self._touch_aim_pos = (sx, sy)
                self._touch_aim_firing = True
        elif event.type == pygame.FINGERMOTION:
            if fid == self._touch_move_fid:
                ox, oy = self._touch_move_origin
                dx, dy = sx - ox, sy - oy
                dist = math.hypot(dx, dy)
                if dist > max_r and dist > 1e-4:
                    dx, dy = dx * max_r / dist, dy * max_r / dist
                self._touch_move_pos = (ox + dx, oy + dy)
                self._touch_move_vec = (dx / max_r, dy / max_r) if max_r > 1e-4 else (0.0, 0.0)
            elif fid == self._touch_aim_fid:
                ox, oy = self._touch_aim_origin
                dx, dy = sx - ox, sy - oy
                dist = math.hypot(dx, dy)
                if dist > max_r and dist > 1e-4:
                    dx, dy = dx * max_r / dist, dy * max_r / dist
                self._touch_aim_pos = (ox + dx, oy + dy)
                if dist > 6.0:
                    self._touch_aim_vec = (dx / dist, dy / dist)
                self._touch_aim_firing = True
        elif event.type == pygame.FINGERUP:
            if fid == self._touch_move_fid:
                self._touch_move_fid = None
                self._touch_move_vec = (0.0, 0.0)
            elif fid == self._touch_aim_fid:
                self._touch_aim_fid = None
                self._touch_aim_firing = False

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif IS_WEB and event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
                self._handle_touch_event(event)
                continue
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11 or (
                    event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)
                ):
                    self._toggle_fullscreen()
                    continue
                if event.key == pygame.K_m:
                    self._toggle_mute()
                    continue

                if self.state == "TITLE":
                    if event.key in (pygame.K_UP, pygame.K_w):
                        self.title_menu_index = (self.title_menu_index - 1) % 2
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        self.title_menu_index = (self.title_menu_index + 1) % 2
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        if self.title_menu_index == 0:
                            self._open_char_select()
                        else:
                            self.state = "RECORDS"
                    elif event.key == pygame.K_ESCAPE:
                        self.running = False
                elif self.state == "CHAR_SELECT":
                    if event.key in (pygame.K_LEFT, pygame.K_a):
                        self.char_select_index = (self.char_select_index - 1) % len(CHARACTER_ORDER)
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        self.char_select_index = (self.char_select_index + 1) % len(CHARACTER_ORDER)
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self._confirm_char_selection(self.char_select_index)
                    elif event.key == pygame.K_ESCAPE:
                        self.state = "TITLE"
                elif self.state == "RECORDS":
                    if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE, pygame.K_BACKSPACE):
                        self.state = "TITLE"
                elif self.state == "PAUSED":
                    if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_1):
                        self._handle_pause_action("resume")
                    elif event.key == pygame.K_2:
                        self._handle_pause_action("mute")
                    elif event.key in (pygame.K_r, pygame.K_3):
                        self._handle_pause_action("restart")
                    elif event.key == pygame.K_4:
                        self._handle_pause_action("title")
                    elif event.key in (pygame.K_q, pygame.K_5):
                        self._handle_pause_action("quit")
                elif self.state in ("GAME_OVER", "VICTORY_SUMMARY"):
                    if event.key in (pygame.K_r, pygame.K_RETURN, pygame.K_SPACE):
                        self._reset_game("PLAYING")
                    elif event.key == pygame.K_t:
                        self._reset_game("TITLE")
                    elif event.key == pygame.K_ESCAPE:
                        self.running = False
                elif self.state == "PERK_SELECT":
                    if event.key == pygame.K_1:
                        self._select_perk(0)
                    elif event.key == pygame.K_2:
                        self._select_perk(1)
                    elif event.key == pygame.K_3:
                        self._select_perk(2)
                    elif event.key == pygame.K_ESCAPE:
                        self.running = False
                elif self.state == "VICTORY_CHOICE":
                    if event.key == pygame.K_1:
                        self._finish_run(victory=True)
                    elif event.key == pygame.K_2:
                        self.endless_mode = True
                        self._open_perk_select()
                    elif event.key == pygame.K_ESCAPE:
                        self.running = False
                else:  # PLAYING
                    if event.key == pygame.K_ESCAPE:
                        self.state = "PAUSED"
                    elif event.key == pygame.K_SPACE:
                        keys = pygame.key.get_pressed()
                        dx = float(keys[pygame.K_d] or keys[pygame.K_RIGHT]) - float(
                            keys[pygame.K_a] or keys[pygame.K_LEFT]
                        )
                        dy = float(keys[pygame.K_s] or keys[pygame.K_DOWN]) - float(
                            keys[pygame.K_w] or keys[pygame.K_UP]
                        )
                        if self.player.try_dash(dx, dy):
                            self.audio.play("dash")
                            spawn_burst_particles(
                                self.particles,
                                self.player.x,
                                self.player.y + 3,
                                COLORS["dash_trail"],
                                count=5,
                                speed_min=20.0,
                                speed_max=60.0,
                                life=0.22,
                                size=2,
                            )
                    elif event.key == pygame.K_1:
                        self.player.switch_weapon(0)
                    elif event.key == pygame.K_2:
                        self.player.switch_weapon(1)
                    elif event.key == pygame.K_3:
                        self.player.switch_weapon(2)
                    elif event.key == pygame.K_4:
                        self.player.switch_weapon(3)
                    elif event.key == pygame.K_r:
                        self.player.start_reload()
                    elif event.key == pygame.K_e:
                        self._try_interact()
                    elif event.key == pygame.K_q:
                        keys = pygame.key.get_pressed()
                        dx = float(keys[pygame.K_d] or keys[pygame.K_RIGHT]) - float(
                            keys[pygame.K_a] or keys[pygame.K_LEFT]
                        )
                        dy = float(keys[pygame.K_s] or keys[pygame.K_DOWN]) - float(
                            keys[pygame.K_w] or keys[pygame.K_UP]
                        )
                        activated, spawned_bats = self.player.try_activate_skill(dx, dy)
                        if activated:
                            if spawned_bats:
                                self.player_bullets.extend(spawned_bats)
                                self.audio.play("slash")
                            elif self.player.skill_id == "shadow_dash":
                                self.audio.play("dash")
                            else:
                                self.audio.play("reload_done")
                            accent = self.player.char_cfg["accent_color"]
                            spawn_burst_particles(
                                self.particles,
                                self.player.x,
                                self.player.y,
                                accent,
                                count=10,
                                speed_min=25.0,
                                speed_max=85.0,
                                life=0.28,
                                size=2,
                            )
                            self.floating_texts.append(
                                FloatingText(
                                    self.player.x,
                                    self.player.y - 18,
                                    f"{self.player.skill_name}!",
                                    accent,
                                    life=0.8,
                                )
                            )
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if IS_WEB and self._touch_active and self.state == "PLAYING":
                    continue
                self._update_mouse_virtual()
                mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
                if self.state == "TITLE":
                    if self.title_btn_start.collidepoint(mx, my):
                        self.title_menu_index = 0
                        self._open_char_select()
                    elif self.title_btn_records.collidepoint(mx, my):
                        self.title_menu_index = 1
                        self.state = "RECORDS"
                elif self.state == "CHAR_SELECT":
                    if self.char_btn_back.collidepoint(mx, my):
                        self.state = "TITLE"
                    else:
                        for i, rect in enumerate(self.char_card_rects):
                            if rect.collidepoint(mx, my):
                                self._confirm_char_selection(i)
                                break
                elif self.state == "RECORDS":
                    if self.records_btn_back.collidepoint(mx, my):
                        self.state = "TITLE"
                elif self.state == "PAUSED":
                    for action, rect in self.pause_buttons:
                        if rect.collidepoint(mx, my):
                            self._handle_pause_action(action)
                            break
                elif self.state == "PERK_SELECT":
                    for i, rect in enumerate(self.perk_rects):
                        if rect.collidepoint(mx, my):
                            self._select_perk(i)
                            break
                elif self.state == "VICTORY_CHOICE":
                    if self.victory_btn_finish.collidepoint(mx, my):
                        self._finish_run(victory=True)
                    elif self.victory_btn_endless.collidepoint(mx, my):
                        self.endless_mode = True
                        self._open_perk_select()
            elif event.type == pygame.MOUSEWHEEL and self.state == "PLAYING":
                if self._wheel_switch_cd <= 0.0 and event.y != 0:
                    if self.player.cycle_weapon(-1 if event.y > 0 else 1):
                        self._wheel_switch_cd = WHEEL_SWITCH_DEBOUNCE

    def _maybe_queue_reward_log(self, x: float, y: float) -> None:
        if self.player.char_id != "gunmu":
            return
        chance = float(self.player.char_cfg.get("reward_log_chance", 0.18))
        if random.random() >= chance:
            return
        delay = float(self.player.char_cfg.get("reward_log_delay", 0.8))
        coins = int(self.player.char_cfg.get("reward_log_coins", 8))
        self.floating_texts.append(
            FloatingText(x, y - 26, "獲得：滾木×1", COLORS["text"], life=1.0)
        )
        self._reward_log_queue.append({"timer": delay, "coins": coins})

    def _damage_player(self, amount: int) -> None:
        if self.player.take_damage(amount):
            self.audio.play("hit_player")
            self._add_shake(4.0)
            spawn_burst_particles(
                self.particles,
                self.player.x,
                self.player.y,
                COLORS["hp_fill"],
                count=7,
                speed_min=35.0,
                speed_max=100.0,
                life=0.25,
                size=2,
            )
            self.floating_texts.append(
                FloatingText(
                    self.player.x,
                    self.player.y - 12,
                    f"-{amount}",
                    COLORS["hp_fill"],
                    life=0.6,
                )
            )
            if self.player.hp <= 0:
                self._finish_run(victory=False)

    def _on_room_cleared(self, room) -> None:
        room.cleared = True
        room.locked = False
        self.enemy_bullets.clear()
        self.audio.play("door_unlock")
        self.floating_texts.append(
            FloatingText(self.player.x, self.player.y - 18, "ROOM CLEAR!", COLORS["vampire_heal"], life=0.9)
        )
        if room.room_type == "combat":
            cx, cy = room.width * 0.5, room.height * 0.5
            room.pickups.append(Pickup("hp", cx - 12, cy, value=4))
            room.pickups.append(Pickup("ammo", cx + 12, cy, value=1))
        elif room.room_type == "boss":
            self.audio.play("level_clear")
            if self.save.update_best_floor(self.floor.floor_num):
                self.run_new_record["new_best_floor"] = True
            if self.floor.floor_num == MAIN_FLOORS and not self.recorded_3f_clear:
                new_fast = self.save.record_3f_clear(self.run_elapsed_sec)
                self.recorded_3f_clear = True
                if new_fast:
                    self.run_new_record["new_fastest_clear"] = True
            px = room.width * 0.5
            py = room.height * 0.5
            room.portal = Portal(px, py)
            boss_coins = max(1, int(round(random.randint(COIN_BOSS_DROP_MIN, COIN_BOSS_DROP_MAX) * self.player.coin_drop_mult)))
            boss_orbs = random.randint(COIN_BOSS_ORB_MIN, COIN_BOSS_ORB_MAX)
            spawn_coin_burst(
                room.pickups,
                px,
                py,
                boss_coins,
                orb_count=boss_orbs,
                spread_radius=36.0,
            )
            self._maybe_queue_reward_log(px, py)
            spawn_burst_particles(
                self.particles,
                px,
                py,
                COLORS["portal_outer"],
                count=18,
                speed_min=35.0,
                speed_max=115.0,
                life=0.45,
                size=3,
            )
            if random.random() < BOSS_EXCLUSIVE_DROP_CHANCE:
                drop_wid = random.choice(BOSS_EXCLUSIVE_WEAPON_IDS)
                dx, dy = room.find_clear_floor_pos(
                    px, py, WEAPON_DROP_MIN_PORTAL_DIST, radius=10
                )
                room.weapon_drop = WeaponDrop(drop_wid, dx, dy)
                self.floating_texts.append(
                    FloatingText(
                        dx,
                        dy - 18,
                        f"專屬武器：{WEAPONS[drop_wid]['name']}!",
                        COLORS["weapon_drop_glow"],
                        life=1.5,
                    )
                )
                spawn_burst_particles(
                    self.particles,
                    dx,
                    dy,
                    COLORS["weapon_drop_glow"],
                    count=20,
                    speed_min=30.0,
                    speed_max=105.0,
                    life=0.5,
                    size=3,
                )

    def _buy_shop_item(self, room: Any, item: ShopItem) -> None:
        eff = item.effect
        if "weapon_id" in eff and str(eff["weapon_id"]) in self.player.owned_weapons:
            self.floating_texts.append(
                FloatingText(item.x, item.y - 18, "已持有此武器！", COLORS["text_dim"], life=0.8)
            )
            return

        if self.run_coins < item.price:
            self.floating_texts.append(
                FloatingText(item.x, item.y - 18, "金幣不足！", COLORS["hp_fill"], life=0.8)
            )
            return

        self.run_coins -= item.price
        item.purchased = True
        self.audio.play("chest_open")

        if "heal_amount" in eff:
            self.player.heal(int(eff["heal_amount"]))
        if "max_shield_bonus" in eff:
            self.player.max_shield += int(eff["max_shield_bonus"])
        if "damage_mult" in eff:
            self.player.damage_mult *= float(eff["damage_mult"])
        if "fire_rate_mult" in eff:
            self.player.fire_rate_mult *= float(eff["fire_rate_mult"])
        if eff.get("refill_all_ammo"):
            for wid in self.player.owned_weapons:
                cfg = WEAPONS[wid]
                if not cfg["infinite_mag"]:
                    self.player.ammo[wid] = self.player.get_mag_size(wid)
                if not cfg.get("infinite_reserve", True):
                    self.player.reserve_ammo[wid] = self.player.get_max_reserve(wid)
        if "weapon_id" in eff:
            new_wid = str(eff["weapon_id"])
            old_wid = self.player.acquire_weapon(new_wid)
            if WEAPONS[new_wid].get("exclusive"):
                self.save.unlock_weapon(new_wid)
            if old_wid is not None:
                room.weapon_drop = WeaponDrop(
                    old_wid, item.x, max(TILE_SIZE * 2.5, item.y - 26)
                )

        self.floating_texts.append(
            FloatingText(item.x, item.y - 18, f"已購買：{item.name}", COLORS["text_gold"], life=1.0)
        )
        spawn_burst_particles(
            self.particles,
            item.x,
            item.y - 4,
            COLORS["text_gold"],
            count=12,
            speed_min=25.0,
            speed_max=85.0,
            life=0.35,
            size=2,
        )

    def _handle_boss_shatters(self, shatters: list[dict[str, Any]]) -> None:
        """處理冰鏡風暴小冰錐碎裂：引發小範圍消彈波與粒子回饋。"""
        for sh in shatters:
            sx = float(sh.get("x", 0.0))
            sy = float(sh.get("y", 0.0))
            clear_r = float(sh.get("clear_radius", 60.0))
            col = sh.get("color", COLORS["parry_spark"])
            clear_r_sq = clear_r * clear_r
            cleared = 0
            for eb in self.enemy_bullets:
                if eb.alive and (eb.x - sx) ** 2 + (eb.y - sy) ** 2 <= clear_r_sq:
                    eb.alive = False
                    cleared += 1
                    spawn_burst_particles(
                        self.particles, eb.x, eb.y, COLORS["parry_spark"], count=3, speed_min=30.0, speed_max=85.0, life=0.18, size=1
                    )
            self.audio.play("parry_bullet")
            self._add_shake(2.5)
            spawn_burst_particles(
                self.particles, sx, sy, col, count=12, speed_min=35.0, speed_max=115.0, life=0.28, size=2
            )
            label = f"消彈波 -{cleared}!" if cleared > 0 else "碎冰消彈!"
            self.floating_texts.append(
                FloatingText(sx, sy - 10, label, COLORS["parry_spark"], life=0.7)
            )

    def _maybe_drop_enemy_coin(self, room: Any, x: float, y: float) -> None:
        coin_mult = self.player.coin_drop_mult
        chance = min(1.0, COIN_ENEMY_DROP_CHANCE * coin_mult)
        dropped_coin = False
        if random.random() < chance:
            base_amount = random.randint(COIN_ENEMY_DROP_MIN, COIN_ENEMY_DROP_MAX)
            amount = max(1, int(round(base_amount * coin_mult)))
            spawn_coin_burst(room.pickups, x, y, amount, orb_count=1)
            dropped_coin = True
        if random.random() < ENEMY_AMMO_DROP_CHANCE:
            ox = 8.0 if dropped_coin else 0.0
            ax = max(TILE_SIZE * 1.5, min(room.width - TILE_SIZE * 1.5, x + ox))
            room.pickups.append(Pickup("ammo", ax, y, value=1))

    def _damage_crate(self, room: Any, crate: Crate) -> None:
        if crate.take_damage(1):
            self.audio.play("hit_enemy")
            spawn_burst_particles(
                self.particles,
                crate.x,
                crate.y,
                COLORS["crate_wood"],
                count=8,
                speed_min=30.0,
                speed_max=95.0,
                life=0.28,
                size=2,
            )
            if random.random() < CRATE_AMMO_DROP_CHANCE:
                room.pickups.append(Pickup("ammo", crate.x, crate.y, value=1))

    def _check_door_transition(self) -> None:
        room = self.floor.current_room
        exit_dir = room.get_triggered_door(self.player.rect)
        if exit_dir is None:
            return
        res = self.floor.move_to_neighbor(exit_dir)
        if res is None:
            return
        next_room, (nx, ny) = res
        self._clear_combat_fx()
        self.player.x = nx
        self.player.y = ny

        if next_room.room_type in ("combat", "boss") and not next_room.cleared:
            next_room.spawn_encounters(self.floor.scale, self.floor.floor_num)
            next_room.keep_enemies_away_from(self.player.x, self.player.y)
            if next_room.room_type == "boss":
                self.audio.play("boss_roar")
                self._add_shake(4.5)
                b_name = getattr(next_room.boss, "name", "BOSS")
                b_col = get_biome_for_floor(self.floor.floor_num)["accent"]
                self.floating_texts.append(
                    FloatingText(
                        next_room.width * 0.5,
                        next_room.height * 0.5 - 24,
                        f"BOSS：{b_name}!",
                        b_col,
                        life=1.2,
                    )
                )

        self._update_camera()

    def _spawn_wine_puddle(self, kind: str, x: float, y: float) -> None:
        if kind == "water":
            puddle = {
                "kind": "water",
                "x": float(x),
                "y": float(y),
                "radius": float(WINE_WATER_RADIUS),
                "ttl": float(WINE_WATER_DURATION),
                "max_ttl": float(WINE_WATER_DURATION),
                "tick_timer": 0.0,
            }
        elif kind == "hell":
            puddle = {
                "kind": "hell",
                "x": float(x),
                "y": float(y),
                "radius": float(WINE_HELL_RADIUS),
                "ttl": float(WINE_HELL_DURATION),
                "max_ttl": float(WINE_HELL_DURATION),
                "tick_timer": float(WINE_HELL_TICK_INTERVAL),
            }
        else:
            return
        self.wine_puddles.append(puddle)
        if len(self.wine_puddles) > 14:
            self.wine_puddles = self.wine_puddles[-14:]
        self.audio.play("wine_splash")

    def _trigger_overdrunk(self, room: Any, target: Any, is_boss: bool) -> None:
        coins = random.randint(WINE_OVERDRUNK_COIN_MIN, WINE_OVERDRUNK_COIN_MAX)
        spawn_coin_burst(room.pickups, target.x, target.y, coins, orb_count=coins, spread_radius=18.0)
        self.audio.play("wine_splash")
        spawn_burst_particles(
            self.particles,
            target.x,
            target.y,
            COLORS["drunk_bar"],
            count=12 if is_boss else 8,
            speed_min=30.0,
            speed_max=95.0,
            life=0.35,
            size=2,
        )
        self.floating_texts.append(
            FloatingText(
                target.x,
                target.y - (22 if is_boss else 14),
                f"過醉眩暈！+{coins}G",
                COLORS["drunk_bar"],
                life=0.95,
            )
        )
        self._add_shake(1.8 if is_boss else 1.0)

    def _apply_wine_hit(self, room: Any, bullet: Bullet, target: Any, is_boss: bool) -> None:
        if bullet.wine_cup in ("water", "hell"):
            self._spawn_wine_puddle(bullet.wine_cup, bullet.x, bullet.y)
        if bullet.drunk_add > 0 and hasattr(target, "add_drunk"):
            if target.add_drunk(bullet.drunk_add):
                self._trigger_overdrunk(room, target, is_boss)

    def _apply_confucius_hit(
        self, room: Any, bullet: Bullet, target: Any, boss: Any, is_boss: bool
    ) -> bool:
        if bullet.glyph == "ren":
            if random.random() < CONFUCIUS_REN_HEAL_CHANCE:
                healed = self.player.heal(1)
                if healed > 0:
                    self.audio.play("vampire_heal")
                    self.floating_texts.append(
                        FloatingText(
                            self.player.x,
                            self.player.y - 18,
                            "+1 HP (仁)",
                            COLORS["confucius_ren"],
                            life=0.7,
                        )
                    )
        elif bullet.glyph == "zhi":
            target.zhi_mark_timer = max(
                float(getattr(target, "zhi_mark_timer", 0.0)),
                float(CONFUCIUS_ZHI_MARK_DURATION),
            )
            self.floating_texts.append(
                FloatingText(
                    target.x,
                    target.y - (26 if is_boss else 18),
                    "智·易傷",
                    COLORS["confucius_zhi"],
                    life=0.65,
                )
            )
        elif bullet.glyph == "xin" and bullet.bounces_left > 0:
            candidates: list[Any] = [
                e for e in room.enemies if e.alive and id(e) not in bullet.hit_ids
            ]
            if boss is not None and boss.alive and id(boss) not in bullet.hit_ids:
                candidates.append(boss)
            best = None
            best_d = float(CONFUCIUS_XIN_BOUNCE_RANGE)
            for cand in candidates:
                d = math.hypot(cand.x - bullet.x, cand.y - bullet.y)
                if 0.0 < d <= best_d:
                    best_d = d
                    best = cand
            if best is not None:
                spd = math.hypot(bullet.vx, bullet.vy) or 260.0
                dx = best.x - bullet.x
                dy = best.y - bullet.y
                norm = math.hypot(dx, dy) or 1.0
                bullet.vx = (dx / norm) * spd
                bullet.vy = (dy / norm) * spd
                bullet.bounces_left -= 1
                spawn_burst_particles(
                    self.particles,
                    bullet.x,
                    bullet.y,
                    COLORS["confucius_xin"],
                    count=4,
                    speed_min=25.0,
                    speed_max=70.0,
                    life=0.18,
                    size=2,
                )
                return True
        return False

    def _draw_wine_puddles(self, rcam_x: float, rcam_y: float) -> None:
        if not self.wine_puddles:
            return
        for pd in self.wine_puddles:
            px = int(round(pd["x"] - rcam_x))
            py = int(round(pd["y"] - rcam_y))
            r = max(4, int(round(pd["radius"])))
            fade = min(1.0, pd["ttl"] / 0.6) if pd["ttl"] < 0.6 else 1.0
            base_alpha = int(round((115 if pd["kind"] == "water" else 145) * fade))
            psurf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            c = r + 2
            if pd["kind"] == "water":
                col = (*COLORS["wine_water"], base_alpha)
                rim = (*COLORS["wine_gold"], min(200, base_alpha + 40))
            else:
                col = (*COLORS["wine_hell"], base_alpha)
                rim = (*COLORS["wine_gold"], min(220, base_alpha + 55))
            pygame.draw.circle(psurf, col, (c, c), r)
            pygame.draw.circle(psurf, rim, (c, c), r, 1)
            phase = self.elapsed_time * 4.5 + pd["x"] * 0.13
            bx = c + int(round(math.cos(phase) * (r * 0.4)))
            by = c + int(round(math.sin(phase * 1.2) * (r * 0.3)))
            pygame.draw.circle(psurf, (255, 250, 225, min(220, base_alpha + 60)), (bx, by), 2)
            self.canvas.blit(psurf, (px - c, py - c))

    def _update(self, dt: float) -> None:
        self._update_mouse_virtual()

        if self.shake_mag > 0.0:
            self.shake_mag = max(0.0, self.shake_mag - SCREEN_SHAKE_DECAY * dt)

        for pt in self.particles:
            pt.update(dt)
        self.particles = [pt for pt in self.particles if pt.alive]

        for ft in self.floating_texts:
            ft.update(dt)
        self.floating_texts = [ft for ft in self.floating_texts if ft.alive]

        if self.char_select_msg_timer > 0.0:
            self.char_select_msg_timer = max(0.0, self.char_select_msg_timer - dt)
            if self.char_select_msg_timer <= 0.0:
                self.char_select_msg = ""

        if self.state != "PLAYING":
            return

        self.elapsed_time += dt
        self.run_elapsed_sec += dt
        if self._empty_warn_timer > 0.0:
            self._empty_warn_timer = max(0.0, self._empty_warn_timer - dt)
        if self._wheel_switch_cd > 0.0:
            self._wheel_switch_cd = max(0.0, self._wheel_switch_cd - dt)
        room = self.floor.current_room

        keys = pygame.key.get_pressed()
        move_x = float(keys[pygame.K_d] or keys[pygame.K_RIGHT]) - float(
            keys[pygame.K_a] or keys[pygame.K_LEFT]
        )
        move_y = float(keys[pygame.K_s] or keys[pygame.K_DOWN]) - float(
            keys[pygame.K_w] or keys[pygame.K_UP]
        )
        if IS_WEB and self._touch_active:
            tx, ty = self._touch_move_vec
            if abs(tx) > 0.08 or abs(ty) > 0.08:
                move_x, move_y = tx, ty
            ax, ay = self._touch_aim_vec
            self.mouse_vx = max(0.0, min(VIRTUAL_WIDTH - 1.0, (self.player.x - self.cam_x) + ax * 72.0))
            self.mouse_vy = max(0.0, min(VIRTUAL_HEIGHT - 1.0, (self.player.y - self.cam_y) + ay * 72.0))

        mouse_wx = self.mouse_vx + self.cam_x
        mouse_wy = self.mouse_vy + self.cam_y

        reload_done = self.player.update(
            dt=dt,
            move_x=move_x,
            move_y=move_y,
            mouse_world_x=mouse_wx,
            mouse_world_y=mouse_wy,
            is_solid_rect=room.is_solid_rect,
        )
        if reload_done:
            self.audio.play("reload_done")

        # 過門切房檢查
        self._check_door_transition()
        room = self.floor.current_room

        # 按住左鍵射擊／揮砍（觸控模式下改由右搖桿觸發自動連發）
        is_firing = self._touch_aim_firing if (IS_WEB and self._touch_active) else pygame.mouse.get_pressed()[0]
        if is_firing:
            cfg_cur = self.player.weapon_cfg
            if (
                not cfg_cur["infinite_mag"]
                and not self.player.reloading
                and self.player.ammo.get(self.player.weapon_id, 0) <= 0
                and not self.player.has_reserve_for_reload()
            ):
                if self._empty_warn_timer <= 0.0:
                    self._empty_warn_timer = 0.65
                    self.floating_texts.append(
                        FloatingText(
                            self.player.x,
                            self.player.y - 16,
                            "彈藥耗盡！",
                            COLORS["hp_fill"],
                            life=0.65,
                        )
                    )
            else:
                new_bullets, new_slash, sfx = self.player.try_attack()
                if sfx:
                    self.audio.play(sfx)
                if self.player.last_ambush_triggered:
                    self.player.last_ambush_triggered = False
                    self.floating_texts.append(
                        FloatingText(
                            self.player.x,
                            self.player.y - 22,
                            "偷襲 ×1.60!",
                            self.player.char_cfg.get("accent_color", COLORS["text_gold"]),
                            life=0.85,
                        )
                    )
                    if random.random() < 0.25:
                        self.audio.play("door_creak")
                if self.player.wine_last_notice:
                    n_col = (
                        COLORS["confucius_ren"]
                        if self.player.weapon_id == "analects_of_confucius"
                        else COLORS["wine_gold"]
                    )
                    self.floating_texts.append(
                        FloatingText(
                            self.player.x,
                            self.player.y - 20,
                            self.player.wine_last_notice,
                            n_col,
                            life=0.95,
                        )
                    )
                    self.player.wine_last_notice = ""
                if self.player.wine_candle_pulse:
                    self.player.wine_candle_pulse = False
                    cleared_n = 0
                    for eb in self.enemy_bullets:
                        if eb.alive and math.hypot(eb.x - self.player.x, eb.y - self.player.y) <= WINE_CANDLE_CLEAR_RADIUS:
                            eb.alive = False
                            cleared_n += 1
                            spawn_burst_particles(
                                self.particles, eb.x, eb.y, COLORS["wine_gold"], count=4, speed_min=30.0, speed_max=85.0, life=0.22, size=2
                            )
                    self.audio.play("wine_splash")
                    spawn_burst_particles(
                        self.particles, self.player.x, self.player.y, COLORS["wine_hell"], count=12, speed_min=35.0, speed_max=110.0, life=0.3, size=2
                    )
                    if cleared_n > 0:
                        self.floating_texts.append(
                            FloatingText(
                                self.player.x,
                                self.player.y - 28,
                                f"燭焰消彈 ×{cleared_n}",
                                COLORS["wine_gold"],
                                life=0.85,
                            )
                        )
                if new_bullets:
                    self.player_bullets.extend(new_bullets)
                    if self.player.weapon_id == "shotgun":
                        self._add_shake(2.6)
                    elif self.player.weapon_id == "rifle":
                        self._add_shake(0.9)
                    elif self.player.weapon_id == "fams_wine":
                        self._add_shake(1.3)
                    elif self.player.weapon_id == "analects_of_confucius":
                        self._add_shake(0.8)
                    else:
                        self._add_shake(1.2)
                if new_slash is not None:
                    self.slashes.append(new_slash)
                    self._add_shake(1.8)

        # 玩家子彈更新與判定（支援穿透 + 緩速 + Boss 白盾）
        boss = room.boss if (room.boss is not None and room.boss.alive) else None
        homing_targets: list[tuple[float, float]] = [
            (e.x, e.y) for e in room.enemies if e.alive
        ]
        if boss is not None and boss.alive:
            homing_targets.append((boss.x, boss.y))

        for b in self.player_bullets:
            if b.homing:
                hit_wall = b.update_homing(dt, homing_targets, room.is_solid_for_bullet)
            else:
                hit_wall = b.update(dt, room.is_solid_for_bullet)
            if hit_wall:
                if b.wine_cup in ("water", "hell"):
                    self._spawn_wine_puddle(b.wine_cup, b.x, b.y)
                spawn_burst_particles(
                    self.particles, b.x, b.y, COLORS["text_dim"], count=3, speed_min=20.0, speed_max=60.0, life=0.18, size=1
                )
                continue

            # 《孔子的論語》「禮」字子彈飛行途中清除敵方彈幕
            if b.clear_bullet_radius > 0.0:
                cleared_any = False
                for eb in self.enemy_bullets:
                    if eb.alive and math.hypot(eb.x - b.x, eb.y - b.y) <= b.clear_bullet_radius:
                        eb.alive = False
                        cleared_any = True
                        spawn_burst_particles(
                            self.particles, eb.x, eb.y, COLORS["confucius_li"], count=4, speed_min=30.0, speed_max=80.0, life=0.2, size=2
                        )
                if cleared_any:
                    self.audio.play("parry_bullet")

            b_rect = b.rect

            # 木箱碰撞：穿透彈／滾木打碎木箱後可繼續前進
            for cr in room.crates:
                if cr.alive and id(cr) not in b.hit_ids and b_rect.colliderect(cr.rect):
                    b.hit_ids.add(id(cr))
                    self._damage_crate(room, cr)
                    if not b.is_void_log and b.pierce <= 0:
                        b.alive = False
                        break
            if not b.alive:
                continue

            # 小怪碰撞：支援穿透 + 緩速 + 滾木擊退暈眩
            for e in room.enemies:
                if not e.alive or id(e) in b.hit_ids:
                    continue
                if b_rect.colliderect(e.rect):
                    b.hit_ids.add(id(e))
                    self.audio.play("hit_enemy")
                    spd = math.hypot(b.vx, b.vy) or 1.0
                    zhi_mult = 1.18 if getattr(e, "zhi_mark_timer", 0.0) > 0.0 else 1.0
                    hit_dmg = max(1, int(round(b.damage * b.crit_mult * zhi_mult)))
                    kb_force = b.knockback if b.is_void_log else 110.0
                    killed = e.take_damage(hit_dmg, (b.vx / spd) * kb_force, (b.vy / spd) * kb_force)
                    if b.stun_duration > 0.0:
                        e.stun_timer = max(e.stun_timer, b.stun_duration)
                    if b.slow_duration > 0.0:
                        e.apply_slow(b.slow_ratio, b.slow_duration)
                        spawn_burst_particles(
                            self.particles,
                            e.x,
                            e.y,
                            COLORS["slow_frost"],
                            count=3,
                            speed_min=20.0,
                            speed_max=55.0,
                            life=0.22,
                            size=2,
                        )
                    if b.heal_on_hit > 0:
                        self.player.heal(b.heal_on_hit)
                        self.audio.play("vampire_heal")
                        self.floating_texts.append(
                            FloatingText(self.player.x, self.player.y - 16, f"+{b.heal_on_hit} HP", COLORS["vampire_heal"], life=0.65)
                        )
                    if b.wine_cup:
                        self._apply_wine_hit(room, b, e, is_boss=False)
                    bounced = False
                    if b.glyph:
                        bounced = self._apply_confucius_hit(room, b, e, boss, is_boss=False)
                    dmg_col = (
                        CONFUCIUS_GLYPH_COLORS.get(b.glyph, COLORS["text_gold"])
                        if b.glyph
                        else (COLORS["magma_overheat"] if hit_dmg > b.damage else COLORS["text_gold"])
                    )
                    self.floating_texts.append(
                        FloatingText(e.x, e.y - 10, f"-{hit_dmg}", dmg_col, life=0.55)
                    )
                    spawn_burst_particles(
                        self.particles, b.x, b.y, e.cfg["color"], count=4, speed_min=30.0, speed_max=85.0, life=0.22, size=2
                    )
                    if killed:
                        self.kills += 1
                        self.run_kills += 1
                        self._maybe_drop_enemy_coin(room, e.x, e.y)
                        self._add_shake(2.2)
                        spawn_burst_particles(
                            self.particles, e.x, e.y, e.cfg["color"], count=10, speed_min=40.0, speed_max=115.0, life=0.35, size=3
                        )
                    if bounced:
                        break
                    if b.is_void_log:
                        continue
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        b.alive = False
                        break

            # Boss 可擊碎召喚物（如冰鏡風暴小冰錐）
            if b.alive and boss is not None and boss.alive and hasattr(boss, "hit_destructible"):
                shatters = boss.hit_destructible(b_rect, b.damage)
                if shatters:
                    self._handle_boss_shatters(shatters)
                    self.audio.play("hit_enemy")
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        b.alive = False
                        continue
                elif getattr(boss, "last_destructible_hit", False):
                    self.audio.play("hit_enemy")
                    spawn_burst_particles(
                        self.particles, b.x, b.y, COLORS["slow_frost"], count=4, speed_min=25.0, speed_max=70.0, life=0.18, size=2
                    )
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        b.alive = False
                        continue

            # Boss 碰撞：防穿透重複判定 + 緩速 + 白盾跳字與轉階展開提示
            if b.alive and boss is not None and boss.alive and id(boss) not in b.hit_ids and b_rect.colliderect(boss.rect):
                b.hit_ids.add(id(boss))
                self.audio.play("hit_enemy")
                prev_phase = boss.phase
                had_shield = getattr(boss, "shield", 0) > 0
                spd = math.hypot(b.vx, b.vy) or 1.0
                sh_mult = b.shield_mult if had_shield else 1.0
                hit_dmg = max(1, int(round(b.damage * b.crit_mult * sh_mult)))
                boss_kb = b.knockback if b.is_void_log else 80.0
                killed = boss.take_damage(hit_dmg, (b.vx / spd) * boss_kb, (b.vy / spd) * boss_kb)
                if b.slow_duration > 0.0 and hasattr(boss, "apply_slow"):
                    slow_pct = max(0.0, 1.0 - b.slow_ratio)
                    if boss.apply_slow(slow_pct, b.slow_duration):
                        spawn_burst_particles(
                            self.particles,
                            b.x,
                            b.y,
                            COLORS["slow_frost"],
                            count=3,
                            speed_min=20.0,
                            speed_max=55.0,
                            life=0.22,
                            size=2,
                        )
                if b.heal_on_hit > 0:
                    self.player.heal(b.heal_on_hit)
                    self.audio.play("vampire_heal")
                    self.floating_texts.append(
                        FloatingText(self.player.x, self.player.y - 16, f"+{b.heal_on_hit} HP", COLORS["vampire_heal"], life=0.65)
                    )
                if boss.phase > prev_phase:
                    self.audio.play("boss_roar")
                    self.floating_texts.append(
                        FloatingText(boss.x, boss.y - 24, "二階！白盾展開", COLORS["boss_shield"], life=1.0)
                    )
                    spawn_burst_particles(
                        self.particles,
                        boss.x,
                        boss.y,
                        COLORS["boss_shield"],
                        count=16,
                        speed_min=35.0,
                        speed_max=110.0,
                        life=0.35,
                        size=2,
                    )
                if b.wine_cup:
                    self._apply_wine_hit(room, b, boss, is_boss=True)
                bounced_b = False
                if b.glyph:
                    bounced_b = self._apply_confucius_hit(room, b, boss, boss, is_boss=True)
                shown_dmg = getattr(boss, "last_damage_taken", hit_dmg)
                if shown_dmg <= 0:
                    shown_dmg = hit_dmg
                dmg_col = (
                    COLORS["boss_shield"]
                    if had_shield
                    else (
                        CONFUCIUS_GLYPH_COLORS.get(b.glyph, COLORS["text_gold"])
                        if b.glyph
                        else (COLORS["magma_overheat"] if shown_dmg > b.damage else COLORS["text_gold"])
                    )
                )
                self.floating_texts.append(
                    FloatingText(b.x, b.y - 8, f"-{shown_dmg}", dmg_col, life=0.55)
                )
                spawn_burst_particles(
                    self.particles, b.x, b.y, COLORS["boss_core"], count=4, speed_min=30.0, speed_max=85.0, life=0.22, size=2
                )
                if killed:
                    self.kills += 1
                    self.bosses_defeated += 1
                    self.run_boss_kills += 1
                    self._add_shake(6.0)
                    spawn_burst_particles(
                        self.particles, boss.x, boss.y, COLORS["boss_core"], count=26, speed_min=45.0, speed_max=145.0, life=0.55, size=3
                    )
                if not bounced_b:
                    if b.pierce > 0:
                        b.pierce -= 1
                    else:
                        b.alive = False

        # 吸血鬼刀揮砍
        for s in self.slashes:
            s.update(dt, self.player.x, self.player.y)
            for eb in self.enemy_bullets:
                if eb.alive and s.covers(eb.x, eb.y):
                    eb.alive = False
                    self.audio.play("parry_bullet")
                    spawn_burst_particles(
                        self.particles, eb.x, eb.y, COLORS["parry_spark"], count=5, speed_min=45.0, speed_max=120.0, life=0.22, size=2
                    )

            if boss is not None and boss.alive and hasattr(boss, "try_parry_slash"):
                parried = boss.try_parry_slash(s)
                if parried:
                    self.audio.play("parry_bullet")
                    for ppx, ppy in parried:
                        spawn_burst_particles(
                            self.particles, ppx, ppy, COLORS["parry_spark"], count=6, speed_min=45.0, speed_max=125.0, life=0.24, size=2
                        )
                    self.floating_texts.append(
                        FloatingText(self.player.x, self.player.y - 16, "格擋!", COLORS["parry_spark"], life=0.6)
                    )

            if boss is not None and boss.alive and hasattr(boss, "hit_destructible"):
                sr = int(round(s.radius))
                s_rect = pygame.Rect(int(round(s.x - sr)), int(round(s.y - sr)), sr * 2, sr * 2)
                shatters = boss.hit_destructible(s_rect, s.damage, covers_fn=s.covers, hit_ids=s.hit_enemy_ids)
                if shatters:
                    self._handle_boss_shatters(shatters)

            for cr in room.crates:
                if cr.alive and id(cr) not in s.hit_enemy_ids and s.covers(cr.x, cr.y):
                    s.hit_enemy_ids.add(id(cr))
                    self._damage_crate(room, cr)

            hit_targets: list[tuple[Any, bool]] = [(e, False) for e in room.enemies if e.alive]
            if boss is not None and boss.alive:
                hit_targets.append((boss, True))

            for target, is_boss in hit_targets:
                if id(target) in s.hit_enemy_ids:
                    continue
                if s.covers(target.x, target.y):
                    s.hit_enemy_ids.add(id(target))
                    self.audio.play("hit_enemy")
                    prev_phase = target.phase if is_boss else 1
                    had_shield = is_boss and getattr(target, "shield", 0) > 0
                    dx = target.x - self.player.x
                    dy = target.y - self.player.y
                    d = math.hypot(dx, dy) or 1.0
                    killed = target.take_damage(
                        s.damage, kb_x=(dx / d) * 145.0, kb_y=(dy / d) * 145.0
                    )
                    if is_boss and target.phase > prev_phase:
                        self.audio.play("boss_roar")
                        self.floating_texts.append(
                            FloatingText(target.x, target.y - 24, "二階！白盾展開", COLORS["boss_shield"], life=1.0)
                        )
                        spawn_burst_particles(
                            self.particles,
                            target.x,
                            target.y,
                            COLORS["boss_shield"],
                            count=16,
                            speed_min=35.0,
                            speed_max=110.0,
                            life=0.35,
                            size=2,
                        )
                    self._add_shake(2.0)
                    shown_dmg = getattr(target, "last_damage_taken", s.damage) if is_boss else s.damage
                    if shown_dmg <= 0:
                        shown_dmg = s.damage
                    dmg_col = COLORS["boss_shield"] if had_shield else (COLORS["magma_overheat"] if is_boss and shown_dmg > s.damage else COLORS["slash_core"])
                    self.floating_texts.append(
                        FloatingText(target.x, target.y - 10, f"-{shown_dmg}", dmg_col, life=0.6)
                    )
                    spawn_burst_particles(
                        self.particles, target.x, target.y, COLORS["slash_edge"], count=6, speed_min=35.0, speed_max=95.0, life=0.24, size=2
                    )
                    if killed:
                        self.kills += 1
                        if is_boss:
                            self.bosses_defeated += 1
                            self.run_boss_kills += 1
                            self._add_shake(6.0)
                            spawn_burst_particles(
                                self.particles, target.x, target.y, COLORS["boss_core"], count=26, speed_min=45.0, speed_max=145.0, life=0.55, size=3
                            )
                        else:
                            self.run_kills += 1
                            self._maybe_drop_enemy_coin(room, target.x, target.y)
                            spawn_burst_particles(
                                self.particles, target.x, target.y, target.cfg["color"], count=10, speed_min=40.0, speed_max=115.0, life=0.35, size=3
                            )
                    if not s.heal_rolled:
                        s.heal_rolled = True
                        if random.random() < s.heal_chance:
                            self.player.heal(s.heal_amount)
                            self.audio.play("vampire_heal")
                            self.floating_texts.append(
                                FloatingText(self.player.x, self.player.y - 16, f"+{s.heal_amount}", COLORS["vampire_heal"], life=0.75)
                            )
                            spawn_burst_particles(
                                self.particles, self.player.x, self.player.y - 2, COLORS["vampire_heal"], count=7, speed_min=20.0, speed_max=65.0, life=0.3, size=2
                            )

        # 敵人與 Boss 更新（含邊界安全鉗制，防止被擊退到牆外導致卡關）
        p_rect = self.player.rect
        player_visible = not self.player.is_stealthed
        for e in room.enemies:
            if not e.alive:
                continue
            spawned = e.update(
                dt,
                self.player.x,
                self.player.y,
                room.is_solid_rect,
                target_visible=player_visible,
            )
            room.clamp_entity_inside(e)
            if spawned:
                self.enemy_bullets.extend(spawned)
            if player_visible and p_rect.colliderect(e.rect):
                self._damage_player(e.contact_damage)

        if boss is not None and boss.alive:
            if player_visible:
                boss_tx, boss_ty = self.player.x, self.player.y
            else:
                boss_tx, boss_ty = self.player.last_visible_pos
            spawned = boss.update(dt, boss_tx, boss_ty, room.is_solid_rect)
            room.clamp_entity_inside(boss)
            if spawned:
                self.enemy_bullets.extend(spawned)
            if player_visible and self.player.hp > 0 and p_rect.colliderect(boss.rect):
                cdmg = boss.current_contact_damage
                if cdmg > 0:
                    self._damage_player(cdmg)
            if player_visible and self.player.hp > 0 and hasattr(boss, "get_hazard_damage"):
                hdmg = boss.get_hazard_damage(p_rect)
                if hdmg > 0:
                    self._damage_player(hdmg)

        # 敵方子彈
        for eb in self.enemy_bullets:
            if not eb.alive:
                continue
            if eb.homing and player_visible:
                hit_w = eb.update_homing(dt, [(self.player.x, self.player.y)], room.is_solid_for_bullet)
            else:
                hit_w = eb.update(dt, room.is_solid_for_bullet)
            if hit_w:
                spawn_burst_particles(
                    self.particles, eb.x, eb.y, COLORS["bullet_enemy_single"], count=3, speed_min=18.0, speed_max=50.0, life=0.16, size=1
                )
                continue
            if eb.rect.colliderect(p_rect):
                if not player_visible:
                    # 不可觀測：敵彈無效穿過
                    continue
                if self.player.is_transparent_passive and id(self.player) not in eb.hit_ids:
                    miss_chance = float(self.player.char_cfg.get("ghost_miss_chance", 0.15))
                    if random.random() < miss_chance:
                        eb.hit_ids.add(id(self.player))
                        self.floating_texts.append(
                            FloatingText(self.player.x, self.player.y - 16, "MISS(空氣)", COLORS["text_dim"], life=0.7)
                        )
                        continue
                if id(self.player) in eb.hit_ids:
                    continue
                eb.alive = False
                self._damage_player(eb.damage)

        # M10：「獎勵滾木」延遲發放佇列
        if self._reward_log_queue:
            pending_logs: list[dict[str, float | int]] = []
            for entry in self._reward_log_queue:
                rem = float(entry["timer"]) - dt
                if rem <= 0.0:
                    bonus = int(entry["coins"])
                    self.run_coins += bonus
                    self.floating_texts.append(
                        FloatingText(self.player.x, self.player.y - 24, f"獎勵滾木 +{bonus}G", COLORS["text_gold"], life=1.1)
                    )
                else:
                    entry["timer"] = rem
                    pending_logs.append(entry)
            self._reward_log_queue = pending_logs

        # M9：《法姆的酒》地面水窪／地獄火池更新
        if self.wine_puddles:
            alive_puddles: list[dict[str, Any]] = []
            for pd in self.wine_puddles:
                pd["ttl"] -= dt
                if pd["ttl"] <= 0.0:
                    continue
                px_p, py_p, pr_p = pd["x"], pd["y"], pd["radius"]
                if pd["kind"] == "water":
                    for e in room.enemies:
                        if e.alive and math.hypot(e.x - px_p, e.y - py_p) <= pr_p + 6.0:
                            e.apply_slow(0.55, 0.25)
                    if boss is not None and boss.alive and hasattr(boss, "apply_slow"):
                        if math.hypot(boss.x - px_p, boss.y - py_p) <= pr_p + 12.0:
                            boss.apply_slow(0.45, 0.25)
                elif pd["kind"] == "hell":
                    pd["tick_timer"] -= dt
                    if pd["tick_timer"] <= 0.0:
                        pd["tick_timer"] = float(WINE_HELL_TICK_INTERVAL)
                        for e in room.enemies:
                            if e.alive and math.hypot(e.x - px_p, e.y - py_p) <= pr_p + 6.0:
                                killed_p = e.take_damage(WINE_HELL_TICK_DAMAGE, 0.0, 0.0)
                                self.floating_texts.append(
                                    FloatingText(e.x, e.y - 10, f"-{WINE_HELL_TICK_DAMAGE}", COLORS["wine_hell"], life=0.45)
                                )
                                if hasattr(e, "add_drunk") and e.add_drunk(WINE_HELL_DRUNK_TICK):
                                    self._trigger_overdrunk(room, e, is_boss=False)
                                if killed_p:
                                    self.kills += 1
                                    self.run_kills += 1
                                    self._maybe_drop_enemy_coin(room, e.x, e.y)
                                    spawn_burst_particles(
                                        self.particles, e.x, e.y, e.cfg["color"], count=8, speed_min=30.0, speed_max=95.0, life=0.3, size=2
                                    )
                        if boss is not None and boss.alive and math.hypot(boss.x - px_p, boss.y - py_p) <= pr_p + 12.0:
                            killed_bp = boss.take_damage(WINE_HELL_TICK_DAMAGE, 0.0, 0.0)
                            shown_bp = getattr(boss, "last_damage_taken", WINE_HELL_TICK_DAMAGE)
                            self.floating_texts.append(
                                FloatingText(boss.x, boss.y - 16, f"-{shown_bp}", COLORS["wine_hell"], life=0.45)
                            )
                            if hasattr(boss, "add_drunk") and boss.add_drunk(WINE_HELL_DRUNK_TICK):
                                self._trigger_overdrunk(room, boss, is_boss=True)
                            if killed_bp:
                                self.kills += 1
                                self.bosses_defeated += 1
                                self.run_boss_kills += 1
                                self._add_shake(6.0)
                                spawn_burst_particles(
                                    self.particles, boss.x, boss.y, COLORS["boss_core"], count=26, speed_min=45.0, speed_max=145.0, life=0.55, size=3
                                )
                alive_puddles.append(pd)
            self.wine_puddles = alive_puddles

        # M9：《孔子的論語》環繞竹簡護體消彈＆傷害
        if self.player.bamboo_slips_timer > 0.0 and self.player.bamboo_slips_count > 0:
            slip_n = self.player.bamboo_slips_count
            for si in range(slip_n):
                ang = self.player.bamboo_slips_angle + si * (math.tau / slip_n)
                sx_w = self.player.x + math.cos(ang) * CONFUCIUS_SLIP_ORBIT_RADIUS
                sy_w = self.player.y - 1.0 + math.sin(ang) * CONFUCIUS_SLIP_ORBIT_RADIUS
                for eb in self.enemy_bullets:
                    if eb.alive and math.hypot(eb.x - sx_w, eb.y - sy_w) <= 8.5:
                        eb.alive = False
                        self.audio.play("parry_bullet")
                        spawn_burst_particles(
                            self.particles, eb.x, eb.y, COLORS["bamboo_slip"], count=4, speed_min=30.0, speed_max=85.0, life=0.2, size=2
                        )
                slip_targets: list[tuple[Any, bool]] = [(e, False) for e in room.enemies if e.alive]
                if boss is not None and boss.alive:
                    slip_targets.append((boss, True))
                for tgt, is_b in slip_targets:
                    tid = id(tgt)
                    if tid in self.player.bamboo_slip_hit_cd:
                        continue
                    hit_r = 16.0 if is_b else 11.0
                    if math.hypot(tgt.x - sx_w, tgt.y - sy_w) <= hit_r:
                        self.player.bamboo_slip_hit_cd[tid] = 0.35
                        dx_s = tgt.x - self.player.x
                        dy_s = tgt.y - self.player.y
                        dn_s = math.hypot(dx_s, dy_s) or 1.0
                        killed_s = tgt.take_damage(6, (dx_s / dn_s) * 90.0, (dy_s / dn_s) * 90.0)
                        self.audio.play("hit_enemy")
                        self.floating_texts.append(
                            FloatingText(tgt.x, tgt.y - 12, "-6", COLORS["bamboo_slip"], life=0.5)
                        )
                        if killed_s:
                            self.kills += 1
                            if is_b:
                                self.bosses_defeated += 1
                                self.run_boss_kills += 1
                                self._add_shake(6.0)
                            else:
                                self.run_kills += 1
                                self._maybe_drop_enemy_coin(room, tgt.x, tgt.y)

        # 清理敵人、觸發第 2 波並檢查清房解鎖
        room.enemies = [e for e in room.enemies if e.alive]
        room.crates = [cr for cr in room.crates if cr.alive]
        if (
            room.room_type == "combat"
            and not room.cleared
            and room.spawned
            and not room.enemies
        ):
            if room.spawn_next_wave(self.player.x, self.player.y):
                self.audio.play("door_unlock")
                self.floating_texts.append(
                    FloatingText(
                        self.player.x,
                        self.player.y - 20,
                        f"第 {room.wave} 波來襲！",
                        COLORS["text_gold"],
                        life=1.0,
                    )
                )
                for e in room.enemies:
                    spawn_burst_particles(
                        self.particles,
                        e.x,
                        e.y,
                        e.cfg["color"],
                        count=6,
                        speed_min=20.0,
                        speed_max=65.0,
                        life=0.25,
                        size=2,
                    )

        if not room.cleared and room.is_encounter_cleared():
            self._on_room_cleared(room)

        # 傳送門、地面武器、商店商品動畫與掉落物拾取
        if room.portal is not None:
            room.portal.update(dt)
        if room.weapon_drop is not None:
            room.weapon_drop.update(dt)
        for item in room.shop_items:
            item.update(dt)

        for pk in room.pickups:
            if not pk.alive:
                continue
            pull_ok = self.player.needs_ammo() if pk.kind == "ammo" else True
            pk.update(dt, self.player.x, self.player.y, pull_allowed=pull_ok)
            if math.hypot(pk.x - self.player.x, pk.y - self.player.y) <= 12.0:
                if pk.kind == "coin":
                    pk.alive = False
                    self.run_coins += pk.value
                    txt = f"+{pk.value}G"
                    col = COLORS["text_gold"]
                elif pk.kind == "ammo":
                    added = self.player.add_ammo_pack(self.floor.floor_num)
                    if not added:
                        continue
                    pk.alive = False
                    self.audio.play("reload_done")
                    parts = [f"{WEAPONS[w]['name'][:2]}+{amt}" for w, amt in added.items()]
                    txt = "備彈 " + " ".join(parts)
                    col = COLORS["ammo_fill"]
                elif pk.kind == "hp":
                    pk.alive = False
                    healed = self.player.heal(pk.value)
                    txt = f"+{healed if healed > 0 else pk.value} HP"
                    col = COLORS["vampire_heal"]
                else:
                    pk.alive = False
                    self.player.shield = min(self.player.max_shield, self.player.shield + pk.value)
                    txt = f"+{pk.value} SH"
                    col = COLORS["shield_fill"]
                self.floating_texts.append(
                    FloatingText(self.player.x, self.player.y - 16, txt, col, life=0.75)
                )
        room.pickups = [pk for pk in room.pickups if pk.alive]

        self.player_bullets = [b for b in self.player_bullets if b.alive]
        self.enemy_bullets = [b for b in self.enemy_bullets if b.alive]
        self.slashes = [s for s in self.slashes if s.alive]

        self._update_camera()

    def _draw_room(self, ox: int, oy: int) -> None:
        room = self.floor.current_room
        biome_id = get_biome_for_floor(self.floor.floor_num)["id"]
        floor_0 = self.biome_tiles.get_tile(biome_id, "tile_floor_0")
        floor_1 = self.biome_tiles.get_tile(biome_id, "tile_floor_1")
        wall_tile = self.biome_tiles.get_tile(biome_id, "tile_wall")
        door_open = self.sprites.get("tile_door_open")
        door_locked = self.sprites.get("tile_door_locked")
        pillar_tile = self.biome_tiles.get_tile(biome_id, "tile_pillar")

        for r in range(room.rows):
            for c in range(room.cols):
                px = ox + c * TILE_SIZE
                py = oy + r * TILE_SIZE
                tile = room.grid[r][c]
                if tile == 1:
                    self.canvas.blit(wall_tile, (px, py))
                elif tile == 2:
                    self.canvas.blit(door_locked if room.locked else door_open, (px, py))
                elif tile == 3:
                    self.canvas.blit(pillar_tile, (px, py))
                else:
                    use_alt = ((r * 31 + c * 17 + r * c * 7) & 15) == 0
                    f_img = floor_1 if use_alt else floor_0
                    self.canvas.blit(f_img, (px, py))

    def _get_role_font(self, role: str) -> pygame.font.Font:
        filename, base_sz, is_bold = UI_FONT_ROLES[role]
        px_size = self._role_sizes.get(role, base_sz)
        key = (filename, px_size)
        font = self._font_cache.get(key)
        if font is None:
            font = _load_cjk_font(px_size, filename, bold=is_bold)
            self._font_cache[key] = font
        return font

    def _sync_ui_fonts(self, present_rect: pygame.Rect) -> None:
        self._present_rect = present_rect
        self._ui_scale = present_rect.w / VIRTUAL_WIDTH
        ratio = present_rect.h / WINDOW_HEIGHT
        changed = False
        for role, (_, base_sz, _) in UI_FONT_ROLES.items():
            min_sz = 12 if role == "sm" else (14 if role == "md" else 22)
            new_sz = max(min_sz, int(round(base_sz * ratio)))
            if self._role_sizes.get(role) != new_sz:
                self._role_sizes[role] = new_sz
                changed = True
        if changed:
            self._text_cache.clear()
            self.font_sm = self._get_role_font("sm")
            self.font_md = self._get_role_font("md")
            self.font_lg = self._get_role_font("lg")

    def _vx_to_sx(self, vx: float) -> int:
        r = self._present_rect
        return int(round(r.x + vx * r.w / VIRTUAL_WIDTH))

    def _vy_to_sy(self, vy: float) -> int:
        r = self._present_rect
        return int(round(r.y + vy * r.h / VIRTUAL_HEIGHT))

    def _queue_text(
        self,
        layer: list[tuple[Any, ...]],
        role: str,
        text: str,
        color: tuple[int, int, int],
        vx: float,
        vy: float,
        anchor: str = "topleft",
        shadow: bool = False,
        shadow_offset: tuple[int, int] = (1, 1),
    ) -> None:
        if not text:
            return
        layer.append((role, text, color, vx, vy, anchor, shadow, shadow_offset))

    def _render_text_cached(
        self,
        role: str,
        text: str,
        color: tuple[int, int, int],
    ) -> pygame.Surface:
        px_size = self._role_sizes[role]
        key = (role, px_size, text, color)
        surf = self._text_cache.get(key)
        if surf is None:
            if len(self._text_cache) > 640:
                self._text_cache.clear()
            surf = self._get_role_font(role).render(text, True, color)
            self._text_cache[key] = surf
        return surf

    def _flush_text_layer(self, layer: list[tuple[Any, ...]]) -> None:
        shadow_col = COLORS["bg"]
        for role, text, color, vx, vy, anchor, shadow, soff in layer:
            sx = self._vx_to_sx(vx)
            sy = self._vy_to_sy(vy)
            lbl = self._render_text_cached(role, text, color)
            rect = lbl.get_rect(**{anchor: (sx, sy)})
            if shadow:
                sh = self._render_text_cached(role, text, shadow_col)
                self.screen.blit(sh, rect.move(soff[0], soff[1]))
            self.screen.blit(lbl, rect)

    def _draw_interact_prompt(self, rcam_x: float, rcam_y: float) -> None:
        room = self.floor.current_room
        prompt = None
        prompt_col = COLORS["text_gold"]
        tx, ty = 0.0, 0.0
        if room.chest is not None and not room.chest.opened:
            if math.hypot(self.player.x - room.chest.x, self.player.y - room.chest.y) <= INTERACT_RADIUS:
                prompt = "[E] 開啟寶箱"
                tx, ty = room.chest.x, room.chest.y - 16
        else:
            for item in room.shop_items:
                if item.purchased:
                    continue
                if math.hypot(self.player.x - item.x, self.player.y - item.y) <= SHOP_INTERACT_RADIUS:
                    eff = item.effect
                    if "weapon_id" in eff and str(eff["weapon_id"]) in self.player.owned_weapons:
                        prompt = f"已持有：{item.name}"
                        prompt_col = COLORS["text_dim"]
                    else:
                        prompt = f"[E] 購買 {item.name} ({item.price}G)"
                        prompt_col = COLORS["text_gold"] if self.run_coins >= item.price else COLORS["hp_fill"]
                    tx, ty = item.x, item.y - 22
                    break

        if prompt is None and room.weapon_drop is not None and math.hypot(
            self.player.x - room.weapon_drop.x, self.player.y - room.weapon_drop.y
        ) <= WEAPON_PICKUP_RADIUS:
            wname = room.weapon_drop.weapon_cfg["name"]
            if room.weapon_drop.weapon_id in self.player.owned_weapons:
                prompt = f"已持有：{wname}"
                prompt_col = COLORS["text_dim"]
            else:
                action = "拾取武器" if len(self.player.owned_weapons) < 4 else "替換武器"
                prompt = f"[E] {action}：{wname}"
                prompt_col = COLORS["weapon_drop_glow"]
            tx, ty = room.weapon_drop.x, room.weapon_drop.y - 18
        elif prompt is None and room.portal is not None:
            if math.hypot(self.player.x - room.portal.x, self.player.y - room.portal.y) <= PORTAL_RADIUS + 12.0:
                prompt = "[E] 進入傳送門"
                tx, ty = room.portal.x, room.portal.y - 16

        if prompt:
            self._queue_text(
                self._hud_text_cmds,
                "sm",
                prompt,
                prompt_col,
                tx - rcam_x,
                ty - rcam_y,
                anchor="center",
                shadow=True,
                shadow_offset=(1, 1),
            )

    def _draw_crosshair(self) -> None:
        # 繪製於視窗最上層，維持銳利像素風格準星且不被遮罩覆蓋
        cx = self._vx_to_sx(self.mouse_vx)
        cy = self._vy_to_sy(self.mouse_vy)
        u = max(2, int(round(self._ui_scale)))
        color = COLORS["player_visor"]
        pygame.draw.rect(self.screen, color, (cx - 4 * u, cy - u // 2, 2 * u, u))
        pygame.draw.rect(self.screen, color, (cx + 2 * u, cy - u // 2, 2 * u, u))
        pygame.draw.rect(self.screen, color, (cx - u // 2, cy - 4 * u, u, 2 * u))
        pygame.draw.rect(self.screen, color, (cx - u // 2, cy + 2 * u, u, 2 * u))
        pygame.draw.rect(self.screen, COLORS["text"], (cx - u // 2, cy - u // 2, u, u))

    def _draw_bar(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        ratio: float,
        fill_color: tuple[int, int, int],
        bg_color: tuple[int, int, int],
        target: pygame.Surface | None = None,
    ) -> None:
        surf = target if target is not None else self.hud_canvas
        ratio = max(0.0, min(1.0, ratio))
        pygame.draw.rect(surf, (*bg_color[:3], 255), (x, y, w, h))
        fill_w = int(round(w * ratio))
        if fill_w > 0:
            pygame.draw.rect(surf, (*fill_color[:3], 255), (x, y, fill_w, h))
        pygame.draw.rect(surf, (*COLORS["panel_border"][:3], 255), (x, y, w, h), 1)

    def _draw_hud(self) -> None:
        p = self.player
        room = self.floor.current_room

        # 左上角：血條、護盾條、衝刺冷卻條、Q 技能條、樓層生態資訊
        bar_x, bar_w, bar_h = 8, 76, 7
        self._draw_bar(bar_x, 8, bar_w, bar_h, p.hp / max(1, p.max_hp), COLORS["hp_fill"], COLORS["hp_bg"])
        self._queue_text(
            self._hud_text_cmds, "sm", f"HP {p.hp}/{p.max_hp}", COLORS["text"],
            bar_x + bar_w + 4, 8 + bar_h * 0.5, anchor="midleft", shadow=True,
        )

        self._draw_bar(bar_x, 18, bar_w, bar_h, p.shield / max(1, p.max_shield), COLORS["shield_fill"], COLORS["shield_bg"])
        self._queue_text(
            self._hud_text_cmds, "sm", f"SH {p.shield}/{p.max_shield}", COLORS["text"],
            bar_x + bar_w + 4, 18 + bar_h * 0.5, anchor="midleft", shadow=True,
        )

        dash_ratio = p.dash_cooldown_progress
        dash_color = COLORS["dash_trail"] if dash_ratio >= 1.0 else COLORS["text_dim"]
        self._draw_bar(bar_x, 28, bar_w, 5, dash_ratio, dash_color, COLORS["reload_bg"])
        self._queue_text(
            self._hud_text_cmds, "sm", "DASH OK" if dash_ratio >= 1.0 else "DASH CD",
            COLORS["text_dim"], bar_x + bar_w + 4, 28 + 2.5, anchor="midleft", shadow=True,
        )

        # Q 主動技能冷卻／持續條
        if p.skill_buff_active:
            q_ratio = p.skill_buff_progress
            q_col = COLORS["text_gold"]
            q_txt = f"[Q] {p.skill_name} 發動 {p.skill_buff_timer:.1f}s"
        elif p.skill_ready:
            q_ratio = 1.0
            q_col = p.char_cfg["accent_color"]
            q_txt = f"[Q] {p.skill_name} 就緒"
        else:
            q_ratio = p.skill_cooldown_progress
            q_col = COLORS["text_dim"]
            q_txt = f"[Q] {p.skill_name} 冷卻 {p.skill_cooldown_timer:.1f}s"
        self._draw_bar(bar_x, 37, bar_w, 5, q_ratio, q_col, COLORS["reload_bg"])
        self._queue_text(
            self._hud_text_cmds, "sm", q_txt, q_col,
            bar_x + bar_w + 4, 37 + 2.5, anchor="midleft", shadow=True,
        )

        biome = get_biome_for_floor(self.floor.floor_num)
        floor_label = f"F{self.floor.floor_num}" + (" ENDLESS" if self.floor.scale["is_endless"] else f"/{MAIN_FLOORS}")
        wave_tag = ""
        if room.room_type == "combat" and room.spawned and not room.cleared:
            wave_tag = f" W{room.wave}/{room.total_waves}"
        self._queue_text(
            self._hud_text_cmds, "sm",
            f"{floor_label} {biome['name']} {room.room_type.upper()}{wave_tag}",
            COLORS["text_gold"], bar_x, 49, anchor="topleft", shadow=True,
        )
        self._queue_text(
            self._hud_text_cmds, "sm", f"金幣：{self.run_coins}",
            COLORS["text_gold"], bar_x, 60, anchor="topleft", shadow=True,
        )

        # 右上角：當前武器與彈匣／備彈／換彈條
        cfg = p.weapon_cfg
        slot_num = p.weapon_index + 1
        w_col = COLORS["weapon_drop_glow"] if cfg.get("exclusive") else COLORS["text"]
        self._queue_text(
            self._hud_text_cmds, "md", f"[{slot_num}] {cfg['name']}",
            w_col, VIRTUAL_WIDTH - 8, 6, anchor="topright", shadow=True,
        )

        if cfg["infinite_mag"]:
            ammo_str = "彈藥: 無限"
            ammo_col = COLORS["text_dim"]
        elif p.reloading:
            ammo_str = "換彈中..."
            ammo_col = COLORS["text_gold"]
        elif cfg.get("infinite_reserve", True):
            ammo_str = f"彈匣 / 備彈: {p.ammo[p.weapon_id]} / ∞"
            ammo_col = COLORS["text_dim"]
        else:
            cur_mag = p.ammo[p.weapon_id]
            cur_res = p.reserve_ammo.get(p.weapon_id, 0)
            ammo_str = f"彈匣 / 備彈: {cur_mag} / {cur_res}"
            ammo_col = COLORS["hp_fill"] if (cur_mag == 0 and cur_res == 0) else COLORS["text_dim"]

        self._queue_text(
            self._hud_text_cmds, "sm", ammo_str,
            ammo_col, VIRTUAL_WIDTH - 8, 20, anchor="topright", shadow=True,
        )

        minimap_top = 34
        if p.reloading:
            self._draw_bar(VIRTUAL_WIDTH - 78, 33, 70, 5, p.reload_progress, COLORS["reload_fill"], COLORS["reload_bg"])
            minimap_top = 42

        # M9 傳說武器狀態標籤
        if p.weapon_id == "fams_wine":
            cup = p.wine_current_cup
            cup_lbl = WINE_CUP_LABELS.get(cup, cup)
            cup_col = {
                "water": COLORS["wine_water"],
                "hell": COLORS["wine_hell"],
                "pukey": COLORS["pukey_pink"],
            }.get(cup, COLORS["wine_gold"])
            self._queue_text(
                self._hud_text_cmds, "sm", f"下杯：{cup_lbl}",
                cup_col, VIRTUAL_WIDTH - 8, minimap_top - 1, anchor="topright", shadow=True,
            )
            minimap_top += 10
            if p.wine_trick_card:
                trick_map = {
                    "heaven_hell": "地獄酒必中",
                    "devil_blessing": "惡魔祝酒",
                    "breakthrough": "貫穿戲法",
                    "reset_shot": "免費續杯",
                }
                self._queue_text(
                    self._hud_text_cmds, "sm",
                    f"戲法：{trick_map.get(p.wine_trick_card, p.wine_trick_card)}",
                    COLORS["wine_gold"], VIRTUAL_WIDTH - 8, minimap_top - 1, anchor="topright", shadow=True,
                )
                minimap_top += 10
        elif p.weapon_id == "analects_of_confucius":
            next_g = CONFUCIUS_GLYPHS[p.confucius_glyph_idx % len(CONFUCIUS_GLYPHS)]
            g_char = CONFUCIUS_GLYPH_CHARS[next_g]
            g_col = CONFUCIUS_GLYPH_COLORS[next_g]
            slip_tag = f" 竹簡{p.bamboo_slips_timer:.1f}s" if p.bamboo_slips_timer > 0.0 else ""
            self._queue_text(
                self._hud_text_cmds, "sm",
                f"下字：{g_char} 溫故{p.wengu_stacks}/{CONFUCIUS_WENGU_MAX_STACKS}{slip_tag}",
                g_col, VIRTUAL_WIDTH - 8, minimap_top - 1, anchor="topright", shadow=True,
            )
            minimap_top += 10

        # 右上角迷你小地圖
        def _minimap_text(txt: str, cx: int, cy: int, col: tuple[int, int, int]) -> None:
            self._queue_text(
                self._hud_text_cmds, "sm", txt, col, cx, cy, anchor="center", shadow=False,
            )

        draw_minimap(self.hud_canvas, self.floor, VIRTUAL_WIDTH - 8, minimap_top, text_cb=_minimap_text)

        # 底部 Boss 大血條（含 P2 薄白盾疊加條）
        if room.boss is not None and room.boss.alive:
            bw, bh = 280, 10
            bx = (VIRTUAL_WIDTH - bw) // 2
            by = VIRTUAL_HEIGHT - 20
            b_color = COLORS["boss_hp_p2"] if room.boss.phase == 2 else COLORS["boss_hp_fill"]
            self._draw_bar(bx, by, bw, bh, room.boss.hp / max(1, room.boss.max_hp), b_color, COLORS["hp_bg"])

            if getattr(room.boss, "shield", 0) > 0:
                sh_ratio = room.boss.shield / max(1, room.boss.max_shield)
                sh_w = int(round(bw * max(0.0, min(1.0, sh_ratio))))
                if sh_w > 0:
                    pygame.draw.rect(self.hud_canvas, (*COLORS["boss_shield"][:3], 255), (bx, by, sh_w, 3))

            b_drunk = int(getattr(room.boss, "drunk", 0))
            b_stun = float(getattr(room.boss, "stun_timer", 0.0))
            b_zhi = float(getattr(room.boss, "zhi_mark_timer", 0.0))
            if b_drunk > 0:
                self._draw_bar(bx, by + bh + 1, bw, 3, b_drunk / max(1, WINE_BOSS_DRUNK_THRESHOLD), COLORS["drunk_bar"], COLORS["hp_bg"])
            b_name = getattr(room.boss, "name", "深淵守衛")
            sh_tag = f"  [盾 {room.boss.shield}]" if getattr(room.boss, "shield", 0) > 0 else ""
            hud_tag = str(getattr(room.boss, "hud_tag", "") or "")
            state_tag = f"  [{hud_tag}]" if hud_tag else ""
            drunk_tag = f"  [醉 {b_drunk}/{WINE_BOSS_DRUNK_THRESHOLD}]" if b_drunk > 0 else ""
            stun_tag = "  [眩暈]" if b_stun > 0.0 else ""
            zhi_tag = "  [智·易傷]" if b_zhi > 0.0 else ""
            b_title = f"{b_name}  P{room.boss.phase}  {room.boss.hp}/{room.boss.max_hp}{sh_tag}{state_tag}{drunk_tag}{stun_tag}{zhi_tag}"
            self._queue_text(
                self._hud_text_cmds, "sm", b_title, COLORS["text"],
                VIRTUAL_WIDTH // 2, by - 7, anchor="center", shadow=True,
            )

        # 左下角靜音狀態提示
        mute_lbl = "[M] SFX: OFF" if self.audio.muted else "[M] SFX: ON"
        mute_col = COLORS["hp_fill"] if self.audio.muted else COLORS["text_dim"]
        self._queue_text(
            self._hud_text_cmds, "sm", mute_lbl, mute_col,
            8, VIRTUAL_HEIGHT - 6, anchor="bottomleft", shadow=True,
        )

    def _draw_title(self) -> None:
        self._draw_overlay_bg()
        self._queue_text(
            self._overlay_text_cmds, "lg", "SOUL DUNGEON", COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 54, anchor="center", shadow=True, shadow_offset=(2, 2),
        )
        self._queue_text(
            self._overlay_text_cmds, "sm", "Pixel Roguelite Shooter", COLORS["player_visor"],
            VIRTUAL_WIDTH // 2, 76, anchor="center", shadow=True,
        )

        best_str = (
            f"第 {self.save.best_floor} 層" if self.save.best_floor > 0 else "尚無紀錄"
        )
        summary = f"最高層數：{best_str}    ｜    金幣：{self.save.coins}"
        self._queue_text(
            self._overlay_text_cmds, "sm", summary, COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 99, anchor="center", shadow=True,
        )

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        buttons = (
            (0, self.title_btn_start, "開始遊戲", COLORS["text_gold"]),
            (1, self.title_btn_records, "個人記錄", COLORS["player_visor"]),
        )
        for idx, rect, label, accent in buttons:
            hovered = rect.collidepoint(mx, my)
            selected = self.title_menu_index == idx or hovered
            pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), rect)
            pygame.draw.rect(
                self.overlay_canvas,
                (*(COLORS["panel_selected"] if selected else accent)[:3], 255),
                rect,
                2 if selected else 1,
            )
            self._queue_text(
                self._overlay_text_cmds, "md", label, COLORS["text"],
                rect.centerx, rect.centery, anchor="center",
            )

        controls = [
            "WASD: 移動   滑鼠: 瞄準/射擊   Space: 衝刺   Q: 技能",
            "1-4/滾輪: 切槍   R: 換彈   E: 互動   M: 靜音",
            "F11: 全螢幕   方向鍵 + Enter: 選單   ESC: 暫停/離開",
        ]
        for idx, line in enumerate(controls):
            self._queue_text(
                self._overlay_text_cmds, "sm", line, COLORS["text_dim"],
                VIRTUAL_WIDTH // 2, 198 + idx * 14, anchor="center",
            )

        mute_lbl = "[M] SFX: OFF" if self.audio.muted else "[M] SFX: ON"
        mute_col = COLORS["hp_fill"] if self.audio.muted else COLORS["text_dim"]
        self._queue_text(
            self._overlay_text_cmds, "sm", mute_lbl, mute_col,
            8, VIRTUAL_HEIGHT - 6, anchor="bottomleft", shadow=True,
        )

    def _draw_char_select(self) -> None:
        self._draw_overlay_bg()
        self._queue_text(
            self._overlay_text_cmds, "lg", "選擇角色", COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 18, anchor="center", shadow=True, shadow_offset=(2, 2),
        )
        self._queue_text(
            self._overlay_text_cmds, "md", f"局外金幣：{self.save.coins}", COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 42, anchor="center",
        )

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        for idx, (cid, rect) in enumerate(zip(CHARACTER_ORDER, self.char_card_rects)):
            cfg = CHARACTERS[cid]
            unlocked = self.save.is_char_unlocked(cid)
            hovered = rect.collidepoint(mx, my)
            selected = self.char_select_index == idx or hovered
            accent = cfg["accent_color"]

            pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), rect)
            border_col = COLORS["panel_selected"] if selected else (accent if unlocked else COLORS["panel_border"])
            pygame.draw.rect(self.overlay_canvas, (*border_col[:3], 255), rect, 2 if selected else 1)

            preview = self._char_previews[cid]
            self.overlay_canvas.blit(preview, preview.get_rect(center=(rect.centerx, rect.y + 28)))

            self._queue_text(
                self._overlay_text_cmds, "md", cfg["name"], COLORS["text"],
                rect.centerx, rect.y + 56, anchor="center",
            )
            self._queue_text(
                self._overlay_text_cmds, "sm",
                f"HP {cfg['max_hp']}  /  護盾 {cfg['max_shield']}",
                COLORS["text_dim"], rect.centerx, rect.y + 73, anchor="center",
            )
            self._queue_text(
                self._overlay_text_cmds, "sm",
                f"[Q] {cfg['skill_name']} ({int(cfg['skill_cooldown'])}s)",
                accent, rect.centerx, rect.y + 92, anchor="center",
            )

            desc_y = rect.y + 109
            max_line_w = max(80, int(round((rect.w - 14) * self._ui_scale)))
            for line in _wrap_text(self.font_sm, str(cfg["skill_desc"]), max_line_w)[:2]:
                self._queue_text(
                    self._overlay_text_cmds, "sm", line, COLORS["text"],
                    rect.centerx, desc_y, anchor="center",
                )
                desc_y += 12

            if unlocked:
                status_str = "已解鎖 [Enter 開始]"
                status_col = COLORS["vampire_heal"]
            else:
                cost = int(cfg["unlock_cost"])
                status_str = f"解鎖：{cost} 金幣"
                status_col = COLORS["text_gold"] if self.save.coins >= cost else COLORS["hp_fill"]
            self._queue_text(
                self._overlay_text_cmds, "sm", status_str, status_col,
                rect.centerx, rect.bottom - 14, anchor="center",
            )

        if self.char_select_msg:
            self._queue_text(
                self._overlay_text_cmds, "sm", self.char_select_msg, self.char_select_msg_color,
                VIRTUAL_WIDTH // 2, 226, anchor="center", shadow=True,
            )

        hovered_back = self.char_btn_back.collidepoint(mx, my)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), self.char_btn_back)
        pygame.draw.rect(
            self.overlay_canvas,
            (*(COLORS["panel_selected"] if hovered_back else COLORS["panel_border"])[:3], 255),
            self.char_btn_back,
            2 if hovered_back else 1,
        )
        self._queue_text(
            self._overlay_text_cmds, "sm", "[ESC] 返回標題", COLORS["text"],
            self.char_btn_back.centerx, self.char_btn_back.centery, anchor="center",
        )

    def _draw_records(self) -> None:
        self._draw_overlay_bg()
        self._queue_text(
            self._overlay_text_cmds, "lg", "個人記錄", COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 21, anchor="center", shadow=True, shadow_offset=(2, 2),
        )

        left_rect = pygame.Rect(16, 44, 206, 178)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), left_rect)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_border"][:3], 255), left_rect, 1)
        self._queue_text(
            self._overlay_text_cmds, "md", "生涯統計", COLORS["player_visor"],
            left_rect.centerx, left_rect.y + 13, anchor="center",
        )
        pygame.draw.line(
            self.overlay_canvas,
            (*COLORS["panel_border"][:3], 255),
            (left_rect.x + 8, left_rect.y + 24),
            (left_rect.right - 8, left_rect.y + 24),
            1,
        )
        for idx, (label, val) in enumerate(self.save.get_records_lines()):
            ry = left_rect.y + 36 + idx * 18
            val_col = COLORS["text_gold"] if idx < 2 else COLORS["text"]
            self._queue_text(
                self._overlay_text_cmds, "sm", label, COLORS["text_dim"],
                left_rect.x + 10, ry, anchor="midleft",
            )
            self._queue_text(
                self._overlay_text_cmds, "sm", val, val_col,
                left_rect.right - 10, ry, anchor="midright",
            )

        right_rect = pygame.Rect(232, 44, 232, 178)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), right_rect)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_border"][:3], 255), right_rect, 1)
        self._queue_text(
            self._overlay_text_cmds, "md", "最近 5 局戰績", COLORS["text_gold"],
            right_rect.centerx, right_rect.y + 13, anchor="center",
        )
        pygame.draw.line(
            self.overlay_canvas,
            (*COLORS["panel_border"][:3], 255),
            (right_rect.x + 8, right_rect.y + 24),
            (right_rect.right - 8, right_rect.y + 24),
            1,
        )

        recent = self.save.recent_runs
        if not recent:
            self._queue_text(
                self._overlay_text_cmds, "sm", "尚無遊玩紀錄", COLORS["text_dim"],
                right_rect.centerx, right_rect.centery, anchor="center",
            )
        else:
            for idx, entry in enumerate(recent):
                ry = right_rect.y + 36 + idx * 28
                res = str(entry.get("result", "DEFEAT")).upper()
                if res == "CLEAR":
                    res_col = COLORS["vampire_heal"]
                elif res == "ENDLESS":
                    res_col = COLORS["panel_selected"]
                else:
                    res_col = COLORS["hp_fill"]

                self._queue_text(
                    self._overlay_text_cmds, "sm", str(entry.get("date", "")), COLORS["text_dim"],
                    right_rect.x + 8, ry, anchor="midleft",
                )
                self._queue_text(
                    self._overlay_text_cmds, "sm", res, res_col,
                    right_rect.right - 8, ry, anchor="midright",
                )

                detail = (
                    f"第 {entry.get('floor', 1)} 層  "
                    f"耗時 {format_duration(entry.get('duration_sec', 0.0))}  "
                    f"擊殺 {entry.get('kills', 0)}"
                )
                self._queue_text(
                    self._overlay_text_cmds, "sm", detail, COLORS["text"],
                    right_rect.x + 8, ry + 12, anchor="midleft",
                )
                if idx < len(recent) - 1:
                    pygame.draw.line(
                        self.overlay_canvas,
                        (*COLORS["wall_face_dark"][:3], 255),
                        (right_rect.x + 8, ry + 20),
                        (right_rect.right - 8, ry + 20),
                        1,
                    )

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        hovered = self.records_btn_back.collidepoint(mx, my)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), self.records_btn_back)
        pygame.draw.rect(
            self.overlay_canvas,
            (*(COLORS["panel_selected"] if hovered else COLORS["panel_border"])[:3], 255),
            self.records_btn_back,
            2 if hovered else 1,
        )
        self._queue_text(
            self._overlay_text_cmds, "sm", "[ESC] 返回標題", COLORS["text"],
            self.records_btn_back.centerx, self.records_btn_back.centery, anchor="center",
        )

    def _draw_paused(self) -> None:
        self._draw_overlay_bg()
        self._queue_text(
            self._overlay_text_cmds, "lg", "PAUSED", COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 62, anchor="center", shadow=True, shadow_offset=(2, 2),
        )

        labels = {
            "resume": "[1] RESUME",
            "mute": f"[2] SFX: {'OFF' if self.audio.muted else 'ON'} (M)",
            "restart": "[3] RESTART",
            "title": "[4] TITLE",
            "quit": "[5] QUIT",
        }
        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        for action, rect in self.pause_buttons:
            hovered = rect.collidepoint(mx, my)
            pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), rect)
            border = COLORS["panel_selected"] if hovered else COLORS["panel_border"]
            pygame.draw.rect(self.overlay_canvas, (*border[:3], 255), rect, 2 if hovered else 1)
            self._queue_text(
                self._overlay_text_cmds, "md", labels[action], COLORS["text"],
                rect.centerx, rect.centery, anchor="center",
            )

    def _draw_overlay_bg(self, alpha: int = 225) -> None:
        self.overlay_canvas.fill((8, 10, 18, max(0, min(255, int(alpha)))))

    def _draw_perk_select(self) -> None:
        self._draw_overlay_bg()
        is_capped = self.player.total_perks >= PERK_TOTAL_CAP
        title_str = "補給選擇" if is_capped else "選擇天賦"
        self._queue_text(
            self._overlay_text_cmds, "lg", title_str, COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 18, anchor="center", shadow=True, shadow_offset=(2, 2),
        )

        if is_capped:
            cap_msg = (
                f"天賦已達上限 ({PERK_TOTAL_CAP}/{PERK_TOTAL_CAP})，"
                "無法再獲得新能力，後續僅提供生命與備彈補給"
            )
            self._queue_text(
                self._overlay_text_cmds, "sm", cap_msg, COLORS["text_gold"],
                VIRTUAL_WIDTH // 2, 41, anchor="center",
            )
        else:
            prog_msg = f"天賦進度：{self.player.total_perks} / {PERK_TOTAL_CAP}"
            self._queue_text(
                self._overlay_text_cmds, "md", prog_msg, COLORS["player_visor"],
                VIRTUAL_WIDTH // 2, 41, anchor="center",
            )

        self._queue_text(
            self._overlay_text_cmds, "sm", "按 1 / 2 / 3 或點擊卡片選擇", COLORS["text_dim"],
            VIRTUAL_WIDTH // 2, 58, anchor="center",
        )

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        for i, (perk, rect) in enumerate(zip(self.perk_choices, self.perk_rects)):
            hovered = rect.collidepoint(mx, my)
            is_cost = bool(perk.get("is_cost", False))
            is_supply = bool(perk.get("is_supply", False))
            stars = int(perk.get("stars", 1))

            pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), rect)
            if is_cost:
                border_col = COLORS["panel_selected"] if hovered else COLORS["perk_cost_border"]
                border_w = 2
            else:
                border_col = COLORS["panel_selected"] if hovered else perk["color"]
                border_w = 2 if hovered else 1
            pygame.draw.rect(self.overlay_canvas, (*border_col[:3], 255), rect, border_w)

            if is_cost:
                self._queue_text(
                    self._overlay_text_cmds, "sm", f"[{i + 1}]", COLORS["perk_cost_text"],
                    rect.x + 8, rect.y + 12, anchor="midleft",
                )
                self._queue_text(
                    self._overlay_text_cmds, "sm", "[代價]", COLORS["perk_cost_text"],
                    rect.right - 8, rect.y + 12, anchor="midright",
                )
            else:
                self._queue_text(
                    self._overlay_text_cmds, "sm", f"[{i + 1}]", perk["color"],
                    rect.centerx, rect.y + 12, anchor="center",
                )

            star_col = COLORS["perk_5star"] if stars >= 5 else COLORS["text_gold"]
            self._queue_text(
                self._overlay_text_cmds, "sm", format_stars(stars), star_col,
                rect.centerx, rect.y + 27, anchor="center",
            )
            self._queue_text(
                self._overlay_text_cmds, "md", perk["name"], COLORS["text"],
                rect.centerx, rect.y + 44, anchor="center",
            )

            if is_supply:
                lv_str = "補給卡 (不計上限)"
                lv_col = COLORS["vampire_heal"]
            else:
                cur_lv = self.player.perk_counts.get(perk["id"], 0)
                max_lv = int(perk.get("max_level", PERK_MAX_LEVEL))
                nxt_str = "MAX" if cur_lv + 1 >= max_lv else f"Lv.{cur_lv + 1}"
                lv_str = f"Lv.{cur_lv} → {nxt_str} (上限 Lv.{max_lv})"
                lv_col = COLORS["text_gold"] if cur_lv + 1 >= max_lv else COLORS["player_visor"]
            self._queue_text(
                self._overlay_text_cmds, "sm", lv_str, lv_col,
                rect.centerx, rect.y + 63, anchor="center",
            )

            pygame.draw.line(
                self.overlay_canvas,
                (*COLORS["panel_border"][:3], 255),
                (rect.x + 8, rect.y + 75),
                (rect.right - 8, rect.y + 75),
                1,
            )

            text_y = rect.y + 88
            max_line_w = max(80, int(round((rect.w - 14) * self._ui_scale)))
            if is_cost:
                for line in _wrap_text(self.font_sm, str(perk.get("pros", "")), max_line_w):
                    self._queue_text(
                        self._overlay_text_cmds, "sm", line, COLORS["vampire_heal"],
                        rect.centerx, text_y, anchor="center",
                    )
                    text_y += 12
                for line in _wrap_text(self.font_sm, str(perk.get("cons", "")), max_line_w):
                    self._queue_text(
                        self._overlay_text_cmds, "sm", line, COLORS["perk_cost_text"],
                        rect.centerx, text_y, anchor="center",
                    )
                    text_y += 12
            else:
                for line in _wrap_text(self.font_sm, str(perk.get("desc", "")), max_line_w)[:3]:
                    self._queue_text(
                        self._overlay_text_cmds, "sm", line, COLORS["text_dim"],
                        rect.centerx, text_y, anchor="center",
                    )
                    text_y += 12

    def _draw_victory_choice(self) -> None:
        self._draw_overlay_bg()
        self._queue_text(
            self._overlay_text_cmds, "lg", "FLOOR 3 CLEARED!", COLORS["text_gold"],
            VIRTUAL_WIDTH // 2, 74, anchor="center", shadow=True, shadow_offset=(2, 2),
        )
        self._queue_text(
            self._overlay_text_cmds, "sm", "Choose your path:", COLORS["text"],
            VIRTUAL_WIDTH // 2, 108, anchor="center",
        )

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        for rect, label, key_hint, col in (
            (self.victory_btn_finish, "VICTORY", "[1] Finish Run", COLORS["vampire_heal"]),
            (self.victory_btn_endless, "ENDLESS", "[2] Floor 4+ & Perk", COLORS["panel_selected"]),
        ):
            hovered = rect.collidepoint(mx, my)
            pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_bg"][:3], 255), rect)
            pygame.draw.rect(
                self.overlay_canvas,
                (*(col if hovered else COLORS["panel_border"])[:3], 255),
                rect,
                2 if hovered else 1,
            )
            self._queue_text(
                self._overlay_text_cmds, "md", label, col,
                rect.centerx, rect.y + 15, anchor="center",
            )
            self._queue_text(
                self._overlay_text_cmds, "sm", key_hint, COLORS["text"],
                rect.centerx, rect.y + 30, anchor="center",
            )

    def _draw_summary(self, victory: bool) -> None:
        self._draw_overlay_bg(225)
        heading = "VICTORY!" if victory else "GAME OVER"
        h_col = COLORS["text_gold"] if victory else COLORS["hp_fill"]

        panel = pygame.Rect((VIRTUAL_WIDTH - 290) // 2, 48, 290, 180)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["minimap_bg"][:3], 255), panel, border_radius=4)
        pygame.draw.rect(self.overlay_canvas, (*COLORS["panel_border"][:3], 255), panel, 1, border_radius=4)
        pygame.draw.rect(
            self.overlay_canvas,
            (*h_col[:3], 255),
            (panel.x + 12, panel.y + 1, panel.w - 24, 2),
        )

        self._queue_text(
            self._overlay_text_cmds, "lg", heading, h_col,
            VIRTUAL_WIDTH // 2, 70, anchor="center", shadow=True, shadow_offset=(2, 2),
        )

        if self.run_new_record["new_best_floor"] or self.run_new_record["new_fastest_clear"]:
            self._queue_text(
                self._overlay_text_cmds, "md", "★ NEW RECORD! ★", COLORS["perk_5star"],
                VIRTUAL_WIDTH // 2, 95, anchor="center",
            )

        stats = [
            f"到達層數：第 {self.floor.floor_num} 層",
            f"本局耗時：{format_duration(self.run_elapsed_sec)}",
            f"小怪擊殺：{self.run_kills}   Boss 擊殺：{self.run_boss_kills}",
            f"結餘金幣：{self.run_coins}   天賦：{self.player.total_perks}/{PERK_TOTAL_CAP}",
        ]
        for idx, line in enumerate(stats):
            self._queue_text(
                self._overlay_text_cmds, "md", line, COLORS["text"],
                VIRTUAL_WIDTH // 2, 118 + idx * 19, anchor="center",
            )

        self._queue_text(
            self._overlay_text_cmds, "sm",
            "R / Enter / Space: 再來一局  |  T: 標題  |  ESC: 離開",
            COLORS["text_gold"], VIRTUAL_WIDTH // 2, 211, anchor="center",
        )

    def _render(self) -> None:
        present_rect = self._get_present_rect()
        self._sync_ui_fonts(present_rect)

        self._world_text_cmds.clear()
        self._hud_text_cmds.clear()
        self._overlay_text_cmds.clear()
        self.hud_canvas.fill((0, 0, 0, 0))
        self.overlay_canvas.fill((0, 0, 0, 0))

        biome = get_biome_for_floor(self.floor.floor_num)
        self.canvas.fill(biome["bg_color"])
        room = self.floor.current_room

        shake_x = random.uniform(-self.shake_mag, self.shake_mag) if self.shake_mag > 0.0 else 0.0
        shake_y = random.uniform(-self.shake_mag, self.shake_mag) if self.shake_mag > 0.0 else 0.0
        rcam_x = self.cam_x + shake_x
        rcam_y = self.cam_y + shake_y
        ox = -int(round(rcam_x))
        oy = -int(round(rcam_y))

        self._draw_room(ox, oy)

        draw_hud = False
        if self.state not in ("TITLE", "CHAR_SELECT", "RECORDS"):
            self._draw_wine_puddles(rcam_x, rcam_y)
            for cr in room.crates:
                cr.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            if room.chest is not None:
                room.chest.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            for item in room.shop_items:
                item.draw(self.canvas, self.sprites, self.font_sm, rcam_x, rcam_y, draw_text=False)
                if not item.purchased:
                    sx = item.x - rcam_x
                    sy = item.y - rcam_y
                    self._queue_text(
                        self._world_text_cmds, "sm", item.name, COLORS["text"],
                        sx, sy + 18, anchor="center", shadow=True,
                    )
                    self._queue_text(
                        self._world_text_cmds, "sm", f"{item.price}G", COLORS["text_gold"],
                        sx, sy + 27, anchor="center", shadow=True,
                    )
            if room.portal is not None:
                room.portal.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            if room.weapon_drop is not None:
                room.weapon_drop.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            for pk in room.pickups:
                pk.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            enemy_sprites = self.biome_tiles.get_sprite_view(biome["id"])
            for e in room.enemies:
                e.draw(self.canvas, enemy_sprites, rcam_x, rcam_y)
            if room.boss is not None and room.boss.alive:
                room.boss.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            for s in self.slashes:
                s.draw(self.canvas, rcam_x, rcam_y)

            self.player.draw(self.canvas, self.sprites, rcam_x, rcam_y)

            for b in self.player_bullets:
                b.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            for eb in self.enemy_bullets:
                eb.draw(self.canvas, self.sprites, rcam_x, rcam_y)

            for pt in self.particles:
                pt.draw(self.canvas, rcam_x, rcam_y)
            for ft in self.floating_texts:
                if ft.alive:
                    self._queue_text(
                        self._world_text_cmds, "sm", ft.text, ft.color,
                        ft.x - rcam_x, ft.y - rcam_y, anchor="center", shadow=True,
                    )

            if self.state not in ("VICTORY_SUMMARY", "GAME_OVER"):
                draw_hud = True
                self._draw_interact_prompt(rcam_x, rcam_y)
                self._draw_hud()

        overlay_active = True
        if self.state == "TITLE":
            self._draw_title()
        elif self.state == "CHAR_SELECT":
            self._draw_char_select()
        elif self.state == "RECORDS":
            self._draw_records()
        elif self.state == "PAUSED":
            self._draw_paused()
        elif self.state == "PERK_SELECT":
            self._draw_perk_select()
        elif self.state == "VICTORY_CHOICE":
            self._draw_victory_choice()
        elif self.state == "VICTORY_SUMMARY":
            self._draw_summary(victory=True)
        elif self.state == "GAME_OVER":
            self._draw_summary(victory=False)
        else:
            overlay_active = False

        # 第 1 層：480×270 像素遊戲畫面放大至視窗
        self.screen.fill((0, 0, 0))
        scaled_world = pygame.transform.scale(self.canvas, (present_rect.w, present_rect.h))
        self.screen.blit(scaled_world, present_rect.topleft)

        self.screen.set_clip(present_rect)

        # 第 2 層：世界座標反鋸齒文字（商店標籤、浮動傷害）
        self._flush_text_layer(self._world_text_cmds)

        # 第 3 層：HUD 圖示／血條與反鋸齒文字（暫停或天賦介面時會一併被遮罩壓暗）
        if draw_hud:
            scaled_hud = pygame.transform.scale(self.hud_canvas, (present_rect.w, present_rect.h))
            self.screen.blit(scaled_hud, present_rect.topleft)
            self._flush_text_layer(self._hud_text_cmds)

        # 第 4 層：半透明遮罩與 UI 面板＋最上層銳利反鋸齒文字
        if overlay_active:
            scaled_overlay = pygame.transform.scale(self.overlay_canvas, (present_rect.w, present_rect.h))
            self.screen.blit(scaled_overlay, present_rect.topleft)
            self._flush_text_layer(self._overlay_text_cmds)

        # 第 5 層：最上層像素風準星
        if self.state not in ("VICTORY_SUMMARY", "GAME_OVER"):
            self._draw_crosshair()

        if IS_WEB and self.state == "PLAYING":
            self._draw_touch_controls()

        self.screen.set_clip(None)
        pygame.display.flip()

    def _ensure_touch_cache(self, sw: int, sh: int) -> None:
        if self._touch_cache_size == (sw, sh) and self._touch_btns_surf is not None:
            return
        self._touch_cache_size = (sw, sh)
        scale_x = sw / WINDOW_WIDTH
        scale_y = sh / WINDOW_HEIGHT
        base_r = max(18, int(round(68 * min(scale_x, scale_y))))
        knob_r = max(9, int(round(26 * min(scale_x, scale_y))))

        def _make_circle(rad: int, fill_rgba: tuple[int, int, int, int], ring_rgba: tuple[int, int, int, int] | None = None) -> pygame.Surface:
            s = pygame.Surface((rad * 2 + 4, rad * 2 + 4), pygame.SRCALPHA)
            c = (rad + 2, rad + 2)
            pygame.draw.circle(s, fill_rgba, c, rad)
            if ring_rgba is not None:
                pygame.draw.circle(s, ring_rgba, c, rad, 2)
            return s

        self._touch_move_base_surf = _make_circle(base_r, (220, 232, 248, 38), (220, 232, 248, 96))
        self._touch_move_knob_surf = _make_circle(knob_r, (120, 230, 255, 130))
        self._touch_aim_base_surf = _make_circle(base_r, (255, 190, 140, 38), (255, 190, 140, 96))
        self._touch_aim_knob_surf = _make_circle(knob_r, (255, 120, 96, 140))

        btns_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        for label, _key_code, brect in self._touch_btn_rects:
            sr = pygame.Rect(
                int(brect.x * scale_x), int(brect.y * scale_y),
                int(brect.w * scale_x), int(brect.h * scale_y),
            )
            pygame.draw.rect(btns_surf, (28, 36, 52, 118), sr, border_radius=6)
            pygame.draw.rect(btns_surf, (196, 212, 232, 145), sr, 1, border_radius=6)
            txt = self.font_sm.render(label, True, (240, 246, 255))
            btns_surf.blit(txt, txt.get_rect(center=sr.center))
        self._touch_btns_surf = btns_surf

    def _draw_touch_controls(self) -> None:
        sw, sh = self.screen.get_size()
        self._ensure_touch_cache(sw, sh)
        scale_x = sw / WINDOW_WIDTH
        scale_y = sh / WINDOW_HEIGHT

        if self._touch_btns_surf is not None:
            self.screen.blit(self._touch_btns_surf, (0, 0))

        # 左下移動搖桿（複用快取底圓與搖桿頭）
        m_ox, m_oy = (
            (self._touch_move_origin[0], self._touch_move_origin[1])
            if self._touch_move_fid is not None
            else (150.0 * scale_x, 560.0 * scale_y)
        )
        m_px, m_py = (
            (self._touch_move_pos[0], self._touch_move_pos[1])
            if self._touch_move_fid is not None
            else (m_ox, m_oy)
        )
        if self._touch_move_base_surf is not None:
            self.screen.blit(self._touch_move_base_surf, self._touch_move_base_surf.get_rect(center=(int(m_ox), int(m_oy))))
        if self._touch_move_knob_surf is not None:
            self.screen.blit(self._touch_move_knob_surf, self._touch_move_knob_surf.get_rect(center=(int(m_px), int(m_py))))

        # 右下瞄準搖桿（拖曳方向 + 自動連發，複用快取底圓與搖桿頭）
        a_ox, a_oy = (
            (self._touch_aim_origin[0], self._touch_aim_origin[1])
            if self._touch_aim_fid is not None
            else (1130.0 * scale_x, 560.0 * scale_y)
        )
        a_px, a_py = (
            (self._touch_aim_pos[0], self._touch_aim_pos[1])
            if self._touch_aim_fid is not None
            else (a_ox, a_oy)
        )
        if self._touch_aim_base_surf is not None:
            self.screen.blit(self._touch_aim_base_surf, self._touch_aim_base_surf.get_rect(center=(int(a_ox), int(a_oy))))
        if self._touch_aim_knob_surf is not None:
            self.screen.blit(self._touch_aim_knob_surf, self._touch_aim_knob_surf.get_rect(center=(int(a_px), int(a_py))))

    async def run(self) -> None:
        pygame.mouse.set_visible(False)
        try:
            while self.running:
                dt = self.clock.tick(FPS) / 1000.0
                dt = min(dt, 0.05)
                self._handle_events()
                self._update(dt)
                self._render()
                await asyncio.sleep(0)
        finally:
            pygame.mouse.set_visible(True)
            pygame.quit()