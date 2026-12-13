> 歷史文件：本文保留當時版本；最新版操作請見 [現行 README](../../README.md)。文內門檻、校正與延遲不可直接套用 Peak V1。

# 歷史版本說明（封存於 2026-12-12）

本頁保留升級至 104 Hz／TAIKO_PEAK_V1 前的 README。以下「目前／本版」均指當時版本，不能作為最新操作步驟；請回到 [最新 README](../../README.md)。文件連結已隨本次分類更新；程式與操作路徑仍以專案根目錄為準。

# SwingDetection — 空中 DON／KA 手勢辨識期末專題

使用 B-L475E-IOT01A1 的 LSM6DSL 收集六軸慣性資料，在板端辨識右手空中揮擊的 DON／KA，再透過 Wi-Fi/TCP 傳給電腦 GUI。專案位於 `final_project/SwingDetection`，由 Lab2 獨立延伸，原始 `lab2` 保留。

硬體：STM32L475VGT6／B-L475E-IOT01A1。開發環境：Windows、STM32CubeIDE 2.2.0、Python＋Tkinter＋Matplotlib。

## 太鼓遊戲（2026-12-03 本機整合）

已整合上游 `0c07576627` 的鍵盤與板子太鼓遊戲，包含選曲、判定、結算、時鐘同步與延遲校正。操作與實測步驟見 [太鼓遊戲指南](../current/TAIKO_GAME.md)。

先關閉調校 GUI，再執行 `host/start_game.cmd`。方向鍵選曲、Enter 開始；F／J 為 DON，D／K 為 KA。接板子時先啟動遊戲再重置板子，等待狀態列顯示事件模式與時鐘同步，再按 C 做延遲校正。沿用本機已保存的方向校正；韌體未在此次整合中變更。

## 目前測試版：停用冷卻與靜止恢復（2026-12-03，已上板試用）

`Inc/gesture_detector.h` 的 `GESTURE_RECOVERY_ENABLED=0`：不等待冷卻或靜止，分析窗完成後下一筆即可重新待命，仍須連續兩筆達標。方向、分類、力道與超限保護保留；不是任何大峰值都直接發 DON／KA。200 ms 分析窗仍一次處理一個候選，不能識別同一窗內的兩次獨立擊打。

使用者已燒錄並回報停用後偵測表現不錯；仍觀察到個別漏判，尚未量測準確率或最高連打速度。新使用者需重新燒錄。序列埠應顯示 `TEMP TEST recovery=OFF`。可能因收手或持續訊號重複啟動；請記錄相同動作的實做次數、事件增量與未確定候選。如果漏判仍在，應檢查方向／分類／觸發，不要把所有漏判都歸因於恢復。

要恢復先前保護，改 `GESTURE_RECOVERY_ENABLED=1` 並重編燒錄，會恢復 250 ms 冷卻與 4 筆安靜條件。校正仍要求一筆單次清楚動作；GUI 校正用的品質檢查保留原恢復規則，不等同連打測試。

傳輸模式與偵測開關是兩件事，完整步驟見 [模式切換與無冷卻測試](MODE_GUIDE.md)。以下 250 ms／4 筆說明為開關恢復後的設定，目前實際為 OFF。

## 2026-12-03：降低冷卻與恢復要求（待上板）

冷卻由 350 ms 降到 **250 ms（從候選起點算）**，安靜恢復由 8 筆降到 **4 筆（52 Hz 約 77 ms）**。保留兩感測器皆安靜、方向限制、500／600 mg 力道門檻與 200 ms 分析視窗。需重新燒錄；此設定尚未實機驗證，沒有保證可穩定每秒 4 次。分析窗結束後才累積安靜樣本，連打仍受動作與回位波形影響。

## ±8 g 與校正自動還原 V4

加速度量程改為 ±8 g，正確換算 mg，保留 500 mg／600 mg 的物理判定門檻，並同步更新 GUI、錄製與校正的量程檢查。GUI 新增量程取消的樣本數／候選次數與最近時間，較大動作不再因舊 3900 mg 保護而被取消。

方向仍需已確認的校正，但不必每次重開 GUI 重做：新版 GUI 會保存板端 ACK 確認的方向；板子重置後，可從電腦自動還原並等 ACK。這不是將推測的方向寫死或保存到 MCU Flash。**若板子目前仍有 V3 校正，建議先用新版 GUI 連線保存，再燒錄 V4。**

完整變更與實測範圍見 [更新紀錄](../../CHANGELOG.md)。最新升級步驟請見 [V4 量程與校正指南](RANGE_CALIBRATION_GUIDE.md)。韌體編譯、47 項 Python 與 C 測試通過；2026-12-01 使用者已完成 V4 燒錄並確認較大動作也可正確偵測。校正自動還原、反向動作排除及高速連打尚待分項實測。後續保留的 V3／V2 描述屬歷史版本。

## 2026-11-26 更新2

先前實機觀察與分工見 [動作驗證紀錄](SwingDetection-motion-test.md)；內容描述當時版本，現行實作以本頁 V4 與更新紀錄為準。

## 前版：方向限制 V3

新增「DON 下揮／KA 左揮」必過的前段方向檢查，保留 OR 入口，兩種感測器路徑都不能繞過方向條件。GUI 提供下揮與左揮校正；**開機未校正不輸出 DON／KA，需重新燒錄並重開 GUI。** 方向存在 RAM，板子重置後重新校正。

請以 [方向限制操作指南](DIRECTION_GUIDE.md) 為準。新增 DOWN／UP／LEFT／RIGHT 資料標籤；冷卻與分析視窗未縮短。編譯與軟體測試通過，V3 尚未上板確認；新的方向限制較保守，可能增加漏判，不能沿用下列 V2 的辨識率。

以下為先前版本紀錄。

## 2026-12-01：加速度 OR 角速度韌體

新版 `TAIKO_OR_V2` 以動態加速度至少 500 mg 連續兩筆，**或**角速度至少 90°/s 連續兩筆啟動候選。加速度可獨立完成 DON／KA 分類，不再因缺乏旋轉而無法判定；兩路明確衝突列為未確定。保留 200 ms 決策視窗，恢復時需兩種量都安靜，避免回位重複觸發。

**需重新燒錄並重開 GUI。** 詳見 [OR V2 操作與參數](DON_KA_GUIDE.md)。既有 90 筆 C／Python 重播一致，擊打均符合標籤、OTHER／IDLE 未誤觸發；這是已使用過的資料回放，不是新盲測或實機保證。OR V2 尚未上板確認。

下列 11/26 的陀螺儀 V1 結果保留為歷史比較；當前參數與驗證以本節與指南為準。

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

本版使用 **右手、板面朝上、USB 向左** 的固定握法；DON 為下揮，KA 為左揮，須先校正各自方向。僅以機身座標分析，不追蹤世界座標姿態。

| 判定項目 | V4 設定 |
| --- | --- |
| 六軸取樣 | 52 Hz，加速度 ±8 g、陀螺儀 ±1000 dps |
| 動作開始 | 動態加速度至少 500 mg，或合成角速度至少 90°/s，各需連續 2 筆 |
| 分析視窗 | 觸發前 8 筆＋觸發後至少 200 ms |
| 加速度分類 | DON：Z 軸／KA：Y 軸能量占比至少 55%，主軸峰值至少 600 mg |
| 角速度分類 | DON：Y 軸／KA：Z 軸能量占比至少 55%，主軸正向峰值至少 80°/s |
| 合併與方向 | 任一路明確可接受，兩路衝突列未確定；兩路均須通過前段加速度方向檢查 |
| 再次待命 | 目前不等待冷卻或靜止；上一候選完成後下一筆可重新待命，再需連續兩筆達標 |
| 超限保護 | 任一加速度軸達 ±7800 mg，或角速度軸達 ±1120°/s，取消候選並記錄診斷 |

參數位於 `Inc/gesture_detector.h`。目前固定陀螺儀偏移來自 train IDLE，沒有自動偏移校正。方向設定由 GUI 保存板端 ACK 確認值並可在重置後還原，尚未寫入 MCU Flash。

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
- 下一步：新增漏判原因診斷，分開測試 DON／KA 連打與交替動作，再評估恢復時間、冷卻與視窗。目前冷卻／靜止恢復為 OFF，保留 250 ms／4 筆作為開關恢復後的對照設定；漏判原因診斷尚未擴充。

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

![前版 SWING：三軸曲線、事件與接收計數](../screenshots/swing_detection_verified.png)

## 來源與授權

基於 ST STM32CubeL4 V1.18.2 WiFi_Client_Server，保留 HAL／CMSIS／BSP 的原始著作權與各目錄授權。LSM6DSL 設定參考 [ST 官方 datasheet](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf)。

同伴首次操作請依 [板子方向校正逐步指南](DIRECTION_GUIDE.md) 完成握法確認、DON／KA 校正與四方向驗收。
