"""
Lab7：把板子輸出的資料畫成報告用的圖

用法：
    python plot_results.py lab7_log.txt          # 畫板子實際輸出的資料
    python plot_results.py --simulate            # 沒有板子時：在 PC 上模擬，先確認流程

輸出（存在同一個資料夾）：
    fig_partA_fir_example.png   Part A   1 kHz + 15 kHz -> 6 kHz 低通（時域 + 頻譜）
    fig_partB1_known_signal.png Part B-1 1 Hz + 20 Hz -> 5 Hz 低通（時域 + 頻譜）
    fig_partB2_sensor.png       Part B-2 加速度計 X/Y/Z 原始 vs 濾波
    fig_partB2_spectrum.png     Part B-2 加速度計頻譜（濾波前後）
"""
import argparse, os, re, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
plt.rcParams.update({"figure.dpi": 120, "axes.grid": True, "grid.alpha": 0.3,
                     "font.size": 10, "axes.unicode_minus": False})
DELAY = 14   # 29 taps 線性相位 FIR 的群延遲 (samples)

# --------------------------------------------------------------------------
def parse_log(path):
    A, B, S, notes = [], [], [], []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            try:
                if line.startswith("A,"):
                    A.append([float(v) for v in line.split(",")[1:5]])
                elif line.startswith("B,"):
                    B.append([float(v) for v in line.split(",")[1:5]])
                elif line.startswith("S,"):
                    S.append([float(v) for v in line.split(",")[1:8]])
                elif line.startswith("#"):
                    notes.append(line)
            except ValueError:
                pass   # 不完整的一行（例如剛開始接收時被截斷）
    if A:
        # 按 RESET 多次時，只保留最後一次完整的測試
        A = np.array(A); A = A[np.where(A[:, 0] == 0)[0][-1]:]
    if B:
        B = np.array(B); B = B[np.where(B[:, 0] == 0)[0][-1]:]
    if S:
        # 記錄途中按了 RESET 時，編號會從 0 重新開始：切成多段，只取最長的一段
        S = np.array(S)
        cuts = [0] + [i for i in range(1, len(S)) if S[i, 0] < S[i - 1, 0]] + [len(S)]
        segs = [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
        a, b = max(segs, key=lambda ab: ab[1] - ab[0])
        if len(segs) > 1:
            print(f"  感測器資料有 {len(segs)} 段（中間按過 RESET），使用最長的一段：{b - a} 筆")
        S = S[a:b]
    return (np.array(A) if len(A) else None, np.array(B) if len(B) else None,
            np.array(S) if len(S) else None, notes)

def c_array(path, name):
    txt = open(path, encoding="utf-8").read()
    m = re.search(name + r"\s*\[[^\]]*\]\s*=\s*\{(.*?)\}", txt, re.S)
    return np.array([float(v.strip().rstrip("f")) for v in m.group(1).split(",") if v.strip()])

def simulate():
    """沒有板子時，用專案裡的資料檔在 PC 上做同樣的濾波（numpy float32）"""
    from scipy import signal
    src = find_src()
    print("模擬資料來源：", src)
    x = c_array(os.path.join(src, "arm_fir_data.c"), "testInput_f32_1kHz_15kHz")
    ref = c_array(os.path.join(src, "arm_fir_data.c"), "refOutput")
    main_c = open(os.path.join(src, "main.c"), encoding="utf-8").read()
    h = np.array([float(v.strip().rstrip("f")) for v in
                  re.search(r"firCoeffs32\[NUM_TAPS\]\s*=\s*\{(.*?)\}", main_c, re.S).group(1).split(",") if v.strip()])
    y = signal.lfilter(h.astype(np.float32), 1, x.astype(np.float32)).astype(np.float32)
    A = np.column_stack([np.arange(len(x)), x, y, ref])

    hs = c_array(os.path.join(src, "sensor_fir_data.c"), "sensorFirCoeffs")
    xs = c_array(os.path.join(src, "sensor_fir_data.c"), "sensorTestInput")
    rs = c_array(os.path.join(src, "sensor_fir_data.c"), "sensorTestRef")
    ys = signal.lfilter(hs.astype(np.float32), 1, xs.astype(np.float32)).astype(np.float32)
    B = np.column_stack([np.arange(len(xs)), xs, ys, rs])

    # 模擬加速度計：靜止 1 秒 -> 搖晃 (3 Hz 動作 + 25 Hz 振動 + 雜訊) -> 靜止
    rng = np.random.default_rng(0)
    n = np.arange(600); t = n / 100.0
    shake = ((t > 1.5) & (t < 4.5)).astype(float)
    raw = np.column_stack([
        30 + shake * 400 * np.sin(2*np.pi*3*t) + shake * 120 * np.sin(2*np.pi*25*t),
        -15 + shake * 250 * np.sin(2*np.pi*3*t + 1) + shake * 80 * np.sin(2*np.pi*31*t),
        1000 + shake * 150 * np.sin(2*np.pi*2*t) + shake * 60 * np.sin(2*np.pi*22*t),
    ]) + rng.normal(0, 8, (600, 3))
    filt = signal.lfilter(hs, 1, raw, axis=0)
    S = np.column_stack([n, raw, filt])
    return A, B, S, ["# (simulated on PC)"]

def find_src():
    """尋找 CubeIDE 專案的 Core/Src"""
    cands = [os.path.join(HERE, "..", "Core", "Src"),
             os.path.expanduser(r"~/STM32CubeIDE/workspace_2.2.0/lab7-dsp/Core/Src")]
    for c in cands:
        if os.path.exists(os.path.join(c, "sensor_fir_data.c")):
            return c
    sys.exit("找不到專案的 Core/Src，請修改 find_src() 裡的路徑")

def snr_db(ref, test):
    return 10 * np.log10(np.sum(ref**2) / max(np.sum((ref - test)**2), 1e-30))

def spectrum(x, fs):
    x = np.asarray(x, float) - np.mean(x)
    w = np.hanning(len(x))
    X = np.abs(np.fft.rfft(x * w)) / (np.sum(w) / 2)
    return np.fft.rfftfreq(len(x), 1 / fs), X

# --------------------------------------------------------------------------
def plot_test(D, fs, title, fname, f_marks, fc, unit_t):
    n, x, y, ref = D.T
    t = n / fs * (1000 if unit_t == "ms" else 1)
    snr = snr_db(ref, y)
    fig, ax = plt.subplots(3, 1, figsize=(10, 8.5))
    ax[0].plot(t, x, color="#888", lw=1, label="input")
    ax[0].plot(t, y, color="C0", lw=1.6, label="output (board / CMSIS-DSP)")
    ax[0].plot(t, ref, "--", color="C3", lw=1, label="reference")
    ax[0].set_title(f"{title}\nSNR(output vs reference) = {snr:.1f} dB  (computed from CSV printed with 6 decimals)")
    ax[0].set_xlabel(f"time ({unit_t})"); ax[0].legend(loc="upper right", fontsize=8)

    # 補償 14 samples 延遲後，output 應和 input 的低頻成分重疊
    k = np.arange(len(x) - DELAY)
    ax[1].plot(t[k], x[k], color="#bbb", lw=1, label="input")
    ax[1].plot(t[k], y[k + DELAY], color="C0", lw=1.6, label=f"output shifted by {DELAY} samples")
    ax[1].set_xlabel(f"time ({unit_t})"); ax[1].legend(loc="upper right", fontsize=8)
    ax[1].set_title(f"Group delay = (29-1)/2 = {DELAY} samples = {DELAY/fs*(1000 if unit_t=='ms' else 1):.3g} {unit_t}")

    skip = 28   # 去掉一開始的暫態
    f1, X1 = spectrum(x[skip:], fs); f2, Y2 = spectrum(y[skip:], fs)
    ax[2].plot(f1, 20*np.log10(X1 + 1e-9), color="#888", label="input")
    ax[2].plot(f2, 20*np.log10(Y2 + 1e-9), color="C0", label="output")
    ax[2].axvline(fc, color="C2", ls=":", label=f"cutoff {fc:g}")
    for fm in f_marks:
        ax[2].axvline(fm, color="C3", ls="--", lw=0.6)
    ax[2].set_ylim(-100, 10); ax[2].set_xlabel("frequency (Hz)" if fs < 1000 else "frequency (Hz)")
    ax[2].set_ylabel("magnitude (dB)"); ax[2].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(HERE, fname)); plt.close(fig)
    print(f"  {fname}: SNR = {snr:.2f} dB")

def plot_sensor(S, fs=100):
    idx = S[:, 0]; t = (idx - idx[0]) / fs
    raw, filt = S[:, 1:4], S[:, 4:7]
    names = ["X", "Y", "Z"]
    fig, ax = plt.subplots(3, 1, figsize=(10, 8.5), sharex=True)
    for i in range(3):
        ax[i].plot(t, raw[:, i], color="#999", lw=0.9, label="raw")
        ax[i].plot(t, filt[:, i], color="C0", lw=1.6, label="filtered (CMSIS FIR, fc = 5 Hz)")
        ax[i].plot(t[:-DELAY], filt[DELAY:, i], color="C1", lw=1, ls="--",
                   label=f"filtered, delay-compensated ({DELAY*10} ms)")
        ax[i].set_ylabel(f"a{names[i]} (mg)")
    ax[0].legend(loc="upper right", fontsize=8)
    ax[0].set_title(f"Part B-2  LSM6DSL accelerometer @ {fs} Hz : raw vs filtered  ({len(t)} samples)")
    ax[2].set_xlabel("time (s)")
    fig.tight_layout(); fig.savefig(os.path.join(HERE, "fig_partB2_sensor.png")); plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(12, 3.8), sharey=True)
    for i in range(3):
        f, R = spectrum(raw[DELAY*2:, i], fs); _, F = spectrum(filt[DELAY*2:, i], fs)
        ax[i].plot(f, 20*np.log10(R + 1e-6), color="#999", label="raw")
        ax[i].plot(f, 20*np.log10(F + 1e-6), color="C0", label="filtered")
        ax[i].axvline(5, color="C2", ls=":", label="fc = 5 Hz")
        ax[i].set_title(f"a{names[i]} spectrum"); ax[i].set_xlabel("frequency (Hz)")
    ax[0].set_ylabel("magnitude (dB mg)"); ax[0].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(HERE, "fig_partB2_spectrum.png")); plt.close(fig)

    gap = np.diff(idx)
    print(f"  fig_partB2_sensor.png / fig_partB2_spectrum.png: {len(idx)} samples, "
          f"漏掉的樣本 = {int(np.sum(gap[gap > 1] - 1))}")

# --------------------------------------------------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", help="serial_logger.py 存下來的 log 檔")
    ap.add_argument("--simulate", action="store_true", help="沒有板子時，在 PC 上模擬")
    a = ap.parse_args()
    if a.simulate:
        A, B, S, notes = simulate()
    elif a.log:
        A, B, S, notes = parse_log(a.log)
    else:
        ap.error("請給 log 檔名，或加 --simulate")
    for line in notes:
        if "SNR" in line or "cycles" in line or "FAIL" in line:
            print(line)
    if A is not None:
        plot_test(A, 48000, "Part A  CMSIS FIR example: 1 kHz + 15 kHz, fs = 48 kHz, 6 kHz low-pass",
                  "fig_partA_fir_example.png", [1000, 15000], 6000, "ms")
    if B is not None:
        plot_test(B, 100, "Part B-1  Known-signal test: sin(1 Hz) + 0.5 sin(20 Hz), fs = 100 Hz, 5 Hz low-pass",
                  "fig_partB1_known_signal.png", [1, 20], 5, "s")
    if S is not None and len(S) > 2 * DELAY:
        plot_sensor(S)
    print("完成")
