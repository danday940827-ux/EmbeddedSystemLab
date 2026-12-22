# 從舊實驗目錄更新至正式 BLE 目錄

正式位置為 `SwingDetection/ble/`。根目錄 `start_game.cmd` 仍啟動 BLE 雙手，
`start_game_wifi.cmd` 仍啟動 Wi-Fi。這次僅整理檔案與路徑，不需要重新燒錄板子。

## 全新下載

依 [README](../README.md) 在 `ble/.venv` 安裝依賴，建置與燒錄也使用 `ble/`。

## 已使用舊版的電腦

先關閉遊戲及 BLE 接收器，再更新 repo。Git 不會搬移忽略的私人檔案；
舊 `experiments/ble/` 可能仍留下環境、校正、日誌及備份。
不要刪除它，也不要將它提交到 Git。

在 `SwingDetection` 目錄重建新的環境：

```powershell
python -m venv ble/.venv
./ble/.venv/Scripts/python.exe -m pip install -r ble/host/requirements.txt
```

在檔案總管依下表搬移自己的資料。若目標已有同名檔，先保留兩份並確認內容，
不要覆寫新的校正或別塊板子的備份。

| 舊位置 | 新位置 | 用途 |
| --- | --- | --- |
| `experiments/ble/local/` | `ble/local/` | 單手／雙手個人校正 |
| `experiments/ble/logs/` | `ble/logs/` | 歷史遊玩與診斷紀錄 |
| `experiments/ble/build/right/before-ble.bin`、`.json` | `ble/build/right/` 同名檔 | 原右手板 Flash 備份及序號／雜湊資料 |
| `experiments/ble/build/left/before-ble.bin`、`.json` | `ble/build/left/` 同名檔 | 原左手板 Flash 備份及序號／雜湊資料 |

不要搬移舊 `.venv`；虛擬環境內部分工具含絕對路徑，重新安裝比較可靠。
需要重建韌體時使用新的 `ble/build.py`，不沿用舊的 `.o`／ELF。
改過的桌面捷徑、工具命令或外部腳本也要更新至 `ble/`。
本專案仍保留原手別與協定版本，Wi-Fi 校正 `host/taiko_local.json` 不需搬移。
