"""Summarize BLE gameplay diagnostics. Times measure software stages, not physical audio onset."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import statistics


def distribution(values):
    values=sorted(value for value in values if value is not None and math.isfinite(value))
    if not values:
        return {'count':0}
    return {'count':len(values),'min':round(values[0],3),
            'median':round(statistics.median(values),3),
            'p95':round(values[max(0,math.ceil(len(values)*.95)-1)],3),
            'max':round(values[-1],3)}


def analyze(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as file:
        rows=list(csv.DictReader(file))
    records=[]
    for row in rows:
        try:
            records.append((row,json.loads(row['payload'])))
        except (KeyError,ValueError):
            continue  # incomplete final line while game is running
    def metric(kind,key):
        return distribution(payload.get(key) for row,payload in records
                            if row['kind']==kind and isinstance(payload,dict))
    hits=[payload for row,payload in records if row['kind']=='ble_hit']
    heartbeats=[payload for row,payload in records if row['kind']=='ble_heartbeat']
    devices={}
    for device in sorted({row['device_id'] for row,payload in records if row['device_id']}):
        device_records=[(row,payload) for row,payload in records if row['device_id']==device]
        def device_metric(kind,key):
            return distribution(payload.get(key) for row,payload in device_records
                if row['kind']==kind and isinstance(payload,dict))
        status=[payload for row,payload in device_records if row['kind']=='ble_heartbeat']
        devices[device]={
            'records':dict(Counter(row['kind'] for row,payload in device_records)),
            'hit_kinds':dict(Counter(payload['hit'] for row,payload in device_records if row['kind']=='ble_hit')),
            'receive_to_feedback_call_ms':device_metric('ble_feedback_call','receive_to_call_ms'),
            'sync_request_to_notify_ms':device_metric('ble_sync','request_to_notify_ms'),
            'board_queue_dropped_max':max((p['queue_dropped'] for p in status),default=0),
            'board_send_failures_max':max((p['send_failures'] for p in status),default=0),
        }
    return {
        'file':str(path),
        'by_device':devices,
        'records':dict(Counter(row['kind'] for row,payload in records)),
        'hit_kinds':dict(Counter(hit['hit'] for hit in hits)),
        'software_receive_to_feedback_call_ms':metric('ble_feedback_call','receive_to_call_ms'),
        'software_receive_to_flip_return_ms':metric('ble_frame_presented','receive_to_flip_return_ms'),
        'sync_request_to_notify_ms':metric('ble_sync','request_to_notify_ms'),
        'relative_queue_to_receive_ms':metric('ble_hit','estimated_queue_to_receive_ms'),
        'max_frame_interval_ms':metric('frame_summary','max_frame_interval_ms'),
        'board_queue_dropped_max':max((row['queue_dropped'] for row in heartbeats),default=0),
        'board_send_failures_max':max((row['send_failures'] for row in heartbeats),default=0),
        'sample_epochs':sorted({payload['epoch'] for row,payload in records if row['kind']=='ble_sync'}),
        'notes':'Queue-to-receive is relative to a minimum-delay affine clock model. '
                'Neither it nor sync RTT measures physical swing-to-speaker latency.'
    }


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('performance_csv',type=Path)
    args=parser.parse_args()
    print(json.dumps(analyze(args.performance_csv),indent=2,ensure_ascii=False))


if __name__=='__main__':
    main()
