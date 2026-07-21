# Cosmos Auto 自動化流程

這個資料夾是 `cosmos-lab` 的自動化包裝層，目標是讓使用者只要準備圖片，就能用固定模板串接 Cosmos Transfer 與 Cosmos Predict。

重點：這裡不修改 `cosmos-predict2.5` 或 `cosmos-transfer2.5` 的核心程式碼，只在 `auto/` 裡建立任務、設定檔、輸出資料夾與紀錄。

## 目前設計

第一版採用半自動流程：

```text
使用者準備圖片
  ↓
auto 建立 run_XXX 任務資料夾
  ↓
圖片預處理成 1280x704
  ↓
依照 task template 產生多個 Transfer config
  ↓
可選：執行 Cosmos Transfer 產生多張情境圖片
  ↓
可選：把 Transfer 圖片交給 Cosmos Predict 生成影片
```

Predict 預設是關閉的，因為影片生成較耗時。建議先用 Transfer 產生多張圖片，確認哪幾張有展示價值後，再開 Predict。

## 資料夾結構

```text
auto/
  README.md
  .gitignore

  scripts/
    auto_pipeline.py          # 新版 Transfer/Predict 管線
    watch_and_generate.py     # 舊版 Predict-only MVP，先保留

  templates/
    transfer/
      environment_weather.json
      fire_extinguisher.json
      height_work.json
    predict/
      simple_motion.json

  input/                      # 本機放圖用，不上傳 GitHub
  runs/                       # 每次任務輸出，不上傳 GitHub
```

每次執行會建立：

```text
runs/run_001_task_name/
  input/
    original.png
    input_preprocessed.png

  transfer/
    configs/
    outputs/

  predict/
    configs/
    outputs/

  logs/
  manifest.json
  status.json
```

## 指令範例

只建立資料夾和設定檔，不真的跑 Cosmos：

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab
cosmos-predict2.5/.venv/bin/python auto/scripts/auto_pipeline.py \
  --input /path/to/image.png \
  --task fire_extinguisher \
  --dry-run
```

只跑 Transfer，不跑 Predict：

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab
cosmos-predict2.5/.venv/bin/python auto/scripts/auto_pipeline.py \
  --input /path/to/image.png \
  --task fire_extinguisher \
  --transfer on \
  --predict off
```

跑 Transfer，並把 Transfer 產出的圖片交給 Predict 生成影片：

```bash
cd /home/itri/Desktop/ccchang/cosmos-lab
cosmos-predict2.5/.venv/bin/python auto/scripts/auto_pipeline.py \
  --input /path/to/image.png \
  --task fire_extinguisher \
  --transfer on \
  --predict on
```

## 可用任務模板

目前 Transfer 模板：

- `environment_weather`：天氣與時段變化
- `fire_extinguisher`：滅火器安全稽核情境
- `height_work`：高處作業安全情境

目前 Predict 模板：

- `simple_motion`：把圖片轉成短影片的通用模板

## 模式說明

### 只跑 Transfer

```text
原始圖片 → 多張情境圖片
```

適合快速比較：

- 白天/夜晚
- 晴天/雨天
- 滅火器鏽蝕、變形、遺失
- 高處作業未戴安全帽、未正確掛安全繩

### Transfer + Predict

```text
原始圖片 → 多張情境圖片 → 每張圖片各自生成影片
```

適合展示：

- 場景變化後的動態影片
- 工廠或現場運作影片
- 安全情境的短片版本

## 重要紀錄檔

`manifest.json` 會記錄：

- 原始圖片路徑
- 預處理圖片路徑
- 使用的 template
- 產生的 Transfer config
- Transfer 輸出
- Predict 是否開啟
- Predict config 與輸出

`status.json` 會記錄目前任務狀態，例如：

- `created`
- `building_transfer_configs`
- `running_transfer`
- `running_predict`
- `done`

## GitHub 上傳建議

建議上傳：

- `auto/README.md`
- `auto/scripts/*.py`
- `auto/templates/**/*.json`
- `auto/.gitignore`

不建議上傳：

- `auto/input/`
- `auto/runs/`
- `__pycache__/`
- 大型模型檔
- Hugging Face token/cache
- Cosmos 生成影片輸出

## 下一步

第一版先確認手動指令流程可以運作。確認後可以再加入 watcher：

```text
把圖片丟進 auto/input/
  ↓
自動建立 run
  ↓
依照預設 task 執行
```

也可以再做一個簡單的 `tasks.json`，讓每張圖片指定不同任務類型，例如：

```json
{
  "image": "fire_extinguisher_001.png",
  "task": "fire_extinguisher",
  "predict": false
}
```
