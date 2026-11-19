# SwingDetection — 嵌入式期末專題第一版

本專案由 Lab2 複製並獨立修改，位於 repo 的 `final_project/SwingDetection`，原 `lab2` 保留。硬體 B-L475E-IOT01A1、STM32CubeIDE 2.2.0，沿用原 Wi-Fi/TCP 與 Python/Tkinter/Matplotlib GUI，port 8002。

## 已實作

- LSM6DSL：52 Hz、±2 g；加速度維持 mg，啟用 accel-only、無降採樣的 continuous FIFO。
- 主迴圈讀 FIFO 的每組 XYZ，而非每 100 ms 讀一次最新值；每次最多批次傳 16 筆 DATA。網路阻塞時由晶片繼續採樣，恢復後依樣本順序執行板端偵測。
- 以低通估計重力（alpha=1/16），三軸減去重力後取平方和，與門檻平方比較；不辨識方向、姿勢，也不使用 significant motion 觸發 SWING。
- 開機／資料中斷後，至少暖機 500 ms，且需低於恢復門檻連續 250 ms 才能待命。觸發一次後，必須同時滿足冷卻與安靜恢復才能再次觸發。
- GUI 顯示 SWING 次數、事件時間與三軸曲線；相同事件 ID／時間的重送去重。SIGNIFICANT_MOTION 仍可被解析，但不增加揮動計數。

## 門檻調整

檔案位於 `firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/Inc/swing_detector.h`：

| 參數 | 預設 | 用途 |
| --- | --- | --- |
| SWING_HIGH_MG | 800 mg | 動態加速度向量超過此值觸發 |
| SWING_LOW_MG | 250 mg | 安靜恢復門檻 |
| SWING_COOLDOWN_MS | 700 ms | 兩事件最短間隔 |
| SWING_QUIET_MS | 250 ms | 必須連續安靜的時間 |
| SWING_WARMUP_MS | 500 ms | 初始重力估計暖機 |

修改後重新 Build／燒錄。HIGH 必須大於 LOW。太敏感先提高 HIGH；漏掉明顯揮動先降低 HIGH；一次動作重複計數可加長 QUIET／COOLDOWN。三軸原始曲線包含重力，不能直接把單軸讀值當成動態向量門檻。±2 g 可能在強烈揮動時飽和。

## 啟動

1. CubeIDE → File → Import → General → Existing Projects into Workspace，選取：
   `firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/STM32CubeIDE`。
   匯入名稱 **SwingDetection**，不要勾 Copy projects into workspace；可與 Lab2_WiFi 共存。
2. 從 `Inc/wifi_config.example.h` 複製建立 `wifi_config_local.h`，自行填入 2.4 GHz WPA2 資料。此本機設定檔由 `.gitignore` 忽略，不隨 repo 上傳；勿提交憑證。
3. 修改 `Src/main.c` 的 `RemoteIP` 為電腦 Wi-Fi IPv4（沿用原值，換網路必須更新），port 8002。`0.0.0.0` 只供電腦監聽。
4. 在本專案 host 目錄建立 Python 環境（不複製 Lab2 的 .venv）：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_gui.cmd
```

5. GUI 按「開始接收」，必要時允許 Windows 防火牆；不要同時執行另一個 8002 接收器。
6. CubeIDE Build，選取 SwingDetection 建立新的 STM32 C/C++ Application Debug 設定，目標使用 `Debug/SwingDetection.elf`，再燒錄／Resume。
7. ST-LINK 序列埠為 115200、8N1、無流量控制；應看到 `SWING READY`、TCP connected 與每 5 秒的 QUEUES 診斷。

文字接收可用 `.venv\Scripts\python.exe tcp_server.py --host 0.0.0.0 --port 8002`。

協定：

```text
DATA,seq,time_ms,X_mg,Y_mg,Z_mg
EVENT,event_id,time_ms,SWING
```

## 取樣、緩衝與限制

FIFO 設定依 [ST LSM6DSL datasheet](https://www.st.com/resource/en/datasheet/lsm6dsl.pdf) §5.5 與 FIFO 暫存器說明。4 KB FIFO 約容納 13 秒的 52 Hz 三軸資料。FIFO 初始化後丟棄第一組；單字以 0x3E/0x3F 讀取，三軸完整後才處理。時間戳以啟用 FIFO 時的 HAL tick 加上樣本序號／52 Hz 推估，不是網路抵達時間，也不是精準硬體時間戳；包含啟動相位誤差與 ODR 時鐘漂移。

所有 I²C、偵測、格式化與網路操作都在主迴圈，ISR 保留 Wi-Fi SPI／EXTI 功能。網路呼叫仍為同步：200 ms send timeout 不能保證整個 Wi-Fi 驅動呼叫只阻塞 200 ms。連線、模組初始化、離線重試間會服務 FIFO；單次驅動阻塞若太久仍可能溢位。

- FIFO overrun／讀取錯誤會列印 SAMPLE GAP、重設 FIFO 與偵測器，跳過至少一個 DATA 序號，避免跨缺口判定；缺失樣本不可復原。初始化失敗須重置板子排查。
- RAM 保留 256 筆 DATA（約 4.9 秒）、64 筆 EVENT。DATA 滿時丟最舊資料，事件滿時丟新事件；每 5 秒序列輸出累計 data_drop／event_drop。此數字不含 FIFO 遺失量。未滿佇列的事件於重連後重送。
- 事件優先傳送，因此顯示可能先收到事件再收到較早 DATA。無主機 ACK、持久化與 boot ID，無跨重啟 exactly-once 保證；GUI 去重限最近 256 個事件。GUI 次數表示本次接收到的獨立事件，離線或斷電可能遺失。
- 原範例 heap 預留由 64 KB 調成 32 KB，stack 保留 28 KB；無新增動態配置。剩餘 RAM 由 linker 檢查。
- 第一版只判斷明顯加速度變化；碰撞、快速翻轉、搬動也可能觸發，慢速揮動可能不觸發。

## 驗證狀態

**2026-11-19：已成功燒錄並完成基本實機驗證。** 使用者以 B-L475E-IOT01A1 實測確認，板端揮動偵測、Wi-Fi/TCP 傳輸及電腦 GUI 顯示正常；實測畫面可見三軸曲線、多筆 SWING 事件標記與揮動計數。

![實機驗證：三軸加速度曲線、SWING 事件與揮動計數](docs/screenshots/swing_detection_verified.png)

已確認的實機流程：揮動板子 → 板端偵測 SWING → Wi-Fi/TCP 傳送 → GUI 顯示事件與累計次數。此結果是基本功能驗證；精確取樣率、長時間穩定性、誤報／漏報統計、斷網恢復與 FIFO 溢位情境尚未逐項實測。

已完成：

- ARM GCC / CubeIDE Debug 編譯，0 errors / 0 warnings。
- 實際 C 偵測器的主機測試：靜止／小擾動、XYZ 動作、持續搖動不重複、恢復後再觸發、冷卻、啟動及 tick 回捲。
- Python 測試：SWING 與 significant-motion 區分、TCP 分段合併、錯誤格式、重連、port 釋放、時間重置；Tk GUI 測試計數、重送去重、曲線資料與清圖保留計數。

重跑 Python：在 host 目錄 `.venv\Scripts\python.exe -m unittest discover -v`。
重跑 C：在 SwingDetection 目錄，以主機 GCC 執行：

```powershell
gcc -std=c11 -Wall -Wextra -Werror -Ifirmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/Inc tests/test_swing.c -o tests/test_swing.exe
.\tests\test_swing.exe
```

## 重現步驟與後續完整實測

1. 啟動 GUI、燒錄並 Resume；靜置 10 秒，確認無 SWING，XYZ 合向量約 1000 mg。
2. 觀察連續 DATA 時間約每 19／20 ms 一筆、每秒約 52 筆；不能用 GUI 每 100 ms 更新次數判定取樣率。
3. 明顯揮動一次後停住 1～2 秒，預期 +1；重複 10 次，記錄漏報與重報。
4. 連續快速來回搖動 2 秒，預期第一個事件後不再計數，直到符合安靜恢復；靜置 1 秒再揮應再 +1。
5. 分別沿三軸測試；慢慢改變姿勢、輕碰桌面，記錄誤報以調 HIGH／LOW。
6. 停止 GUI 5 秒並重新接收，觀察板子重連、事件重送與計數去重；確認 QUEUES 的 drop 是否增加。
7. 中斷熱點超過 15 秒再恢復，檢查有無 SAMPLE GAP，確認資料中斷後先暖機／安靜再允許觸發。此項可能遺失樣本與事件，應記錄而非假設無漏報。

後續調校時可記錄：靜止誤報、10 次揮動接收幾次、連續晃動計數，以及序列埠的 SAMPLE GAP／drop 診斷；不需要提供 Wi-Fi 密碼。

ST HAL／CMSIS／BSP 與 WiFi_Client_Server 保留原版權及授權，詳見各檔案標頭。
