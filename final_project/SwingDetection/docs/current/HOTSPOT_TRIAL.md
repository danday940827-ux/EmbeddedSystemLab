# 手機熱點測試與展示

電腦與兩塊板子連到同一個2.4GHz、WPA2相容的手機熱點，確認熱點允許客戶端彼此通訊。手機靠近兩板、固定位置且避免遮蔽；展示穩定性以實際擺位測試為準。

## 建置設定

1. 在應用程式 Inc 將 wifi_config.example.h 複製為 wifi_config_local.h，填手機熱點 SSID/PASSWORD。密碼只留本機。
2. 電腦連熱點後用 ipconfig 確認 Wi-Fi IPv4，不要填手機閘道 IP。
3. 分別將 board_profile_left_local.example.h、board_profile_right_local.example.h 複製成對應的 *_local.h，兩者 BOARD_REMOTE_IP 都填電腦的同一個熱點 IPv4。
4. 左手 Debug_Left、右手 Debug_Right 各自建置，輸出至同名資料夾的 SwingDetection.elf。依ST-LINK序號指定板子，勿依枚舉順序選板。
5. 右手8002、左手8003保留；遊戲監聽0.0.0.0，Windows防火牆需允許Python在熱點網路接收。

每次熱點重開或電腦重連後，確認IPv4有沒有改變；若改變需更新本機設定並重建燒錄。範例IP不是通用預設。切回家用路由器也需更新SSID、密碼與目的IP。

## 試玩

關閉GUI後開 start_game.cmd，再重置兩板。確認兩手事件模式、對時就緒，按C及L/R分別校正，選BOARD_CLOCK試玩Demo。原校正先保留；需時再調，不更動偵測參數。
每次重開遊戲建立獨立performance日誌，連續測幾場，觀察心跳延遲、逾時、重連和最大傳輸差值。手機位置固定，不把單次全良等同長時間穩定。

本版已完成手機熱點兩板互通、Demo40全良及忍者冒險46全良；測試結果與限制見 [v1.2](V1_2_RELEASE.md)。具體私人SSID、IP、密碼及校正值不作公開設定。
