"""Standalone BLE probe. No imports or changes to the stable GUI/game.

Without --address: scan only. With --address: subscribe, ping, log and reconnect.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import struct
import time
import uuid
from reset_cause import decode_reset

SERVICE_UUID = '47750000-a1e9-4cad-b493-3ed481e010a1'
NOTIFY_UUID = '47750001-a1e9-4cad-b493-3ed481e010a1'
COMMAND_UUID = '47750002-a1e9-4cad-b493-3ed481e010a1'
WIRE = struct.Struct('<BBBBIIII')


def decode_packet(data):
    if len(data) != WIRE.size:
        raise ValueError(f'expected 20 bytes, got {len(data)}')
    version, kind, hand, flags, a, b, c, d = WIRE.unpack(data)
    if version != 1 or hand not in (1, 2):
        raise ValueError('unsupported version or hand')
    row = {'hand': 'left' if hand == 1 else 'right'}
    if kind == 1 and flags in (1, 2):
        row.update(type='hit', hit='DON' if flags == 1 else 'KA', event_id=a,
                   peak_ms=b, epoch=c, queued_tick_ms=d)
    elif kind == 2 and flags in (0, 1):
        row.update(type='heartbeat', clock_ready=bool(flags), sequence=a,
                   board_tick_ms=b, queue_dropped=c, send_failures=d)
    elif kind == 3 and flags in (0, 1):
        row.update(type='sync', clock_ready=bool(flags), token=a,
                   snapshot_tick_ms=b, epoch=c, sample_ms=d)
    elif kind == 4 and flags == 0:
        row.update(type='boot',reset_csr=a,flash_optr=b,ble_initializations=c,firmware_version=d,
                   **decode_reset(a))
    else:
        raise ValueError('unknown packet type or flags')
    return row


async def run(args):
    from bleak import BleakClient, BleakScanner
    if not args.address:
        print('Scanning BLE advertisements (no connections)...', flush=True)
        found = await BleakScanner.discover(timeout=args.scan_seconds, return_adv=True)
        for device, adv in found.values():
            name = adv.local_name or device.name or ''
            if args.all or name.startswith('SwingBLE-') or SERVICE_UUID in adv.service_uuids:
                print(f'{device.address}  {name}  RSSI={adv.rssi}', flush=True)
        return
    deadline = time.monotonic() + args.seconds
    path = args.log or Path(__file__).resolve().parents[1] / 'logs' / f'{datetime.now():%Y%m%d-%H%M%S}.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    session = uuid.uuid4().hex
    generation = 0
    with path.open('x', encoding='utf-8') as log:
        def record(row):
            row = dict(row, session=session, generation=generation,
                       utc=datetime.now(timezone.utc).isoformat())
            log.write(json.dumps(row, ensure_ascii=False)+'\n')
            log.flush()
            print(json.dumps(row, ensure_ascii=False), flush=True)
        record({'type':'start', 'address':args.address})
        while time.monotonic() < deadline:
            generation += 1
            received = asyncio.Queue(maxsize=256)
            pending = {}
            overflow = 0
            def notify(_, data):
                nonlocal overflow
                try:
                    received.put_nowait((time.perf_counter()*1000, bytes(data)))
                except asyncio.QueueFull:
                    overflow += 1
            try:
                device = await BleakScanner.find_device_by_address(args.address, timeout=min(8, max(.1, deadline-time.monotonic())))
                if device is None:
                    raise RuntimeError('Selected board is not advertising')
                async with BleakClient(device, timeout=10) as client:
                    if client.services.get_service(SERVICE_UUID) is None:
                        raise RuntimeError('Expected SwingBLE service is missing')
                    await client.start_notify(NOTIFY_UUID, notify)
                    record({'type':'connected'})
                    last_rx = time.monotonic()
                    next_ping = 0
                    token = 0
                    while client.is_connected and time.monotonic() < deadline:
                        now = time.monotonic()
                        if now-last_rx > 5:
                            raise TimeoutError('No valid notification for 5 seconds')
                        if now >= next_ping:
                            token = (token+1) & 0xffffffff
                            pending.clear()
                            pending[token] = time.perf_counter()*1000
                            await client.write_gatt_char(COMMAND_UUID, struct.pack('<BI',1,token), response=True)
                            next_ping = now+2
                        try:
                            rx_ms, data = await asyncio.wait_for(received.get(), timeout=.2)
                        except asyncio.TimeoutError:
                            continue
                        try:
                            row = decode_packet(data)
                        except ValueError as exc:
                            record({'type':'invalid_packet','error':str(exc),'hex':data.hex()})
                            continue
                        last_rx = time.monotonic()
                        row.update(received_ms=rx_ms, host_queue_dropped=overflow)
                        if row['type']=='sync' and row['token'] in pending:
                            row['request_to_notify_ms'] = rx_ms-pending.pop(row['token'])
                        record(row)
                    record({'type':'disconnected','reason':'duration' if time.monotonic()>=deadline else 'link'})
            except Exception as exc:
                record({'type':'connection_error','error':str(exc)})
            if time.monotonic() < deadline:
                await asyncio.sleep(min(1, deadline-time.monotonic()))
        record({'type':'end'})
    print(f'Log: {path}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address', help='Explicit board BLE address; omitted means scan only')
    parser.add_argument('--scan-seconds', type=float, default=8)
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--all', action='store_true', help='Show other devices during scan')
    parser.add_argument('--log', type=Path)
    args = parser.parse_args()
    if args.seconds <= 0 or args.scan_seconds <= 0:
        parser.error('durations must be positive')
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
