#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "gesture_detector.h"

static uint32_t clock_ms;
static unsigned don, ka, unknown;
static unsigned last_cancel,last_cancelled;

static int replay_file(const char *filename) {
  FILE *file=fopen(filename,"r");
  if (!file) { perror(filename); return 1; }
  GestureDetector s; Gesture_Reset(&s); s.down_sign=-1; s.left_sign=1;
  char line[512];
  while (fgets(line,sizeof(line),file)) {
    unsigned long seq,ms,relative;
    int ax,ay,az; long gx,gy,gz;
    if (sscanf(line,"%lu,%lu,%lu,%d,%d,%d,%ld,%ld,%ld",&seq,&ms,&relative,&ax,&ay,&az,&gx,&gy,&gz)!=9) continue;
    int32_t raw[3]={(int32_t)gx,(int32_t)gy,(int32_t)gz};
    GestureDecision d;
    if (Gesture_Update(&s,(const int16_t[]){(int16_t)ax,(int16_t)ay,(int16_t)az},raw,(uint32_t)relative,&d)!=GESTURE_NONE)
      printf("%s,%lu,%lu,%lu\n",Gesture_Name(d.kind),(unsigned long)d.onset_ms,
             (unsigned long)d.decision_ms,(unsigned long)d.peak_ms);
  }
  fclose(file); return 0;
}
static GestureKind step(GestureDetector *s,int ay,int az,int gy,int gz) {
  int16_t a[3]={0,(int16_t)ay,(int16_t)az};
  int32_t g[3]={GESTURE_BIAS_X_MDPS,gy+GESTURE_BIAS_Y_MDPS,gz+GESTURE_BIAS_Z_MDPS};
  GestureDecision d;
  GestureKind k=Gesture_Update(s,a,g,clock_ms,&d); clock_ms+=20;
  if(d.cancel_reason) { last_cancel=d.cancel_reason; last_cancelled=d.candidate_cancelled; }
  if(k==GESTURE_DON) don++;
  if(k==GESTURE_KA) ka++;
  if(k==GESTURE_UNKNOWN) unknown++;
  return k;
}
static void pulse_scaled(GestureDetector *s,int axis,int sign,int gyro,int amplitude) {
  for(unsigned i=0;i<16;i++) step(s,0,1000,0,0);
  for(unsigned i=0;i<8;i++) {
    int amount=(i<4 ? sign : -sign)*amplitude;
    step(s,axis==1 ? amount : 0,axis==2 ? 1000+amount : 1000,
      gyro && axis==2 ? 180000 : 0,gyro && axis==1 ? 180000 : 0);
  }
  for(unsigned i=0;i<50;i++) step(s,0,1000,0,0);
}
static void pulse(GestureDetector *s,int axis,int sign,int gyro) { pulse_scaled(s,axis,sign,gyro,1500); }
int main(int argc,char **argv) {
  if ((argc==3 || argc==5) && !strcmp(argv[1],"--replay")) {
    /* Replay configuration represents a known calibration, not a physical direction claim. */
    return replay_file(argv[2]);
  }
  GestureDetector s; Gesture_Reset(&s); s.down_sign=-1; s.left_sign=-1;
  pulse(&s,2,-1,1); assert(don==1 && ka==0);
  pulse(&s,2,1,1); assert(don==1 && ka==0 && unknown>=1); /* gyro cannot bypass UP rejection */
  pulse(&s,1,-1,1); assert(don==1 && ka==1);
  pulse(&s,1,1,1); assert(don==1 && ka==1); /* RIGHT rejected */
  pulse(&s,2,-1,0); assert(don==2); /* no rotation requirement */
  Gesture_Reset(&s); pulse(&s,2,-1,0); assert(don==2); /* uncalibrated is disabled */
  Gesture_Reset(&s); s.down_sign=-1; s.left_sign=-1; clock_ms=UINT32_MAX-400U;
  pulse(&s,2,-1,1); assert(don==3); /* signed early history and tick wrap */
  for(unsigned i=0;i<16;i++) step(&s,0,1000,0,0);
  for(unsigned i=0;i<3;i++) step(&s,0,-500,180000,0);
  clock_ms+=500;
  step(&s,0,-500,180000,0);
  assert(!s.capturing && s.down_sign==-1 && s.left_sign==-1);
  step(&s,0,7990,0,0); assert(!s.capturing && s.down_sign==-1);
  assert(last_cancel==1);
  pulse_scaled(&s,2,-1,0,4500); assert(don==4); /* beyond old 4g guard, valid at 8g */
  for(unsigned i=0;i<16;i++) step(&s,0,1000,0,0);
  for(unsigned i=0;i<3;i++) step(&s,0,-500,180000,0);
  assert(s.capturing);
  step(&s,0,7990,0,0); assert(last_cancel==1 && last_cancelled==1);
  step(&s,0,1000,1140000,0); assert(last_cancel==2);
  step(&s,0,7990,1140000,0); assert(last_cancel==3);
  #if GESTURE_RECOVERY_ENABLED
  /* Recovery must meet BOTH the reduced quiet requirement and cooldown. */
  Gesture_Reset(&s); clock_ms=160; step(&s,0,1000,0,0);
  s.have_trigger=1; s.last_trigger_ms=0; s.armed=0; s.quiet=0;
  clock_ms=180;
  for(unsigned i=0;i<4;i++) { step(&s,0,1000,0,0); assert(!s.armed); }
  assert(s.quiet==4); /* 240 ms: enough quiet, still inside cooldown. */
  step(&s,0,1000,0,0); assert(s.armed); /* 260 ms, versus old 350 ms. */
  s.armed=0; s.quiet=0;
  for(unsigned i=0;i<3;i++) { step(&s,0,1000,0,0); assert(!s.armed); }
  step(&s,0,1000,30000,0); assert(!s.armed && !s.quiet); /* moving wrist resets quiet */
  for(unsigned i=0;i<3;i++) { step(&s,0,1000,0,0); assert(!s.armed); }
  step(&s,0,1000,0,0); assert(s.armed); /* exactly four quiet samples */
  s.armed=0; s.quiet=0;
  step(&s,0,1300,0,0); assert(!s.armed && !s.quiet); /* acceleration also blocks recovery */
  puts("Recovery C: 250ms onset cooldown and 4 quiet samples; gyro/acceleration motion blocks recovery");
  #else
  /* No quiet samples, cooldown not elapsed: still able to start a candidate. */
  Gesture_Reset(&s); clock_ms=0; step(&s,0,1000,0,0);
  s.have_trigger=1; s.last_trigger_ms=clock_ms; s.armed=0; s.quiet=0;
  step(&s,0,1000,180000,0);
  step(&s,0,1000,180000,0);
  assert(s.capturing && s.quiet==0 && clock_ms-s.last_trigger_ms<250);
  unsigned before=unknown;
  for(unsigned i=0;i<30;i++) step(&s,0,1000,180000,0);
  assert(unknown>=before+2); /* continuous motion can retrigger without quiet */
  puts("Recovery OFF C: no quiet/cooldown gate; sustained signal retriggers after analysis window");
  #endif
  puts("Direction C: calibrated DOWN/LEFT accepted; UP/RIGHT, uncalibrated and gyro bypass rejected; zero rotation, gap, clipping and tick wrap passed");
  return 0;
}
