#!/usr/bin/env python3
"""Watch a folder and generate Cosmos Predict videos from new images.

MVP workflow:
1. User drops an image into auto/watch_folder.
2. This script creates auto/runs/run_XXX_<name>/.
3. The image is center-cropped/resized to 1280x704.
4. A Cosmos Predict image2world JSON config is generated.
5. Cosmos Predict is executed with the existing project .venv.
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

from PIL import Image


# ==================== Paths ====================
AUTO_ROOT = Path(__file__).resolve().parents[1]
COSMOS_LAB_ROOT = AUTO_ROOT.parent
PREDICT_ROOT = COSMOS_LAB_ROOT / "cosmos-predict2.5"
PREDICT_PYTHON = PREDICT_ROOT / ".venv" / "bin" / "python"
PREDICT_SCRIPT = PREDICT_ROOT / "examples" / "inference.py"
HF_HOME = COSMOS_LAB_ROOT.parent / ".hf-home"

WATCH_DIR = AUTO_ROOT / "watch_folder"
RUNS_DIR = AUTO_ROOT / "runs"


# ==================== Cosmos defaults ====================
TARGET_WIDTH = 1280
TARGET_HEIGHT = 704

DEFAULT_PROMPT = (
    "A continuous realistic crash-test video from the provided starting image. "
    "The camera remains fixed. The car visible in the image moves forward along "
    "guide rails toward a fixed concrete barrier. Before impact, the car remains "
    "intact with no dust, smoke, debris, or deformation. At the exact moment the "
    "front bumper physically contacts the wall, the bumper compresses, the hood "
    "buckles upward sharply, small solid fragments scatter, and a short burst of "
    "gray dust rises from the wall contact point. The car remains pressed against "
    "the barrier with realistic front-end deformation and stops moving."
)

DEFAULT_NEGATIVE_PROMPT = (
    "melting, morphing, phasing through objects, rubber physics, cloning, "
    "multiple cars, extra vehicles, shape-shifting, camera movement, scene cuts, "
    "low frame rate, CGI, cartoon, dust before impact, smoke before impact, "
    "damage before contact, car not touching wall"
)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def slugify(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    slug = slug.strip("._-")
    return slug or "image"


def next_run_name(base_name: str) -> str:
    max_id = 0
    for path in RUNS_DIR.glob("run_*"):
        match = re.match(r"run_(\d{3})", path.name)
        if match:
            max_id = max(max_id, int(match.group(1)))
    return f"run_{max_id + 1:03d}_{slugify(base_name)}"


def write_status(run_dir: Path, status: str, **extra: object) -> None:
    payload = {
        "status": status,
        "updated_at": now_iso(),
        **extra,
    }
    (run_dir / "status.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def wait_until_file_stable(path: Path, checks: int = 2, interval: float = 1.0) -> bool:
    """Return True when file size is unchanged for consecutive checks."""
    previous_size = -1
    stable_count = 0
    for _ in range(checks + 8):
        if not path.exists():
            return False
        current_size = path.stat().st_size
        if current_size > 0 and current_size == previous_size:
            stable_count += 1
            if stable_count >= checks:
                return True
        else:
            stable_count = 0
        previous_size = current_size
        time.sleep(interval)
    return False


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


def build_config(run_name: str, image_path: Path, prompt: str, negative_prompt: str) -> dict[str, object]:
    return {
        "inference_type": "image2world",
        "name": run_name,
        "input_path": str(image_path),
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "seed": 42,
        "guidance": 5,
        "num_output_frames": 77,
        "num_steps": 30,
        "enable_autoregressive": False,
        "chunk_size": 77,
        "chunk_overlap": 1,
    }


def run_cosmos(config_path: Path, output_dir: Path, log_path: Path) -> int:
    env = os.environ.copy()
    env["HF_HOME"] = str(HF_HOME)

    cmd = [
        str(PREDICT_PYTHON),
        str(PREDICT_SCRIPT),
        "-i",
        str(config_path),
        "-o",
        str(output_dir),
        "--model",
        "2B/post-trained",
        "--inference-type",
        "image2world",
        "--disable-guardrails",
    ]

    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write(f"Started at {now_iso()}\n")
        log_file.write("Command:\n")
        log_file.write(" ".join(cmd) + "\n\n")
        log_file.flush()

        result = subprocess.run(
            cmd,
            cwd=PREDICT_ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )

        log_file.write(f"\nFinished at {now_iso()}\n")
        log_file.write(f"Return code: {result.returncode}\n")
        return result.returncode


def process_image(image_path: Path) -> None:
    run_name = next_run_name(image_path.stem)
    run_dir = RUNS_DIR / run_name
    input_dir = run_dir / "input"
    output_dir = run_dir / "output"
    input_dir.mkdir(parents=True, exist_ok=False)
    output_dir.mkdir(parents=True, exist_ok=True)

    write_status(run_dir, "pending", source=str(image_path), run_name=run_name)

    original_path = input_dir / f"original{image_path.suffix.lower()}"
    processed_path = input_dir / "input_preprocessed.png"
    prompt_path = run_dir / "prompt.txt"
    config_path = run_dir / "config.json"
    log_path = run_dir / "console.log"

    shutil.move(str(image_path), original_path)
    write_status(run_dir, "preprocessing", source=str(original_path), run_name=run_name)

    preprocess_image(original_path, processed_path)
    prompt_path.write_text(DEFAULT_PROMPT + "\n", encoding="utf-8")

    config = build_config(run_name, processed_path, DEFAULT_PROMPT, DEFAULT_NEGATIVE_PROMPT)
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

    write_status(run_dir, "generating", config=str(config_path), output_dir=str(output_dir), run_name=run_name)
    started = time.time()
    return_code = run_cosmos(config_path, output_dir, log_path)
    elapsed = round(time.time() - started, 2)

    expected_video = output_dir / f"{run_name}.mp4"
    if return_code == 0 and expected_video.exists():
        write_status(
            run_dir,
            "done",
            run_name=run_name,
            elapsed_seconds=elapsed,
            output_video=str(expected_video),
            log=str(log_path),
        )
        print(f"[done] {run_name}: {expected_video}")
    else:
        write_status(
            run_dir,
            "failed",
            run_name=run_name,
            elapsed_seconds=elapsed,
            return_code=return_code,
            expected_video=str(expected_video),
            log=str(log_path),
        )
        print(f"[failed] {run_name}: see {log_path}")


def validate_environment() -> None:
    missing = []
    for path in [PREDICT_ROOT, PREDICT_PYTHON, PREDICT_SCRIPT, HF_HOME]:
        if not path.exists():
            missing.append(str(path))
    if missing:
        raise RuntimeError("Missing required path(s):\n" + "\n".join(missing))


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-generate Cosmos Predict videos from images.")
    parser.add_argument("--once", action="store_true", help="Process current images once, then exit.")
    parser.add_argument("--interval", type=float, default=2.0, help="Watch interval in seconds.")
    args = parser.parse_args()

    validate_environment()
    WATCH_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[auto] watching: {WATCH_DIR}")
    print(f"[auto] runs: {RUNS_DIR}")

    while True:
        candidates = sorted(
            path
            for path in WATCH_DIR.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES and not path.name.startswith(".")
        )

        for image_path in candidates:
            if wait_until_file_stable(image_path):
                try:
                    process_image(image_path)
                except Exception as exc:  # Keep watcher alive for later files.
                    print(f"[error] failed to process {image_path}: {exc}")

        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
