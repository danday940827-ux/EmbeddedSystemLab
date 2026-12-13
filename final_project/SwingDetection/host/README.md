# Host 程式用途

目前使用 **104 Hz / TAIKO_PEAK_V1**。所有 Python 檔維持同一層，避免破壞 GUI、遊戲、測試的匯入與本機資料路徑；舊功能共用模組不能直接刪除。

## 啟動與日常使用

| 檔案 | 用途 |
| --- | --- |
| `start_gui.cmd` → `live_plot.py` | 調校 GUI、六軸曲線與事件顯示 |
| `start_game.cmd` → `taiko_game.py` | 太鼓遊戲 |
| `start_server.cmd` → `tcp_server.py` | 文字 TCP 接收／協定解析，供連線診斷 |
| `requirements.txt` | Python 套件版本 |

GUI、遊戲、文字接收器共用 TCP 8002，同時只開一個。安裝、Wi-Fi 與燒錄見 [專案 README](../README.md)，操作見 [現行指南](../docs/current/README.md)。

## 最新版使用的模組

| 檔案 | 用途 |
| --- | --- |
| `live_plot.py`、`tcp_server.py`、`sensor_config.py` | 接收、解析、畫圖與感測器設定 |
| `recording.py`、`recording_panel.py` | CSV／JSON 錄製、預期序列與操作介面 |
| `analyze_recordings.py`、`analyze_diagnostics.py` | GUI 的摘要與峰值診斷輸出，也可離線分析 |
| `taiko_board.py`、`taiko_core.py`、`taiko_sound.py` | 遊戲板端連線、時間同步、譜面判定與音效 |
| `songs/` | 遊戲歌曲、譜面與授權說明 |

## 舊版功能，但仍是目前匯入依賴

| 檔案 | 保留原因 |
| --- | --- |
| `direction_calibration.py` | `live_plot.py` 仍匯入，供舊方向模式校正 |
| `direction_profile.py` | GUI／遊戲仍匯入，供舊模式校正檔載入與還原 |
| `or_reference.py` | 被方向校正與研究程式引用；本身是舊 OR／方向偵測重播 |

Peak V1 不使用舊方向 gate；保留這些檔案不表示目前必須做方向校正。

## 離線研究與版本比較（不是即時偵測程式）

| 檔案 | 分類 |
| --- | --- |
| `gesture_baselines.py`、`gesture_followup.py` | 候選演算法與 guarded peak Python 參考；亦供 Peak V1 一致性驗證 |
| `evaluate_peak_ratio.py` | 新增比例 1.5／1.0 單項對照、輸入雜湊與兩組 C／Python 全決策核對；需本機錄製及兩個 C 執行檔 |
| `verify_peak_firmware.py` | 歷史比例 1.5 的 C／Python 一致性重播；其 C 執行檔須明確以 profile 0 編譯，不能拿 v1.0 預設 1.0 執行檔比對；目前兩組比例請用 evaluate_peak_ratio.py |
| `evaluate_gesture_baselines.py`、`evaluate_gesture_followup.py`、`evaluate_hit_priority.py` | 離線基準、後續規則與保留擊打取捨比較；研究候選不等於韌體已啟用 |
| `study_gestures.py`、`study_acceleration.py` | 舊手勢／加速度研究與參數分析 |
| `replay_c_gestures.py`、`compare_direction_window.py` | 舊分類器 C／Python 比對與方向視窗實驗 |

研究程式仍留原位，因為彼此有匯入關係，部分使用相對於 `host/` 的 recordings 路徑。全新 checkout 沒有原始錄製，不能直接重現歷史資料結果。

## 開發驗證與本機檔案

- `test_*.py`：Python 測試。`test_peak_protocol.py` 檢查峰值協定／錄製；`test_gesture_baselines.py`、`test_gesture_followup.py`、`test_hit_priority.py` 檢查研究參考；其餘涵蓋 GUI、串流、遊戲與舊版相容功能。
- `fake_board.py`：模擬 TCP 板子；`taiko_testenv.py`：遊戲測試環境支援。兩者不是使用真板子時的啟動入口。
- `recordings/`、`taiko_logs/`、本機校正 JSON、`.venv/`、快取和截圖的分類見 [完整對照表](../PROJECT_LAYOUT.md)。

不需錄製資料的既有峰值測試，在此目錄執行：

```powershell
.\.venv\Scripts\python.exe -m unittest test_gesture_baselines test_gesture_followup test_hit_priority test_peak_protocol
```
