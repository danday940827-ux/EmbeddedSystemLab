# v1.2 發布驗證

日期：2026-12-16。此文件記錄 `final-project-v1.2.0` 發布驗證。基準提交為 v1.1 `42a5ae0`。

## 自動驗證

| 檢查 | 結果 |
| --- | --- |
| Python 全套 unittest discover | 154項通過，包含雙TCP、手別去重、斷線與續租、校正保存、時鐘、GUI/遊戲、診斷與37.5%音量回歸 |
| C 執行檢查 | 10組通過：SWING、模式、舊偵測、Peak V1、右手極性、舊FIFO、Peak FIFO、取樣時鐘、左手極性、實際SPI函式故障注入 |
| 左手 Debug_Left ARM 強制重建 | 通過；text 50004、data 176、bss 98104 bytes |
| 右手 Debug_Right ARM 強制重建 | 通過；text 49860、data 176、bss 98104 bytes |
| 原偵測參數對照 | detector_config.h、gesture_detector.h與v1.1一致；peak_detector.h只新增BOARD_HAND_LEFT下GZ證據反轉 |

Python：在專案父目錄執行 `SwingDetection/host/.venv/Scripts/python.exe -m unittest discover -s SwingDetection/host -p "test_*.py"`；套件安裝見requirements。C測試使用gcc -std=c11 -Wall -Wextra -Werror；舊FIFO另加 -DSWING_USE_PEAK_V1=0，FIFO/時鐘連結swing_stream.c；左右極性另加/不加BOARD_HAND_LEFT。SPI故障注入產生與編譯方式見 [C測試指南](../../tests/README.md)。ARM由各自CubeIDE建置設定產生makefile後強制重建。
本機測試輸出與建置產物不提交；數字代表此候選的檢查，不保證其他環境自動通過。韌體包含私人連線設定進行本機建置，公開checkout需先建立自己的設定。

## 實機證據與界線

兩板已完成熱點連線、診斷封包接收及寫入驗證；本輪文件/音量整理未再燒錄，偵測及網路功能維持先前已試玩的版本。Demo 40全良、忍者冒險46全良與網路觀察整理於 [v1.2成果](V1_2_RELEASE.md)。37.5%為其後的背景音樂增益修改，已驗證與Demo音量重設，不追溯宣稱實測場次用了此增益。
手機熱點位置改善不等於網路根因已全部定位；較長時間、不同熱點、不同握法與DEBUG錄製穩定度仍未完整覆蓋。

## 最終差異檢查

公開候選只同步程式、測試、設定範例、文件與選定成果截圖；憑證、*_local.h、方向/遊戲校正、recordings、taiko_logs、虛擬環境、CubeIDE本機設定及建置產物維持忽略。
最終檔案清單共40項（21個既有檔修改、19個新增）；Git空白檢查、所有變更Markdown的本機連結、實際SSID/密碼值與板子身分掃描均通過，未發現私人設定或生成產物混入。四個CubeIDE設定Debug/Release/Debug_Left/Debug_Right結構確認正常。發布目錄與開發目錄分開，既有v1.0/v1.1提交與標籤保留。
