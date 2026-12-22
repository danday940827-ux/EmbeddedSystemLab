# 太鼓 Demo — 電腦端執行包

這個 ZIP 只包含正式曲目、電腦端程式與 Wi-Fi 備用入口。
不含私人練習曲庫、私人入口、校正、紀錄、虛擬環境或韌體／Flash 備份。
板子需事先燒好相應 BLE 或 Wi-Fi 韌體；完整燒錄步驟請查看原始 repo README。

在解壓縮後目錄開 PowerShell，安裝 Python 3.11 的 BLE 環境：

```powershell
python -m venv ble/.venv
./ble/.venv/Scripts/python.exe -m pip install -r ble/host/requirements.txt
./start_game.cmd
```

開啟電腦藍牙、供電給兩塊 BLE 板，確認兩手連線／對時後按 C 校正，
Esc 回選曲，Enter 開始。新電腦需自己的校正；Wi-Fi 校正不會代替 BLE 校正。

展示建議使用外部 USB 供電（充電器／行動電源），並固定線材、避免拉扯接頭。
現場試跑與已知限制見執行包內的 `ble/DEMO_PREPARATION.md`。

Wi-Fi 備用需要板子已有 Wi-Fi 韌體、網路／IP 與防火牆設定正確，另安裝：

```powershell
python -m venv host/.venv
./host/.venv/Scripts/python.exe -m pip install -r host/requirements.txt
./start_game_wifi.cmd
```

正式曲庫為 `ble/charts/`、`ble/songs/`；音樂授權見 `ble/songs/CREDITS.md`。
僅將已確認可供展示／散布的內容放進這兩個目錄。匯出工具不會替你判斷授權。
