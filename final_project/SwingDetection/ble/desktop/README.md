# Windows x64 離線展示包建置

目標電腦操作見 [WINDOWS_INSTALLER.md](../WINDOWS_INSTALLER.md)。
本目錄是打包與驗證工具，不修改遊戲核心、感測器、傳輸或韌體。

- `build_windows.py`：重用公開匯出白名單；從 Python 官方下載固定版本的 x64 嵌入式環境，
  核對 SHA256，再於該環境安裝 `requirements.lock` 的固定套件。只在建置時使用 pip，
  成品不含系統 Python 路徑、開發 venv、編譯器或 pip bootstrap。
- `templates/`：離線安裝、啟動、PC 檢查與操作說明。安裝預設使用 LocalAppData，
  不覆寫不同版本資料夾；複製時只採用 manifest 清單。
- `templates/launch.py`：呼叫原遊戲，缺少原有 CJK 字型時載入內附 Noto 字型，不安裝系統字型。
- `verify_windows.py`／`verify_shortcuts.ps1`：對真正的 ZIP 做工作區安裝與捷徑驗證；
  遊戲畫面使用替身傳輸，避免占用實際板子。
- `verify_paths.ps1`：載入真正的路徑檢查函式，模擬雲端 ReparsePoint metadata，並以工作區內實際 junction
  驗證上層路徑可用、包內重導向與 manifest 越界被拒絕；不宣稱取代真正 OneDrive 裝置測試。
- 安裝恢復測試將子程序的 LocalAppData 指向工作區，預建未完成安裝，驗證另選新資料夾且保留舊資料；
  使用相同命名 mutex 的另一個程序，驗證同版安裝互斥。測試不寫入真正的使用者安裝目錄。

從專案根目錄執行 `python ble/desktop/build_windows.py`；或用
`--project C:/path/to/final_project/SwingDetection` 明確指定要打包的公開原始碼。
產物索引為 `build/windows/latest.json`；測試摘要為 `build/windows/verification.json`。

固定依賴來源：

- Python 3.14.11 Windows x64 embedded：<https://www.python.org/downloads/release/python-31411/>
- pip 25.3（僅建置時）：<https://pypi.org/project/pip/25.3/>
- Noto Sans CJK TC Sans2.004：<https://github.com/notofonts/noto-cjk/tree/Sans2.004>
  字型與同版 SIL OFL 授權一併附在包內 `fonts/`，SHA256 固定於建置工具。
- 套件授權隨各套件的 `.dist-info/` 保存，正式歌曲授權隨 `CREDITS.md` 保存。

不將 build 產物或驗證紀錄加入 Git。需要發布安裝檔時，另行選定已驗證的乾淨 ZIP。
