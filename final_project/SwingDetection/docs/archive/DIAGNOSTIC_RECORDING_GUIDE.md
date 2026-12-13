> 歷史文件：本文保留當時版本；最新版操作請見 [現行 README](../../README.md)。文內門檻、校正與延遲不可直接套用 Peak V1。

# 104 Hz 揮擊與連擊診斷錄製

本次僅增加錄製與遙測，維持 104 Hz、200 ms 候選視窗、recovery 關閉與原有門檻。連線目標仍為 10.63.132.1:8002。

## 開始之前

1. 在 CubeIDE 重新燒錄最新 SwingDetection，執行程式。這次韌體新增 TRACE 封包，舊韌體無法提供候選診斷。
2. 關閉舊 GUI，執行 host/start_gui.cmd，按開始接收。
3. 選調校模式並套用，等資料穩定。確認 104 Hz，完成或還原方向校正。
4. 開啟「資料收集 DON／KA」，確認「候選診斷：已支援」。若未支援，重新檢查燒錄及連線。
5. 固定右手握法，填板面及 USB 朝向；用途先選 train。

## 第一輪：回手與連擊

| 組別 | 自動標籤 | 預期序列 | 操作 | 筆數 |
|---|---|---|---|---:|
| A 慢回手 | DON | DON | 向下揮一次，慢慢回位 | 10 |
| B 快回手 | DON | DON | 向下揮一次，自然快速回位 | 10 |
| C 同類雙擊 | OTHER | DON DON | 兩次下揮，中間保留自然回手 | 慢／中／快各 5 |
| D 異類雙擊 | OTHER | DON KA | 先下揮，再做已校正的 KA 方向 | 慢／中／快各 5 |
| E 一般搬動 | OTHER | 無擊打 | 調整握姿或搬動，不刻意擊打 | 10 |
| 靜止 | IDLE | 無擊打 | 全程靜止 | 3 |

選實驗組別會自動帶入標籤與序列。雙擊必須保留 OTHER 標籤；另存的 expected_sequence 才是預期兩擊，不把雙擊混入單擊分類訓練。也能改成 KA KA 或 KA DON。

備註填慢／中／快、回手方式或偏離預期的情況。速度先以自然可重複的方式區分；這不是精確間隔標註，不要將備註直接當成真實毫秒值。

每筆按「錄一筆」或 Space：倒數 3 秒，錄製開始後先靜止，看到提示時做完整預期序列，再回位。兩擊都放在動作提示期間完成；慢速也需在此範圍內完成。若動作來不及完成、實際次數不符或握法改變，排除後重錄。刻意的快速回手是有效資料，不要因 GUI 多算一擊就排除。

先各錄 2 筆 A、B、C、D，檢查無品質警示且診斷可用，再補足數量。每筆三秒約 313 組原始樣本。日後另開 GUI 建立新 session 並選 test，收集獨立驗證資料。

## 儲存與分析

每筆 CSV 保存六軸資料；同名 JSON 新增：

- experiment、expected_sequence、expected_hit_count、notes。
- trace_config、direction_signs。
- candidate_traces：候選開始、完成、飽和取消／取樣中斷取消，附板端時間、兩分類器結果、方向符號與啟動來源。

候選診斷與對應 IMU 同批傳送，錄製按板端樣本時間歸屬，不依網路到達時間猜測。候選可能跨過錄製邊界，故保留前後靜止。未記錄逐擊真實時間，不能單靠序列比較測出精確擊打時間誤差。

按「產生分析摘要與範例圖」，在同 session 的 analysis/ 查看：

- diagnostic_summary.json：每筆預期／實際接受序列，是否完全一致，以及候選開始與完成數。
- candidate_traces.csv：逐候選診斷。accepted=通過；direction_rejected=方向拒絕；classifier_conflict=兩分類器衝突；insufficient_classification_evidence=兩分類器皆未通過；sensor_clipping/sample_gap=取消。
- summary.json、features.csv、examples.png：原有品質與六軸特徵分析。examples.png 依標籤取第一個範例，不代表每個實驗組的所有波形。

UNKNOWN 不是一次漏擊；需結合預期序列與原始波形判斷。資料丟失、斷線、飽和等品質警示也不能直接當偵測失敗。錄完告訴我即可，我會讀取本機最新 session，按組別比較漏擊、額外事件與分類錯誤，再決定下一個單項調整。

檔案位於 host/recordings/<session>/，不會自動上傳。舊資料仍可分析，但診斷標記為不可用，不會把沒有 TRACE 誤認成零次擊打。
