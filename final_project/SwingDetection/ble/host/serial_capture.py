"""Timestamp both ST-LINK UARTs without resetting boards; reconnect on USB removal."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import threading
import time

from reset_cause import decode_reset


def decode_boot_line(line):
    fields=line.strip().split(',')
    if len(fields)<5 or fields[:2]!=['BOOT_RESET','1']:
        return None
    if fields[2] not in ('1','2'):
        raise ValueError('invalid boot hand')
    values={}
    for field in fields[3:]:
        key,separator,value=field.partition('=')
        if separator:
            values[key]=int(value,0)
    csr=values['csr']
    return {'hand':'left' if fields[2]=='1' else 'right','reset_csr':csr,
            'flash_optr':values['optr'],**decode_reset(csr)}


def run(args):
    import serial
    from serial.tools import list_ports
    output=args.output
    output.parent.mkdir(parents=True,exist_ok=True)
    stop=threading.Event()
    lock=threading.Lock()
    deadline=time.monotonic()+args.seconds
    with output.open('x',encoding='utf-8') as file:
        def record(kind,hand='',**values):
            row=dict(utc=datetime.utcnow().isoformat(timespec='milliseconds')+'Z',
                     wall_time=datetime.now().isoformat(timespec='milliseconds'),
                     host_ms=round(time.perf_counter()*1000,3),kind=kind,hand=hand,**values)
            with lock:
                file.write(json.dumps(row,ensure_ascii=False)+'\n');file.flush()
            if kind in ('boot','port_error','capture_start','capture_end'):
                print(json.dumps(row,ensure_ascii=True),flush=True)

        def worker(hand,port_name):
            last_error='';last_error_time=0.0
            while not stop.is_set() and time.monotonic()<deadline:
                try:
                    info=next((item for item in list_ports.comports() if item.device==port_name),None)
                    # Match the previous .NET capture's inactive modem lines;
                    # UART capture itself must not request target reset/control.
                    port_object=serial.Serial(None,115200,timeout=.1,write_timeout=.1)
                    port_object.dtr=False;port_object.rts=False;port_object.port=port_name
                    with port_object as port:
                        record('port_open',hand,port=port_name,description=None if info is None else info.description)
                        buffer=bytearray()
                        total_bytes=0;total_lines=0;last_report=time.monotonic()
                        while not stop.is_set() and time.monotonic()<deadline:
                            chunk=port.read(max(1,min(port.in_waiting,4096)))
                            if time.monotonic()-last_report>=10:
                                record('port_status',hand,bytes_read=total_bytes,lines_read=total_lines,partial_bytes=len(buffer))
                                last_report=time.monotonic()
                            if not chunk: continue
                            total_bytes+=len(chunk)
                            buffer.extend(chunk)
                            while b'\n' in buffer:
                                raw,_,rest=buffer.partition(b'\n');buffer=bytearray(rest)
                                line=raw.decode('utf-8',errors='replace').strip()
                                if not line: continue
                                total_lines+=1
                                try:
                                    boot=decode_boot_line(line)
                                except (ValueError,KeyError) as exc:
                                    record('invalid_boot',hand,line=line,error=str(exc));continue
                                if boot:
                                    record('boot',hand,line=line,boot=boot,port_hand_matches=boot['hand']==hand)
                                else:
                                    record('uart',hand,line=line)
                            if len(buffer)>16384:
                                record('uart_overflow',hand,bytes=len(buffer));buffer.clear()
                        if buffer:
                            record('partial_line',hand,line=buffer.decode('utf-8',errors='replace'))
                except (serial.SerialException,OSError) as exc:
                    message=str(exc) or type(exc).__name__
                    now=time.monotonic()
                    if message!=last_error or now-last_error_time>=5:
                        record('port_error',hand,port=port_name,error=message)
                        last_error=message;last_error_time=now
                    stop.wait(.5)
            record('port_worker_end',hand)

        record('capture_start',pid=os.getpid(),seconds=args.seconds,ports={'left':args.left_port,'right':args.right_port})
        workers=[threading.Thread(target=worker,args=(hand,port),daemon=True)
                 for hand,port in (('left',args.left_port),('right',args.right_port))]
        for worker_thread in workers: worker_thread.start()
        try:
            while time.monotonic()<deadline and any(worker_thread.is_alive() for worker_thread in workers):
                if args.stop_file and args.stop_file.exists(): break
                stop.wait(.2)
        except KeyboardInterrupt: pass
        finally:
            stop.set()
            for worker_thread in workers: worker_thread.join(2)
            record('capture_end')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--left-port',default='COM6')
    parser.add_argument('--right-port',default='COM3')
    parser.add_argument('--seconds',type=float,default=300)
    parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]/'logs/serial'/f'{datetime.now():%Y%m%d-%H%M%S-%f}.jsonl')
    parser.add_argument('--stop-file',type=Path)
    args=parser.parse_args()
    if args.seconds<=0: parser.error('--seconds must be positive')
    if args.left_port.casefold()==args.right_port.casefold(): parser.error('Ports must differ')
    run(args)


if __name__=='__main__':
    main()
