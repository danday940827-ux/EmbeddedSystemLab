# C 測試用途

展示／開發版輸出政策、實際 main.c 佇列／命令／心跳及核心回歸：執行 `python SwingDetection/tests/verify_demo_profile.py`（需 gcc）。測試於暫存目錄編譯，不需板子或私人資料。範圍與限制見 [展示版指南](../docs/current/DEMO_FIRMWARE.md)。

此目錄保留測試原始碼與 `mocks/`；不搬動，避免破壞相對 include 與重播工具路徑。

| 檔案 | 分類 |
| --- | --- |
| `test_peak_detector.c` | 現行 Peak V1 核心與 CSV 重播 |
| `test_imu_peak_stream.c` | 現行峰值／FIFO 串流整合 |
| `test_mode_control.c` | 共用傳輸模式與指令 |
| `test_gesture_detector.c` | 舊方向／視窗偵測與相容回歸；可配不同編譯旗標比較 |
| `test_imu_stream.c` | 舊偵測串流與 FIFO 路徑回歸 |
| `test_swing.c` | 早期 SWING 偵測回歸 |
| `mocks/` | 主機端 C 測試的硬體替身 |

`*.exe`、`*.o` 是本機產物，不能依其存在就宣稱原始碼已重新驗證。Python 的 `test_*.py` 留在 [host/](../host/README.md)，完整歷史資料重播還需本機錄製與對應 C 執行檔。

## v1.2 驗證

`test_hand_polarity.c` 分別以預設與 `-DBOARD_HAND_LEFT` 編譯，檢查DON不變、KA極性與原始資料未修改。
在專案父目錄執行 `python SwingDetection/tests/build_wifi_io_timeout_test.py`，再 `gcc -std=c11 -Wall -Wextra -Werror tmp/test_wifi_io_timeout.c -o tmp/test_wifi_io_timeout.exe` 並執行；此工具抽取實際SPI收發函式，以mock測完成失敗與整次接收期限，不等於完整無線硬體測試。
完整發布結果見 [v1.2發布驗證](../docs/current/V1_2_VALIDATION.md)。
