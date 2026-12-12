/* Reuse the FIFO mock; independently exercise the new stream dispatch. */
#define main LegacyStreamMain
#include "test_imu_stream.c"
#undef main
static unsigned peak_calls,peak_dons,peak_kas,peak_traces;
static void peak_sample(uint32_t seq,uint32_t ms,const int16_t *acc,const int32_t *gyro,
                        const GestureDecision *decision,uint32_t id) {
  if (!peak_calls) {
    assert(seq==0 && ms==119 && acc[0]==1000 && gyro[0]==3500);
  }
  if (decision->kind==GESTURE_DON) { peak_dons++;assert(id==1); }
  if (decision->kind==GESTURE_KA) { peak_kas++;assert(id==2); }
  peak_traces+=decision->peak_trace_count;
  peak_calls++;
}
int main(void) {
  /* No legacy acceleration-direction calibration is required for fixed gyro axes. */
  SwingStream_SetDirections(0,0);assert(SwingStream_Init());
  const int16_t pair[6]={100,-200,300,4099,-4099,0};
  memcpy(fifo,pair,sizeof(pair));memcpy(fifo+6,pair,sizeof(pair));words=12;
  assert(SwingStream_Poll(peak_sample)==2 && peak_calls==1);
  words=pos=0;
  frames(0,0,12);frames(5000,0,4);frames(0,0,12);
  frames(0,5000,4);frames(0,0,12);
  assert(SwingStream_Poll(peak_sample)==44);
  assert(peak_dons==1 && peak_kas==1 && peak_traces>=2 && peak_calls==45);
  overrun=0x40;assert(SwingStream_Poll(peak_sample)==-2);
  puts("Peak stream: 104Hz timing, fixed gyro axes, event IDs, diagnostics and FIFO reset passed");
  return 0;
}
