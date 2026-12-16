import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def summarize(path):
    devices=defaultdict(lambda: defaultdict(list));frames=[]
    with Path(path).open(encoding='utf-8') as file:
        for row in csv.DictReader(file):
            data=json.loads(row['payload']);values=devices[row['device_id']]
            if row['kind']=='event_timing':
                for key in ('board_queue_ms','receive_minus_estimated_send_ms','peak_to_decision_sample_ms'):
                    if data.get(key) is not None:values[key].append(data[key])
            elif row['kind']=='recovery_stage':
                values['recovery_'+data['stage_name']+'_ms'].append(data['duration_ms'])
                values['recovery_'+data['stage_name']+'_ok'].append(data['ok'])
            elif row['kind']=='net_diag':
                for key,value in data.items():values[key].append(value)
            elif row['kind']=='hit_dispatch':values['host_queue_ms'].append(float(row['host_queue_ms']))
            elif row['kind']=='frame_summary':frames.append(data['max_frame_interval_ms'])
    result={}
    for device,metrics in devices.items():
        if not device:continue
        result[device]={key:{'count':len(v),'median':sorted(v)[len(v)//2],'max':max(v)} for key,v in metrics.items() if v}
    return {'devices':result,'frame_max_ms':max(frames,default=None)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Summarize transport/frame diagnostics; estimated residual is not pure network delay.')
    parser.add_argument('path',nargs='?');args=parser.parse_args()
    paths=list((Path(__file__).resolve().parent/'taiko_logs').glob('*-performance.csv'))
    if not args.path and not paths:parser.error('No performance log found')
    path=Path(args.path) if args.path else max(paths,key=lambda p:p.stat().st_mtime)
    print(path)
    print(json.dumps(summarize(path),ensure_ascii=False,indent=2))
