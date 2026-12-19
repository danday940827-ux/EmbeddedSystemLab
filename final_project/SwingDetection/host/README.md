> 此目錄是 Wi-Fi 備用 host 與共用模組；這裡的 `start_game.cmd` 使用 Wi-Fi。正式 BLE 雙手請從專案根目錄 `start_game.cmd` 啟動。 完整[安裝、燒錄與啟動指南](../README.md)。

# Host 程式用途

2026-12-17：共用 `tcp_server.py` 已支援 DEV／DEMO、左右手與版本的 BUILD 標籤；原版遊戲可接收兩種韌體，沒有新增遊戲分支或修改計分／校正。展示筆電請依 [更新與啟動步驟](../docs/current/LAPTOP_HANDOFF.md)；不要只更新遊戲單檔。

v1.2已支援雙手遊戲、左右獨立校正、心跳恢復與熱點測試。現行操作見 [v1.2](../docs/current/V1_2_RELEASE.md)；下方有日期的架構整理與驗證段落是歷史紀錄，當時的「尚未雙手」不適用最新版。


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
| `board_transport.py` | 共用 TCP 接收、指令佇列、斷線重連與接收端時間戳；不載入 GUI／遊戲 |
| `board_events.py` | 共用 BoardEvent／BoardHit 與 Kind／Align 型別，保留裝置與手別 |
| `live_plot.py`、`tcp_server.py`、`sensor_config.py` | GUI、線上協定解析與感測器設定 |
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
- `fake_board.py`：模擬 TCP 板子；`taiko_testenv.py`：保留舊匯入的空相容模組，不再假造 GUI 套件。兩者不是使用真板子時的啟動入口。
- `recordings/`、`taiko_logs/`、本機校正 JSON、`.venv/`、快取和截圖的分類見 [完整對照表](../PROJECT_LAYOUT.md)。

不需錄製資料的既有峰值測試，在此目錄執行：

```powershell
.\.venv\Scripts\python.exe -m unittest test_gesture_baselines test_gesture_followup test_hit_priority test_peak_protocol
```


## 2026-12-15：共用傳輸與事件格式

這輪是 v1.0 之後的架構整理，尚未加入雙手同時連線；現行單手預設與啟動方式不變，也不需燒錄。程式分工：

```text
板子 TCP → tcp_server.parse_message → board_transport.Receiver
                                      ├─ BoardEvent → GUI／錄製
                                      └─ BoardEvent → BoardLink → BoardHit → 遊戲
```

| 欄位 | 意義 |
| --- | --- |
| `BoardEvent.kind`、`payload` | 所有訊息的統一外層格式；原有解析結果、封包與錄製 ingest 內容不變 |
| `received_ms` | 在接收執行緒 emit 開始時取得的 perf_counter 毫秒；早於錄製處理／佇列等待，不以主畫面輪詢時間取代 |
| `device_id` | 電腦端指定的穩定裝置身分，預設 single；不拿會變動的來源 IP／port 當永久 ID |
| `hand` | left／right／unknown；目前預設 right，尚未開放遊戲選手介面 |
| `generation` | 同一 Receiver 的 TCP 連線代次；重連會增加，與板子重啟不同，不能用它讓補送事件重新計分 |
| `BoardHit` | 接受的 DON／KA：保留事件 ID、板端峰值時間、各計時方式的 host_ms，再帶入裝置／手別／連線代次 |

現階段每個 Receiver／BoardLink 只擁有一個指定裝置；未實作同埠多客戶端、握手識別、自動左右手配對或雙手譜面。未來新增裝置需各自維護連線、時鐘同步、重啟偵測與去重狀態。打擊去重鍵為 device_id＋kind＋event_id＋peak_ms，不包含 generation，保留重連補送不重複計分的行為。

相容介面：`live_plot.Receiver` 與 `taiko_core.Kind/Align/BoardHit` 仍可匯入，但正式定義分別移至共用模組；BoardEvent 可用舊的 kind, payload 方式解包。BoardLink 仍接受既有測試使用的 `(kind, (stamp, payload))`，實際 TCP 路徑全部輸出 BoardEvent。遊戲不再依賴 live_plot、Tk 或 matplotlib；GUI 本身仍需它們。

遊戲 CSV 保留原有時間／判定欄位，在尾端追加 device_id、hand、generation；既有 CSV 不修改。GUI 原始錄製 schema 與感測器資料格式保持原樣。未來要做多裝置錄製時，再擴充對應資料來源及 session 管理。

驗證：全套既有及新增測試 135 項通過；補充日誌來源欄位後，共用傳輸專項 5 項通過。包含真 TCP 分包／合包／重連、指令防止跨連線補送、GUI／錄製、時間校正、模擬網路抖動與遊戲判定。新增無 GUI 套件匯入測試、接收時間保留、裝置來源與跨裝置同事件 ID 測試。尚待使用者實機重玩確認手感。


2026-12-15 新增兩段取樣時鐘同步實驗：`test_sample_clock_sync.py` 驗證名義取樣時鐘→HAL→host、epoch 回退與延遲批次判定。新協定與燒錄步驟見 [遊戲指南](../docs/current/TAIKO_GAME.md)。`board_events.PeakEvent` 保留 epoch 與兩欄解包相容；舊 `EVENT` 仍支援。


v1.1 發布範圍、已完成 Demo 實測與未來展示版精簡規劃見 [v1.1 更新紀錄](../docs/current/V1_1_RELEASE.md)。目前仍保留所有開發工具；私人資料／設定不提交。


左手 A2 獨立測試：執行 `start_gui_left.cmd`（8003），操作與建置見 [左手測試指南](../docs/current/LEFT_HAND_TRIAL.md)。

雙手遊戲已加入：沿用 `start_game.cmd`，先關閉調校 GUI；見 [雙手遊戲試用](../docs/current/DUAL_HAND_GAME.md)。

傳輸診斷已加入：遊戲自動寫入 `*-performance.csv`，`analyze_performance.py` 可產生摘要；見 [診斷指南](../docs/current/TRANSPORT_DIAGNOSTICS.md)。
