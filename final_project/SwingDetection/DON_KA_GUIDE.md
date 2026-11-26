# DON／KA 板端辨識第一版

板端現在直接使用三軸陀螺儀，將一次空中揮擊判定為 DON、KA 或未確定候選。
依據使用者錄製的 train／test 設計，適用於 **右手、板面朝上、USB 向左** 的固定握法。
此階段用於基本動作展示，尚未完成高速連打或節奏遊戲的低延遲驗證。

## 啟動與燒錄

1. 關閉舊版 Python GUI／文字接收器，避免占用 port 8002。
2. CubeIDE 選取目前的 SwingDetection → Refresh（F5）→ Build。
3. 確認 `Src/main.c` 的 RemoteIP 仍是電腦 Wi-Fi IPv4。
4. Debug 燒錄 → Resume（F8）。重置後先保持準備姿勢靜止約 1 秒。
5. 雙擊 `host/start_gui.cmd`，按「開始接收」。
6. GUI 應顯示「板端咚／咖辨識已啟用」，可見 DON／KA 本次接收計數、板端累計及未確定候選次數。
7. 若仍只收到舊版 SWING，請確認燒錄的是 `Debug/SwingDetection.elf`，且 GUI 已重新啟動。

115200／8N1 序列埠啟動訊息為 `GESTURE READY: DON/KA`。有辨識事件時會印出類別、ID、峰值時間、決策時間與觸發到決策的間隔。

## 實測步驟

1. **靜止 10 秒**：DON／KA 應不增加。
2. **慢速單次 DON**：直下空揮、收手並靜止，間隔約 1 秒，做 10 次，記錄 DON／KA／漏判數。
3. **慢速單次 KA**：右外側斜下空揮、收手並靜止，同樣做 10 次。
4. **交替動作**：DON、KA 交替各 5 次，先維持約每秒一次，再嘗試每秒兩次。
5. **一般搬動**：緩慢抬手、左右平移、轉腕與回位，記錄有無錯誤事件。
6. **回彈／持續晃動**：觀察一次揮擊是否只計一次；動作之間沒有安靜恢復時，可能不會辨識下一擊，這是目前的防重複設計。
7. 切到事件模式，確認三軸停傳後 DON／KA 仍更新，每約 2 秒有狀態與板端累計；切回調校模式確認曲線恢復且計數不因切換歸零。
8. 停止接收再重連，確認既有事件重送不增加重複次數；板端斷電／重置會歸零，GUI 的本次接收計數則在按「開始接收」時重設。

請回報每組「實際做幾次、GUI DON 幾次、KA 幾次」，以及是否有明顯延遲、重複或未確定候選增加。
新功能 **尚未實際燒錄／上板驗證**；先前六軸資料收集與 SWING 成功，不等於此版 DON／KA 已實機成功。

## 判定規則

實作位於 `Inc/gesture_detector.h`，由 FIFO 每組六軸樣本呼叫，不依賴舊版 SWING。

| 項目 | 設定 |
| --- | --- |
| 資料 | 52 Hz，陀螺儀 mdps，先扣除固定靜止偏移 |
| 初始待命 | 合成角速度低於 25°/s，連續 8 筆 |
| 開始觸發 | 合成角速度至少 90°/s，連續 2 筆 |
| 分析 | 保留觸發前 3 筆，累計觸發後至少 200 ms |
| DON | Y 軸平方和占總平方和至少 55%，且正向 GY 峰值至少 80°/s |
| KA | Z 軸平方和占總平方和至少 55%，且正向 GZ 峰值至少 80°/s |
| 未確定 | 有候選，但兩類條件都不滿足；只增加診斷計數，不傳擊打事件 |
| 恢復 | 決策後重新累計連續 8 筆低於 25°/s，且距上次觸發起點至少 350 ms |

固定偏移為 train 的 IDLE 中位數：GX=2.520、GY=-3.955、GZ=-0.875 °/s。
本版 **不會自動重新估計偏移**，以便維持先前已驗證的規則。開機靜止是為了進入待命狀態，不代表做了自動校正。
若換板子、握法、持板角度或溫度變化造成漂移，應重新檢查資料與規則，而不是假設門檻仍通用。

能量以 64-bit 整數平方和累計，不計算平方根；正常實測數位範圍下乘法與能量比較不超出 int64。
回彈負峰不會單獨滿足正向峰值條件；冷卻與安靜恢復另外降低一次動作重複觸發的機會。
FIFO 溢位、錯誤讀取重設或明顯時間缺口會清除進行中的候選；陀螺儀接近數位滿刻度也會重設偵測器，需再次安靜後才待命。

原 `swing_detector.h` 保留作為前版與測試參考，**目前韌體不再呼叫其 800 mg／700 ms 判斷**。

## 訊息與 GUI

既有 IMU 格式、INFO 與模式指令維持不變；連線時另外宣告辨識功能：

```text
INFO,IMU6_V1,52,4,1000
CLASSIFIER,TAIKO_GYRO_V1
EVENT,1,12345,DON
EVENT,2,13500,KA
STATUS,14000,DEBUG,2,0,0,0
COUNTS,14000,1,1,3
```

- EVENT 格式是 `EVENT,id,peak_time_ms,DON|KA`。ID 在兩類事件間共用，UNKNOWN 不占事件 ID。
- 峰值時間為決策視窗內該類主軸正峰的樣本時間，不是 Wi-Fi 接收時間，也不是實體接觸時間。
- STATUS 第 4 欄的累計為已辨識 DON＋KA 總次數，其餘 data_drop／event_drop／sample_gaps 欄位不變。
- COUNTS 為 `COUNTS,time_ms,don_total,ka_total,unknown_total`，每約 2 秒與 STATUS 一起傳送。
- UNKNOWN 計數只表示未通過分類的候選數，不等於 OTHER 次數或動作漏判數。
- DEBUG 傳 IMU＋事件＋狀態，EVENT_ONLY 傳事件＋狀態。切換不清除偵測器或事件累計。
- GUI 用紅色標 DON、藍色標 KA；接收計數與板端累計分開顯示。相同類型／ID／時間重送會去重。
- 舊 SWING 仍可接收，但獨立顯示，不會被當成 DON 或 KA；significant motion 不增加咚／咖次數。
- 六軸錄製、資料品質檢查與分析功能保留，不依賴新分類器有沒有觸發。

事件佇列仍為 64 筆，滿時丟新事件並增加 event_drop；板端類別累計會先更新，所以可能與 GUI 接收次數不同。
傳送失敗會保留未確認完整送出的事件供重連重試，但沒有應用層 ACK、boot ID、持久化或跨重啟 exactly-once 保證。
GUI 去重範圍仍限最近 256 個事件。

## 驗證與延遲限制

以既有 60 筆 train 與 30 筆 test 重播實際 C header，所有 DON／KA／UNKNOWN 候選與時間戳均與已鎖定的 Python 規則一致。
未依本次 test 調整門檻：train DON 20/20、KA 18/20，20 筆 OTHER／IDLE 沒有誤觸發；test DON 10/10、KA 10/10，10 筆 OTHER／IDLE 沒有誤觸發。
train 的兩次 KA 因主軸混合被拒絕；不是把它們硬改標為 DON。

這只是單人固定握法、分開錄製的試次結果，不代表連續節奏或不同使用者可達相同辨識率。
每次決策窗在 52 Hz 約需 211～212 ms，加上觸發判定、FIFO 處理等待、同步 Wi-Fi 阻塞與網路延遲，實際顯示會更晚。
目前 350 ms 與安靜恢復條件不適合高速連打；不要以它宣稱已達成節奏遊戲的低延遲需求。

已通過韌體編譯、C 狀態機／FIFO 整合測試與 28 項 Python GUI／TCP／錄製／分析測試。
資料與驗證輸出仍位於被 Git 忽略的 `host/recordings/gesture_study_v1/`，不會自動上傳原始動作資料或憑證。

## 重跑實際 C 重播

在 SwingDetection 目錄用主機 GCC（不是 ARM GCC）建立 runner：

```powershell
gcc -std=c11 -Wall -Wextra -Werror -Ifirmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/Inc tests/test_gesture_detector.c -o tests/test_gesture_detector.exe
.\tests\test_gesture_detector.exe
```

在 host 目錄執行（需保有本機資料）：

```powershell
.\.venv\Scripts\python.exe replay_c_gestures.py --executable ..\tests\test_gesture_detector.exe --study recordings\gesture_study_v1\locked_parameters.json --train recordings\20261126T051145Z_591312f6 --test recordings\20261126T052546Z_532236a1 --output recordings\gesture_study_v1\c_replay_verification.json
.\.venv\Scripts\python.exe -m unittest discover -v
```
