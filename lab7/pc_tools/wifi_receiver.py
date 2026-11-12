"""
Lab7 加分題：PC 端 TCP server，接收板子經 WiFi 傳來的「濾波前 / 濾波後」加速度資料，即時畫圖

用法（Windows，在 pc_tools 資料夾開命令提示字元）：
    python wifi_receiver.py                 # 預設 port 5000，即時畫圖
    python wifi_receiver.py --port 5000 --window 5 -o wifi_log.txt
    python wifi_receiver.py --no-plot       # 只接收、存檔，不畫圖

步驟：
 1. 先執行本程式，它會列出這台電腦的 IP，把它填到板子專案的 Core/Inc/wifi_config.h (SERVER_IP_ADDR)
 2. 板子和電腦連同一個 WiFi，燒錄 lab7-rtos 後按 RESET
 3. 第一次執行時 Windows 防火牆會跳出視窗，請按「允許存取」（私人網路 + 公用網路都勾）
 4. 關掉視窗或按 Ctrl+C 結束；資料存在 wifi_log.txt，可再用  python plot_results.py wifi_log.txt  畫報告用的圖

資料格式（每行）：S,index,ax,ay,az,fx,fy,fz   單位 mg，f* = 濾波後
"""
import argparse, socket, threading, time, collections, sys

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=5000)
ap.add_argument("--window", type=float, default=5.0, help="畫面顯示最近幾秒")
ap.add_argument("-o", "--out", default="wifi_log.txt")
ap.add_argument("--no-plot", action="store_true")
args = ap.parse_args()

FS = 100.0
N = int(args.window * FS)
buf = {k: collections.deque(maxlen=N) for k in ("idx", "ax", "ay", "az", "fx", "fy", "fz")}
lock = threading.Lock()
stats = {"lines": 0, "lost": 0, "last_idx": None, "client": None, "t_last": 0.0, "rate": 0.0}
running = True

def local_ips():
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:   # 找出實際對外的那張網卡
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0]); s.close()
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))

def handle_line(line, logf):
    logf.write(line + "\n")
    if line.startswith("#"):
        print("[board]", line)
        return
    if not line.startswith("S,"):
        return
    try:
        v = [float(x) for x in line.split(",")[1:8]]
    except ValueError:
        return
    with lock:
        idx = int(v[0])
        if stats["last_idx"] is not None and idx > stats["last_idx"] + 1:
            stats["lost"] += idx - stats["last_idx"] - 1
        stats["last_idx"] = idx
        stats["lines"] += 1
        for k, x in zip(("idx", "ax", "ay", "az", "fx", "fy", "fz"), v):
            buf[k].append(x)

def server():
    global running
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", args.port)); srv.listen(1); srv.settimeout(1.0)
    with open(args.out, "a", encoding="utf-8", newline="\n") as logf:
        logf.write(f"# ---- session start {time.strftime('%Y-%m-%d %H:%M:%S')} ----\n")
        while running:
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            print(f"[server] board connected from {addr[0]}:{addr[1]}")
            stats["client"] = addr[0]
            conn.settimeout(1.0)
            pending = b""
            t0, n0 = time.time(), stats["lines"]
            while running:
                try:
                    data = conn.recv(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not data:
                    break
                pending += data
                *lines, pending = pending.split(b"\n")
                for raw in lines:
                    handle_line(raw.decode("ascii", "ignore").strip(), logf)
                logf.flush()
                if time.time() - t0 >= 2.0:
                    stats["rate"] = (stats["lines"] - n0) / (time.time() - t0)
                    t0, n0 = time.time(), stats["lines"]
            conn.close()
            stats["client"] = None
            print("[server] board disconnected, waiting for reconnect...")
    srv.close()

print("=" * 60)
print(f"TCP server listening on port {args.port}")
for ip in local_ips():
    print("   ", ip, "  ->  { " + ", ".join(ip.split(".")) + " }")
print(f"資料會存到 {args.out}")
print("=" * 60)

th = threading.Thread(target=server, daemon=True); th.start()

if args.no_plot:
    try:
        while True:
            time.sleep(2)
            print(f"[server] samples={stats['lines']} lost={stats['lost']} rate={stats['rate']:.1f}/s")
    except KeyboardInterrupt:
        running = False
    sys.exit(0)

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

fig, axes = plt.subplots(3, 1, figsize=(10, 7.5), sharex=True)
lines_raw, lines_flt = [], []
for a, name in zip(axes, "XYZ"):
    lr, = a.plot([], [], color="#999", lw=0.9, label="before filter (raw)")
    lf, = a.plot([], [], color="C0", lw=1.8, label="after filter (CMSIS FIR, fc = 5 Hz)")
    a.set_ylabel(f"a{name} (mg)"); a.grid(alpha=0.3)
    lines_raw.append(lr); lines_flt.append(lf)
axes[0].legend(loc="upper left", fontsize=8)
axes[2].set_xlabel("time (s)")
title = fig.suptitle("Waiting for board...")

def update(_):
    with lock:
        if not buf["idx"]:
            return []
        t = [(i - buf["idx"][-1]) / FS for i in buf["idx"]]
        data = [(list(buf[r]), list(buf[f])) for r, f in (("ax", "fx"), ("ay", "fy"), ("az", "fz"))]
    for a, lr, lf, (raw, flt) in zip(axes, lines_raw, lines_flt, data):
        lr.set_data(t, raw); lf.set_data(t, flt)
        lo, hi = min(raw + flt), max(raw + flt); pad = max(20.0, (hi - lo) * 0.1)
        a.set_ylim(lo - pad, hi + pad)
    axes[2].set_xlim(-args.window, 0)
    title.set_text(f"Lab7 WiFi stream from {stats['client'] or '(disconnected)'}   "
                   f"samples={stats['lines']}  lost={stats['lost']}  rate={stats['rate']:.0f} Hz")
    return []

ani = FuncAnimation(fig, update, interval=100, cache_frame_data=False)
fig.tight_layout()
try:
    plt.show()
finally:
    running = False
    print(f"結束，共 {stats['lines']} 筆，遺失 {stats['lost']} 筆，存於 {args.out}")
