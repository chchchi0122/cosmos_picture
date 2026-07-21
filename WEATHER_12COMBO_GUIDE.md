# Cosmos Auto Weather Transfer Guide

This guide documents the workflow we used to run Cosmos Transfer on a single input image and generate 12 weather/time variations.

This repository is a wrapper only:

- It does not include `cosmos-transfer2.5`
- It does not include `cosmos-predict2.5`
- It does not include model weights
- It does not modify the core Cosmos repositories

The wrapper prepares input folders, configuration files, logs, and output folders, then calls the core repositories to do the actual inference.

The 12 output variants are:

- 3 weather types: clear, cloudy, rainy
- 4 time periods: dawn, noon, dusk, night
- Total outputs per input image: 12

The workflow uses `scripts/auto_pipeline.py` as a thin wrapper around `cosmos-transfer2.5` and `cosmos-predict2.5`.

## What This Guide Covers

- What to install
- What folders are expected
- How the wrapper connects to the Cosmos repos
- How to verify the GPU environment
- How to run one image through the pipeline
- How to generate the 12-combo weather set
- Where outputs are saved

## Prerequisites

### Required Hardware

- An NVIDIA GPU
- Enough VRAM for Cosmos Transfer 2.5
- Access to the shared machine if you are using the same setup as this repo

### Required Repositories

This workflow assumes the following folders already exist side by side:

- `cosmos_picture`
- `cosmos-predict2.5`
- `cosmos-transfer2.5`

Example layout:

```text
/home/itri/Desktop/ccchang/cosmos-lab/
  cosmos_picture/
  cosmos-predict2.5/
  cosmos-transfer2.5/
```

### Required Python Environments

The pipeline uses the virtual environments inside the Cosmos repos:

- `cosmos-transfer2.5/.venv`
- `cosmos-predict2.5/.venv`

You do not need to create a new environment if those already exist.

### How The Wrapper Connects

The wrapper reads the template JSON files from this repo, then runs:

- `cosmos-transfer2.5/examples/inference.py` for Transfer
- `cosmos-predict2.5/examples/inference.py` for Predict

So the wrapper itself only generates config files and organizes outputs. The actual models live in the Cosmos repos.

### Required Local Paths

The pipeline expects:

- `templates/transfer/`
- `templates/predict/`
- `.hf-home/` for Hugging Face cache

The pipeline also writes runs to:

- `runs/`

## Things You May Need To Install

If the repos were already set up, most dependencies are already present. The most important items to check are:

- `Pillow`
- `uv`
- `flash-attn` matching your CUDA / PyTorch build
- NVIDIA driver and GPU runtime
- `ffmpeg` runtime bundled by the repo

If `flash_attn_2` is missing during Transfer startup, install the matching `flash-attn` wheel into `cosmos-transfer2.5/.venv`.

## First-Time Environment Check

Run these checks before starting:

```bash
nvidia-smi
```

If the command shows your GPU model and driver version, the GPU is visible.

Then check the Transfer virtual environment:

```bash
/home/itri/Desktop/ccchang/cosmos-lab/cosmos-transfer2.5/.venv/bin/python -V
```

And confirm the wrapper script exists:

```bash
ls /home/itri/Desktop/ccchang/cosmos_picture_repo/scripts/auto_pipeline.py
```

## Input Image Preparation

The pipeline accepts a single image file:

- `.png`
- `.jpg`
- `.jpeg`
- `.webp`

The script will:

1. Copy the input into a new `runs/run_XXX_*/input/` folder
2. Save the original as `original.png` or `original.jpg`
3. Create `input_preprocessed.png`
4. Resize/crop the image to `1280x704`

You do not need to manually create `input_preprocessed.png`.

## Recommended Usage

If you want the cleanest reproduction of our test process, use `scripts/auto_pipeline.py` directly from the repo root.

The wrapper does these steps automatically:

1. Copy the source image into a new run folder
2. Save `original.png` or `original.jpg`
3. Create `input_preprocessed.png`
4. Generate one Transfer config per variant in the template
5. Run Transfer on each variant
6. Optionally feed Transfer outputs into Predict

### Run One Image Through Transfer

This is the basic command:

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab/cosmos_picture_repo
python3 scripts/auto_pipeline.py \
  --input /path/to/your_input.png \
  --task environment_weather_12combo \
  --transfer on \
  --predict off
```

### Example Using the Bridge Photo

This is the same bridge image we used during testing:

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab/cosmos_picture_repo
python3 scripts/auto_pipeline.py \
  --input /home/itri/Desktop/ccchang/cosmos-lab/cosmos_picture_repo/runs/run_014_environment_weather_night_bridge_sky_input/input/original.png \
  --task environment_weather_12combo \
  --transfer on \
  --predict off
```

### Example Using the Human-Focused Photo

If you want to reproduce the human-focused input test:

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab/cosmos_picture_repo
python3 scripts/auto_pipeline.py \
  --input /home/itri/Desktop/ccchang/cosmos-lab/cosmos_picture_repo/runs/run_016_environment_weather_crisp_human_site_photo/input/input_preprocessed.png \
  --task environment_weather_12combo \
  --transfer on \
  --predict off
```

## 12-Combo Template

The 12-combo template is stored here:

- `templates/transfer/environment_weather_12combo.json`

It generates these 12 variants:

1. `clear_dawn`
2. `clear_noon`
3. `clear_dusk`
4. `clear_night`
5. `cloudy_dawn`
6. `cloudy_noon`
7. `cloudy_dusk`
8. `cloudy_night`
9. `rainy_dawn`
10. `rainy_noon`
11. `rainy_dusk`
12. `rainy_night`

## What The Template Tries To Do

The prompt is intentionally conservative:

- Preserve composition
- Preserve subject placement
- Preserve object identities
- Preserve original colors as much as possible
- Only change lighting, weather, and atmosphere
- Do not invent a sky if the input has no sky
- Do not add or remove objects

This matters because weather transfer can otherwise drift into:

- clothing changes
- object recoloring
- scene rewriting
- hallucinated background changes

## Output Structure

Each run creates a new folder under `runs/`, for example:

```text
runs/run_018_environment_weather_12combo_original/
```

Inside you will see:

```text
run_018_environment_weather_12combo_original/
  input/
    original.png
    input_preprocessed.png
  transfer/
    configs/
    outputs/
  logs/
  manifest.json
  status.json
```

Each variant gets its own output folder, such as:

```text
transfer/outputs/01_clear_dawn/
transfer/outputs/02_clear_noon/
transfer/outputs/12_rainy_night/
```

## How To Read The Results

Each variant folder typically contains:

- `.json` - saved inference arguments
- `.txt` - text output
- `.jpg` - generated result
- `_control_edge.jpg` - the control visualization
- `config.yaml` - resolved Cosmos config
- `console.log` - runtime log
- `debug.log` - debug log

## Status Files

The pipeline writes two helpful metadata files:

- `manifest.json`
- `status.json`

`manifest.json` records:

- source input path
- preprocessed image path
- template path
- generated variant configs
- output directories

`status.json` records:

- `created`
- `running_transfer`
- `running_predict`
- `done`

## Recommended Order Of Operations

Use this sequence:

1. Verify the GPU is visible with `nvidia-smi`
2. Confirm `cosmos-transfer2.5/.venv` exists
3. Confirm `.hf-home` exists
4. Prepare the input image
5. Run `scripts/auto_pipeline.py` with the desired template
6. Wait for `status.json` to become `done`
7. Open the generated `.jpg` files in `transfer/outputs/`

## If You Want To Run Predict Too

Predict is optional and off by default in our weather-transfer workflow.

If you want to turn it on:

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab/cosmos_picture_repo
python3 scripts/auto_pipeline.py \
  --input /path/to/your_input.png \
  --task environment_weather_12combo \
  --transfer on \
  --predict on
```

Predict will use the template in:

- `templates/predict/simple_motion.json`

## How Transfer And Predict Differ

Transfer changes the look of a single input image:

- weather
- time of day
- atmospheric conditions
- some appearance details if the prompt is not restrictive enough

Predict turns an image into a short continuous video:

- It keeps the same scene structure
- It adds motion over time
- It is closer to image-to-video than to a still image edit

If you only want to compare weather conditions, run Transfer only.
If you want to show a scene moving, run Transfer plus Predict.

## Troubleshooting

### 1. `flash_attn_2` Missing

If Transfer fails during startup and complains about `flash_attn_2`, install the matching `flash-attn` package into the Transfer virtual environment.

### 2. `libavformat.so.60` Missing

This usually means the ffmpeg runtime path was not set correctly. The pipeline already injects:

- `PATH` to the repo ffmpeg runtime
- `LD_LIBRARY_PATH` to the repo ffmpeg library folder

Use `scripts/auto_pipeline.py` instead of calling Cosmos Transfer manually if possible.

### 3. No GPU Visible

If `nvidia-smi` fails:

- check the machine assignment
- check whether another user or job is holding the GPU
- try again on the GPU-enabled host

### 4. Color Drift Or Clothing Drift

If the generated image changes clothing or recolors major objects:

- use a more conservative weather prompt
- prefer bright cloudy / clear daylight first
- avoid starting with the hardest combinations, such as rainy night
- keep the prompt focused on lighting and atmosphere only

## Notes On Reproducibility

The 12-combo workflow is deterministic at the script level in the sense that each variant gets a stable config. The current wrapper keeps the same seed across variants to reduce identity drift, so weather and time become the main differences instead of random per-variant changes.

## Suggested Next Step

If you want to publish this on GitHub, a good follow-up is to include:

- the `templates/transfer/environment_weather_12combo.json` file
- a short README section describing the 12 variants
- one or two example run folders excluded by `.gitignore`
