> BLE 曲庫管理：`ble/charts/`、`ble/songs/`、`ble/chart_templates/`；工具 `ble/host/check_charts.py`。固定來源快照 `ble/upstream_game/` 不作日常製譜編輯。

> v1.3：正式 BLE 實作位於 `ble/`；根目錄 `start_game.cmd` 啟動 BLE 雙手，`start_game_wifi.cmd` 啟動 Wi-Fi 備用。安裝及燒錄見 [README](README.md)。

# 檔案用途與版本對照

目前更新：2026-12-16 **v1.2 / 104 Hz / TAIKO_PEAK_V1 / 正反峰比 1.0**，仍預設 RECEIVE，另可選新版 BOARD_CLOCK 同步。資料夾整理保留 CubeIDE 專案、Python 匯入與資料位置；雙手、熱點與連線恢復詳見 [v1.2紀錄](docs/current/V1_2_RELEASE.md)。

## 先看哪裡

2026-12-17 新增展示韌體 `1.2-demo.1`：`Inc/build_profile.h` 控制輸出政策，`Demo_Left`／`Demo_Right` 分開建置產物；原開發組態與研究工具保留。指南見 [展示韌體](docs/current/DEMO_FIRMWARE.md) 與 [展示筆電](docs/current/LAPTOP_HANDOFF.md)。

| 位置 | 用途 | 使用最新版時 |
| --- | --- | --- |
| [README.md](README.md) | 現行功能、參數、建置、限制 | 第一個閱讀入口 |
| [docs/current/](docs/current/README.md) | Peak V1 操作、遊戲、換電腦 | 日常使用 |
| [docs/archive/](docs/archive/README.md) | 52 Hz、方向／視窗偵測、歷史上板記錄 | 只供回顧或切回舊版 |
| [docs/research/](docs/research/README.md) | 研究依據與尚待驗證設計 | 不代表已啟用功能 |
| [CHANGELOG.md](CHANGELOG.md) | 依日期保存各版演進 | 以最新條目為準 |
| `firmware/` | STM32 原始碼、BSP、HAL、CMSIS 與建置設定 | 保留完整結構 |
| [host/](host/README.md) | GUI、遊戲、錄製、分析及相容模組 | 依用途表選用 |
| [tests/](tests/README.md) | C 測試與 mocks | 開發驗證，不是啟動程式 |

## 韌體：哪些是現行，哪些是相容路徑

以下檔名位於 `firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/`。

| 檔案／位置 | 分類 | 原因 |
| --- | --- | --- |
| `Src/main.c`、`Src/` 的連線與驅動程式 | 現行共用 | 初始化、Wi-Fi、TCP 與板端執行流程 |
| `Inc/detector_config.h` | 現行設定 | `SWING_USE_PEAK_V1=1` 為最新版；`SWING_PEAK_RATIO_PROFILE=0/1` 選歷史 1.5／v1.0 預設 1.0，修改後須重編燒錄 |
| `Inc/peak_detector.h` | 現行核心 | guarded gyro peak detector |
| `Inc/swing_stream.h` | 現行共用 | 六軸 FIFO／事件串流與偵測器整合 |
| `Inc/mode_control.h` | 現行共用 | DEBUG／EVENT_ONLY 傳輸模式 |
| `Inc/gesture_detector.h` | 共用＋舊版 | Peak V1 引用其中型別、bias 與保護設定；同時保留方向／視窗偵測器，不能整份移走 |
| `Inc/swing_detector.h` | 歷史 SWING 路徑 | 保留舊功能與測試，不是目前 DON／KA 峰值核心 |
| `STM32CubeIDE/` | 現行建置入口 | 匯入專案與燒錄路徑保持不變 |
| `firmware/Drivers/`、中介軟體及其他支援目錄 | 建置依賴 | SDK 內含範例或舊檔名不表示可以刪除 |

共用 TCP 與事件型別已在 2026-12-15 抽成 `host/board_transport.py`、`host/board_events.py`；時鐘同步與未來展示版規劃見 [v1.1 更新紀錄](docs/current/V1_1_RELEASE.md)；資料欄位與後續雙手界線見 [host 架構說明](host/README.md#2026-12-15共用傳輸與事件格式)。

## 本機資料與產物

以下若存在，皆維持原位，不以檔案日期直接判定新舊。

| 位置 | 性質 | 處理原則 |
| --- | --- | --- |
| `host/recordings/` | 原始 CSV／JSON、manifest、研究輸出 | 依每筆 classifier、sensor、PEAK_CONFIG 分辨版本；不批次搬移，避免破壞重播路徑 |
| `host/taiko_logs/` | 遊戲實測記錄 | 保留作診斷，不是原始碼 |
| `host/direction_settings.json` | 舊方向模式的本機校正 | Peak V1 不需重做；相容程式仍保留 |
| `host/taiko_local.json`、`.bak` | 本機遊戲延遲與畫面校正 | 目前遊戲仍使用，不能當舊版資料刪除 |
| `**/wifi_config_local.h` | 私人 Wi-Fi 設定 | 保持本機，不提交 |
| `host/.venv/`、`**/__pycache__/` | 執行環境／快取 | 可重建；不是版本備份 |
| `.build-workspace/`、`**/Debug/`、`**/Release/`、`*.log`、`tests/*.exe`、`*.o` | 建置／測試產物 | 不是歷史原始碼；本次不刪除 |

這些私人設定、錄製與產物原則上由 `.gitignore` 排除。歷史文件中的門檻、校正、延遲與測試數字只適用其記錄版本。

## v1.2 新增位置

- `Inc/board_profile*.h`：共用選手與左右手本機目的地設定範例；真實 *_local.h 忽略提交。
- `STM32CubeIDE/Debug_Left` / `Debug_Right`：分開輸出，不提交產物。
- `host/start_gui_left.cmd`：左手8003，原始錄製放 recordings/left。
- `host/taiko_board.DualBoardLink`：兩個獨立BoardLink，遊戲共用判定。
- `host/performance_log.py`、`analyze_performance.py`：傳輸／畫面／恢復階段診斷；taiko_logs仍不提交。
- `test_dual_board.py`、`test_heartbeat_recovery.py`、`test_transport_diagnostics.py`：雙手、心跳與診斷回歸。
- `tests/test_hand_polarity.c`、`build_wifi_io_timeout_test.py`：左右手極性與實際SPI函式故障注入。
