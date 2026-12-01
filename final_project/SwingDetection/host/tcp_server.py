"""Receive newline-delimited Lab2 acceleration samples over TCP."""
import argparse
import socket
from sensor_config import SUPPORTED_CONFIGS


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
    if line.startswith(b'CLASSIFIER,'):
        if line.strip() not in (b'CLASSIFIER,TAIKO_GYRO_V1', b'CLASSIFIER,TAIKO_OR_V2', b'CLASSIFIER,TAIKO_DIRECTION_V3', b'CLASSIFIER,TAIKO_DIRECTION_V4'):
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
            if kind in ('motion', 'swing', 'don', 'ka'):
                print(f'{kind.upper()}: event={value[0]} board_time={value[1]} ms', flush=True)
                continue
            if kind in ('mode_ack', 'command_error', 'board_status', 'sensor_info', 'imu', 'classifier_info', 'gesture_counts', 'direction_status', 'direction_ack', 'diagnostics'):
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
