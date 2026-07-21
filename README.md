# Cosmos Auto 自動化流程

這個 repo 是 `cosmos-lab` 的自動化包裝層。它的目標不是重新實作 Cosmos 模型，而是提供一個固定、可重現的工作流程，讓你只要準備圖片，就能串接：

- Cosmos Transfer
- Cosmos Predict

重點是：

- 這個 repo **不包含** `cosmos-transfer2.5` 本體
- 這個 repo **不包含** `cosmos-predict2.5` 本體
- 這個 repo **不包含** 模型權重
- 這個 repo **不修改** 兩個核心 repo 的原始程式碼
- 這個 repo 只負責建立任務、生成設定檔、整理輸出、記錄流程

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

## 開始之前

這個 repo 不是獨立可執行的完整專案，請先準備好以下環境：

- `cosmos-lab/auto/` 本身
- `cosmos-lab/cosmos-transfer2.5/`
- `cosmos-lab/cosmos-predict2.5/`，如果你要跑 Predict
- NVIDIA GPU 與可用的 CUDA 環境
- 對應的 Python 虛擬環境與依賴套件
- Hugging Face 登入與快取資料夾

建議的目錄結構如下：

```text
/path/to/cosmos-lab/
  auto/
  cosmos-transfer2.5/
  cosmos-predict2.5/
```

如果核心 repo 不在這個位置，`auto/scripts/auto_pipeline.py` 會找不到它們。

## 這個 repo 和核心 repo 的關係

你需要把這個 repo 放在 `cosmos-lab` 同一層，讓腳本知道去哪裡找核心 repo。

建議目錄長這樣：

```text
/path/to/cosmos-lab/
  auto/
  cosmos-transfer2.5/
  cosmos-predict2.5/
```

其中：

- `auto/` 是這個 repo 的內容
- `cosmos-transfer2.5/` 是 Cosmos Transfer 本體
- `cosmos-predict2.5/` 是 Cosmos Predict 本體

`auto/scripts/auto_pipeline.py` 會直接呼叫這兩個 repo 裡的：

- `cosmos-transfer2.5/.venv/bin/python`
- `cosmos-transfer2.5/examples/inference.py`
- `cosmos-predict2.5/.venv/bin/python`
- `cosmos-predict2.5/examples/inference.py`

所以如果核心 repo 不在預期位置，流程就會失敗。

## 這個 repo 不包含什麼

這個 repo 只保留流程、模板和說明，不會包含：

- Cosmos Transfer / Predict 本體
- 模型權重
- `runs/` 內的執行紀錄
- `input/` 內的測試圖片
- Hugging Face token
- 巨大的輸出影片或圖片

如果你要把它當成保存檔，GitHub 上建議保留這類內容：

- `README.md`
- `WEATHER_12COMBO_GUIDE.md`
- `scripts/*.py`
- `templates/**/*.json`
- `.gitignore`
- `input/` 空資料夾
- `runs/` 空資料夾

為了讓空資料夾也能被版本控制，通常會在裡面放 `.gitkeep` 或其他占位檔。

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

  input/                      # 保留資料夾本身，但內容清空
  runs/                       # 保留資料夾本身，但內容清空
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

### 1. 先確認環境

在跑任何東西之前，先確認這些路徑存在：

```bash
ls /path/to/cosmos-lab/cosmos-transfer2.5
ls /path/to/cosmos-lab/cosmos-predict2.5
```

如果你只想跑 Transfer，也至少要有：

```bash
ls /path/to/cosmos-lab/cosmos-transfer2.5
```

### 2. 只建立資料夾和設定檔，不真的跑 Cosmos

```bash
cd /path/to/cosmos-lab
cosmos-predict2.5/.venv/bin/python auto/scripts/auto_pipeline.py \
  --input /path/to/image.png \
  --task fire_extinguisher \
  --dry-run
```

### 3. 只跑 Transfer，不跑 Predict

```bash
cd /path/to/cosmos-lab
cosmos-predict2.5/.venv/bin/python auto/scripts/auto_pipeline.py \
  --input /path/to/image.png \
  --task fire_extinguisher \
  --transfer on \
  --predict off
```

### 4. 跑 Transfer，並把 Transfer 產出的圖片交給 Predict 生成影片

```bash
cd /path/to/cosmos-lab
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

## Transfer 怎麼串接

Transfer 的串接方式是：

1. 你提供一張輸入圖片
2. `auto_pipeline.py` 會把圖片複製進新的 `runs/run_XXX_*/input/`
3. 會先自動預處理成 `input_preprocessed.png`
4. 會依照你選的 task 模板產生多個 Transfer config
5. 會用 `cosmos-transfer2.5` 執行每個 config
6. 每個 variant 都會輸出到自己的資料夾

也就是說，這個 repo 的角色是「自動生成 Cosmos Transfer 需要的輸入與設定」，不是自己生成圖片模型。

### Transfer 的實際執行位置

真正執行的是：

- `cosmos-transfer2.5/examples/inference.py`

這個 repo 只是幫它準備好：

- `-i` config
- `-o` output 資料夾
- input image
- run manifest
- log 檔

## Predict 怎麼串接

Predict 是接在 Transfer 後面的可選步驟。

流程如下：

1. Transfer 先生成一批圖片
2. `auto_pipeline.py` 把每一張 Transfer 結果當作 Predict 的輸入
3. Predict 讀取 `templates/predict/simple_motion.json`
4. Predict 再把每張圖片延伸成短影片

### Predict 的實際執行位置

真正執行的是：

- `cosmos-predict2.5/examples/inference.py`

同樣地，這個 repo 只負責：

- 產生 Predict config
- 指定輸入圖片
- 收集影片輸出

### Predict 會做什麼

Predict 比較像「圖片轉短影片」：

- 保留原始鏡頭感
- 保留場景結構
- 加入一些連續自然動作
- 讓畫面看起來像一段短影片

它不是單純的縮時攝影，但你可以把它調成比較接近時間流動的感覺。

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

## 這個 repo 沒有包含什麼

為了讓 GitHub repo 輕量化、也方便分享，以下內容不應該放進這個 repo：

- `cosmos-transfer2.5/`
- `cosmos-predict2.5/`
- 模型權重
- Hugging Face cache
- 生成出來的大量圖片或影片
- 暫存 run 資料夾

如果你要讓別人重現你的流程，他們需要：

1. 有這個 repo
2. 有 `cosmos-transfer2.5`
3. 有 `cosmos-predict2.5`，如果要跑 Predict
4. 有可用 GPU 環境
5. 有對應的 Python 虛擬環境和依賴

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

- `README.md`
- `WEATHER_12COMBO_GUIDE.md`
- `scripts/*.py`
- `templates/**/*.json`
- `.gitignore`

不建議上傳：

- `input/`
- `runs/`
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
