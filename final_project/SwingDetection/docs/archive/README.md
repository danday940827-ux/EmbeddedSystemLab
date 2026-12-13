# 歷史文件：非目前 Peak V1 操作流程

這裡保留原始操作與測試脈絡；不代表目前還需要舊方向校正、52 Hz 設定或固定 200 ms 分析窗。最新版請從 [專案 README](../../README.md) 和 [現行指南](../current/README.md) 開始。

| 文件 | 歷史用途 |
| --- | --- |
| [README_HISTORY.md](README_HISTORY.md) | 舊版 52 Hz、視窗／OR／方向偵測總覽 |
| [DON_KA_GUIDE.md](DON_KA_GUIDE.md) | 早期 DON／KA 燒錄與實測 |
| [COLLECTION_GUIDE.md](COLLECTION_GUIDE.md) | 早期錄製與標籤操作 |
| [DIAGNOSTIC_RECORDING_GUIDE.md](DIAGNOSTIC_RECORDING_GUIDE.md) | 舊候選視窗診斷與實驗分組；分組可參考，峰值欄位以現行指南為準 |
| [DIRECTION_GUIDE.md](DIRECTION_GUIDE.md) | 舊方向 gate 與校正 |
| [RANGE_CALIBRATION_GUIDE.md](RANGE_CALIBRATION_GUIDE.md) | V4 ±8 g／方向校正升級 |
| [MODE_GUIDE.md](MODE_GUIDE.md) | 舊偵測開關與冷卻實驗；傳輸模式現仍存在，但現行偵測參數不同 |
| [SwingDetection-motion-test.md](SwingDetection-motion-test.md) | 早期實機測試與串流問題記錄 |

要切回舊偵測器，依 [現行 Peak V1 指南](../current/PEAK_V1_TRIAL_GUIDE.md) 修改 `SWING_USE_PEAK_V1` 並重新建置燒錄。歷史文件內的路徑／命令若未另註，仍以專案根目錄或 `host/` 為操作基準，不是在本 archive 目錄執行。
