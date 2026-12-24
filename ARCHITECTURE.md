\# ARCHITECTURE.md — 模組架構與介面約定



\## 1. 檔案樹與單向相依

main.py                  # 進入點：初始化 pygame、啟動 Game 主迴圈

src/

├── config.py            # 全域常數、武器/敵人/Boss/天賦表、樓層縮放、彈幕與近戰數學

├── sprites.py           # 16x16 / 32x32 程式像素矩陣轉 pygame.Surface 與快取

├── audio.py             # 純標準庫(math/array)合成 8-bit 音效，無音效卡自動靜音降級

├── entities.py          # Player, Enemy, Boss, Bullet, SlashFX, Chest, Portal, Particle

├── dungeon.py           # Room, Floor, generate\_floor（4-5 連通房、鎖門、小地圖）

└── game.py              # Game 狀態機、輸入、碰撞、HUD、天賦/暫停/結算 UI



\- 相依方向（禁循環匯入）：`config` → `sprites` / `audio` → `entities` / `dungeon` → `game` → `main`。



\## 2. 畫面管線與座標系

\- 視窗尺寸：`1280x720`；虛擬畫布：`480x270`；`TILE\_SIZE = 16`；`FPS = 60`。

\- 所有遊戲畫面先繪至 `480x270` 離屏 `Surface`，每幀以 `pygame.transform.scale` 放大貼至視窗（保留硬邊像素）。

\- 滑鼠座標轉換：`vx = mx \* 480 / 1280`、`vy = my \* 270 / 720`，世界座標加上鏡頭偏移 `(cam\_x, cam\_y)`。

\- 房間尺寸：一般房 `21x13` 格（外圈 1 格牆），Boss 房 `25x15` 格；鏡頭跟隨玩家並鉗制於房間範圍內。



\## 3. 狀態機（`Game.state`）

\- `TITLE`：標題畫面（開始／操作提示／退出）

\- `PLAYING`：地牢探索與戰鬥

\- `PAUSED`：ESC 暫停遮罩（繼續／靜音／重開／回標題）

\- `PERK\_SELECT`：Boss 戰後 3 選 1 天賦卡（1/2/3 鍵或點擊）

\- `VICTORY\_CHOICE`：第 3 層 Boss 後二選一（直接通關結算／無盡模式）

\- `VICTORY\_SUMMARY` / `GAME\_OVER`：顯示層數、擊殺數、耗時，提供重開或回標題



\## 4. 各模組職責與介面約定

\- `src/config.py`：

&#x20; - 定義視窗／畫布常數、配色表、`WEAPONS`、`ENEMIES`、`BOSS\_CFG`、`PERKS`、`get\_floor\_scale(floor)`。

&#x20; - 純數學函式：`pattern\_aimed`、`pattern\_fan`、`pattern\_ring`、`pattern\_spiral` 回傳 `list\[(vx, vy)]`；`check\_melee\_arc(px, py, aim, tx, ty, r, half\_deg) -> bool`。

\- `src/sprites.py`：

&#x20; - `SpriteBank`：啟動時將字串像素矩陣（字元對應調色盤）轉為 `Surface` 並快取左右翻轉版本。

&#x20; - 介面：`get(name, flip=False) -> Surface`（涵蓋角色、3 小怪、Boss、石磚/牆/門、寶箱、傳送門、4 武器）。

\- `src/audio.py`：

&#x20; - `SoundManager`：用 `array('h')` + `math` 產生 16-bit PCM 轉 `pygame.mixer.Sound`，初始化與播放皆以 `try/except` 保護。

&#x20; - 介面：`play(name)`、`toggle\_mute() -> bool`。

\- `src/entities.py`：

&#x20; - 所有實體具浮點 `(x, y)`、`rect`、`update(dt, ...)`、`draw(surf, cam\_x, cam\_y)`。

&#x20; - `Player`：管理血/盾/脫戰回盾、衝刺無敵幀、4 武器彈匣與換彈、天賦加成；`try\_attack(...)` 回傳 `Bullet` 列表或 `SlashFX`。

&#x20; - `Enemy` / `Boss`：回傳發射的敵方 `Bullet` 列表；`Boss` 於 50% HP 切 P2 並繪製衝撞預警紅線。

&#x20; - `SlashFX`：存活 `0.12s`，依 `check\_melee\_arc` 判定打怪（觸發吸血鬼刀 50% 回 5 HP）與銷毀敵彈。

\- `src/dungeon.py`：

&#x20; - `Room`：記錄類型（`start/combat/chest/boss`）、瓦片網格、門方向與鎖定狀態、敵人列表、探索／清理旗標。

&#x20; - `Floor` / `generate\_floor(floor\_num)`：無死路串接 4～5 房（隨機右／上／下推進不重疊），處理過門切房與傳送門生成。

&#x20; - `draw\_minimap(surf, floor, x, y)`：繪製右上角小地圖。

\- `src/game.py`：

&#x20; - 統一管理實體列表、牆壁軸分離碰撞、子彈／劈彈判定、進房鎖門／清房開門、HUD（血/盾/武器/彈匣/換彈條/層數/Boss 血條）與狀態覆蓋層。



\## 5. PyInstaller 打包約定

\- 零檔案路徑讀取（不依賴 `\_\_file\_\_` 或工作目錄資產）；以 `sys.exit()` 正常結束。

\- 打包指令：`pyinstaller --onefile --windowed --name SoulDungeon main.py`。

