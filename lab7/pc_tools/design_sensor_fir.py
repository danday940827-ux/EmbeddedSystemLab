"""
Lab7 Part B：設計加速度計用的低通 FIR 濾波器，並產生「已知訊號」測試資料
輸出：sensor_fir_data.c（放到 CubeIDE 專案的 Core/Src/）

  取樣率 fs = 100 Hz、截止頻率 fc = 5 Hz、29 taps（Hamming 窗）
  等同 MATLAB： h = fir1(28, 5/50);
  測試訊號：x[n] = sin(2*pi*1*n/fs) + 0.5*sin(2*pi*20*n/fs)，共 300 點
  參考輸出：用 scipy.signal.lfilter（double 精度）計算
"""
import numpy as np
from scipy import signal
import os, sys

FS, FC, NUM_TAPS, N_TEST = 100.0, 5.0, 29, 300
F_LOW, F_HIGH, A_LOW, A_HIGH = 1.0, 20.0, 1.0, 0.5

h = signal.firwin(NUM_TAPS, FC, fs=FS, window="hamming")   # = fir1(28, 5/50)
n = np.arange(N_TEST)
x = A_LOW*np.sin(2*np.pi*F_LOW*n/FS) + A_HIGH*np.sin(2*np.pi*F_HIGH*n/FS)
x32 = x.astype(np.float32).astype(np.float64)   # 板子上用的是 float32 輸入
y = signal.lfilter(h.astype(np.float32).astype(np.float64), 1.0, x32)

w, H = signal.freqz(h, worN=[F_LOW, FC, 10.0, F_HIGH], fs=FS)
print("|H| at 1, 5, 10, 20 Hz (dB):", np.round(20*np.log10(np.abs(H)), 2))
print("group delay = %d samples = %.0f ms" % ((NUM_TAPS-1)//2, (NUM_TAPS-1)/2/FS*1000))

def arr(name, v, per=6, const=False):
    s = ("const " if const else "") + "float32_t %s[%d] = {\n" % (name, len(v))
    for i in range(0, len(v), per):
        s += "  " + ", ".join("%+.10ff" % a for a in v[i:i+per]) + ",\n"
    return s + "};\n\n"

out = os.path.join(sys.argv[1] if len(sys.argv) > 1 else ".", "sensor_fir_data.c")
with open(out, "w", encoding="utf-8") as f:
    f.write("/* 由 pc_tools/design_sensor_fir.py 自動產生，請勿手動修改\n")
    f.write(" * fs = %.0f Hz, fc = %.0f Hz, %d taps (Hamming)  ==  MATLAB fir1(%d, %.0f/%.0f)\n" % (FS, FC, NUM_TAPS, NUM_TAPS-1, FC, FS/2))
    f.write(" * 係數對稱（線性相位），time-reversed 後相同，群延遲 = %d samples\n" % ((NUM_TAPS-1)//2))
    f.write(" * 測試訊號: %.1f*sin(2*pi*%.0f*t) + %.1f*sin(2*pi*%.0f*t), %d 點 */\n" % (A_LOW, F_LOW, A_HIGH, F_HIGH, N_TEST))
    f.write('#include "sensor_fir.h"\n\n')
    f.write(arr("sensorFirCoeffs", h, const=True))
    f.write(arr("sensorTestInput", x32))
    f.write(arr("sensorTestRef", y))
print("written", out)
