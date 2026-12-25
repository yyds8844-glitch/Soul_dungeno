"""Soul Dungeon 局外存檔與個人記錄模組（純標準庫，支援 PyInstaller 單檔執行）"""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

MAX_RECENT_RUNS = 5

DEFAULT_STATS: dict[str, Any] = {
    "total_runs": 0,          # 總遊玩局數
    "total_clears": 0,        # 3 層通關次數
    "fastest_clear_sec": None,  # 最快 3 層通關秒數（None 表示尚未通關）
    "total_kills": 0,         # 累計擊殺小怪數
    "total_boss_kills": 0,    # 累計擊殺 Boss 數
    "total_coins_earned": 0,  # 累計獲得金幣總量
    "total_playtime_sec": 0.0,  # 累計遊玩秒數
}

DEFAULT_SAVE: dict[str, Any] = {
    "best_floor": 0,
    "coins": 0,
    "unlocked_chars": ["knight"],
    "unlocked_weapons": [],   # 記錄曾拾取的 Boss 專屬武器 ID
    "muted": False,
    "stats": dict(DEFAULT_STATS),
    "recent_runs": [],        # 最近 5 局戰績（最新在前）
}


def get_save_path(filename: str = "save.json") -> Path:
    """打包成 .exe 後存於執行檔同層；開發時存於專案根目錄。"""
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parent.parent
    return base_dir / filename


def format_duration(seconds: float | int | None) -> str:
    """將秒數轉為 MM:SS 字串。"""
    if seconds is None or isinstance(seconds, bool) or seconds < 0:
        return "--:--"
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return default
    return value


def _safe_float(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return default
    return float(value)


class SaveManager:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else get_save_path()
        self.data: dict[str, Any] = {}
        self.load()

    def _sanitize_stats(self, raw_stats: Any) -> dict[str, Any]:
        if not isinstance(raw_stats, dict):
            raw_stats = {}
        fastest = raw_stats.get("fastest_clear_sec")
        if isinstance(fastest, bool) or not isinstance(fastest, (int, float)) or fastest <= 0:
            clean_fastest = None
        else:
            clean_fastest = round(float(fastest), 1)

        return {
            "total_runs": _safe_int(raw_stats.get("total_runs"), 0),
            "total_clears": _safe_int(raw_stats.get("total_clears"), 0),
            "fastest_clear_sec": clean_fastest,
            "total_kills": _safe_int(raw_stats.get("total_kills"), 0),
            "total_boss_kills": _safe_int(raw_stats.get("total_boss_kills"), 0),
            "total_coins_earned": _safe_int(raw_stats.get("total_coins_earned"), 0),
            "total_playtime_sec": round(_safe_float(raw_stats.get("total_playtime_sec"), 0.0), 1),
        }

    def _sanitize_recent_runs(self, raw_runs: Any) -> list[dict[str, Any]]:
        if not isinstance(raw_runs, list):
            return []
        cleaned: list[dict[str, Any]] = []
        for entry in raw_runs[:MAX_RECENT_RUNS]:
            if not isinstance(entry, dict):
                continue
            cleaned.append({
                "date": str(entry.get("date", ""))[:16],
                "char_id": str(entry.get("char_id", "knight")) or "knight",
                "floor": _safe_int(entry.get("floor"), 1),
                "duration_sec": round(_safe_float(entry.get("duration_sec"), 0.0), 1),
                "kills": _safe_int(entry.get("kills"), 0),
                "boss_kills": _safe_int(entry.get("boss_kills"), 0),
                "coins": _safe_int(entry.get("coins"), 0),
                "result": str(entry.get("result", "DEFEAT"))[:12],
            })
        return cleaned

    def _sanitize(self, raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raw = {}

        chars = raw.get("unlocked_chars", ["knight"])
        if not isinstance(chars, list):
            chars = ["knight"]
        clean_chars = [c for c in chars if isinstance(c, str) and c]
        if "knight" not in clean_chars:
            clean_chars.insert(0, "knight")
        clean_chars = list(dict.fromkeys(clean_chars))

        weapons = raw.get("unlocked_weapons", [])
        if not isinstance(weapons, list):
            weapons = []
        clean_weapons = list(dict.fromkeys(w for w in weapons if isinstance(w, str) and w))

        return {
            "best_floor": _safe_int(raw.get("best_floor"), 0),
            "coins": _safe_int(raw.get("coins"), 0),
            "unlocked_chars": clean_chars,
            "unlocked_weapons": clean_weapons,
            "muted": bool(raw.get("muted", False)),
            "stats": self._sanitize_stats(raw.get("stats")),
            "recent_runs": self._sanitize_recent_runs(raw.get("recent_runs")),
        }

    def load(self) -> dict[str, Any]:
        if sys.platform == "emscripten":
            try:
                import platform

                raw_str = platform.window.localStorage.getItem("soul_dungeon_save_v1")
                if raw_str:
                    self.data = self._sanitize(json.loads(raw_str))
                    return self.data
            except Exception:
                pass
            self.data = self._sanitize({})
            return self.data

        if not self.path.exists():
            self.data = self._sanitize({})
            return self.data
        try:
            with self.path.open("r", encoding="utf-8") as f:
                raw = json.load(f)
            self.data = self._sanitize(raw)
        except (OSError, json.JSONDecodeError, ValueError):
            self.data = self._sanitize({})
            self.save()
        return self.data

    def save(self) -> bool:
        """原子寫入，避免寫一半當機導致存檔損毀。"""
        if sys.platform == "emscripten":
            try:
                import platform

                payload = json.dumps(self.data, ensure_ascii=False)
                platform.window.localStorage.setItem("soul_dungeon_save_v1", payload)
                return True
            except Exception:
                return False

        tmp_path: str | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(self.path.parent),
                suffix=".tmp",
                delete=False,
            ) as tmp:
                json.dump(self.data, tmp, ensure_ascii=False, indent=2)
                tmp_path = tmp.name
            os.replace(tmp_path, self.path)
            return True
        except OSError:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            return False

    # === 常用讀取屬性 ===
    @property
    def best_floor(self) -> int:
        return self.data["best_floor"]

    @property
    def coins(self) -> int:
        return self.data["coins"]

    @property
    def muted(self) -> bool:
        return self.data["muted"]

    @property
    def unlocked_chars(self) -> list[str]:
        return list(self.data["unlocked_chars"])

    @property
    def unlocked_weapons(self) -> list[str]:
        return list(self.data["unlocked_weapons"])

    @property
    def stats(self) -> dict[str, Any]:
        return self.data["stats"]

    @property
    def recent_runs(self) -> list[dict[str, Any]]:
        return list(self.data["recent_runs"])

    # === 即時進度寫入 ===
    def update_best_floor(self, floor: int) -> bool:
        """過層或打贏 Boss 時即可呼叫，回傳是否刷新最高層紀錄。"""
        if floor > self.data["best_floor"]:
            self.data["best_floor"] = int(floor)
            self.save()
            return True
        return False

    def record_3f_clear(self, duration_sec: float) -> bool:
        """擊敗第 3 層 Boss 時立即紀錄最快通關時間（即使玩家續玩無盡也準確）。"""
        st = self.data["stats"]
        st["total_clears"] += 1
        new_fastest = False
        if duration_sec > 0:
            prev = st["fastest_clear_sec"]
            if prev is None or duration_sec < prev:
                st["fastest_clear_sec"] = round(float(duration_sec), 1)
                new_fastest = True
        self.save()
        return new_fastest

    def record_run(
        self,
        *,
        floor: int,
        duration_sec: float = 0.0,
        kills: int = 0,
        boss_kills: int = 0,
        coins_earned: int = 0,
        cleared: bool = False,
        result: str | None = None,
        char_id: str = "knight",
        already_recorded_clear: bool = False,
    ) -> dict[str, bool]:
        """
        結算（通關或陣亡）時呼叫，一次寫入局外金幣、個人統計與最近 5 局戰績。
        回傳 {'new_best_floor': bool, 'new_fastest_clear': bool} 供結算頁顯示 NEW RECORD。
        """
        new_best = floor > self.data["best_floor"]
        if new_best:
            self.data["best_floor"] = int(floor)

        earned = max(0, int(coins_earned))
        self.data["coins"] += earned

        st = self.data["stats"]
        st["total_runs"] += 1
        st["total_kills"] += max(0, int(kills))
        st["total_boss_kills"] += max(0, int(boss_kills))
        st["total_coins_earned"] += earned
        st["total_playtime_sec"] = round(st["total_playtime_sec"] + max(0.0, float(duration_sec)), 1)

        new_fastest = False
        if cleared and not already_recorded_clear:
            st["total_clears"] += 1
            if duration_sec > 0:
                prev = st["fastest_clear_sec"]
                if prev is None or duration_sec < prev:
                    st["fastest_clear_sec"] = round(float(duration_sec), 1)
                    new_fastest = True

        run_result = result or ("CLEAR" if cleared else "DEFEAT")
        entry = {
            "date": datetime.now().strftime("%m-%d %H:%M"),
            "char_id": char_id or "knight",
            "floor": max(1, int(floor)),
            "duration_sec": round(max(0.0, float(duration_sec)), 1),
            "kills": max(0, int(kills)),
            "boss_kills": max(0, int(boss_kills)),
            "coins": earned,
            "result": run_result,
        }
        self.data["recent_runs"].insert(0, entry)
        self.data["recent_runs"] = self.data["recent_runs"][:MAX_RECENT_RUNS]

        self.save()
        return {"new_best_floor": new_best, "new_fastest_clear": new_fastest}

    def add_coins(self, amount: int) -> None:
        if amount > 0:
            self.data["coins"] += int(amount)
            self.data["stats"]["total_coins_earned"] += int(amount)
            self.save()

    def spend_coins(self, amount: int) -> bool:
        if amount < 0 or self.data["coins"] < amount:
            return False
        self.data["coins"] -= int(amount)
        self.save()
        return True

    def is_char_unlocked(self, char_id: str) -> bool:
        return char_id in self.data["unlocked_chars"]

    def unlock_char(self, char_id: str, cost: int = 0) -> bool:
        if not char_id or char_id in self.data["unlocked_chars"]:
            return False
        if self.data["coins"] < cost:
            return False
        self.data["coins"] -= int(cost)
        self.data["unlocked_chars"].append(char_id)
        self.save()
        return True

    def unlock_weapon(self, weapon_id: str) -> bool:
        if not weapon_id or weapon_id in self.data["unlocked_weapons"]:
            return False
        self.data["unlocked_weapons"].append(weapon_id)
        self.save()
        return True

    def set_muted(self, muted: bool) -> None:
        self.data["muted"] = bool(muted)
        self.save()

    def get_records_lines(self) -> list[tuple[str, str]]:
        """回傳個人記錄頁直接可渲染的 (標籤, 數值) 清單，省去 game.py 排版邏輯。"""
        st = self.data["stats"]
        return [
            ("最高層數", f"第 {self.best_floor} 層" if self.best_floor > 0 else "尚無紀錄"),
            ("最快 3 層通關", format_duration(st["fastest_clear_sec"])),
            ("通關 / 總局數", f"{st['total_clears']} / {st['total_runs']}"),
            ("累計擊殺小怪", str(st["total_kills"])),
            ("累計擊殺 Boss", str(st["total_boss_kills"])),
            ("金幣餘額 / 累計", f"{self.coins} / {st['total_coins_earned']}"),
            ("已發現專屬武器", f"{len(self.unlocked_weapons)} 種"),
            ("累計遊玩時長", format_duration(st["total_playtime_sec"])),
        ]


if __name__ == "__main__":
    test_file = get_save_path("_test_save_tmp.json")
    try:
        sm = SaveManager(test_file)
        assert sm.best_floor == 0 and sm.stats["total_runs"] == 0
        assert sm.record_3f_clear(142.5) is True
        res = sm.record_run(
            floor=5,
            duration_sec=310.0,
            kills=42,
            boss_kills=4,
            coins_earned=65,
            cleared=True,
            result="ENDLESS",
            already_recorded_clear=True,
        )
        assert res["new_best_floor"] is True
        assert sm.stats["total_clears"] == 1
        assert sm.stats["fastest_clear_sec"] == 142.5
        assert sm.coins == 65 and len(sm.recent_runs) == 1
        assert sm.unlock_weapon("soul_reaper") is True
        sm.set_muted(True)

        # 重新讀取驗證持久化
        sm2 = SaveManager(test_file)
        assert sm2.best_floor == 5 and sm2.muted is True
        assert len(sm2.get_records_lines()) == 8

        # 超過 5 局只保留最新 5 筆
        for i in range(6):
            sm2.record_run(floor=i + 1, duration_sec=60.0, kills=5)
        assert len(sm2.recent_runs) == MAX_RECENT_RUNS

        # 損毀檔案自癒測試
        test_file.write_text("{broken json", encoding="utf-8")
        sm3 = SaveManager(test_file)
        assert sm3.best_floor == 0 and sm3.is_char_unlocked("knight")
        print("save.py self-test OK")
    finally:
        if test_file.exists():
            test_file.unlink()