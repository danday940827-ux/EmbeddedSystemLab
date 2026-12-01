# 太鼓遊戲

板子辨識出的 DON／KA 揮擊會即時變成太鼓遊戲裡的打擊。沒有板子時可以用鍵盤玩。程式在 `host/`，與 GUI 共用同一個 `.venv`。

## 安裝

在 `host` 目錄執行一次（`requirements.txt` 已含 `pygame-ce==2.5.8`）：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS 改用 `.venv/bin/python`。

## 啟動

- Windows：在 `host` 目錄執行 `start_game.cmd`。
- macOS：在 `host` 目錄執行 `.venv/bin/python taiko_game.py`。

遊戲啟動時就會監聽 `0.0.0.0:8002`，與 GUI 相同。兩者同時只能開一個，先關閉 GUI。Windows 第一次執行時要允許防火牆。

## 操作

| 畫面 | 按鍵 |
| --- | --- |
| 選曲 | ↑↓ 選曲、Enter／Space 開始、Tab 切換對齊方式、C 進入校正、Esc 離開 |
| 遊戲 | F、J 咚，D、K 咖，Esc 返回選曲 |
| 結算 | Space 再玩一次，Esc 返回選曲 |
| 校正 | 跟著後 8 拍各打一下，結束後 Enter 儲存，Esc 取消 |

畫面最下方的狀態列顯示板子連線、是否為事件模式、時鐘同步筆數與目前的對齊方式。

## 用板子玩

1. 先開遊戲，再開板子或按 RESET。板子的 RemoteIP 設定與 GUI 相同。
2. 連線後遊戲會自動送出 `SET_MODE,EVENT_ONLY`。
3. 若 `host/direction_settings.json` 有 GUI 存過的方向校正，而板子回報 `(0, 0)`，遊戲會自動送一次 `SET_DIRECTION` 還原。遊戲不會改寫這個檔案。沒有校正檔時，請先用 GUI 依[方向校正指南](DIRECTION_GUIDE.md)完成校正。
4. 選曲前先等幾秒，讓狀態列的時鐘同步累積幾筆。板子時鐘的漂移要 10 秒以上的資料才估得準。
5. 第一次在某台電腦上用板子玩時，按 C 做一次校正。

## 時間對齊

板子在揮擊峰值後約 212 ms 才送出事件，Wi-Fi 還會再加上延遲與抖動。遊戲提供兩種方式把事件換回揮擊當下的歌曲時間，按 Tab 切換：

| 方式 | 計算 | 特性 |
| --- | --- | --- |
| `RECEIVE` | 電腦收到事件的時間減去固定偏移 | 簡單，但 Wi-Fi 抖動直接變成判定誤差 |
| `BOARD_CLOCK`（預設） | 用事件內的 `peak_time_ms` 加上板子時鐘到電腦時鐘的對應 | 扣掉延遲與抖動，需要時鐘同步 |

時鐘同步用 STATUS／COUNTS／DIAG 內的板端時間。板子用 MSI 內部振盪器，時鐘可能快慢約 0.6 %，所以同步同時估計時差與速度差（Theil-Sen 斜率加最小值濾波）。板子重開機時同步歸零。Wi-Fi 重新連線不歸零。

事件最快在揮擊後約 0.2 秒才到，所以連線中的音符會多等 `board_grace_ms`（預設 400 ms）才判為 miss。判定字會比揮擊晚出現，這是硬體延遲。

假板子 TCP 測試（延遲 212 ms，抖動 ±60 ms，每次 10 下）量到的誤差：

| 板子時鐘漂移 | `RECEIVE` 最大誤差 | `BOARD_CLOCK` 最大誤差 |
| --- | --- | --- |
| 0 ppm | 約 74 ms | 約 16 ms |
| −6000 ppm，中途重新連線 | 約 74 ms | 約 2–4 ms |

這是模擬結果，實機數字要用下方的紀錄檔量。

## 校正

校正畫面用 BPM 100 的節拍器，先聽 4 拍，再跟著 8 拍各打一下。鍵盤與板子分開計算。板子同時算出兩種對齊方式的中位數。至少打到 6 下的來源才會儲存。

結果存在 `host/taiko_local.json`，每台電腦各自一份，不進 git。可設定的鍵：

| 鍵 | 預設 | 用途 |
| --- | --- | --- |
| `key_offset_ms` | 0 | 鍵盤偏移 |
| `board_offset_ms` | `{"RECEIVE": 230, "BOARD_CLOCK": 0}` | 板子兩種對齊方式的偏移 |
| `align` | `"BOARD_CLOCK"` | 目前對齊方式 |
| `board_grace_ms` | 400 | 連線中延後判 miss 的時間 |
| `audio_offset_ms` | 0 | 整體畫面與聲音的偏移 |
| `port` | 8002 | 監聽埠 |

## 紀錄檔

每次用板子玩都會在 `host/taiko_logs/` 產生一個 CSV，每下揮擊一列。欄位包含 `event_id`、`peak_ms`、收到時間、兩種對齊方式各自的歌曲時間與離最近同色音符的誤差 `dt_receive`／`dt_board_clock`，以及實際判定。同一組揮擊可以直接比較兩種方式。這個資料夾不進 git。

## 譜面

譜面在 `host/charts/*.tja`，格式是 TJA 的子集：`TITLE`、`BPM`、`OFFSET`（秒，取負號：`-2.0` 表示第一小節在 2 秒處）、`WAVE`（相對於譜面檔的音檔路徑，留空時用節拍器）。`#START` 與 `#END` 之間每小節以 `,` 結尾，`0` 休止、`1` 咚、`2` 咖，平均分配在 4/4 小節內。

板子要距上一下至少 350 ms，且手靜止 8 筆（約 154 ms）才能接下一下，所以遊戲會警告間隔小於 500 ms 的音符。

| 譜面 | 音樂 | 說明 |
| --- | --- | --- |
| `demo.tja` | 節拍器，BPM 120 | 練習用 |
| `ninja2.tja` | `songs/ninja-adventure-2.ogg`，BPM 120，44 秒 | 第 19–20 小節為間隔 500 ms 的連打 |

音樂來源與授權（CC0）見 [songs/CREDITS.md](host/songs/CREDITS.md)。BPM 與第一拍位置是用 librosa 從音檔量出。

## 沒有板子時測試

`fake_board.py` 會像板子一樣連上遊戲並回應指令：

```powershell
.\.venv\Scripts\python.exe fake_board.py --every 1
```

在它的視窗輸入 `d` 或 `k` 再按 Enter 會送出一下 DON 或 KA；`--every 1` 每秒自動交替送出。`--latency`、`--jitter`、`--drift` 可設定延遲、抖動與時鐘漂移。

自動測試：

```powershell
.\.venv\Scripts\python.exe -m unittest test_taiko_core test_taiko_game test_taiko_board -v
```

## 檔案

| 檔案 | 用途 |
| --- | --- |
| `taiko_core.py` | 譜面解析、判定、時鐘同步、校正計算，不依賴 pygame |
| `taiko_board.py` | 包裝 GUI 的 `Receiver`：時間戳、去重、事件模式、方向還原 |
| `taiko_game.py` | 畫面、音效、主迴圈 |
| `taiko_sound.py` | 合成的咚、咖與節拍器 |
| `fake_board.py` | 假板子 |
| `taiko_testenv.py` | 測試用，沒有 tkinter 的環境才替代 GUI 模組 |
| `test_taiko_*.py` | 測試 |
