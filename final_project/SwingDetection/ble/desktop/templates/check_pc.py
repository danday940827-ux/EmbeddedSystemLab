"""Offline PC/package check; does not connect to or reprogram boards."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import struct
import sys

root=Path(__file__).resolve().parent
if sys.platform!='win32' or struct.calcsize('P')!=8:
    raise SystemExit('Windows x64 is required')
for name,expected in json.loads((root/'manifest.json').read_text(encoding='utf-8')).items():
    path=(root/name).resolve()
    if not path.is_relative_to(root): raise SystemExit('Invalid manifest path')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        raise SystemExit('File mismatch: '+name)
import pygame
import bleak
import serial
pygame.font.init()
font=pygame.font.Font(str(root/'fonts/NotoSansCJKtc-Regular.otf'),24)
if any(metric is None for metric in font.metrics('太鼓左右手良可不可忍者冒險')):
    raise SystemExit('Bundled Traditional Chinese font check failed')
print('Bundled Traditional Chinese font: OK')
sys.path.insert(0,str(root/'app/ble/upstream_game'))
from chart_library import load_chart
charts=root/'app/ble/charts'
for path in sorted(charts.glob('*.tja')):
    chart,warnings=load_chart(path,songs_root=root/'app/ble/songs')
    print('Chart:',chart.title,'notes:',len(chart.notes))
print('Python:',sys.version.split()[0],'isolated:',sys.flags.isolated)
for name in ('pygame-ce','bleak','pyserial'):
    print(name,importlib.metadata.version(name))
print('Package files, runtime imports and official charts: OK')
print('Bluetooth hardware and audio latency still require a real game test on this PC.')
print('Launch start_game.cmd. Confirm both hands ready; use C and V to calibrate.')
