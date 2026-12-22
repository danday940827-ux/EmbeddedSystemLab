"""Summarize captured MCU boots, distinct from repeated BLE boot reports/reconnects."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timedelta
import json
from pathlib import Path


def summarize(serial_rows,performance_rows=(),actions=()):
    planned=[]
    for action in actions:
        if action.get('action') in ('planned_flash_start','planned_software_reset_start'):
            stamp=datetime.fromisoformat(action['time'].replace('Z','+00:00'))
            planned.append((action.get('hand'),stamp,action['action']))
    cleared={}
    boots=[]
    for row in serial_rows:
        hand=row.get('hand')
        if row.get('kind')=='uart' and row.get('line','').startswith('BOOT_RESET_CLEARED,'):
            csr=int(row['line'].partition('csr=')[2],0)
            cleared[hand]=(csr & 0xff000000)==0
        if row.get('kind')!='boot': continue
        stamp=datetime.fromisoformat(row['utc'].replace('Z','+00:00'))
        expected=next((name for target,begin,name in planned
                       if target==hand and begin-timedelta(seconds=1)<=stamp<=begin+timedelta(seconds=8)),None)
        boots.append({'wall_time':row['wall_time'],'hand':hand,'boot':row['boot'],
                      'previous_clear_observed':cleared.get(hand,False),'planned_action':expected})
        cleared[hand]=False
    last_ticks={}
    tick_restarts=[]
    ble_boots=[]
    kinds=Counter()
    for row in performance_rows:
        kinds[row['kind']]+=1
        payload=row.get('decoded_payload')
        if payload is None:
            try: payload=json.loads(row['payload'])
            except (ValueError,KeyError,TypeError): continue
        device=row['device_id']
        if row['kind']=='ble_boot':
            ble_boots.append({'wall_time':row['wall_time'],'device_id':device,
                              'generation':row['generation'],'boot':payload})
        elif row['kind']=='ble_heartbeat':
            tick=payload['board_tick_ms']
            previous=last_ticks.get(device)
            if previous is not None and tick<previous and not (previous>0xffff0000 and tick<0x10000):
                tick_restarts.append({'wall_time':row['wall_time'],'device_id':device,
                    'previous_tick_ms':previous,'new_tick_ms':tick})
            last_ticks[device]=tick
    return {'uart_boots':boots,'uart_boot_count':len(boots),
        'uart_port_errors':[row for row in serial_rows if row.get('kind')=='port_error'],
        'ble_boot_reports':ble_boots,'tick_restarts':tick_restarts,
        'performance_event_counts':dict(kinds),
        'notes':'A BLE boot report is repeated after subscription and is not itself a new MCU boot. '
                'First UART snapshots may contain old flags. Planned flashes/resets are annotated. '
                'BOR and PIN flags do not identify a unique physical root cause.'}


def read_jsonl(path):
    rows=[]
    if path:
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            try: rows.append(json.loads(line))
            except ValueError: pass
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial_jsonl',type=Path)
    parser.add_argument('--performance',type=Path)
    parser.add_argument('--actions',type=Path)
    args=parser.parse_args()
    rows=[]
    if args.performance:
        with args.performance.open(encoding='utf-8-sig',newline='') as file:
            rows=list(csv.DictReader(file))
    print(json.dumps(summarize(read_jsonl(args.serial_jsonl),rows,read_jsonl(args.actions)),indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
