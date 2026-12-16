# 傳輸與重連診斷（v1.2）

## 連線設定

遊戲以EVENT_ONLY接收，每1秒送STATUS與SAMPLE_CLOCK；完整COUNTS/NET_DIAG/DIRECTION/DIAG每2秒。電腦3秒沒有有效STATUS提示延遲但保留連線，5秒則關閉並繼續監聽；收到心跳清除延遲提示。每次STATUS回覆既有GET_MODE唯讀命令，板端6秒未收到有效命令則重設Wi-Fi、等待3秒並重連。IMU、一般事件或無效資料不延長STATUS期限。
更新韌體後需使用新版host；遊戲、GUI與文字接收器均支援續租。只重設Wi-Fi不重啟MCU，事件佇列及host去重保留，但加入網路期間仍可能FIFO中斷。

## 日誌與分析

遊戲每次啟動產生 taiko_logs/*-performance.csv；原本逐擊CSV尾端追加 processed_host_ms / host_queue_ms。退出遊戲後，在host執行 `.venv\Scripts\python.exe analyze_performance.py`，可另指定檔案路徑；預設只分析最新檔，若最新檔是測試失敗紀錄應自行指定。私人日誌不提交。

| 訊息 | 欄位／意義 |
| --- | --- |
| EVENT_TIMING | epoch、event_id、queued_tick_ms、send_tick_ms、board_queue_ms、queue_depth、attempt、peak_to_decision_sample_ms |
| NET_DIAG | tick_ms、send_calls、send_failures、last_send_ms、max_send_ms、max_poll_ms、event_queue_depth、event_queue_high_water |
| RECOVERY | attempt、stage、start_tick_ms、duration_ms、ok、records_dropped；stage 1重設、2初始化、3加入基地台、4TCP連線、5重試等待 |
| hit_dispatch | 裝置、事件ID、epoch、接收及映射峰值時間；host_queue_ms為收到後到遊戲處理／記錄的等待 |
| frame_summary / slow_frame | 每秒最長幀間隔；至少50ms逐筆記錄 |
| slow_host_stage | board_poll、scene_and_draw、display_flip中至少20ms的停頓 |

RECOVERY線上格式為 `RECOVERY,1,attempt,stage,start_tick_ms,duration_ms,ok,records_dropped`。ok=0/1；每階段開始先印串口RECOVERY BEGIN，未返回時可由最後BEGIN定位。離線完成紀錄先存RAM最多32筆，每個心跳最多補送4筆；溢位丟最舊並計數。SendLine成功才移除，但未做逐筆應用層ACK，MCU重啟也會失去未送紀錄。AP加入耗時包含取得網路設定；wifi_init亦可能含硬體重設，勿重複解讀為互斥活動。

## 判讀與測量界線

board_queue_ms高表示事件在板端等候；max_send_ms/max_poll_ms高表示Wi-Fi模組資料呼叫阻塞；host_queue_ms高表示電腦收到後等待；slow_frame與slow_host_stage用於區分畫面卡頓。
HAL時間只在同一板內比較；排隊時間使用uint32相減。queued_tick記於事件入佇列，不含前面的FIFO讀取與串口輸出；peak_to_decision_sample_ms僅是名義取樣時間上的峰後確認。
電腦以HAL→host映射估計send_tick，再存 receive_minus_estimated_send_ms；此值包含時鐘誤差、格式化、模組、TCP、網路與接收處理，不是精確單程網路延遲，映射未就緒留空。NET_DIAG最大值及失敗次數自MCU開機累計，不能直接視為當場新增，也不一定能定位到某次最慢呼叫。

## 底層修正與限制

原WIFI_SendData的200ms只設定S2 socket期限；AT/SPI另用Obj->Timeout，原預設0xFFFF毫秒，SPI完成wait有忽略錯誤、接收每字重新等待而無總期限的風險。
v1.2在socket資料收發期間暫用250ms單次AT/SPI I/O等待，完成後還原；SPI接收共用期限，失敗Abort並清理NSS/鎖。多個AT階段相加可超過250ms，初始化/AP加入/TCP建立亦未加新的總期限。故心跳5秒逾時不代表5秒內能恢復。
事件診斷與EVENT_SYNC合批，NET_DIAG與COUNTS合批，RECOVERY併心跳；每秒心跳本身增加輕量傳送，詳細診斷未加倍。計時、封包位元組與稀疏CSV I/O仍有成本。

成果與軟體驗證見 [v1.2](V1_2_RELEASE.md) 與 [發布驗證](V1_2_VALIDATION.md)；保留偵測參數，不將目前結果當成所有網路環境穩定的保證。
