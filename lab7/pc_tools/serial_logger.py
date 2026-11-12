"""
Lab7：從板子的 ST-LINK 虛擬 COM port 接收資料並存成 log 檔

用法（Windows，在 pc_tools 資料夾開命令提示字元）：
    pip install pyserial
    python serial_logger.py COM5              # 一直記錄，按 Ctrl+C 結束
    python serial_logger.py COM5 -t 20        # 記錄 20 秒後自動結束
    python serial_logger.py COM5 -o shake.log

開始記錄後，按板子上的黑色 RESET 鈕，就能從頭收到 Part A / Part B-1 的測試結果。
記錄完再用 plot_results.py 畫圖。

注意：同一時間只能有一個程式開啟 COM port，請先關掉 CubeIDE 的 Serial Console 或 Tera Term。
"""
import argparse, time, sys
try:
    import serial
except ImportError:
    sys.exit("請先安裝 pyserial：pip install pyserial")

ap = argparse.ArgumentParser()
ap.add_argument("port", help="例如 COM5（裝置管理員 -> 連接埠 -> STLink Virtual COM Port）")
ap.add_argument("-b", "--baud", type=int, default=115200)
ap.add_argument("-t", "--time", type=float, default=0, help="記錄秒數，0 = 直到 Ctrl+C")
ap.add_argument("-o", "--out", default="lab7_log.txt")
args = ap.parse_args()

n_s = 0
with serial.Serial(args.port, args.baud, timeout=0.5) as ser, \
     open(args.out, "w", encoding="utf-8", newline="\n") as f:
    print(f"記錄中：{args.port} @ {args.baud} -> {args.out}（Ctrl+C 結束）")
    print("提示：現在按板子上的 RESET 鈕")
    t0 = time.time()
    try:
        while args.time <= 0 or time.time() - t0 < args.time:
            line = ser.readline().decode("ascii", errors="ignore").strip()
            if not line:
                continue
            f.write(line + "\n")
            if line.startswith("#"):
                print(line)                       # 狀態訊息直接顯示
            elif line.startswith("S,"):
                n_s += 1
                if n_s % 100 == 0:                # 每秒顯示一次最新的感測器值
                    print(f"  sensor #{n_s}: {line}")
    except KeyboardInterrupt:
        pass
print(f"完成，共 {n_s} 筆感測器資料，已存到 {args.out}")
