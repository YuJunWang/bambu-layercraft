[繁體中文](./README.md) | [English](./README.en.md)

# Bambu Print Craft

把你用 Python 程式碼或 CAD 算出的 `.stl` / `.3mf` 模型，直接交給 Antigravity 檢查水密性、調整 Bambu Studio 細部切片參數，再安全送到印表機。

> **非官方社群專案**：本專案與 Bambu Lab、Bambu Studio 無任何隸屬或合作關係。Repo 內不分發任何 Bambu 原廠 profile 檔案。

---

## 快速安裝（3 步驟完成）

先確認電腦上已經裝好 [uv](https://docs.astral.sh/uv/)（需有 `uvx`）、[Bambu Studio](https://bambulab.com/en/download/studio) 與 Python 3.10 以上版本，接著照順序跑下面三步：

1. **下載外掛到 Antigravity 的 plugins 目錄**
   - Windows PowerShell：
     ```powershell
     git clone https://github.com/YuJunWang/bambu-print-craft.git "$env:USERPROFILE\.gemini\config\plugins\bambu-print-craft"
     ```
   - macOS / Linux：
     ```bash
     git clone https://github.com/YuJunWang/bambu-print-craft.git ~/.gemini/config/plugins/bambu-print-craft
     ```
2. **確認 `uvx` 路徑（僅 Windows 需要檢查）**
   如果 Antigravity 找不到 `uvx`，把本機的 `mcp_config.json` 裡的 `"uvx"` 暫時改成完整路徑（例如 `uvx.exe` 的所在位置），但記得不要把本機絕對路徑 commit 上去。
3. **重整 UI 並測試連線**
   開啟新的對話，直接對 AI 說：`「同步 Bambu Studio 本機設定與目前印表機 / AMS 料槽狀態」`。

---

## 怎麼控制 Context 大小？

這包外掛掛載的 `unofficial-bambu-mcp` 有 90 個工具，全開時確實會佔不少系統提示詞空間。

做法很簡單：
1. **平時寫一般程式、不印東西時**：進 Antigravity 的 **Customizations / Plugins** 頁面，把 `bambu-print-craft` 的開關關掉。即時生效，90 個工具馬上卸載，不佔任何 token。
2. **準備建模或送印時**：打開開關即可恢復完整功能。

---

## 這套系統裡面有什麼？

我把社群現成的 MCP 工具跟實印踩坑歸納出的幾何規則拆成三層：

1. **MCP 執行層（[mcp_config.json](./mcp_config.json)）**
   透過 `uvx unofficial-bambu-mcp` 啟動，負責讀寫 `.3mf`、設定高度範圍修改器、局部塗抹支撐／Fuzzy Skin、讀取 AMS 料槽，以及把專案同步給本機 Bambu Studio。
2. **6 階段製造 SOP（[SKILL.md](./skills/bambu-print-craft/SKILL.md)）**
   1. **同步盤點**：先讀 [printers.json](./skills/bambu-print-craft/profiles/printers.json)（預設 `h2d`，可切換 `h2s`、`h2c`、`p1s`、`x1c`、`a1`、`a1_mini`）與本機 AMS / Preset。
   2. **幾何閘門**：切片前強制過 [audit_stl.py](./skills/bambu-print-craft/scripts/audit_stl.py)，破面或沒貼地就直接退回建模端修好。
   3. **雙層調參**：尺寸公差（如 `0.30–0.35 mm` 螺牙間隙、XY 層紋受力方向）回 Python 重算；製程細節（`Z = 0–6 mm` 加密實牆、局部 Fuzzy Skin 遮罩）進 `.3mf` 調整。詳見 [dfam_and_tolerances.md](./skills/bambu-print-craft/references/dfam_and_tolerances.md) 與 [slicing_and_3mf_audit.md](./skills/bambu-print-craft/references/slicing_and_3mf_audit.md)。
   4. **檔案稽核與止損試印**：跑 [audit_3mf.py](./skills/bambu-print-craft/scripts/audit_3mf.py) 檢查混材與全域設定誤觸；長單先建議切段試印。
   5. **人類確認閘門**：列出機型、噴嘴、AMS 槽位與警告清單，等你點頭才准動手。沒有人確認，絕對不送印。
   6. **交接與回饋**：傳給 Bambu Studio 或機台，印完後的鬆緊手感再寫回參數檔。
3. **確定性檢查腳本（`scripts/`）**
   - `audit_stl.py`：檢查 `watertight`、`is_volume`、`Z = 0` 貼地、單位是否誤用公尺或英吋、是否超出熱床範圍。有裝 `trimesh` 會做完整流形檢查，沒裝也能用純 Python 讀基本尺寸。
   - `audit_3mf.py`：不需第三方套件，直接解包 `.3mf` 量測物件尺寸、辨識是否已切片、並抓出全域 `fuzzy_skin` 或 PLA／PETG 混盤風險。

---

## 本機指令用法（不開 AI 也能單獨跑）

Windows 用 `python`，macOS / Linux 請改用 `python3`：

1. **檢查 STL 網格與機台範圍**
   ```powershell
   python skills/bambu-print-craft/scripts/audit_stl.py --printer h2d path/to/part.stl
   ```
2. **解包檢查 `.3mf` 專案設定**
   ```powershell
   python skills/bambu-print-craft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
   ```
3. **跑內建單元測試**
   ```powershell
   python -m unittest discover -s tests -v
   ```

---

## 進階選配 MCP

如果你的工作流需要下面這兩類功能，可以另外加掛到個人全域設定，不影響這包外掛本身的運作：

1. **H2D RTSP 攝影機截圖或 LAN Developer Mode 直連開印**：搭配 [DMontgomery40/bambu-printer-mcp](https://github.com/DMontgomery40/bambu-printer-mcp)。
2. **離線查詢 HMS 錯誤碼與 Bambu Wiki 排除指南**：搭配唯讀的 [Sh0oya/bambu-lab-mcp](https://github.com/Sh0oya/bambu-lab-mcp)。

---

## 安全與隱私底線

1. 這份 Repo 裡**沒有任何機密**。
2. 切勿將印表機 IP、序號、LAN Access Code、雲端 Token，或從 Bambu Studio 匯出且夾帶個人序號的真實 `.gcode.3mf` 放進來 commit。
3. 個人測試檔與 `.env` 已被 [.gitignore](./.gitignore) 排除。

## 授權

採用 [MIT License](./LICENSE)。
