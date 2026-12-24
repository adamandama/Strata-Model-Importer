<div align="center">

# Strata Universal Model Importer

### Strata 通用模型一键导入器

**Drop any fine-tuned, abliterated or community GGUF into Strata — one double-click, zero command line.**

把任何第三方微调 / 去限制（Abliterated）/ 社区量化 GGUF，一键接入 Strata 推理引擎。

[![Download][rel-shield]][rel-url]
[![Platform][platform-shield]][platform-url]
[![Python][python-shield]][python-url]
[![Dependencies][deps-shield]][deps-url]
[![License][license-shield]][license-url]
[![Zero CLI][cli-shield]][cli-url]

[English](#english) · [简体中文](#简体中文) · [Download][rel-url] · [Quick start](#-quick-start) · [Troubleshooting](#-troubleshooting)

</div>

```
   pick two folders  →  ⚡  →  pack · MTP · config · run-<model>.bat
   (no CLI, no JSON, nothing leaves your machine)
```

> ### 📌 Latest Status / 版本与实测速览
>
> - **Compatible Strata / 适配版本**：已全面兼容 **Strata v0.2.16 – v0.2.41+**（引擎 `0.1.93`）与旧版目录结构。
> - **Supported Models / 最新支持模型**：
>   - 🆕 **Mistral 5 NemoChonk-Nano-95B-A7B（GGUF 直读）**：支持社区 / Heretic 消融版 `MXFP4_MOE` 多分卷 GGUF + `mmproj` 视觉 + Tekken v15 分词器；本地缺少支持直读 GGUF 的引擎时，自动按显卡算力本地编译 `strata-nemochonk`。
>   - **Qwen4-35B-A3B**：强烈推荐 GGUF（如 Unsloth / SC117 `UD-Q4_K_XL`，支持 `mmproj` 视觉与完整 GPU+内存卸载），亦兼容 `.strata`。
>   - **Qwen3.8-Flash-Next 125B**：完整支持社区 GGUF（分卷 `--ple-gguf`）+ MTP / DFlash2 投机解码。
> - **GUI Highlights / 界面升级**：全新 4K 高分屏原生锐利深色侧边栏界面（模型导入 / 高级调优 / 运行日志），支持**中英双语实时切换**、全路径实时元数据校验，内置 **6 套官方模型卡推荐采样预设**（支持自由微调）。
> - **Verified Hardware / 实机测试参考**（RTX 5090 D 24 GB + 96 GB RAM，Windows 11）：
>   - `Qwen4-35B-A3B`（`UD-Q4_K_XL` GGUF，262K 上下文）：约 **170 tok/s**
>   - `Qwen3.8-Flash-Next 125B`（`IQ3_S` GGUF，262K 上下文）：约 **120 tok/s**
>   - `NemoChonk-Nano-95B-A7B-Heretic`（`MXFP4_MOE` 2 分卷 GGUF + `mmproj-BF16`，262K 上下文）：约 **82 tok/s**（本地编译 `strata-nemochonk 0.1.93` `sm_120a`，文本 + 视觉 + 思考链全通）

---

## English

### Why this exists

[Strata](https://github.com/Niko1221/Strata) is a great way to run big local models, but the moment you want a
*fine-tuned*, *abliterated*, *refusal-removed* or *differently quantized* GGUF you are suddenly editing JSON by hand:

| Doing it manually | With this importer |
| --- | --- |
| Run `tools/iq_pack.py`, wait, check for a valid `native_experts.txt` | ✔ auto |
| Hunt for `Strata-data`, or edit `%APPDATA%\Strata\settings.json` | ✔ auto-detected |
| Rename shards, wire `--pack` / `--native` / `--ple-gguf` / `--tokenizer` | ✔ rewritten for you |
| Hand-copy hardware flags from an existing `strata-*.json` | ✔ inherited verbatim |
| Decide whether MTP speculative decoding will even load | ✔ detected / compiled / degraded safely |
| Write a `run-*.bat`, remember the port, open the browser | ✔ generated launcher, `--open` included |

Everything stays **100 % local** — no upload, no account, no network call, no telemetry.

### Features

- 🖥️ **Modern Dark Sidebar GUI (`gui.py`)** — 3 dedicated views (**Model Import**, **Advanced Tuning**, **Run Logs**), native OS folder/file pickers, smooth mouse-wheel scrolling, rounded buttons & toggle switches, and a persistent bottom action bar.
- 🌐 **One-click Bilingual UI (中文 / English)** — switch between Simplified Chinese and English anytime from the top-left sidebar button without losing your selected paths or logs.
- 🔍 **Razor-sharp on 4K / High-DPI screens** — proper 64-bit Windows Per-Monitor DPI Awareness V2 (`-4`) + native dark titlebar (`DwmSetWindowAttribute`), so text and widgets render natively sharp at 100%–200%+ scaling.
- 🔎 **Live Auto-Inspection** — validates your Strata directory (`0.2.16+ terminal/` or legacy), reads GGUF metadata to distinguish **Qwen4-35B-A3B (GGUF)**, **Mistral 5 NemoChonk (Direct GGUF)**, **Flash-Next (GGUF)**, and **`.strata`**, detects shard counts & `mmproj` vision files, and auto-detects existing **DFlash2**, **MTP (`mtp/rt`)**, or raw `mtp*.gguf` draft files.
- 🧩 **Mistral 5 NemoChonk Direct GGUF (`nemochonk_gguf`)** — supports community / abliterated / Heretic `MXFP4_MOE` & K-quant NemoChonk GGUFs directly on Strata v0.2.41+ (auto-attaches `mmproj` vision, prepares Tekken v15 tokenizer, and automatically builds the GGUF-capable `strata-nemochonk` engine locally for your NVIDIA GPU SM arch if not already installed).
- 📦 **Isolated native packs** — every model gets its own `<data-dir>/packs/<tag>/` (`index.txt`, `native_experts.txt`, `dense.bin` and a `tokenizer/` dir, all written by Strata's own `tools/iq_pack.py`). The official pack is never touched.
- 🧩 **Shard-aware inspection** — understands `-00001-of-00002` splits, auto-attaches shard 2 as `--ple-gguf`, ignores `mmproj*.gguf`, `*refusal-direction*` and `controlvector` files.
- ⚡ **Adaptive speculative decoding (MTP / DFlash2)** — see the table below.
- 🧠 **Hardware presets inherited + Optional Tuning** — reuses the engine flags from an existing `strata-*.json` by default, or toggle **Advanced Tuning** on to override `fit_max_tokens`, `sampling`, and engine parameters.
- 🔁 **Idempotent** — re-running skips repacking unless you toggle **Force Rebuild Pack (`--repack`)** in the UI or CLI. Import as many models as you like; each gets its own pack, config and launcher (give concurrently running models different ports).
- 🛡️ **Ships clean** — no hardcoded personal paths anywhere; unzip and run.
- 🪟 **Windows-first** — `.bat` launchers; on Linux/macOS the CLI emits `run-<tag>.sh`.

> **⚠️ Recommendation for Qwen4-35B-A3B on Strata v0.2.28 (engine 0.1.74):**
> We strongly recommend using **GGUF builds** (such as [SC117/Qwen4-35B-A3B-abliterated-UD-GGUF][sc117-qwen4-pack] `UD-Q4_K_XL`) instead of Strata's three `.strata` builds (**Compact / Balanced / Ultra**) for now. On the current `strata-q4-lite` engine, the `.strata` builds may fail to cleanly offload experts to system RAM on Windows (causing VRAM exhaustion / WDDM shared GPU memory spill) and do not yet support image/vision input, whereas the GGUF path runs with full hybrid GPU + RAM offloading and working `mmproj` vision.
>
> **Measured reference (RTX 5090 D 24 GB + 96 GB RAM, 262K context):**
> - **Qwen4-35B-A3B `UD-Q4_K_XL` (GGUF):** ~**170 tok/s**
> - **Qwen3.8-Flash-Next 125B `IQ3_S` (GGUF):** ~**120 tok/s**
> - **NemoChonk-Nano-95B-A7B-Heretic `MXFP4_MOE` (GGUF + `mmproj-BF16`):** ~**82 tok/s**

#### MTP (draft layer) handling

| What you have | What happens |
| --- | --- |
| `Strata-data/mtp/rt` already exists | reused as-is, `--spec` kept |
| Only `mtp-q2_0.gguf` (next to the shards, in `<data-dir>/mtp/`, in a `strata/` subfolder, or picked manually) | compiled on the fly with `tools/mtp_rt.py` |
| Neither | MTP flags are stripped and the model launches **safely without** speculative decoding — no crash, no guessing |

### Requirements

| | |
| --- | --- |
| OS | Windows 10 / 11 (x64). CLI mode also runs on Linux & macOS |
| Python | 3.10+ (`python.org` installer is enough — Tkinter is included) |
| Strata | any install or source checkout containing `tools/iq_pack.py` + `tools/gguf_reader.py` (both ship with Strata; `tools/mtp_rt.py` is also used when a draft GGUF has to be compiled) |
| Model | one GGUF, or a folder of GGUF shards |
| Extra packages | **none** — standard library only |

### 🚀 Quick start (Step-by-step)

1. **Download & extract**: Grab the latest zip from [**Releases**][rel-url] (or `git clone`) and extract it anywhere (putting it next to your `Strata\` folder lets it auto-find Strata's `.venv`).
2. **Open the GUI**: Double-click **`START-IMPORTER.bat`** (or `双击启动图形界面导入器.bat`).
   - Need English? Click **`🌐 English`** at the top-left of the sidebar to switch the entire interface instantly.
3. **Step 1 — Select Paths** (in the **Model Import** tab):

| Field | What to pick | Live feedback |
| --- | --- | --- |
| **Strata Project Directory** | Your Strata folder containing `tools\` or `terminal\tools\` | Turns green (`✔ Valid Strata`) and shows the detected data dir |
| **Model Path** | Model folder, shard 1 (`...-00001-of-00002.gguf`), or `.strata` file | Reads GGUF metadata and shows exact model type, shard count & `mmproj` vision status |
| **MTP Draft File** *(optional)* | Leave blank in most cases | Auto-detects `Strata-data/dflash2`, `Strata-data/mtp/rt`, or sibling `mtp*.gguf` / `*MTP*.strata` |

4. **Step 2 — Runtime Options**:
   - **Adapter Mode**: Leave on **Auto Detect** (or manually select `Flash-Next (GGUF)`, `Qwen4-35B-A3B (GGUF · Rec.)`, or `Qwen4-35B-A3B (.strata)`).
   - **Custom Model Name**: Optional — leave blank to auto-generate a clean tag from the filename.
   - **Context Length & Port**: Pick `131072 (128K)` or `262144 (256K)` and set a unique port (default `8080`) if you run multiple models.
   - **Force Rebuild Pack (`--repack`)**: Off by default (reuses existing packs); toggle on only if you want to repack from scratch.
5. **Step 3 — Advanced Tuning *(optional)***:
   - Click **Advanced Tuning** in the left sidebar (or **Advanced Tuning →** at the bottom of the card).
   - Toggle **Enable Tuning Overrides** on if you want to customize `fit_max_tokens`, `sampling` (`temperature`, `top_p`, `top_k`, `min_p`, penalties), or engine flags (`vram-reserve`, `pcie-frac`, `spec-min-p`, `adapt-*`, `pool-workers`). Leave it off to inherit your existing Strata hardware config verbatim.
6. **Step 4 — Import & Launch**:
   - Click **`⚡ Import & Adapt Model`** in the bottom-right footer. The UI automatically switches to **Run Logs** so you can watch live color-coded progress.
   - When finished, click **`🚀 Launch Model`** (or accept the pop-up prompt) to start serving immediately. A permanent **`run-<model>.bat`** is saved in both your Strata folder and the importer folder for one-click launches later.

```
┌────────────────────────────────────────────────────────────┐
│ Strata Model Importer                                      │
│                                                            │
│ Strata directory  [ <your Strata folder>             ]     │
│ Model path        [ <model folder or shard 1 .gguf>  ]     │
│ MTP GGUF          [ <mtp-q2_0.gguf, optional>        ]     │
│ Model name        [ auto: abliterated-iq3_s          ]     │
│                                                            │
│ [ Import and prepare to run ]                              │
│                                                            │
│ log | shard 2 detected -> wired as --ple-gguf              │
│ log | mmproj / refusal-direction skipped                   │
│ log | MTP draft head compiled once, hardware flags kept    │
│ log | ready -> run-abliterated-iq3_s.bat                   │
└────────────────────────────────────────────────────────────┘
```

<sub>Drawn from the actual code path, not a screen capture: the fields are blank until you fill them in, your paths land
only in your own local Strata config, and nothing is ever uploaded.</sub>

### What gets created

```
Strata-data/
├── packs/<model-tag>/            # isolated native pack for YOUR model
│   ├── index.txt
│   ├── native_experts.txt
│   ├── dense.bin
│   └── tokenizer/                # written by tools/iq_pack.py
└── mtp/rt/                       # compiled draft layer (only if a draft GGUF existed)

Strata/
├── strata-<model-tag>.json       # engine config, hardware flags inherited
└── run-<model-tag>.bat           # double-click to run  →  http://localhost:8080

Strata-Model-Importer/
└── run-<model-tag>.bat           # identical copy, kept next to the tool
```

Nothing is deleted, nothing is overwritten except files that carry your model's own tag. A pack is treated as
already built once `native_experts.txt` and `tokenizer/vocab.json` both exist — pass `--repack` to rebuild anyway.

### ⚙️ How it works

```mermaid
flowchart LR
    A[Pick Strata dir<br>+ model GGUF] --> B[Inspect GGUF<br>arch, shards, tag]
    B --> C[Resolve data dir<br>settings.json → sibling → /data]
    C --> D[iq_pack.py<br>compile native pack]
    D --> E{MTP draft<br>available?}
    E -- rt exists --> F[reuse]
    E -- draft gguf --> G[mtp_rt.py<br>compile]
    E -- none --> H[strip --mtp / --spec]
    F --> I[Write strata-tag.json<br>inherit hardware flags]
    G --> I
    H --> I
    I --> J[Write run-tag.bat / .sh<br>+ offer to launch]
```

Model names are sanitized into a safe tag, and the example is a real pack:
[`SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF`][sc117-pack] ships
`Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_S-00001-of-00002.gguf`, which becomes the tag **`abliterated-iq3_s`** — the
`-00001-of-00002` shard suffix goes, the `Qwen3.8-Flash-Next-GSQ-RCO-` vendor prefix goes (it lives in the editable
`_TAG_VENDOR_PREFIXES` tuple at the top of `importer.py`), everything is lowercased and anything outside `a-z 0-9 _ -`
becomes `_`. Add your own prefixes to that list, or just type a name in the **custom model name** box.

**Two details that look trivial but are the whole point:**

- **The second shard is not renamed.** Strata wants it under `--ple-gguf` (the n-gram per-layer embedding table).
  Guessing that from a filename called `-00002-of-00002.gguf` is exactly the kind of thing you should not have to remember.
- **The MTP draft head has to be compiled.** Strata ships `tools/mtp_rt.py`; the importer calls it once per draft file,
  caches the result under `Strata-data/mtp/rt/`, and reuses it for every later model. If a model genuinely has no draft
  head, `--mtp` and `--spec` are stripped from the launch args instead of leaving a dangling reference.

### 🔧 Command line mode (optional)

Prefer scripts, or want to batch-import a whole library? Run `importer.py` headlessly:

```bat
python importer.py --strata-dir "D:\Strata" --model-path "D:\Models\my-abliterated" --name my_abliterated --context 131072 --port 8081
```

| Flag | Meaning | Default |
| --- | --- | --- |
| `--strata-dir` | Strata root (must contain `tools/iq_pack.py`) | — |
| `--model-path` | GGUF file or folder of shards | — |
| `--name` | model tag / identifier | derived from file name |
| `--context` | `--max-context` | `131072` |
| `--port` | web & API port | `8080` |
| `--data-dir` | override the auto-detected data directory | auto |
| `--mtp-file` | explicit `mtp-q2_0.gguf` | auto-search |
| `--repack` | rebuild the pack even if it already exists | off |

Running `python importer.py` with no arguments starts an interactive prompt that
also uses native folder pickers.

### 🩺 Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Invalid Strata directory (missing tools/iq_pack.py)` | You picked an app-data/install root. Choose the folder that contains `engine\` **and** `tools\`. |
| `No valid model GGUF found` | The folder only holds `mmproj`/control-vector files. Select shard 1 `.gguf` directly with **Select a single file…** |
| Pack step fails | Open the log pane, scroll up for the `iq_pack.py` error. Then retry with `python importer.py ... --repack`. |
| Model starts but is slow | You had no MTP runtime, so speculative decoding is off. Add `mtp-q2_0.gguf` and re-import. |
| `Address already in use` / wrong tab opens | Another model owns the port. Change **Web/API port** and re-import. |
| Blurry text on a 4K panel | Already handled (Per-Monitor DPI V2). If you forced a compatibility DPI override in Windows, turn it off. |
| `Python 3.10+ was not found` | Install Python 3.10+ with *Add to PATH*, or drop the importer next to a Strata `.venv`. |

### ❓ FAQ

<details>
<summary><b>Does it touch my model files?</b></summary>

No. GGUFs are only read. All writes go to `<data-dir>/packs/<tag>/`, `Strata/strata-<tag>.json`,
`Strata/run-<tag>.bat` and a copy of that launcher next to `importer.py`.

</details>

<details>
<summary><b>Can I keep several models side by side?</b></summary>

Yes — that is the point. Each import creates its own pack, config and launcher. Just use a different port for each.

</details>

<details>
<summary><b>After a Strata update, do I need to re-import?</b></summary>

Usually not: the generated config points at your files, and hardware flags were copied from Strata's own config. Re-import with `--repack` if a Strata release changes the pack format.

</details>

<details>
<summary><b>Is anything sent to the cloud?</b></summary>

No. There are no network calls at all — the importer only shells out to the `iq_pack.py` / `mtp_rt.py` tools that are already inside your Strata folder.

</details>

<details>
<summary><b>Where does the data directory come from?</b></summary>

In this order: `data_dir` from `%APPDATA%\Strata\settings.json` → `<Strata>/../Strata-data` → `<Strata>/Strata-data` →
`<Strata>/data`. Wrong folder? Pass `--data-dir` on the CLI (the GUI always uses the auto-detected one).

</details>

<details>
<summary><b>Do I need the Strata desktop app?</b></summary>

No. The launcher talks to `serve/server.py` and opens your browser. Works with a source checkout too.

</details>

---

<a id="简体中文"></a>

## 简体中文

一个**完全免命令行**的图形化工具，把任何**微调版、消融/去安全限制版（Abliterated）、社区量化版 GGUF**一键接入
[Strata](https://github.com/Niko1221/Strata) 本地推理引擎。原来需要手写 `strata-*.json`、逐个配置
`--pack` / `--native` / `--ple-gguf` / `--mtp` 参数的过程，现在只需双击一次。

**全程本地运行，不联网、不上传、零第三方依赖（仅 Python 标准库）。**

### 详细使用步骤

1. **下载并打开**：从 [**Releases**][rel-url] 下载最新 zip 并解压（或直接 `git clone`），双击 **`双击启动图形界面导入器.bat`**（或 `START-IMPORTER.bat`）。
   - 如需切换英文界面，点击左侧导航栏顶部的 **`🌐 English`** 即可实时切换，不丢失已填路径与日志。
2. **第 1 步：选择路径**（在「◆ 模型导入」页面）：
   - **Strata 项目主目录**：点击「浏览目录」，选择你的 Strata 文件夹（同时兼容 `0.2.16+` 的 `terminal/` 目录结构与旧版结构）。选对后下方变绿提示 `✔ 已识别 Strata` 与数据目录。
   - **模型路径**：点击「选择文件夹」或「选择文件」，指向模型文件夹、第 1 分卷 `.gguf` 或 `.strata` 文件。工具会**读取真实 GGUF 元数据**，自动显示识别结果、分卷数量及是否包含视觉 `mmproj`。
   - **MTP 草稿层文件（可选）**：**通常留空即可**。工具会自动检测 `Strata-data/dflash2`、`Strata-data/mtp/rt` 或同目录下的 `mtp*.gguf` / `*MTP*.strata`，并在左侧「环境与检测状态」实时反馈；仅在未检测到且你手头另有草稿文件时才需手动选择。
3. **第 2 步：运行配置**：
   - **适配模式**：保持默认 **`自动识别 (Auto)`** 即可（也可手动指定 `Flash-Next (GGUF)`、`Qwen4-35B-A3B (GGUF · 推荐)` 或 `Qwen4-35B-A3B (.strata)`）。
   - **自定义模型名称**：留空自动清洗生成简短 tag，也可自定义。
   - **上下文长度 & 端口**：按显存与内存选择 `32K / 64K / 128K / 256K`；如果同时运行多个模型，请给不同模型分配不同端口（默认 `8080`）。
   - **强制重建 Pack (`--repack`)**：默认关闭（复用已打包好的 Pack），仅在需要重新打包时开启。
4. **第 3 步：高级调优（可选）**：
   - 点击左侧导航栏的 **「◈ 高级调优」**（或卡片右下角的「配置高级调优 →」）。
   - 默认关闭，完全沿用原有硬件配置；如需自定义 `fit_max_tokens`、`sampling` 采样参数或 `vram-reserve` / `pcie-frac` / `spec-min-p` 等引擎参数，打开顶部 **「启用高级调优参数覆盖」** 开关即可（随时可点右上角「恢复推荐默认值」）。
5. **第 4 步：一键导入与启动**：
   - 点击窗口右下角常驻按钮 **「⚡ 开始一键导入与适配」**，界面会自动切到 **「▣ 运行日志」** 页面实时彩色展示打包进度（支持一键复制/清空日志）。
   - 完成后弹窗询问是否立即启动，右下角也会出现绿色的 **「🚀 启动模型」** 按钮；同时会在 Strata 目录与导入器目录各生成一份永久的 **`run-<模型名>.bat`**，以后双击即可直接启动并打开浏览器。

### 核心特性速览

- 🖥️ **全新深色侧边栏 GUI**：分为 **「模型导入 / 高级调优 / 运行日志」** 三大独立视图，配圆角按钮、现代开关、鼠标滚轮滚动与底部常驻操作栏，界面清爽不拥挤。
- 🌐 **中 / 英双语实时切换**：侧边栏一键切换简体中文 / English，无需重启，完整保留已选路径与日志。
- 🔍 **4K 高分屏原生锐利**：正确启用 64 位 Windows Per-Monitor DPI V2（`-4`）与原生深色标题栏，100%–200%+ 缩放下字体清晰不发虚。
- 🔎 **全路径实时检测**：自动校验 Strata 目录结构、读取 GGUF 元数据精准识别 **Qwen4-35B-A3B (GGUF)**、**Mistral 5 NemoChonk (GGUF 直读)**、**Flash-Next (GGUF)** 与 `mmproj` 视觉文件，并自动检测 **DFlash2**、**`mtp/rt`** 与待编译草稿文件。
- 🧩 **Mistral 5 NemoChonk GGUF 直读支持（Strata v0.2.41+）**：一键适配社区 / Heretic 消融版 `MXFP4_MOE` 等 NemoChonk GGUF（自动挂载 `mmproj` 视觉、自动转换 Tekken v15 分词器；若本地缺少支持直读 GGUF 的 `strata-nemochonk` 引擎，检测到 VS 2022 C++ 编译工具后可按显卡算力自动安装 CUDA 13.0 编译器并本地编译）。
- 📦 **Pack 隔离**：为新模型单独生成 `index.txt`、`native_experts.txt`、`dense.bin` 与 Tokenizer，绝不动官方原版。
- 🧩 **智能识别**：自动跳过 `mmproj`、`refusal-direction`、`controlvector` 等非模型文件；自动识别 `00001-of-00002` 分卷并把第 2 分卷挂为 `--ple-gguf`。
- ⚡ **MTP / DFlash2 投机解码自适应**：已有 `dflash2` 或 `mtp/rt` 直接复用；只有 `mtp-q2_0.gguf` 时自动编译；两者都没有时自动剥离 MTP 参数，**安全降级不闪退**。
- 🧠 **硬件参数继承 + 独立高级调优页**：默认沿用原有 `strata-*.json` 硬件调优，也可按需覆盖 `fit_max_tokens`、`sampling` 及引擎参数。
- 🔁 **可重复执行**：已生成的 pack 自动跳过，界面内可直接切换「强制重建 Pack (`--repack`)」；多模型互不干扰。
- 🛡️ **无硬编码路径**：仓库内不含任何个人绝对路径，解压即用。
- 🏷️ **自动 tag 清洗**：去掉分片后缀、厂商前缀与非法字符。例如 `Qwen3.8-Flash-Next-GSQ-RCO-abliterated-IQ3_S-00001-of-00002` → `abliterated-iq3_s`（厂商前缀列在 `importer.py` 顶部的 `_TAG_VENDOR_PREFIXES`，可自行增删）。
- 🙏 **示例模型包**：
  - [SC117](https://huggingface.co/SC117) 的 [`Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF`][sc117-pack]（125B，Apache-2.0）
  - [SC117](https://huggingface.co/SC117) 的 [`Qwen4-35B-A3B-abliterated-UD-GGUF`][sc117-qwen4-pack]（35B-A3B Unsloth UD 量化）
  - 本工具均照上述模型包的目录布局开发并实测；上游量化与消融的完整出处见各自模型卡。

> **⚠️ 关于 Qwen4-35B-A3B 的版本建议（Strata v0.2.28 / 引擎 0.1.74）：**
> 现阶段**强烈建议优先使用 GGUF 版本**（例如基于 Unsloth / SC117 量化的 [`UD-Q4_K_XL`][sc117-qwen4-pack] 等），**暂不建议使用 Strata 官方的那三个 `.strata` 版本（Compact / Balanced / Ultra）**：在当前版本的 `strata-q4-lite` 引擎上，这三个 `.strata` 版本在 Windows 下可能无法正常将冷门专家卸载到系统内存（容易顶满显存、触发 WDDM 共享内存溢出或 OOM），且暂不支持视觉；而 GGUF 路径走 `strata.exe`（`q4_lite` 几何），可正常使用 GPU + 内存混合专家缓存并完整支持 `mmproj` 视觉识别。
>
> **实测速度参考（RTX 5090 D 24GB + 96GB 内存，262K 上下文）：**
> - **Qwen4-35B-A3B `UD-Q4_K_XL`（GGUF）：约 170 token/s**
> - **Qwen3.8-Flash-Next 125B `IQ3_S`（GGUF）：约 120 token/s**
> - **NemoChonk-Nano-95B-A7B-Heretic `MXFP4_MOE`（GGUF + `mmproj-BF16`）：约 82 token/s**

### 命令行模式

```bat
python importer.py --strata-dir "D:\Strata" --model-path "D:\Models\我的模型" --name my_model --context 131072 --port 8081 --repack
```

不带参数直接运行 `python importer.py` 会进入交互式（同样带图形选择框）模式。
完整参数表见上文 [Command line mode](#-command-line-mode-optional)。

### 环境要求

Windows 10 / 11 x64 · Python 3.10+（自带 Tkinter 即可）· 已包含 `tools/iq_pack.py` 与 `tools/gguf_reader.py` 的 Strata 目录（编译 MTP 时还会用到 `tools/mtp_rt.py`）· 无需安装任何第三方库。

---

## Repository layout

```
Strata-Model-Importer/
├── gui.py                      # the tkinter GUI (dark theme, DPI aware)
├── importer.py                 # the engine: inspect → pack → MTP → config → launcher
├── START-IMPORTER.bat          # double-click to open the GUI (English name)
├── 双击启动图形界面导入器.bat   # same launcher, friendly name
├── LICENSE
└── README.md
```

## Contributing

Issues and PRs are welcome — especially reports that include the log pane contents plus your Strata version and
model file name. Please strip personal paths from anything you paste.

## Credits

Built on top of [**Strata**](https://github.com/Niko1221/Strata) by [Niko1221](https://github.com/Niko1221) —
go star [the main repo](https://github.com/Niko1221/Strata) too, that is where the real engineering lives.

The model packs named in the examples — the builds this importer was written and tested against — are
[SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF][sc117-pack] (Apache-2.0) and
[SC117/Qwen4-35B-A3B-abliterated-UD-GGUF][sc117-qwen4-pack]; their own model cards carry the full
upstream provenance. This importer is an independent community tool, not affiliated with Strata or any model publisher.

## License

MIT — see [LICENSE](LICENSE). Strata itself is MIT as well; the model weights you import have their own licenses,
so check those before publishing outputs.

<div align="center">

**If this saved you an afternoon of JSON wrangling, a ⭐ is the nicest way to say thanks.**

[![Star the repo][star-shield]](https://github.com/adamandama/Strata-Model-Importer)

</div>

<!-- links -->
[rel-shield]: https://img.shields.io/github/v/release/adamandama/Strata-Model-Importer?label=download&color=0ab887
[rel-url]: https://github.com/adamandama/Strata-Model-Importer/releases/latest
[platform-shield]: https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4?logo=windows&logoColor=white
[platform-url]: #requirements
[python-shield]: https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white
[python-url]: #requirements
[deps-shield]: https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen
[deps-url]: #requirements
[cli-shield]: https://img.shields.io/badge/CLI%20required-never-8a2be2
[cli-url]: #-quick-start
[license-shield]: https://img.shields.io/badge/license-MIT-green
[license-url]: LICENSE
[star-shield]: https://img.shields.io/github/stars/adamandama/Strata-Model-Importer?style=social

<!-- the model packs cited in the examples -->
[sc117-pack]: https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF
[sc117-qwen4-pack]: https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF
