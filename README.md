> Final Project v1.3：正式採用 BLE 雙手，保留獨立 Wi-Fi 備用入口。[安裝、操作與限制](final_project/SwingDetection/docs/current/V1_3_RELEASE.md)。
  書面報告在final_project資料夾內

# EmbeddedSystemLab
homeworks
板板：B-L475E-IOT01A1。環境：Windows 11、STM32CubeIDE 2.2.0。

## Labs

- [Lab 1 — CMSIS-RTOS2 LED control](Lab1_led/README.md)：basic + option A 

- [Lab 2 — Wi-Fi 感測器與 Significant Motion](lab2/README.md)：三軸加速度、TCP 即時曲線與硬體中斷事件。

- [Lab 3 — BLE Central（Raspberry Pi + Python）](lab3/README.md)：Pi 以 bluepy 連線 Android GATT server，將 CCCD 設為 0x0002 並接收 indication。

- [Lab 4 — BLE GATT Server（STM32）與 Client（Raspberry Pi）](lab4/README.md)：STM32 以 FreeRTOS 提供加速度 GATT service，Pi 寫入取樣頻率並接收 notification；含 significant motion 選作。

- [Lab 5 — PWM and Logic Analyzer](lab5/README.md)：目前為基本題；LED PWM 調光 10/45/95%，已保存舊版 75% LA 量測，最新版三組波形待補；Input Capture 尚未實作。

- [Lab 6 — Timer 觸發 ADC 讀取內部溫度感測器](lab6/README.md)：TIM1 TRGO 觸發 ADC1 取樣溫度感測器；第 1 題每筆中斷通知 RTOS task，第 2 題 DMA circular 雙緩衝（助教框架）。

## Final Project

**[期末專題書面報告：空中太鼓 DON／KA](final_project/report.md)**：動機、最終實作架構、板端辨識演算法、BLE 通訊與時間對齊、延遲分析、技術驗證及參考資料。

**另一台 Windows 電腦展示：[直接下載離線安裝包](https://github.com/danday940827-ux/EmbeddedSystemLab/raw/refs/heads/main/TaikoDemo-v1.3-Windows-x64.zip)**，
解壓後執行 `INSTALL.cmd`，不需另裝 Python；詳見根目錄 [TaikoDemo-INSTALL.md](TaikoDemo-INSTALL.md)。
板子沿用目前 BLE 韌體，Wi-Fi 備用入口保留。

展示版更新（2026-12-17）：已提供 Demo_Left／Demo_Right 韌體建置與新版標籤接收器，原開發版和遊戲核心保留；展示筆電請依 [設定與啟動指南](final_project/SwingDetection/docs/current/LAPTOP_HANDOFF.md) 更新 repo、確認 IP／防火牆與校正。

- [SwingDetection — 空中 DON／KA 手勢辨識](final_project/README.md)：**v1.3 BLE 雙手正式採用**（[安裝、燒錄、啟動與切回 Wi-Fi](final_project/SwingDetection/README.md)）；以下為 v1.2 歷史基準，右手沿用單手偵測、左手GZ反轉，各自同步與校正，加入心跳恢復與診斷。雙手Demo40全良、忍者冒險46全良；詳見 [v1.2成果與限制](final_project/SwingDetection/docs/current/V1_2_RELEASE.md)、[發布驗證](final_project/SwingDetection/docs/current/V1_2_VALIDATION.md)。保留[v1.1](final_project/SwingDetection/docs/current/V1_1_RELEASE.md)與[v1.0](final_project/SwingDetection/docs/current/V1_0_RELEASE.md)。
