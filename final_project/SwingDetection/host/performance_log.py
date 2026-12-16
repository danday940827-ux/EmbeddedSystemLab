"""Sparse transport/frame diagnostics; host times use perf_counter milliseconds."""
import csv
import json
import time
from datetime import datetime
from pathlib import Path


class PerformanceLog:
    def __init__(self, directory, enabled=True):
        self.enabled = enabled
        self.directory = Path(directory)
        self.path = None
        self.file = None
        self.last_frame = None
        self.last_summary = None
        self.max_frame_ms = 0.0

    def write(self, kind, device='', generation='', received_ms=None, payload=None):
        if not self.enabled:
            return
        now = time.perf_counter() * 1000
        if self.file is None:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.path = self.directory / f'{datetime.now():%Y%m%d-%H%M%S-%f}-performance.csv'
            self.file = self.path.open('w', newline='', encoding='utf-8')
            self.writer = csv.writer(self.file)
            self.writer.writerow(('wall_time','kind','device_id','generation','host_ms','received_ms','host_queue_ms','payload'))
        self.writer.writerow((datetime.now().isoformat(timespec='milliseconds'), kind, device, generation,
                              round(now,3), '' if received_ms is None else round(received_ms,3),
                              '' if received_ms is None else round(max(0,now-received_ms),3),
                              json.dumps(payload, ensure_ascii=False)))
        self.file.flush()

    def frame(self):
        now = time.perf_counter() * 1000
        if self.last_frame is not None:
            gap = now-self.last_frame
            self.max_frame_ms = max(self.max_frame_ms,gap)
            if gap >= 50:
                self.write('slow_frame', payload={'frame_interval_ms':round(gap,3)})
        self.last_frame = now
        if self.last_summary is None or now-self.last_summary >= 1000:
            self.write('frame_summary',payload={'max_frame_interval_ms':round(self.max_frame_ms,3)})
            self.last_summary = now
            self.max_frame_ms = 0.0

    def drain(self, link):
        for board in getattr(link,'links',(link,)):
            diagnostics = getattr(board,'transport_diagnostics',None)
            while diagnostics:
                kind,stamp,generation,value = diagnostics.popleft()
                payload = value
                if kind == 'event_timing':
                    keys = ('epoch','event_id','queued_tick_ms','send_tick_ms','board_queue_ms','queue_depth','attempt','peak_to_decision_sample_ms')
                    payload = dict(zip(keys,value))
                    mapped = board.sync.to_host(payload['send_tick_ms'])
                    payload['estimated_send_host_ms'] = mapped
                    payload['receive_minus_estimated_send_ms'] = None if mapped is None else stamp-mapped
                elif kind == 'recovery_stage':
                    payload = dict(zip(('attempt','stage','start_tick_ms','duration_ms','ok','records_dropped'),value))
                    payload['stage_name'] = {1:'wifi_reset',2:'wifi_init',3:'ap_join',4:'tcp_connect',5:'retry_wait'}[payload['stage']]
                elif kind == 'net_diag':
                    payload = dict(zip(('tick_ms','send_calls','send_failures','last_send_ms','max_send_ms','max_poll_ms','event_queue_depth','event_queue_high_water'),value))
                self.write(kind,board.device_id,generation,stamp,payload)

    def close(self):
        if self.file:
            self.file.close()
            self.file = None
