# Strata Universal Model Importer / Strata 通用模型导入与适配工具
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


def sanitize_name(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]", "_", name.strip().lower())
    return re.sub(r"_+", "_", s).strip("_")


def resolve_strata_dirs(selected_dir: Path) -> tuple[Path | None, Path | None]:
    """Resolve (runtime_dir, repo_root) for both Strata >= 0.2.16 (terminal/ layout) and legacy layouts.

    Returns (None, None) if selected_dir is not a valid Strata directory.
    """
    if not selected_dir or not selected_dir.is_dir():
        return None, None
    selected_dir = selected_dir.resolve()

    # 1. Strata >= 0.2.16 checkout root: tools/iq_pack.py lives in <root>/terminal/tools/iq_pack.py
    term_dir = selected_dir / "terminal"
    if (term_dir / "tools" / "iq_pack.py").is_file():
        return term_dir, selected_dir

    # 2. Direct runtime directory: either legacy checkout (< 0.2.16) or user picked <root>/terminal directly
    if (selected_dir / "tools" / "iq_pack.py").is_file():
        if selected_dir.name.lower() == "terminal" and (
            (selected_dir.parent / "START-HERE.bat").is_file()
            or (selected_dir.parent / "setup.sh").is_file()
            or (selected_dir.parent / "engine" / "CMakeLists.txt").is_file()
        ):
            return selected_dir, selected_dir.parent
        return selected_dir, selected_dir

    return None, None


def find_strata_python(runtime_dir: Path, repo_root: Path | None = None) -> Path:
    # 1. Bundled Python in terminal archive
    bundled_py = runtime_dir / "python" / "python.exe"
    if bundled_py.is_file():
        return bundled_py
    # 2. venv in runtime_dir
    for cand in (
        runtime_dir / ".venv" / "Scripts" / "python.exe",
        runtime_dir / ".venv" / "bin" / "python",
    ):
        if cand.is_file():
            return cand
    # 3. Legacy venv in repo_root if different
    if repo_root and repo_root != runtime_dir:
        for cand in (
            repo_root / ".venv" / "Scripts" / "python.exe",
            repo_root / ".venv" / "bin" / "python",
        ):
            if cand.is_file():
                return cand
    # 4. Current running python
    return Path(sys.executable)


def find_strata_data_dir(runtime_dir: Path, repo_root: Path | None = None) -> Path:
    # 1. Check settings.json (Windows APPDATA or Linux/macOS XDG_CONFIG_HOME)
    settings_candidates = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        settings_candidates.append(Path(appdata) / "Strata" / "settings.json")
    xdg = os.environ.get("XDG_CONFIG_HOME")
    settings_candidates.append((Path(xdg) if xdg else Path.home() / ".config") / "strata" / "settings.json")

    for cfg in settings_candidates:
        if cfg.is_file():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                if data.get("data_dir") and Path(data["data_dir"]).is_dir():
                    return Path(data["data_dir"]).resolve()
            except Exception:
                pass

    # 2. Sibling Strata-data next to repo_root (matches Strata setup.py's strata_folder().parent / "Strata-data")
    base = repo_root or runtime_dir
    for cand in (
        base.parent / "Strata-data",
        base / "Strata-data",
        runtime_dir.parent / "Strata-data",
        runtime_dir / "Strata-data",
    ):
        if cand.is_dir():
            return cand.resolve()

    # 3. Fallback to runtime_dir/data
    return (runtime_dir / "data").resolve()


def inspect_model_path(model_path: Path, strata_dir: Path):
    sys.path.insert(0, str(strata_dir / "tools"))
    try:
        import gguf_reader as G
    except Exception as e:
        print(f"[Error] Failed to load gguf_reader from {strata_dir / 'tools'}: {e}")
        sys.exit(1)

    if model_path.is_file():
        candidates = [model_path]
        parent = model_path.parent
    else:
        candidates = list(model_path.glob("*.gguf"))
        parent = model_path

    valid_models = []
    for f in candidates:
        name_lower = f.name.lower()
        if name_lower.startswith("mmproj") or "refusal-direction" in name_lower or "-lora-" in name_lower:
            continue
        try:
            gf = G.GGUFFile(f)
            arch = gf.metadata.get("general.architecture", "")
            if arch in ("controlvector", "clip"):
                continue
            valid_models.append((f, gf))
        except Exception:
            continue

    if not valid_models:
        print(f"[Error] No valid model GGUF found in: {model_path}")
        sys.exit(1)

    shard1 = None
    shard2 = None
    for f, gf in valid_models:
        if "-00001-of-" in f.name:
            shard1 = (f, gf)
            m = re.search(r"-(00001)-of-(\d{5})\.gguf$", f.name)
            if m:
                total = int(m.group(2))
                s2_name = f.name[: m.start()] + f"-00002-of-{total:05d}.gguf"
                s2_path = parent / s2_name
                if s2_path.exists():
                    try:
                        shard2 = (s2_path, G.GGUFFile(s2_path))
                    except Exception:
                        pass
            break

    if not shard1:
        shard1 = valid_models[0]

    return shard1, shard2, parent


# Long vendor / series prefixes are dropped from auto-generated tags so the tag stays
# readable. Edit this list to match your own naming scheme (an empty tuple keeps all).
#
# The default entry covers SC117's abliterated GSQ-RCO builds:
# https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF
_TAG_VENDOR_PREFIXES: tuple[str, ...] = (
    r"Qwen3\.8-Flash-Next-GSQ-RCO-",
)


def _is_auxiliary_strata(name: str) -> bool:
    low = name.lower()
    return low.endswith("-mtp.strata") or low.endswith("-vision.strata") or low in ("mtp.strata", "vision.strata")


def detect_model_mode(target: Path, runtime_dir: Path | None = None) -> str:
    """Auto-detect model format:
    - 'qwen4_strata'   : Qwen4-35B-A3B .strata native container
    - 'qwen4_gguf'     : Qwen4-35B-A3B GGUF (qwen4exp with 40/41 blocks or 256 experts, e.g. Unsloth/SC117)
    - 'nemochonk_gguf' : Mistral 5 NemoChonk GGUF (general.architecture == 'nemochonk')
    - 'gguf'           : Flash-Next 125B / standard GGUF (native pack)
    """
    if not target.exists():
        return "gguf"
    if target.is_file():
        if target.suffix.lower() == ".strata":
            return "qwen4_strata"
    else:
        main_strata = [f for f in target.glob("*.strata") if not _is_auxiliary_strata(f.name)]
        if main_strata:
            return "qwen4_strata"

    # Inspect GGUF header to distinguish NemoChonk, Qwen4-35B-A3B (q4_lite: 40/41 layers, 256 experts), and Flash-Next
    if runtime_dir and (runtime_dir / "tools" / "gguf_reader.py").is_file():
        if str(runtime_dir / "tools") not in sys.path:
            sys.path.insert(0, str(runtime_dir / "tools"))
        try:
            import gguf_reader as G
            cands = [target] if target.is_file() else sorted(target.glob("*-00001-of-*.gguf")) or sorted(target.glob("*.gguf"))
            for f in cands:
                low = f.name.lower()
                if low.startswith("mmproj") or "refusal-direction" in low or "-lora-" in low:
                    continue
                gf = G.GGUFFile(f)
                arch = gf.metadata.get("general.architecture", "")
                if arch == "nemochonk":
                    return "nemochonk_gguf"
                if arch == "qwen4exp":
                    blocks = gf.metadata.get("qwen4exp.block_count")
                    experts = gf.metadata.get("qwen4exp.expert_count")
                    if blocks in (40, 41) or experts == 256:
                        return "qwen4_gguf"
                    return "gguf"
        except Exception:
            pass
    return "gguf"


def inspect_strata_model_path(model_path: Path):
    """Inspect a .strata model file or directory for main .strata, PLE .gguf, MTP .strata, Vision .strata, Loop .safetensors."""
    if model_path.is_file():
        main_file = model_path
        folder = model_path.parent
    else:
        folder = model_path
        cands = sorted(f for f in folder.glob("*.strata") if not _is_auxiliary_strata(f.name))
        if not cands:
            print(f"[Error] No main .strata model file found in: {model_path}")
            sys.exit(1)
        main_file = cands[0]

    # PLE table: look for standard .gguf only (ignore malformed extensions)
    ple_file = None
    for pat in ("*PLE*.gguf", "*ple*.gguf", "*.gguf"):
        found = sorted(f for f in folder.glob(pat) if not f.name.lower().startswith("mmproj"))
        if found:
            ple_file = found[0]
            break

    mtp_file = next(iter(sorted(folder.glob("*MTP*.strata")) or sorted(folder.glob("*mtp*.strata"))), None)
    vision_file = next(iter(sorted(folder.glob("*Vision*.strata")) or sorted(folder.glob("*vision*.strata"))), None)
    loop_file = next(iter(sorted(folder.glob("*Loop*.safetensors")) or sorted(folder.glob("*loop*.safetensors"))), None)

    return {
        "main": main_file,
        "folder": folder,
        "ple": ple_file,
        "mtp": mtp_file,
        "vision": vision_file,
        "loop": loop_file,
    }


def _prepare_qwen4_tokenizer(runtime_dir: Path, model_folder: Path, pack_dir: Path, data_dir: Path) -> Path:
    """Ensure <pack_dir>/tokenizer/ has vocab.json + chat_template.jinja for Qwen4-35B-A3B."""
    tok_out = pack_dir / "tokenizer"
    if (tok_out / "vocab.json").is_file() and (tok_out / "chat_template.jinja").is_file():
        print(f"  [ok] Existing tokenizer found: {tok_out}")
        return tok_out

    raw_dir = pack_dir / "tokenizer-hf"
    raw_dir.mkdir(parents=True, exist_ok=True)
    shipped_dir = runtime_dir / "tests" / "data" / "qwen4"

    # Search existing local copies of the 4 HF tokenizer files
    search_dirs = [
        raw_dir,
        model_folder / "tokenizer",
        model_folder,
        data_dir / "models" / "qwen4-35b-a3b" / "tokenizer",
        data_dir / "models" / "qwen4-35b-a3b",
    ]
    if (data_dir / "packs").is_dir():
        for p in (data_dir / "packs").glob("*/tokenizer-hf"):
            search_dirs.append(p)

    required = ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "generation_config.json")
    for fname in required:
        dst = raw_dir / fname
        if dst.is_file() and dst.stat().st_size > 0:
            continue
        found = next((d / fname for d in search_dirs if (d / fname).is_file() and (d / fname).stat().st_size > 0), None)
        if found is None and fname != "tokenizer.json" and (shipped_dir / fname).is_file():
            found = shipped_dir / fname
        if found is not None:
            if found.resolve() != dst.resolve():
                shutil.copyfile(found, dst)
            continue
        # Last resort for tokenizer.json: fetch the 13 MB HF file once
        if fname == "tokenizer.json":
            urls = [
                "https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/main/tokenizer/tokenizer.json",
                "https://huggingface.co/Qwen/Qwen4-35B-A3B/resolve/main/tokenizer.json",
            ]
            hf_ep = os.environ.get("HF_ENDPOINT", "").rstrip("/")
            if hf_ep:
                urls = [u.replace("https://huggingface.co", hf_ep) for u in urls] + urls
            downloaded = False
            for url in urls:
                try:
                    print(f"  Downloading {fname} from {url} ...")
                    req = urllib.request.Request(url, headers={"User-Agent": "Strata-Model-Importer"})
                    with urllib.request.urlopen(req, timeout=60) as resp, open(dst, "wb") as out_f:
                        shutil.copyfileobj(resp, out_f)
                    if dst.is_file() and dst.stat().st_size > 1_000_000:
                        downloaded = True
                        break
                except Exception as exc:
                    print(f"  [Warning] Could not fetch {fname} from {url}: {exc}")
            if not downloaded:
                print(f"  [Warning] Missing {fname}. Put tokenizer.json beside your .strata file and re-run.")
                return tok_out

    # Convert HF tokenizer into Strata's tokenizer/ format
    if str(runtime_dir / "tools") not in sys.path:
        sys.path.insert(0, str(runtime_dir / "tools"))
    try:
        import strata_tokenizer
        strata_tokenizer.extract_hf(raw_dir, pack_dir, pre="qwen35")
        if (tok_out / "vocab.json").is_file():
            print(f"  [ok] Qwen4 tokenizer prepared: {tok_out}")
    except Exception as exc:
        print(f"  [Warning] Tokenizer conversion failed: {exc}")
    return tok_out


def _ensure_qwen4_engine(runtime_dir: Path) -> str:
    """Ensure the strata-q4-lite shape engine component is installed, returning its component reference."""
    if str(runtime_dir) not in sys.path:
        sys.path.insert(0, str(runtime_dir))
    exe_ref = "component:strata-q4-lite/strata-q4-lite"
    try:
        from strata_control import engine_component as ec, qwen4_family, shape_engine
        from strata_cli import update_cmd
        exe_ref = qwen4_family.exe_reference("Balanced", "cuda")
        if qwen4_family.engine_has_program() is True:
            print("  [ok] Shape engine strata-q4-lite is already installed.")
            return exe_ref
        print("  [Engine] strata-q4-lite engine component not installed yet; fetching from Strata signed feed...")
        feed_url = os.environ.get("STRATA_UPDATE_FEED") or update_cmd._feed_source(
            argparse.Namespace(feed=None), ec.components_dir()
        )
        res = shape_engine.ensure("q4_lite", feed_url, title="Qwen4-35B-A3B", emit=lambda m: print(f"  [Engine] {m}"))
        if res is not None:
            print(f"  [ok] Shape engine installed: {res}")
        else:
            print("  [Warning] Could not download strata-q4-lite automatically. Run `strata update` or install it in Strata before launching.")
    except Exception as exc:
        print(f"  [Warning] Could not check/fetch strata-q4-lite engine ({exc}); using {exe_ref}.")
    return exe_ref


def _write_launchers(runtime_dir: Path, python_exe: Path, config_path: Path, tag: str, port: int):
    server_py = runtime_dir / "serve" / "server.py"
    if os.name == "nt":
        bat_path = runtime_dir / f"run-{tag}.bat"
        bat_lines = [
            "@echo off",
            f"title Strata Model: {tag}",
            f'cd /d "{runtime_dir}"',
            f'"{python_exe}" "{server_py}" --engine strata --config "{config_path}" --port {port} --open',
            "if errorlevel 1 pause",
        ]
        bat_bytes = "\r\n".join(bat_lines).encode("utf-8")
        with open(bat_path, "wb") as f:
            f.write(bat_bytes + b"\r\n")
        print(f"  [ok] Launcher created: {bat_path}")

        local_bat = Path(__file__).resolve().parent / f"run-{tag}.bat"
        with open(local_bat, "wb") as f:
            f.write(bat_bytes + b"\r\n")
        print(f"  [ok] Shortcut created in importer folder: {local_bat.name}")
    else:
        sh_path = runtime_dir / f"run-{tag}.sh"
        sh_lines = [
            "#!/bin/sh",
            f'cd "{runtime_dir}"',
            f'"{python_exe}" "{server_py}" --engine strata --config "{config_path}" --port {port} --open',
        ]
        sh_path.write_text("\n".join(sh_lines) + "\n", encoding="utf-8")
        sh_path.chmod(0o755)
        print(f"  [ok] Launcher created: {sh_path}")


def _import_qwen4_strata_model(
    runtime_dir: Path,
    repo_root: Path,
    model_path: Path,
    data_dir: Path,
    python_exe: Path,
    custom_tag: str | None = None,
    context_length: int = 131072,
    port: int = 8080,
    mtp_file_override: Path | None = None,
    tuning: dict | None = None,
) -> bool:
    info = inspect_strata_model_path(model_path)
    main_file: Path = info["main"]
    folder: Path = info["folder"]
    ple_file: Path | None = info["ple"]
    mtp_file: Path | None = mtp_file_override if (mtp_file_override and mtp_file_override.is_file()) else info["mtp"]
    vision_file: Path | None = info["vision"]
    loop_file: Path | None = info["loop"]

    print(f"  Model Mode     : Qwen4-35B-A3B (.strata native container)")
    print(f"  Main .strata   : {main_file.name}")
    if ple_file:
        print(f"  PLE Table      : {ple_file.name}")
    else:
        print("  [Warning] No PLE table (*PLE*.gguf) found beside .strata file.")
    if mtp_file:
        print(f"  MTP Sidecar    : {mtp_file.name}")
    if vision_file:
        print(f"  Vision Shard   : {vision_file.name} (note: strata-q4-lite vision support is controlled by engine readiness)")
    if loop_file:
        print(f"  Loop Adapter   : {loop_file.name}")

    if custom_tag:
        tag = sanitize_name(custom_tag)
    else:
        tag = sanitize_name(main_file.stem) or "qwen4_custom"

    pack_dir = data_dir / "packs" / tag
    print(f"  Model Tag      : {tag}")
    print(f"  Tokenizer Pack : {pack_dir}")

    # Step 1: Ensure strata-q4-lite engine + prepare tokenizer (no iq_pack needed!)
    print("\n[Step 1/3] Checking Qwen4 engine & preparing tokenizer...")
    exe_ref = _ensure_qwen4_engine(runtime_dir)
    pack_dir.mkdir(parents=True, exist_ok=True)
    tok_dir = _prepare_qwen4_tokenizer(runtime_dir, folder, pack_dir, data_dir)

    # Infer Qwen4 .strata tier (Compact / Balanced / Ultra) so Strata's serve/qwen4_kind.is_strata_build()
    # recognizes the config, enables MTP (--mtp ... --spec 2), and applies Windows WDDM --vram-reserve 1536.
    low_name = main_file.name.lower()
    inferred_tier = "Ultra" if "ultra" in low_name else ("Compact" if "compact" in low_name else "Balanced")

    # Step 2: Generate Qwen4 .strata config JSON
    print("\n[Step 2/3] Generating Qwen4-35B-A3B launch configuration...")
    if str(runtime_dir) not in sys.path:
        sys.path.insert(0, str(runtime_dir))
    try:
        from strata_control import qwen4_family, qwen4_fit
        clamped_ctx = qwen4_fit.clamp_context(None, context_length)
        args = qwen4_family.engine_args(main_file, ple=ple_file, loop=loop_file, vision=vision_file, ctx=clamped_ctx, backend="cuda")
        arch_str = qwen4_family.ARCH
        model_name_val = qwen4_family.model_key(inferred_tier)
        allowed_serve_flags = set(qwen4_family.STRATA_SERVE_FLAGS.keys()) - set(qwen4_family.STRATA_SERVE_GATED)
    except Exception:
        clamped_ctx = context_length
        args = ["--model", str(main_file)]
        if ple_file:
            args.extend(["--ple-gguf", str(ple_file)])
        args.extend(["--max-ctx", str(clamped_ctx)])
        arch_str = "qwen4exp_q4_lite"
        model_name_val = f"qwen4-35b-a3b-{inferred_tier.lower()}"
        allowed_serve_flags = {"--model", "--ple-gguf", "--max-ctx", "--device", "--gpu", "--chunk", "--vram-budget", "--vram-reserve"}

    # Inherit lib_dirs (CUDA 13 DLLs) from existing strata-*.json if present
    lib_dirs: list[str] = []
    for cand_json in runtime_dir.glob("strata-*.json"):
        if cand_json.name.endswith(".bak") or "component" in cand_json.name:
            continue
        try:
            old_cfg = json.loads(cand_json.read_text(encoding="utf-8"))
            if old_cfg.get("lib_dirs"):
                lib_dirs = list(old_cfg["lib_dirs"])
                break
        except Exception:
            continue

    cfg: dict = {
        "exe": exe_ref,
        "args": args,
        "cwd": str(runtime_dir),
        "tokenizer": str(tok_dir),
        "model_name": model_name_val,
        "arch": arch_str,
        "log": str(runtime_dir / f"strata-{tag}.log"),
        "lib_dirs": lib_dirs,
        "port": port,
        "drafting": "off",
        "effort": "high",
        "thinking": "on",
    }
    if mtp_file is not None:
        cfg["qwen4_mtp"] = str(mtp_file)
        cfg["qwen4_mtp_mode"] = "auto"
    if loop_file is not None:
        cfg["qwen4_loop"] = str(loop_file)
        cfg["loop_direct_t1"] = True

    # Apply optional tuning safely (filter out Flash-Next-only flags that strata-q4-lite rejects!)
    tuning = tuning or {}
    if tuning:
        applied_parts = []
        if "fit_max_tokens" in tuning and tuning["fit_max_tokens"] is not None:
            cfg["fit_max_tokens"] = bool(tuning["fit_max_tokens"])
            applied_parts.append(f"fit_max_tokens={cfg['fit_max_tokens']}")
        if tuning.get("sampling"):
            cfg["sampling"] = dict(tuning["sampling"])
            applied_parts.append("sampling=" + ", ".join(f"{k}={v}" for k, v in cfg["sampling"].items()))
        raw_eng = tuning.get("engine_args", {})
        if raw_eng:
            mapped_eng = []
            skipped_eng = []
            for flag, val in raw_eng.items():
                if val is None or str(val).strip() == "":
                    continue
                target_flag = "--vram-reserve" if flag == "--vram-reserve-mib" else flag
                if target_flag in allowed_serve_flags:
                    cfg["args"].extend([target_flag, str(val).strip()])
                    mapped_eng.append(f"{target_flag} {val}")
                else:
                    skipped_eng.append(flag)
            if mapped_eng:
                applied_parts.append("engine=" + ", ".join(mapped_eng))
            if skipped_eng:
                print(f"  [Note] Skipped Flash-Next-only flags not used by strata-q4-lite: {', '.join(skipped_eng)}")
        if applied_parts:
            print("  [ok] Applied optional tuning:")
            for part in applied_parts:
                print(f"       - {part}")

    config_path = runtime_dir / f"strata-{tag}.json"
    config_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    print(f"  [ok] Config created: {config_path}")

    # Step 3: Generate launchers
    print("\n[Step 3/3] Generating launcher scripts...")
    _write_launchers(runtime_dir, python_exe, config_path, tag, port)

    print("\n" + "=" * 60)
    print("      Model Import Successfully Completed! / 导入成功！")
    print("=" * 60)
    print(f"Model Identifier : {tag}")
    print(f"Config File      : {config_path.name}")
    if os.name == "nt":
        print(f"Launch via       : run-{tag}.bat")
    print("=" * 60)
    return True


def _import_qwen4_gguf_model(
    runtime_dir: Path,
    repo_root: Path,
    model_path: Path,
    data_dir: Path,
    python_exe: Path,
    custom_tag: str | None = None,
    context_length: int = 131072,
    port: int = 8080,
    force_repack: bool = False,
    tuning: dict | None = None,
) -> bool:
    """Import a Qwen4-35B-A3B GGUF build (e.g. Unsloth / SC117 UD-Q4_K_XL) using the q4_lite engine path."""
    shard1, shard2, model_folder = inspect_model_path(model_path, runtime_dir)
    s1_path, _s1_gf = shard1
    s2_path = shard2[0] if shard2 else None

    # Find sibling mmproj (vision encoder)
    mmproj = next(iter(sorted(model_folder.glob("mmproj*.gguf"))), None)

    print("  Model Mode     : Qwen4-35B-A3B (GGUF -> q4_lite trunk40 + native pack)")
    print(f"  Main Shard     : {s1_path.name}")
    if s2_path:
        print(f"  PLE Shard      : {s2_path.name}")
    if mmproj:
        print(f"  Vision mmproj  : {mmproj.name}")

    if custom_tag:
        tag = sanitize_name(custom_tag)
    else:
        stem = re.sub(r"-00001-of-\d{5}", "", s1_path.stem)
        tag = sanitize_name(stem) or "qwen4_gguf_custom"

    pack_dir = data_dir / "packs" / tag
    trunk_path = pack_dir / f"{tag}-trunk40.gguf"
    profile_path = pack_dir / "expert-profile.bin"
    print(f"  Model Tag      : {tag}")
    print(f"  Pack & Trunk   : {pack_dir}")

    # Step 1: Ensure strata-q4-lite shape engine
    print("\n[Step 1/4] Checking Qwen4-35B-A3B engine (component:strata-q4-lite)...")
    _ensure_qwen4_engine(runtime_dir)

    # Step 2: Split 41-block GGUF into 40-block trunk view
    pack_dir.mkdir(parents=True, exist_ok=True)
    split_tool = runtime_dir / "tools" / "qwen4_split_gguf.py"
    if not split_tool.is_file():
        print(f"[Error] Missing {split_tool}. Please update Strata to v0.2.26+.")
        return False

    need_trunk = force_repack or not (trunk_path.is_file() and trunk_path.stat().st_size > 0 and trunk_path.stat().st_mtime >= s1_path.stat().st_mtime)
    if need_trunk:
        print(f"\n[Step 2/4] Preparing 40-block trunk view ({trunk_path.name}, one-time ~1-2 min)...")
        ret = subprocess.run([str(python_exe), str(split_tool), "--gguf", str(s1_path), "--out", str(trunk_path)], cwd=str(runtime_dir))
        if ret.returncode != 0 or not trunk_path.is_file():
            print(f"[Error] qwen4_split_gguf.py failed for {s1_path}")
            return False
        print(f"  [ok] Trunk view ready: {trunk_path}")
    else:
        print(f"\n[Step 2/4] Existing trunk view found at {trunk_path.name}, skipping split.")

    # Step 3: Build native pack with --compat-bf16 + uniform 40x256 expert profile
    pack_tool = runtime_dir / "tools" / "iq_pack.py"
    need_pack = force_repack or not (pack_dir / "native_experts.txt").exists() or not (pack_dir / "tokenizer" / "vocab.json").exists()
    if need_pack:
        print(f"\n[Step 3/4] Generating native pack (--compat-bf16) for {tag}...")
        ret = subprocess.run([str(python_exe), str(pack_tool), "--gguf", str(trunk_path), "--out", str(pack_dir), "--compat-bf16"], cwd=str(runtime_dir))
        if ret.returncode != 0:
            print(f"[Error] iq_pack.py failed for {trunk_path}")
            return False
        print("  [ok] Pack generated successfully.")
    else:
        print(f"\n[Step 3/4] Existing pack found at {pack_dir}, skipping repack.")

    if str(runtime_dir) not in sys.path:
        sys.path.insert(0, str(runtime_dir))
    from strata_control import qwen4_family, shape_engine

    if not profile_path.is_file():
        qwen4_family.write_uniform_profile(profile_path)
        print(f"  [ok] Uniform 40x256 expert profile created: {profile_path.name}")

    # Step 4: Generate Strata config JSON
    print("\n[Step 4/4] Generating Qwen4-35B-A3B GGUF launch configuration...")
    # Infer GGUF build key (UD-Q4_K_XL / UD-IQ4_XS / UD-IQ3_XXS / etc.) so qwen4_kind recognizes it as a GGUF build
    low_name = s1_path.name.lower()
    inferred_build = next((b for b in qwen4_family.GGUF_BUILDS if b.lower() in low_name), qwen4_family.GGUF_BUILD)
    model_name_val = qwen4_family.model_key(inferred_build)

    args = qwen4_family.gguf_engine_args(
        trunk_path,
        s2_path,
        pack=pack_dir,
        profile=profile_path,
        vision=mmproj,
        ctx=context_length,
        kv="int8",
        backend="cuda",
    )

    # Inherit lib_dirs (CUDA 13 DLLs) from existing strata-*.json if present
    lib_dirs: list[str] = []
    for cand_json in runtime_dir.glob("strata-*.json"):
        if cand_json.name.endswith(".bak") or "component" in cand_json.name:
            continue
        try:
            old_cfg = json.loads(cand_json.read_text(encoding="utf-8"))
            if old_cfg.get("lib_dirs"):
                lib_dirs = list(old_cfg["lib_dirs"])
                break
        except Exception:
            continue

    cfg: dict = {
        "exe": qwen4_family.exe_reference(inferred_build, "cuda"),
        "args": args,
        "cwd": str(runtime_dir),
        "tokenizer": str(pack_dir / "tokenizer"),
        "model_name": model_name_val,
        "arch": qwen4_family.ARCH,
        "log": str(runtime_dir / f"strata-{tag}.log"),
        "lib_dirs": lib_dirs,
        "port": port,
        "drafting": "off",
        "effort": "high",
        "thinking": "on",
    }

    # Vision reader (strata-vision.exe inside q4_lite shape engine or main engine)
    if mmproj is not None:
        vexe_name = "strata-vision.exe" if os.name == "nt" else "strata-vision"
        vision_exe = None
        have_q4 = shape_engine.installed(qwen4_family.SHAPE)
        if have_q4 and (have_q4[-1].exe.parent / vexe_name).is_file():
            vision_exe = have_q4[-1].exe.parent / vexe_name
        elif (runtime_dir / "engine" / vexe_name).is_file():
            vision_exe = runtime_dir / "engine" / vexe_name
        if vision_exe is not None:
            cfg["vision"] = {
                "exe": str(vision_exe),
                "mmproj": str(mmproj),
                "model": str(trunk_path),
                "gpu": False,
                "max_tokens": 1024,
            }
            print(f"  [ok] Vision enabled: {mmproj.name} via {vision_exe.name}")

    # Apply optional tuning
    tuning = tuning or {}
    if tuning:
        applied_parts = []
        if "fit_max_tokens" in tuning and tuning["fit_max_tokens"] is not None:
            cfg["fit_max_tokens"] = bool(tuning["fit_max_tokens"])
            applied_parts.append(f"fit_max_tokens={cfg['fit_max_tokens']}")
        if tuning.get("sampling"):
            cfg["sampling"] = dict(tuning["sampling"])
            applied_parts.append("sampling=" + ", ".join(f"{k}={v}" for k, v in cfg["sampling"].items()))
        raw_eng = tuning.get("engine_args", {})
        if raw_eng:
            eng_applied = []
            for flag, val in raw_eng.items():
                if val is None or str(val).strip() == "":
                    continue
                if flag in cfg["args"]:
                    idx = cfg["args"].index(flag)
                    cfg["args"][idx + 1] = str(val).strip()
                else:
                    cfg["args"].extend([flag, str(val).strip()])
                eng_applied.append(f"{flag} {val}")
            if eng_applied:
                applied_parts.append("engine=" + ", ".join(eng_applied))
        if applied_parts:
            print("  [ok] Applied optional tuning:")
            for part in applied_parts:
                print(f"       - {part}")

    config_path = runtime_dir / f"strata-{tag}.json"
    config_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    print(f"  [ok] Config created: {config_path}")

    _write_launchers(runtime_dir, python_exe, config_path, tag, port)

    print("\n" + "=" * 60)
    print("      Model Import Successfully Completed! / 导入成功！")
    print("=" * 60)
    print(f"Model Identifier : {tag}")
    print(f"Config File      : {config_path.name}")
    if os.name == "nt":
        print(f"Launch via       : run-{tag}.bat")
    print("=" * 60)
    return True


def _detect_cuda_sm_arch() -> str:
    """Detect local NVIDIA GPU compute capability for targeted fast compilation (e.g. 12.0 -> 120a)."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        archs = []
        for line in out.splitlines():
            m = re.match(r"^\s*(\d+)\.(\d+)\s*$", line)
            if not m:
                continue
            major, minor = int(m.group(1)), int(m.group(2))
            code = f"{major}{minor}"
            if major >= 12:
                code = f"{major}{minor}a"
            if code not in archs:
                archs.append(code)
        if archs:
            return ";".join(archs)
    except Exception:
        pass
    return "86;89;120a"


def _nemochonk_exe_supports_gguf(exe_path: Path) -> bool:
    """Verify the installed strata-nemochonk binary is the GGUF-capable build (supports --mmproj / --elastic)."""
    if not exe_path.is_file():
        return False
    try:
        env = dict(os.environ)
        env["PATH"] = str(exe_path.parent) + os.pathsep + env.get("PATH", "")
        res = subprocess.run(
            [str(exe_path), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            env=env,
        )
        combined = (res.stdout or "") + "\n" + (res.stderr or "")
        return "--mmproj" in combined or "--elastic" in combined
    except Exception:
        return False


def _ensure_nemochonk_engine(runtime_dir: Path, repo_root: Path, python_exe: Path) -> Path | None:
    """Ensure a GGUF-capable strata-nemochonk engine binary exists in <runtime_dir>/engine/.

    If missing, automatically compiles engine/src/nemochonk/CMakeLists.txt (Strata >= 0.2.35+)
    for the local NVIDIA GPU using MSVC + pip CUDA 13.0 (Windows) or system CUDA (Linux).
    """
    exe_name = "strata-nemochonk.exe" if os.name == "nt" else "strata-nemochonk"
    eng_dir = runtime_dir / "engine"
    eng_dir.mkdir(parents=True, exist_ok=True)
    target_exe = eng_dir / exe_name

    if _nemochonk_exe_supports_gguf(target_exe):
        print(f"  [ok] Found GGUF-capable NemoChonk engine: {target_exe}")
        return target_exe

    src_dir = repo_root / "engine" / "src" / "nemochonk"
    if not (src_dir / "CMakeLists.txt").is_file():
        print(f"[Error] NemoChonk engine source not found at: {src_dir}")
        print("        Please update your Strata folder to v0.2.41+ first.")
        return None

    sm_arch = _detect_cuda_sm_arch()
    print(f"  -> GGUF-capable {exe_name} not found; building locally for CUDA SM={sm_arch} ...")
    build_dir = repo_root / "build-nemochonk-importer"
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)

    if os.name == "nt":
        vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
        vcvars = None
        if vswhere.is_file():
            try:
                inst = subprocess.check_output(
                    [str(vswhere), "-all", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                for line in inst.splitlines():
                    cand = Path(line.strip()) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
                    if cand.is_file():
                        vcvars = cand
                        break
            except Exception:
                pass
        if vcvars is None:
            print("[Error] Visual Studio 2022 C++ Build Tools (vcvars64.bat) not found.")
            print("        Install Visual Studio Build Tools (Desktop development with C++) and retry.")
            return None

        cu13 = python_exe.parent.parent / "Lib" / "site-packages" / "nvidia" / "cu13"
        if not (cu13 / "bin" / "nvcc.exe").is_file() or not (python_exe.parent / "cmake.exe").is_file():
            print("  -> Installing CUDA 13.0 compiler (nvcc/nvvm/crt/cccl) + cmake + ninja into Strata .venv ...")
            pip_cmd = [
                str(python_exe), "-m", "pip", "install",
                "nvidia-cuda-nvcc==13.0.*",
                "nvidia-nvvm==13.0.*",
                "nvidia-cuda-crt==13.0.*",
                "nvidia-cuda-cccl==13.0.*",
                "nvidia-cuda-runtime==13.0.*",
                "nvidia-cublas==13.0.*",
                "cmake", "ninja",
            ]
            if subprocess.run(pip_cmd).returncode != 0:
                print("[Error] Failed to install CUDA 13.0 build packages into Strata .venv.")
                return None

        venv_scripts = python_exe.parent
        build_bat = repo_root / "_build_nemochonk_tmp.bat"
        gen_lib_py = (
            "import subprocess, re, pathlib; "
            f"cu=pathlib.Path(r'{cu13}'); "
            "[ (lambda dll, lib: ("
            "open(cu/'lib'/'x64'/(lib+'.def'),'w').write('LIBRARY '+dll.name+'\\nEXPORTS\\n'+'\\n'.join(re.findall(r'^\\s*\\d+\\s+[0-9A-Fa-f]+\\s+[0-9A-Fa-f]+\\s+([A-Za-z0-9_@?]+)', subprocess.check_output(['dumpbin','/exports',str(dll)], text=True), re.M))+'\\n'), "
            "subprocess.check_call(['lib','/nologo','/machine:x64','/def:'+str(cu/'lib'/'x64'/(lib+'.def')),'/out:'+str(cu/'lib'/'x64'/(lib+'.lib'))])"
            "))(cu/'bin'/'x86_64'/(lib+'64_13.dll'), lib) for lib in ('cublas','cublasLt') ]"
        )
        bat_text = (
            "@echo off\r\n"
            f'call "{vcvars}"\r\n'
            "if errorlevel 1 exit /b 1\r\n"
            f'set "CU13={cu13}"\r\n'
            f'set "PATH={venv_scripts};%CU13%\\bin;%CU13%\\bin\\x86_64;%CU13%\\nvvm\\bin;%PATH%"\r\n'
            'set "CUDA_PATH=%CU13%"\r\n'
            'if not exist "%CU13%\\lib\\x64\\cublas.lib" (\r\n'
            f'  "{python_exe}" -c "{gen_lib_py}"\r\n'
            "  if errorlevel 1 exit /b 1\r\n"
            ")\r\n"
            f'cd /d "{repo_root}"\r\n'
            f'cmake -S "{src_dir}" -B "{build_dir}" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES="{sm_arch}" -DCUDAToolkit_ROOT="%CU13%" -DCMAKE_CUDA_COMPILER="%CU13%\\bin\\nvcc.exe"\r\n'
            "if errorlevel 1 exit /b 1\r\n"
            f'cmake --build "{build_dir}" --target strata-nemochonk -j\r\n'
        )
        build_bat.write_bytes(bat_text.encode("utf-8"))
        try:
            res = subprocess.run(["cmd.exe", "/c", str(build_bat)])
        finally:
            build_bat.unlink(missing_ok=True)
        if res.returncode != 0:
            print("[Error] Local compilation of strata-nemochonk.exe failed.")
            shutil.rmtree(build_dir, ignore_errors=True)
            return None

        shutil.copy2(build_dir / exe_name, target_exe)
        cu13_dll_dir = cu13 / "bin" / "x86_64"
        for dll in ("cudart64_13.dll", "cublas64_13.dll", "cublasLt64_13.dll"):
            src_dll = cu13_dll_dir / dll
            if src_dll.is_file() and not (eng_dir / dll).is_file():
                shutil.copy2(src_dll, eng_dir / dll)
        shutil.rmtree(build_dir, ignore_errors=True)
        print(f"  [ok] Built and installed: {target_exe}")
        return target_exe

    cfg_cmd = [
        "cmake", "-S", str(src_dir), "-B", str(build_dir), "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CUDA_ARCHITECTURES={sm_arch}",
    ]
    if subprocess.run(cfg_cmd, cwd=str(repo_root)).returncode != 0:
        print("[Error] CMake configure failed for strata-nemochonk (ensure CUDA Toolkit, cmake, ninja are installed).")
        shutil.rmtree(build_dir, ignore_errors=True)
        return None
    if subprocess.run(["cmake", "--build", str(build_dir), "--target", "strata-nemochonk", "-j"], cwd=str(repo_root)).returncode != 0:
        print("[Error] Build failed for strata-nemochonk.")
        shutil.rmtree(build_dir, ignore_errors=True)
        return None
    shutil.copy2(build_dir / exe_name, target_exe)
    os.chmod(target_exe, 0o755)
    shutil.rmtree(build_dir, ignore_errors=True)
    print(f"  [ok] Built and installed: {target_exe}")
    return target_exe


def _prepare_nemochonk_tokenizer(runtime_dir: Path, model_folder: Path, pack_dir: Path, data_dir: Path, python_exe: Path) -> Path:
    """Ensure <pack_dir>/tokenizer-serve/vocab.json exists for Strata serve/nemochonk_kind.py."""
    serve_tok = pack_dir / "tokenizer-serve"
    if (serve_tok / "vocab.json").is_file():
        print(f"  [ok] Existing NemoChonk tokenizer found: {serve_tok}")
        return serve_tok

    pack_dir.mkdir(parents=True, exist_ok=True)
    serve_tok.mkdir(parents=True, exist_ok=True)
    script = (
        "import sys, os\n"
        "from pathlib import Path\n"
        f"os.chdir(r'{runtime_dir}')\n"
        f"sys.path.insert(0, r'{runtime_dir}')\n"
        f"sys.path.insert(0, r'{runtime_dir / 'tools'}')\n"
        "import nemochonk_tokenizer as NT\n"
        f"model_dir = Path(r'{model_folder}')\n"
        f"pack_dir = Path(r'{pack_dir}')\n"
        f"serve_tok = Path(r'{serve_tok}')\n"
        f"bundled_ct = Path(r'{runtime_dir / 'tests' / 'data' / 'nemochonk' / 'chat_template.jinja'}')\n"
        "if (model_dir / 'tokenizer.json').is_file():\n"
        "    ct = (model_dir / 'chat_template.jinja') if (model_dir / 'chat_template.jinja').is_file() else bundled_ct\n"
        "    NT.convert_files(model_dir / 'tokenizer.json', ct, serve_tok)\n"
        "elif (model_dir / 'tekken.json').is_file():\n"
        "    ct = (model_dir / 'chat_template.jinja') if (model_dir / 'chat_template.jinja').is_file() else bundled_ct\n"
        "    NT.convert_tekken(model_dir / 'tekken.json', serve_tok, ct.read_text(encoding='utf-8') if ct.is_file() else None)\n"
        "else:\n"
        "    import setup as S\n"
        "    class _A:\n"
        "        source = 'auto'\n"
        "        yes = True\n"
        "    raw_tok = S.nemochonk_tokenizer_files(_A(), pack_dir, False)\n"
        "    ct = (raw_tok / 'chat_template.jinja') if (raw_tok / 'chat_template.jinja').is_file() else bundled_ct\n"
        "    NT.convert_files(raw_tok / 'tokenizer.json', ct, serve_tok)\n"
        "assert (serve_tok / 'vocab.json').is_file(), 'vocab.json not generated'\n"
    )
    print("  -> Preparing NemoChonk Tekken v15 tokenizer for Strata serve ...")
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    res = subprocess.run([str(python_exe), "-c", script], env=env)
    if res.returncode != 0 or not (serve_tok / "vocab.json").is_file():
        raise RuntimeError("Failed to prepare NemoChonk tokenizer (vocab.json missing).")
    print(f"  [ok] NemoChonk tokenizer ready: {serve_tok}")
    return serve_tok


def _import_nemochonk_gguf_model(
    runtime_dir: Path,
    repo_root: Path,
    model_path: Path,
    data_dir: Path,
    python_exe: Path,
    custom_tag: str | None = None,
    context_length: int = 131072,
    port: int = 8080,
    mtp_file_override: Path | None = None,
    tuning: dict | None = None,
) -> bool:
    """Import a Mistral 5 NemoChonk community GGUF (single or multi-shard, e.g. MXFP4_MOE / UD-Q4_K_XL)."""
    print("  Model Mode     : Mistral 5 NemoChonk (Direct GGUF via strata-nemochonk)")

    if model_path.is_file():
        s1_path = model_path.resolve()
        model_folder = s1_path.parent
    else:
        model_folder = model_path.resolve()
        cands = sorted(model_folder.glob("*-00001-of-*.gguf")) or sorted(
            f for f in model_folder.glob("*.gguf")
            if not (f.name.lower().startswith(("mmproj", "mtp")) or "refusal-direction" in f.name.lower() or "-lora-" in f.name.lower())
        )
        if not cands:
            print(f"[Error] No main NemoChonk GGUF file found in: {model_folder}")
            return False
        s1_path = cands[0]

    print(f"  Main GGUF      : {s1_path.name}")

    mmproj = next(iter(sorted(model_folder.glob("mmproj*.gguf")) or sorted(model_folder.glob("*mmproj*.gguf"))), None)
    if mmproj:
        print(f"  Vision mmproj  : {mmproj.name}")

    mtp_gguf = None
    if mtp_file_override and mtp_file_override.is_file():
        mtp_gguf = mtp_file_override.resolve()
    else:
        mtp_gguf = next(iter(sorted(model_folder.glob("mtp*.gguf")) or sorted(model_folder.glob("*mtp*.gguf"))), None)
    if mtp_gguf:
        print(f"  MTP Draft GGUF : {mtp_gguf.name}")

    if custom_tag:
        tag = sanitize_name(custom_tag)
    else:
        stem = re.sub(r"-00001-of-\d{5}", "", s1_path.stem)
        stem = re.sub(r"-(MXFP4_MOE|UD-Q\d_K_XL|Q\d_K_[MS]|IQ\d_[A-Z]+)$", "", stem, flags=re.I)
        tag = sanitize_name(stem) or "nemochonk_custom"
    print(f"  Target Tag     : {tag}")

    print("\n[Step 1/3] Checking / Building GGUF-capable strata-nemochonk engine ...")
    exe_path = _ensure_nemochonk_engine(runtime_dir, repo_root, python_exe)
    if exe_path is None:
        return False

    print("\n[Step 2/3] Preparing NemoChonk tokenizer ...")
    pack_dir = data_dir / "packs" / tag
    try:
        serve_tok = _prepare_nemochonk_tokenizer(runtime_dir, model_folder, pack_dir, data_dir, python_exe)
    except Exception as e:
        print(f"[Error] {e}")
        return False

    print("\n[Step 3/3] Generating Strata configuration and launch scripts ...")
    vram_reserve_gb = "1.5"
    tuning = tuning or {}
    raw_eng = tuning.get("engine_args", {})
    if raw_eng.get("--vram-reserve-mib"):
        try:
            mib = float(raw_eng["--vram-reserve-mib"])
            vram_reserve_gb = f"{max(0.5, mib / 1024.0):.2f}".rstrip("0").rstrip(".")
        except ValueError:
            pass

    args = [
        "--model", str(s1_path),
        "--gpus", "1",
        "--gpu-ids", "0",
        "--ctx", str(context_length),
        "--elastic", "1",
        "--promote", "3",
        "--vram-reserve-gb", vram_reserve_gb,
    ]
    if mtp_gguf:
        args.extend(["--mtp", "1", "--mtp-gguf", str(mtp_gguf), "--mtp-depth", "2"])
    else:
        args.extend(["--mtp", "0"])
    if mmproj:
        args.extend(["--mmproj", str(mmproj)])

    cfg: dict = {
        "exe": str(exe_path),
        "args": args,
        "cwd": str(runtime_dir),
        "tokenizer": str(serve_tok),
        "model_name": tag,
        "arch": "nemochonk",
        "family": "nemochonk",
        "log": str(data_dir / f"strata-{tag}.log"),
        "lib_dirs": [str(exe_path.parent)],
        "port": port,
        "drafting": "on" if mtp_gguf else "off",
        "fit_max_tokens": True,
        "sampling": {
            "temperature": 1.0,
            "top_p": 1.0,
            "min_p": 0.005,
        },
    }

    if tuning:
        if "fit_max_tokens" in tuning and tuning["fit_max_tokens"] is not None:
            cfg["fit_max_tokens"] = bool(tuning["fit_max_tokens"])
        if tuning.get("sampling"):
            cfg["sampling"].update(tuning["sampling"])

    config_path = runtime_dir / f"strata-{tag}.json"
    config_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  [ok] Config created: {config_path}")

    _write_launchers(runtime_dir, python_exe, config_path, tag, port)

    print("\n" + "=" * 60)
    print("      NemoChonk Import Successfully Completed! / 导入成功！")
    print("=" * 60)
    print(f"Model Identifier : {tag}")
    print(f"Config File      : {config_path.name}")
    if os.name == "nt":
        print(f"Launch via       : run-{tag}.bat")
    print("=" * 60)
    return True


def import_model(
    strata_dir: Path,
    model_path: Path,
    custom_tag: str | None = None,
    context_length: int = 131072,
    port: int = 8080,
    force_repack: bool = False,
    data_dir_override: Path | None = None,
    mtp_file_override: Path | None = None,
    tuning: dict | None = None,
    mode: str = "auto",
):
    strata_dir = strata_dir.resolve()
    model_path = model_path.resolve()

    if not strata_dir.is_dir():
        print(f"[Error] Strata project directory not found: {strata_dir}")
        return False

    runtime_dir, repo_root = resolve_strata_dirs(strata_dir)
    if not runtime_dir or not repo_root:
        print(f"[Error] Invalid Strata directory (missing tools/iq_pack.py or terminal/tools/iq_pack.py): {strata_dir}")
        return False

    strata_dir = runtime_dir
    pack_tool = strata_dir / "tools" / "iq_pack.py"

    if not model_path.exists():
        print(f"[Error] Model path not found: {model_path}")
        return False

    data_dir = data_dir_override.resolve() if data_dir_override else find_strata_data_dir(runtime_dir, repo_root)
    python_exe = find_strata_python(runtime_dir, repo_root)

    print("\n" + "=" * 60)
    print("      Strata Universal Model Importer / 通用导入工具")
    print("=" * 60)
    print(f"  Strata Project : {repo_root}")
    if runtime_dir != repo_root:
        print(f"  Terminal Root  : {runtime_dir}")
    print(f"  Data Directory : {data_dir}")
    print(f"  Python Runtime : {python_exe}")
    print(f"  Model Path     : {model_path}")

    resolved_mode = detect_model_mode(model_path, runtime_dir) if mode == "auto" else mode
    if resolved_mode == "qwen4_strata":
        return _import_qwen4_strata_model(
            runtime_dir=runtime_dir,
            repo_root=repo_root,
            model_path=model_path,
            data_dir=data_dir,
            python_exe=python_exe,
            custom_tag=custom_tag,
            context_length=context_length,
            port=port,
            mtp_file_override=mtp_file_override,
            tuning=tuning,
        )
    if resolved_mode == "qwen4_gguf":
        return _import_qwen4_gguf_model(
            runtime_dir=runtime_dir,
            repo_root=repo_root,
            model_path=model_path,
            data_dir=data_dir,
            python_exe=python_exe,
            custom_tag=custom_tag,
            context_length=context_length,
            port=port,
            force_repack=force_repack,
            tuning=tuning,
        )
    if resolved_mode == "nemochonk_gguf":
        return _import_nemochonk_gguf_model(
            runtime_dir=runtime_dir,
            repo_root=repo_root,
            model_path=model_path,
            data_dir=data_dir,
            python_exe=python_exe,
            custom_tag=custom_tag,
            context_length=context_length,
            port=port,
            mtp_file_override=mtp_file_override,
            tuning=tuning,
        )

    print("  Model Mode     : Flash-Next / GGUF (native pack)")
    shard1, shard2, model_folder = inspect_model_path(model_path, strata_dir)
    s1_path, s1_gf = shard1
    print(f"  Main Shard     : {s1_path.name}")
    if shard2:
        print(f"  PLE Shard      : {shard2[0].name}")

    if custom_tag:
        tag = sanitize_name(custom_tag)
    else:
        stem = s1_path.stem
        stem = re.sub(r"-00001-of-\d{5}", "", stem)
        for _prefix in _TAG_VENDOR_PREFIXES:
            stem = re.sub(_prefix, "", stem, flags=re.I)
        tag = sanitize_name(stem)
        if not tag:
            tag = "custom_model"

    pack_dir = data_dir / "packs" / tag
    print(f"  Model Tag      : {tag}")
    print(f"  Target Pack    : {pack_dir}")

    # Step 1: Pack generation
    need_pack = (
        force_repack
        or not (pack_dir / "native_experts.txt").exists()
        or not (pack_dir / "tokenizer" / "vocab.json").exists()
    )
    if need_pack:
        print(f"\n[Step 1/3] Generating native pack for {tag}...")
        pack_dir.mkdir(parents=True, exist_ok=True)
        cmd = [str(python_exe), str(pack_tool), "--gguf", str(s1_path), "--out", str(pack_dir)]
        ret = subprocess.run(cmd, cwd=str(strata_dir))
        if ret.returncode != 0:
            print(f"[Error] Failed to generate pack for {s1_path}")
            return False
        print("  [ok] Pack generated successfully.")
    else:
        print(f"\n[Step 1/3] Existing pack found at {pack_dir}, skipping repack.")

    # Step 1.5: MTP Draft Layer Detection & Auto-build
    mtp_rt_dir = data_dir / "mtp" / "rt"
    has_valid_mtp = (mtp_rt_dir / "experts.bin").is_file() and (mtp_rt_dir / "dense.bin").is_file()

    if not has_valid_mtp:
        # Check candidate mtp-q2_0.gguf
        cand_mtp_gguf = []
        if mtp_file_override and mtp_file_override.is_file():
            cand_mtp_gguf.append(mtp_file_override)
        cand_mtp_gguf.extend([
            model_folder / "mtp-q2_0.gguf",
            data_dir / "mtp" / "mtp-q2_0.gguf",
            model_folder / "strata" / "mtp-q2_0.gguf"
        ])
        found_mtp_gguf = next((g for g in cand_mtp_gguf if g.is_file()), None)
        mtp_tool = strata_dir / "tools" / "mtp_rt.py"

        if found_mtp_gguf and mtp_tool.is_file():
            print(f"\n[MTP Setup] Found MTP GGUF at {found_mtp_gguf.name}, compiling runtime draft layer...")
            mtp_rt_dir.mkdir(parents=True, exist_ok=True)
            cmd_mtp = [str(python_exe), str(mtp_tool), "--gguf", str(found_mtp_gguf), "--out", str(mtp_rt_dir)]
            ret_mtp = subprocess.run(cmd_mtp, cwd=str(strata_dir))
            if ret_mtp.returncode == 0 and (mtp_rt_dir / "experts.bin").is_file():
                has_valid_mtp = True
                print(f"  [ok] MTP runtime successfully built at {mtp_rt_dir}")
            else:
                print("  [Warning] Failed to compile MTP runtime, will run without speculative decoding.")
        else:
            print("\n[MTP Setup] No pre-compiled MTP runtime or mtp-q2_0.gguf found. Model will launch safely without MTP.")

    # Step 2: Generate Strata JSON config
    print(f"\n[Step 2/3] Generating Strata launch configuration...")
    base_template = None
    # Search for an existing strata-*.json in strata_dir to clone hardware settings
    for cand_json in list(strata_dir.glob("strata-*.json")):
        if cand_json.name.endswith(".bak") or "component" in cand_json.name:
            continue
        try:
            base_template = json.loads(cand_json.read_text(encoding="utf-8"))
            if "exe" in base_template and "args" in base_template:
                print(f"  Inherited hardware presets from: {cand_json.name}")
                break
        except Exception:
            continue

    if not base_template:
        # Minimal fallback config if no json found in strata_dir
        engine_exe = strata_dir / "engine" / ("strata.exe" if os.name == "nt" else "strata")
        base_template = {
            "exe": str(engine_exe),
            "args": [
                "--pack", str(pack_dir),
                "--native", str(s1_path),
                "--expert-profile", str(strata_dir / "data" / "expert-profile.bin"),
                "--expert-cache", "auto",
                "--prefill", "auto",
                "--spec", "4",
                "--mtp", str(data_dir / "mtp" / "rt"),
                "--max-context", str(context_length),
                "--kv", "int8",
                "--kv-resident", "32768",
                "--vision",
                "--vram-reserve-mib", "700"
            ],
            "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 20},
            "cwd": str(strata_dir),
            "port": port
        }
        if shard2:
            base_template["args"].extend(["--ple-gguf", str(shard2[0])])

    cfg = dict(base_template)
    cfg["model_name"] = f"strata-{tag}"
    cfg["tokenizer"] = str(pack_dir / "tokenizer")
    cfg["log"] = str(strata_dir / f"strata-{tag}.log")
    cfg["port"] = port
    cfg["cwd"] = str(strata_dir)

    tuning = tuning or {}
    engine_overrides: dict[str, str] = {
        k: str(v) for k, v in tuning.get("engine_args", {}).items() if v is not None and str(v).strip() != ""
    }

    if "fit_max_tokens" in tuning and tuning["fit_max_tokens"] is not None:
        cfg["fit_max_tokens"] = bool(tuning["fit_max_tokens"])

    if tuning.get("sampling"):
        merged_sampling = dict(cfg.get("sampling") or {})
        merged_sampling.update(tuning["sampling"])
        cfg["sampling"] = merged_sampling

    def patch_args(arg_list, apply_tuning: bool = True):
        new_list = []
        i = 0
        has_ple = False
        seen_overrides: set[str] = set()
        while i < len(arg_list):
            item = arg_list[i]
            if item == "--pack":
                new_list.extend(["--pack", str(pack_dir)])
                i += 2
            elif item == "--native":
                new_list.extend(["--native", str(s1_path)])
                i += 2
            elif item == "--ple-gguf":
                has_ple = True
                if shard2:
                    new_list.extend(["--ple-gguf", str(shard2[0])])
                i += 2
            elif item == "--mtp":
                if has_valid_mtp:
                    new_list.extend(["--mtp", str(mtp_rt_dir)])
                i += 2
            elif item in ("--spec", "--spec-min-p"):
                if has_valid_mtp:
                    val = engine_overrides[item] if (apply_tuning and item in engine_overrides) else arg_list[i + 1]
                    if apply_tuning and item in engine_overrides:
                        seen_overrides.add(item)
                    new_list.extend([item, val])
                i += 2
            elif item == "--max-context":
                new_list.extend(["--max-context", str(context_length)])
                i += 2
            elif apply_tuning and item in engine_overrides:
                new_list.extend([item, engine_overrides[item]])
                seen_overrides.add(item)
                i += 2
            else:
                new_list.append(item)
                i += 1
        if not has_ple and shard2:
            new_list.extend(["--ple-gguf", str(shard2[0])])
        if apply_tuning:
            for flag, val in engine_overrides.items():
                if flag in seen_overrides:
                    continue
                if flag in ("--spec", "--spec-min-p") and not has_valid_mtp:
                    continue
                new_list.extend([flag, val])
        return new_list

    cfg["args"] = patch_args(cfg.get("args", []), apply_tuning=True)
    if "args_written" in cfg:
        cfg["args_written"] = patch_args(cfg.get("args_written", []), apply_tuning=False)

    if tuning:
        applied_parts = []
        if "fit_max_tokens" in tuning and tuning["fit_max_tokens"] is not None:
            applied_parts.append(f"fit_max_tokens={cfg['fit_max_tokens']}")
        if tuning.get("sampling"):
            applied_parts.append("sampling=" + ", ".join(f"{k}={v}" for k, v in cfg["sampling"].items()))
        if engine_overrides:
            applied_parts.append("engine=" + ", ".join(f"{k} {v}" for k, v in engine_overrides.items()))
        if applied_parts:
            print("  [ok] Applied optional tuning:")
            for part in applied_parts:
                print(f"       - {part}")

    if "vision" in cfg and isinstance(cfg["vision"], dict):
        cfg["vision"]["model"] = str(s1_path)

    config_path = strata_dir / f"strata-{tag}.json"
    config_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    print(f"  [ok] Config created: {config_path}")

    # Step 3: Generate Launcher Batch / Shell Script
    print(f"\n[Step 3/3] Generating launcher scripts...")
    server_py = strata_dir / "serve" / "server.py"

    if os.name == "nt":
        bat_path = strata_dir / f"run-{tag}.bat"
        bat_lines = [
            "@echo off",
            f"title Strata Model: {tag}",
            f'cd /d "{strata_dir}"',
            f'"{python_exe}" "{server_py}" --engine strata --config "{config_path}" --port {port} --open',
            "if errorlevel 1 pause",
        ]
        with open(bat_path, "wb") as f:
            f.write("\r\n".join(bat_lines).encode("ascii") + b"\r\n")
        print(f"  [ok] Launcher created: {bat_path}")

        # Also create a desktop-friendly launcher inside importer folder
        local_bat = Path(__file__).resolve().parent / f"run-{tag}.bat"
        with open(local_bat, "wb") as f:
            f.write("\r\n".join(bat_lines).encode("ascii") + b"\r\n")
        print(f"  [ok] Shortcut created in importer folder: {local_bat.name}")
    else:
        sh_path = strata_dir / f"run-{tag}.sh"
        sh_lines = [
            "#!/bin/sh",
            f'cd "{strata_dir}"',
            f'"{python_exe}" "{server_py}" --engine strata --config "{config_path}" --port {port} --open',
        ]
        sh_path.write_text("\n".join(sh_lines) + "\n", encoding="utf-8")
        sh_path.chmod(0o755)
        print(f"  [ok] Launcher created: {sh_path}")

    print("\n" + "=" * 60)
    print("      Model Import Successfully Completed! / 导入成功！")
    print("=" * 60)
    print(f"Model Identifier : {tag}")
    print(f"Config File      : {config_path.name}")
    if os.name == "nt":
        print(f"Launch via       : run-{tag}.bat")
    print("=" * 60)
    return True
def prompt_folder(title: str, default: Path | None = None) -> Path | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(title=title, initialdir=str(default) if default else None)
        root.destroy()
        if path:
            return Path(path)
    except Exception:
        pass
    return None


def prompt_file(title: str, filetypes: list[tuple[str, str]], default: Path | None = None) -> Path | None:
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title=title, filetypes=filetypes, initialdir=str(default) if default else None)
        root.destroy()
        if path:
            return Path(path)
    except Exception:
        pass
    return None


def interactive_mode():
    print("=" * 65)
    print("    Strata Universal Model Importer (Interactive Mode)")
    print("    Strata 通用模型导入与启动器生成工具（交互与图形选择模式）")
    print("=" * 65)

    # 1. Select Strata directory
    default_strata = Path(__file__).resolve().parent.parent / "Strata"
    strata_dir = None
    if resolve_strata_dirs(default_strata)[0] is not None:
        strata_dir = default_strata

    print("\n[1/3] 请选择 Strata 项目根目录 (Strata project directory):")
    choice = input("按回车打开文件浏览器选择，或直接输入路径: ").strip().strip('"').strip("'")
    if choice:
        strata_dir = Path(choice)
    elif not strata_dir:
        strata_dir = prompt_folder("请选择 Strata 源码或安装主目录 (支持新版 terminal/ 及旧版结构)")

    while not strata_dir or resolve_strata_dirs(strata_dir)[0] is None:
        print(f"[Error] 路径无效或缺少 tools/iq_pack.py (或 terminal/tools/iq_pack.py): {strata_dir}")
        sel = prompt_folder("请选择正确的 Strata 主目录")
        if not sel:
            typed = input("请输入 Strata 路径 (输入 q 退出): ").strip().strip('"').strip("'")
            if typed.lower() == "q":
                sys.exit(0)
            sel = Path(typed)
        strata_dir = sel

    print(f"-> 已选定 Strata 目录: {strata_dir}")

    # 2. Select Model Path
    print("\n[2/3] 请选择新模型路径 (GGUF 文件或所在文件夹):")
    model_choice = input("直接输入模型路径，或按回车打开文件浏览器选择: ").strip().strip('"').strip("'")
    model_path = None
    if model_choice:
        model_path = Path(model_choice)
    else:
        # Prompt user whether to select folder or file
        model_path = prompt_folder("选择模型所在文件夹 (如存放多个分卷或 GGUF 的目录)")
        if not model_path:
            model_path = prompt_file("选择主模型 GGUF 文件 (00001-of-00002.gguf 或单文件)", [("GGUF files", "*.gguf")])

    while not model_path or not model_path.exists():
        print(f"[Error] 模型路径不存在: {model_path}")
        sel = prompt_folder("选择模型所在文件夹")
        if not sel:
            sel = prompt_file("选择主模型 GGUF 文件", [("GGUF files", "*.gguf")])
        if not sel:
            typed = input("请输入模型路径 (输入 q 退出): ").strip().strip('"').strip("'")
            if typed.lower() == "q":
                sys.exit(0)
            sel = Path(typed)
        model_path = sel

    print(f"-> 已选定模型路径: {model_path}")

    # 3. Model Tag / Name
    print("\n[3/3] 设置模型标识代号 (留空将自动根据文件名生成):")
    tag_input = input("模型名称/标识 (如 my_abliterated_model): ").strip()
    custom_tag = tag_input if tag_input else None

    # Run importer
    import_model(strata_dir=strata_dir, model_path=model_path, custom_tag=custom_tag)


def main():
    parser = argparse.ArgumentParser(description="Universal Model Importer for Strata")
    parser.add_argument("--strata-dir", help="Path to the Strata project directory (supports both >= 0.2.16 terminal/ layout and legacy layout)")
    parser.add_argument("--model-path", help="Path to model GGUF/.strata file or directory")
    parser.add_argument("--mode", choices=["auto", "gguf", "qwen4_gguf", "qwen4_strata", "nemochonk_gguf"], default="auto", help="Model format mode (default: auto)")
    parser.add_argument("--name", help="Custom model identifier (e.g. my_abliterated)")
    parser.add_argument("--context", type=int, default=131072, help="Context length (default: 131072)")
    parser.add_argument("--port", type=int, default=8080, help="Web/API port (default: 8080)")
    parser.add_argument("--repack", action="store_true", help="Force rebuild pack even if exists")
    parser.add_argument("--data-dir", help="Optional override for Strata-data directory")
    parser.add_argument("--mtp-file", help="Path to mtp-q2_0.gguf file")

    # Optional tuning flags (matching Strata server/engine config)
    tune_grp = parser.add_argument_group("Optional tuning")
    tune_grp.add_argument("--fit-max-tokens", dest="fit_max_tokens", action="store_true", default=None, help="Set fit_max_tokens=true in config")
    tune_grp.add_argument("--no-fit-max-tokens", dest="fit_max_tokens", action="store_false", help="Set fit_max_tokens=false in config")
    tune_grp.add_argument("--temperature", type=float, default=None, help="Sampling temperature (e.g. 1.0)")
    tune_grp.add_argument("--top-p", type=float, default=None, help="Sampling top_p (e.g. 0.95)")
    tune_grp.add_argument("--top-k", type=int, default=None, help="Sampling top_k (e.g. 20)")
    tune_grp.add_argument("--min-p", type=float, default=None, help="Sampling min_p (e.g. 0.0)")
    tune_grp.add_argument("--presence-penalty", type=float, default=None, help="Sampling presence_penalty (e.g. 0.0)")
    tune_grp.add_argument("--repetition-penalty", type=float, default=None, help="Sampling repetition_penalty (e.g. 1.0)")
    tune_grp.add_argument("--vram-reserve-mib", type=str, default=None, help="Engine --vram-reserve-mib (e.g. 700)")
    tune_grp.add_argument("--pcie-frac", type=str, default=None, help="Engine --pcie-frac (e.g. 0.20)")
    tune_grp.add_argument("--spec-min-p", type=str, default=None, help="Engine --spec-min-p (e.g. 0.50)")
    tune_grp.add_argument("--pool-workers", type=str, default=None, help="Engine --pool-workers (e.g. 7)")
    tune_grp.add_argument("--adapt-every", type=str, default=None, help="Engine --adapt-every (e.g. 1)")
    tune_grp.add_argument("--adapt-swaps", type=str, default=None, help="Engine --adapt-swaps (e.g. 160)")
    tune_grp.add_argument("--adapt-decay", type=str, default=None, help="Engine --adapt-decay (e.g. 0.97)")
    args = parser.parse_args()

    # If launched with no arguments, enter interactive mode
    if len(sys.argv) == 1:
        interactive_mode()
        input("\n按回车键退出 (Press Enter to exit)...")
        return

    if not args.strata_dir or not args.model_path:
        # Fallback to interactive
        interactive_mode()
        return

    strata_dir = Path(args.strata_dir)
    model_path = Path(args.model_path)
    data_dir = Path(args.data_dir) if args.data_dir else None
    mtp_file = Path(args.mtp_file) if args.mtp_file else None

    tuning: dict = {}
    if args.fit_max_tokens is not None:
        tuning["fit_max_tokens"] = args.fit_max_tokens

    sampling: dict = {}
    for key, val in (
        ("temperature", args.temperature),
        ("top_p", args.top_p),
        ("top_k", args.top_k),
        ("min_p", args.min_p),
        ("presence_penalty", args.presence_penalty),
        ("repetition_penalty", args.repetition_penalty),
    ):
        if val is not None:
            sampling[key] = val
    if sampling:
        tuning["sampling"] = sampling

    engine_args: dict[str, str] = {}
    for flag, val in (
        ("--vram-reserve-mib", args.vram_reserve_mib),
        ("--pcie-frac", args.pcie_frac),
        ("--spec-min-p", args.spec_min_p),
        ("--pool-workers", args.pool_workers),
        ("--adapt-every", args.adapt_every),
        ("--adapt-swaps", args.adapt_swaps),
        ("--adapt-decay", args.adapt_decay),
    ):
        if val is not None and str(val).strip() != "":
            engine_args[flag] = str(val).strip()
    if engine_args:
        tuning["engine_args"] = engine_args

    success = import_model(
        strata_dir=strata_dir,
        model_path=model_path,
        custom_tag=args.name,
        context_length=args.context,
        port=args.port,
        force_repack=args.repack,
        data_dir_override=data_dir,
        mtp_file_override=mtp_file,
        tuning=tuning or None,
        mode=args.mode,
    )
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
