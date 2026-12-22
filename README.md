[繁體中文](./README.md) | [English](./README.en.md)

# Bambu Print Craft

把你用程式碼或 CAD 算出的 `.stl` / `.3mf` 模型，交給 Antigravity 檢查流形水密性、調整 Bambu Studio 細部切片參數，確認後再送印。

> **非官方社群外掛**：本專案與 Bambu Lab 無隸屬關係，不含任何機密與原廠 profile 檔案。

![Code-to-CAD 閉合成品、4 件爆炸圖與免支撐熱床擺盤](./assets/spiral_sphere_preview.png)

## 安裝與啟用

先裝好 [uv](https://docs.astral.sh/uv/)（需有 `uvx`）、[Bambu Studio](https://bambulab.com/en/download/studio) 與 Python 3.10+：

1. **Clone 到 Antigravity 的 plugins 目錄**
   - Windows PowerShell：
     ```powershell
     git clone https://github.com/YuJunWang/bambu-print-craft.git "$env:USERPROFILE\.gemini\config\plugins\bambu-print-craft"
     ```
   - macOS / Linux：
     ```bash
     git clone https://github.com/YuJunWang/bambu-print-craft.git ~/.gemini/config/plugins/bambu-print-craft
     ```
2. **開始使用**
   重整或重開 Antigravity，開新對話輸入：`「同步 Bambu Studio 本機設定與目前印表機 / AMS 料槽狀態」`。

> **提示**：平時不列印時可在 **Customizations / Plugins** 關閉本外掛，會即時卸載 90 個 MCP 工具以節省 Context。Windows 若找不到 `uvx`，將本機 `mcp_config.json` 內的 `"uvx"` 改成完整 `uvx.exe` 路徑即可（勿 commit）。

## 核心功能

1. **Bambu Studio MCP（[mcp_config.json](./mcp_config.json)）**
   透過 `uvx unofficial-bambu-mcp` 同步本機設定與 AMS 料槽，支援高度範圍強化、局部塗抹 Fuzzy Skin／支撐，並將專案交接給 Bambu Studio。
2. **6 階段列印 SOP（[SKILL.md](./skills/bambu-print-craft/SKILL.md)）**
   涵蓋機台同步（[printers.json](./skills/bambu-print-craft/profiles/printers.json) 預設 `h2d`，可切換 `h2s` / `h2c` / `p1s` / `x1c` / `a1` / `a1_mini`）、幾何與公差檢查（[dfam_and_tolerances.md](./skills/bambu-print-craft/references/dfam_and_tolerances.md)）、`.3mf` 局部調整規則（[slicing_and_3mf_audit.md](./skills/bambu-print-craft/references/slicing_and_3mf_audit.md)）及止損試印。送印前會強制停下等你確認，沒有點頭絕不動手。
3. **確定性檢查腳本（`scripts/`）**
   內建 `audit_stl.py`（水密性、獨立件數、熱床接觸面積、`Z = 0` 貼地、熱床範圍）、`audit_3mf.py`（排除 `modifier_part` 計算真實尺寸、統計 `paint_fuzzy_skin` 面數與攔截混盤），以及 `audit_gcode.py`（檢查關鍵 Z 層擠出、橋接角度與局部 Fuzzy Skin 層段）。

![切片前先透過程式碼驗證 0.30 mm 螺牙間隙、內部空腔與 XY 彈性卡扣](./assets/spiral_sphere_cutaway.png)

## 獨立指令用法

Windows 用 `python`，macOS / Linux 請改用 `python3`：

```powershell
python skills/bambu-print-craft/scripts/audit_stl.py --printer h2d path/to/part.stl
python skills/bambu-print-craft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
python skills/bambu-print-craft/scripts/audit_gcode.py --check-z 9.0,21.6 path/to/plate-sliced.3mf
```

## 授權

採用 [MIT License](./LICENSE)。
