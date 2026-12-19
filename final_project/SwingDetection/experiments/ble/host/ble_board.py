"""Experimental independent BLE transports adapted to the stable BoardLink interface.

Notification timestamps are captured on receipt, before parsing or the game frame.
All Bluetooth operations run on one worker thread/asyncio loop.
"""
import asyncio
import queue
import struct
import threading
from collections import deque

from board_events import BoardEvent, PeakEvent, host_ms
from taiko_board import BoardLink, DualBoardLink
from ble_probe import COMMAND_UUID, NOTIFY_UUID, SERVICE_UUID, decode_packet


class BLEReceiver(threading.Thread):
    def __init__(self, events, address=None, *, device_id='ble-right', hand='right'):
        if hand not in ('left','right'):
            raise ValueError('BLE hand must be left or right')
        super().__init__(daemon=True, name=f'taiko-ble-{hand}')
        self.events, self.address = events, address
        self.device_id, self.hand = device_id, hand
        self.stop_event = threading.Event()
        self.generation = 0
        self.active = False
        self.failed = None

    @property
    def board_name(self):
        return 'SwingBLE-L' if self.hand=='left' else 'SwingBLE-R'

    def emit(self, kind, payload=None, stamp=None):
        event = BoardEvent(kind, payload, host_ms() if stamp is None else stamp,
                           self.device_id, self.hand, self.generation)
        try:
            self.events.put_nowait(event)
        except queue.Full as exc:
            raise RuntimeError('BLE game input queue overflow; reconnect required') from exc

    def send_command(self, verb, mode=None):
        # This firmware is fixed EVENT_ONLY. No synthetic command acknowledgments.
        return None

    async def _select_device(self):
        from bleak import BleakScanner
        if self.address:
            device = await BleakScanner.find_device_by_address(self.address, timeout=2)
            if device is None:
                raise RuntimeError(f'找不到指定的 {self.board_name}，正在重試')
            return device
        found = await BleakScanner.discover(timeout=2, return_adv=True)
        devices = [device for device, adv in found.values()
                   if (adv.local_name or device.name) == self.board_name]
        if len(devices) != 1:
            raise RuntimeError(f'找到 {len(devices)} 塊 {self.board_name}；請只開一塊，或指定地址')
        # Keep the selected identity across reconnects. Never switch to a different board.
        self.address = devices[0].address
        return devices[0]

    async def _connections(self):
        from bleak import BleakClient
        self.emit('listening', self.address or self.board_name)
        while not self.stop_event.is_set():
            try:
                device = await self._select_device()
                raw = asyncio.Queue(maxsize=256)
                overflow = False

                def notify(_, data):
                    nonlocal overflow
                    stamp = host_ms()
                    try:
                        raw.put_nowait((stamp, bytes(data)))
                    except asyncio.QueueFull:
                        overflow = True

                async with BleakClient(device, timeout=8) as client:
                    if client.services.get_service(SERVICE_UUID) is None:
                        raise RuntimeError('指定裝置沒有 SwingBLE service')
                    self.generation += 1
                    self.active = True
                    self.emit('connected', device.address)
                    self.emit('classifier_info', 'TAIKO_PEAK_V1')
                    await client.start_notify(NOTIFY_UUID, notify)
                    last_heartbeat = host_ms()
                    delayed = False
                    next_ping = 0.0
                    token = 0
                    pending = {}
                    invalid = 0
                    while client.is_connected and not self.stop_event.is_set():
                        now = host_ms()
                        if overflow:
                            raise RuntimeError('BLE notification queue overflow; reconnecting')
                        age = now-last_heartbeat
                        if age >= 5000:
                            self.emit('heartbeat_timeout', {'timeout_ms':5000})
                            raise TimeoutError('BLE 心跳逾時')
                        if age >= 3000 and not delayed:
                            delayed = True
                            self.emit('heartbeat_delayed', {'age_ms':round(age)})
                        if now >= next_ping:
                            token = token % 0xffffffff + 1
                            pending.clear()
                            pending[token] = host_ms()
                            await asyncio.wait_for(client.write_gatt_char(
                                COMMAND_UUID, struct.pack('<BI',1,token), response=True), timeout=2)
                            next_ping = now+500
                        try:
                            stamp, data = await asyncio.wait_for(raw.get(), timeout=.05)
                        except asyncio.TimeoutError:
                            continue
                        try:
                            row = decode_packet(data)
                        except ValueError as exc:
                            invalid += 1
                            self.emit('ble_invalid', {'count':invalid,'error':str(exc)}, stamp)
                            continue
                        if row['hand'] != self.hand:
                            raise RuntimeError(f'連上的 BLE 板不是 {self.board_name} 組態；已停止使用其事件')
                        if row['type'] == 'heartbeat':
                            last_heartbeat = stamp
                            if delayed:
                                self.emit('heartbeat_recovered', stamp=stamp)
                                delayed = False
                            self.emit('board_status', (row['board_tick_ms'],'EVENT_ONLY'), stamp)
                            self.emit('ble_heartbeat', row, stamp)
                        elif row['type'] == 'sync':
                            sent = pending.pop(row['token'], None)
                            if sent is not None:
                                row['request_to_notify_ms'] = stamp-sent
                                self.emit('ble_sync', row, stamp)
                        elif row['type'] == 'hit':
                            self.emit('ble_hit', row, stamp)
                            self.emit(row['hit'].lower(), PeakEvent(row['event_id'],row['peak_ms'],row['epoch']), stamp)
                        elif row['type'] == 'boot':
                            self.emit('ble_boot',row,stamp)
                    if overflow:
                        raise RuntimeError('BLE notification queue overflow')
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.emit('ble_connection_error', str(exc) or type(exc).__name__)
            finally:
                was_active = self.active
                self.active = False
                if was_active:
                    self.emit('disconnected')
            await asyncio.sleep(.5)

    async def _supervise(self):
        async def stopping():
            while not self.stop_event.is_set():
                await asyncio.sleep(.05)
        connection = asyncio.create_task(self._connections())
        stop = asyncio.create_task(stopping())
        try:
            done, _ = await asyncio.wait((connection, stop), return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            connection.cancel()
            stop.cancel()
            await asyncio.gather(connection, stop, return_exceptions=True)

    def run(self):
        try:
            asyncio.run(self._supervise())
        except Exception as exc:
            self.failed = str(exc)
        finally:
            self.active = False


class BLEBoardLink(BoardLink):
    def __init__(self, address=None, *, hand='right'):
        # The base Receiver constructor does not open sockets; replace before start.
        super().__init__(0, device_id=f'ble-{hand}', hand=hand)
        self.events = queue.Queue(maxsize=1024)
        self.receiver = BLEReceiver(self.events, address, device_id=self.device_id, hand=hand)
        self.latest_rtt_ms = None
        self.connection_notice = ''
        self.last_counters = None
        self.last_polled_hits = []
        self.sound_hits = deque()

    @property
    def sample_clock_ready(self):
        return super().sample_clock_ready and len(self.sync) >= 3

    def stop(self):
        self.receiver.stop_event.set()
        if self.receiver.is_alive():
            self.receiver.join(timeout=3)

    def poll(self):
        hits = super().poll()
        if self.receiver.failed:
            self.error = self.receiver.failed
            self.connected = False
        self.last_polled_hits = hits
        self.sound_hits = deque(hits)
        return hits

    def _handle(self, kind, value, stamp, generation=0):
        if kind.startswith('ble_'):
            self.transport_diagnostics.append((kind,stamp,generation,value))
        if kind == 'connected':
            # Drop clock models across link outages; never map new peaks with old samples.
            self.sync.reset()
            self.sample_sync.reset()
            self.sample_epoch = None
            self.latest_rtt_ms = None
            self.error = None
            self.connection_notice = ''
            self.last_counters = None
        elif kind == 'ble_connection_error':
            self.connection_notice = value
        elif kind == 'ble_sync':
            self.latest_rtt_ms = value['request_to_notify_ms']
            if value['clock_ready']:
                super()._handle('sample_clock', (value['epoch'],value['snapshot_tick_ms'],value['sample_ms']), stamp, generation)
            return None
        elif kind == 'ble_heartbeat':
            self.last_counters = value
            return None
        elif kind == 'board_status':
            if self.last_board_ms is not None and value[0] < self.last_board_ms:
                self.sync.reset()
                self.sample_sync.reset()
                self.sample_epoch = None
                self.seen.clear()
        elif kind == 'ble_hit':
            # Relative to the minimum-delay clock model, not exact one-way latency.
            mapped = self.sync.to_host(value['queued_tick_ms'])
            self.transport_diagnostics[-1] = (kind,stamp,generation,
                dict(value,estimated_queue_to_receive_ms=None if mapped is None else stamp-mapped))
            return None
        return super()._handle(kind,value,stamp,generation)


class DualBLEBoardLink(DualBoardLink):
    """Independent addresses, queues, clocks, dedup and reconnects for each hand."""
    def __init__(self, right_address=None, left_address=None):
        if right_address and left_address and right_address.casefold()==left_address.casefold():
            raise ValueError('左右手不能使用同一個 BLE 地址')
        self.right=BLEBoardLink(right_address,hand='right')
        self.left=BLEBoardLink(left_address,hand='left')
        self.links=(self.right,self.left)
        self.last_polled_hits=[]
        self.sound_hits=deque()

    @property
    def sample_clock_ready(self):
        return all(link.connected and link.sample_clock_ready for link in self.links)

    def poll(self):
        self.last_polled_hits=super().poll()
        self.sound_hits=deque(self.last_polled_hits)
        return self.last_polled_hits
