# BLE 雙手太鼓 — 正式連線實作

另一台 Windows 電腦的離線安裝方式見 [WINDOWS_INSTALLER.md](WINDOWS_INSTALLER.md)，不需重新燒錄 BLE 板。

正式入口已套用選曲與結算展示介面，詳見 [DEMO_INTERFACE.md](DEMO_INTERFACE.md)；校正功能保留。

感測器開機階段紀錄、三次有限重試及還原方式見 [IMU_STARTUP.md](IMU_STARTUP.md)。

目前可作為展示候選版，**展示建議使用外部 USB 供電**（充電器／行動電源）；
本輪右手外部供電、左手電腦供電已連玩三首困難版正常，電腦 ST-LINK USB 接法的偶發 PIN 重啟仍列為已知限制。
展示當天以完整實際配置試跑，見 [展示準備](DEMO_PREPARATION.md)。

私人練習入口為專案根目錄 `start_practice.cmd`；隔離與匯出見 [PRIVATE_PRACTICE.md](PRIVATE_PRACTICE.md)。

v1.3 預設使用 BLE 雙手。完整[安裝、左右手燒錄、啟動與 Wi-Fi 回退](../README.md)。
本目錄包含 BLE 韌體、接收器、建置、獨立校正與診斷工具；Wi-Fi 備用入口為專案根目錄 `start_game_wifi.cmd`。

從本目錄執行 `start_game_ble_dual.cmd`，或從專案根目錄執行 `start_game.cmd`。
以下保留先前實驗及重置調查的驗證歷史，不代表所有問題已根除。

## 正式曲庫與展示準備

譜面 `charts/`、音樂 `songs/`、製譜範本 `chart_templates/`；編輯與驗證見 [CONTENT_GUIDE.md](CONTENT_GUIDE.md)。
Demo 封版前確認見 [DEMO_PREPARATION.md](DEMO_PREPARATION.md)。

## v0.1 單板接收實驗的歷史驗證

右手 B-L475E-IOT01A1 + Windows Intel Wireless Bluetooth，Bleak 2.1.1。

- 右手韌體完整 Flash 已備份，再下載、驗證及重設 BLE 韌體。
- 發現 `SwingBLE-R`、連線、訂閱 Notify、心跳、同步命令與回覆成功。
- 65 秒測試窗口內收到 64 個心跳、30 個同步回覆、52 個擊打事件：
  **DON 27、KA 25，event ID 1–52 連續**；沒有非預期斷線／格式錯誤。
- 該窗口板端 queue_dropped、send_failures 與 host_queue_dropped 全部為 0。
- 連線後請求 7.5–15 ms 間隔，序列埠確認 Windows 接受 **15 ms**。
- 同步請求→通知回覆 30 筆：最小 18.41 ms、中位 29.89 ms、最大 94.95 ms。
  包含初始連線協商；**不是單程傳輸延遲，也不是從揮動到音效的延遲**。
- 接收器正常結束後，再次連線成功，收到新心跳／同步回覆。
- 當時右、左組態 ARM 編譯／連結通過；後續左手燒錄與雙手實測見 DUAL_GAME.md。
- Python 協定測試 4 項通過；新 firmware C 檔以 `-Wall -Wextra -Werror` 編譯。
  共用 BSP／ST middleware 仍有未使用參數警告。

動作總數與預期分類沒有逐筆標註，因此 52 筆連續事件不能當作 100% 辨識率或
無線封包零遺失證明。短測結果也不能代替雙手／長測及遊戲延遲測試。
原始實測日誌保存在本機 `logs/20261219-134134.jsonl`；不提交私人日誌。

## 使用

在 `SwingDetection/ble` 內執行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r host/requirements.txt
.\.venv\Scripts\python.exe host/ble_probe.py
```

第一條接收命令只掃描。用掃描顯示的地址指定連線：

```powershell
.\.venv\Scripts\python.exe host/ble_probe.py --address FF:6B:06:B4:46:D5 --seconds 60
```

此地址是本次右手板的實測值；另一塊板／重設後先重新掃描，不靠名稱自動選板。
畫面會顯示 `hit`（DON／KA）、`heartbeat`、`sync`，並保存 JSONL。
接收器在連線失效或 5 秒沒有有效通知時重新嘗試連線，直到測試時間到。
Ctrl+C 結束。`ble_probe.py` 是獨立診斷工具，不將事件送到遊戲；實玩請使用 BLE 遊戲入口。

## 韌體建置

沿用既有 STM32CubeIDE 安裝的 ARM GCC 與 `SwingDetection/firmware` 的 HAL／BSP、
startup、linker script、`swing_stream.c` 及偵測核心。**不借用舊的 .o，不改舊 ELF。**

```powershell
python build.py --hand right
python build.py --hand left
```

如找不到工具鏈，指定 `--gcc C:/.../arm-none-eabi-gcc.exe` 或 `ARM_GCC`。
輸出是 `build/right/SwingBLE.elf`、`.hex` 等；建置不會燒錄。
右手 +GY=DON、+GZ=KA；左手組態沿用原本 −GZ=KA。
BLE firmware 不需要 Wi-Fi SSID／密碼，也不初始化 Wi-Fi 模組。

## 燒錄與還原

目前實測右手板 ST-LINK SN：`066CFF495277504867202954`。
已保留燒錄前的完整 1 MiB Flash，在本機：

`build/right/before-ble.bin`、`build/right/before-ble.json`

備份 SHA256：`57BE1CBAE609FE2E5D4D4B10A6944CCE496CFCD59C892B26DA23F1E1662D9336`。
另有工作區 `tmp/ble_right_before_experiment.bin` 原始副本。
備份可能含原本 Wi-Fi 設定，和建置／日誌／venv 一樣由 `.gitignore` 排除。

```powershell
# 再次燒錄；初次執行會先備份該板 Flash
.\board.ps1 -Action Flash -Hand right -Serial 066CFF495277504867202954

# 還原這塊板燒錄前的完整 Flash，並驗證、重設
.\board.ps1 -Action Restore -Hand right -Serial 066CFF495277504867202954
```

腳本依 ST-LINK SN 指定板子，核對備份 metadata 的 SN 及 SHA256；不操作另一塊板。
`Restore` 路徑已準備，尚未實際執行還原；目前左右手板都跑 BLE 韌體。
左手另有自己的完整備份，還原指令見 DUAL_GAME.md。

## 傳輸與時鐘

板子是 Peripheral／GATT Server，電腦是 Central／Client。

| 項目 | UUID |
| --- | --- |
| Service | `47750000-a1e9-4cad-b493-3ed481e010a1` |
| Notify | `47750001-a1e9-4cad-b493-3ed481e010a1` |
| Write command | `47750002-a1e9-4cad-b493-3ed481e010a1` |

每個通知固定 20 bytes，不依賴大 MTU。格式為 little-endian `<BBBBIIII`：
版本 1、type、hand（1左／2右）、flags，接著四個 uint32。

| type | flags | 四個 uint32 |
| --- | --- | --- |
| 1 hit | 1 DON／2 KA | event_id、peak_ms、sample epoch、queued_tick_ms |
| 2 heartbeat | clock_ready | sequence、HAL tick、丟棄事件數、送出失敗次數 |
| 3 sync | clock_ready | token、snapshot HAL tick、sample epoch、sample_ms |

Write command 為 `<BI`：opcode=1、uint32 token，回覆 type 3 通知。
sync 的 tick／sample_ms 來自既有 FIFO snapshot，並非命令收到瞬間。
`peak_ms` 的 sample clock、HAL tick、host perf_counter 是不同時間域，不能直接相減；
`ble_probe.py` 只保存同步資料；BLE 遊戲接收器另接上既有雙階段
sample clock→HAL→host 映射、校正及事件去重。每次重連先重新對時，未就緒時回退 RECEIVE。

事件佇列最多 32 筆；超過 250 ms 的排隊事件丟棄並計數；斷線／取消訂閱後清空，
離線動作不補送，避免重連後補打一串。Notify 送入控制器成功不代表應用層已確認；
此階段沒有應用層 ACK／補送；`ble_probe.py` 保留原始通知，遊戲接收器則依每手的
事件 ID、種類、峰值時間及 epoch 去重。
保留事件 ID 供比對遺漏／重複。重啟會重設 ID；不能跨開機直接當作全域唯一鍵。

使用 ST 原始 BlueNRG-MS ACI middleware 加板級 SPI3 port，來源與修改見
[THIRD_PARTY.md](THIRD_PARTY.md)。所有 SPI／HCI 在 main context 執行。
SPI 傳輸有 timeout；ST 同步 HCI 等待仍可能達 1 秒，尚不保證最壞延遲。
104 Hz 偵測及 FIFO 異常保護沿用原版，不開啟六軸 BLE 串流。

## 下一步

BLE 遊戲與雙手困難版已完成短測；後續仍需強制掉線恢復、極限譜面與雙手長測。
Wi-Fi 仍保留為既有展示基準。
