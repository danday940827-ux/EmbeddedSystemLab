# 左手板獨立測試

狀態：A2 已完成左手韌體建置、ST-LINK 寫入驗證與真實 TCP 連線。左手 GZ 反轉後已完成雙手遊戲實測；零偏尚未獨立調整，其餘參數沿用右手 Peak V1 基準。

## 日常操作

1. 執行 `host/start_gui_left.cmd`，標題顯示 left，port 預設 8003。
2. 按「開始接收」，再重置左手板，等待 Wi-Fi 連線。
3. 確認峰值實驗 V1、104 Hz，保持 DEBUG 以顯示與錄製六軸。
4. 板面朝上、USB 向左，先靜放，再分別測 DON 下揮、KA 揮動及自然回手。測試時在資料收集填寫左手、板子朝向與預期序列；保留誤判。
5. 左手錄製存於 `host/recordings/left/`；舊方向模式的校正檔為 `host/direction_settings_left.json`。Peak V1 不使用舊方向校正。

## 建置與設定

共用同一個 CubeIDE SwingDetection 專案，新增 `Debug_Left` 與 `Debug_Right`；原有 Debug/Release 保留。

- 左手：`Debug_Left/SwingDetection.elf`，定義 BOARD_HAND_LEFT，TCP 8003。
- 右手：原 Debug 或 Debug_Right，維持原本 IP、TCP 8002 與偵測參數。
- 左手 IP：將 Inc/board_profile_left_local.example.h 複製為 board_profile_left_local.h，再填電腦 LAN IPv4。此本機檔忽略提交；修改後重新建置燒錄。
- Wi-Fi：沿用 wifi_config_local.h，不提交憑證。
- 接收位址使用目前電腦IPv4:8003；換網路需更新。

## 燒錄目標

各自記錄左／右手 ST-LINK 序號，設定燒錄目標。實體板請貼 L。
兩塊同時插入時必須指定序號；不要只依 probe 索引選板。左右手需各自選擇對應建置輸出。
CubeIDE 選 Debug_Left 建置，燒錄時核對 ELF 路徑與 ST-LINK 序號。

## 限制與下一步

此入口只供左手獨立GUI測試；雙板遊戲沿用start_game.cmd，見[雙手指南](DUAL_HAND_GAME.md)。
固定 gyro bias 暫沿用舊值；目前維持左手反轉GZ；如需調零偏，另錄靜止資料驗證。Wi-Fi 啟動期間曾出現 FIFO overrun 重設訊息，不將其當作穩態串流已掉樣的證據；仍需看接收序號與診斷。

本次實機接收 5483 組 IMU 資料，序號缺口 1；同步與狀態訊息各 27 筆。此為連線驗證，不等於動作辨識驗證。

## 左手 GZ 反轉試驗

左手 BOARD_HAND_LEFT：先扣除原有固定零偏，再反轉偵測器的 GZ，使用 +GY=DON、-GZ=KA。其餘門檻、正反峰比與保護時間不變。右手仍 +GZ=KA。
原始 IMU 曲線與 CSV 不反轉；PEAK_TRACE 的峰高是轉換後的偵測證據，axis 2 仍表示 KA/GZ。既有離線 Python 重播未加入左手轉換，不可直接宣稱與左手 C 決策一致。
GUI 關閉後用 start_gui_left.cmd 重開才會更新方向提示；提示依啟動手別顯示，非韌體握手驗證。錄製握法／備註請標明「left GZ inverted」。
此次已完成左右手極性 C 測試、原始輸入不變測試、ARM 建置與指定左手板寫入驗證；實際雙手成果見 [v1.2](V1_2_RELEASE.md)。
