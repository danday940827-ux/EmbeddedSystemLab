[期末專題書面報告](report.md)：動機、實作架構、辨識演算法、時間對齊、測試成果與參考資料。

# Final Project v1.3：BLE 雙手空中太鼓

BLE 雙手為正式版採用方式；Wi-Fi 保留獨立備用入口。請依 [v1.3 安裝、左右燒錄、啟動及 Wi-Fi 回退](SwingDetection/README.md) 操作。BLE 正式實作位於 `SwingDetection/ble/`。以下有日期段落是歷史紀錄。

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
| 查閱來源與補登規範 | [參考資料](#參考資料) |
| 查版本演進 | [更新紀錄](SwingDetection/CHANGELOG.md) |

程式與完整 firmware 結構保留於 `SwingDetection/`；原始 Lab 保留在 repo 其他目錄。Wi-Fi 憑證、原始錄製、Python 環境與建置產物不隨 repo 發布。歷史測試數字只適用其記錄版本，最新結果與限制以 SwingDetection README 為準。

## 參考資料

### 空中擊打辨識與時序

下列資料用於比較偵測方法。各來源的感測器、單位與取樣方式不同，本專案沒有直接套用其門檻值。查閱日期為 2026-12-12，詳細比較見[空中擊打研究筆記](SwingDetection/docs/research/air_drumming_research.md)。

| 來源與參考位置 | 本專案參考的部分 |
| --- | --- |
| [Space Drums 2.0｜stick_firmware.ino](https://github.com/Arpanmondalz/Space-Drums-2.0/blob/main/firmware/stick_firmware.ino) | 比較待機、揮動與恢復三個狀態，研究如何追蹤角速度峰值、在減速後確認擊打，並避免回位時重複觸發。 |
| [Drumless｜第 5 章，第 25–28 頁](https://yannidd.github.io/posts/2019-10-10-drumless/img/dissertation.pdf#page=25) | 參考局部峰值、峰形與最短事件間隔，分析如何區分單次揮擊中的多個小峰與真正的連打。原研究筆記僅查閱這幾頁的索引內容。 |
| [Luke Dahl｜NIME 2014](https://nime.org/proceedings/2014/nime2014_514.pdf) | 比較加速度峰值、動作反轉與發聲的時間差，據此分開評估 DON／KA 分類和擊打時機。 |
| [Nevile、Driessen、Schloss｜Radio Drum，ICMC 2006](https://www.mistic.ece.uvic.ca/publications/2006_icmc_radiodrum.pdf) | 參考高低門檻遲滯，以及訊號從極值回落一定幅度後才確認轉折的方法，評估如何減少雜訊誤觸。 |

### 硬體、通訊與電腦端工具

| 來源 | 專案用途 |
| --- | --- |
| STMicroelectronics [B-L475E-IOT01 板級支援套件](SwingDetection/firmware/Drivers/BSP/B-L475E-IOT01/) 與 [LSM6DSL 驅動](SwingDetection/firmware/Drivers/BSP/Components/lsm6dsl/) | 開發板周邊與感測器介面，供韌體取得加速度及角速度資料。 |
| STMicroelectronics [WiFi_Client_Server 範例說明](SwingDetection/firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server/readme.txt) 與 [ES-WIFI 介面](SwingDetection/firmware/Projects/B-L475E-IOT01A/Applications/WiFi/Common/Inc/es_wifi.h) | 參考板端加入 Wi-Fi、建立 TCP 連線及收發資料的流程。左右手連線設定見[展示筆電指南](SwingDetection/docs/current/LAPTOP_HANDOFF.md)。 |
| [Python 3.11 socket](https://docs.python.org/3.11/library/socket.html)、[pygame-ce](https://pyga.me/docs/) 與 [Matplotlib](https://matplotlib.org/stable/) | Python socket 接收板端事件，pygame-ce 處理遊戲畫面、輸入及音訊，Matplotlib 繪製感測資料。套件版本見 [requirements.txt](SwingDetection/host/requirements.txt)。 |

### 遊戲計分

| 來源與參考位置 | 專案用途 |
| --- | --- |
| Pigeon Games，Phigros；[萌娘百科 Phigros 條目](https://zh.moegirl.org.cn/en/Phigros)「Score and Accuracy」，查閱日期 2026-12-30 | 參考判定 900,000 分與最大連擊 100,000 分的比例，用於 [taiko_core.py](SwingDetection/host/taiko_core.py) 的計分。判定範圍與「可」得 50% 為本專案自訂，未使用其程式或素材。 |

### 音樂與音效

「忍者冒險」使用 Pixel-boy 為 Superpowers 製作的 [theme-2.ogg](https://github.com/sparklinlabs/superpowers-asset-packs)，依 CC0 1.0 授權原樣收錄為 `ninja-adventure-2.ogg`。原始路徑、版本與授權連結見[音樂來源紀錄](SwingDetection/host/songs/CREDITS.md)。DON／KA 打擊音效由專案的 [taiko_sound.py](SwingDetection/host/taiko_sound.py) 合成。

### 後續資料登錄規範

**日後新增或改用外部資料、程式、工具或素材時，請在同一次提交中更新本章。** 每筆資料請列出作者或組織、名稱、原始連結、查閱日期或版本，並指出參考的章節、頁碼、函式或素材檔名。說明它用在哪個專案功能，以及實際採用、修改或僅供比較的部分。若收錄外部程式或素材，請一併記錄授權、署名與修改情形。

若另有研究筆記或授權文件，請從本章連到該文件，並在本章保留用途摘要。
