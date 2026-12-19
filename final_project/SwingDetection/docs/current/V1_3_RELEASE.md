# v1.3 — BLE 雙手正式採用

BLE 雙手為正式版採用方式，Wi-Fi 為備用。從新下載 repo 開始的完整安裝、左右燒錄及回退步驟見 [專案 README](../../README.md)。

在 `SwingDetection` 目錄雙擊 `start_game.cmd`，預設連接左右 BLE 板。
`start_game_wifi.cmd` 是獨立 Wi-Fi 入口；原 `host/start_game.cmd` 也仍可使用。
切換傳輸需要相應韌體；Wi-Fi 入口不會把目前 BLE 板自動轉為 Wi-Fi。

## 安裝與操作

需要 Windows 藍牙、Python 3.11，以及已燒錄對應左右手 BLE 韌體的板子。
在 `experiments/ble` 執行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r host/requirements.txt
```

回到 `SwingDetection` 執行 `start_game.cmd`。每手只開一塊同名裝置；
必要時可傳入 `--address` 與 `--left-address` 指定地址。
兩手連線、對時就緒後按 C 校正，Esc 選曲。換電腦、供電或握法後重新確認。
BLE 單手、雙手及 Wi-Fi 的校正與紀錄分開，個人校正不隨 repo 發布。
BLE 實作暫留 `experiments/ble` 以保持這次整合的差異可追蹤；它是新版預設入口的實作。

包含 Demo、忍者冒險普通／困難／極限，以及主線的百萬分制、揮擊時間排序修正。
BLE 遊戲核心採用固定 `8745b08` 快照並驗證雜湊，與合併進來的主線版本一致。

## 驗證與限制

使用者已完成右手普通及雙手困難遊玩，回報反應正常。
先前電腦 ST-LINK USB 供電曾出現 PIN 重置；右手使用同一條線改外部供電後，
相近力道測試 114 秒、130 次揮擊未再出現異常重啟或逾時，使用者後續回報穩定。
目前沿用已測試的外部供電配置；尚不能歸因於電腦供電不足或單一線材元件。
左手另曾發生 MCU 未重啟的 BLE 心跳逾時並恢復，原因仍未確認。
短測不能保證所有電腦、供電及長時間遊玩皆零斷線。
詳見 [重置調查](../../experiments/ble/RESET_DIAGNOSTICS.md) 與
[雙手操作](../../experiments/ble/DUAL_GAME.md)。

## 回退與資料保護

Wi-Fi 韌體、建置組態與既有入口保留；回到 Wi-Fi 需燒錄相應韌體。
本機 Flash 備份只供原板還原，不發布備份、密碼、個人校正或原始遊玩紀錄。
既有 `final-project-v1.2.0` 標籤保留；新版發布標籤為 `final-project-v1.3.0`。

## 本次發布檢查

BLE 與固定上游回歸 90 項、完整 host／Wi-Fi 回歸 164 項全數通過。左右手 ARM 韌體完整建置通過；只有既有 ST 未使用參數警告。相對最新主線 8745b08，既有 host 與 firmware 沒有額外修改；私人產物排除檢查通過。BLE CLI 匯入與參數檢查通過。本輪未重新燒錄，硬體實玩依前述測試紀錄。
