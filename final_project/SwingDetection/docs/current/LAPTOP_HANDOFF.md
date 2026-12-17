# 展示筆電：更新、設定與啟動

適用 Windows、Python 3.11，以及 `Demo_Left`／`Demo_Right` 展示韌體 `1.2-demo.1`。遊戲維持原版，共用接收器已支援 DEV／DEMO 標籤；更新時請保留完整 host 目錄，不要只複製 taiko_game.py。

## 1. 取得最新版 repo

已有 checkout：在 EmbeddedSystemLab 目錄執行：

```powershell
git status --short
git pull --ff-only origin main
```

若 Git 提示本機修改或分支分歧，先保留自己的修改再處理，勿用 reset 清除。全新安裝則在要存放 repo 的目錄執行：

```powershell
git clone https://github.com/danday940827-ux/EmbeddedSystemLab.git
cd EmbeddedSystemLab
```

以下命令都從 repo 根目錄開始。Wi-Fi 憑證、校正、虛擬環境與編譯產物不隨 repo 提供。若板子已燒錄 Demo 且網路設定正確，只需更新 host 並建立 Python 環境；拉取 repo 本身不會更新板子韌體或其目的 IP。

## 2. 建立筆電自己的 Python 環境

確認已安裝 Python 3.11（包含 tkinter），然後：

```powershell
py -3.11 -m venv final_project/SwingDetection/host/.venv
& ./final_project/SwingDetection/host/.venv/Scripts/python.exe -m pip install -r ./final_project/SwingDetection/host/requirements.txt
```

已有這台筆電的 .venv 可直接執行第二行更新依賴，不必重建。不要從其他電腦搬 .venv；也不要覆寫此筆電既有 `host/taiko_local.json`。新環境若要驗證程式，可執行（約一分鐘）：

```powershell
& ./final_project/SwingDetection/host/.venv/Scripts/python.exe -m unittest discover -s ./final_project/SwingDetection/host -p "test_*.py"
```

## 3. 確認熱點與板端目的 IP

1. 筆電和兩塊板子使用同一個 **2.4 GHz、WPA2 相容熱點**，允許用戶端互通。手機靠近兩板、固定位置並避免遮蔽。
2. 筆電連線後執行 `ipconfig`，讀取連接該熱點的 **Wi-Fi 介面 IPv4**。不要用手機閘道、VPN、WSL 或其他介面的 IP。
3. 核對已燒錄兩板的 `BOARD_REMOTE_IP` 是否等於筆電 IPv4；右手目的 TCP 為8002、左手8003。不能以開發電腦先前的 IP 作為筆電通用值。
4. IP 或熱點憑證不同時，依下節重建並燒錄兩板。只更新 repo、遊戲設定或 Windows 監聽位址，無法改變板內已燒錄的目的 IP。
5. Windows 第一次詢問防火牆時，允許這個 repo `.venv` 中的 Python 在展示使用的網路設定檔接收；需能接收 TCP8002、8003。若改變了 .venv 路徑，舊的程式規則可能不適用。不要為此關閉整個防火牆。

每次重開熱點或筆電重新連線後都應確認 IP。熱點、IP、防火牆與現場擺位未確認前，不能保證更新 repo 後立即連線。

### 需要重新燒錄時

在完整 repo 結構中，用 CubeIDE 匯入：

```text
final_project/SwingDetection/firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/STM32CubeIDE
```

選 Existing Projects into Workspace，保留原結構，不勾 Copy projects into workspace。下列檔案位於同一應用程式的 `Inc/`：

- 複製 `wifi_config.example.h` 為 `wifi_config_local.h`，填展示熱點 SSID／密碼。
- 複製 `board_profile_left_local.example.h`、`board_profile_right_local.example.h` 為對應的 `*_local.h`，將兩份 `BOARD_REMOTE_IP` 設成筆電的 Wi-Fi IPv4。

不要提交這些私人檔案。Project → Build Configurations → Set Active 選對應組態，Build：

| 板子 | 組態 | ELF（相對 STM32CubeIDE） |
| --- | --- | --- |
| 左手 | Demo_Left | `Demo_Left/SwingDetection_Demo_Left.elf` |
| 右手 | Demo_Right | `Demo_Right/SwingDetection_Demo_Right.elf` |

依已確認的板子標籤／ST-Link 序號對應燒錄，不依 USB 枚舉順序。核對 Run／Debug configuration 的 ELF 路徑，舊設定不一定跟隨 active configuration。既有 Debug_Left／Debug_Right 保留作研究；展示版無法切換為六軸錄製模式。更多差異見 [展示韌體指南](DEMO_FIRMWARE.md)。

## 4. 啟動原版遊戲

先關閉調校 GUI、文字接收器及其他遊戲實例，從 repo 根目錄執行：

```powershell
& ./final_project/SwingDetection/host/start_game.cmd
```

先開遊戲，再重置兩板。遊戲監聽 `0.0.0.0:8002` 和`:8003`；`0.0.0.0` 是接收端監聽位址，不能填成板端 RemoteIP。若此筆電曾自行改過遊戲 port，請核對 `host/taiko_local.json` 的 `port=8002`、`left_port=8003`。

開始前逐一確認 **左手和右手**：已連線、事件模式、取樣對時就緒。先等約10–15秒讓同步資料累積，不只看任一手已連線。兩手各做 DON／KA，確認回應，再試玩 Demo 曲目。

新環境預設 RECEIVE；若要使用已驗證的 BOARD_CLOCK 路徑，待兩手同步就緒後於選曲畫面按 Tab 選板子時間。按 C，以 L／R 分別選手完成打擊延遲校正；需要時按 V 調整聲音畫面同步。不要直接套用別台電腦的校正。Peak V1 不需要舊方向校正。完整按鍵見 [遊戲指南](TAIKO_GAME.md) 與 [雙手指南](DUAL_HAND_GAME.md)。

目前遊戲不顯示 DEV／DEMO 畫面標章；可從115200串口的 `FIRMWARE DEMO LEFT/RIGHT 1.2-demo.1` 或文字接收器的 BUILD_INFO 確認。若用文字接收器檢查，必須先關遊戲，結束後關掉接收器才開遊戲；例如從 host 目錄執行 `.venv/Scripts/python.exe tcp_server.py --port 8003` 檢查左手，右手用8002。

## 5. 常見問題與切回研究

| 現象 | 優先檢查 |
| --- | --- |
| 兩板皆未連線 | 熱點、筆電 Wi-Fi IPv4、板端已燒錄目的 IP、Python 防火牆規則 |
| 只有一手連上 | 對應手別的 ELF／IP／port、USB 供電與板子狀態 |
| 連接埠占用 | 關閉 GUI、文字接收器或另一個遊戲，不需重刷韌體 |
| 揮擊有反應但計分／畫面不合拍 | 先確認兩手同步與計時方式，再做筆電本機 C／V 校正 |
| GUI 無六軸曲線 | 展示版固定 EVENT_ONLY；要錄製研究請燒錄 Debug_Left／Debug_Right |
| 同步久未就緒或心跳延遲 | 檢查兩手連線與熱點擺位；恢復後等同步重新就緒 |

本次兩板已完成展示版標籤、事件與同步檢查，並不代表這台筆電或現場網路已完成完整歌曲／長時間驗證。開發版詳細診斷、原始錄製與研究工具仍保留；這次沒有新增另一份遊戲或變更計分、校正邏輯。
