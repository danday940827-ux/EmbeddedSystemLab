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

- [SwingDetection — 空中 DON／KA 手勢辨識](final_project/SwingDetection/README.md)：六軸 FIFO、加速度 OR 角速度分類、下揮／左揮方向限制、±8 g 大動作偵測、GUI 校正保存與模式切換；V4 已上板確認大動作辨識，連打調校待實作。另見 [更新紀錄](final_project/SwingDetection/CHANGELOG.md)。
