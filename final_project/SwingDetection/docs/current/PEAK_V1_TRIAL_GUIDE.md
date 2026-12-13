# Peak V1 操作與比例對照

**2026-12-13 v1.0：使用者已上板採用比例 1.0，並完成兩首譜面全良。現行預設 SWING_PEAK_RATIO_PROFILE=1；下方首次試用與比例實驗記錄保留原時間脈絡，1.5 已是歷史對照。見 [完成紀錄](V1_0_RELEASE.md)。

## 本次版本

預設啟用 TAIKO_PEAK_V1。保留 104 Hz、加速度 ±8 g、陀螺儀 ±1000 deg/s、既有 Wi-Fi 設定及 RemoteIP（請設定接收電腦在同區網的 IPv4，port 8002）。未由 Codex 燒錄。

新事件方式：正向 gyro Y/Z 局部峰 → 至少下降 40 deg/s → 正峰至少為前 400 ms 同軸反向峰的 1.0 倍（v1.0；下方歷史實驗另有 1.5） → 通過後才占用 80 ms 峰間保護。峰高起點 90 deg/s、兩軸主軸占比 55%。每個未確認峰最長保留 400 ms；不是固定收集 200 ms 後才發事件。

這是固定板軸與握法的實驗：板面朝上、USB 朝左，+GY=DON、+GZ=KA。新方法不使用原本加速度方向校正；GUI 會明確顯示此點，舊方向校正按鈕不適用。不要為新方法重做舊校正。原本 SET_DIRECTION 指令保留供切回舊版使用。

純平移且手腕幾乎不旋轉可能漏判。此版優先保留擊打，一般搬動與回位仍可能產生事件，需保留誤判資料。

## 燒錄與確認

1. 關閉舊 GUI 與遊戲，避免同時占用 8002。
2. CubeIDE 專案 Refresh（F5）、Build，再 Run 燒錄。若使用 Debug，按 F8 繼續執行。
3. 關閉後重開 host/start_gui.cmd，按開始接收。若 IP 改變，先更新 RemoteIP 再建置燒錄。
4. GUI 應顯示「峰值實驗 V1」；串口 115200/8N1 應看到 GESTURE READY: PEAK_V1。
5. 選調校模式，開資料收集，應顯示「峰值診斷 V1：已支援」。若還是舊版，確認燒錄 ELF 路徑及重新執行。

## 第一輪先錄 20 筆

另開 GUI 建立新 session，用途選 test，固定握法。

| 組別 | 標籤／預期序列 | 備註 | 筆數 |
|---|---|---|---:|
| 單擊基準 | DON／DON | 新峰值V1 自然或輕揮 | 5 |
| 單擊基準 | KA／KA | 新峰值V1 自然或輕揮 | 5 |
| C 同類雙擊 | OTHER／DON DON | 新峰值V1 快，強→弱或弱→強 | 5 |
| D 異類雙擊 | OTHER／DON KA | 新峰值V1 快，強→弱或弱→強 | 5 |

倒數後先靜止，提示時完成預期序列，最後回位並靜止。不要為讓偵測成功而刻意猛甩；若動作確實做對卻漏擊或多算，請保留。只有操作錯誤或錄製品質不符才排除。

先以手感及原始波形確認「真正動作是否被抓到」。需要精確逐擊時間與實際發聲延遲時，再用少量同步影片／標記補足 ground truth；事件數足夠不等於沒有漏擊。

## 診斷檔案

CSV 六軸格式不變；JSON 記錄 classifier=TAIKO_PEAK_V1 與 PEAK_CONFIG。candidate_traces 新增 axis、peak_mdps、opposite_mdps、peak_reason：1 接受、2 反向主峰較強、3 峰間保護、4 未確認峰逾時。新版紀錄完成的峰值決策，不使用舊版 stage=1 的 200 ms 候選開始，因此不要把舊 started 數當新版峰值總數。

按產生分析摘要，diagnostic_summary.json 比較預期／實際序列，candidate_traces.csv 保存上述接受／拒絕原因。新舊協定皆可讀取；混合舊飽和診斷與新峰值欄位也可匯出。

## 切回原偵測器

編輯 firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/Inc/detector_config.h：

```c
#define SWING_USE_PEAK_V1 0
```

重新 Build 並燒錄即回到 TAIKO_DIRECTION_V4（含之前的同峰值去重）；改為 1 則啟用新方法。切換不是即時 GUI 指令。切回後才使用舊方向校正。

## 已完成驗證

- 139 筆有效錄製的 C/Python 接受事件、onset/peak/decision 時間、峰高與全部峰值拒絕原因逐筆一致，結果在 host/recordings/peak_firmware_v1/parity.json。
- C 核心測試包含跨軸拒絕不占保護、間斷重設、32 位元時間戳回繞。
- 新舊串流路徑編譯；FIFO 整合測試檢查 104 Hz、事件編號及峰值診斷。
- Python GUI／錄製／遊戲接收相關 35 項測試通過。
- 韌體 Debug 建置 0 errors、0 warnings。

上板實際資料負載、Wi-Fi 狀況與人的動作仍需第一輪試錄確認。使用者已完成首次上板試錄；仍需弱擊、強弱連擊與跨軸案例的後續驗證。

## 2026-12-13：正反峰比單項實驗（完成後採為 v1.0）

以下為當時實驗步驟；v1.0 已採用 1.0，預設值為 1。保留 `Inc/detector_config.h` 中的編譯選項：

```c
#define SWING_PEAK_RATIO_PROFILE 1  /* 0 = 歷史 1.5；1 = v1.0 預設 1.0 */
```

若要上板試 1.0，改為 1，確認 `SWING_USE_PEAK_V1=1`，再 Refresh、Build、Run 燒錄並重開 GUI。沒有自動燒錄；只有重開 GUI 不會改變板子演算法。改回 0 並重編燒錄可回到基準。其他門檻、104 Hz、80 ms 保護與握法都不變。

GUI 開啟資料收集後，應顯示「正反峰比 1.0 · 比例放寬實驗」（基準顯示 1.5）；以實際收到的 PEAK_CONFIG 為準，JSON 會保存實際分子／分母。CLASSIFIER 維持 TAIKO_PEAK_V1，不能只靠 classifier 名稱分辨本次實驗。

先新建 test session，備註填「ratio1.0，其他參數不變」。建議先錄 KA 單擊 5 筆、DON 單擊 5 筆、強 DON→弱 KA 5 筆、強 KA→弱 DON 5 筆、一般搬動 5 筆；雙擊標籤 OTHER 並填對預期序列。強弱只需自然可控制的幅度，不需猛甩。保留漏判、誤分類與額外事件；需要比較同人同握法的新 1.5 session，不能只拿舊資料當對照。

### 離線結果與適用限制

171 筆有效錄製：139 筆歷史基準與首次上板 32 筆（另排除原已標記無效的 1 筆）。C 兩組設定與各自 Python 的全部事件、時間、峰高和拒絕原因一致。原始 CSV／JSON 未修改；首次上板 6–12 筆單擊標籤修正沿用既有 `analysis/board_trial_results.json`，manifest 保存來源與雜湊。

| 資料與指標 | 基準 1.5 | 實驗 1.0 |
| --- | ---: | ---: |
| 歷史正樣本完整序列相符 | 95/98 | 95/98 |
| 歷史負樣本有事件 | 11/41 | 12/41 |
| 首次上板正樣本完整序列相符 | 25/27 | 26/27 |
| 首次上板正樣本額外事件數 | 0 | 0 |
| 首次上板一般搬動有事件 | 3/5 | 3/5 |

上板 session 第 11 筆 KA 被救回（360.395 / 258.440 ≈ 1.394）；第 23 筆弱 KA 先占保護仍未解決。歷史 081901 session 第 23 筆新增 KA 誤觸，第 28 筆原本一個 DON 誤觸變兩個 DON。這是已看過資料的探索結果，沒有逐擊真實時間，不能稱作 recall、盲測或新版已上板改善。

重播工具：`host/evaluate_peak_ratio.py`，需本機錄製與兩個分別以 `-DSWING_PEAK_RATIO_PROFILE=0/1` 編譯的 `tests/test_peak_detector.c` 執行檔。

```powershell
# 從 host/ 執行；C 執行檔需先自行編譯
.\.venv\Scripts\python.exe evaluate_peak_ratio.py --baseline-exe ../tests/test_peak_ratio_0.exe --relaxed-exe ../tests/test_peak_ratio_1.exe
```

輸出在本機 `host/recordings/peak_ratio_ab_v1/`：summary、逐筆 results、changed sequences 及含輸入／程式／執行檔雜湊的 manifest。新 checkout 沒有錄製時無法重現此批結果。
