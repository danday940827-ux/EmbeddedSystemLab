太鼓 Taiko v1.3 — Windows 10／11 64 位元離線展示包

此包內附獨立執行環境，不需要另外安裝 Python、pip 或 STM32CubeIDE。
另附繁中字型備援，不必安裝系統字型。
板子沿用已燒好的 BLE v0.1.3 韌體；安裝不會更改板子韌體。

一、安裝
1. 將整份 ZIP 複製到展示電腦，先「全部解壓縮」，不要直接在 ZIP 裡執行。
2. 雙擊 INSTALL.cmd。安裝至目前使用者的 LocalAppData\TaikoDemo\版本資料夾，建立桌面 BLE／Wi-Fi 捷徑。
3. 不需管理員權限或上網，不會改系統 Python、PATH、防火牆或全域 PowerShell 設定。
4. 也可直接在解壓縮資料夾執行 start_game.cmd；整個資料夾必須一起保留。

二、第一次使用
1. 開啟電腦藍牙；關閉舊電腦的遊戲／BLE 接收器，避免板子被佔用。
2. 建議板子使用外部 USB 供電，固定線材並避免拉扯接頭。
3. 可先雙擊 CHECK_PC.cmd 檢查檔案、執行環境與正式譜面。
4. 從桌面 Taiko Demo BLE 捷徑或 start_game.cmd 啟動。
5. 確認左右手連線及對時就緒；按 C 校正打擊延遲、按 V 校正聲音與畫面。
6. 使用展示當天的音訊輸出，完整試玩預定曲目。↑↓選曲，Enter／Space開始，Esc返回。

三、Wi-Fi 備用
使用 start_game_wifi.cmd 或桌面 Wi-Fi 捷徑。需板子已燒好相應 Wi-Fi 韌體，
並具備原本的網路／IP／防火牆設定；只有電腦端切換入口不會把 BLE 板自動變成 Wi-Fi 板。

四、資料與版本
本包僅含正式曲庫，不含私人歌曲、私人譜面、既有校正、遊玩紀錄或 Flash 備份。
本機新校正放 app\ble\local\，新紀錄放 app\ble\logs\；不要把這些當成新的乾淨安裝包轉傳。
重複執行同一版安裝會核對檔案並保留校正／紀錄，不覆寫不同內容的既有資料夾。
要移除時先關閉遊戲，按需求備份校正，再手動刪除該版本安裝資料夾與相應桌面捷徑。

五、已知限制
電腦 ST-LINK USB 接法曾發生右手 PIN 重啟，根因未確定，展示建議外部供電。
先前右手外部供電、左手電腦供電已連玩三首困難版正常；換機後仍需完整試跑。
CHECK_PC 的靜態檢查不能證明新電腦的藍牙、喇叭延遲或現場供電已驗證。

詳細操作、供電與還原說明：app\ble\DEMO_PREPARATION.md、app\ble\IMU_STARTUP.md。
執行環境版本與檔案清單：package.json、manifest.json。授權說明：THIRD_PARTY.txt。
