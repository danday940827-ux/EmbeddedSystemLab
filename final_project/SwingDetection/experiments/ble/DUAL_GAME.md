# 雙手 BLE 太鼓遊戲（實驗中）

2026-12-19。`experiment/ble-direct` 的 v0.3 實驗；不覆寫穩定 Wi-Fi 版本。

後續已更新兩板 BLE 韌體 v0.1.1，補上初始化重試／失效連線恢復，見
[失聯恢復筆記](RECOVERY_NOTES.md)。

## 啟動與校正

```powershell
cd SwingDetection/experiments/ble
.\.venv\Scripts\python.exe -m pip install -r host/requirements.txt
.\start_game_ble_dual.cmd
```

自動尋找各一塊 `SwingBLE-R`、`SwingBLE-L`。也可依掃描結果明確指定：

```powershell
.\start_game_ble_dual.cmd --address FF:6B:06:B4:46:D5 --left-address E7:78:39:49:B6:8D
```

這是本次實測地址，換板時重新掃描；首次選定後不會在重連時改連另一塊。
兩手地址不能相同，收到通知也會核對 hand 欄位，組態不符就不送入遊戲。

- 底部顯示各手連線、對時及同步往返狀態。
- C 進打擊校正；R 選右手、L 選左手，各跟節拍揮至少 8 次，自動存檔。
- Esc 回選曲，↑↓ 選普通／困難／極限，Enter 開始。單手也可打任何 DON／KA。
- 初次雙手設定沿用**已測的右手 BLE 校正**，左手預設 0，應另做左手校正。
- Tab 切換 RECEIVE／BOARD_CLOCK。先以 RECEIVE 實玩；BOARD_CLOCK 在對時未就緒時
  回退 RECEIVE。每手有獨立 HAL→host 與 sample→HAL 模型、epoch 與去重。
- 左手仍只反轉偵測 GZ：+GY=DON、−GZ=KA；右手 +GY=DON、+GZ=KA。

校正檔：`local/taiko_ble_dual.json`；日誌：`logs/dual_game/`。
右手單板的 `local/taiko_ble_right.json` 與穩定 Wi-Fi `host/taiko_local.json` 均不覆寫。
每手獨立重連；一手離線時另一手仍可操作。自動開始譜面的 `--chart` 等兩手對時皆就緒。

## 線上 repo 整合

已 fetch 並檢查 [上游 8745b08](https://github.com/danday940827-ux/EmbeddedSystemLab/tree/8745b084e3c65c95034bed719ced43d447dfcaf3/final_project/SwingDetection/host)：

| 譜面 | 音符數 | 最短間隔 |
| --- | --- | --- |
| Demo | 40 | 500 ms |
| 忍者冒險 普通 | 46 | 500 ms |
| 忍者冒險 困難 | 105 | 250 ms |
| 忍者冒險 極限 | 140 | 125 ms |

同時引入該版本的 1,000,000 滿分制（90% 判定分、10% 最長連擊），以及依實際揮擊時間
重排晚到事件的判定／音符消失修正。評分視窗維持良 ±100、可 ±200、不可 ±250 ms。

上游檔案原封不動存放 `upstream_game/`，逐檔 SHA256 與 revision 見
`upstream_game/UPSTREAM.json`。BLE 入口先載入此固定快照；穩定 Wi-Fi 入口仍使用
原本 host 下的遊戲。音樂來源與授權保留於 `upstream_game/songs/CREDITS.md`。
BLE 譜面警告使用目前 Peak V1 的 80 ms 峰間保護；不把舊偵測器 500 ms 警告套用到新譜面。
125 ms 是譜面間隔，不代表每次實際動作都能成功辨識。

## 本次雙手困難版驗證

使用者完成困難版，回報雙手反應無明顯問題。兩板各自開機標籤為正確 L／R，
左手已先備份完整 1 MiB Flash 再燒錄、下載驗證成功；右手沿用先前實測 BLE 韌體。

本機 `logs/dual_game/20261219-140454.csv` 為該場逐擊紀錄：

- 困難版共 105 顆音符；遊戲收到 124 筆揮擊，右 68／左 56，含未匹配音符的額外動作。
- 各手的 event ID 皆唯一且連續；不能因此推論所有實際動作都有被正確辨識。
- 以該版本核心重播：85 良、17 可、3 不可，853,809 分、最長連擊 55。
  這是日誌重播結果，不把未匹配事件算成額外不可。
- 該次接收器觀察窗口兩手皆只連線一次，無斷線、心跳延遲、心跳逾時或格式錯誤紀錄。
  兩手板端 queue_dropped／send_failures 最大值皆為 0。
- 遊玩時通知接收→音效/鼓面回饋函式呼叫：左 56 筆，中位 5.35 ms、P95 9.45 ms；
  右 68 筆，中位 5.67 ms、P95 10.40 ms。
- 這是電腦軟體階段耗時，不包含動作辨識、無線傳輸或聲卡／喇叭實際出聲。
  同步 RTT、仿射模型的相對傳輸差也不能當作精確單程延遲。

BLE 協定／單雙手接收、獨立對時／斷線／去重／設定隔離、來源快照及遊戲計分路徑，
連同固定上游 core、game、dual regression suites，**共 85 項測試通過**。
另逐檔確認原本穩定 host 的 65 個 tracked 檔案仍與本機 main 一致。
極限版已解析／載入，尚未宣稱完成實機通關或長測。
原始遊玩日誌、私人校正及韌體備份均不提交 Git。

分析工具：

```powershell
.\.venv\Scripts\python.exe host/analyze_game.py logs/dual_game/<時間>-performance.csv
```

輸出按 `ble-left`／`ble-right` 分開統計。逐擊 CSV 的 `hand`、`device_id`、`generation`、
`sample_epoch` 可追查漏判、分類及重連；新啟動的遊戲也會額外保存譜面開始／結算 metadata。

完整回歸測試（使用 dummy audio/video，不需連板）：

```powershell
.\.venv\Scripts\python.exe host/run_tests.py --upstream
```

## 還原 Wi-Fi 韌體

穩定 Wi-Fi 程式與入口一直保留；目前兩塊板都跑 BLE，改回 Wi-Fi 前先還原板子：

```powershell
.\board.ps1 -Action Restore -Hand right -Serial 066CFF495277504867202954
.\board.ps1 -Action Restore -Hand left -Serial 066EFF515482494867171647
```

各自使用 `build/<hand>/before-ble.bin`，並核對 `before-ble.json` 的序號／SHA256。
左手備份 SHA256：`B0BD27CE99D815C64CB081E6CD6258F2F7C587186ABA3E689D1858E4B0670981`。
右手備份詳見 README。尚未實際執行 Restore；不要把備份上傳公開 repo。
還原後照原本 `SwingDetection/host/start_game.cmd` 開 Wi-Fi 雙手遊戲。
