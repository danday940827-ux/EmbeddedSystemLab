# SwingDetection — 空中 DON／KA 手勢辨識期末專題

使用 B-L475E-IOT01A1 的 LSM6DSL 收集六軸慣性資料，在板端辨識右手空中揮擊的 DON／KA，再透過 Wi-Fi/TCP 傳給電腦 GUI。專案位於 `final_project/SwingDetection`，由 Lab2 獨立延伸，原始 `lab2` 保留。

硬體：STM32L475VGT6／B-L475E-IOT01A1。開發環境：Windows、STM32CubeIDE 2.2.0、Python＋Tkinter＋Matplotlib。

## 2026-11-26 更新2

   去看docs裡面的檔案

## 2026-11-26 更新

本次從「判斷有沒有揮動」進一步加入：

- **板端 DON／KA 辨識**：陀螺儀方向能量、短動作視窗及冷卻／安靜恢復狀態機；不再依賴舊 SWING 的 800 mg 門檻與 700 ms 冷卻。
- **分類事件傳輸**：傳送 DON／KA；不確定的候選只增加診斷次數，不強制分成其中一類。
- **GUI 分類顯示**：DON／KA 分開計數、紅／藍事件標記，另顯示板端累計與不確定候選；重送事件去重。
- **電腦端切換模式**：調校模式傳六軸 IMU＋事件＋狀態；事件模式只傳事件與低頻狀態。GUI 等板端 ACK 後才確認切換，重連重新查詢。
- **同步六軸收集**：52 Hz、加速度 ±4 g、陀螺儀 ±1000 dps；FIFO 依 gyro XYZ → accel XYZ 讀取，維持 mg／mdps 單位。
- **標記錄製與分析**：DON／KA／OTHER／IDLE、train／test、倒數錄一筆、自動 CSV＋JSON、品質檢查、排除試次及分析圖。修正下一筆錄製失敗提示被舊成功訊息覆蓋的問題。

**此更新需要重新燒錄並重新啟動 GUI。** 最新操作與協定請見 [DON／KA 指南](DON_KA_GUIDE.md)；收集資料請見 [收集指南](COLLECTION_GUIDE.md)。

## 架構與目前參數

```text
LSM6DSL 六軸 FIFO（52 Hz）
    → STM32 讀取樣本 → 陀螺儀偏移補償 → 手勢狀態機
    → DON／KA → Wi-Fi／TCP（port 8002）→ Python GUI
                   ↑                       ↓
                   └──── 模式指令與 ACK ────┘
```

本版針對 **右手、板面朝上、USB 向左** 的固定握法：DON 是直下空揮，KA 是向右外側斜下空揮；不需要敲擊實體鼓。

| 判定項目 | 本版設定 |
| --- | --- |
| 動作開始 | 合成角速度至少 90°/s，連續 2 筆 |
| 分析視窗 | 觸發前 3 筆＋觸發後至少 200 ms |
| DON | Y 軸能量占比至少 55%，正向 GY 峰值至少 80°/s |
| KA | Z 軸能量占比至少 55%，正向 GZ 峰值至少 80°/s |
| 再次待命 | 距觸發起點至少 350 ms，且低於 25°/s 連續 8 筆 |

參數位於 `Inc/gesture_detector.h`。使用 train IDLE 估計的固定陀螺儀偏移，沒有自動校正；詳細單位與條件見指南。

## 匯入、燒錄與啟動

1. 保留本資料夾完整目錄結構。CubeIDE → File → Import → General → Existing Projects into Workspace，選取：
   `firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/STM32CubeIDE`。
   匯入 **SwingDetection**，不要勾 Copy projects into workspace。
2. 在應用程式的 `Inc` 目錄，從 `wifi_config.example.h` 建立 `wifi_config_local.h`，填入自己的 2.4 GHz WPA2 設定。真實憑證不在 repo 中，該本機檔案由 Git 忽略。
3. 修改 `Src/main.c` 的 RemoteIP，指向電腦目前 Wi-Fi IPv4，port 維持 8002。程式內的預設值只是開發時的本機位址，換網路必須更新；`0.0.0.0` 只供電腦監聽。
4. CubeIDE Refresh（F5）→ Build → Debug 燒錄 `Debug/SwingDetection.elf` → Resume（F8）。不要沿用指向 Lab2_WiFi.elf 的設定。
5. 在 host 目錄建立 Python 環境：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_gui.cmd
```

6. GUI 按「開始接收」，監聽 `0.0.0.0:8002`。關閉其他占用 8002 的接收器，必要時允許 Windows 防火牆。
7. 確認顯示「板端咚／咖辨識已啟用」。開機先靜止約 1 秒，再以固定握法測試。

ST-LINK 序列埠為 115200／8N1／無流量控制，應看到 `GESTURE READY: DON/KA`。文字接收可在 host 執行 `.venv\Scripts\python.exe tcp_server.py --host 0.0.0.0 --port 8002`。

## 協定概要

每行以 LF 結束。IMU 加速度為 mg、角速度為 mdps（除以 1000 得 °/s）。

```text
INFO,IMU6_V1,52,4,1000
CLASSIFIER,TAIKO_GYRO_V1
IMU,seq,time_ms,ax_mg,ay_mg,az_mg,gx_mdps,gy_mdps,gz_mdps
EVENT,event_id,peak_time_ms,DON
EVENT,event_id,peak_time_ms,KA
STATUS,time_ms,DEBUG|EVENT_ONLY,gesture_total,data_drop,event_drop,sample_gaps
COUNTS,time_ms,don_total,ka_total,unknown_total
CMD,1,GET_MODE
ACK,1,MODE,DEBUG
CMD,2,SET_MODE,EVENT_ONLY
ACK,2,MODE,EVENT_ONLY
```

STATUS／COUNTS 約每 2 秒傳送。GUI 的本次接收次數與板端累計分開顯示；未知候選不等於 OTHER，也不占事件 ID。
舊 DATA、SWING 與 significant motion 仍可解析，但不會被當成新的 DON／KA。詳細重送、去重、模式與錯誤處理見指南。

## 驗證狀態

| 功能 | 狀態 |
| --- | --- |
| 前版 SWING、Wi-Fi 傳輸與三軸 GUI | 2026-11-19 已成功燒錄並完成基本實機驗證 |
| 六軸資料收集 | 使用者已完成 train／test 錄製並產生分析 |
| 本版 DON／KA 韌體 | ARM GCC／CubeIDE 編譯通過，0 errors／0 warnings |
| 電腦端 | 28 項 Python 測試通過，涵蓋 GUI、TCP、分類計數、模式與錄製／分析 |
| C 程式 | 狀態機、FIFO 整合及 90 筆實際資料重播通過；候選／分類／時間戳與 Python 規則一致 |
| 新版實際 DON／KA 操作、連續揮動與端到端延遲 | **尚未上板驗證** |

參數僅用 train 選擇，再以另一個 session 的 test 驗證：

| 類別 | train | test |
| --- | --- | --- |
| DON | 20／20 正確 | 10／10 正確 |
| KA | 18／20 正確、2 次未觸發 | 10／10 正確 |
| OTHER | 10／10 未誤觸發 | 5／5 未誤觸發 |
| IDLE | 10／10 未誤觸發 | 5／5 未誤觸發 |

此結果是單人固定握法、分開錄製試次的離線驗證，不能視為其他握法、使用者或連續節奏的 100% 準確率。
原始動作 CSV／JSON 與本機分析輸出位於 `host/recordings/`，由 Git 忽略，這次沒有上傳。程式與重播工具有保留，沒有附帶本機資料的複本。

Python 測試：在 host 目錄執行 `.venv\Scripts\python.exe -m unittest discover -v`。
C 狀態機／本機資料重播方式見 [DON／KA 指南](DON_KA_GUIDE.md)。

## 限制與待辦

- 在 52 Hz 下，觸發後約 211～212 ms 才完成決策，再加上 FIFO 處理、同步 Wi-Fi 阻塞與網路延遲。目前適合基本展示，尚不適合高速連打或嚴格節奏判定。
- 新版六軸 4 KB FIFO 約可保存 6.5 秒。Wi-Fi 呼叫仍同步執行；FIFO 溢位或讀取異常會中斷候選並重設，不能復原缺失資料。
- DATA 佇列 256 筆、事件佇列 64 筆；離線過久可能丟資料／事件，診斷計數會反映。沒有應用層事件 ACK、持久化或跨重啟 exactly-once 保證。
- 舊 swing_detector.h 保留為歷史參考，現行韌體不再呼叫舊 SWING 演算法；不使用 significant motion 中斷代替咚／咖判定。
- 下一步是上板測試 DON／KA 各 10 次、交替動作、一般搬動、模式切換與重連，再評估提前峰值判斷和更低延遲。

## 主要檔案

| 檔案 | 用途 |
| --- | --- |
| firmware/.../Inc/gesture_detector.h | 板端 DON／KA 狀態機與可調參數 |
| firmware/.../STM32CubeIDE/Application/User/swing_stream.c | FIFO 六軸讀取與事件 ID |
| firmware/.../Src/main.c | Wi-Fi／TCP、事件佇列、模式與狀態傳送 |
| firmware/.../Inc/mode_control.h | 模式指令解析 |
| host/live_plot.py、tcp_server.py | GUI、雙向 TCP 與協定解析 |
| host/recording.py、recording_panel.py | 錄製、自動存檔與品質檢查 |
| host/analyze_recordings.py、study_gestures.py | 資料摘要與 train／test 規則分析 |
| host/replay_c_gestures.py、tests/ | C 重播與軟體測試 |

## 前版實測截圖

下圖為前版 SWING 基本實機驗證，不代表本次 DON／KA 已完成上板測試。

![前版 SWING：三軸曲線、事件與接收計數](docs/screenshots/swing_detection_verified.png)

## 來源與授權

基於 ST STM32CubeL4 V1.18.2 WiFi_Client_Server，保留 HAL／CMSIS／BSP 的原始著作權與各目錄授權。LSM6DSL 設定參考 [ST 官方 datasheet](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf)。
