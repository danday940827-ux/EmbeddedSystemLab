> 歷史文件：本文保留當時版本；最新版操作請見 [現行 README](../../README.md)。文內門檻、校正與延遲不可直接套用 Peak V1。

# DON／KA 空中手勢資料收集

最新 V4 量程為 ±8 g，GUI 依 INFO 保存實際量程並保留舊 ±4 g 相容。以下 ±4 g 與 3900 mg 的敘述屬舊錄製版本；最新量程／校正保存請見 [V4 指南](RANGE_CALIBRATION_GUIDE.md)。

本指南說明帶標籤的六軸資料錄製與初步分析。最新韌體已加入板端 DON／KA 分類，詳見 [DON_KA_GUIDE.md](DON_KA_GUIDE.md)；錄製流程與原始資料格式維持不變。
請先固定右手握法，收集單次動作，再比較兩種手勢的特徵。

## 先燒錄與啟動

本次新增陀螺儀與六軸協定，**需要重新燒錄**，不是只更新電腦程式。

1. 在 CubeIDE 選取目前的 `SwingDetection` → Refresh（F5）→ Build。
2. 確認 `Src/main.c` 的 RemoteIP 是電腦目前的 Wi-Fi IPv4。
3. Debug 燒錄 → Resume（F8）。序列埠 115200／8N1，應看到 `IMU6 FIFO 52Hz accel +/-4g gyro +/-1000dps`。
4. 關閉舊 GUI 與文字接收器，再雙擊 `host/start_gui.cmd`，按「開始接收」。
5. 選擇調校模式，按「套用模式」，等板端確認。畫面應有加速度與角速度兩組三軸曲線。
6. 等資料穩定約 2 秒，再按主視窗的「資料收集 DON／KA」。若只有舊版 DATA、沒有六軸 INFO／IMU，錄製會拒絕開始並提示更新韌體。

既有 Python 環境可直接沿用，沒有增加套件。若環境尚未建立，在 host 目錄執行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_gui.cmd
```

## 如何錄一筆

1. 填寫固定握法，例如「元件面朝掌心、USB 端朝手腕」。這只是範例，請照你的實際握法寫；同一 session 不要換握法。
2. 選標籤與用途。第一批使用 `train`。
3. 按「錄一筆」，或在非文字輸入欄位按 Space。
4. **倒數 3 秒**：把右手放到固定準備姿勢。
5. **錄製約 3 秒**：前約 0.8 秒保持姿勢；看到「動作一次！」時做一次動作；最後收手回位並靜止。跟隨畫面提示，不需要計算毫秒。
6. 等顯示「已存檔」。不需要觸發 SWING，也不需要手動匯出；三秒內的準備、揮擊、回彈與回位資料都會留下。
7. 如果做錯、做了兩次、被 USB 線拉動、握法改變，按「排除上一筆」再重錄。這會更新 metadata，保留原 CSV 供檢查，不刪檔。

取消倒數不會產生新試次。中止已開始的錄製，或錄製期間斷線、換模式、時間重置、超時，都會保存部分資料並標記不可用。
若儲存失敗，資料仍在記憶體；先修正磁碟／路徑問題再按「重試儲存」，不要直接關閉程式。

## 四種標籤

| 標籤 | 右手動作 |
| --- | --- |
| DON | 從固定準備姿勢直直向下空揮一次，再收手回位 |
| KA | 從相同準備姿勢向右外側斜下空揮一次，再收手回位 |
| OTHER | 一般搬動、調整姿勢或輕晃；不是刻意的 DON／KA |
| IDLE | 整段保持靜止，包含畫面出現動作提示的時間 |

OTHER 每筆可以挑一種日常動作，各筆之間增加變化。DON／KA 先用自然、中等幅度，不必猛甩；此階段只需空揮，不敲擊物體。

## 建議數量與資料分組

先各錄 DON／KA 5 筆，加上 IDLE 3 筆，檢查六軸圖與警示。確認沒有持續掉樣或飽和後再補足：

| 用途 | DON | KA | OTHER | IDLE |
| --- | ---: | ---: | ---: | ---: |
| train：找特徵與調規則 | 20 | 20 | 10 | 10 |
| test：獨立驗證 | 10 | 10 | 5 | 5 |

可交替錄 DON 與 KA，避免兩類只在不同時段錄製。先保持握法與中等速度，之後再另外記錄不同速度／幅度。

**test 請另開一次 GUI，產生新的 session，再選 test**。中間休息、重新拿起裝置，但維持相同握法定義；不要把同一次動作的相鄰樣本拆到 train／test。這有助於檢驗規則對新動作是否有效。

## 存在哪裡

收集視窗會顯示完整路徑，預設為：

```text
SwingDetection/host/recordings/<UTC時間_隨機sessionID>/
  trial_0001_DON.csv
  trial_0001_DON.json
  trial_0002_KA.csv
  trial_0002_KA.json
  analysis/
    features.csv
    summary.json
    examples.png
```

每次開啟 GUI 建立新的 session ID，避免覆蓋舊資料。收集視窗關閉再開，仍使用同一個 session。
CSV 與 JSON 都必須保留。每筆 JSON 記錄標籤、train／test、right hand、握法、感測設定、起迄時間、樣本數、狀態與品質警示。
資料夾預設被 Git 忽略，不會自動上傳；也不會保存 SSID、Wi-Fi 密碼或電腦 IP。

CSV 欄位：

```text
seq,board_ms,relative_ms,ax_mg,ay_mg,az_mg,gx_mdps,gy_mdps,gz_mdps,host_rx_monotonic_ns
```

- `board_ms`／`relative_ms`：板端樣本時間與試次內相對時間，用於動作分析。
- 加速度單位 mg，包含重力；約 1000 mg = 1 g。
- 角速度單位 mdps；除以 1000 是 °/s，例如 35000 mdps = 35 °/s。GUI 下半部已轉成 °/s。
- `host_rx_monotonic_ns`：電腦接收時間，用於查看批次傳送與阻塞；不是揮擊發生時間，也不是 UTC 時間。

## 品質警示與分析

每筆約三秒、52 Hz，正常約 157 筆。錄製使用接收執行緒直接收集，獨立於 GUI 畫面更新，沒有依靠舊版 SWING 門檻篩選樣本。

| 警示 | 意義／處理方式 |
| --- | --- |
| sequence_gap／sample_interval | 序號或板端間隔不連續，檢查網路／FIFO 診斷後重錄 |
| accel_clipping／gyro_clipping | 接近感測器數位滿刻度；先減小幅度。若經常發生，需要調量程與協定後再錄，勿混用未知單位 |
| board_loss | 板端回報資料丟棄或取樣中斷計數增加 |
| too_few_samples | 未收滿預期資料量 |
| connection_changed／stream_timeout | 斷線、停止接收或沒有持續資料 |
| clock_reset／mode_changed | 板子重置或錄製中切換模式 |
| buffered_replay | 三秒板端資料在過短電腦時間內到齊，可能是在補送舊資料，無法可靠對應動作提示；等穩定後重錄 |

在收集視窗按「產生分析摘要與範例圖」：

- `summary.json`：各用途／類別可用筆數與警示統計。
- `features.csv`：各軸正負峰值、RMS、初始基線及相對轉角等特徵。
- `examples.png`：每類第一筆通過格式檢查且未排除的六軸範例圖，不是所有試次的平均圖。

分析只使用品質通過且未手動排除的試次。初始基線取前 0.5 秒平均，因此錄製開始時請保持姿勢；這不是完整重力／姿態補償。相對轉角也不是絕對姿態角。**品質通過只代表資料連續與單位完整，不保證動作做對，更不代表 DON／KA 已能自動辨識。**

也可以在 host 目錄執行：

```powershell
.\.venv\Scripts\python.exe analyze_recordings.py "recordings\<session資料夾>"
```

完成後可將 train 與 test 的 session 資料夾分別壓縮，連同 CSV、JSON 與分析結果提供給我們下一步比較。不要只交圖，後續需要原始資料。

## 韌體設定與驗證範圍

本版固定 52 Hz、加速度 ±4 g（0.122 mg/LSB）、陀螺儀 ±1000 dps（35 mdps/LSB），FIFO 依序讀 gyro XYZ、accel XYZ；啟動丟棄第一組，檢查 FIFO pattern，異常時重設並標記序號缺口。
設定依 [ST LSM6DSL datasheet](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf) 的 FIFO 資料順序、CTRL1_XL／CTRL2_G 與靈敏度表。

板端 DEBUG 現在傳 `IMU,seq,time_ms,ax,ay,az,gx,gy,gz`，連線先送 `INFO,IMU6_V1,52,4,1000`；舊 DATA 仍可顯示三軸，但無法開始六軸錄製。
最新 EVENT_ONLY 傳 DON／KA 事件、STATUS 與分類 COUNTS。原始錄製版本使用 SWING；最新韌體已改為 DON／KA 分類事件，不影響原始六軸錄製。

新增陀螺儀後 4 KB FIFO 約可保存 **6.5 秒**，原本加速度單獨約 13 秒的數字不再適用。同步 Wi-Fi 呼叫仍可能阻塞；這不是硬即時收集系統。
板端時間以 FIFO 啟用時間與 52 Hz 樣本序號推估，有啟動相位誤差與時鐘漂移；電腦提示與板端取樣沒有精準時鐘同步，三秒錄製視窗保留動作前後空間。

已完成 ARM GCC 編譯、C FIFO 模擬與 Python 錄製／存檔／分析／GUI／TCP 測試。**此六軸錄製版本尚未經實際板子測試**；前版揮動與傳輸成功不代表本次陀螺儀順序、量程與雙向傳輸負載已經上板確認。第一次先錄少量試次並檢查資料品質。
