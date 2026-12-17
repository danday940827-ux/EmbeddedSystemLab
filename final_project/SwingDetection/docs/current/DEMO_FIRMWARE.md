# Demo_Left / Demo_Right 展示韌體

日期：2026-12-17；展示韌體 `1.2-demo.1`，已完成左右板燒錄、標籤、真實事件接收與同步檢查；尚未完成完整遊玩或展示環境長測。
共用 v1.2 核心，以 `SWING_DEMO_BUILD=1` 選擇輸出政策。既有 Debug、Release、Debug_Left、Debug_Right 保留；這次不更改偵測器、取樣、保護參數、Wi-Fi 底層或遊戲判定。

## 建置與辨識

CubeIDE Refresh 專案後，在 Project → Build Configurations → Set Active 選：

| 組態 | 手別／TCP | 建置產物（相對 STM32CubeIDE） |
| --- | --- | --- |
| Demo_Left | 左手／8003 | `Demo_Left/SwingDetection_Demo_Left.elf` |
| Demo_Right | 右手／8002 | `Demo_Right/SwingDetection_Demo_Right.elf` |
| Debug_Left | 左手開發版／8003 | `Debug_Left/SwingDetection.elf` |
| Debug_Right | 右手開發版／8002 | `Debug_Right/SwingDetection.elf` |

沿用左右手的本機 Wi-Fi／IP 設定；設定方式見 [熱點指南](HOTSPOT_TRIAL.md)，展示筆電更新與啟動見 [筆電交接](LAPTOP_HANDOFF.md)。Build 後務必確認燒錄／Debug configuration 的 ELF 路徑，舊 `.launch` 不一定跟隨 active configuration。本次以 CLI 指定既有序號完成兩板燒錄與驗證，不提交本機 `.launch` 設定。

展示版與左右手 Debug 皆維持 `-O0`，先隔離輸出精簡的影響；尚未啟用 `-Os`、`-O2`、LTO 或調整 heap／stack。

串口啟動標籤例如 `FIRMWARE DEMO LEFT 1.2-demo.1`；每次 TCP 連線送出一次 `BUILD,1,DEMO,LEFT,1.2-demo.1`。開發版回報 DEV，右手回報 RIGHT。版本字串是這份韌體修訂識別，不表示舊 v1.2 已通過展示版實測。
共用 host parser 已支援 BUILD；文字接收器會印出標籤。現有遊戲與 GUI 可接收並忽略此 metadata，但尚未新增畫面上的 DEV／DEMO 標章。請搭配這次更新的 host，舊 parser 不認得 BUILD。

## 保留與精簡範圍

| 項目 | 展示版行為 |
| --- | --- |
| 六軸 FIFO／104 Hz、單位換算、固定 bias、左右手極性 | 完整保留 |
| 峰值分類、反向峰、主軸、80 ms 保護、飽和與取樣缺口處理 | 完整保留，仍計算完整 GestureDecision |
| 事件佇列、重送、event ID、epoch、峰值時間 | 保留；傳 EVENT_SYNC，不傳 EVENT_TIMING |
| 心跳／取樣時鐘 | 每秒 STATUS + SAMPLE_CLOCK，沿用 host 續租及重連機制 |
| 故障與計數摘要 | 每五秒 COUNTS + DIAG，併入同一次心跳傳送；STATUS 仍每秒包含丟樣／事件丟失／取樣中斷計數 |
| 原始六軸、PEAK_TRACE／TRACE | 不配置樣本傳送佇列，不傳送 |
| NET_DIAG、逐階段 RECOVERY | 不傳送；不配置 recovery 明細佇列 |
| 逐擊、逐候選、逐飽和、定期佇列串口 | 關閉；啟動、連線、恢復失敗及取樣故障訊息保留 |
| 模式與方向命令 | ACK／錯誤回報保留；固定 EVENT_ONLY。SET_MODE,DEBUG 回覆實際 EVENT_ONLY，不進入原始串流 |

加速度仍用於保護，不能因不傳六軸而停止取樣。關閉診斷輸出也不會跳過偵測器的狀態更新或峰值證據計算。
展示版不能用來收集原始研究資料；需要錄製、完整網路診斷或調校時，重新燒錄對應 Debug 手別即可。GUI 要求 DEBUG 不會使展示版恢復串流。

## 驗證結果與界線

四個左右手組態 ARM 編譯及連結成功，未出現 compiler warning。核心 `peak_detector.h`、`gesture_detector.h`、`detector_config.h` 與 `swing_stream.c` 維持原內容。

| 組態 | text bytes | data bytes | bss bytes |
| --- | ---: | ---: | ---: |
| Debug_Left | 50096 | 176 | 98104 |
| Demo_Left | 46996 | 180 | 67756 |
| Debug_Right | 49964 | 176 | 98104 |
| Demo_Right | 46860 | 180 | 67756 |

BSS 減少 30348 bytes，其中原始 samples 佇列為 29696 bytes；size 工具的 bss 亦包含 linker 預留 heap／stack，不能當成實際執行中的 RAM 高水位。靜態編譯報告中 FlushQueues 的自身 stack frame 從 1944 降至 200 bytes，SendHeartbeat 從 760 降至 424 bytes；這不是完整呼叫鏈的最大 stack。

本次最終 Python 全套 157 項通過，包含 BUILD 解析與文字接收器標籤回歸。主機 C 模擬測試直接擷取實際 main.c 函式，四種 DEV／DEMO、左右手組合皆通過事件傳送失敗重試、佇列滿載、clip／gap 計數、模式鎖定、命令與心跳驗證，並以現有 parser 解析輸出；亦檢查摘要合批及最大計數值的緩衝區邊界。
另對 DEV／DEMO 執行右手峰值、FIFO 整合、取樣時鐘及左右手極性測試，通過且同測試輸出一致。歷史核心/FIFO 測試資料使用右手波形，左手使用獨立極性測試，未宣稱完成左手私人錄製逐筆重播。

從 repo 的 `final_project` 目錄可重跑（需 Python、PATH 上的 gcc；不需板子或私人錄製）：

```powershell
python SwingDetection/tests/verify_demo_profile.py
SwingDetection/host/.venv/Scripts/python.exe -m unittest discover -s SwingDetection/host -p "test_*.py"
```

未做受控延遲、UART 時間或長時間穩定性量測，因此不宣稱手感提升的幅度。下一步仍需測完整遊戲計分、斷線恢復與展示環境長測。既有兩首全良是原 v1.2 成果，不移作本次展示版驗證。

### 2026-12-17 上板確認

依既有左右手 ST-Link 序號對應燒錄各自 Demo ELF，兩板 Flash 寫入驗證成功並重置；USB 串口分別收到 `FIRMWARE DEMO LEFT 1.2-demo.1`、`FIRMWARE DEMO RIGHT 1.2-demo.1`。
電腦熱點 IPv4 與板端目的位址一致，未更改憑證、IP、遊戲或校正設定。最初沙箱接收器收不到外部板子連線，改用沙箱外的相同接收程式後兩手正常連入。

使用原版 `DualBoardLink`／`BoardLink` 與共用 parser 驗證，未開啟或修改遊戲畫面：

| 檢查 | 左手 | 右手 |
| --- | --- | --- |
| TCP BUILD | DEMO / LEFT / 1.2-demo.1 | DEMO / RIGHT / 1.2-demo.1 |
| 模式 | EVENT_ONLY | EVENT_ONLY |
| 取樣時鐘 | 就緒；epoch 12、39筆配對 | 就緒；epoch 12、39筆配對 |
| 實際收到且成功換算板子時間的事件 | DON 4、KA 7 | DON 5、KA 2 |

上述數量是觀察到的事件，不是指定動作的逐擊準確率；含準備與搬動，未建立同步真值標註。18筆事件皆有有效板子時間映射，無接收時間回退；本次沒有評估歌曲判定或重做延遲校正。
接收器共運行約46秒，兩板已連線心跳涵蓋約38秒；期間未見 invalid、心跳延遲／逾時或斷線，亦未見 IMU、峰值追蹤、EVENT_TIMING、NET_DIAG、RECOVERY 明細。丟資料與事件丟失計數均為0；sample_gaps 在連線起訖均為11，沒有新增。這11次在第一筆已連線心跳前就已累計，先前等待接收器／重連時串口亦曾出現 FIFO overrun；沒有把既有中斷清零或當成不存在。
本次結束已停止驗證接收器並釋放8002／8003，可啟動原版遊戲。完整本機結果在工作區 `tmp/demo_live_verification.json`，不公開私人連線及原始日誌。沒有在這輪重新編譯或修改韌體。

## 遊戲展示版評估（尚未實作）

可行，建議使用同一份遊戲核心與獨立啟動設定，而非複製整個 taiko_game.py。
現有遊戲已要求 EVENT_ONLY、處理 EVENT_SYNC／STATUS／SAMPLE_CLOCK，並不依賴 IMU 或 EVENT_TIMING 才能計分，所以可先搭配本展示韌體；未收到板端詳細診斷的欄位自然不再出現，不能當成數值為零。

後續可討論：

- 展示入口與固定曲目／操作說明、左右手及 DEV／DEMO 標章、開始前連線與同步檢查。
- 將詳細 performance CSV、逐擊 CSV 與研究畫面改為可選，保留必要故障摘要。現行 PerformanceLog 每次 write 會 flush，值得量測關閉／批次寫入的差異。
- 獨立展示設定檔，保留開發者的延遲校正、曲目與計時偏好；哪些校正可共用需明確決定。
- 保留共用計分、聲音／畫面校正、雙手去重、同步回退及重連，另外討論兩秒補判等待與展示呈現。

這次只擴充共用協定解析與文字接收器以支援 BUILD；沒有新增遊戲展示入口，沒有修改遊戲、計分、校正或 GUI。
