# HW-Lab7 CMSIS-DSP Programming

- 開發板：B-L475E-IOT01A（STM32L475VG，Cortex-M4F，80 MHz）
- 感測器：LSM6DSL 3 軸加速度計（±2 g，TIM6 觸發 100 Hz 取樣）
- 濾波器：FIR 低通，29 taps，fc = 5 Hz，Hamming 窗（= MATLAB `fir1(28, 5/50)`），以 CMSIS-DSP `arm_fir_f32` 運算，block size = 10

## 資料夾結構
```
lab7/
├── lab7-dsp/                 STM32CubeIDE 專案（板子程式）
│   ├── lab7-dsp.ioc          CubeMX 設定（USART1 115200, I2C2, 80 MHz）
│   ├── Core/Src/main.c       主程式：Part A → Part B-1 → Part B-2
│   ├── Core/Src/lsm6dsl_simple.c   LSM6DSL 驅動（I2C2, 位址 0xD4）
│   ├── Core/Src/sensor_sampler.c   TIM6 100 Hz 中斷取樣 + ring buffer
│   ├── Core/Src/sensor_fir_data.c  5 Hz 低通係數 + 已知訊號測試資料（由 design_sensor_fir.py 產生）
│   ├── Core/Src/arm_fir_data.c     CMSIS 官方範例資料（1 kHz + 15 kHz）
│   ├── Core/Src/math_helper.c/.h   官方範例附的 arm_snr_f32()
│   └── Drivers/CMSIS/DSP/    CMSIS-DSP 標頭檔與 libarm_cortexM4lf_math.a（已內含，不需另外安裝）
└── pc_tools/                 PC 端 Python 工具與實測結果
    ├── design_sensor_fir.py  設計濾波器、產生 sensor_fir_data.c
    ├── serial_logger.py      接收 UART 輸出存成 log
    ├── plot_results.py       由 log 畫出結果圖
    ├── wifi_receiver.py      （加分題用）WiFi TCP 接收與即時畫圖
    ├── lab7_log.txt          實測輸出
    └── fig_*.png             實測結果圖
```

## 重現步驟

### 環境
- STM32CubeIDE（測試版本 2.2.0）
- Python 3 + `pip install numpy scipy matplotlib pyserial`

### 1. 編譯與燒錄
1. STM32CubeIDE → File → Import → General → Existing Projects into Workspace → 選 `lab7-dsp` → Finish
2. 🔨 Build（應為 0 errors；CMSIS-DSP 的 include / library 路徑已用相對路徑設定在專案內）
3. 板子以 ST-LINK USB 接上電腦 → Run → Run As → STM32 C/C++ Application

### 2. 收資料與畫圖
```bash
cd pc_tools
python serial_logger.py COM5 -t 30     # COM 編號見裝置管理員；開始後按板子 RESET，再搖晃板子
python plot_results.py lab7_log.txt    # 產生 fig_*.png
```
（serial port 同時只能被一個程式開啟，請先關閉 CubeIDE Serial Console / Tera Term）

### 3.（選用）重新設計濾波器
```bash
python design_sensor_fir.py ../lab7-dsp/Core/Src   # 重新產生 sensor_fir_data.c 後再 Build
```

## 程式流程（main.c）
1. **Part A**：CMSIS 官方 `arm_fir_example`，1 kHz + 15 kHz（fs = 48 kHz）經 6 kHz 低通，與 MATLAB 參考輸出比較 SNR
2. **Part B-1**：處理真實資料前，先以已知訊號 sin(1 Hz) + 0.5 sin(20 Hz)（fs = 100 Hz）測試 5 Hz 低通，與 Python (scipy) 參考輸出比較 SNR
3. **Part B-2**：TIM6 每 10 ms 讀加速度計 → 每 10 筆對 X/Y/Z 各呼叫 `arm_fir_f32` → UART 輸出 `S,index,ax,ay,az,fx,fy,fz`（mg）

## 實測結果
| 項目 | 結果 |
|---|---|
| Part A SNR | 142.59 dB（門檻 140 dB）→ PASS |
| Part A 執行時間 | 320 點 41,656 cycles = 520.7 µs @ 80 MHz |
| Part B-1 SNR | 141.61 dB（門檻 100 dB）→ PASS |
| 濾波器衰減 | 1 Hz −0.19 dB、5 Hz −5.7 dB、10 Hz −35 dB、20 Hz −58 dB |
| 群延遲 | 14 samples = 140 ms |
| Part B-2 | 100 Hz、約 25 秒、無遺失樣本；10 Hz 以上雜訊衰減約 50 dB |
