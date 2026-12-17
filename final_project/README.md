# Final Project v1.2：空中太鼓 DON／KA

**2026-12-17 展示韌體 1.2-demo.1：** 新增 Demo_Left／Demo_Right、保留原開發版，共用接收器支援 DEV／DEMO 標籤；遊戲核心不變。兩板已完成燒錄、事件與同步檢查。展示筆電先看 [更新、網路設定與啟動步驟](SwingDetection/docs/current/LAPTOP_HANDOFF.md)，版別與驗證見 [展示韌體指南](SwingDetection/docs/current/DEMO_FIRMWARE.md)。尚未完成現場長測。

**最新更新：2026-12-16 v1.2 雙手操作與手機熱點展示基準。** 左右手獨立同步、校正與連線恢復，右手沿用單手偵測、左手GZ反轉；雙手Demo40全良、忍者冒險46全良。保留開發工具及RECEIVE預設。成果與限制見 [v1.2紀錄](SwingDetection/docs/current/V1_2_RELEASE.md)，建置見 [熱點／左右手設定](SwingDetection/docs/current/HOTSPOT_TRIAL.md)。

## v1.1及單手歷史基準


**最新更新：2026-12-15 v1.1 時間同步與延遲補判。** 保留開發版及 RECEIVE 預設，新增可選 BOARD_CLOCK 取樣時鐘映射；已完成新版 Demo 40 全良與晚到事件補判，尚未消除傳輸延遲。見 [v1.1 成果、限制與展示版規劃](SwingDetection/docs/current/V1_1_RELEASE.md)。

**v1.0 第一階段完成版：2026-12-13，104 Hz / TAIKO_PEAK_V1 / 正反峰比 1.0 / RECEIVE。** 使用者實測兩首譜面全良，見 [完成紀錄與截圖](SwingDetection/docs/current/V1_0_RELEASE.md)。B-L475E-IOT01A1 在板端辨識揮擊，經 Wi-Fi／TCP 傳給 Python GUI 或太鼓遊戲；已知仍有弱擊漏判、跨軸搶先與一般搬動誤觸。

| 需求 | 入口 |
| --- | --- |
| 使用、安裝與燒錄最新版 | [SwingDetection README](SwingDetection/README.md) |
| 分清現行、相容與舊版檔案 | [完整檔案／版本對照](SwingDetection/PROJECT_LAYOUT.md) |
| Peak V1 錄製、遊戲與換電腦 | [現行指南](SwingDetection/docs/current/README.md) |
| 回顧舊版與切回參考 | [歷史文件](SwingDetection/docs/archive/README.md) |
| 研究依據與候選方案 | [研究筆記](SwingDetection/docs/research/README.md) |
| 查版本演進 | [更新紀錄](SwingDetection/CHANGELOG.md) |

程式與完整 firmware 結構保留於 `SwingDetection/`；原始 Lab 保留在 repo 其他目錄。Wi-Fi 憑證、原始錄製、Python 環境與建置產物不隨 repo 發布。歷史測試數字只適用其記錄版本，最新結果與限制以 SwingDetection README 為準。
