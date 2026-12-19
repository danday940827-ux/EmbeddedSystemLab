# 開機重置來源紀錄與調查（BLE 韌體 v0.1.2）

2026-12-19；只修改 BLE 實驗目錄。Wi-Fi 程式、入口、校正與原韌體備份保留。

## 記錄方式

- 在 main 最早處保存 `RCC->CSR` 與 `FLASH->OPTR`，再用 HAL 的
  `__HAL_RCC_CLEAR_RESET_FLAGS()` 清除歷史旗標。BLE 模組重建不覆寫 MCU 開機快照。
- UART 輸出 `BOOT_RESET,1,hand,csr=...,optr=...,BOR=...,PIN=...,SFT=...`，
  接著輸出 `BOOT_RESET_CLEARED`，供確認旗標已清除。
- 每次 BLE 訂閱成功回報固定 20 bytes 的 type 4 封包。四個 uint32 為：
  reset CSR、FLASH option register、BLE 初始化次數、firmware version (`0x102`)。
- `ble_board.py` 將它存成 performance.csv 的 `ble_boot`。同一 MCU 開機的快照會在
  BLE 重連後再次回報，**不能把每筆 ble_boot 都當成一次 MCU 重啟**；須對照 tick／sequence。
- UART 的 BLE 斷線訊息另含 HAL tick、status 與 HCI reason，避免只看到主機逾時。
- 沒有新增 MCU watchdog、軟體重置、option-byte 寫入或供電設定變更。

解讀依據：[ST STM32L4 HAL 文件](https://www.st.com/resource/en/user_manual/um1884-description-of-stm32l4l4-hal-and-lowlayer-drivers-stmicroelectronics.pdf)
與 [RM0351 的 RCC 章節](https://tha.de/homes/hhoegl/home_data/es2/stm32l4/Manuals/rm-rcc-all.pdf)。
PIN 指 NRST 路徑，不能直接推論使用者按按鈕；BOR 可能是上電或低電壓，也不能只看
單一累積快照就斷言供電故障。第一筆安裝後紀錄另含過去累積／燒錄的重置，排除於自動重啟分析。

## 收集與分析

先開遊戲；序列埠收集可另開一個 PowerShell，從本實驗目錄執行：

```powershell
.\.venv\Scripts\python.exe host/serial_capture.py --seconds 600
```

預設左 COM6、右 COM3；換電腦請依實際埠號改 `--left-port`／`--right-port`。
UART 收集不會送 reset 命令，調變控制線保持 inactive；每 10 秒記錄各埠讀取進度，
USB 拔插會記錄錯誤並重開埠。檔案寫到 `logs/serial/*.jsonl`，含 UTC、當地時間及 host monotonic ms。
兩個程式不能同時占用同一 COM 埠；BLE 遊戲本身不占 COM 埠。

```powershell
.\.venv\Scripts\python.exe host/analyze_resets.py logs/serial/<收集檔>.jsonl --performance logs/dual_game/<時間>-performance.csv
```

分析將 UART 真正開機、BLE 重複開機回報及板端 tick 歸零分開。可選 `--actions` 載入
帶時間戳的預期燒錄／軟體重置標記；原始診斷檔、操作標記、私人校正均不提交 Git。

## 本次已取得的證據

已下載驗證左右 v0.1.2。首次 UART 左手及 BLE 兩手皆保存 `0x1C000600`
（PIN/BOR/SFT 歷史混合），另以 Hot Plug 唯讀確認兩板當時的 CSR 已清成 `0x00000600`。
兩板 FLASH option register 同為 `0xFFEFF8AA`；沒有修改 option bytes。

### 14:36 這一場：左手 BLE 逾時，沒有 MCU 重啟

`20261219-143428-209788-performance.csv`：

- 左手最後心跳 14:36:54，14:36:59 主機判心跳逾時，14:37:04 重連。
- UART 在 14:37:02 回報 reason `0x13`（遠端終止）並重新廣播。
- 重連後 heartbeat sequence 從 314 延續為 318，HAL tick 從 357508 延續為 367457，
  BLE 初始化次數仍是 1；沒有新 UART 開機，也沒有 MCU tick 歸零。
- FIFO sample epoch 從 1 改成 2、send_failures 增加到 2。主機 frame summary 仍約 10 ms。
  尚不足以判定是感測 I/O、HCI 等待或無線路徑先停住；這一例不能當作 MCU 重啟。

### 14:39 這一場：右手 NRST 重啟

使用者確認沒有手動 RESET／拔插，兩板均由電腦 ST-LINK USB 供電。
右手 14:40:09、14:40:18、14:40:28 回報 TimeoutError，之後重新連上；
BLE 開機快照皆為 **`0x04000600`，僅 PIN**，並對照到 MCU 計時／心跳歸零。
此前歷史旗標已清，因此不是早先 BOR/SFT 殘留。

這將此組重啟指向 NRST 路徑；需要比較握持／RESET 接觸、NRST 線路與 ST-LINK 端，
不能直接宣稱是 BLE timeout、watchdog 或低電壓重啟，也不能僅靠 BOR=0 排除所有供電波動。
第一輪右手 UART 未收到開機文字；上述右手判讀以 BLE 封包為證據，沒有假稱 UART 雙重確認。

### 相同 USB 接線的靜置／握持對照

- 14:43:12.573–14:44:12.573：使用者將兩板平放、不碰板子與線材。
  左右各 61 個心跳、114 個同步，沒有 error、timeout 或新的 boot report。
- 後續只握板邊、避開 RESET／金屬接點交替揮動，收到左 32／右 33 個擊打事件，
  沒有斷線、心跳逾時或新的開機回報。
- 相較之前遊玩中連續的 PIN 重置，優先檢查原握法、RESET 接觸及 NRST 相關接點／線路。
  這是短時間對照，仍不能唯一斷言是按鈕被壓、線材受力或 ST-LINK 端訊號；
  也沒有因此排除前述「MCU 不重啟的 BLE 逾時」這另一類問題。

### 右手外接供電對照

使用者表示目視原握法不會碰 RESET，但不確定大幅揮動是否造成影響，因此沒有將
按鈕誤壓當成既定根因。接著保持右手同一條 USB 線，從電腦改接外部 USB 供電，
左手仍由電腦供電；沒有改韌體、BLE 間隔、逾時門檻或校正。

- Windows COM3 消失，右手在 **14:48:55.388** 重新上線，回報 `0x0C000600`
  （PIN＋BOR）；這是人工改接供電造成的預期上電，不算自動重啟。
- 14:48:55–14:50:49 約 114 秒的已檢查窗口：右手收到 130 筆揮擊、116 個心跳與
  219 個同步，只有開始的那一筆 boot report，沒有後續 error／disconnect／timeout。
  丟棄與送出失敗計數皆維持 0。
- 使用者回覆力度應該差不多，體感沒有問題。

這支持優先排查電腦 USB／ST-LINK 復位路徑或接頭／線材受力，不能唯一歸因於
電腦供電、特定驅動、線材或板上接點。這是短測、非量測供電波形的單變因實驗，
且使用者力道為主觀比較。左手外接供電尚未獨立對照。

目前右手可先維持此次已測外接供電繼續遊玩；BLE 接收器持續保存重置來源。
UART 收集在右手改接外部電源後無法由 COM3 取得資料，預期的 port_error
不代表又一次 MCU 重啟；右手改由 BLE 快照追蹤。

## 驗證

左右 ARM 完整編譯／連結通過；新增 C 以 `-Wall -Wextra -Werror` 檢查。
BLE 接收、重置旗標解碼、UART 格式、已知燒錄標記與重複 boot report 分離等
**26 項軟體測試通過**。原本穩定 host 檔案另與本機 main 比對。
