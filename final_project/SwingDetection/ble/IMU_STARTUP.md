# 感測器開機診斷與有限重試（韌體 v0.1.3）

此版處理「感測器初始化失敗後，程式停在 BLE 廣播之前」的恢復能力與診斷紀錄。
曾實測 RESET 後出現 `IMU FAILED`，完整斷電後恢復；造成感測器失敗的根本原因仍未確定。
遊戲版本仍為 v1.3；此處 v0.1.3 是板端韌體版本。

## 行為

只在 BLE 開機路徑呼叫 `firmware/imu_startup.c`，最多三次嘗試：

1. 讀取 LSM6DSL `WHO_AM_I`（暫存器 `0x0F`，預期 `0x6A`）。
2. 沿用 `BSP_ACCELERO_Init()`。
3. 沿用 `SwingStream_Init()`，成功才進入原本遊戲迴圈與 BLE 廣播。

失敗時輸出階段與結果，重新初始化 I²C，分別等待 200／400 ms 再試。
第三次仍失敗就停止，每五秒輸出 `IMU_STOPPED`；不自動重置 MCU，也不傳送假資料。
次數有限並不代表總耗時只有 600 ms：既有 BSP 的每次 I/O timeout 可達一秒。
若感測器需要完整斷電才能恢復，重新初始化 I²C 不保證能修復。

正常啟動僅增加識別碼讀取及 UART 診斷。共用 `swing_stream.c`、FIFO 設定、
104 Hz 取樣、偵測門檻、擊打鎖定、BLE 傳輸佇列、同步和重連邏輯均維持原樣。
BLE 開機資訊封包格式不變，韌體識別值改為 `0x00000103`。
Wi-Fi 韌體、入口與原始備份不變。

## 紀錄判讀

以 `host/serial_capture.py` 收集左右板 115200 baud UART；預設左 COM6、右 COM3。
開啟收集不要求板子重置。檔案放本機 `logs/serial/`，不要提交 GitHub。

```powershell
.\.venv\Scripts\python.exe host/serial_capture.py --seconds 900
```

- `IMU_INIT`：手別（1 左、2 右）、第幾次嘗試、板端 tick。
- `IMU_STAGE`：identity 的 HAL status／識別碼、BSP status、stream ready。
  identity status 0 為 HAL_OK，但識別碼仍須符合；BSP status 0 為 ACCELERO_OK。
- `IMU_REG`：stream 失敗後的設定暫存器讀回，包含當下值與完成設定的預期值。
  這是事後快照，不能直接當成原本失敗的寫入位置；讀取再失敗就停止快照。
- `IMU_BUS`：失敗後 I²C ISR／CR1 與 SCL／SDA 腳位高低。
  BSP 可能已先自動重建 I²C，因此不是出錯當刻的 HAL error code。
- `IMU_READY`：成功的嘗試次數與整體初始化耗時。
- `IMU_EXHAUSTED`：重試耗盡、最後失敗階段與狀態。

RAM 的 `imu_startup_diagnostics` 另保留 attempt、stage、status、identity、elapsed_ms、ready，
可用符號位址唯讀檢查；stage 1=identity、2=BSP、3=stream、4=ready、5=exhausted。
USB 重新列舉可能漏掉最早 UART，不可把沒有 UART 行當成沒有開機。
既有 `BOOT_RESET` 繼續保留；測試前標註燒錄、手動 RESET 或斷電時間，避免算成異常重啟。

## 自動測試與實機驗證

```powershell
python tests/run_imu_tests.py
python build.py --hand right
python build.py --hand left
.\.venv\Scripts\python.exe host/run_tests.py --upstream
```

C 測試編譯真正的初始化 helper，注入正常、暫時 I/O 失敗、識別碼錯誤、
BSP 失敗、stream 失敗、快照讀取失敗與持續 timeout 七種情況，驗證重試上限與成功／停止路徑。
這些是軟體故障注入，不能取代真實供電及感測器驗證。

實機應依序確認：燒錄後兩手出現 `IMU_READY` 與 BLE 連線／對時；
完整斷電至少十秒再接回，逐輪記錄初始化結果；最後連玩數首，檢查
非預期 boot、板端 tick 歸零、heartbeat timeout、佇列丟棄與 send failure。
測試完成前，不將「編譯成功」視為「冷啟動與連續遊玩已通過」。

### 本輪驗證（2026-12-22）

- 七種 C 故障注入通過，111 項 BLE／遊戲回歸測試通過。
- 左右手 ARM 建置通過；本次韌體 C 檔以 `-Wall -Wextra -Werror` 編譯。
  既有 BSP／middleware 的未使用參數警告仍保留。
- 左右手均完成燒錄與讀回驗證；燒錄後各一次初始化皆第 1 次成功，123 ms。
- 使用者配合每手各一輪完整斷電再接回，兩手感測器均第 1 次成功、123 ms，
  BLE 開機資訊確認 v0.1.3、PIN+BOR，恢復通知與對時。
  USB 列舉使最早 UART banner 未被收錄，但其後感測器階段紀錄完整。
- 右手冷啟動 BLE 控制器先重試兩次，左手一次，之後恢復；這是既有 BLE 初始化路徑，
  不是感測器重試或多次 MCU 重啟。本次未改這個路徑。
- 電腦 ST-LINK USB 供電連玩兩首困難版：第一首完整結算；第二首使用者回報停頓。
  12:42:40–12:45:00 的遊玩與接續觀察窗，右手出現四次重連及板端計時重新開始，
  開機資訊均為 `0x04000600`（PIN，無 BOR／SFT／watchdog 旗標）；左手無重連或 tick 倒退。
  右手 UART 另見兩次 COM3 消失再列舉，重新出現後的感測器初始化紀錄皆第 1 次成功。
  這輪連續遊玩判定失敗，不能宣稱已修復自動重啟。
- 此窗兩手的板端 queue_dropped／send_failures 均為 0；它們不能排除 MCU 重啟造成的中斷。
  PIN 旗標也不能證明使用者按到按鈕；USB／接觸／重置訊號的觸發來源仍待對照。
- 保持同一條線，僅將右手改接外部 USB 供電、左手維持電腦供電後，
  12:46:29–12:49:11 約 162 秒內完成三首困難版，收到 346 個 BLE 擊打事件；
  兩手均無重連、tick 倒退、板端佇列丟棄或傳送失敗。
  使用者回報連線穩定，第三首結算為 105 良、0 可、0 不可，最大連擊 105。
  此為短時間對照結果，不能單獨確定電腦、線材、接點或重置訊號哪一項是根因。
  右手離開電腦後無 UART；這段以 BLE 心跳、開機資訊及連續板端計時驗證。

這輪實機沒有觸發感測器失敗；感測器重試與耗盡路徑目前由軟體故障注入驗證。

## 還原

修改前應在本機 `build/rollback/before-imu-retry-日期時間/` 保存兩手完整 Flash、
SHA256／ST-LINK SN metadata、原始碼及 ELF／HEX；本機備份不加入 GitHub 或 Demo。
快照旁的 `Restore-Ble.ps1 -Hand right|left -Serial 對應SN` 會核對手別、SN、檔案大小及
SHA256，再燒錄並驗證，還原到修改前 BLE v0.1.2。還原會造成一次預期重啟。

`board.ps1 -Action Restore` 的用途仍是還原第一次改用 BLE 前的備份，
不是本次 BLE v0.1.2 快照；請勿混用。只有實際執行並驗證過，才能宣稱還原測試完成。
