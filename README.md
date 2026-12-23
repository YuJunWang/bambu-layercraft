<p align="center">
  <img src="./assets/logo.svg" width="72" alt="LayerCraft logo" />
</p>

<h1 align="center">LayerCraft</h1>

<p align="center"><strong>Bambu Studio & Code-CAD 3D 列印雙 MCP 外掛 — 把試錯留在程式碼，不留在熱床上。</strong></p>

<p align="center">
  <a href="https://github.com/YuJunWang/bambu-layercraft/actions/workflows/ci.yml"><img src="https://github.com/YuJunWang/bambu-layercraft/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/version-0.3.0-00AE42" alt="Version 0.3.0" />
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="./README.md">繁體中文</a> · <a href="./README.en.md">English</a>
</p>

![Code-to-CAD 閉合成品、4 件爆炸圖與免支撐熱床擺盤](./assets/spiral_sphere_preview.png)

<p align="center"><em>純程式碼生成的 4 件式螺旋球：閉合成品、爆炸結構與 100% 免支撐擺盤。</em></p>

---

## 為什麼做 LayerCraft？

寫 Code-CAD 或跑自動化 3D 列印，最常浪費耗材的都是這幾件小事：

- Fuzzy Skin 不小心開到全域，把螺牙跟卡扣的 `0.30 mm` 間隙吃光。
- 薄壁氣刃或細卡爪在切片時被靜悄悄丟掉，印完才發現。
- 換了一卷新線材或改了新質感，沒先印試片就硬上 10 小時大盤。

**LayerCraft** 採用**雙 MCP 協作架構**，把我們自己打造的確定性稽核／試片／塗繪 MCP（`layercraft-core`）跟 [unofficial-bambu-mcp](https://github.com/danielefinocchiaro/unofficial-bambu-mcp) 並排串接，再加上一套 6 階段列印 SOP。送印前，AI 會停在你面前等你點頭才動手。

---

## 雙 MCP 架構

| MCP Server | 角色與內容 |
| :--- | :--- |
| **`layercraft-core`**（本專案原創，6 工具） | `layercraft_list_printers`、`layercraft_audit_stl`、`layercraft_audit_3mf`、`layercraft_audit_gcode`、`layercraft_generate_test_coupon`、`layercraft_paint_fuzzy_zone` |
| **`layercraft-studio`**（上游依賴） | Powered by [unofficial-bambu-mcp](https://github.com/danielefinocchiaro/unofficial-bambu-mcp) (MIT) — 負責 Bambu Studio `.3mf` 編輯、切片、校正塔、Preset 與印表機／AMS 同步 |

---

## 3 道閘門 ＋ 未確認條件快速試片

切片前後都靠腳本算清楚，不靠 AI 用猜的。

| 閘門 | 工具 / 腳本 | 擋掉什麼問題 |
| :--- | :--- | :--- |
| **幾何** | `layercraft_audit_stl` / [audit_stl.py](./skills/layercraft/scripts/audit_stl.py) | 破面非流形、多餘散件、高窄件底面積過小、沒貼 `Z = 0`、爆床 |
| **專案** | `layercraft_audit_3mf` / [audit_3mf.py](./skills/layercraft/scripts/audit_3mf.py) | 排除 `modifier_part` 還原真實尺寸、統計 `paint_fuzzy_skin` 面數、攔截 PLA/PETG 混盤 |
| **刀路** | `layercraft_audit_gcode` / [audit_gcode.py](./skills/layercraft/scripts/audit_gcode.py) | 溫度峰值、關鍵 Z 層漏印、底面橋接角度、局部 Fuzzy Skin 層段 |
| **試片** | `layercraft_generate_test_coupon` / [generate_test_coupon.py](./skills/layercraft/scripts/generate_test_coupon.py) | 一鍵產出 100% 水密的 **`clearance` 公差卡**、**`texture` 4 格質感凹深片**、**`wall-overhang` 薄壁懸垂橋接試片** |

遇到新耗材、未測凹深／質感、薄壁懸垂或長單（`> 4–6 小時`）時，AI 會依 [test_coupons.md](./skills/layercraft/references/test_coupons.md) 主動詢問要不要先在 **Plate 2** 加印一個 `15–25 分鐘` 的驗證小單元；純線材校正（流量／PA／VFA）則直接交給上游 `make_flow_test` / `make_pa_tower` / `make_vfa_test`。

![切片前先透過程式碼驗證 0.30 mm 螺牙間隙、內部空腔與 XY 彈性卡扣](./assets/spiral_sphere_cutaway.png)

<p align="center"><em>進切片前先用剖面驗證 0.30 mm 螺牙間隙、內腔與 XY 彈性卡扣，印出來才不用賭手感。</em></p>

配套手冊（[SKILL.md](./skills/layercraft/SKILL.md) 按階段自動載入）：
- [printers.json](./skills/layercraft/profiles/printers.json) — 預設 `h2d`（含物理中心與雙噴嘴共享區），可切換 `h2s` / `h2c` / `p1s` / `x1c` / `a1` / `a1_mini`
- [dfam_and_tolerances.md](./skills/layercraft/references/dfam_and_tolerances.md) — `44°` 自承螺牙、雙階陰刻、`datum cubes`、高窄件冷卻
- [slicing_and_3mf_audit.md](./skills/layercraft/references/slicing_and_3mf_audit.md) — 手術級三角面絨毛、單色多質感 `modifier_part` 配方、MCP 避坑 SOP

---

## 快速開始

先備好 [uv](https://docs.astral.sh/uv/)（需有 `uv` / `uvx`）、[Bambu Studio](https://bambulab.com/en/download/studio) 與 Python 3.10+：

### Antigravity 外掛（完整雙 MCP ＋ Skill）

1. **Clone 到 plugins 目錄**
   - Windows PowerShell：
     ```powershell
     git clone https://github.com/YuJunWang/bambu-layercraft.git "$env:USERPROFILE\.gemini\config\plugins\layercraft"
     ```
   - macOS / Linux：
     ```bash
     git clone https://github.com/YuJunWang/bambu-layercraft.git ~/.gemini/config/plugins/layercraft
     ```
2. **重整 Antigravity，開新對話測試**
   輸入：`「同步 Bambu Studio 本機設定與目前印表機 / AMS 料槽狀態」`。

> **省 Context 提示**：平時不列印時，在 **Customizations / Plugins** 把 `LayerCraft` 關掉即可即時卸載兩個 MCP（省下 96 個工具的 token）。

### 單獨使用 `layercraft-core` MCP（Claude Code / Cursor 等）

```bash
uvx --from git+https://github.com/YuJunWang/bambu-layercraft.git layercraft-mcp
```

<details>
<summary><strong>獨立 CLI 指令（不開 AI 也能跑）</strong></summary>

Windows 用 `python`，macOS / Linux 請改用 `python3`：

```powershell
python skills/layercraft/scripts/audit_stl.py --printer h2d --expect-single-body path/to/part.stl
python skills/layercraft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
python skills/layercraft/scripts/audit_gcode.py --check-z 9.0,21.6 path/to/plate-sliced.3mf
python skills/layercraft/scripts/generate_test_coupon.py --mode clearance --out clearance.stl --manifest clearance.json
```

</details>

---

<sub>非官方社群專案，與 Bambu Lab 無隸屬關係；底層切片引擎依賴 <a href="https://github.com/danielefinocchiaro/unofficial-bambu-mcp">unofficial-bambu-mcp</a> (MIT)。本倉庫不含任何機密或原廠 profile，採用 <a href="./LICENSE">MIT License</a>。</sub>
