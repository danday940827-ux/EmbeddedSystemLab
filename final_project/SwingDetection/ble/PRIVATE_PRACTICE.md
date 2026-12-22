# 本機私人練習曲庫

| 用途 | 譜面 | 音樂 | 啟動入口（專案根目錄） |
| --- | --- | --- | --- |
| 正式 Demo | `ble/charts/` | `ble/songs/` | `start_game.cmd` |
| 私人練習 | `ble/private_practice/charts/` | `ble/private_practice/songs/` | `start_practice.cmd` |
| Wi-Fi 備用 | `host/charts/` | `host/songs/` | `start_game_wifi.cmd` |

私人入口只顯示私人曲目，正式入口只顯示正式曲目，不會自動合併或複製。
目前私人曲庫留空；第一次啟動也會建立資料夾。
將來決定歌曲後，把自己取得的音檔放入私人 songs，把 `.tja` 放入私人 charts，
`WAVE:../songs/音樂檔名.ogg` 即指向私人音樂。格式見 [製譜指南](CONTENT_GUIDE.md)。

從 `SwingDetection` 目錄執行：

```powershell
./start_practice.cmd
```

視窗標題會標示「私人練習」。沿用同一台電腦與板子的 BLE 校正，
練習紀錄只放在 `ble/private_practice/logs/`，不寫入正式遊玩紀錄。
也可使用 `./ble/.venv/Scripts/python.exe ble/host/check_charts.py --practice --strict` 檢查私人曲庫。
空曲庫會提示沒有 `.tja`；不用先放入測試歌曲。

## Git 與匯出

整個 `ble/private_practice/` 已加入 `.gitignore`；正常的 `git add`／push 不會包含它。
不要使用 `git add -f` 強制加入私人檔，也不要把私人音樂複製到正式 `songs/`。
正式譜面的 WAVE 必須指向自己的正式 songs 目錄，不能引用私人曲庫。

準備 Demo 時，使用專用匯出工具，**不要直接壓縮整個工作資料夾**：

```powershell
./ble/.venv/Scripts/python.exe ble/host/export_demo.py
```

ZIP 位於 `ble/build/demo/`，只收錄明確列出的正式執行程式與正式曲庫，
不包含私人入口、私人音樂／譜面／紀錄、個人校正、虛擬環境或 Flash 備份。
這是電腦端執行包；板子需事先燒好相應韌體，使用方式見 [打包說明](DEMO_PACKAGE.md)。
私人使用、公開 Demo 及散布音檔的授權範圍不同；分類功能不會替代音樂使用許可。
