# cosmos_picture

`cosmos_picture` is a small wrapper repository for reproducing a Cosmos Transfer workflow that edits a single input image into 12 weather/time variations.

It is designed to sit next to the Cosmos repositories:

- `cosmos-transfer2.5`
- `cosmos-predict2.5` optional, only needed if you also want Predict

## What This Repo Contains

- `scripts/auto_pipeline.py`
- `templates/transfer/environment_weather_12combo.json`
- `templates/predict/simple_motion.json`
- `WEATHER_12COMBO_GUIDE.md`

## What This Repo Does

The pipeline:

1. Copies one input image into a new run folder
2. Preprocesses it to `1280x704`
3. Builds one Transfer config per template variant
4. Runs Cosmos Transfer
5. Optionally runs Cosmos Predict on the generated images

## 12 Output Combos

The default transfer template generates 12 combinations:

- clear dawn
- clear noon
- clear dusk
- clear night
- cloudy dawn
- cloudy noon
- cloudy dusk
- cloudy night
- rainy dawn
- rainy noon
- rainy dusk
- rainy night

## Required Layout

Place this repository next to the Cosmos repos:

```text
workspace/
  cosmos_picture/
  cosmos-transfer2.5/
  cosmos-predict2.5/
```

## Quick Start

1. Make sure the Cosmos repos already exist beside this repo.
2. Put an input image into `input/` or pass a direct path to the script.
3. Run the pipeline from the repo root.

Example:

```bash
cd /path/to/workspace/cosmos_picture
python3 scripts/auto_pipeline.py \
  --input /path/to/your_input.png \
  --task environment_weather_12combo \
  --transfer on \
  --predict off
```

## Output

Each run creates a folder under `runs/`, for example:

```text
runs/run_001_environment_weather_12combo_your_input/
```

Inside you will find:

- `input/original.png`
- `input/input_preprocessed.png`
- `transfer/configs/`
- `transfer/outputs/`
- `logs/`
- `manifest.json`
- `status.json`

## Notes

- This repo does not include model weights.
- This repo does not include generated outputs.
- This repo expects the Cosmos repos to already be installed and configured.

