# 太鼓展示版：Windows 離線安裝

適用 Windows 10／11 64 位元（Intel／AMD）。只需下載根目錄的 ZIP，無須下載整個 repo、
另裝 Python 或 STM32CubeIDE；遊戲與固定執行環境已內附，安裝時不需上網。

**[直接下載展示安裝包](https://github.com/danday940827-ux/EmbeddedSystemLab/raw/refs/heads/main/TaikoDemo-v1.3-Windows-x64.zip)**

**安裝重試修正版（160412）：** 已保留 OneDrive 相容性修正。若先前留下沒有完成標記的安裝資料夾，新版會保留它並另選新位置，不必刪除舊資料。安裝會顯示進度，請勿同時開兩個安裝視窗；若只要試玩，可直接雙擊最上層 `start_game.cmd`。

1. 下載 `TaikoDemo-v1.3-Windows-x64.zip`，選「全部解壓縮」，不要直接在 ZIP 內執行。
2. 進入解壓縮後的 `TaikoDemo-v1.3-win64-日期時間` 資料夾，雙擊 `INSTALL.cmd`。
3. 使用桌面的 **Taiko Demo BLE** 捷徑；也可直接執行最上層 `start_game.cmd`。
4. 開啟藍牙，關閉舊電腦的遊戲／BLE 接收器；板子建議外部 USB 供電。
5. 確認左右手連線及對時，按 **C** 校正擊打延遲、按 **V** 校正聲音與畫面，再完整試玩。

安裝到目前使用者的 LocalAppData，無需管理員權限，不改系統 Python 或 PATH。
`CHECK_PC.cmd` 可檢查安裝包、執行環境、字型與正式譜面；完整操作說明為包內 `README_zh-TW.txt`。

## 韌體與 Wi-Fi 備用

板子沿用預先燒好的 **BLE v0.1.3**，本包不會燒錄或修改韌體。
Wi-Fi 捷徑與 `start_game_wifi.cmd` 保留，但需板子已有相應 Wi-Fi 韌體及原本網路設定。
電腦端切換入口不會把 BLE 板自動改成 Wi-Fi 板。

## 版本、驗證與資料

- 本包遊戲來自主線 `a67b0e8`，內含四份正式譜面、繁中字型備援、Python 3.14.11 與固定套件版本。
- 已通過中文／空白路徑安裝、捷徑核對、BLE／Wi-Fi 畫面啟動、字型備援、
  同版重裝保留校正、拒絕損壞來源及保護既有資料夾的測試；包內執行環境通過 111 項回歸測試。
- 畫面啟動測試採替身傳輸；另一台電腦的實際藍牙、音訊與供電仍需現場試跑。
- 電腦 ST-LINK USB 接法曾出現右手 PIN 重啟，根因未確定，展示建議外部供電。
- 不含私人曲庫、既有校正、原始測試／遊玩紀錄或 Flash 備份。
  新校正與紀錄在安裝資料夾的 `app/ble/local/`、`app/ble/logs/`；不要轉傳已試玩的資料夾當作乾淨安裝包。
- 相鄰的 `TaikoDemo-v1.3-Windows-x64.zip.sha256` 可核對下載完整性。

打包工具及固定套件版本見 [desktop/](final_project/SwingDetection/ble/desktop/README.md)。
