"""遊戲主迴圈、地牢探索流程、Boss 戰、天賦選擇與無盡模式（M3）。"""

from __future__ import annotations

import math
import random
from typing import Any

import pygame

from src.config import (
    CHEST_BONUS_SHIELD_CAP,
    CHEST_HEAL_HP,
    COLORS,
    FPS,
    INTERACT_RADIUS,
    MAIN_FLOORS,
    PERKS,
    PORTAL_RADIUS,
    SCREEN_SHAKE_DECAY,
    TILE_SIZE,
    TITLE,
    VIRTUAL_HEIGHT,
    VIRTUAL_SIZE,
    VIRTUAL_WIDTH,
    WINDOW_HEIGHT,
    WINDOW_SIZE,
    WINDOW_WIDTH,
)
from src.audio import SoundManager
from src.dungeon import Floor, draw_minimap, generate_floor
from src.entities import (
    Bullet,
    FloatingText,
    Particle,
    Pickup,
    Player,
    SlashFX,
    spawn_burst_particles,
)
from src.sprites import SpriteBank

# 天賦卡簡短英文標題與描述（配合 pygame.font.Font(None) 內建字型確保清晰無方塊）
PERK_DISPLAY: dict[str, tuple[str, str]] = {
    "max_hp_up": ("VITALITY +", "Max HP +5, Heal +5"),
    "fire_rate_up": ("RAPID TRIGGER", "Fire/Slash Rate +15%"),
    "reload_speed_up": ("FAST RELOAD", "Reload Time -25%"),
    "dash_cd_down": ("SHADOW STEP", "Dash Cooldown -25%"),
    "extra_projectile": ("MULTISHOT", "Bullets +1 / Melee +20%"),
    "shield_overload": ("SHIELD SURGE", "Max Shield +2, Refill"),
}


class Game:
    """M3：完整多房間地牢流程、小地圖、Boss 雙階段、3 選 1 天賦、通關與無盡模式。"""

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption(TITLE)
        self.screen = pygame.display.set_mode(WINDOW_SIZE)
        self.canvas = pygame.Surface(VIRTUAL_SIZE)
        self.clock = pygame.time.Clock()
        self.running = True

        # 字型（零外部資源）
        self.font_sm = pygame.font.Font(None, 14)
        self.font_md = pygame.font.Font(None, 18)
        self.font_lg = pygame.font.Font(None, 30)

        # 精靈快取與 8-bit 合成音效（無音效卡自動靜音降級）
        self.sprites = SpriteBank()
        self.sprites.load()
        self.audio = SoundManager()

        # 遊戲統計與狀態機
        # 狀態：TITLE / PLAYING / PAUSED / PERK_SELECT / VICTORY_CHOICE / VICTORY_SUMMARY / GAME_OVER
        self.state = "TITLE"
        self.endless_mode = False
        self.kills = 0
        self.bosses_defeated = 0
        self.elapsed_time = 0.0
        self.shake_mag = 0.0

        # UI 按鈕矩形
        self.perk_choices: list[dict[str, Any]] = []
        self.perk_rects: list[pygame.Rect] = []
        self.title_btn_start = pygame.Rect(VIRTUAL_WIDTH // 2 - 58, 128, 116, 30)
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
        self.floor: Floor = generate_floor(1)
        self._place_player_in_start()

        # 瞬態戰鬥實體（換房清空）
        self.player_bullets: list[Bullet] = []
        self.enemy_bullets: list[Bullet] = []
        self.slashes: list[SlashFX] = []
        self.particles: list[Particle] = []
        self.floating_texts: list[FloatingText] = []

        # 鏡頭偏移與滑鼠虛擬座標
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.mouse_vx = VIRTUAL_WIDTH * 0.5
        self.mouse_vy = VIRTUAL_HEIGHT * 0.5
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

    def _start_next_floor(self) -> None:
        next_num = self.floor.floor_num + 1
        self.floor = generate_floor(next_num)
        self._clear_combat_fx()
        self._place_player_in_start()
        self.state = "PLAYING"
        self._update_camera()
        tag = f"FLOOR {next_num}" + (" (ENDLESS)" if self.floor.scale["is_endless"] else "")
        self.floating_texts.append(
            FloatingText(self.player.x, self.player.y - 18, tag, COLORS["text_gold"], life=1.1)
        )

    def _open_perk_select(self) -> None:
        self.perk_choices = random.sample(PERKS, k=min(3, len(PERKS)))
        self.perk_rects = []
        card_w, card_h, gap = 124, 96, 12
        total_w = card_w * len(self.perk_choices) + gap * (len(self.perk_choices) - 1)
        x0 = (VIRTUAL_WIDTH - total_w) // 2
        y0 = 96
        for i in range(len(self.perk_choices)):
            self.perk_rects.append(pygame.Rect(x0 + i * (card_w + gap), y0, card_w, card_h))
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
        self.shake_mag = 0.0
        self.perk_choices.clear()
        self.perk_rects.clear()
        self.player = Player(0.0, 0.0)
        self.floor = generate_floor(1)
        self._clear_combat_fx()
        self._place_player_in_start()
        self._update_camera()

    def _add_shake(self, amount: float) -> None:
        self.shake_mag = max(self.shake_mag, amount)

    def _update_mouse_virtual(self) -> None:
        mx, my = pygame.mouse.get_pos()
        self.mouse_vx = max(0.0, min(VIRTUAL_WIDTH - 1.0, mx * VIRTUAL_WIDTH / WINDOW_WIDTH))
        self.mouse_vy = max(0.0, min(VIRTUAL_HEIGHT - 1.0, my * VIRTUAL_HEIGHT / WINDOW_HEIGHT))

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
                return

        # 傳送門互動
        if room.portal is not None:
            dist = math.hypot(self.player.x - room.portal.x, self.player.y - room.portal.y)
            if dist <= PORTAL_RADIUS + 12.0:
                if self.floor.floor_num == MAIN_FLOORS and not self.endless_mode:
                    self.state = "VICTORY_CHOICE"
                else:
                    self._open_perk_select()

    def _handle_pause_action(self, action: str) -> None:
        if action == "resume":
            self.state = "PLAYING"
        elif action == "mute":
            self.audio.toggle_mute()
        elif action == "restart":
            self._reset_game("PLAYING")
        elif action == "title":
            self._reset_game("TITLE")
        elif action == "quit":
            self.running = False

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_m:
                    self.audio.toggle_mute()
                    continue

                if self.state == "TITLE":
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self._reset_game("PLAYING")
                    elif event.key == pygame.K_ESCAPE:
                        self.running = False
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
                        self.state = "VICTORY_SUMMARY"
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
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._update_mouse_virtual()
                mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
                if self.state == "TITLE":
                    if self.title_btn_start.collidepoint(mx, my):
                        self._reset_game("PLAYING")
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
                        self.state = "VICTORY_SUMMARY"
                    elif self.victory_btn_endless.collidepoint(mx, my):
                        self.endless_mode = True
                        self._open_perk_select()
            elif event.type == pygame.MOUSEWHEEL and self.state == "PLAYING":
                if event.y > 0:
                    self.player.cycle_weapon(-1)
                elif event.y < 0:
                    self.player.cycle_weapon(1)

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
                self.state = "GAME_OVER"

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
            room.pickups.append(Pickup("shield", cx + 12, cy, value=2))
        elif room.room_type == "boss":
            from src.entities import Portal

            self.audio.play("level_clear")
            room.portal = Portal(room.width * 0.5, room.height * 0.5)
            spawn_burst_particles(
                self.particles,
                room.width * 0.5,
                room.height * 0.5,
                COLORS["portal_outer"],
                count=18,
                speed_min=35.0,
                speed_max=115.0,
                life=0.45,
                size=3,
            )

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
            next_room.spawn_encounters(self.floor.scale)
            next_room.keep_enemies_away_from(self.player.x, self.player.y)
            if next_room.room_type == "boss":
                self.audio.play("boss_roar")
                self._add_shake(4.5)
                self.floating_texts.append(
                    FloatingText(
                        next_room.width * 0.5,
                        next_room.height * 0.5 - 24,
                        "BOSS!",
                        COLORS["boss_core"],
                        life=1.0,
                    )
                )

        self._update_camera()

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

        if self.state != "PLAYING":
            return

        self.elapsed_time += dt
        room = self.floor.current_room

        keys = pygame.key.get_pressed()
        move_x = float(keys[pygame.K_d] or keys[pygame.K_RIGHT]) - float(
            keys[pygame.K_a] or keys[pygame.K_LEFT]
        )
        move_y = float(keys[pygame.K_s] or keys[pygame.K_DOWN]) - float(
            keys[pygame.K_w] or keys[pygame.K_UP]
        )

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

        # 按住左鍵射擊／揮砍
        if pygame.mouse.get_pressed()[0]:
            new_bullets, new_slash, sfx = self.player.try_attack()
            if sfx:
                self.audio.play(sfx)
            if new_bullets:
                self.player_bullets.extend(new_bullets)
                if self.player.weapon_id == "shotgun":
                    self._add_shake(2.6)
                elif self.player.weapon_id == "rifle":
                    self._add_shake(0.9)
                else:
                    self._add_shake(1.2)
            if new_slash is not None:
                self.slashes.append(new_slash)
                self._add_shake(1.8)

        # 玩家子彈更新與判定
        boss = room.boss if (room.boss is not None and room.boss.alive) else None
        for b in self.player_bullets:
            hit_wall = b.update(dt, room.is_solid_for_bullet)
            if hit_wall:
                spawn_burst_particles(
                    self.particles, b.x, b.y, COLORS["text_dim"], count=3, speed_min=20.0, speed_max=60.0, life=0.18, size=1
                )
                continue
            b_rect = b.rect
            hit = False
            for e in room.enemies:
                if not e.alive:
                    continue
                if b_rect.colliderect(e.rect):
                    b.alive = False
                    hit = True
                    self.audio.play("hit_enemy")
                    spd = math.hypot(b.vx, b.vy) or 1.0
                    killed = e.take_damage(b.damage, (b.vx / spd) * 110.0, (b.vy / spd) * 110.0)
                    self.floating_texts.append(
                        FloatingText(e.x, e.y - 10, f"-{b.damage}", COLORS["text_gold"], life=0.55)
                    )
                    spawn_burst_particles(
                        self.particles, b.x, b.y, e.cfg["color"], count=4, speed_min=30.0, speed_max=85.0, life=0.22, size=2
                    )
                    if killed:
                        self.kills += 1
                        self._add_shake(2.2)
                        spawn_burst_particles(
                            self.particles, e.x, e.y, e.cfg["color"], count=10, speed_min=40.0, speed_max=115.0, life=0.35, size=3
                        )
                    break
            if not hit and boss is not None and boss.alive and b_rect.colliderect(boss.rect):
                b.alive = False
                self.audio.play("hit_enemy")
                prev_phase = boss.phase
                spd = math.hypot(b.vx, b.vy) or 1.0
                killed = boss.take_damage(b.damage, (b.vx / spd) * 80.0, (b.vy / spd) * 80.0)
                if boss.phase > prev_phase:
                    self.audio.play("boss_roar")
                self.floating_texts.append(
                    FloatingText(b.x, b.y - 8, f"-{b.damage}", COLORS["text_gold"], life=0.55)
                )
                spawn_burst_particles(
                    self.particles, b.x, b.y, COLORS["boss_core"], count=4, speed_min=30.0, speed_max=85.0, life=0.22, size=2
                )
                if killed:
                    self.kills += 1
                    self.bosses_defeated += 1
                    self._add_shake(6.0)
                    spawn_burst_particles(
                        self.particles, boss.x, boss.y, COLORS["boss_core"], count=26, speed_min=45.0, speed_max=145.0, life=0.55, size=3
                    )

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
                    dx = target.x - self.player.x
                    dy = target.y - self.player.y
                    d = math.hypot(dx, dy) or 1.0
                    killed = target.take_damage(
                        s.damage, kb_x=(dx / d) * 145.0, kb_y=(dy / d) * 145.0
                    )
                    if is_boss and target.phase > prev_phase:
                        self.audio.play("boss_roar")
                    self._add_shake(2.0)
                    self.floating_texts.append(
                        FloatingText(target.x, target.y - 10, f"-{s.damage}", COLORS["slash_core"], life=0.6)
                    )
                    spawn_burst_particles(
                        self.particles, target.x, target.y, COLORS["slash_edge"], count=6, speed_min=35.0, speed_max=95.0, life=0.24, size=2
                    )
                    if killed:
                        self.kills += 1
                        if is_boss:
                            self.bosses_defeated += 1
                            self._add_shake(6.0)
                            spawn_burst_particles(
                                self.particles, target.x, target.y, COLORS["boss_core"], count=26, speed_min=45.0, speed_max=145.0, life=0.55, size=3
                            )
                        else:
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
        for e in room.enemies:
            if not e.alive:
                continue
            spawned = e.update(dt, self.player.x, self.player.y, room.is_solid_rect)
            room.clamp_entity_inside(e)
            if spawned:
                self.enemy_bullets.extend(spawned)
            if p_rect.colliderect(e.rect):
                self._damage_player(e.contact_damage)

        if boss is not None and boss.alive:
            spawned = boss.update(dt, self.player.x, self.player.y, room.is_solid_rect)
            room.clamp_entity_inside(boss)
            if spawned:
                self.enemy_bullets.extend(spawned)
            if p_rect.colliderect(boss.rect):
                self._damage_player(boss.current_contact_damage)

        # 敵方子彈
        for eb in self.enemy_bullets:
            if not eb.alive:
                continue
            if eb.update(dt, room.is_solid_for_bullet):
                spawn_burst_particles(
                    self.particles, eb.x, eb.y, COLORS["bullet_enemy_single"], count=3, speed_min=18.0, speed_max=50.0, life=0.16, size=1
                )
                continue
            if eb.rect.colliderect(p_rect):
                eb.alive = False
                self._damage_player(eb.damage)

        # 清理敵人並檢查清房解鎖
        room.enemies = [e for e in room.enemies if e.alive]
        if not room.cleared and room.is_encounter_cleared():
            self._on_room_cleared(room)

        # 傳送門動畫與掉落物拾取
        if room.portal is not None:
            room.portal.update(dt)

        for pk in room.pickups:
            if not pk.alive:
                continue
            pk.update(dt, self.player.x, self.player.y)
            if math.hypot(pk.x - self.player.x, pk.y - self.player.y) <= 12.0:
                pk.alive = False
                if pk.kind == "hp":
                    healed = self.player.heal(pk.value)
                    txt = f"+{healed if healed > 0 else pk.value} HP"
                    col = COLORS["vampire_heal"]
                else:
                    self.player.shield = min(self.player.max_shield, self.player.shield + pk.value)
                    txt = f"+{pk.value} SH"
                    col = COLORS["shield_fill"]
                self.floating_texts.append(
                    FloatingText(self.player.x, self.player.y - 16, txt, col, life=0.7)
                )
        room.pickups = [pk for pk in room.pickups if pk.alive]

        self.player_bullets = [b for b in self.player_bullets if b.alive]
        self.enemy_bullets = [b for b in self.enemy_bullets if b.alive]
        self.slashes = [s for s in self.slashes if s.alive]

        self._update_camera()

    def _draw_room(self, ox: int, oy: int) -> None:
        room = self.floor.current_room
        floor_0 = self.sprites.get("tile_floor_0")
        floor_1 = self.sprites.get("tile_floor_1")
        wall_tile = self.sprites.get("tile_wall")
        door_open = self.sprites.get("tile_door_open")
        door_locked = self.sprites.get("tile_door_locked")

        for r in range(room.rows):
            for c in range(room.cols):
                px = ox + c * TILE_SIZE
                py = oy + r * TILE_SIZE
                tile = room.grid[r][c]
                if tile == 1:
                    self.canvas.blit(wall_tile, (px, py))
                elif tile == 2:
                    self.canvas.blit(door_locked if room.locked else door_open, (px, py))
                else:
                    f_img = floor_1 if (r * 7 + c * 13) % 5 == 0 else floor_0
                    self.canvas.blit(f_img, (px, py))

    def _draw_interact_prompt(self, rcam_x: float, rcam_y: float) -> None:
        room = self.floor.current_room
        prompt = None
        tx, ty = 0.0, 0.0
        if room.chest is not None and not room.chest.opened:
            if math.hypot(self.player.x - room.chest.x, self.player.y - room.chest.y) <= INTERACT_RADIUS:
                prompt = "[E] OPEN CHEST"
                tx, ty = room.chest.x, room.chest.y - 16
        elif room.portal is not None:
            if math.hypot(self.player.x - room.portal.x, self.player.y - room.portal.y) <= PORTAL_RADIUS + 12.0:
                prompt = "[E] ENTER PORTAL"
                tx, ty = room.portal.x, room.portal.y - 16

        if prompt:
            lbl = self.font_sm.render(prompt, True, COLORS["text_gold"])
            rect = lbl.get_rect(center=(int(round(tx - rcam_x)), int(round(ty - rcam_y))))
            self.canvas.blit(self.font_sm.render(prompt, True, COLORS["bg"]), rect.move(1, 1))
            self.canvas.blit(lbl, rect)

    def _draw_crosshair(self) -> None:
        cx = int(round(self.mouse_vx))
        cy = int(round(self.mouse_vy))
        color = COLORS["player_visor"]
        pygame.draw.line(self.canvas, color, (cx - 4, cy), (cx - 2, cy), 1)
        pygame.draw.line(self.canvas, color, (cx + 2, cy), (cx + 4, cy), 1)
        pygame.draw.line(self.canvas, color, (cx, cy - 4), (cx, cy - 2), 1)
        pygame.draw.line(self.canvas, color, (cx, cy + 2), (cx, cy + 4), 1)
        self.canvas.set_at((cx, cy), COLORS["text"])

    def _draw_bar(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        ratio: float,
        fill_color: tuple[int, int, int],
        bg_color: tuple[int, int, int],
    ) -> None:
        ratio = max(0.0, min(1.0, ratio))
        pygame.draw.rect(self.canvas, bg_color, (x, y, w, h))
        fill_w = int(round(w * ratio))
        if fill_w > 0:
            pygame.draw.rect(self.canvas, fill_color, (x, y, fill_w, h))
        pygame.draw.rect(self.canvas, COLORS["panel_border"], (x, y, w, h), 1)

    def _draw_hud(self) -> None:
        p = self.player
        room = self.floor.current_room

        # 左上角：血條、護盾條、衝刺冷卻條、樓層資訊
        bar_x, bar_w, bar_h = 8, 76, 7
        self._draw_bar(bar_x, 8, bar_w, bar_h, p.hp / max(1, p.max_hp), COLORS["hp_fill"], COLORS["hp_bg"])
        self.canvas.blit(self.font_sm.render(f"HP {p.hp}/{p.max_hp}", True, COLORS["text"]), (bar_x + bar_w + 4, 7))

        self._draw_bar(bar_x, 18, bar_w, bar_h, p.shield / max(1, p.max_shield), COLORS["shield_fill"], COLORS["shield_bg"])
        self.canvas.blit(self.font_sm.render(f"SH {p.shield}/{p.max_shield}", True, COLORS["text"]), (bar_x + bar_w + 4, 17))

        dash_ratio = p.dash_cooldown_progress
        dash_color = COLORS["dash_trail"] if dash_ratio >= 1.0 else COLORS["text_dim"]
        self._draw_bar(bar_x, 28, bar_w, 5, dash_ratio, dash_color, COLORS["reload_bg"])
        self.canvas.blit(self.font_sm.render("DASH OK" if dash_ratio >= 1.0 else "DASH CD", True, COLORS["text_dim"]), (bar_x + bar_w + 4, 26))

        floor_label = f"F{self.floor.floor_num}" + (" ENDLESS" if self.floor.scale["is_endless"] else f"/{MAIN_FLOORS}")
        self.canvas.blit(self.font_sm.render(f"{floor_label}  {room.room_type.upper()}", True, COLORS["text_gold"]), (bar_x, 38))

        # 右上角：當前武器與彈匣／換彈條
        cfg = p.weapon_cfg
        w_txt = self.font_md.render(f"[{cfg['key']}] {p.weapon_id.upper()}", True, COLORS["text"])
        self.canvas.blit(w_txt, w_txt.get_rect(topright=(VIRTUAL_WIDTH - 8, 7)))

        if cfg["infinite_mag"]:
            ammo_str = "AMMO: INF"
        elif p.reloading:
            ammo_str = "RELOADING..."
        else:
            ammo_str = f"AMMO: {p.ammo[p.weapon_id]}/{cfg['mag_size']}"

        ammo_txt = self.font_sm.render(ammo_str, True, COLORS["text_gold"] if p.reloading else COLORS["text_dim"])
        self.canvas.blit(ammo_txt, ammo_txt.get_rect(topright=(VIRTUAL_WIDTH - 8, 22)))

        minimap_top = 34
        if p.reloading:
            self._draw_bar(VIRTUAL_WIDTH - 78, 33, 70, 5, p.reload_progress, COLORS["reload_fill"], COLORS["reload_bg"])
            minimap_top = 42

        # 右上角迷你小地圖
        draw_minimap(self.canvas, self.floor, VIRTUAL_WIDTH - 8, minimap_top)

        # 底部 Boss 大血條
        if room.boss is not None and room.boss.alive:
            bw, bh = 280, 10
            bx = (VIRTUAL_WIDTH - bw) // 2
            by = VIRTUAL_HEIGHT - 20
            b_color = COLORS["boss_hp_p2"] if room.boss.phase == 2 else COLORS["boss_hp_fill"]
            self._draw_bar(bx, by, bw, bh, room.boss.hp / max(1, room.boss.max_hp), b_color, COLORS["hp_bg"])
            b_title = f"ABYSS WARDEN  P{room.boss.phase}  {room.boss.hp}/{room.boss.max_hp}"
            lbl = self.font_sm.render(b_title, True, COLORS["text"])
            self.canvas.blit(lbl, lbl.get_rect(center=(VIRTUAL_WIDTH // 2, by - 7)))

        # 左下角靜音狀態提示
        mute_lbl = "[M] SFX: OFF" if self.audio.muted else "[M] SFX: ON"
        mute_col = COLORS["hp_fill"] if self.audio.muted else COLORS["text_dim"]
        self.canvas.blit(self.font_sm.render(mute_lbl, True, mute_col), (8, VIRTUAL_HEIGHT - 14))

    def _draw_title(self) -> None:
        self._draw_overlay_bg()
        title = self.font_lg.render("SOUL DUNGEON", True, COLORS["text_gold"])
        self.canvas.blit(title, title.get_rect(center=(VIRTUAL_WIDTH // 2, 68)))
        sub = self.font_sm.render("Pixel Roguelite Shooter", True, COLORS["player_visor"])
        self.canvas.blit(sub, sub.get_rect(center=(VIRTUAL_WIDTH // 2, 90)))

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        hovered = self.title_btn_start.collidepoint(mx, my)
        pygame.draw.rect(self.canvas, COLORS["panel_bg"], self.title_btn_start)
        pygame.draw.rect(
            self.canvas,
            COLORS["panel_selected"] if hovered else COLORS["text_gold"],
            self.title_btn_start,
            2 if hovered else 1,
        )
        btn_txt = self.font_md.render("START GAME", True, COLORS["text"])
        self.canvas.blit(btn_txt, btn_txt.get_rect(center=self.title_btn_start.center))

        controls = [
            "WASD: Move    Mouse: Aim / Shoot    Space: Dash",
            "1-4 / Wheel: Weapon    R: Reload    E: Interact",
            "M: Mute SFX    ESC: Pause",
        ]
        for idx, line in enumerate(controls):
            c_surf = self.font_sm.render(line, True, COLORS["text_dim"])
            self.canvas.blit(c_surf, c_surf.get_rect(center=(VIRTUAL_WIDTH // 2, 184 + idx * 14)))

        mute_lbl = "[M] SFX: OFF" if self.audio.muted else "[M] SFX: ON"
        mute_col = COLORS["hp_fill"] if self.audio.muted else COLORS["text_dim"]
        self.canvas.blit(self.font_sm.render(mute_lbl, True, mute_col), (8, VIRTUAL_HEIGHT - 14))

    def _draw_paused(self) -> None:
        self._draw_overlay_bg()
        title = self.font_lg.render("PAUSED", True, COLORS["text_gold"])
        self.canvas.blit(title, title.get_rect(center=(VIRTUAL_WIDTH // 2, 62)))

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
            pygame.draw.rect(self.canvas, COLORS["panel_bg"], rect)
            border = COLORS["panel_selected"] if hovered else COLORS["panel_border"]
            pygame.draw.rect(self.canvas, border, rect, 2 if hovered else 1)
            txt = self.font_sm.render(labels[action], True, COLORS["text"])
            self.canvas.blit(txt, txt.get_rect(center=rect.center))

    def _draw_overlay_bg(self) -> None:
        overlay = pygame.Surface(VIRTUAL_SIZE, pygame.SRCALPHA)
        overlay.fill((8, 10, 18, 190))
        self.canvas.blit(overlay, (0, 0))

    def _draw_perk_select(self) -> None:
        self._draw_overlay_bg()
        title = self.font_lg.render("CHOOSE A PERK", True, COLORS["text_gold"])
        self.canvas.blit(title, title.get_rect(center=(VIRTUAL_WIDTH // 2, 46)))
        sub = self.font_sm.render("Press 1 / 2 / 3 or Click a Card", True, COLORS["text_dim"])
        self.canvas.blit(sub, sub.get_rect(center=(VIRTUAL_WIDTH // 2, 68)))

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        for i, (perk, rect) in enumerate(zip(self.perk_choices, self.perk_rects)):
            hovered = rect.collidepoint(mx, my)
            pygame.draw.rect(self.canvas, COLORS["panel_bg"], rect)
            border_col = COLORS["panel_selected"] if hovered else perk["color"]
            pygame.draw.rect(self.canvas, border_col, rect, 2 if hovered else 1)

            name_en, desc_en = PERK_DISPLAY.get(perk["id"], (perk["id"].upper(), "Bonus"))
            key_lbl = self.font_md.render(f"[{i + 1}]", True, perk["color"])
            self.canvas.blit(key_lbl, key_lbl.get_rect(center=(rect.centerx, rect.y + 18)))
            nm = self.font_sm.render(name_en, True, COLORS["text"])
            self.canvas.blit(nm, nm.get_rect(center=(rect.centerx, rect.y + 44)))
            ds = self.font_sm.render(desc_en, True, COLORS["text_dim"])
            self.canvas.blit(ds, ds.get_rect(center=(rect.centerx, rect.y + 68)))

    def _draw_victory_choice(self) -> None:
        self._draw_overlay_bg()
        title = self.font_lg.render("FLOOR 3 CLEARED!", True, COLORS["text_gold"])
        self.canvas.blit(title, title.get_rect(center=(VIRTUAL_WIDTH // 2, 74)))
        sub = self.font_sm.render("Choose your path:", True, COLORS["text"])
        self.canvas.blit(sub, sub.get_rect(center=(VIRTUAL_WIDTH // 2, 108)))

        mx, my = int(round(self.mouse_vx)), int(round(self.mouse_vy))
        for rect, label, key_hint, col in (
            (self.victory_btn_finish, "VICTORY", "[1] Finish Run", COLORS["vampire_heal"]),
            (self.victory_btn_endless, "ENDLESS", "[2] Floor 4+ & Perk", COLORS["panel_selected"]),
        ):
            hovered = rect.collidepoint(mx, my)
            pygame.draw.rect(self.canvas, COLORS["panel_bg"], rect)
            pygame.draw.rect(self.canvas, col if hovered else COLORS["panel_border"], rect, 2 if hovered else 1)
            t1 = self.font_md.render(label, True, col)
            t2 = self.font_sm.render(key_hint, True, COLORS["text"])
            self.canvas.blit(t1, t1.get_rect(center=(rect.centerx, rect.y + 15)))
            self.canvas.blit(t2, t2.get_rect(center=(rect.centerx, rect.y + 30)))

    def _draw_summary(self, victory: bool) -> None:
        self._draw_overlay_bg()
        heading = "VICTORY!" if victory else "GAME OVER"
        h_col = COLORS["text_gold"] if victory else COLORS["hp_fill"]
        title = self.font_lg.render(heading, True, h_col)
        self.canvas.blit(title, title.get_rect(center=(VIRTUAL_WIDTH // 2, 86)))

        mins = int(self.elapsed_time) // 60
        secs = int(self.elapsed_time) % 60
        stats = [
            f"Floor Reached: {self.floor.floor_num}",
            f"Kills: {self.kills}  (Bosses: {self.bosses_defeated})",
            f"Time: {mins:02d}:{secs:02d}",
            f"Perks Taken: {sum(self.player.perk_counts.values())}",
        ]
        for idx, line in enumerate(stats):
            surf = self.font_md.render(line, True, COLORS["text"])
            self.canvas.blit(surf, surf.get_rect(center=(VIRTUAL_WIDTH // 2, 122 + idx * 18)))

        retry = self.font_sm.render("R / Enter / Space: Restart  |  T: Title  |  ESC: Quit", True, COLORS["text_gold"])
        self.canvas.blit(retry, retry.get_rect(center=(VIRTUAL_WIDTH // 2, 212)))

    def _render(self) -> None:
        self.canvas.fill(COLORS["bg"])
        room = self.floor.current_room

        shake_x = random.uniform(-self.shake_mag, self.shake_mag) if self.shake_mag > 0.0 else 0.0
        shake_y = random.uniform(-self.shake_mag, self.shake_mag) if self.shake_mag > 0.0 else 0.0
        rcam_x = self.cam_x + shake_x
        rcam_y = self.cam_y + shake_y
        ox = -int(round(rcam_x))
        oy = -int(round(rcam_y))

        self._draw_room(ox, oy)

        if self.state != "TITLE":
            if room.chest is not None:
                room.chest.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            if room.portal is not None:
                room.portal.draw(self.canvas, self.sprites, rcam_x, rcam_y)
            for pk in room.pickups:
                pk.draw(self.canvas, self.sprites, rcam_x, rcam_y)

            for e in room.enemies:
                e.draw(self.canvas, self.sprites, rcam_x, rcam_y)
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
                ft.draw(self.canvas, self.font_sm, rcam_x, rcam_y)

            self._draw_interact_prompt(rcam_x, rcam_y)
            self._draw_hud()

        if self.state == "TITLE":
            self._draw_title()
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

        self._draw_crosshair()

        pygame.transform.scale(self.canvas, WINDOW_SIZE, self.screen)
        pygame.display.flip()

    def run(self) -> None:
        pygame.mouse.set_visible(False)
        try:
            while self.running:
                dt = self.clock.tick(FPS) / 1000.0
                dt = min(dt, 0.05)
                self._handle_events()
                self._update(dt)
                self._render()
        finally:
            pygame.mouse.set_visible(True)
            pygame.quit()
