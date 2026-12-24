# gui.py - Strata Universal Model Importer GUI (Crisp 4K HiDPI + Bilingual Modern Sidebar UI)
import os
import re
import sys
import subprocess
import threading
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import importer as _imp
except Exception:
    _imp = None


def _init_dpi_awareness() -> float:
    """Properly enable Per-Monitor DPI Awareness V2 on 64-bit Windows."""
    if sys.platform != "win32":
        return 1.0
    try:
        import ctypes
        user32 = ctypes.windll.user32
        ok = False
        try:
            # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (DPI_AWARENESS_CONTEXT)-4
            user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
            ok = bool(user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)))
        except Exception:
            ok = False

        if not ok:
            try:
                shcore = ctypes.windll.shcore
                shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
                shcore.SetProcessDpiAwareness.restype = ctypes.c_long
                ok = shcore.SetProcessDpiAwareness(2) == 0 or shcore.SetProcessDpiAwareness(1) == 0
            except Exception:
                ok = False

        if not ok:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass

        dpi = 96
        try:
            user32.GetDpiForSystem.restype = ctypes.c_uint
            dpi = int(user32.GetDpiForSystem()) or 96
        except Exception:
            hdc = user32.GetDC(0)
            if hdc:
                dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
                user32.ReleaseDC(0, hdc)
        return max(1.0, dpi / 96.0)
    except Exception:
        return 1.0


SCALE_FACTOR = _init_dpi_awareness()


def px(val: float) -> int:
    """Scale logical pixels cleanly to physical pixels for crisp 100%-250% DPI."""
    return max(1, int(round(val * SCALE_FACTOR)))


# ── Modern Dark Palette (Linear / Cursor / Obsidian) ─────────────────────────
BG_APP = "#090c12"          # Deep obsidian workspace
BG_SIDEBAR = "#0d1118"      # Sidebar & footer surface
BG_CARD = "#111622"         # Card container
BG_INPUT = "#0a0e16"        # Recessed text input
BG_BTN = "#1b2333"          # Secondary button
BG_BTN_HOVER = "#263147"    # Secondary button hover
BG_NAV_HOVER = "#141b29"    # Sidebar hover
BG_NAV_ACTIVE = "#162033"   # Sidebar active pill
BG_CONSOLE = "#070a0f"      # Log terminal

BORDER = "#1e293b"          # Crisp subtle border
BORDER_INPUT = "#28354b"    # Input resting border
BORDER_FOCUS = "#3b82f6"    # Input focus ring

TEXT_MAIN = "#f8fafc"       # Primary white
TEXT_SUB = "#cbd5e1"        # Secondary label
TEXT_MUTED = "#64748b"      # Muted caption

ACCENT = "#3b82f6"          # Cobalt blue
ACCENT_HOVER = "#2563eb"    # Hover cobalt
ACCENT_SOFT = "#172554"     # Badge fill
ACCENT_TEXT = "#60a5fa"     # Soft highlight

SUCCESS = "#10b981"         # Emerald
SUCCESS_HOVER = "#059669"
WARN = "#f59e0b"            # Amber
ERROR = "#f43f5e"           # Rose

UI_FONT = "Microsoft YaHei UI" if sys.platform == "win32" else "Sans"
MONO_FONT = "Consolas" if sys.platform == "win32" else "Monospace"

GITHUB_PROFILE_URL = "https://github.com/adamandama"
GITHUB_REPO_URL = "https://github.com/adamandama/Strata-Model-Importer"

# Official Model-Card Sampling & Engine Presets (user can apply and freely customize any field)
MODEL_PRESETS = {
    "flash_thinking": {
        "zh": "Qwen3.8-Flash-Next (思考模式 · 官方推荐)",
        "en": "Qwen3.8-Flash-Next (Thinking · Official)",
        "note_zh": "官方模型卡推荐：temperature=1.0, top_p=0.95, top_k=20；适合深度推理与长上下文。",
        "note_en": "Model-card contract: temperature=1.0, top_p=0.95, top_k=20 for reasoning & long context.",
        "fit_max_tokens": True,
        "temp": "1.0", "top_p": "0.95", "top_k": "20", "min_p": "0.0",
        "pres": "0.0", "rep": "1.0",
        "vram": "700", "pcie": "0.20", "spec": "0.50",
        "a_every": "1", "a_swaps": "160", "a_decay": "0.97", "pool": "",
    },
    "flash_instruct": {
        "zh": "Qwen3.8-Flash-Next (非思考 / 对话模式)",
        "en": "Qwen3.8-Flash-Next (Instruct / Non-Thinking)",
        "note_zh": "非思考对话推荐：temperature=0.7, top_p=0.8, top_k=20, presence_penalty=1.5 减少重复。",
        "note_en": "Non-thinking chat: temperature=0.7, top_p=0.8, top_k=20, presence_penalty=1.5.",
        "fit_max_tokens": True,
        "temp": "0.7", "top_p": "0.8", "top_k": "20", "min_p": "0.0",
        "pres": "1.5", "rep": "1.0",
        "vram": "700", "pcie": "0.20", "spec": "0.50",
        "a_every": "1", "a_swaps": "160", "a_decay": "0.97", "pool": "",
    },
    "qwen4_thinking": {
        "zh": "Qwen4-35B-A3B (思考模式 · 官方推荐)",
        "en": "Qwen4-35B-A3B (Thinking · Official)",
        "note_zh": "官方推荐：temperature=1.0, top_p=0.95, top_k=20；预留 1.5 GB 显存避免 Windows OOM。",
        "note_en": "Model-card thinking: temperature=1.0, top_p=0.95, top_k=20; reserves 1.5 GB VRAM headroom.",
        "fit_max_tokens": True,
        "temp": "1.0", "top_p": "0.95", "top_k": "20", "min_p": "0.0",
        "pres": "0.0", "rep": "1.0",
        "vram": "1536", "pcie": "0.20", "spec": "0.50",
        "a_every": "1", "a_swaps": "160", "a_decay": "0.97", "pool": "",
    },
    "qwen4_instruct": {
        "zh": "Qwen4-35B-A3B (非思考 / 对话模式)",
        "en": "Qwen4-35B-A3B (Instruct / Non-Thinking)",
        "note_zh": "非思考对话推荐：temperature=0.7, top_p=0.8, top_k=20, presence_penalty=1.5。",
        "note_en": "Non-thinking chat: temperature=0.7, top_p=0.8, top_k=20, presence_penalty=1.5.",
        "fit_max_tokens": True,
        "temp": "0.7", "top_p": "0.8", "top_k": "20", "min_p": "0.0",
        "pres": "1.5", "rep": "1.0",
        "vram": "1536", "pcie": "0.20", "spec": "0.50",
        "a_every": "1", "a_swaps": "160", "a_decay": "0.97", "pool": "",
    },
    "nemochonk": {
        "zh": "Mistral 5 NemoChonk-Nano-95B (官方推荐)",
        "en": "Mistral 5 NemoChonk-Nano-95B (Official)",
        "note_zh": "官方模型卡推荐：temperature=1.0, top_p=1.0, min_p=0.005（repetition_penalty 保持 1.0 避免破坏思考标签）。",
        "note_en": "Model-card contract: temperature=1.0, top_p=1.0, min_p=0.005 (keep repetition_penalty=1.0).",
        "fit_max_tokens": True,
        "temp": "1.0", "top_p": "1.0", "top_k": "0", "min_p": "0.005",
        "pres": "0.0", "rep": "1.0",
        "vram": "1536", "pcie": "", "spec": "",
        "a_every": "", "a_swaps": "", "a_decay": "", "pool": "",
    },
    "coding": {
        "zh": "精确编程 / 代码生成 (低随机通用预设)",
        "en": "Precise Coding (Low-Randomness General)",
        "note_zh": "代码与工具调用推荐：temperature=0.6, top_p=0.95, top_k=20，输出更稳定精确。",
        "note_en": "Code & tool-calling preset: temperature=0.6, top_p=0.95, top_k=20 for deterministic output.",
        "fit_max_tokens": True,
        "temp": "0.6", "top_p": "0.95", "top_k": "20", "min_p": "0.0",
        "pres": "0.0", "rep": "1.0",
        "vram": "1024", "pcie": "0.20", "spec": "0.50",
        "a_every": "1", "a_swaps": "160", "a_decay": "0.97", "pool": "",
    },
}
PRESET_KEYS = list(MODEL_PRESETS.keys())

# Comfortable readable typography scale
F_PAGE_TITLE = (UI_FONT, 16, "bold")
F_CARD_TITLE = (UI_FONT, 11, "bold")
F_LABEL = (UI_FONT, 10, "bold")
F_BODY = (UI_FONT, 10)
F_INPUT = (UI_FONT, 10)
F_MONO = (MONO_FONT, 10)
F_MONO_BOLD = (MONO_FONT, 10, "bold")
F_TIP = (UI_FONT, 9)
F_SMALL = (UI_FONT, 9)
F_SMALL_BOLD = (UI_FONT, 9, "bold")

# ── Bilingual Translations (ZH / EN) ─────────────────────────────────────────
STRINGS = {
    "zh": {
        "lang_btn": "🌐 English",
        "nav_title": "功能导航",
        "nav_import": "模型导入",
        "nav_tuning": "高级调优",
        "nav_logs": "运行日志",
        "side_status_title": "环境与检测状态",
        "side_strata": "Strata 目录",
        "side_model": "模型识别",
        "side_mtp": "MTP 草稿层",
        "side_tune": "高级调优",
        "not_selected": "未选择",
        "ready": "已就绪",
        "invalid_dir": "无效目录",
        "not_found": "不存在",
        "bad_fmt": "格式不支持",
        "no_model": "未找到模型",
        "pending_detect": "待检测",
        "specified": "已指定",
        "auto_detected": "自动识别",
        "mtp_rt_ready": "mtp/rt 就绪",
        "auto_compile": "自动编译",
        "not_detected": "未检测到",
        "enabled": "已启用",
        "default_off": "默认关闭",
        "star_btn": "★  Star 支持本项目",
        "gh_profile": "GitHub 主页",
        "gh_repo": "项目仓库",
        "offline_note": "100% 本地离线 · 零第三方依赖",
        "import_title": "模型导入与适配",
        "import_sub": "支持消融版 (Abliterated)、社区量化 GGUF（Flash-Next / Qwen4-35B-A3B）与 .strata 容器",
        "card_paths": "1. 选择路径",
        "lbl_strata": "Strata 项目主目录",
        "btn_browse_dir": "浏览目录",
        "lbl_model": "模型路径 (GGUF 文件夹 / 分卷 / .strata)",
        "btn_pick_folder": "选择文件夹",
        "btn_pick_file": "选择文件",
        "lbl_mtp": "MTP 草稿层文件 (可选)",
        "card_opts": "2. 运行配置",
        "lbl_mode": "适配模式",
        "lbl_name": "自定义模型名称（留空自动提取）",
        "lbl_ctx": "上下文长度",
        "lbl_port": "Web / API 端口",
        "lbl_repack": "强制重建 Pack (--repack)",
        "btn_goto_tuning": "配置高级调优 →",
        "tuning_title": "高级调优参数",
        "tuning_sub": "仅在开启下方总开关时写入 strata-<tag>.json；关闭时完全沿用原硬件配置",
        "btn_reset_defaults": "恢复当前模型推荐值",
        "card_preset": "模型推荐参数预设 (Model Settings)",
        "lbl_preset_pick": "选择预设模板（选完后下方所有参数仍可自由修改）",
        "card_switches": "开关设置",
        "sw_enable_title": "启用高级调优参数覆盖",
        "sw_enable_desc": "开启后将按下方参数写入 fit_max_tokens、sampling 与引擎性能项",
        "sw_fit_desc": "自动按剩余上下文动态适配最大输出长度，避免长上下文溢出报错",
        "card_sampling": "采样参数 (sampling)",
        "card_engine": "引擎性能参数（留空则沿用原配置）",
        "desc_temp": "采样温度",
        "desc_top_p": "核采样阈值",
        "desc_top_k": "Top-K 候选数",
        "desc_min_p": "Min-P 下限",
        "desc_pres": "存在惩罚",
        "desc_rep": "重复惩罚",
        "desc_vram": "显存预留空间",
        "desc_pcie": "PCIe 带宽占比",
        "desc_spec": "投机解码接受阈值",
        "desc_a_every": "自适应刷新间隔",
        "desc_a_swaps": "单次换入专家上限",
        "desc_a_decay": "专家热度衰减系数",
        "desc_pool": "CPU 线程池数量（可选）",
        "logs_title": "运行日志",
        "logs_sub": "实时展示打包、MTP 编译与启动脚本生成过程",
        "btn_copy_log": "复制日志",
        "btn_clear_log": "清空日志",
        "btn_import": "⚡  开始一键导入与适配",
        "btn_importing": "⏳  正在导入与打包...",
        "btn_launch": "🚀  启动模型",
        "status_ready": "准备就绪 · 选择 Strata 目录与模型路径即可一键导入",
        "status_running": "正在执行导入任务，请勿关闭窗口...",
        "status_done": "导入完成 · 启动脚本已生成",
        "status_fail": "导入失败 · 请查看运行日志",
        "status_copied": "已复制日志到剪贴板",
        "tip_strata_empty": "请选择包含 engine/ 与 tools/（或 terminal/）的 Strata 目录",
        "tip_strata_ok": "✔ 已识别 Strata ({layout}){extra}",
        "tip_strata_layout_new": "0.2.16+ terminal/ 结构",
        "tip_strata_layout_old": "标准/旧版结构",
        "tip_strata_data": " · 数据目录: {name}",
        "tip_strata_err": "✖ 无效目录：未找到 tools/iq_pack.py 或 terminal/tools/iq_pack.py",
        "tip_model_empty": "选择模型路径后自动校验 GGUF 元数据或 .strata 容器",
        "tip_model_missing": "✖ 所选路径不存在",
        "tip_model_bad_ext": "✖ 不支持的文件类型 ({ext})，请选择 .gguf 或 .strata",
        "tip_model_none": "✖ 该文件夹内未找到有效的 .gguf 或 .strata 主模型文件",
        "tip_model_strata": "✔ 已识别: Qwen4-35B-A3B (.strata) · {name}",
        "tip_model_qwen4_gguf": "✔ 已识别: Qwen4-35B-A3B (GGUF · 推荐){shards}{vision}",
        "tip_model_nemochonk": "✔ 已识别: Mistral 5 NemoChonk (GGUF 直读){shards}{vision}",
        "tip_model_flash": "✔ 已识别: Flash-Next / 标准 GGUF{shards}{vision}",
        "note_shards": " ({n} 个分卷)",
        "note_vision": " · 含视觉 mmproj",
        "tip_mtp_empty": "可选：留空将自动检测 Strata-data/mtp/rt、DFlash2 或同目录草稿文件",
        "tip_mtp_manual_ok": "✔ 已手动指定 MTP 文件: {name}",
        "tip_mtp_manual_err": "✖ 指定的 MTP 文件不存在",
        "tip_mtp_strata": "✔ 已自动识别同目录 MTP: {name}",
        "tip_mtp_both": "✔ 已检测到 DFlash2 ({name}) 与 mtp/rt，将自动复用",
        "tip_mtp_dflash": "✔ 已检测到 DFlash2 草稿包 ({name})，将自动复用",
        "tip_mtp_rt": "✔ 已检测到编译好的 MTP 运行时 ({path})，将直接复用",
        "tip_mtp_gguf": "✔ 已自动发现草稿 GGUF: {name}（导入时自动编译）",
        "tip_mtp_none": "⚠ 未检测到 MTP/DFlash2（将安全降级为无投机解码，或手动选择 mtp-q2_0.gguf）",
        "dlg_strata_title": "选择 Strata 项目主目录",
        "dlg_model_dir_title": "选择模型所在的文件夹",
        "dlg_model_file_title": "选择主模型文件 (.gguf 或 .strata)",
        "dlg_mtp_title": "选择 MTP 草稿层文件 (mtp-q2_0.gguf 或 *MTP.strata)",
        "err_path_title": "路径错误",
        "err_strata_msg": "所选 Strata 目录无效（未找到 tools/iq_pack.py 或 terminal/tools/iq_pack.py）：\n{path}",
        "err_model_msg": "所选模型路径不存在：\n{path}",
        "err_launch_title": "启动失败",
        "ok_title": "导入成功",
        "ok_msg": "模型已成功适配到 Strata！\n\n启动脚本已生成: {path}\n\n是否立即启动运行该模型？",
        "fail_title": "导入出错",
        "fail_msg": "模型导入过程中出现错误，请检查运行日志详情。",
        "exc_title": "异常",
        "modes": [
            "自动识别 (Auto)",
            "Flash-Next (GGUF)",
            "Qwen4-35B-A3B (GGUF · 推荐)",
            "Qwen4-35B-A3B (.strata)",
            "Mistral 5 NemoChonk (GGUF)",
        ],
        "contexts": [
            "32768 (32K)",
            "65536 (64K)",
            "131072 (128K 推荐)",
            "262144 (256K 全长)",
        ],
    },
    "en": {
        "lang_btn": "🌐 简体中文",
        "nav_title": "NAVIGATION",
        "nav_import": "Model Import",
        "nav_tuning": "Advanced Tuning",
        "nav_logs": "Run Logs",
        "side_status_title": "LIVE STATUS",
        "side_strata": "Strata Dir",
        "side_model": "Model",
        "side_mtp": "MTP Draft",
        "side_tune": "Tuning",
        "not_selected": "Not set",
        "ready": "Ready",
        "invalid_dir": "Invalid",
        "not_found": "Missing",
        "bad_fmt": "Unsupported",
        "no_model": "Not found",
        "pending_detect": "Pending",
        "specified": "Custom",
        "auto_detected": "Auto",
        "mtp_rt_ready": "mtp/rt OK",
        "auto_compile": "Auto build",
        "not_detected": "None",
        "enabled": "Enabled",
        "default_off": "Off",
        "star_btn": "★  Star on GitHub",
        "gh_profile": "Author",
        "gh_repo": "Repository",
        "offline_note": "100% Local · Zero Dependencies",
        "import_title": "Model Import & Adaptation",
        "import_sub": "Drop abliterated, fine-tuned, or community GGUF (Flash-Next / Qwen4-35B-A3B) & .strata models into Strata",
        "card_paths": "1. Select Paths",
        "lbl_strata": "Strata Project Directory",
        "btn_browse_dir": "Browse...",
        "lbl_model": "Model Path (GGUF Folder / Shard / .strata)",
        "btn_pick_folder": "Folder...",
        "btn_pick_file": "File...",
        "lbl_mtp": "MTP Draft File (Optional)",
        "card_opts": "2. Runtime Options",
        "lbl_mode": "Adapter Mode",
        "lbl_name": "Custom Model Name (blank = auto)",
        "lbl_ctx": "Context Length",
        "lbl_port": "Web / API Port",
        "lbl_repack": "Force Rebuild Pack (--repack)",
        "btn_goto_tuning": "Advanced Tuning →",
        "tuning_title": "Advanced Tuning",
        "tuning_sub": "Written to strata-<tag>.json only when enabled below; otherwise inherits existing hardware config",
        "btn_reset_defaults": "Reset to Model Defaults",
        "card_preset": "Recommended Model Presets (Model Settings)",
        "lbl_preset_pick": "Pick a preset template (all fields below remain freely editable)",
        "card_switches": "Master Switches",
        "sw_enable_title": "Enable Tuning Overrides",
        "sw_enable_desc": "Apply fit_max_tokens, sampling, and engine performance overrides during import",
        "sw_fit_desc": "Automatically fit max output tokens to remaining context to avoid overflow errors",
        "card_sampling": "Sampling Parameters",
        "card_engine": "Engine Performance (blank = inherit)",
        "desc_temp": "Temperature",
        "desc_top_p": "Nucleus sampling",
        "desc_top_k": "Top-K cutoff",
        "desc_min_p": "Min-P floor",
        "desc_pres": "Presence penalty",
        "desc_rep": "Repetition penalty",
        "desc_vram": "VRAM reserve",
        "desc_pcie": "PCIe budget",
        "desc_spec": "Speculative min-p",
        "desc_a_every": "Adapt interval",
        "desc_a_swaps": "Max swaps/step",
        "desc_a_decay": "Hotness decay",
        "desc_pool": "CPU workers (opt)",
        "logs_title": "Run Logs",
        "logs_sub": "Live output from packing, MTP compilation, and launcher generation",
        "btn_copy_log": "Copy Log",
        "btn_clear_log": "Clear Log",
        "btn_import": "⚡  Import & Adapt Model",
        "btn_importing": "⏳  Importing & Packing...",
        "btn_launch": "🚀  Launch Model",
        "status_ready": "Ready · Pick Strata directory and model path to start",
        "status_running": "Import in progress, please do not close this window...",
        "status_done": "Done · Launcher script generated",
        "status_fail": "Import failed · Check Run Logs for details",
        "status_copied": "Logs copied to clipboard",
        "tip_strata_empty": "Select the Strata root folder containing engine/ and tools/ (or terminal/)",
        "tip_strata_ok": "✔ Valid Strata ({layout}){extra}",
        "tip_strata_layout_new": "0.2.16+ terminal/ layout",
        "tip_strata_layout_old": "standard / legacy layout",
        "tip_strata_data": " · Data dir: {name}",
        "tip_strata_err": "✖ Invalid directory: missing tools/iq_pack.py or terminal/tools/iq_pack.py",
        "tip_model_empty": "Auto-inspects GGUF metadata or .strata container once selected",
        "tip_model_missing": "✖ Selected path does not exist",
        "tip_model_bad_ext": "✖ Unsupported file ({ext}); please pick a .gguf or .strata file",
        "tip_model_none": "✖ No valid .gguf or .strata model found in this folder",
        "tip_model_strata": "✔ Detected: Qwen4-35B-A3B (.strata) · {name}",
        "tip_model_qwen4_gguf": "✔ Detected: Qwen4-35B-A3B (GGUF · Recommended){shards}{vision}",
        "tip_model_nemochonk": "✔ Detected: Mistral 5 NemoChonk (Direct GGUF){shards}{vision}",
        "tip_model_flash": "✔ Detected: Flash-Next / Standard GGUF{shards}{vision}",
        "note_shards": " ({n} shards)",
        "note_vision": " · vision mmproj",
        "tip_mtp_empty": "Optional: auto-detects Strata-data/mtp/rt, DFlash2, or draft files in folder",
        "tip_mtp_manual_ok": "✔ Custom MTP file: {name}",
        "tip_mtp_manual_err": "✖ Specified MTP file does not exist",
        "tip_mtp_strata": "✔ Auto-detected sibling MTP: {name}",
        "tip_mtp_both": "✔ Found DFlash2 ({name}) & mtp/rt (will reuse)",
        "tip_mtp_dflash": "✔ Found DFlash2 pack ({name}) (will reuse)",
        "tip_mtp_rt": "✔ Found compiled MTP runtime ({path}) (will reuse)",
        "tip_mtp_gguf": "✔ Found draft GGUF: {name} (will compile on import)",
        "tip_mtp_none": "⚠ No MTP/DFlash2 found (will run safely without speculative decoding)",
        "dlg_strata_title": "Select Strata Project Directory",
        "dlg_model_dir_title": "Select Model Folder",
        "dlg_model_file_title": "Select Model File (.gguf or .strata)",
        "dlg_mtp_title": "Select MTP Draft File (mtp-q2_0.gguf or *MTP.strata)",
        "err_path_title": "Invalid Path",
        "err_strata_msg": "Invalid Strata directory (missing tools/iq_pack.py or terminal/tools/iq_pack.py):\n{path}",
        "err_model_msg": "Model path does not exist:\n{path}",
        "err_launch_title": "Launch Failed",
        "ok_title": "Import Complete",
        "ok_msg": "Model adapted to Strata successfully!\n\nLauncher created: {path}\n\nLaunch the model right now?",
        "fail_title": "Import Failed",
        "fail_msg": "An error occurred during import. Please check the Run Logs tab.",
        "exc_title": "Error",
        "modes": [
            "Auto Detect",
            "Flash-Next (GGUF)",
            "Qwen4-35B-A3B (GGUF · Rec.)",
            "Qwen4-35B-A3B (.strata)",
            "Mistral 5 NemoChonk (GGUF)",
        ],
        "contexts": [
            "32768 (32K)",
            "65536 (64K)",
            "131072 (128K Rec.)",
            "262144 (256K Full)",
        ],
    },
}


def enable_dark_titlebar(window: tk.Tk) -> None:
    """Enable native dark titlebar on Windows 10 (1809+) and Windows 11."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            ) == 0:
                break
    except Exception:
        pass


def resolve_strata_dirs(path: Path) -> tuple[Path | None, Path | None]:
    if _imp is not None:
        return _imp.resolve_strata_dirs(path)
    if not path or not path.is_dir():
        return None, None
    path = path.resolve()
    if (path / "terminal" / "tools" / "iq_pack.py").is_file():
        return path / "terminal", path
    if (path / "tools" / "iq_pack.py").is_file():
        return path, path
    return None, None


def is_valid_strata_dir(path: Path) -> bool:
    rt, _ = resolve_strata_dirs(path)
    return rt is not None


def _draw_rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kwargs)


class RoundedButton(tk.Canvas):
    """Crisp, HiDPI-scaled rounded button with hover & disabled states."""

    def __init__(
        self,
        parent,
        text: str,
        command=None,
        bg=ACCENT,
        hover_bg=ACCENT_HOVER,
        fg="#ffffff",
        border_color="",
        font_size=10,
        bold=False,
        height=38,
        min_width=96,
        radius=8,
        pad_x=16,
        parent_bg=BG_CARD,
    ):
        self._text = text
        self._command = command
        self._bg = bg
        self._hover_bg = hover_bg
        self._fg = fg
        self._border = border_color
        self._radius = px(radius)
        self._height = px(height)
        self._pad_x = px(pad_x)
        self._min_w = px(min_width)
        self._disabled = False
        self._hovered = False
        self._font = (UI_FONT, font_size, "bold" if bold else "normal")

        super().__init__(
            parent,
            height=self._height,
            width=self._min_w,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._fit_width()
        self.bind("<Configure>", lambda _: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._on_click)
        self._redraw()

    def _fit_width(self):
        tmp = self.create_text(0, 0, text=self._text, font=self._font)
        bbox = self.bbox(tmp)
        self.delete(tmp)
        text_w = (bbox[2] - bbox[0]) if bbox else self._min_w
        target_w = max(self._min_w, text_w + self._pad_x * 2)
        self.configure(width=target_w)

    def _redraw(self):
        self.delete("all")
        w = max(self.winfo_width(), int(self.cget("width")))
        h = max(self.winfo_height(), self._height)
        if self._disabled:
            fill = "#1e293b"
            fg = "#64748b"
            outline = "#28354b"
        else:
            fill = self._hover_bg if self._hovered else self._bg
            fg = self._fg
            outline = self._border if self._border else fill

        _draw_rounded_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=fill, outline=outline, width=1)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)

    def _on_enter(self, _):
        if not self._disabled:
            self._hovered = True
            self._redraw()

    def _on_leave(self, _):
        self._hovered = False
        self._redraw()

    def _on_click(self, event):
        if self._disabled or not self._command:
            return
        if 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height():
            self._command()

    def set_text(self, text: str):
        self._text = text
        self._fit_width()
        self._redraw()

    def set_disabled(self, disabled: bool):
        self._disabled = disabled
        self.configure(cursor="arrow" if disabled else "hand2")
        self._redraw()


class ToggleSwitch(tk.Canvas):
    """Modern pill toggle switch bound to a tk.BooleanVar."""

    def __init__(self, parent, variable: tk.BooleanVar, command=None, parent_bg=BG_CARD):
        self._var = variable
        self._command = command
        self._sw_w = px(44)
        self._sw_h = px(24)
        super().__init__(
            parent,
            width=self._sw_w,
            height=self._sw_h,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.bind("<ButtonRelease-1>", self._toggle)
        self._trace_id = self._var.trace_add("write", lambda *_: self._safe_redraw())
        self.bind("<Destroy>", self._on_destroy)
        self._redraw()

    def _on_destroy(self, _=None):
        try:
            self._var.trace_remove("write", self._trace_id)
        except Exception:
            pass

    def _safe_redraw(self):
        if self.winfo_exists():
            self._redraw()

    def _toggle(self, _=None):
        self._var.set(not self._var.get())
        if self._command:
            self._command()

    def _redraw(self):
        self.delete("all")
        on = bool(self._var.get())
        w, h = self._sw_w, self._sw_h
        r = h / 2
        track_fill = ACCENT if on else "#253145"
        _draw_rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=track_fill, outline=track_fill, width=1)

        pad = px(3)
        knob_d = h - pad * 2
        kx1 = (w - pad - knob_d) if on else pad
        ky1 = pad
        self.create_oval(kx1, ky1, kx1 + knob_d, ky1 + knob_d, fill="#ffffff", outline="")


class ScrollableArea(tk.Frame):
    """Smooth mouse-wheel scrollable container so content is never clipped."""

    def __init__(self, parent, bg=BG_APP):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vscroll = ttk.Scrollbar(self, orient="vertical", style="Dark.Vertical.TScrollbar", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vscroll.set)

        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")

        self.canvas.pack(side="left", fill="both", expand=True)
        self.vscroll.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

    def _on_inner_configure(self, _=None):
        if not self.canvas.winfo_exists():
            return
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        bbox = self.canvas.bbox("all")
        if bbox and (bbox[3] - bbox[1]) <= self.canvas.winfo_height() + 2:
            self.vscroll.pack_forget()
        elif not self.vscroll.winfo_ismapped():
            self.vscroll.pack(side="right", fill="y")

    def _on_canvas_configure(self, event):
        if not self.canvas.winfo_exists():
            return
        self.canvas.itemconfigure(self._win_id, width=event.width)
        self._on_inner_configure()

    def scroll_units(self, delta: int):
        if not self.canvas.winfo_exists():
            return
        bbox = self.canvas.bbox("all")
        if bbox and (bbox[3] - bbox[1]) > self.canvas.winfo_height() + 2:
            self.canvas.yview_scroll(delta, "units")


def _bind_focus_border(entry: tk.Entry):
    entry.bind("<FocusIn>", lambda _: entry.configure(highlightbackground=BORDER_FOCUS, highlightcolor=BORDER_FOCUS))
    entry.bind("<FocusOut>", lambda _: entry.configure(highlightbackground=BORDER_INPUT, highlightcolor=BORDER_FOCUS))


class StrataImporterApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.lang = "zh"
        self.root.title("Strata Universal Model Importer")
        self.root.configure(bg=BG_APP)

        # Generous window sizing scaled cleanly to native DPI
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        win_w = min(px(1060), int(screen_w * 0.90))
        win_h = min(px(760), int(screen_h * 0.88))
        min_w = min(px(880), win_w)
        min_h = min(px(620), win_h)

        pos_x = max(0, (screen_w - win_w) // 2)
        pos_y = max(0, (screen_h - win_h) // 2 - px(16))
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(min_w, min_h)

        enable_dark_titlebar(self.root)
        self._configure_ttk_styles()

        # Blank defaults to keep public repo free of personal paths
        self.strata_dir_var = tk.StringVar(value="")
        self.model_path_var = tk.StringVar(value="")
        self.mtp_file_var = tk.StringVar(value="")
        self.model_name_var = tk.StringVar(value="")
        self.mode_var = tk.StringVar(value=STRINGS["zh"]["modes"][0])
        self.strata_status_var = tk.StringVar(value=STRINGS["zh"]["tip_strata_empty"])
        self.detected_mode_var = tk.StringVar(value=STRINGS["zh"]["tip_model_empty"])
        self.mtp_status_var = tk.StringVar(value=STRINGS["zh"]["tip_mtp_empty"])
        self.context_var = tk.StringVar(value=STRINGS["zh"]["contexts"][2])
        self.port_var = tk.StringVar(value="8080")
        self.repack_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value=STRINGS["zh"]["status_ready"])
        self.status_dot_color = ACCENT_TEXT
        self.is_running = False
        self.last_launcher = None
        self.active_page = "import"
        self.body_frame = None

        # Optional tuning variables + per-model recommended preset
        self.enable_tuning_var = tk.BooleanVar(value=False)
        self.current_preset_key = "flash_thinking"
        self.preset_var = tk.StringVar(value=MODEL_PRESETS["flash_thinking"]["zh"])
        self.preset_note_var = tk.StringVar(value=MODEL_PRESETS["flash_thinking"]["note_zh"])
        self._user_edited_tuning = False
        self.fit_max_tokens_var = tk.BooleanVar(value=True)
        self.temp_var = tk.StringVar(value="1.0")
        self.top_p_var = tk.StringVar(value="0.95")
        self.top_k_var = tk.StringVar(value="20")
        self.min_p_var = tk.StringVar(value="0.0")
        self.presence_penalty_var = tk.StringVar(value="0.0")
        self.repetition_penalty_var = tk.StringVar(value="1.0")
        self.vram_reserve_var = tk.StringVar(value="700")
        self.pcie_frac_var = tk.StringVar(value="0.20")
        self.spec_min_p_var = tk.StringVar(value="0.50")
        self.pool_workers_var = tk.StringVar(value="")
        self.adapt_every_var = tk.StringVar(value="1")
        self.adapt_swaps_var = tk.StringVar(value="160")
        self.adapt_decay_var = tk.StringVar(value="0.97")

        self.nav_items = {}
        self.pages = {}
        self.scroll_areas = {}

        self._build_layout()

        self.strata_dir_var.trace_add("write", lambda *_: self._refresh_all_inspections())
        self.model_path_var.trace_add("write", lambda *_: self._refresh_all_inspections())
        self.mtp_file_var.trace_add("write", lambda *_: self._refresh_mtp_status())
        self.enable_tuning_var.trace_add("write", lambda *_: self._refresh_tuning_indicator())
        self._refresh_tuning_indicator()

        # Global smooth mouse wheel binding
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        self.root.bind_all("<Button-4>", lambda _: self._scroll_active(-2))
        self.root.bind_all("<Button-5>", lambda _: self._scroll_active(2))

        self._switch_page("import")

    def t(self, key: str, **kwargs):
        val = STRINGS[self.lang][key]
        if kwargs and isinstance(val, str):
            return val.format(**kwargs)
        return val

    def _toggle_language(self):
        old_lang = self.lang
        new_lang = "en" if old_lang == "zh" else "zh"

        # Preserve selected mode & context indices across languages
        old_modes = STRINGS[old_lang]["modes"]
        old_ctxs = STRINGS[old_lang]["contexts"]
        mode_idx = old_modes.index(self.mode_var.get()) if self.mode_var.get() in old_modes else 0
        ctx_idx = old_ctxs.index(self.context_var.get()) if self.context_var.get() in old_ctxs else 2

        # Preserve log lines & active page
        saved_logs = self.log_text.get("1.0", "end-1c") if hasattr(self, "log_text") and self.log_text.winfo_exists() else ""
        saved_page = self.active_page

        self.lang = new_lang
        self.mode_var.set(STRINGS[new_lang]["modes"][mode_idx])
        self.context_var.set(STRINGS[new_lang]["contexts"][ctx_idx])
        self.preset_var.set(MODEL_PRESETS[self.current_preset_key][new_lang])
        self.preset_note_var.set(MODEL_PRESETS[self.current_preset_key][f"note_{new_lang}"])
        if not self.is_running:
            self.status_var.set(self.t("status_done") if self.last_launcher else self.t("status_ready"))
        else:
            self.status_var.set(self.t("status_running"))

        # Rebuild UI cleanly with all state preserved
        if self.body_frame is not None:
            self.body_frame.destroy()
        self.nav_items = {}
        self.pages = {}
        self.scroll_areas = {}
        self._build_layout()

        if saved_logs:
            for line in saved_logs.splitlines():
                self._append_log_ui(line)
        if self.is_running:
            self.import_btn.set_disabled(True)
            self.import_btn.set_text(self.t("btn_importing"))
        if self.last_launcher and Path(self.last_launcher).is_file():
            self.launch_btn.pack(side="right", padx=(0, px(10)))

        self._refresh_all_inspections()
        self._refresh_tuning_indicator()
        self._switch_page(saved_page)

    def _configure_ttk_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Dark.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_BTN,
            foreground=TEXT_MAIN,
            arrowcolor=TEXT_SUB,
            bordercolor=BORDER_INPUT,
            lightcolor=BORDER_INPUT,
            darkcolor=BORDER_INPUT,
            insertcolor=TEXT_MAIN,
            padding=(px(10), px(7)),
            relief="flat",
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", BG_INPUT), ("focus", BG_INPUT)],
            foreground=[("readonly", TEXT_MAIN)],
            bordercolor=[("focus", BORDER_FOCUS), ("active", BORDER_FOCUS)],
            background=[("active", BG_BTN_HOVER)],
            arrowcolor=[("active", TEXT_MAIN)],
        )

        self.root.option_add("*TCombobox*Listbox*Background", BG_CARD)
        self.root.option_add("*TCombobox*Listbox*Foreground", TEXT_MAIN)
        self.root.option_add("*TCombobox*Listbox*selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox*selectForeground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox*Font", F_INPUT)

        style.configure(
            "Dark.Vertical.TScrollbar",
            gripcount=0,
            background="#263348",
            darkcolor=BG_APP,
            lightcolor=BG_APP,
            troughcolor=BG_APP,
            bordercolor=BG_APP,
            arrowcolor=TEXT_MUTED,
            relief="flat",
            width=px(10),
        )
        style.map(
            "Dark.Vertical.TScrollbar",
            background=[("active", "#3b4e6b"), ("pressed", ACCENT)],
        )

    def _on_mousewheel(self, event):
        if event.widget == getattr(self, "log_text", None):
            return
        step = -1 if event.delta > 0 else 1
        self._scroll_active(step * 3)

    def _scroll_active(self, delta: int):
        sa = self.scroll_areas.get(self.active_page)
        if sa:
            sa.scroll_units(delta)

    # ── Master Layout: Left Sidebar + Right Workspace + Bottom Action Bar ────
    def _build_layout(self):
        body = tk.Frame(self.root, bg=BG_APP)
        body.pack(fill="both", expand=True)
        self.body_frame = body

        sidebar = tk.Frame(body, bg=BG_SIDEBAR, width=px(244))
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        tk.Frame(body, bg=BORDER, width=1).pack(side="left", fill="y")

        right_col = tk.Frame(body, bg=BG_APP)
        right_col.pack(side="left", fill="both", expand=True)

        self.content_host = tk.Frame(right_col, bg=BG_APP)
        self.content_host.pack(fill="both", expand=True)

        # Persistent Bottom Action Footer
        tk.Frame(right_col, bg=BORDER, height=1).pack(fill="x")
        footer = tk.Frame(right_col, bg=BG_SIDEBAR, padx=px(24), pady=px(14))
        footer.pack(fill="x")

        status_wrap = tk.Frame(footer, bg=BG_SIDEBAR)
        status_wrap.pack(side="left", fill="x", expand=True, padx=(0, px(14)))

        self.status_dot = tk.Label(status_wrap, text="●", font=F_SMALL, bg=BG_SIDEBAR, fg=self.status_dot_color)
        self.status_dot.pack(side="left", padx=(0, px(8)))

        tk.Label(
            status_wrap,
            textvariable=self.status_var,
            font=F_BODY,
            bg=BG_SIDEBAR,
            fg=TEXT_SUB,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        self.import_btn = RoundedButton(
            footer,
            text=self.t("btn_import"),
            command=self._start_import_thread,
            bg=ACCENT,
            hover_bg=ACCENT_HOVER,
            fg="#ffffff",
            font_size=11,
            bold=True,
            height=42,
            min_width=216,
            radius=8,
            pad_x=20,
            parent_bg=BG_SIDEBAR,
        )
        self.import_btn.pack(side="right")

        self.launch_btn = RoundedButton(
            footer,
            text=self.t("btn_launch"),
            command=self._launch_last_script,
            bg=SUCCESS,
            hover_bg=SUCCESS_HOVER,
            fg="#ffffff",
            font_size=11,
            bold=True,
            height=42,
            min_width=130,
            radius=8,
            pad_x=16,
            parent_bg=BG_SIDEBAR,
        )

        self._build_sidebar(sidebar)
        self._build_import_page()
        self._build_tuning_page()
        self._build_log_page()

    def _build_sidebar(self, sidebar: tk.Frame):
        brand = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=px(20), pady=px(20))
        brand.pack(fill="x")

        brand_row = tk.Frame(brand, bg=BG_SIDEBAR)
        brand_row.pack(fill="x")

        tk.Label(
            brand_row,
            text="S",
            font=(UI_FONT, 13, "bold"),
            bg=ACCENT,
            fg="#ffffff",
            width=2,
            pady=px(2),
        ).pack(side="left", padx=(0, px(10)))

        brand_txt = tk.Frame(brand_row, bg=BG_SIDEBAR)
        brand_txt.pack(side="left")
        tk.Label(brand_txt, text="STRATA", font=(UI_FONT, 12, "bold"), bg=BG_SIDEBAR, fg=TEXT_MAIN).pack(anchor="w")
        tk.Label(brand_txt, text="Model Importer", font=F_SMALL, bg=BG_SIDEBAR, fg=TEXT_MUTED).pack(anchor="w")

        # Language Switcher Pill
        lang_wrap = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=px(16))
        lang_wrap.pack(fill="x", pady=(0, px(14)))
        RoundedButton(
            lang_wrap,
            text=self.t("lang_btn"),
            command=self._toggle_language,
            bg=BG_BTN,
            hover_bg=BG_BTN_HOVER,
            fg=TEXT_SUB,
            border_color=BORDER_INPUT,
            font_size=9,
            height=30,
            min_width=200,
            radius=7,
            pad_x=10,
            parent_bg=BG_SIDEBAR,
        ).pack(fill="x")

        tk.Frame(sidebar, bg=BORDER, height=1).pack(fill="x", padx=px(16), pady=(0, px(14)))

        tk.Label(
            sidebar,
            text=self.t("nav_title"),
            font=F_SMALL_BOLD,
            bg=BG_SIDEBAR,
            fg=TEXT_MUTED,
            padx=px(20),
        ).pack(anchor="w", pady=(0, px(6)))

        nav_defs = [
            ("import", "◆", self.t("nav_import")),
            ("tuning", "◈", self.t("nav_tuning")),
            ("logs", "▣", self.t("nav_logs")),
        ]
        for key, icon, label in nav_defs:
            self._create_nav_item(sidebar, key, icon, label)

        tk.Frame(sidebar, bg=BG_SIDEBAR).pack(fill="both", expand=True)

        tk.Frame(sidebar, bg=BORDER, height=1).pack(fill="x", padx=px(16), pady=(0, px(12)))
        checklist = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=px(20), pady=px(2))
        checklist.pack(fill="x", pady=(0, px(10)))

        tk.Label(checklist, text=self.t("side_status_title"), font=F_SMALL_BOLD, bg=BG_SIDEBAR, fg=TEXT_MUTED).pack(anchor="w", pady=(0, px(6)))

        self.side_strata_dot, self.side_strata_lbl = self._create_side_status(checklist, self.t("side_strata"), self.t("not_selected"))
        self.side_model_dot, self.side_model_lbl = self._create_side_status(checklist, self.t("side_model"), self.t("not_selected"))
        self.side_mtp_dot, self.side_mtp_lbl = self._create_side_status(checklist, self.t("side_mtp"), self.t("pending_detect"))
        self.side_tune_dot, self.side_tune_lbl = self._create_side_status(checklist, self.t("side_tune"), self.t("default_off"))

        # Author & GitHub Star block
        tk.Frame(sidebar, bg=BORDER, height=1).pack(fill="x", padx=px(16), pady=(px(4), px(12)))
        gh_box = tk.Frame(sidebar, bg=BG_SIDEBAR, padx=px(16), pady=px(4))
        gh_box.pack(fill="x", pady=(0, px(12)))

        RoundedButton(
            gh_box,
            text=self.t("star_btn"),
            command=lambda: webbrowser.open(GITHUB_REPO_URL),
            bg="#1f1a10",
            hover_bg="#2e2514",
            fg="#fbbf24",
            border_color="#4a3818",
            font_size=9,
            bold=True,
            height=34,
            min_width=200,
            radius=7,
            pad_x=12,
            parent_bg=BG_SIDEBAR,
        ).pack(fill="x")

        links_row = tk.Frame(gh_box, bg=BG_SIDEBAR)
        links_row.pack(fill="x", pady=(px(8), 0))

        self._create_link_label(links_row, self.t("gh_profile"), GITHUB_PROFILE_URL).pack(side="left")
        tk.Label(links_row, text=" · ", font=F_SMALL, bg=BG_SIDEBAR, fg="#475569").pack(side="left")
        self._create_link_label(links_row, self.t("gh_repo"), GITHUB_REPO_URL).pack(side="left")

        tk.Label(
            gh_box,
            text=self.t("offline_note"),
            font=(UI_FONT, 8),
            bg=BG_SIDEBAR,
            fg="#475569",
        ).pack(anchor="w", pady=(px(6), 0))

    def _create_link_label(self, parent, text: str, url: str) -> tk.Label:
        normal_font = (UI_FONT, 9)
        hover_font = (UI_FONT, 9, "underline")
        lbl = tk.Label(
            parent,
            text=text,
            font=normal_font,
            bg=BG_SIDEBAR,
            fg=ACCENT_TEXT,
            cursor="hand2",
        )
        lbl.bind("<Button-1>", lambda _: webbrowser.open(url))
        lbl.bind("<Enter>", lambda _: lbl.configure(font=hover_font, fg="#93c5fd"))
        lbl.bind("<Leave>", lambda _: lbl.configure(font=normal_font, fg=ACCENT_TEXT))
        return lbl

    def _create_side_status(self, parent, title: str, initial: str):
        row = tk.Frame(parent, bg=BG_SIDEBAR)
        row.pack(fill="x", pady=px(3))
        dot = tk.Label(row, text="●", font=(UI_FONT, 8), bg=BG_SIDEBAR, fg=TEXT_MUTED)
        dot.pack(side="left", padx=(0, px(6)))
        tk.Label(row, text=title, font=F_SMALL, bg=BG_SIDEBAR, fg=TEXT_SUB).pack(side="left")
        val = tk.Label(row, text=initial, font=F_SMALL, bg=BG_SIDEBAR, fg=TEXT_MUTED)
        val.pack(side="right")
        return dot, val

    def _create_nav_item(self, parent, key: str, icon: str, text: str):
        outer = tk.Frame(parent, bg=BG_SIDEBAR, padx=px(12), pady=px(3))
        outer.pack(fill="x")

        row = tk.Frame(outer, bg=BG_SIDEBAR, cursor="hand2")
        row.pack(fill="x")

        bar = tk.Frame(row, bg=BG_SIDEBAR, width=px(3))
        bar.pack(side="left", fill="y", pady=px(7))

        inner = tk.Frame(row, bg=BG_SIDEBAR, padx=px(12), pady=px(10))
        inner.pack(side="left", fill="x", expand=True)

        icon_lbl = tk.Label(inner, text=icon, font=(UI_FONT, 10), bg=BG_SIDEBAR, fg=TEXT_SUB, width=2, anchor="center")
        icon_lbl.pack(side="left", padx=(0, px(8)))

        txt_lbl = tk.Label(inner, text=text, font=(UI_FONT, 11, "bold"), bg=BG_SIDEBAR, fg=TEXT_SUB)
        txt_lbl.pack(side="left")

        badge_lbl = tk.Label(inner, text="", font=F_SMALL_BOLD, bg=BG_SIDEBAR, fg=ACCENT_TEXT, padx=px(5))
        badge_lbl.pack(side="right")

        widgets = (row, inner, icon_lbl, txt_lbl, badge_lbl)
        self.nav_items[key] = {
            "row": row,
            "bar": bar,
            "inner": inner,
            "icon": icon_lbl,
            "txt": txt_lbl,
            "badge": badge_lbl,
            "widgets": widgets,
        }

        def on_click(_):
            self._switch_page(key)

        def on_enter(_):
            if self.active_page != key:
                for w in widgets:
                    w.configure(bg=BG_NAV_HOVER)

        def on_leave(_):
            if self.active_page != key:
                for w in widgets:
                    w.configure(bg=BG_SIDEBAR)

        for w in widgets + (bar,):
            w.bind("<Button-1>", on_click)
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)

    def _switch_page(self, key: str):
        self.active_page = key
        for k, frame in self.pages.items():
            if k == key:
                frame.pack(fill="both", expand=True)
            else:
                frame.pack_forget()

        for k, item in self.nav_items.items():
            active = k == key
            bg = BG_NAV_ACTIVE if active else BG_SIDEBAR
            fg = TEXT_MAIN if active else TEXT_SUB
            bar_bg = ACCENT if active else BG_SIDEBAR
            item["bar"].configure(bg=bar_bg)
            for w in item["widgets"]:
                w.configure(bg=bg)
            item["icon"].configure(fg=ACCENT_TEXT if active else TEXT_SUB)
            item["txt"].configure(fg=fg)

    # ── Page 1: Model Import ─────────────────────────────────────────────────
    def _build_import_page(self):
        sa = ScrollableArea(self.content_host, bg=BG_APP)
        self.pages["import"] = sa
        self.scroll_areas["import"] = sa
        root_p = sa.inner

        hdr = tk.Frame(root_p, bg=BG_APP, padx=px(28), pady=px(20))
        hdr.pack(fill="x")
        tk.Label(hdr, text=self.t("import_title"), font=F_PAGE_TITLE, bg=BG_APP, fg=TEXT_MAIN).pack(anchor="w")
        tk.Label(hdr, text=self.t("import_sub"), font=F_BODY, bg=BG_APP, fg=TEXT_MUTED).pack(anchor="w", pady=(px(4), 0))

        # Card 1: Paths
        card1 = self._create_card(root_p, self.t("card_paths"))
        card1.columnconfigure(0, weight=1)

        self.strata_tip_lbl = self._create_path_row(
            card1,
            row=0,
            title=self.t("lbl_strata"),
            tip_var=self.strata_status_var,
            var=self.strata_dir_var,
            buttons=[(self.t("btn_browse_dir"), self._browse_strata_dir)],
        )

        self.model_tip_lbl = self._create_path_row(
            card1,
            row=3,
            title=self.t("lbl_model"),
            tip_var=self.detected_mode_var,
            var=self.model_path_var,
            buttons=[
                (self.t("btn_pick_folder"), self._browse_model_dir),
                (self.t("btn_pick_file"), self._browse_model_file),
            ],
        )

        self.mtp_tip_lbl = self._create_path_row(
            card1,
            row=6,
            title=self.t("lbl_mtp"),
            tip_var=self.mtp_status_var,
            var=self.mtp_file_var,
            buttons=[(self.t("btn_pick_file"), self._browse_mtp_file)],
        )

        # Card 2: Basic Options
        card2 = self._create_card(root_p, self.t("card_opts"))
        card2.columnconfigure(0, weight=1)
        card2.columnconfigure(1, weight=1)

        f_mode = tk.Frame(card2, bg=BG_CARD)
        f_mode.grid(row=0, column=0, sticky="we", padx=(0, px(16)))
        tk.Label(f_mode, text=self.t("lbl_mode"), font=F_LABEL, bg=BG_CARD, fg=TEXT_SUB).pack(anchor="w", pady=(0, px(6)))
        ttk.Combobox(
            f_mode,
            textvariable=self.mode_var,
            values=self.t("modes"),
            state="readonly",
            style="Dark.TCombobox",
            font=F_INPUT,
        ).pack(fill="x")

        f_name = tk.Frame(card2, bg=BG_CARD)
        f_name.grid(row=0, column=1, sticky="we")
        tk.Label(f_name, text=self.t("lbl_name"), font=F_LABEL, bg=BG_CARD, fg=TEXT_SUB).pack(anchor="w", pady=(0, px(6)))
        e_name = self._create_entry(f_name, self.model_name_var)
        e_name.pack(fill="x", ipady=px(7))

        f_ctx = tk.Frame(card2, bg=BG_CARD)
        f_ctx.grid(row=1, column=0, sticky="we", padx=(0, px(16)), pady=(px(16), 0))
        tk.Label(f_ctx, text=self.t("lbl_ctx"), font=F_LABEL, bg=BG_CARD, fg=TEXT_SUB).pack(anchor="w", pady=(0, px(6)))
        ttk.Combobox(
            f_ctx,
            textvariable=self.context_var,
            values=self.t("contexts"),
            state="readonly",
            style="Dark.TCombobox",
            font=F_INPUT,
        ).pack(fill="x")

        f_port = tk.Frame(card2, bg=BG_CARD)
        f_port.grid(row=1, column=1, sticky="we", pady=(px(16), 0))
        tk.Label(f_port, text=self.t("lbl_port"), font=F_LABEL, bg=BG_CARD, fg=TEXT_SUB).pack(anchor="w", pady=(0, px(6)))
        e_port = self._create_entry(f_port, self.port_var, mono=True)
        e_port.pack(fill="x", ipady=px(7))

        tk.Frame(card2, bg=BORDER, height=1).grid(row=2, column=0, columnspan=2, sticky="we", pady=(px(16), px(14)))

        bottom_opts = tk.Frame(card2, bg=BG_CARD)
        bottom_opts.grid(row=3, column=0, columnspan=2, sticky="we")

        ToggleSwitch(bottom_opts, self.repack_var, parent_bg=BG_CARD).pack(side="left", padx=(0, px(10)))
        tk.Label(
            bottom_opts,
            text=self.t("lbl_repack"),
            font=F_BODY,
            bg=BG_CARD,
            fg=TEXT_SUB,
        ).pack(side="left")

        RoundedButton(
            bottom_opts,
            text=self.t("btn_goto_tuning"),
            command=lambda: self._switch_page("tuning"),
            bg=BG_BTN,
            hover_bg=BG_BTN_HOVER,
            fg=ACCENT_TEXT,
            border_color=BORDER_INPUT,
            font_size=9,
            height=34,
            min_width=136,
            radius=7,
            pad_x=14,
            parent_bg=BG_CARD,
        ).pack(side="right")

        tk.Frame(root_p, bg=BG_APP, height=px(20)).pack()

    # ── Page 2: Advanced Tuning (Clean 2-Column Aligned Cards) ───────────────
    def _build_tuning_page(self):
        sa = ScrollableArea(self.content_host, bg=BG_APP)
        self.pages["tuning"] = sa
        self.scroll_areas["tuning"] = sa
        root_p = sa.inner

        hdr = tk.Frame(root_p, bg=BG_APP, padx=px(28), pady=px(20))
        hdr.pack(fill="x")

        hdr_top = tk.Frame(hdr, bg=BG_APP)
        hdr_top.pack(fill="x")
        tk.Label(hdr_top, text=self.t("tuning_title"), font=F_PAGE_TITLE, bg=BG_APP, fg=TEXT_MAIN).pack(side="left")

        RoundedButton(
            hdr_top,
            text=self.t("btn_reset_defaults"),
            command=self._reset_tuning_defaults,
            bg=BG_BTN,
            hover_bg=BG_BTN_HOVER,
            fg=TEXT_SUB,
            border_color=BORDER_INPUT,
            font_size=9,
            height=34,
            min_width=126,
            radius=7,
            pad_x=14,
            parent_bg=BG_APP,
        ).pack(side="right")

        tk.Label(hdr, text=self.t("tuning_sub"), font=F_BODY, bg=BG_APP, fg=TEXT_MUTED).pack(anchor="w", pady=(px(4), 0))

        # Recommended Model Presets Card
        preset_card = self._create_card(root_p, self.t("card_preset"))
        tk.Label(preset_card, text=self.t("lbl_preset_pick"), font=F_LABEL, bg=BG_CARD, fg=TEXT_SUB).pack(anchor="w", pady=(0, px(6)))
        preset_values = [MODEL_PRESETS[k][self.lang] for k in PRESET_KEYS]
        preset_cb = ttk.Combobox(
            preset_card,
            textvariable=self.preset_var,
            values=preset_values,
            state="readonly",
            style="Dark.TCombobox",
            font=F_INPUT,
        )
        preset_cb.pack(fill="x")
        preset_cb.bind("<<ComboboxSelected>>", self._on_preset_selected)
        tk.Label(
            preset_card,
            textvariable=self.preset_note_var,
            font=F_TIP,
            bg=BG_CARD,
            fg=ACCENT_TEXT,
            anchor="w",
            justify="left",
        ).pack(anchor="w", pady=(px(6), 0))

        # Switch Card
        sw_card = self._create_card(root_p, self.t("card_switches"))
        sw_card.columnconfigure(0, weight=1)

        self._create_switch_row(
            sw_card,
            row=0,
            title=self.t("sw_enable_title"),
            desc=self.t("sw_enable_desc"),
            var=self.enable_tuning_var,
        )
        tk.Frame(sw_card, bg=BORDER, height=1).grid(row=1, column=0, columnspan=2, sticky="we", pady=px(12))
        self._create_switch_row(
            sw_card,
            row=2,
            title="fit_max_tokens",
            desc=self.t("sw_fit_desc"),
            var=self.fit_max_tokens_var,
            mono_title=True,
        )

        # Sampling Card (2 columns)
        samp_card = self._create_card(root_p, self.t("card_sampling"))
        self._build_tuning_grid(samp_card, [
            ("temperature", self.t("desc_temp"), self.temp_var),
            ("top_p", self.t("desc_top_p"), self.top_p_var),
            ("top_k", self.t("desc_top_k"), self.top_k_var),
            ("min_p", self.t("desc_min_p"), self.min_p_var),
            ("presence_penalty", self.t("desc_pres"), self.presence_penalty_var),
            ("repetition_penalty", self.t("desc_rep"), self.repetition_penalty_var),
        ])

        # Engine Performance Card (2 columns)
        eng_card = self._create_card(root_p, self.t("card_engine"))
        self._build_tuning_grid(eng_card, [
            ("vram-reserve (MiB)", self.t("desc_vram"), self.vram_reserve_var),
            ("pcie-frac", self.t("desc_pcie"), self.pcie_frac_var),
            ("spec-min-p", self.t("desc_spec"), self.spec_min_p_var),
            ("adapt-every", self.t("desc_a_every"), self.adapt_every_var),
            ("adapt-swaps", self.t("desc_a_swaps"), self.adapt_swaps_var),
            ("adapt-decay", self.t("desc_a_decay"), self.adapt_decay_var),
            ("pool-workers", self.t("desc_pool"), self.pool_workers_var),
        ])

        tk.Frame(root_p, bg=BG_APP, height=px(20)).pack()

    def _create_switch_row(self, parent, row: int, title: str, desc: str, var: tk.BooleanVar, mono_title: bool = False):
        txt_box = tk.Frame(parent, bg=BG_CARD)
        txt_box.grid(row=row, column=0, sticky="we", padx=(0, px(16)))
        tk.Label(
            txt_box,
            text=title,
            font=F_MONO_BOLD if mono_title else F_LABEL,
            bg=BG_CARD,
            fg=TEXT_MAIN,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            txt_box,
            text=desc,
            font=F_TIP,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            anchor="w",
        ).pack(anchor="w", pady=(px(2), 0))

        sw = ToggleSwitch(parent, var, parent_bg=BG_CARD)
        sw.grid(row=row, column=1, sticky="e")

    def _build_tuning_grid(self, parent, fields):
        parent.columnconfigure(0, weight=1)
        parent.columnconfigure(1, weight=1)
        for idx, (key_name, desc, var) in enumerate(fields):
            r, c = divmod(idx, 2)
            cell = tk.Frame(parent, bg=BG_CARD)
            cell.grid(
                row=r,
                column=c,
                sticky="we",
                padx=(0 if c == 0 else px(18), 0),
                pady=(0 if r == 0 else px(14), 0),
            )
            lbl_row = tk.Frame(cell, bg=BG_CARD)
            lbl_row.pack(fill="x", pady=(0, px(5)))
            tk.Label(lbl_row, text=key_name, font=F_MONO_BOLD, bg=BG_CARD, fg=TEXT_SUB).pack(side="left")
            tk.Label(lbl_row, text=desc, font=F_TIP, bg=BG_CARD, fg=TEXT_MUTED).pack(side="right")
            e = self._create_entry(cell, var, mono=True)
            e.pack(fill="x", ipady=px(6))

    def _apply_preset(self, preset_key: str, *, manual: bool = True):
        if preset_key not in MODEL_PRESETS:
            return
        self.current_preset_key = preset_key
        p = MODEL_PRESETS[preset_key]
        self.preset_var.set(p[self.lang])
        self.preset_note_var.set(p[f"note_{self.lang}"])
        self.fit_max_tokens_var.set(bool(p["fit_max_tokens"]))
        self.temp_var.set(p["temp"])
        self.top_p_var.set(p["top_p"])
        self.top_k_var.set(p["top_k"])
        self.min_p_var.set(p["min_p"])
        self.presence_penalty_var.set(p["pres"])
        self.repetition_penalty_var.set(p["rep"])
        self.vram_reserve_var.set(p["vram"])
        self.pcie_frac_var.set(p["pcie"])
        self.spec_min_p_var.set(p["spec"])
        self.adapt_every_var.set(p["a_every"])
        self.adapt_swaps_var.set(p["a_swaps"])
        self.adapt_decay_var.set(p["a_decay"])
        self.pool_workers_var.set(p["pool"])
        if manual:
            self._user_edited_tuning = True

    def _on_preset_selected(self, _=None):
        chosen = self.preset_var.get()
        for k in PRESET_KEYS:
            if MODEL_PRESETS[k][self.lang] == chosen:
                self._apply_preset(k, manual=True)
                break

    def _reset_tuning_defaults(self):
        self._apply_preset(self.current_preset_key, manual=False)
        self._user_edited_tuning = False

    # ── Page 3: Live Logs ────────────────────────────────────────────────────
    def _build_log_page(self):
        page = tk.Frame(self.content_host, bg=BG_APP)
        self.pages["logs"] = page

        hdr = tk.Frame(page, bg=BG_APP, padx=px(28), pady=px(20))
        hdr.pack(fill="x")

        hdr_top = tk.Frame(hdr, bg=BG_APP)
        hdr_top.pack(fill="x")
        tk.Label(hdr_top, text=self.t("logs_title"), font=F_PAGE_TITLE, bg=BG_APP, fg=TEXT_MAIN).pack(side="left")

        btn_group = tk.Frame(hdr_top, bg=BG_APP)
        btn_group.pack(side="right")

        RoundedButton(
            btn_group,
            text=self.t("btn_copy_log"),
            command=self._copy_log,
            bg=BG_BTN,
            hover_bg=BG_BTN_HOVER,
            fg=TEXT_SUB,
            border_color=BORDER_INPUT,
            font_size=9,
            height=34,
            min_width=90,
            radius=7,
            pad_x=12,
            parent_bg=BG_APP,
        ).pack(side="left", padx=(0, px(8)))

        RoundedButton(
            btn_group,
            text=self.t("btn_clear_log"),
            command=self._clear_log,
            bg=BG_BTN,
            hover_bg=BG_BTN_HOVER,
            fg=TEXT_SUB,
            border_color=BORDER_INPUT,
            font_size=9,
            height=34,
            min_width=90,
            radius=7,
            pad_x=12,
            parent_bg=BG_APP,
        ).pack(side="left")

        tk.Label(hdr, text=self.t("logs_sub"), font=F_BODY, bg=BG_APP, fg=TEXT_MUTED).pack(anchor="w", pady=(px(4), 0))

        console_card = tk.Frame(
            page,
            bg=BG_CONSOLE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        console_card.pack(fill="both", expand=True, padx=px(28), pady=(0, px(20)))

        self.log_text = tk.Text(
            console_card,
            wrap="word",
            bg=BG_CONSOLE,
            fg="#cbd5e1",
            insertbackground=TEXT_MAIN,
            selectbackground=ACCENT_SOFT,
            font=F_MONO,
            relief="flat",
            highlightthickness=0,
            padx=px(16),
            pady=px(14),
            spacing1=px(2),
            spacing3=px(2),
        )
        scroll = ttk.Scrollbar(console_card, style="Dark.Vertical.TScrollbar", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True)

        self.log_text.tag_configure("info", foreground="#60a5fa")
        self.log_text.tag_configure("ok", foreground="#34d399")
        self.log_text.tag_configure("warn", foreground="#fbbf24")
        self.log_text.tag_configure("err", foreground="#fb7185")

    # ── Reusable UI Builders ─────────────────────────────────────────────────
    def _create_card(self, parent, title: str | None) -> tk.Frame:
        wrap = tk.Frame(
            parent,
            bg=BG_CARD,
            padx=px(22),
            pady=px(18),
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        wrap.pack(fill="x", padx=px(28), pady=(0, px(16)))
        if title:
            tk.Label(
                wrap,
                text=title,
                font=F_CARD_TITLE,
                bg=BG_CARD,
                fg=TEXT_MAIN,
            ).pack(anchor="w", pady=(0, px(14)))
            body = tk.Frame(wrap, bg=BG_CARD)
            body.pack(fill="x")
            return body
        return wrap

    def _create_entry(self, parent, var: tk.StringVar, mono: bool = False) -> tk.Entry:
        e = tk.Entry(
            parent,
            textvariable=var,
            font=F_MONO if mono else F_INPUT,
            bg=BG_INPUT,
            fg=TEXT_MAIN,
            insertbackground=TEXT_MAIN,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER_INPUT,
            highlightcolor=BORDER_FOCUS,
        )
        _bind_focus_border(e)
        return e

    def _create_path_row(self, parent, row, title, var, buttons, tip_text=None, tip_var=None):
        tk.Label(
            parent,
            text=title,
            font=F_LABEL,
            bg=BG_CARD,
            fg=TEXT_SUB,
        ).grid(row=row, column=0, columnspan=3, sticky="w", pady=(0 if row == 0 else px(14), px(6)))

        entry = self._create_entry(parent, var)
        entry.grid(row=row + 1, column=0, sticky="we", ipady=px(7))

        for idx, (btn_text, btn_cmd) in enumerate(buttons, start=1):
            btn = RoundedButton(
                parent,
                text=btn_text,
                command=btn_cmd,
                bg=BG_BTN,
                hover_bg=BG_BTN_HOVER,
                fg=TEXT_MAIN,
                border_color=BORDER_INPUT,
                font_size=9,
                height=36,
                min_width=92,
                radius=7,
                pad_x=14,
                parent_bg=BG_CARD,
            )
            btn.grid(row=row + 1, column=idx, padx=(px(8), 0))

        lbl_kwargs = dict(font=F_TIP, bg=BG_CARD, fg=TEXT_MUTED)
        tip_lbl = tk.Label(parent, textvariable=tip_var, **lbl_kwargs) if tip_var is not None else tk.Label(parent, text=tip_text or "", **lbl_kwargs)
        tip_lbl.grid(row=row + 2, column=0, columnspan=3, sticky="w", pady=(px(5), 0))
        return tip_lbl

    # ── Native File Pickers & Accurate Live Inspection ───────────────────────
    def _browse_strata_dir(self):
        d = filedialog.askdirectory(
            title=self.t("dlg_strata_title"),
            initialdir=self.strata_dir_var.get() or str(ROOT.parent),
        )
        if d:
            self.strata_dir_var.set(str(Path(d).resolve()))

    def _browse_model_dir(self):
        d = filedialog.askdirectory(
            title=self.t("dlg_model_dir_title"),
            initialdir=self.model_path_var.get() or str(ROOT.parent),
        )
        if d:
            self.model_path_var.set(str(Path(d).resolve()))

    def _browse_model_file(self):
        f = filedialog.askopenfilename(
            title=self.t("dlg_model_file_title"),
            filetypes=[
                ("Model Files (*.gguf, *.strata)", "*.gguf;*.strata"),
                ("GGUF Files", "*.gguf"),
                ("Strata Files", "*.strata"),
                ("All Files", "*.*"),
            ],
            initialdir=self.model_path_var.get() or str(ROOT.parent),
        )
        if f:
            self.model_path_var.set(str(Path(f).resolve()))

    def _browse_mtp_file(self):
        f = filedialog.askopenfilename(
            title=self.t("dlg_mtp_title"),
            filetypes=[("MTP Files (*.gguf, *.strata)", "*.gguf;*.strata"), ("All Files", "*.*")],
            initialdir=self.model_path_var.get() or str(ROOT.parent),
        )
        if f:
            self.mtp_file_var.set(str(Path(f).resolve()))

    def _get_resolved_strata(self) -> tuple[Path | None, Path | None, Path | None]:
        raw = self.strata_dir_var.get().strip().strip('"').strip("'")
        if not raw:
            return None, None, None
        rt, repo = resolve_strata_dirs(Path(raw))
        if not rt:
            return None, None, None
        data_dir = _imp.find_strata_data_dir(rt, repo) if _imp is not None else None
        return rt, repo, data_dir

    def _refresh_all_inspections(self):
        self._refresh_strata_status()
        self._refresh_detected_mode()
        self._refresh_mtp_status()

    def _refresh_strata_status(self):
        raw = self.strata_dir_var.get().strip().strip('"').strip("'")
        if not raw:
            self.strata_status_var.set(self.t("tip_strata_empty"))
            self.strata_tip_lbl.configure(fg=TEXT_MUTED)
            self.side_strata_dot.configure(fg=TEXT_MUTED)
            self.side_strata_lbl.configure(text=self.t("not_selected"), fg=TEXT_MUTED)
            return
        rt, repo, data_dir = self._get_resolved_strata()
        if rt:
            layout = self.t("tip_strata_layout_new") if (repo and rt != repo) else self.t("tip_strata_layout_old")
            extra = self.t("tip_strata_data", name=data_dir.name) if data_dir else ""
            self.strata_status_var.set(self.t("tip_strata_ok", layout=layout, extra=extra))
            self.strata_tip_lbl.configure(fg=SUCCESS)
            self.side_strata_dot.configure(fg=SUCCESS)
            self.side_strata_lbl.configure(text=self.t("ready"), fg=SUCCESS)
        else:
            self.strata_status_var.set(self.t("tip_strata_err"))
            self.strata_tip_lbl.configure(fg=ERROR)
            self.side_strata_dot.configure(fg=ERROR)
            self.side_strata_lbl.configure(text=self.t("invalid_dir"), fg=ERROR)

    def _refresh_detected_mode(self):
        raw = self.model_path_var.get().strip().strip('"').strip("'")
        if not raw:
            self.detected_mode_var.set(self.t("tip_model_empty"))
            self.model_tip_lbl.configure(fg=TEXT_MUTED)
            self.side_model_dot.configure(fg=TEXT_MUTED)
            self.side_model_lbl.configure(text=self.t("not_selected"), fg=TEXT_MUTED)
            return
        p = Path(raw)
        if not p.exists():
            self.detected_mode_var.set(self.t("tip_model_missing"))
            self.model_tip_lbl.configure(fg=ERROR)
            self.side_model_dot.configure(fg=ERROR)
            self.side_model_lbl.configure(text=self.t("not_found"), fg=ERROR)
            return

        if p.is_file():
            ext = p.suffix.lower()
            if ext not in (".gguf", ".strata"):
                self.detected_mode_var.set(self.t("tip_model_bad_ext", ext=ext or "?"))
                self.model_tip_lbl.configure(fg=ERROR)
                self.side_model_dot.configure(fg=ERROR)
                self.side_model_lbl.configure(text=self.t("bad_fmt"), fg=ERROR)
                return
            folder = p.parent
            main_strata = [p] if ext == ".strata" else []
            main_ggufs = [p] if ext == ".gguf" else []
        else:
            folder = p
            main_strata = [
                f for f in sorted(p.glob("*.strata"))
                if not (f.name.lower().endswith("-mtp.strata") or f.name.lower().endswith("-vision.strata"))
            ]
            main_ggufs = [
                f for f in sorted(p.glob("*.gguf"))
                if not (
                    f.name.lower().startswith("mmproj")
                    or "refusal-direction" in f.name.lower()
                    or "-lora-" in f.name.lower()
                    or f.name.lower().startswith("mtp")
                )
            ]

        if not main_strata and not main_ggufs:
            self.detected_mode_var.set(self.t("tip_model_none"))
            self.model_tip_lbl.configure(fg=ERROR)
            self.side_model_dot.configure(fg=ERROR)
            self.side_model_lbl.configure(text=self.t("no_model"), fg=ERROR)
            return

        rt, _, _ = self._get_resolved_strata()
        has_mmproj = any(folder.glob("mmproj*.gguf")) or any(folder.glob("*mmproj*.gguf"))
        vision_note = self.t("note_vision") if has_mmproj else ""

        mode = None
        if main_strata:
            mode = "qwen4_strata"
        elif _imp is not None and rt is not None:
            try:
                mode = _imp.detect_model_mode(p, rt)
            except Exception:
                mode = None

        if mode is None:
            sample_names = " ".join([f.name.lower() for f in main_ggufs] + [folder.name.lower()])
            if "nemochonk" in sample_names:
                mode = "nemochonk_gguf"
            elif "qwen4" in sample_names or "35b-a3b" in sample_names or "35b_a3b" in sample_names:
                mode = "qwen4_gguf"
            else:
                mode = "gguf"

        if mode == "qwen4_strata":
            self.detected_mode_var.set(self.t("tip_model_strata", name=main_strata[0].name))
            self.model_tip_lbl.configure(fg=WARN)
            self.side_model_dot.configure(fg=WARN)
            self.side_model_lbl.configure(text="Qwen4 .strata", fg=WARN)
            if not self._user_edited_tuning:
                self._apply_preset("qwen4_thinking", manual=False)
        elif mode == "nemochonk_gguf":
            shard_note = self.t("note_shards", n=len(main_ggufs)) if len(main_ggufs) > 1 else ""
            self.detected_mode_var.set(self.t("tip_model_nemochonk", shards=shard_note, vision=vision_note))
            self.model_tip_lbl.configure(fg=SUCCESS)
            self.side_model_dot.configure(fg=SUCCESS)
            self.side_model_lbl.configure(text="NemoChonk", fg=SUCCESS)
            if not self._user_edited_tuning:
                self._apply_preset("nemochonk", manual=False)
        elif mode == "qwen4_gguf":
            shard_note = self.t("note_shards", n=len(main_ggufs)) if len(main_ggufs) > 1 else ""
            self.detected_mode_var.set(self.t("tip_model_qwen4_gguf", shards=shard_note, vision=vision_note))
            self.model_tip_lbl.configure(fg=SUCCESS)
            self.side_model_dot.configure(fg=SUCCESS)
            self.side_model_lbl.configure(text="Qwen4 GGUF", fg=SUCCESS)
            if not self._user_edited_tuning:
                self._apply_preset("qwen4_thinking", manual=False)
        else:
            shard_note = self.t("note_shards", n=len(main_ggufs)) if len(main_ggufs) > 1 else ""
            self.detected_mode_var.set(self.t("tip_model_flash", shards=shard_note, vision=vision_note))
            self.model_tip_lbl.configure(fg=ACCENT_TEXT)
            self.side_model_dot.configure(fg=ACCENT_TEXT)
            self.side_model_lbl.configure(text="Flash-Next", fg=ACCENT_TEXT)
            if not self._user_edited_tuning:
                self._apply_preset("flash_thinking", manual=False)

    def _refresh_mtp_status(self):
        custom = self.mtp_file_var.get().strip().strip('"').strip("'")
        if custom:
            cp = Path(custom)
            if cp.is_file():
                self.mtp_status_var.set(self.t("tip_mtp_manual_ok", name=cp.name))
                self.mtp_tip_lbl.configure(fg=SUCCESS)
                self.side_mtp_dot.configure(fg=SUCCESS)
                self.side_mtp_lbl.configure(text=self.t("specified"), fg=SUCCESS)
            else:
                self.mtp_status_var.set(self.t("tip_mtp_manual_err"))
                self.mtp_tip_lbl.configure(fg=ERROR)
                self.side_mtp_dot.configure(fg=ERROR)
                self.side_mtp_lbl.configure(text=self.t("not_found"), fg=ERROR)
            return

        rt, _, data_dir = self._get_resolved_strata()
        model_raw = self.model_path_var.get().strip().strip('"').strip("'")
        model_p = Path(model_raw) if model_raw else None
        model_dir = (model_p.parent if (model_p and model_p.is_file()) else model_p) if (model_p and model_p.exists()) else None

        if model_dir:
            strata_mtp = next(iter(sorted(model_dir.glob("*MTP*.strata")) or sorted(model_dir.glob("*mtp*.strata"))), None)
            if strata_mtp:
                self.mtp_status_var.set(self.t("tip_mtp_strata", name=strata_mtp.name))
                self.mtp_tip_lbl.configure(fg=SUCCESS)
                self.side_mtp_dot.configure(fg=SUCCESS)
                self.side_mtp_lbl.configure(text=self.t("auto_detected"), fg=SUCCESS)
                return

        if data_dir and data_dir.is_dir():
            dflash_packs = sorted((data_dir / "dflash2").glob("*.pack")) if (data_dir / "dflash2").is_dir() else []
            mtp_rt = data_dir / "mtp" / "rt"
            has_rt = mtp_rt.is_dir() and any(mtp_rt.iterdir())
            if dflash_packs and has_rt:
                self.mtp_status_var.set(self.t("tip_mtp_both", name=dflash_packs[0].name))
                self.mtp_tip_lbl.configure(fg=SUCCESS)
                self.side_mtp_dot.configure(fg=SUCCESS)
                self.side_mtp_lbl.configure(text="DFlash2+MTP", fg=SUCCESS)
                return
            if dflash_packs:
                self.mtp_status_var.set(self.t("tip_mtp_dflash", name=dflash_packs[0].name))
                self.mtp_tip_lbl.configure(fg=SUCCESS)
                self.side_mtp_dot.configure(fg=SUCCESS)
                self.side_mtp_lbl.configure(text="DFlash2", fg=SUCCESS)
                return
            if has_rt:
                self.mtp_status_var.set(self.t("tip_mtp_rt", path=str(mtp_rt)))
                self.mtp_tip_lbl.configure(fg=SUCCESS)
                self.side_mtp_dot.configure(fg=SUCCESS)
                self.side_mtp_lbl.configure(text=self.t("mtp_rt_ready"), fg=SUCCESS)
                return

        search_dirs = []
        if model_dir:
            search_dirs.extend([model_dir, model_dir / "strata"])
        if data_dir:
            search_dirs.append(data_dir / "mtp")
        for sd in search_dirs:
            if sd.is_dir():
                found = sorted(sd.glob("mtp*.gguf")) + sorted(sd.glob("*mtp*.gguf"))
                if found:
                    self.mtp_status_var.set(self.t("tip_mtp_gguf", name=found[0].name))
                    self.mtp_tip_lbl.configure(fg=ACCENT_TEXT)
                    self.side_mtp_dot.configure(fg=ACCENT_TEXT)
                    self.side_mtp_lbl.configure(text=self.t("auto_compile"), fg=ACCENT_TEXT)
                    return

        if rt or model_dir:
            self.mtp_status_var.set(self.t("tip_mtp_none"))
            self.mtp_tip_lbl.configure(fg=WARN)
            self.side_mtp_dot.configure(fg=WARN)
            self.side_mtp_lbl.configure(text=self.t("not_detected"), fg=WARN)
        else:
            self.mtp_status_var.set(self.t("tip_mtp_empty"))
            self.mtp_tip_lbl.configure(fg=TEXT_MUTED)
            self.side_mtp_dot.configure(fg=TEXT_MUTED)
            self.side_mtp_lbl.configure(text=self.t("pending_detect"), fg=TEXT_MUTED)

    def _refresh_tuning_indicator(self):
        on = bool(self.enable_tuning_var.get())
        self.nav_items["tuning"]["badge"].configure(text="ON" if on else "")
        self.side_tune_dot.configure(fg=ACCENT_TEXT if on else TEXT_MUTED)
        self.side_tune_lbl.configure(
            text=self.t("enabled") if on else self.t("default_off"),
            fg=ACCENT_TEXT if on else TEXT_MUTED,
        )

    # ── Logging & Execution ──────────────────────────────────────────────────
    def _clear_log(self):
        self.log_text.delete("1.0", "end")

    def _copy_log(self):
        content = self.log_text.get("1.0", "end").strip()
        if content:
            self.root.clipboard_clear()
            self.root.clipboard_append(content)
            self._set_status(self.t("status_copied"), SUCCESS)

    def _append_log_ui(self, msg: str):
        tag = None
        low = msg.lower()
        if any(k in msg for k in ("✅", "✔", "🎉", "Launcher created:", "🚀")):
            tag = "ok"
        elif any(k in msg for k in ("❌", "[Error]", "[Exception]", "Traceback", "error:")):
            tag = "err"
        elif any(k in low for k in ("warn", "⚠", "skip")):
            tag = "warn"
        elif msg.startswith("->") or msg.startswith("[") or msg.startswith("==="):
            tag = "info"

        if tag:
            self.log_text.insert("end", msg + "\n", tag)
        else:
            self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")

    def log(self, msg: str):
        self.root.after(0, self._append_log_ui, msg)

    def _set_status(self, text: str, dot_color: str = ACCENT_TEXT):
        self.status_dot_color = dot_color

        def _apply():
            self.status_var.set(text)
            if self.status_dot.winfo_exists():
                self.status_dot.configure(fg=dot_color)

        self.root.after(0, _apply)

    def _launch_last_script(self):
        if not self.last_launcher or not Path(self.last_launcher).is_file():
            return
        try:
            if sys.platform == "win32":
                os.startfile(self.last_launcher)
            else:
                subprocess.Popen(["bash", self.last_launcher], cwd=str(Path(self.last_launcher).parent))
        except Exception as e:
            messagebox.showerror(self.t("err_launch_title"), str(e))

    def _start_import_thread(self):
        if self.is_running:
            return

        strata_dir = Path(self.strata_dir_var.get().strip().strip('"').strip("'"))
        model_path = Path(self.model_path_var.get().strip().strip('"').strip("'"))

        if not is_valid_strata_dir(strata_dir):
            self._switch_page("import")
            messagebox.showerror(self.t("err_path_title"), self.t("err_strata_msg", path=strata_dir))
            return

        if not model_path.exists():
            self._switch_page("import")
            messagebox.showerror(self.t("err_path_title"), self.t("err_model_msg", path=model_path))
            return

        self.is_running = True
        self.last_launcher = None
        self.launch_btn.pack_forget()
        self.import_btn.set_disabled(True)
        self.import_btn.set_text(self.t("btn_importing"))
        self._set_status(self.t("status_running"), WARN)
        self.log_text.delete("1.0", "end")
        self._switch_page("logs")

        threading.Thread(target=self._run_import, daemon=True).start()

    def _run_import(self):
        try:
            strata_dir = Path(self.strata_dir_var.get().strip().strip('"').strip("'")).resolve()
            model_path = Path(self.model_path_var.get().strip().strip('"').strip("'")).resolve()
            tag = self.model_name_var.get().strip()

            m = re.search(r"(\d+)", self.context_var.get())
            ctx = int(m.group(1)) if m else 131072

            try:
                port = int(self.port_var.get().strip())
            except ValueError:
                port = 8080

            self.log(f"-> Strata Dir: {strata_dir}")
            self.log(f"-> Model Path: {model_path}")
            self.log(f"-> Context: {ctx} tokens, Port: {port}")

            mode_label = self.mode_var.get()
            if ".strata" in mode_label:
                cli_mode = "qwen4_strata"
            elif "NemoChonk" in mode_label:
                cli_mode = "nemochonk_gguf"
            elif "Qwen4-35B-A3B (GGUF" in mode_label:
                cli_mode = "qwen4_gguf"
            elif "GGUF" in mode_label:
                cli_mode = "gguf"
            else:
                cli_mode = "auto"

            cmd = [
                sys.executable,
                str(ROOT / "importer.py"),
                "--strata-dir", str(strata_dir),
                "--model-path", str(model_path),
                "--mode", cli_mode,
                "--context", str(ctx),
                "--port", str(port),
            ]
            if tag:
                cmd.extend(["--name", tag])
            if self.repack_var.get():
                cmd.append("--repack")
            mtp_custom = self.mtp_file_var.get().strip().strip('"').strip("'")
            if mtp_custom:
                cmd.extend(["--mtp-file", mtp_custom])

            if self.enable_tuning_var.get():
                cmd.append("--fit-max-tokens" if self.fit_max_tokens_var.get() else "--no-fit-max-tokens")
                for flag, var in (
                    ("--temperature", self.temp_var),
                    ("--top-p", self.top_p_var),
                    ("--top-k", self.top_k_var),
                    ("--min-p", self.min_p_var),
                    ("--presence-penalty", self.presence_penalty_var),
                    ("--repetition-penalty", self.repetition_penalty_var),
                    ("--vram-reserve-mib", self.vram_reserve_var),
                    ("--pcie-frac", self.pcie_frac_var),
                    ("--spec-min-p", self.spec_min_p_var),
                    ("--pool-workers", self.pool_workers_var),
                    ("--adapt-every", self.adapt_every_var),
                    ("--adapt-swaps", self.adapt_swaps_var),
                    ("--adapt-decay", self.adapt_decay_var),
                ):
                    val = var.get().strip()
                    if val:
                        cmd.extend([flag, val])

            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=str(ROOT),
            )

            created_launcher = None
            for line in proc.stdout:
                line_str = line.rstrip()
                self.log(line_str)
                if "Launcher created:" in line_str:
                    m_l = re.search(r"Launcher created:\s*(.*)", line_str)
                    if m_l:
                        created_launcher = m_l.group(1).strip()

            proc.wait()

            if proc.returncode == 0:
                self.last_launcher = created_launcher
                self._set_status(self.t("status_done"), SUCCESS)
                self.log("\n========================================================")
                self.log("✅ Done! Launcher script is ready.")
                if created_launcher:
                    self.log(f"🚀 Launcher: {created_launcher}")
                self.log("========================================================")

                def _on_success():
                    if created_launcher and Path(created_launcher).is_file():
                        self.launch_btn.pack(side="right", padx=(0, px(10)))
                    resp = messagebox.askyesno(
                        self.t("ok_title"),
                        self.t("ok_msg", path=created_launcher or "run-<name>.bat"),
                    )
                    if resp:
                        self._launch_last_script()

                self.root.after(0, _on_success)
            else:
                self._set_status(self.t("status_fail"), ERROR)
                self.root.after(0, lambda: messagebox.showerror(self.t("fail_title"), self.t("fail_msg")))

        except Exception as e:
            self._set_status(f"Error: {e}", ERROR)
            self.log(f"[Exception] {e}")
            self.root.after(0, lambda err=str(e): messagebox.showerror(self.t("exc_title"), err))
        finally:
            def _reset_btn():
                self.is_running = False
                self.import_btn.set_disabled(False)
                self.import_btn.set_text(self.t("btn_import"))

            self.root.after(0, _reset_btn)


def main():
    root = tk.Tk()
    StrataImporterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
