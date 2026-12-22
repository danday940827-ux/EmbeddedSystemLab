# 最終 Demo 整理前的確認

正式入口的介面已整理，操作見 [展示介面說明](DEMO_INTERFACE.md)；最終封版仍需實際電腦試玩。

正式 Demo 只讀 `charts/`、`songs/`；私人內容放在忽略的 `private_practice/`。封裝請從專案根目錄執行 `./ble/.venv/Scripts/python.exe ble/host/export_demo.py`，不要直接壓縮整個工作資料夾。這是電腦端執行包，板子需預先燒好韌體。

目前是正式 BLE 版本的整理基礎，尚未凍結為最終 Demo。

- 入口：專案根目錄 `start_game.cmd`；Wi-Fi 備用為 `start_game_wifi.cmd`，需要相應韌體。
- 曲目：在 `charts/` 保留展示要用的譜面；編輯方式見 [曲庫指南](CONTENT_GUIDE.md)。
- 譜面檢查：從專案根目錄執行 `./ble/.venv/Scripts/python.exe ble/host/check_charts.py --strict`。
- 展示電腦：使用固定音訊輸出與電源配置，確認兩手連線、對時，完成該電腦的 C／V 校正。
- 試玩：兩手各測 DON／KA，連玩預計展示的曲目，記錄是否斷線、重啟、漏判及校正是否跟手。
- 封版：完成上述實玩後再選定提交與發布標籤，保存曲目清單、操作說明及已知限制。

本機 `local/`、`logs/`、`.venv/`、Flash 備份不隨 Git 分享。
目前仍保留先前 PIN 重置與無 MCU 重啟的 BLE 逾時調查結果，
詳見 [RESET_DIAGNOSTICS.md](RESET_DIAGNOSTICS.md)。
測試通過與目錄整理不表示已完成長時間或現場展示驗證。
