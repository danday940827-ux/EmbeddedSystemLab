#include <assert.h>
#include <stdio.h>
#include "peak_detector.h"
static GestureKind pulse(int axis,int sign) {
  PeakDetector detector; Peak_Reset(&detector);
  const int32_t wave[]={0,60000,160000,90000,0};
  GestureKind accepted=GESTURE_NONE;
  for (unsigned i=0;i<5;i++) {
    int16_t accel[3]={0,0,1000};
    int32_t raw[3]={GESTURE_BIAS_X_MDPS,GESTURE_BIAS_Y_MDPS,GESTURE_BIAS_Z_MDPS};
    raw[axis]+=sign*wave[i];
    int32_t original=raw[axis];
    GestureDecision decision;
    GestureKind result=Peak_Update(&detector,accel,raw,10+i*10,&decision);
    assert(raw[axis]==original);
    if(result!=GESTURE_NONE) accepted=result;
  }
  return accepted;
}
int main(void) {
  assert(pulse(1,1)==GESTURE_DON);
  assert(pulse(1,-1)==GESTURE_NONE);
#ifdef BOARD_HAND_LEFT
  assert(pulse(2,-1)==GESTURE_KA);
  assert(pulse(2,1)==GESTURE_NONE);
#else
  assert(pulse(2,1)==GESTURE_KA);
  assert(pulse(2,-1)==GESTURE_NONE);
#endif
  puts("hand polarity and raw preservation OK");
}
