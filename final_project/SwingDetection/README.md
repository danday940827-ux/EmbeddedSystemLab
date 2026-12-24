[架構、演算法與延遲分析](../report.md)：報告前技術說明、第 29 筆案例、時間對齊及延遲估值。

# SwingDetection v1.3 — BLE 雙手空中太鼓

正式 BLE 入口已使用展示介面，保留完整校正與計時操作；畫面範圍與維持不變的功能見 [展示介面說明](ble/DEMO_INTERFACE.md)。

換機展示可使用 [Windows 10／11 x64 離線安裝包](ble/WINDOWS_INSTALLER.md)：內附執行環境與正式曲庫，無須另裝 Python；板子沿用現有韌體。

私人練習使用 `start_practice.cmd`，音樂／譜面放在忽略的 `ble/private_practice/`；正式入口與 Demo 匯出不會包含它們。操作與匯出方式見 [私人曲庫管理](ble/PRIVATE_PRACTICE.md)。

**BLE 雙手是正式版採用的預設連線方式。** Wi-Fi 保留為獨立備用方案。
BLE 正式程式、韌體、建置及診斷工具位於 `ble/`。
請整份下載 repo，不要只複製啟動檔或單一 Python 程式。

## 1. 準備與下載

本指南以 Windows 11、Python 3.11、STM32CubeIDE 2.2.0、STM32CubeProgrammer、
兩塊 B-L475E-IOT01A（左／右手）及電腦藍牙為基準。燒錄用 USB 線必須支援資料傳輸。
CubeIDE 提供 ARM GCC；CubeProgrammer 提供 ST-LINK 驅動與燒錄 CLI。
以下安裝命令在 PowerShell 執行；燒錄腳本預設在 `C:/ST` 尋找 CubeProgrammer。

```powershell
git clone https://github.com/danday940827-ux/EmbeddedSystemLab.git
cd EmbeddedSystemLab
git switch main
git pull --ff-only
cd final_project/SwingDetection
```

已下載者在 repo 根目錄執行 `git pull --ff-only`，再進入上述 SwingDetection 目錄。
本指南的相對路徑皆以此目錄為起點。已安裝 Python 時，可用 `python --version` 確認版本。

已有舊版 `experiments/ble` 的同學，先依 [目錄遷移指南](ble/MIGRATION.md) 搬移個人校正、紀錄與備份；不要刪除舊資料。

## 2. 安裝 BLE 遊戲環境

```powershell
python -m venv ble/.venv
./ble/.venv/Scripts/python.exe -m pip install -r ble/host/requirements.txt
```

不需啟用虛擬環境；啟動檔會使用這個環境。BLE 不需設定 Wi-Fi SSID、密碼、IP 或 TCP 防火牆。

## 3. 分別建置左右手韌體

```powershell
python ble/build.py --hand right
python ble/build.py --hand left
```

產物分別為 `ble/build/right/SwingBLE.elf`、
`ble/build/left/SwingBLE.elf`，並附 `.hex`。建置不會自動燒錄。
找不到工具鏈時，在每條命令加 `--gcc "C:/實際安裝路徑/arm-none-eabi-gcc.exe"`。
BLE 不使用 CubeIDE 的 Wi-Fi `Debug`／`Demo` ELF；請勿燒錯。

## 4. 確認手別並燒錄

先只接右手板的 **ST-LINK USB**。開啟 STM32CubeProgrammer，選 ST-LINK／SWD，
Refresh 並記下這塊板子的 ST-LINK Serial Number。用自己的序號替換下例；不要照抄他人的序號。
關閉 CubeProgrammer 連線，讓腳本能使用 ST-LINK，再執行：

```powershell
./ble/board.ps1 -Action Flash -Hand right -Serial "你的右手STLINK序號"
```

換成只接左手板，確認它自己的序號後執行：

```powershell
./ble/board.ps1 -Action Flash -Hand left -Serial "你的左手STLINK序號"
```

若 PowerShell 阻擋腳本，可僅對這次執行使用
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./ble/board.ps1 -Action Flash -Hand right -Serial "你的右手STLINK序號"`，左手改成 left 及自己的序號。
確認輸出 `Flash verified`。腳本首次燒錄前會備份原板完整 Flash，驗證序號與 SHA256，
備份不完整會停止燒錄；備份保存在各手 `build/`，請另行妥善保存，不要上傳 Git。
`build/` 不隨 repo 提供；不能使用同學的 Flash 備份還原自己的板。

## 5. 啟動、確認及校正

開啟電腦藍牙，讓兩板供電，每個手別只開一塊板；先關閉其他遊戲／BLE probe 接收器。
**展示建議使用外部 USB 供電**（USB 充電器／行動電源），揮動時避免拉扯接頭、接觸 RESET 或金屬接點。
本輪右手同線改外部供電、左手維持電腦供電，已連玩三首困難版正常，其中一首 105 全良。
電腦 ST-LINK USB 接法仍曾發生右手 PIN 重啟，根因尚未確定；正式展示前請用當天完整配置試跑。
目前可作為展示候選版，實測範圍與現場準備見 [展示準備](ble/DEMO_PREPARATION.md)。

```powershell
./start_game.cmd
```

也可在檔案總管雙擊 `SwingDetection/start_game.cmd`。這會啟動 **BLE 雙手**。
右手廣播名稱 `SwingBLE-R`、左手 `SwingBLE-L`；不需先在 Windows 手動配對。
底部確認兩手都已連線、對時就緒，再交替揮動確認 DON／KA 都有反應。

按 **C** 進行打擊延遲校正，分別依畫面提示校正左右手；按 **Esc** 回選曲，
↑／↓ 選 Demo 或忍者冒險普通／困難／極限，**Enter／Space** 開始。
換電腦或握法後重新確認校正；聲音畫面同步使用 **V**。
BLE 雙手校正保存在 `ble/local/taiko_ble_dual.json`，
紀錄在 `ble/logs/dual_game/`，不會覆寫 Wi-Fi 校正。

找不到某手時，檢查供電、手別韌體、藍牙及其他接收器是否佔用。
可掃描取得自己的地址，再明確指定：

```powershell
./ble/.venv/Scripts/python.exe ble/host/ble_probe.py
./start_game.cmd --address "右手BLE地址" --left-address "左手BLE地址"
```

掃描工具結束後再開遊戲。遇到斷線先保留紀錄，不急著按 RESET；
診斷見 [重置來源與已知問題](ble/RESET_DIAGNOSTICS.md)。

## 6. 切回 Wi-Fi 備用方案

**換啟動檔不會更換板子韌體。** 先關閉 BLE 遊戲，再選以下其中一種方式：

- 原本就有可用的 Wi-Fi 韌體備份：確認是自己同一塊板的備份，分別執行
  `board.ps1 -Action Restore -Hand right -Serial "你的右手STLINK序號"` 及 left。
  腳本在 `ble/`；Restore 只還原燒 BLE 前的內容，不保證那份內容原本就是 Wi-Fi。
- 新同學或沒有可用備份：依 [左右手 Wi-Fi 設定](docs/current/HOTSPOT_TRIAL.md)
  填自己的 2.4 GHz Wi-Fi、電腦 IPv4 與左右 TCP 8002／8003；在 CubeIDE
  建置並燒錄相應的 `Demo_Right`／`Demo_Left`，ELF 路徑見 [Wi-Fi 韌體指南](docs/current/DEMO_FIRMWARE.md)。

安裝獨立 Wi-Fi host 環境並啟動：

```powershell
python -m venv host/.venv
./host/.venv/Scripts/python.exe -m pip install -r host/requirements.txt
./start_game_wifi.cmd
```

允許 Python 通過私人網路防火牆，確認電腦和兩板在同一網路，左右手皆連線後校正。
原 `host/start_game.cmd` 仍是 Wi-Fi 入口。Wi-Fi 校正在 `host/taiko_local.json`；
切回 BLE 時重新燒錄左右 BLE ELF，再使用根目錄 `start_game.cmd`。

發布驗證、實玩結果與限制見 [v1.3 發布紀錄](docs/current/V1_3_RELEASE.md)。
正式採用 BLE 不代表已保證所有電腦或長時間遊玩皆零斷線。

---

## 譜面編輯與最終 Demo 準備

BLE 曲庫位於 `ble/charts/`，音樂位於 `ble/songs/`；範本放在 `ble/chart_templates/`。
新增／調整譜面見 [曲庫管理指南](ble/CONTENT_GUIDE.md)，封版前見 [Demo 準備](ble/DEMO_PREPARATION.md)。
修改後可從本目錄執行：

```powershell
./ble/.venv/Scripts/python.exe ble/host/check_charts.py --strict
```

## Wi-Fi 舊版與偵測研究參考

以下保留 v1.2／舊版 Wi-Fi 設定與研究背景；新版 BLE 安裝及燒錄請以上方步驟為準。

# SwingDetection v1.2 — 空中 DON／KA 揮擊偵測與太鼓遊戲

**2026-12-17 展示韌體：** 新增 `Demo_Left`／`Demo_Right`，共用完整偵測與保護、固定事件模式、精簡串口及傳輸；原開發組態保留。已完成軟體驗證、左右板燒錄、標籤／事件接收／時間同步檢查；尚未完成完整遊玩與展示環境長測，見 [展示韌體指南](docs/current/DEMO_FIRMWARE.md)。

**2026-12-16 v1.2：雙手操作與手機熱點展示基準。** 右手8002、左手8003，各自同步與校正；右手偵測參數保留，左手只反轉偵測GZ。加入心跳恢復與傳輸診斷；手機熱點已完成雙手Demo40全良、忍者冒險46全良。成果、限制及發布狀態見 [v1.2更新紀錄](docs/current/V1_2_RELEASE.md)，操作見 [雙手遊戲](docs/current/DUAL_HAND_GAME.md) 與 [熱點設定](docs/current/HOTSPOT_TRIAL.md)。

新安裝仍預設RECEIVE，現有校正保留；上述實測使用BOARD_CLOCK。手機近距離配置已改善穩定性，仍有環境與擺位限制，不保證零斷線。

**同伴操作重點：手機熱點靠近兩板並避免遮蔽；新版連線檢查在3秒提示延遲、5秒判定失聯，板子會嘗試重連。** 先看[連線提示與擺放](docs/current/DUAL_HAND_GAME.md#同伴先看連線提示與擺放)，遇到停頓先查連線，不先改偵測門檻。

## v1.1與單手歷史基準


**2026-12-15 v1.1：時間同步與延遲補判更新。** 新增共用 TCP／事件架構及取樣時間→MCU→遊戲映射；使用者新版 Demo 40 全良，晚到事件成功補判。**維持開發版與 RECEIVE 預設**，BOARD_CLOCK 可選用；未消除傳輸延遲。成果、限制及未來展示版精簡規劃見 **[v1.1 更新紀錄](docs/current/V1_1_RELEASE.md)**。

**第一階段完成版：2026-12-13。** B-L475E-IOT01A1 以 104 Hz 六軸 FIFO 取樣，板端 Peak V1 辨識 DON／KA，透過 Wi-Fi／TCP 連接 Python GUI 與太鼓遊戲。

**v1.0 單手歷史基準：正反峰比 1.0（SWING_PEAK_RATIO_PROFILE=1），遊戲使用 RECEIVE（收到時間）並依電腦校正。** 使用者實測 Demo 40/40 全良、Ninja Adventure 46/46 全良；結算截圖、固定設定與限制見 **[v1.0 完成紀錄](docs/current/V1_0_RELEASE.md)**。一般搬動誤觸與板子時間同步問題仍保留，並非所有動作的準確率保證。

[最新版指南](docs/current/README.md) · [檔案／版本對照](PROJECT_LAYOUT.md) · [歷史文件](docs/archive/README.md) · [研究筆記](docs/research/README.md)。原始 Lab 保留；舊指南的參數不可直接混用。

## 同學先看：怎麼揮比較容易辨識？

- 固定**右手、板面朝上、USB 向左**的握法，先以相同握法測試。
- **建議配合手腕轉動，像拿鼓棒空揮。** DON 下揮、KA 左揮時，讓板子有清楚的旋轉脈衝，再自然回位；不需要猛甩或碰撞物體。
- 新版事件偵測主要看**角速度（陀螺儀）**：右手板軸 **+GY → DON、+GZ → KA**（左手v1.2為−GZ → KA）。不是直接判定世界座標的上下左右。
- 手腕幾乎不轉、只把板子平移，即使移動很大也可能漏判。翻面、換手或更改安裝方向，也不能假設仍有相同分類。
- **本版不使用舊的加速度方向校正。** GUI 顯示「峰值實驗 V1」時，不需重做舊方向校正。六軸仍持續取樣與錄製，加速度保留作分析及超限保護。

完整操作與切回方式見 [Peak V1 試用指南](docs/current/PEAK_V1_TRIAL_GUIDE.md)。

## 最新偵測方式與參數

加速度、陀螺儀及 FIFO 同步由 52 Hz 改為 **104 Hz**，每組資料約 **9.62 ms**；時間戳換算、INFO 與電腦端錄製檢查一併更新。**104 Hz 不代表每秒可辨識 104 次擊打**。

舊版收集 200 ms 再分類，可能混入回手或下一擊，也曾遇到歷史峰重用與準備動作先鎖定方向。新版改為：

```text
LSM6DSL 六軸 FIFO（104 Hz）
  → STM32 單位換算、固定 gyro bias 補償
  → GY/GZ 局部正峰 → 峰後下降 → 正反強度／主軸檢查
  → 接受 DON／KA → 更新峰間保護
  → TCP 8002 → 調校 GUI／太鼓遊戲
```

三筆樣本確認局部峰，**通過後才發事件並占用保護時間**。拒絕的弱跨軸候選不會先消耗保護；不重新分類含舊峰的固定 200 ms 視窗，也不要求兩軸先完全靜止。

| 項目 | 最新峰值基準 |
|---|---|
| 取樣／量程 | 104 Hz；加速度 ±8 g、陀螺儀 ±1000°/s |
| 峰值起點 | 90°/s |
| 峰後確認 | 從峰下降至少 40°/s |
| 正反強度 | 正峰至少為前 400 ms 同軸反向峰的 1.0 倍 |
| 主軸判定 | GY/GZ 平方幅度中，主軸占比至少 55% |
| 已接受峰值間隔 | 至少 80 ms；不是等待完全靜止 |
| 未確認峰逾時 | 400 ms；不是固定等待 400 ms 才發事件 |
| 分類 | 右手 +GY=DON、+GZ=KA；左手 −GZ=KA，不套用舊方向 gate |
| 保護 | 飽和、取樣間斷／FIFO 異常重設證據，避免跨缺口串接 |

實作：[peak_detector.h](firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/Inc/peak_detector.h)。仍使用固定 gyro bias，沒有自動姿態融合或即時偏移校正。

## 匯入、設定與燒錄

開發環境：Windows、STM32CubeIDE 2.2.0、Python 3.11；套件見 `host/requirements.txt`。

1. CubeIDE → File → Import → General → Existing Projects into Workspace，選：
   `firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/STM32CubeIDE`。
   匯入 **SwingDetection**，保留完整 firmware 結構，不要勾 Copy projects into workspace。
2. 雙手完整設定優先依 [熱點／左右手建置指南](docs/current/HOTSPOT_TRIAL.md)；下方單手路徑仍保留相容。在同一應用程式的 `Inc`，複製 `wifi_config.example.h` 為 `wifi_config_local.h`，填自己的 **2.4 GHz WPA2** Wi-Fi 名稱與密碼。真實憑證不在 repo。
3. 使用 `Inc/board_profile_left_local.h`／`board_profile_right_local.h` 的 `BOARD_REMOTE_IP` 指定**接收電腦在同一區域網路的 IPv4**，右手port為`8002`、左手`8003`。電腦可接同一路由器的有線或 Wi-Fi；程式內預設 IP 只是開發範例，請勿直接沿用。
4. 支援資料的 USB 線接板子 **ST-LINK 接口**。CubeIDE Refresh（F5）→ Build → Run 燒錄 `Debug/SwingDetection.elf`；若用 Debug，按 Resume（F8）。
5. 電腦只開一個接收器，允許其 Python 在對應網路通過防火牆。先開接收，再重置板子。

```powershell
cd host
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start_gui.cmd
```

GUI 按「開始接收」，監聽 `0.0.0.0:8002`；`0.0.0.0` 只供電腦監聽，不是板子的 RemoteIP。連線失敗先確認 8002 已監聽，再查 Wi-Fi、安全模式、訪客隔離與防火牆。

成功後 GUI 應顯示 **「峰值實驗 V1」**；串口 `115200 / 8N1` 應看到 `GESTURE READY: PEAK_V1 ... 104Hz`。較早的 `ACCEL OK: ODR=52Hz` 是 BSP 初始化訊息，後續 FIFO 才是實際 104 Hz。

## GUI、遊戲與錄製

- **DEBUG 調校模式**：六軸曲線、分類事件、峰值診斷與錄製。
- **EVENT_ONLY 事件模式**：保留偵測，只傳事件／狀態，暫停原始曲線；模式不是演算法切換。
- **遊戲**：關閉調校 GUI，再執行 `host/start_game.cmd`。操作、C 打擊延遲校正與 V 畫面同步見 [太鼓遊戲指南](docs/current/TAIKO_GAME.md)。新峰值模式不需舊方向校正；音訊／畫面校正仍依電腦調整。
- **錄製**：選 DEBUG，開「資料收集 DON／KA」，確認「峰值診斷 V1：已支援」。填握法、組別與預期序列；每筆約 3 秒／313 組，自動存 CSV＋JSON，不需成功偵測才保存。
- **標註**：單擊標籤與預期序列須一致；雙擊選 OTHER 並填 DON DON、DON KA 或 KA DON。做對但辨識錯請保留，只有實際操作錯誤或品質不符才排除。

資料存在 `host/recordings/<session>/`，被 Git 忽略。JSON 保存演算法、參數與接受／拒絕原因；按「產生分析摘要與範例圖」輸出摘要及候選 CSV。

詳見 [試用指南](docs/current/PEAK_V1_TRIAL_GUIDE.md)。[診斷錄製指南](docs/archive/DIAGNOSTIC_RECORDING_GUIDE.md) 的實驗分組仍可參考，但舊校正與候選開始方式以本 README 為準。

## 協定與診斷

加速度 mg，角速度 mdps（除以 1000 為 °/s），時間為板端毫秒。

```text
INFO,IMU6_V1,104,8,1000
CLASSIFIER,TAIKO_PEAK_V1
PEAK_CONFIG,1,104,90000,40000,400,1,1,80,55
IMU,seq,time_ms,ax_mg,ay_mg,az_mg,gx_mdps,gy_mdps,gz_mdps
EVENT,event_id,peak_time_ms,DON|KA
PEAK_TRACE,time_ms,onset_ms,peak_ms,axis,reason,peak_mdps,opposite_mdps
```

PEAK_TRACE：axis `1=GY/DON`、`2=GZ/KA`；reason `1=接受`、`2=反向峰相對較強`、`3=峰間保護`、`4=峰確認逾時`。EVENT 只有接受事件，拒絕不占事件 ID。峰值時間不等於確認／送出時間。

STATUS、COUNTS、DIAG、模式指令與 ACK 保留，解析器相容歷史封包。資料掉樣、補送或逾時要和辨識失敗分開分析。

## 已知結果與限制

- 移植前，139 筆有效錄製的 C/Python 接受事件、時間、峰高與拒絕原因逐筆一致。這是回顧比較，不是整體準確率或逐擊 recall 保證。
- ARM 建置、C 峰值／FIFO 整合，以及 GUI、錄製、協定與遊戲接收測試通過。
- 使用者已上板試用：12/12 的 1.5 基準批次 27 筆正樣本中 25 筆完整符合預期；一筆 KA 被當時 1.5 比例條件拒絕（v1.0 的 1.0 已於回放救回），一筆 DON→KA 因弱跨軸峰搶先變成 KA→KA。已保存峰值決策與 Python 重播一致。
- 該批 DON→DON 6/6、KA→DON 4/4 完整符合；雙峰間距約 269–529 ms，不能保證更快連擊。
- 一般搬動可能被算成擊打；目前優先保留有效揮擊，但重複計數與分類錯誤仍須追蹤。
- 固定握法、gyro 事件路徑，不保證純平移、換手、改裝位置或不同人的動作皆適用。
- 沒有逐擊同步時間標註，事件數足夠不等於每一擊都抓對。板端峰值到確認延遲不含網路、GUI、遊戲與音訊。

原始錄製保留本機，未隨 repo 發布。離線研究腳本需要對應 session 才能重現完整數據，全新 checkout 不能宣稱已重新驗證該批錄製。

## 後續可以優化什麼？

先固定本版作基準，**一次只改一項並保留對照**：

1. **弱擊與強弱交替**：v1.0 已採 1.0，保留舊 1.5 對照；仍需更多強弱交替與新 session 驗證。
2. **跨軸仲裁**：弱 KA 先通過可能擋住稍後強 DON。可研究短暫暫存、比較主峰後再分類；需衡量新增延遲與合併真雙擊的風險。
3. **更快連擊**：研究 80 ms 保護與峰後下降條件，同時檢查重複計數，不把縮短所有時間當成必然改善。
4. **平移與握法泛化**：需要另行驗證加速度／姿態證據，不能只降低 gyro 門檻。
5. **實際事件時間與手感**：少量同步影片／時間標記驗證真擊打，再分開校正聲音與畫面。
6. **資料品質與驗證**：保留錯誤試次，區分補送／掉樣與辨識失敗；已拿來調規則的 test 不再是盲測，選定規則後另錄新 session。

來源與設計比較見 [空中擊打研究筆記](docs/research/air_drumming_research.md)。研究候選尚未取代上面的固定參數；不需為消除搬動誤觸而持續加嚴。

## 開發驗證與切回原版

不需本機錄製資料的峰值測試：

```powershell
cd host
.\.venv\Scripts\python.exe -m unittest test_gesture_baselines test_gesture_followup test_hit_priority test_peak_protocol
```

`evaluate_gesture_baselines.py`、`evaluate_gesture_followup.py`、`evaluate_hit_priority.py` 為離線研究；`verify_peak_firmware.py` 需本機錄製 manifest 與編譯後的 C 工具。分析輸入與輸出不在 repo。

切換位於 [detector_config.h](firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/Inc/detector_config.h)：

```c
#define SWING_USE_PEAK_V1 1  /* 最新基準；改 0 切回原方向／視窗偵測器 */
```

改後重新 Build、燒錄並重開 GUI；切回 0 才使用舊方向校正。原版保留同峰值去重，方向視窗實驗關閉。

本機 Wi-Fi 憑證、方向／遊戲校正、錄製資料、虛擬環境與建置產物皆不應提交；不要分享 `wifi_config_local.h` 實際內容。
