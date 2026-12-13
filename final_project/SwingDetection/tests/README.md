# C 測試用途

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
