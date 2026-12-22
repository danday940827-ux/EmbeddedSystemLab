# Windows 離線展示安裝包

給 Windows 10／11 64 位元（Intel／AMD）的展示電腦。板子沿用 BLE v0.1.3，
安裝電腦端程式不會更動韌體。內附獨立 Python、固定版本套件、正式曲庫與繁中字型備援，
不需另外安裝 Python、CubeIDE 或連線下載套件。

## 帶到展示電腦

只複製 `ble/build/windows/TaikoDemo-v1.3-win64-日期時間.zip`，不要壓縮整個工作區或 build 資料夾。
相鄰 `.zip.sha256` 可用來核對傳輸是否完整。安裝包本身不含私人曲庫、既有校正、
原始紀錄、韌體、Flash 備份或編譯器。

1. 先全部解壓縮到可寫入的資料夾，建議使用桌面的短路徑，勿直接在 ZIP 內執行。
2. 雙擊 `INSTALL.cmd`。預設安裝到目前使用者的 `%LOCALAPPDATA%\TaikoDemo\版本資料夾`，
   建立 BLE 與 Wi-Fi 桌面捷徑。不需管理員權限，不更動系統 Python、PATH 或全域 PowerShell 設定。
3. 也可直接執行解壓縮資料夾最上層的 `start_game.cmd`，整份資料夾必須一起保留。
4. `CHECK_PC.cmd` 核對套件、檔案與正式譜面；完整說明為包內 `README_zh-TW.txt`。

可從 OneDrive 桌面解壓目錄安裝；只有雲端副本時，先讓整個資料夾下載完成。
舊包若出現 `Linked paths are not allowed during installation`，請重新下載修正版 ZIP，
解壓至新資料夾後再執行 INSTALL；不要只改安裝腳本，否則會和檔案校驗清單不符。

## 現場操作

關閉舊電腦的遊戲／BLE 接收器，開啟展示電腦的藍牙；建議板子外部 USB 供電。
啟動 BLE 捷徑，確認兩手連線與對時，按 C／V 用當天的音訊輸出重新校正，完整試玩預定曲目。
安裝檢查與模擬啟動不代表另一台電腦的藍牙、實際聲音延遲或供電已經驗證。
電腦 ST-LINK USB 接法的偶發 PIN 重啟仍為已知限制，見 [供電與現場準備](DEMO_PREPARATION.md)。

Wi-Fi 捷徑／`start_game_wifi.cmd` 保留，需相應 Wi-Fi 韌體和原本網路設定。
電腦端切換入口不會自動改變板子韌體。

新校正與紀錄分別放安裝目錄的 `app/ble/local/`、`app/ble/logs/`。
同版重裝會驗證檔案並保留這些資料；目的資料夾已存在但不是同版安裝時會拒絕覆寫。
預設安裝位置若有未完成、沒有 `installed.json` 的資料夾，會保留它，
自動改用 `-retry-2` 等新位置；再次安裝會沿用已完成的同版位置。
明確指定的 `-Destination` 仍不會覆寫不明資料夾。
安裝會顯示核對／複製進度，同版安裝進行中時會阻止第二個安裝程序；請等待原視窗完成。
轉交他人使用請給原始乾淨 ZIP，不要壓縮已試玩的安裝資料夾。

## 重建與測試

打包工具與固定套件版本在 [desktop/](desktop/README.md)。在專案根目錄執行：

```powershell
python ble/desktop/build_windows.py
python ble/desktop/verify_windows.py
```

建置機需上網；目標電腦不需要。建置工具只使用既有公開匯出白名單。
測試在工作區內的中文／空白路徑解壓安裝，核對實際捷徑，模擬無系統中文字型，
另模擬 OneDrive 雲端重新解析標記，實測解壓根目錄上層的 junction 可用、包內 junction 與路徑越界仍被拒絕。
預設位置殘留未完成資料夾時的恢復、同版重裝沿用恢復位置，以及跨程序安裝互斥也有實測覆蓋。
啟動 BLE 與 Wi-Fi 畫面（傳輸由替身取代），並檢查重裝保留校正、拒絕損壞來源及保護既有資料夾。
安裝包、下載快取與測試紀錄留在被 Git 忽略的 `build/windows/`。
