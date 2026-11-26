# Final Project

- [SwingDetection — 空中 DON／KA 手勢辨識](SwingDetection/README.md)：B-L475E-IOT01A1 以六軸 FIFO 取樣，在板端辨識右手空中 DON／KA，透過 Wi-Fi/TCP 傳送事件，由 Python GUI 分類計數。

本次加入調校／事件模式切換、六軸曲線、帶標籤的資料錄製與分析，以及板端 DON／KA 狀態機。90 筆 C／Python 重播結果一致，韌體編譯與 28 項 Python 測試通過；新分類韌體尚未實機驗證。前版 SWING 與使用者六軸資料收集已完成基本實機確認。

- [燒錄與咚／咖實測指南](SwingDetection/DON_KA_GUIDE.md)
- [資料收集指南](SwingDetection/COLLECTION_GUIDE.md)

原始 Lab 保留。Wi-Fi 憑證、錄製資料、Python 環境及編譯產物不隨本次更新上傳。
