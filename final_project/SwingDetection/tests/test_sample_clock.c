#define main LegacyStreamMain
#include "test_imu_stream.c"
#undef main
static void ignore_sample(uint32_t seq,uint32_t ms,const int16_t *a,const int32_t *g,const GestureDecision *d,uint32_t id) {
  (void)seq;(void)ms;(void)a;(void)g;(void)d;(void)id;
}
int main(void) {
  uint32_t epoch,observed,nominal,old_epoch;
  assert(SwingStream_Init());
  assert(!SwingStream_GetClock(&epoch,&observed,&nominal));
  old_epoch=epoch;
  frames(0,0,2);tick=120;
  assert(SwingStream_Poll(ignore_sample)==2);
  assert(SwingStream_GetClock(&epoch,&observed,&nominal));
  assert(epoch==old_epoch && observed==120 && nominal==119);
  /* HAL and nominal sample clocks intentionally diverge: do not alter detector time. */
  words=pos=0;frames(0,0,104);tick=1150;
  assert(SwingStream_Poll(ignore_sample)==104);
  assert(SwingStream_GetClock(&epoch,&observed,&nominal));
  assert(observed==1150 && nominal==1119);
  overrun=0x40;assert(SwingStream_Poll(ignore_sample)==-2);
  assert(!SwingStream_GetClock(&epoch,&observed,&nominal) && epoch!=old_epoch);
  puts("Sample clock: paired FIFO snapshot, independent HAL drift, reset epoch passed");
}
