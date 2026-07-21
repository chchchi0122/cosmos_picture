#!/usr/bin/env python3
"""Run a local Cosmos automation pipeline.

Workflow:
1. Copy one input image into a numbered auto/runs folder.
2. Preprocess it to 1280x704.
3. Build one Transfer config per template variant.
4. Optionally run Transfer.
5. Optionally run Predict for every image produced by Transfer.

The script is intentionally kept outside cosmos-predict2.5 and
cosmos-transfer2.5 so the core repositories do not need source edits.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image


AUTO_ROOT = Path(__file__).resolve().parents[1]
COSMOS_LAB_ROOT = AUTO_ROOT.parent
PREDICT_ROOT = COSMOS_LAB_ROOT / "cosmos-predict2.5"
TRANSFER_ROOT = COSMOS_LAB_ROOT / "cosmos-transfer2.5"

PREDICT_PYTHON = PREDICT_ROOT / ".venv" / "bin" / "python"
PREDICT_SCRIPT = PREDICT_ROOT / "examples" / "inference.py"
TRANSFER_PYTHON = TRANSFER_ROOT / ".venv" / "bin" / "python"
TRANSFER_SCRIPT = TRANSFER_ROOT / "examples" / "inference.py"

HF_HOME = COSMOS_LAB_ROOT.parent / ".hf-home"
RUNS_DIR = AUTO_ROOT / "runs"
TRANSFER_TEMPLATE_DIR = AUTO_ROOT / "templates" / "transfer"
PREDICT_TEMPLATE_DIR = AUTO_ROOT / "templates" / "predict"

TARGET_WIDTH = 1280
TARGET_HEIGHT = 704
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def slugify(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    slug = slug.strip("._-")
    return slug or "task"


def next_run_name(base_name: str) -> str:
    max_id = 0
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    for path in RUNS_DIR.glob("run_*"):
        match = re.match(r"run_(\d{3})", path.name)
        if match:
            max_id = max(max_id, int(match.group(1)))
    return f"run_{max_id + 1:03d}_{slugify(base_name)}"


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_status(run_dir: Path, status: str, **extra: Any) -> None:
    write_json(run_dir / "status.json", {"status": status, "updated_at": now_iso(), **extra})


def preprocess_image(image_path: Path, save_path: Path) -> None:
    """Center-crop then resize an image to 1280x704 without stretching."""
    with Image.open(image_path) as img:
        img = img.convert("RGB")
        target_ratio = TARGET_WIDTH / TARGET_HEIGHT
        img_ratio = img.width / img.height

        if img_ratio > target_ratio:
            new_width = int(target_ratio * img.height)
            left = (img.width - new_width) // 2
            img = img.crop((left, 0, left + new_width, img.height))
        else:
            new_height = int(img.width / target_ratio)
            top = (img.height - new_height) // 2
            img = img.crop((0, top, img.width, top + new_height))

        img = img.resize((TARGET_WIDTH, TARGET_HEIGHT), Image.Resampling.LANCZOS)
        img.save(save_path)


def validate_environment(run_transfer: bool, run_predict: bool) -> None:
    missing = [path for path in [HF_HOME] if not path.exists()]
    if run_transfer:
        missing.extend(path for path in [TRANSFER_ROOT, TRANSFER_PYTHON, TRANSFER_SCRIPT] if not path.exists())
    if run_predict:
        missing.extend(path for path in [PREDICT_ROOT, PREDICT_PYTHON, PREDICT_SCRIPT] if not path.exists())
    if missing:
        raise RuntimeError("Missing required path(s):\n" + "\n".join(str(path) for path in missing))


def build_transfer_specs(
    run_name: str,
    processed_image: Path,
    transfer_template: dict[str, Any],
    config_dir: Path,
) -> list[dict[str, Any]]:
    defaults = transfer_template.get("defaults", {})
    variants = transfer_template.get("variants", [])
    if not variants:
        raise ValueError("Transfer template has no variants.")
    default_negative_prompt = defaults.get("negative_prompt", "")

    specs = []
    for index, variant in enumerate(variants, start=1):
        variant_name = slugify(variant["name"])
        sample_name = f"{run_name}_{index:02d}_{variant_name}"
        control_name = defaults.get("control", "edge")
        variant_negative_prompt = variant.get("negative_prompt", "")
        if default_negative_prompt and variant_negative_prompt:
            negative_prompt = f"{default_negative_prompt}. {variant_negative_prompt}"
        else:
            negative_prompt = variant_negative_prompt or default_negative_prompt
        spec = {
            "name": sample_name,
            "prompt": variant["prompt"],
            "negative_prompt": negative_prompt,
            "video_path": str(processed_image),
            "num_video_frames_per_chunk": defaults.get("num_video_frames_per_chunk", 1),
            "max_frames": defaults.get("max_frames", 1),
            "seed": defaults.get("seed", 42),
            "num_steps": defaults.get("num_steps", 20),
            control_name: {},
        }
        config_path = config_dir / f"{index:02d}_{variant_name}.json"
        write_json(config_path, spec)
        specs.append(
            {
                "index": index,
                "name": variant_name,
                "config": str(config_path),
                "sample_name": sample_name,
                "prompt": variant["prompt"],
            }
        )
    return specs


def build_predict_config(
    run_name: str,
    image_path: Path,
    predict_template: dict[str, Any],
    config_path: Path,
) -> None:
    defaults = predict_template.get("defaults", {})
    write_json(
        config_path,
        {
            "inference_type": "image2world",
            "name": run_name,
            "input_path": str(image_path),
            "prompt": predict_template["prompt"],
            "negative_prompt": predict_template.get("negative_prompt", ""),
            "seed": defaults.get("seed", 42),
            "guidance": defaults.get("guidance", 5),
            "num_output_frames": defaults.get("num_output_frames", 77),
            "num_steps": defaults.get("num_steps", 30),
            "enable_autoregressive": defaults.get("enable_autoregressive", False),
            "chunk_size": defaults.get("chunk_size", 77),
            "chunk_overlap": defaults.get("chunk_overlap", 1),
        },
    )


def run_command(cmd: list[str], cwd: Path, env: dict[str, str], log_path: Path) -> int:
    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"Started at {now_iso()}\n")
        log_file.write("Command:\n")
        log_file.write(" ".join(cmd) + "\n\n")
        log_file.flush()
        result = subprocess.run(cmd, cwd=cwd, env=env, stdout=log_file, stderr=subprocess.STDOUT, text=True)
        log_file.write(f"\nFinished at {now_iso()}\n")
        log_file.write(f"Return code: {result.returncode}\n")
        return result.returncode


def transfer_env() -> dict[str, str]:
    env = os.environ.copy()
    env["HF_HOME"] = str(HF_HOME)
    env["XDG_CACHE_HOME"] = str(TRANSFER_ROOT / ".cache")
    env["PATH"] = f"{TRANSFER_ROOT / '.ffmpeg-runtime' / 'bin'}{os.pathsep}{env.get('PATH', '')}"
    ffmpeg_lib = TRANSFER_ROOT / ".ffmpeg-runtime" / "lib"
    existing_ld = env.get("LD_LIBRARY_PATH")
    env["LD_LIBRARY_PATH"] = str(ffmpeg_lib) if not existing_ld else f"{ffmpeg_lib}{os.pathsep}{existing_ld}"
    return env


def predict_env() -> dict[str, str]:
    env = os.environ.copy()
    env["HF_HOME"] = str(HF_HOME)
    return env


def run_transfer_specs(specs: list[dict[str, Any]], output_dir: Path, log_dir: Path) -> None:
    for spec in specs:
        variant_output = output_dir / f"{spec['index']:02d}_{spec['name']}"
        variant_output.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"transfer_{spec['index']:02d}_{spec['name']}.log"
        cmd = [
            str(TRANSFER_PYTHON),
            str(TRANSFER_SCRIPT),
            "-i",
            spec["config"],
            "-o",
            str(variant_output),
            "--disable-guardrails",
        ]
        spec["output_dir"] = str(variant_output)
        spec["log"] = str(log_path)
        spec["return_code"] = run_command(cmd, TRANSFER_ROOT, transfer_env(), log_path)


def collect_transfer_images(transfer_output_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in transfer_output_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )


def run_predict_for_images(
    images: list[Path],
    predict_template: dict[str, Any],
    config_dir: Path,
    output_dir: Path,
    log_dir: Path,
) -> list[dict[str, Any]]:
    results = []
    for index, image_path in enumerate(images, start=1):
        name = f"{index:02d}_{slugify(image_path.stem)}"
        config_path = config_dir / f"{name}.json"
        variant_output = output_dir / name
        variant_output.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"predict_{name}.log"
        build_predict_config(name, image_path, predict_template, config_path)
        cmd = [
            str(PREDICT_PYTHON),
            str(PREDICT_SCRIPT),
            "-i",
            str(config_path),
            "-o",
            str(variant_output),
            "--model",
            "2B/post-trained",
            "--inference-type",
            "image2world",
            "--disable-guardrails",
        ]
        results.append(
            {
                "name": name,
                "input_image": str(image_path),
                "config": str(config_path),
                "output_dir": str(variant_output),
                "log": str(log_path),
                "return_code": run_command(cmd, PREDICT_ROOT, predict_env(), log_path),
            }
        )
    return results


def process(args: argparse.Namespace) -> Path:
    input_path = Path(args.input).expanduser().resolve()
    if not input_path.exists():
        raise FileNotFoundError(input_path)
    if input_path.suffix.lower() not in IMAGE_SUFFIXES:
        raise ValueError(f"Unsupported image extension: {input_path.suffix}")

    transfer_enabled = args.transfer == "on"
    predict_enabled = args.predict == "on"
    validate_environment(transfer_enabled and not args.dry_run, predict_enabled and not args.dry_run)

    transfer_template_path = TRANSFER_TEMPLATE_DIR / f"{args.task}.json"
    predict_template_path = PREDICT_TEMPLATE_DIR / f"{args.predict_template}.json"
    transfer_template = read_json(transfer_template_path)
    predict_template = read_json(predict_template_path)

    run_name = next_run_name(f"{args.task}_{input_path.stem}")
    run_dir = RUNS_DIR / run_name
    input_dir = run_dir / "input"
    transfer_config_dir = run_dir / "transfer" / "configs"
    transfer_output_dir = run_dir / "transfer" / "outputs"
    predict_config_dir = run_dir / "predict" / "configs"
    predict_output_dir = run_dir / "predict" / "outputs"
    log_dir = run_dir / "logs"

    for directory in [input_dir, transfer_config_dir, transfer_output_dir, predict_config_dir, predict_output_dir, log_dir]:
        directory.mkdir(parents=True, exist_ok=False)

    original_path = input_dir / f"original{input_path.suffix.lower()}"
    processed_path = input_dir / "input_preprocessed.png"
    shutil.copy2(input_path, original_path)
    preprocess_image(original_path, processed_path)

    manifest: dict[str, Any] = {
        "run_name": run_name,
        "created_at": now_iso(),
        "task": args.task,
        "transfer_enabled": transfer_enabled,
        "predict_enabled": predict_enabled,
        "dry_run": args.dry_run,
        "input": {
            "source": str(input_path),
            "original": str(original_path),
            "preprocessed": str(processed_path),
            "target_size": [TARGET_WIDTH, TARGET_HEIGHT],
        },
        "templates": {"transfer": str(transfer_template_path), "predict": str(predict_template_path)},
        "transfer": [],
        "predict": [],
    }
    write_json(run_dir / "manifest.json", manifest)
    write_status(run_dir, "created", run_name=run_name)

    if transfer_enabled:
        write_status(run_dir, "building_transfer_configs", run_name=run_name)
        specs = build_transfer_specs(run_name, processed_path, transfer_template, transfer_config_dir)
        manifest["transfer"] = specs
        write_json(run_dir / "manifest.json", manifest)
        if not args.dry_run:
            write_status(run_dir, "running_transfer", run_name=run_name)
            started = time.time()
            run_transfer_specs(specs, transfer_output_dir, log_dir)
            manifest["transfer_elapsed_seconds"] = round(time.time() - started, 2)
            write_json(run_dir / "manifest.json", manifest)

    transfer_images = collect_transfer_images(transfer_output_dir)
    if not transfer_images and not transfer_enabled:
        transfer_images = [processed_path]
    manifest["transfer_output_images"] = [str(path) for path in transfer_images]

    if predict_enabled:
        if args.dry_run:
            manifest["predict_note"] = "dry-run: predict was not executed."
        elif not transfer_images:
            manifest["predict_note"] = "No transfer output images were found; predict was skipped."
        else:
            write_status(run_dir, "running_predict", run_name=run_name)
            started = time.time()
            manifest["predict"] = run_predict_for_images(
                transfer_images,
                predict_template,
                predict_config_dir,
                predict_output_dir,
                log_dir,
            )
            manifest["predict_elapsed_seconds"] = round(time.time() - started, 2)

    write_json(run_dir / "manifest.json", manifest)
    write_status(run_dir, "done", run_name=run_name, manifest=str(run_dir / "manifest.json"))
    return run_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Cosmos auto transfer/predict pipeline.")
    parser.add_argument("--input", required=True, help="Path to the source image.")
    parser.add_argument("--task", default="environment_weather", help="Transfer template name.")
    parser.add_argument("--transfer", choices=["on", "off"], default="on", help="Whether to run Transfer.")
    parser.add_argument("--predict", choices=["on", "off"], default="off", help="Whether to run Predict after Transfer.")
    parser.add_argument("--predict-template", default="simple_motion", help="Predict template name.")
    parser.add_argument("--dry-run", action="store_true", help="Create folders/configs only; do not run Cosmos.")
    args = parser.parse_args()

    run_dir = process(args)
    print(f"[done] {run_dir}")


if __name__ == "__main__":
    main()
