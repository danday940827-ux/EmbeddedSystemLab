"""Run BLE tests, optionally including the pinned upstream regression suites."""
import argparse
import contextlib
from datetime import datetime
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'host'))
sys.path.insert(0,str(ROOT/'host'))
sys.path.insert(0,str(ROOT/'upstream_game'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream',action='store_true')
    args=parser.parse_args()
    modules=['test_protocol','test_ble_game','test_chart_library','test_private_practice','test_demo_ui']
    if args.upstream:
        modules+=['test_taiko_core','test_taiko_game','test_dual_board']
    folder=ROOT/'logs/tests'
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{datetime.now():%Y%m%d-%H%M%S}.txt'
    with path.open('w',encoding='utf-8') as log,contextlib.redirect_stdout(log):
        suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
        result=unittest.TextTestRunner(verbosity=1).run(suite)
    summary={'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
             'success':result.wasSuccessful(),'upstream':args.upstream,'stdout_log':str(path)}
    path.with_suffix('.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,indent=2))
    return 0 if result.wasSuccessful() else 1


if __name__=='__main__':
    sys.exit(main())
