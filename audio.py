"""純標準庫（math、array）即時合成 8-bit 復古音效管理器。"""

from __future__ import annotations

import array
import math
from typing import Callable

import pygame

SOUND_NAMES: tuple[str, ...] = (
    "shoot_pistol",
    "shoot_rifle",
    "shoot_shotgun",
    "reload_done",
    "slash",
    "parry_bullet",
    "vampire_heal",
    "dash",
    "hit_enemy",
    "hit_player",
    "chest_open",
    "door_unlock",
    "boss_roar",
    "level_clear",
    "wine_clink",
    "wine_splash",
    "guqin_pluck",
    "door_creak",
)


def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def _quantize(sample: float, bits: int = 6) -> float:
    """輕微振幅量化，營造 8-bit 復古顆粒感。"""
    if bits <= 0:
        return _clamp(sample)
    levels = float(1 << (bits - 1))
    return _clamp(round(_clamp(sample) * levels) / levels)


def _sample_wave(wave: str, phase: float, duty: float = 0.5) -> float:
    """依相位 [0, 1) 回傳單點波形振幅 [-1, 1]。"""
    p = phase % 1.0
    if wave == "sine":
        return math.sin(math.tau * p)
    if wave == "square":
        return 1.0 if p < duty else -1.0
    if wave == "triangle":
        return (4.0 * p - 1.0) if p < 0.5 else (3.0 - 4.0 * p)
    if wave == "saw":
        return 2.0 * p - 1.0
    return 0.0


def _envelope(
    t: float,
    duration: float,
    attack: float = 0.004,
    decay_curve: float = 1.8,
    release: float = 0.008,
) -> float:
    """產生平滑起音、指數感衰減與防爆音尾端的振幅包絡。"""
    if duration <= 0.0:
        return 0.0
    if attack > 0.0 and t < attack:
        env = t / attack
    else:
        remain_dur = max(1e-6, duration - attack)
        progress = _clamp((t - attack) / remain_dur, 0.0, 1.0)
        env = (1.0 - progress) ** decay_curve

    if release > 0.0 and t > duration - release:
        tail = max(0.0, (duration - t) / release)
        env *= tail
    return _clamp(env, 0.0, 1.0)


def _mix(*tracks: list[float]) -> list[float]:
    """將多條取樣軌相加並鉗制至 [-1, 1]。"""
    if not tracks:
        return []
    length = max(len(track) for track in tracks)
    out: list[float] = []
    for i in range(length):
        total = 0.0
        for track in tracks:
            if i < len(track):
                total += track[i]
        out.append(_clamp(total))
    return out


def _concat(*tracks: list[float], gap_samples: int = 0) -> list[float]:
    """串接多條取樣軌，可插入空白間隔。"""
    out: list[float] = []
    gap = [0.0] * max(0, gap_samples)
    for idx, track in enumerate(tracks):
        if idx > 0 and gap:
            out.extend(gap)
        out.extend(track)
    return out


def _to_pcm_bytes(samples: list[float], sample_size: int, channels: int) -> bytes:
    """將 [-1, 1] 浮點取樣轉成符合目前 mixer 格式的位元組資料。"""
    ch = max(1, channels)

    if sample_size == -16:
        buf = array.array("h")
        for s in samples:
            v = int(_clamp(s) * 32767.0)
            for _ in range(ch):
                buf.append(v)
        return buf.tobytes()

    if sample_size == 16:
        buf_u16 = array.array("H")
        for s in samples:
            v = int((_clamp(s) * 32767.0) + 32768.0)
            v = max(0, min(65535, v))
            for _ in range(ch):
                buf_u16.append(v)
        return buf_u16.tobytes()

    if sample_size == -8:
        buf_i8 = array.array("b")
        for s in samples:
            v = int(_clamp(s) * 127.0)
            for _ in range(ch):
                buf_i8.append(v)
        return buf_i8.tobytes()

    buf_u8 = array.array("B")
    for s in samples:
        v = int((_clamp(s) * 127.0) + 128.0)
        v = max(0, min(255, v))
        for _ in range(ch):
            buf_u8.append(v)
    return buf_u8.tobytes()


class SoundManager:
    """預生成並快取 14 種 8-bit 復古音效，無音效裝置時自動靜音降級。"""

    def __init__(
        self,
        sample_rate: int = 22050,
        master_volume: float = 0.45,
        muted: bool = False,
    ) -> None:
        import sys

        self._is_web = sys.platform == "emscripten"
        if self._is_web:
            sample_rate = 44100
            master_volume = master_volume * 0.65
        self.sample_rate = max(8000, int(sample_rate))
        self._sample_size = -16
        self._channels = 1
        self.master_volume = _clamp(master_volume, 0.0, 1.0)
        self.muted = bool(muted)
        self.enabled = False
        self._lcg_state = 0x5A3C9E17
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._last_play_ms: dict[str, int] = {}

        self._init_mixer()
        if self.enabled:
            self._build_all_sounds()

    def _init_mixer(self) -> None:
        """初始化 pygame.mixer；若系統無可用音效卡或網頁音訊未解鎖則靜默降級。"""
        try:
            init_info = pygame.mixer.get_init()
            if init_info is None:
                if self._is_web:
                    try:
                        pygame.mixer.init(
                            frequency=self.sample_rate,
                            size=-16,
                            channels=1,
                            buffer=4096,
                        )
                    except Exception:
                        pygame.mixer.init()
                else:
                    pygame.mixer.init(
                        frequency=self.sample_rate,
                        size=-16,
                        channels=1,
                        buffer=512,
                    )
                init_info = pygame.mixer.get_init()

            if init_info is not None:
                actual_rate, actual_size, actual_channels = init_info
                self.sample_rate = int(actual_rate)
                self._sample_size = int(actual_size)
                self._channels = int(actual_channels)
                self.enabled = True
        except Exception:
            self.enabled = False

    def _next_noise(self) -> float:
        """確定性 LCG 雜訊產生器，避免額外匯入並維持每次音效一致。"""
        self._lcg_state = (self._lcg_state * 1664525 + 1013904223) & 0xFFFFFFFF
        return ((self._lcg_state >> 16) / 32767.5) - 1.0

    def _tone(
        self,
        freq_start: float,
        freq_end: float,
        duration: float,
        wave: str = "square",
        volume: float = 0.7,
        duty: float = 0.5,
        attack: float = 0.004,
        decay_curve: float = 1.8,
        vibrato_hz: float = 0.0,
        vibrato_depth: float = 0.0,
        quant_bits: int = 6,
    ) -> list[float]:
        """以累積相位合成滑音波形，防止掃頻時產生相位跳變。"""
        sr = self.sample_rate
        total_samples = max(1, int(duration * sr))
        phase = 0.0
        out: list[float] = []

        for i in range(total_samples):
            t = i / sr
            ratio = i / max(1, total_samples - 1)
            freq = freq_start + (freq_end - freq_start) * ratio
            if vibrato_hz > 0.0 and vibrato_depth > 0.0:
                freq += math.sin(math.tau * vibrato_hz * t) * vibrato_depth
            if freq < 1.0:
                freq = 1.0

            phase = (phase + freq / sr) % 1.0
            raw = _sample_wave(wave, phase, duty=duty)
            env = _envelope(t, duration, attack=attack, decay_curve=decay_curve)
            sample = _quantize(raw * env * volume, bits=quant_bits)
            out.append(sample)
        return out

    def _noise(
        self,
        duration: float,
        volume: float = 0.6,
        alpha_start: float = 0.85,
        alpha_end: float = 0.2,
        attack: float = 0.002,
        decay_curve: float = 2.0,
        quant_bits: int = 5,
    ) -> list[float]:
        """合成一階低通濾波的 8-bit 雜訊，用於槍口爆破、揮砍與石門音效。"""
        sr = self.sample_rate
        total_samples = max(1, int(duration * sr))
        lp = 0.0
        out: list[float] = []

        for i in range(total_samples):
            t = i / sr
            ratio = i / max(1, total_samples - 1)
            alpha = _clamp(alpha_start + (alpha_end - alpha_start) * ratio, 0.03, 1.0)
            raw = self._next_noise()
            lp += alpha * (raw - lp)
            env = _envelope(t, duration, attack=attack, decay_curve=decay_curve)
            out.append(_quantize(lp * env * volume, bits=quant_bits))
        return out

    def _make_shoot_pistol(self) -> list[float]:
        body = self._tone(680.0, 145.0, 0.095, wave="square", volume=0.62, duty=0.35, decay_curve=2.2)
        snap = self._noise(0.055, volume=0.45, alpha_start=0.92, alpha_end=0.35, decay_curve=2.8)
        return _mix(body, snap)

    def _make_shoot_rifle(self) -> list[float]:
        body = self._tone(790.0, 220.0, 0.068, wave="square", volume=0.52, duty=0.25, decay_curve=2.4)
        click = self._noise(0.038, volume=0.36, alpha_start=0.95, alpha_end=0.45, decay_curve=3.0)
        return _mix(body, click)

    def _make_shoot_shotgun(self) -> list[float]:
        boom = self._tone(195.0, 46.0, 0.23, wave="saw", volume=0.72, decay_curve=2.0)
        blast = self._noise(0.24, volume=0.75, alpha_start=0.9, alpha_end=0.14, decay_curve=1.7, quant_bits=4)
        punch = self._tone(120.0, 38.0, 0.16, wave="triangle", volume=0.6, decay_curve=1.9)
        return _mix(boom, blast, punch)

    def _make_reload_done(self) -> list[float]:
        part1 = self._tone(610.0, 560.0, 0.042, wave="square", volume=0.42, duty=0.5, decay_curve=2.5)
        part2 = self._tone(980.0, 1080.0, 0.068, wave="square", volume=0.5, duty=0.35, decay_curve=2.1)
        gap = int(self.sample_rate * 0.028)
        return _concat(part1, part2, gap_samples=gap)

    def _make_slash(self) -> list[float]:
        whoosh = self._noise(0.135, volume=0.65, alpha_start=0.25, alpha_end=0.85, attack=0.015, decay_curve=1.6)
        edge = self._tone(1220.0, 240.0, 0.125, wave="saw", volume=0.38, decay_curve=2.0)
        return _mix(whoosh, edge)

    def _make_parry_bullet(self) -> list[float]:
        ping1 = self._tone(1480.0, 1620.0, 0.135, wave="triangle", volume=0.62, decay_curve=2.4)
        ping2 = self._tone(2220.0, 2100.0, 0.11, wave="square", volume=0.36, duty=0.25, decay_curve=3.0)
        spark = self._noise(0.035, volume=0.35, alpha_start=0.95, alpha_end=0.6, decay_curve=2.8)
        return _mix(ping1, ping2, spark)

    def _make_vampire_heal(self) -> list[float]:
        notes = (440.0, 554.37, 659.25, 880.0)  # A4 - C#5 - E5 - A5
        parts = [
            self._tone(freq, freq * 1.02, 0.072, wave="triangle", volume=0.58, attack=0.005, decay_curve=1.6)
            for freq in notes
        ]
        shimmer = _concat(*parts, gap_samples=int(self.sample_rate * 0.008))
        overtone = self._tone(880.0, 1320.0, 0.24, wave="sine", volume=0.22, attack=0.02, decay_curve=2.0)
        return _mix(shimmer, overtone)

    def _make_dash(self) -> list[float]:
        air = self._noise(0.14, volume=0.58, alpha_start=0.72, alpha_end=0.18, attack=0.01, decay_curve=1.8)
        thump = self._tone(320.0, 105.0, 0.11, wave="triangle", volume=0.35, decay_curve=2.2)
        return _mix(air, thump)

    def _make_hit_enemy(self) -> list[float]:
        thud = self._tone(300.0, 96.0, 0.068, wave="square", volume=0.5, duty=0.4, decay_curve=2.4)
        crunch = self._noise(0.045, volume=0.38, alpha_start=0.8, alpha_end=0.3, decay_curve=2.6)
        return _mix(thud, crunch)

    def _make_hit_player(self) -> list[float]:
        buzz = self._tone(205.0, 62.0, 0.17, wave="saw", volume=0.68, decay_curve=1.6, vibrato_hz=28.0, vibrato_depth=16.0)
        grit = self._noise(0.11, volume=0.48, alpha_start=0.65, alpha_end=0.15, decay_curve=2.0)
        return _mix(buzz, grit)

    def _make_chest_open(self) -> list[float]:
        notes = (659.25, 783.99, 987.77, 1318.51)  # E5 - G5 - B5 - E6
        parts = [
            self._tone(freq, freq, 0.075, wave="square", volume=0.42, duty=0.35, decay_curve=1.7)
            for freq in notes
        ]
        parts[-1] = self._tone(1318.51, 1318.51, 0.16, wave="triangle", volume=0.6, decay_curve=1.5)
        return _concat(*parts, gap_samples=int(self.sample_rate * 0.01))

    def _make_door_unlock(self) -> list[float]:
        scrape = self._noise(0.13, volume=0.46, alpha_start=0.22, alpha_end=0.12, decay_curve=1.5)
        latch = self._tone(340.0, 560.0, 0.11, wave="square", volume=0.42, duty=0.45, decay_curve=2.0)
        return _concat(scrape, latch, gap_samples=int(self.sample_rate * 0.015))

    def _make_boss_roar(self) -> list[float]:
        growl_low = self._tone(
            135.0,
            52.0,
            0.58,
            wave="saw",
            volume=0.64,
            attack=0.03,
            decay_curve=1.25,
            vibrato_hz=18.0,
            vibrato_depth=14.0,
            quant_bits=5,
        )
        growl_sub = self._tone(84.0, 36.0, 0.56, wave="square", volume=0.4, duty=0.5, attack=0.04, decay_curve=1.3)
        breath = self._noise(0.55, volume=0.46, alpha_start=0.32, alpha_end=0.09, attack=0.04, decay_curve=1.35)
        return _mix(growl_low, growl_sub, breath)

    def _make_level_clear(self) -> list[float]:
        melody = (
            (523.25, 0.09),   # C5
            (659.25, 0.09),   # E5
            (783.99, 0.09),   # G5
            (1046.50, 0.28),  # C6
        )
        parts: list[list[float]] = []
        for idx, (freq, dur) in enumerate(melody):
            wave = "square" if idx < 3 else "triangle"
            vol = 0.45 if idx < 3 else 0.62
            parts.append(self._tone(freq, freq, dur, wave=wave, volume=vol, duty=0.35, decay_curve=1.45))
        return _concat(*parts, gap_samples=int(self.sample_rate * 0.018))

    def _make_wine_clink(self) -> list[float]:
        # 高頻水晶酒杯清響 + 微短潑濺尾音
        ping1 = self._tone(1980.0, 1920.0, 0.14, wave="sine", volume=0.52, attack=0.002, decay_curve=2.8, quant_bits=7)
        ping2 = self._tone(2970.0, 2890.0, 0.10, wave="triangle", volume=0.34, attack=0.002, decay_curve=3.2, quant_bits=6)
        sip = self._noise(0.055, volume=0.22, alpha_start=0.65, alpha_end=0.22, attack=0.005, decay_curve=2.4)
        return _mix(ping1, ping2, sip)

    def _make_wine_splash(self) -> list[float]:
        bubble = self._tone(360.0, 740.0, 0.13, wave="sine", volume=0.45, attack=0.004, decay_curve=2.0, vibrato_hz=22.0, vibrato_depth=45.0)
        splash = self._noise(0.18, volume=0.52, alpha_start=0.82, alpha_end=0.18, attack=0.004, decay_curve=1.7)
        return _mix(bubble, splash)

    def _make_guqin_pluck(self) -> list[float]:
        # 五聲音階古琴泛音撥弦（D4 + A4 泛音）
        body = self._tone(293.66, 290.0, 0.30, wave="triangle", volume=0.52, attack=0.006, decay_curve=2.1, vibrato_hz=5.5, vibrato_depth=4.0, quant_bits=7)
        harmonic = self._tone(587.33, 585.0, 0.24, wave="sine", volume=0.30, attack=0.004, decay_curve=2.5, quant_bits=7)
        pluck = self._noise(0.025, volume=0.22, alpha_start=0.55, alpha_end=0.2, attack=0.001, decay_curve=3.2)
        return _mix(body, harmonic, pluck)

    def _make_door_creak(self) -> list[float]:
        # 極簡短促低頻木門縫聲（棍母彩蛋音效）
        creak = self._tone(132.0, 96.0, 0.22, wave="sawtooth", volume=0.28, attack=0.018, decay_curve=1.8, vibrato_hz=19.0, vibrato_depth=14.0, quant_bits=6)
        scrape = self._noise(0.18, volume=0.16, alpha_start=0.25, alpha_end=0.08, attack=0.015, decay_curve=2.0)
        return _mix(creak, scrape)

    def _build_all_sounds(self) -> None:
        """預先合成並快取所有音效物件。"""
        builders: dict[str, Callable[[], list[float]]] = {
            "shoot_pistol": self._make_shoot_pistol,
            "shoot_rifle": self._make_shoot_rifle,
            "shoot_shotgun": self._make_shoot_shotgun,
            "reload_done": self._make_reload_done,
            "slash": self._make_slash,
            "parry_bullet": self._make_parry_bullet,
            "vampire_heal": self._make_vampire_heal,
            "dash": self._make_dash,
            "hit_enemy": self._make_hit_enemy,
            "hit_player": self._make_hit_player,
            "chest_open": self._make_chest_open,
            "door_unlock": self._make_door_unlock,
            "boss_roar": self._make_boss_roar,
            "level_clear": self._make_level_clear,
            "wine_clink": self._make_wine_clink,
            "wine_splash": self._make_wine_splash,
            "guqin_pluck": self._make_guqin_pluck,
            "door_creak": self._make_door_creak,
        }

        for name, builder in builders.items():
            try:
                samples = builder()
                pcm_bytes = _to_pcm_bytes(samples, self._sample_size, self._channels)
                snd = pygame.mixer.Sound(buffer=pcm_bytes)
                snd.set_volume(self.master_volume)
                self._sounds[name] = snd
            except Exception:
                continue

    def has_sound(self, name: str) -> bool:
        """查詢指定音效是否已快取就緒。"""
        return name in self._sounds

    def play(self, name: str, volume: float = 1.0) -> bool:
        """播放已快取音效；靜音、無音效卡或名稱不存在時安全略過。"""
        if not self.enabled or self.muted:
            return False
        sound = self._sounds.get(name)
        if sound is None:
            return False
        if self._is_web:
            try:
                now_ms = pygame.time.get_ticks()
                if now_ms - self._last_play_ms.get(name, -1000) < 35:
                    return False
                self._last_play_ms[name] = now_ms
            except Exception:
                pass
        try:
            channel = sound.play()
            if channel is not None and volume != 1.0:
                channel.set_volume(_clamp(volume, 0.0, 1.0))
            return True
        except Exception:
            return False

    def set_muted(self, muted: bool) -> None:
        """直接設定靜音狀態。"""
        self.muted = bool(muted)

    def toggle_mute(self) -> bool:
        """切換靜音開關，並回傳切換後的靜音狀態（True = 已靜音）。"""
        self.muted = not self.muted
        return self.muted

    def set_volume(self, volume: float) -> None:
        """調整全域主音量 [0.0, 1.0]。"""
        self.master_volume = _clamp(volume, 0.0, 1.0)
        for snd in self._sounds.values():
            try:
                snd.set_volume(self.master_volume)
            except Exception:
                continue

    def stop_all(self) -> None:
        """停止所有正在播放中的音效。"""
        if not self.enabled:
            return
        try:
            pygame.mixer.stop()
        except Exception:
            pass


if __name__ == "__main__":
    manager = SoundManager()
    print(
        f"audio.py self-check: enabled={manager.enabled}, "
        f"cached={len(manager._sounds)}/{len(SOUND_NAMES)}, "
        f"rate={manager.sample_rate}"
    )
    missing = [n for n in SOUND_NAMES if not manager.has_sound(n)]
    if manager.enabled and missing:
        print("Missing sounds:", missing)
    else:
        print("All sound keys checked.")