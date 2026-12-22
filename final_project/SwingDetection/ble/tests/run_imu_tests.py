"""Compile and fault-test the actual BLE startup helper; no board is accessed."""
import argparse
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gcc', default=shutil.which('gcc') or 'C:/MinGW/bin/gcc.exe')
    args = parser.parse_args()
    folder = ROOT / 'build/tests'
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / 'test_imu_startup.exe'
    subprocess.run([args.gcc, '-std=c11', '-Wall', '-Wextra', '-Werror',
                    f'-I{ROOT / "tests/imu_stubs"}', f'-I{ROOT / "firmware"}',
                    str(ROOT / 'firmware/imu_startup.c'), str(ROOT / 'tests/test_imu_startup.c'),
                    '-o', str(exe)], check=True)
    output = []
    for scenario in range(7):
        result = subprocess.run([str(exe), str(scenario)], check=True, capture_output=True, text=True)
        text = result.stdout
        assert 'FAULT_INJECTION_PASS' in text
        if scenario in (2, 6):
            assert text.count('IMU_INIT,') == 3 and text.count('IMU_RETRY,') == 2
            assert 'IMU_EXHAUSTED,' in text and 'IMU_READY,' not in text
        else:
            assert 'IMU_READY,' in text and 'IMU_EXHAUSTED,' not in text
        if scenario in (4, 5):
            assert 'post_failure=1' in text
        output.append(f'CASE {scenario}\n{text}')
    (folder / 'imu_fault_injection.txt').write_text('\n'.join(output), encoding='utf-8')
    print('7 startup fault-injection scenarios passed; no hardware accessed.')


if __name__ == '__main__':
    main()
