<p align="center">
  <img src="./assets/logo.svg" width="72" alt="Bambu Print Craft logo" />
</p>

<h1 align="center">Bambu Print Craft</h1>

<p align="center"><strong>把試錯留在程式碼，不留在熱床上。</strong></p>

<p align="center">
  <a href="https://github.com/YuJunWang/bambu-print-craft/actions/workflows/ci.yml"><img src="https://github.com/YuJunWang/bambu-print-craft/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <img src="https://img.shields.io/badge/version-0.2.0-00AE42" alt="Version 0.2.0" />
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="./README.md">繁體中文</a> · <a href="./README.en.md">English</a>
</p>

![Code-to-CAD 閉合成品、4 件爆炸圖與免支撐熱床擺盤](./assets/spiral_sphere_preview.png)

<p align="center"><em>純程式碼生成的 4 件式螺旋球：閉合成品、爆炸結構與 100% 免支撐擺盤。</em></p>

---

## 為什麼做這套外掛？

自己寫 Code-CAD 或跑自動化 3D 列印，最常浪費料材的都是這些小失誤：

- Fuzzy Skin 不小心開到全域，把螺牙跟卡扣的 `0.30 mm` 間隙吃光。
- 薄壁氣刃或細卡爪在切片時被靜悄悄丟掉，等印出來才發現。
- 每改一版模型，又得重跑一次高度範圍強化、局部紋理與 AMS 槽位檢查。

`bambu-print-craft` 把 [unofficial-bambu-mcp](https://github.com/danielefinocchiaro/unofficial-bambu-mcp) 接上 **6 階段列印 SOP** 與 **3 道 Python 檢查閘門**。AI 幫你同步機台、查破面、套用局部參數，最後停在你面前等你點頭才送印。

---

## 裝好後可以怎麼問 AI？

- 「幫我同步 Bambu Studio 本機預設跟目前 AMS 裡裝了哪些耗材。」
- 「檢查這顆 STL 能不能上 H2D、有沒有貼地，順便把底部 `0–6 mm` 改成 4 層牆。」
- 「外圈垂壁加細絨毛紋理，閃開 `45°` 導角跟螺牙，切完再確認 `Z = 21.6 mm` 有沒有真的擠出。」

---

## 3 道確定性閘門

切片前後都靠腳本算清楚，不靠 AI 用猜的。

| 閘門 | 腳本 | 擋掉什麼問題 |
| :--- | :--- | :--- |
| **幾何** | [audit_stl.py](./skills/bambu-print-craft/scripts/audit_stl.py) | 破面非流形、多餘散件、高窄件底面積過小、沒貼 `Z = 0`、爆床 |
| **專案** | [audit_3mf.py](./skills/bambu-print-craft/scripts/audit_3mf.py) | 排除 `modifier_part` 還原真實尺寸、統計 `paint_fuzzy_skin` 面數、攔截 PLA/PETG 混盤 |
| **刀路** | [audit_gcode.py](./skills/bambu-print-craft/scripts/audit_gcode.py) | 溫度峰值、關鍵 Z 層漏印、底面橋接角度、局部 Fuzzy Skin 層段 |

![切片前先透過程式碼驗證 0.30 mm 螺牙間隙、內部空腔與 XY 彈性卡扣](./assets/spiral_sphere_cutaway.png)

<p align="center"><em>進切片前先用剖面驗證 0.30 mm 螺牙間隙、內腔與 XY 彈性卡扣，印出來才不用賭手感。</em></p>

搭配的三份實戰手冊（[SKILL.md](./skills/bambu-print-craft/SKILL.md) 會按階段自動讀取）：

- **機台邊界** → [printers.json](./skills/bambu-print-craft/profiles/printers.json)（預設 `h2d`，內附中心點與雙噴嘴共享區，可切 `h2s` / `h2c` / `p1s` / `x1c` / `a1` / `a1_mini`）
- **公差與層紋力學** → [dfam_and_tolerances.md](./skills/bambu-print-craft/references/dfam_and_tolerances.md)（`44°` 自承螺牙、雙階陰刻、止損試印）
- **細緻切片配方** → [slicing_and_3mf_audit.md](./skills/bambu-print-craft/references/slicing_and_3mf_audit.md)（手術級三角面絨毛、單色多質感 `modifier_part`、MCP 避坑 SOP）

---

## 快速開始

先備好 [uv](https://docs.astral.sh/uv/)（需有 `uvx`）、[Bambu Studio](https://bambulab.com/en/download/studio) 與 Python 3.10+：

1. **Clone 到 Antigravity 的 plugins 目錄**
   - Windows PowerShell：
     ```powershell
     git clone https://github.com/YuJunWang/bambu-print-craft.git "$env:USERPROFILE\.gemini\config\plugins\bambu-print-craft"
     ```
   - macOS / Linux：
     ```bash
     git clone https://github.com/YuJunWang/bambu-print-craft.git ~/.gemini/config/plugins/bambu-print-craft
     ```
2. **重整 Antigravity，開新對話測試**
   直接輸入：`「同步 Bambu Studio 本機設定與目前印表機 / AMS 料槽狀態」`。

> **省 Context 小技巧**：平時不印東西時，到 **Customizations / Plugins** 把這個外掛關掉，90 個 MCP 工具會即時卸載、不佔 token。Windows 若找不到 `uvx`，把本機 `mcp_config.json` 的 `"uvx"` 改成 `uvx.exe` 完整路徑即可（勿 commit）。

<details>
<summary><strong>不開 AI，直接跑獨立 CLI 指令</strong></summary>

Windows 用 `python`，macOS / Linux 請改用 `python3`：

```powershell
python skills/bambu-print-craft/scripts/audit_stl.py --printer h2d --expect-single-body path/to/part.stl
python skills/bambu-print-craft/scripts/audit_3mf.py --printer h2d path/to/plate.3mf
python skills/bambu-print-craft/scripts/audit_gcode.py --check-z 9.0,21.6 path/to/plate-sliced.3mf
```

</details>

---

<sub>非官方社群外掛，與 Bambu Lab 無隸屬關係；本倉庫不含任何機密或原廠 profile。採用 <a href="./LICENSE">MIT License</a>。</sub>
