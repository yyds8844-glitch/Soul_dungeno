# Soul Dungeon

使用 Python + Pygame 製作的地牢射擊 Roguelike 遊戲（純程式像素精靈與 8-bit 合成音效，無外部圖片／音訊依賴；已內建精簡繁中向量字型 `assets/fonts/SoulDungeonTC-Regular.otf` / `SoulDungeonTC-Bold.otf`（方案 A：保留 480×270 像素畫面，文字以 16px / 20px / 36px 反鋸齒直接繪製於 1280×720 視窗）與五德彈幕像素精靈）。

## 遊玩方式

### 方式一：直接下載執行檔（Windows）
前往本 Repo 右側的 **Releases** 頁面下載 `SoulDungeon.exe`，雙擊即可執行。  
> 提示：存檔 `save.json` 會產生在 `SoulDungeon.exe` 同目錄（`src/save.py`），請勿放在需要系統管理員權限才能寫入的資料夾（例如 `Program Files`）。

### 方式二：從原始碼執行
```bash
pip install -r requirements.txt
python main.py
```

## 本地打包 Windows EXE
在 Windows 電腦直接雙擊執行 **`build_exe.bat`**，完成後會在 `dist/SoulDungeon.exe` 產生單檔執行檔。  
若需查看錯誤訊息，可手動把指令中的 `--windowed` 移除後再打包測試：
```bash
pyinstaller --noconfirm --clean --onefile --add-data "assets;assets" --name SoulDungeon main.py
```

## 自動打包並發布到 GitHub Releases
本專案已內建 `.github/workflows/build-exe.yml`：
- 推送至 `main` / `master` 或手動觸發 Actions，會在 **Actions** 頁面產生可下載的 `SoulDungeon-Windows` artifact。
- 推送版本標籤（例如 `git tag v5.0.0 && git push origin v5.0.0`），會自動建立／更新對應的 **GitHub Release** 並附上 `SoulDungeon.exe`。
