"""Receive newline-delimited Lab2 acceleration samples over TCP."""
import argparse
import socket
from sensor_config import SUPPORTED_CONFIGS
from board_events import PeakEvent


def parse_sample(line):
    fields = line.decode('ascii').strip().split(',')
    if len(fields) != 6 or fields[0] != 'DATA':
        raise ValueError('Expected DATA,seq,time_ms,ax_mg,ay_mg,az_mg')
    seq, ms, x, y, z = map(int, fields[1:])
    if not (0 <= seq <= 0xFFFFFFFF and 0 <= ms <= 0xFFFFFFFF):
        raise ValueError('Invalid sequence or timestamp')
    if not all(-32768 <= v <= 32767 for v in (x, y, z)):
        raise ValueError('Acceleration outside int16 range')
    return seq, ms, x, y, z


MODES = ('DEBUG', 'EVENT_ONLY')


def uint32(text):
    if not text.isascii() or not text.isdecimal() or not 0 <= int(text) <= 0xFFFFFFFF:
        raise ValueError('Expected uint32')
    return int(text)


def parse_message(line):
    if line.startswith(b'RECOVERY,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 8 or fields[1] != '1':
            raise ValueError('Invalid recovery diagnostic')
        values = tuple(uint32(v) for v in fields[2:])
        if values[1] not in (1,2,3,4,5) or values[4] not in (0,1):
            raise ValueError('Invalid recovery stage/status')
        return 'recovery_stage', values

    if line.startswith((b'EVENT_TIMING,', b'NET_DIAG,')):
        fields = line.decode('ascii').strip().split(',')
        expected = 10
        if len(fields) != expected or fields[1] != '1':
            raise ValueError('Invalid transport diagnostics')
        values = tuple(uint32(v) for v in fields[2:])
        return ('event_timing' if fields[0] == 'EVENT_TIMING' else 'net_diag'), values

    if line.startswith(b'SAMPLE_CLOCK,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 5 or fields[1] != '1':
            raise ValueError('Invalid sample clock')
        return 'sample_clock', tuple(uint32(v) for v in fields[2:])
    if line.startswith(b'EVENT_SYNC,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 6 or fields[1] != '1' or fields[-1] not in ('DON', 'KA'):
            raise ValueError('Invalid synchronized event')
        epoch, ident, peak = (uint32(v) for v in fields[2:5])
        return fields[-1].lower(), PeakEvent(ident, peak, epoch)
    if line.startswith(b'PEAK_CONFIG,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 10:
            raise ValueError('Invalid peak configuration')
        values = tuple(uint32(v) for v in fields[1:])
        if values not in ((1,104,90000,40000,400,3,2,80,55),
                          (1,104,90000,40000,400,1,1,80,55)):
            raise ValueError('Unsupported peak configuration')
        keys = ('version','sample_rate_hz','start_mdps','drop_mdps','lookback_ms',
                'ratio_num','ratio_den','lockout_ms','dominance_percent')
        return 'trace_config', dict(detector='TAIKO_PEAK_V1', **dict(zip(keys, values)))
    if line.startswith(b'PEAK_TRACE,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 8:
            raise ValueError('Invalid peak trace')
        ms, onset, peak, axis, reason, height, opposite = (uint32(v) for v in fields[1:])
        if axis not in (1,2) or reason not in (1,2,3,4) or max(height,opposite)>2300000:
            raise ValueError('Invalid peak trace values')
        kind = axis if reason == 1 else 3
        return 'candidate_trace', dict(detector='TAIKO_PEAK_V1',board_ms=ms,stage=2,
            onset_ms=onset,decision_ms=ms,peak_ms=peak,kind=kind,gyro_kind=axis,
            accel_kind=0,trigger_mask=1,early_y=0,early_z=0,direction_ok=int(reason==1),
            clip_reason=0,candidate_cancelled=0,gap_cancelled=0,duplicate_peak=0,
            peak_reason=reason,peak_mdps=height,opposite_mdps=opposite,axis=axis)
    if line.startswith(b'TRACE_CONFIG,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) not in (5, 6, 7) or fields[1] != '1':
            raise ValueError('Invalid trace configuration')
        values = tuple(uint32(v) for v in fields[1:])
        if values[1] not in (52, 104) or values[2] != 200 or values[3] not in (0, 1) or (len(values) >= 5 and any(v not in (0, 1) for v in values[4:])):
            raise ValueError('Unsupported trace configuration')
        return 'trace_config', values
    if line.startswith(b'TRACE,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) not in (16, 17):
            raise ValueError('Invalid candidate trace')
        keys = ('board_ms', 'stage', 'onset_ms', 'decision_ms', 'peak_ms',
                'kind', 'gyro_kind', 'accel_kind', 'trigger_mask', 'early_y', 'early_z',
                'direction_ok', 'clip_reason', 'candidate_cancelled', 'gap_cancelled')
        values = [int(v) if i in (9, 10) else uint32(v) for i, v in enumerate(fields[1:])]
        if (values[1] not in (1, 2, 3) or any(v not in range(4) for v in values[5:9])
                or any(v not in (-1, 0, 1) for v in values[9:11])
                or values[11] not in (0, 1) or values[12] not in range(4)
                or any(v not in (0, 1) for v in values[13:])):
            raise ValueError('Invalid candidate trace fields')
        result = dict(zip(keys, values))
        result['duplicate_peak'] = values[15] if len(values) == 16 else 0
        return 'candidate_trace', result
    if line.startswith(b'BUILD,'):
        fields = line.decode('ascii').strip().split(',')
        if (len(fields) != 5 or fields[1] != '1' or fields[2] not in ('DEV', 'DEMO')
                or fields[3] not in ('LEFT', 'RIGHT') or not fields[4]
                or len(fields[4]) > 32
                or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_' for c in fields[4])):
            raise ValueError('Invalid firmware build identity')
        return 'build_info', tuple(fields[2:])
    if line.startswith(b'CLASSIFIER,'):
        if line.strip() not in (b'CLASSIFIER,TAIKO_GYRO_V1', b'CLASSIFIER,TAIKO_OR_V2', b'CLASSIFIER,TAIKO_DIRECTION_V3', b'CLASSIFIER,TAIKO_DIRECTION_V4', b'CLASSIFIER,TAIKO_PEAK_V1'):
            raise ValueError('Unknown gesture classifier')
        return 'classifier_info', line.decode('ascii').strip().split(',')[1]
    if line.startswith(b'DIRECTION,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 3 or any(v not in ('-1','0','1') for v in fields[1:]):
            raise ValueError('Invalid direction status')
        return 'direction_status', tuple(map(int,fields[1:]))
    if line.startswith(b'COUNTS,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 5:
            raise ValueError('Expected COUNTS,ms,don,ka,unknown')
        return 'gesture_counts', tuple(uint32(v) for v in fields[1:])
    if line.startswith(b'DIAG,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields)!=7:
            raise ValueError('Invalid diagnostics')
        values=tuple(uint32(v) for v in fields[1:])
        if values[-1]>3: raise ValueError('Invalid clip reason')
        return 'diagnostics', values
    if line.startswith(b'INFO,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields)!=5: raise ValueError('Invalid IMU configuration')
        info=(fields[1],*(uint32(v) for v in fields[2:]))
        if info not in SUPPORTED_CONFIGS: raise ValueError('Unsupported IMU configuration')
        return 'sensor_info', info
    if line.startswith(b'IMU,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 9:
            raise ValueError('Expected IMU,seq,ms,ax,ay,az,gx,gy,gz')
        row = (uint32(fields[1]), uint32(fields[2]), *map(int, fields[3:]))
        if not all(-32768 <= v <= 32767 for v in row[2:5]) or not all(-1146880 <= v <= 1146880 for v in row[5:]):
            raise ValueError('IMU value out of range')
        return 'imu', row
    if line.startswith((b'ACK,', b'ERR,', b'STATUS,')):
        fields = line.decode('ascii').strip().split(',')
        if fields[0] == 'ACK' and len(fields) == 5 and fields[2] == 'DIRECTION' and all(v in ('-1','0','1') for v in fields[3:]):
            return 'direction_ack', (uint32(fields[1]),int(fields[3]),int(fields[4]))
        if fields[0] == 'ACK' and len(fields) == 4 and fields[2] == 'MODE' and fields[3] in MODES:
            return 'mode_ack', (uint32(fields[1]), fields[3])
        if fields[0] == 'ERR' and len(fields) == 3 and fields[2] == 'BAD_COMMAND':
            return 'command_error', (uint32(fields[1]), fields[2])
        if fields[0] == 'STATUS' and len(fields) == 7 and fields[2] in MODES:
            return 'board_status', (uint32(fields[1]), fields[2], *(uint32(v) for v in fields[3:]))
        raise ValueError('Invalid control/status message')
    if line.startswith(b'EVENT,'):
        fields = line.decode('ascii').strip().split(',')
        if len(fields) != 4 or fields[3] not in ('SIGNIFICANT_MOTION', 'SWING', 'DON', 'KA'):
            raise ValueError('Invalid motion event')
        event_id, ms = map(int, fields[1:3])
        if not all(0 <= v <= 0xFFFFFFFF for v in (event_id, ms)):
            raise ValueError('Invalid event ID or time')
        kinds = {'SWING': 'swing', 'SIGNIFICANT_MOTION': 'motion', 'DON': 'don', 'KA': 'ka'}
        return kinds[fields[3]], (event_id, ms)
    return 'sample', parse_sample(line)


def receive(conn):
    command_id = 0
    buffer = bytearray()
    previous = None
    while True:
        chunk = conn.recv(4096)
        if not chunk:
            if buffer:
                print('Discarded incomplete final line.', flush=True)
            return
        buffer.extend(chunk)
        while b'\n' in buffer:
            line, _, rest = buffer.partition(b'\n')
            buffer = bytearray(rest)
            try:
                if len(line) > 256:
                    raise ValueError('Line too long')
                kind, value = parse_message(line)
            except (ValueError, UnicodeError) as exc:
                print(f'Invalid sample: {exc}', flush=True)
                continue
            if kind == 'board_status':
                command_id = command_id % 0xFFFFFFFF + 1
                conn.sendall(f'CMD,{command_id},GET_MODE\n'.encode('ascii'))
            if kind in ('motion', 'swing', 'don', 'ka'):
                ident, peak = value
                print(f'{kind.upper()}: event={ident} board_time={peak} ms', flush=True)
                continue
            if kind in ('build_info', 'recovery_stage', 'event_timing', 'net_diag', 'sample_clock', 'mode_ack', 'command_error', 'board_status', 'sensor_info', 'imu', 'classifier_info', 'gesture_counts', 'direction_status', 'direction_ack', 'diagnostics', 'trace_config', 'candidate_trace'):
                print(f'{kind.upper()}: {value}', flush=True)
                continue
            seq, ms, x, y, z = value
            if previous is not None and seq != ((previous + 1) & 0xFFFFFFFF):
                print(f'Sequence discontinuity: {previous} -> {seq}', flush=True)
            previous = seq
            print(f'DATA seq={seq:6d} t={ms:10d} ms | X={x:6d} Y={y:6d} Z={z:6d} mg', flush=True)
        if len(buffer) > 256:
            raise ValueError('Unterminated line too long; closing connection')


def serve(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind((host, port))
        server.listen(1)
        print(f'Listening on {host}:{port}. Start/reset the board.', flush=True)
        while True:
            conn, addr = server.accept()
            print(f'Connected: {addr}', flush=True)
            with conn:
                try:
                    receive(conn)
                except (OSError, ValueError) as exc:
                    print(f'Connection ended: {exc}', flush=True)
            print('Waiting for a new connection...', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=8002)
    args = parser.parse_args()
    try:
        serve(args.host, args.port)
    except KeyboardInterrupt:
        print('Stopped.')
    except OSError as exc:
        print(f'Cannot listen: {exc}. Check Wi-Fi IPv4 and whether another receiver is open.')
        raise SystemExit(1)
