"""Exercise actual main.c queue/command/heartbeat functions with host-side I/O mocks.

Run from any directory: python SwingDetection/tests/verify_demo_profile.py
Requires gcc on PATH. No board, credentials or recordings are needed.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
app = root / 'firmware/Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server'
source = (app / 'Src/main.c').read_text(encoding='utf-8')
functions = source[source.index('static uint32_t net_send_calls'):source.index('extern  SPI_HandleTypeDef hspi;')]
prefix = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include "peak_detector.h"
#include "mode_control.h"
#include "build_profile.h"
#define WIFI_WRITE_TIMEOUT 200
#define WIFI_STATUS_OK 0
typedef int WIFI_Status_t;
static uint32_t tick;
static int fail_send, gap_result, serial_calls;
static char wire[65536];
static size_t wire_used;
static void serial(const char *format,...) { (void)format; serial_calls++; }
#define TERMOUT(...) serial(__VA_ARGS__)
#if SWING_DEMO_BUILD
#define DETAILOUT(...) ((void)0)
#else
#define DETAILOUT(...) TERMOUT(__VA_ARGS__)
#endif
static uint32_t HAL_GetTick(void) { return tick; }
static void HAL_Delay(uint32_t ms) { tick+=ms; }
static int SwingStream_Poll(void (*callback)(uint32_t,uint32_t,const int16_t*,const int32_t*,const GestureDecision*,uint32_t)) {
  (void)callback; return gap_result;
}
static int SwingStream_GetClock(uint32_t *epoch,uint32_t *hal,uint32_t *sample) {
  *epoch=7; *hal=tick; *sample=tick; return 1;
}
static void SwingStream_SetDirections(int8_t down,int8_t left) { (void)down;(void)left; }
static void SwingStream_GetDirections(int8_t *down,int8_t *left) { *down=0;*left=0; }
static int WIFI_SendData(int socket,const uint8_t *data,uint16_t length,uint16_t *sent,uint16_t timeout) {
  (void)socket;(void)timeout;
  if(fail_send) { *sent=0;return -1; }
  assert(wire_used+length<sizeof(wire));
  memcpy(wire+wire_used,data,length);wire_used+=length;wire[wire_used]=0;
  *sent=length;return 0;
}
static int WIFI_ReceiveData(int socket,uint8_t *data,uint16_t size,uint16_t *received,uint16_t timeout) {
  (void)socket;(void)data;(void)size;(void)timeout;*received=0;return 0;
}
'''
checks = r'''
int main(void) {
  int16_t accel[3]={0,0,1000}; int32_t gyro[3]={0,0,0};
  GestureDecision decision={0};
  puts(SWING_BUILD_RECORD);
  for(unsigned i=0;i<300;i++) QueueSample(i,i*10,accel,gyro,&decision,0);
#if SWING_DEMO_BUILD
  assert(stream_mode==MODE_EVENT_ONLY && sn==0 && data_dropped==0);
#else
  assert(stream_mode==MODE_DEBUG && sn==256 && data_dropped==44);
#endif
  assert(HandleCommand("CMD,1,SET_MODE,DEBUG"));
#if SWING_DEMO_BUILD
  assert(stream_mode==MODE_EVENT_ONLY);
  assert(strstr(wire,"ACK,1,MODE,EVENT_ONLY\n"));
#else
  assert(stream_mode==MODE_DEBUG);
#endif
  assert(HandleCommand("CMD,2,SET_MODE,EVENT_ONLY"));
  assert(sn==0 && stream_mode==MODE_EVENT_ONLY);
  decision.cancel_reason=3;decision.candidate_cancelled=1;
  QueueSample(301,3010,accel,gyro,&decision,0);
  assert(accel_clip_samples==1 && gyro_clip_samples==1 && clip_cancelled==1);
  decision=(GestureDecision){0};decision.kind=GESTURE_DON;
  decision.peak_ms=3000;decision.decision_ms=3020;
  int before=serial_calls;
  QueueSample(302,3020,accel,gyro,&decision,1);
  assert(en==1 && don_total==1 && gesture_total==1);
#if SWING_DEMO_BUILD
  assert(serial_calls==before);
#else
  assert(serial_calls>before);
#endif
  fail_send=1; assert(!FlushQueues());assert(en==1);
  fail_send=0; assert(FlushQueues());assert(en==0);
  assert(strstr(wire,"EVENT_SYNC,1,7,1,3000,DON\n"));
#if SWING_DEMO_BUILD
  assert(!strstr(wire,"EVENT_TIMING,"));
#else
  assert(strstr(wire,"EVENT_TIMING,"));
#endif
  decision.kind=GESTURE_KA;
  for(unsigned i=0;i<65;i++) QueueSample(i,4000+i,accel,gyro,&decision,i+2);
  assert(en==64 && events_dropped==1 && ka_total==65);
  assert(FlushQueues()); assert(en==0);
  gap_result=-2;ServiceSamples();gap_result=0;assert(sample_gaps==1);
  tick=1000; assert(SendHeartbeat());
  unsigned calls=net_send_calls;
  tick=5000; assert(SendHeartbeat());
#if SWING_DEMO_BUILD
  assert(net_send_calls==calls+1);
#else
  assert(net_send_calls>calls+1);
#endif
  assert(strstr(wire,"STATUS,") && strstr(wire,"SAMPLE_CLOCK,1,7,"));
  assert(strstr(wire,"COUNTS,") && strstr(wire,"DIAG,"));
  assert(!strstr(wire,"IMU,"));
#if SWING_DEMO_BUILD
  assert(!strstr(wire,"NET_DIAG,") && !strstr(wire,"DIRECTION,"));
#else
  assert(strstr(wire,"NET_DIAG,") && strstr(wire,"DIRECTION,"));
#endif
  assert(HandleCommand("CMD,3,GET_MODE"));assert(last_host_command==5000);
  assert(HandleCommand("nonsense"));assert(strstr(wire,"ERR,0,BAD_COMMAND"));
  recovery_attempt++;RecoveryDelay();assert(tick>=8000);assert(PollCommands());
  /* Maximum-width counters must still fit the heartbeat batch. */
  tick=UINT32_MAX;gesture_total=data_dropped=events_dropped=sample_gaps=UINT32_MAX;
  don_total=ka_total=unknown_total=accel_clip_samples=gyro_clip_samples=clip_cancelled=last_clip_ms=UINT32_MAX;
  last_clip_reason=3;assert(SendHeartbeat());
  puts(wire);
}
'''

sys.path.insert(0, str(root / 'host'))
from tcp_server import parse_message

with tempfile.TemporaryDirectory(prefix='swing-demo-') as temp:
    harness = Path(temp) / 'profile.c'
    harness.write_text(prefix + functions + checks, encoding='utf-8')
    for demo in (0, 1):
        for hand in ('LEFT', 'RIGHT'):
            exe = Path(temp) / f'{demo}_{hand}.exe'
            subprocess.run(['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            f'-DSWING_DEMO_BUILD={demo}', f'-DBOARD_HAND_{hand}',
                            '-I'+str(app / 'Inc'), str(harness), '-o', str(exe)], check=True)
            output = subprocess.check_output([str(exe)], text=True)
            for line in output.splitlines():
                if line:
                    parse_message(line.encode('ascii'))
            print(f'{"DEMO" if demo else "DEV"}_{hand}: queue, retry, overflow, clip/gap counters, commands, heartbeat and wire parsing passed')
    for hand in ('LEFT', 'RIGHT'):
        for test in ('test_peak_detector', 'test_hand_polarity', 'test_imu_peak_stream', 'test_sample_clock'):
            # Historical core/FIFO fixtures use right-hand GZ waveforms explicitly.
            # Left-hand sign behavior has its own mirrored-input fixture.
            if hand == 'LEFT' and test != 'test_hand_polarity':
                continue
            results = []
            for demo in (0, 1):
                exe = Path(temp) / f'{test}_{demo}_{hand}.exe'
                command = ['gcc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                           f'-DSWING_DEMO_BUILD={demo}', f'-DBOARD_HAND_{hand}',
                           '-I'+str(root/'tests/mocks'), '-I'+str(app/'Inc'),
                           str(root/'tests'/f'{test}.c')]
                if test in ('test_imu_peak_stream', 'test_sample_clock'):
                    command.append(str(app/'STM32CubeIDE/Application/User/swing_stream.c'))
                subprocess.run(command+['-o', str(exe)], check=True)
                results.append(subprocess.check_output([str(exe)], text=True))
            assert results[0] == results[1], (hand, test)
            print(f'{hand} {test}: DEV/DEMO both passed with matching output')
