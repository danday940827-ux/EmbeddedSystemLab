#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "peak_detector.h"

static void dump(const GestureDecision *d,unsigned long ms,int detailed) {
  if (detailed) {
    for (unsigned i=0;i<d->peak_trace_count;i++) {
      const PeakTrace *t=&d->peak_traces[i];
      printf("%lu,%lu,%lu,%u,%u,%ld,%ld\n",ms,(unsigned long)t->onset_ms,
        (unsigned long)t->peak_ms,(unsigned)t->axis,(unsigned)t->reason,
        (long)t->peak_mdps,(long)t->opposite_mdps);
    }
  } else if (d->kind==GESTURE_DON || d->kind==GESTURE_KA) {
    printf("%s,%lu,%lu,%lu\n",Gesture_Name(d->kind),(unsigned long)d->onset_ms,
      (unsigned long)d->decision_ms,(unsigned long)d->peak_ms);
  }
}
static void step(PeakDetector *s,uint32_t ms,int32_t gy,int32_t gz,GestureDecision *d) {
  int16_t accel[3]={0,0,1000};
  int32_t raw[3]={GESTURE_BIAS_X_MDPS,gy+GESTURE_BIAS_Y_MDPS,gz+GESTURE_BIAS_Z_MDPS};
  Peak_Update(s,accel,raw,ms,d);
}
int main(int argc,char **argv) {
  if (argc>=3) {
    FILE *file=fopen(argv[2],"r");if (!file) return 1;
    PeakDetector s;Peak_Reset(&s);char line[512];
    while (fgets(line,sizeof(line),file)) {
      unsigned long seq,ms,relative;int ax,ay,az;long gx,gy,gz;
      if (sscanf(line,"%lu,%lu,%lu,%d,%d,%d,%ld,%ld,%ld",&seq,&ms,&relative,&ax,&ay,&az,&gx,&gy,&gz)!=9) continue;
      int16_t a[3]={(int16_t)ax,(int16_t)ay,(int16_t)az};
      int32_t raw[3]={(int32_t)gx,(int32_t)gy,(int32_t)gz};GestureDecision d;
      Peak_Update(&s,a,raw,(uint32_t)relative,&d);dump(&d,relative,!strcmp(argv[1],"--trace"));
    }
    fclose(file);return 0;
  }
  PeakDetector s;GestureDecision d;Peak_Reset(&s);
  step(&s,0,0,0,&d);step(&s,10,100000,0,&d);step(&s,20,300000,0,&d);
  step(&s,30,240000,0,&d);assert(d.kind==GESTURE_DON && d.peak_ms==20 && d.decision_ms==30);
  Peak_Reset(&s);
  step(&s,0,0,0,&d);step(&s,10,0,-300000,&d);step(&s,20,0,0,&d);
  step(&s,30,0,100000,&d);step(&s,40,0,50000,&d);
  assert(d.kind==GESTURE_UNKNOWN && d.peak_traces[0].reason==2 && !s.have_peak);
  step(&s,50,100000,0,&d);step(&s,60,300000,0,&d);step(&s,70,200000,0,&d);
  assert(d.kind==GESTURE_DON); /* rejected KA did not consume protection */
  Peak_Reset(&s);
  step(&s,UINT32_MAX-20,0,0,&d);step(&s,UINT32_MAX-10,100000,0,&d);
  step(&s,UINT32_MAX,300000,0,&d);step(&s,9,200000,0,&d);
  assert(d.kind==GESTURE_DON && d.peak_ms==UINT32_MAX);
  Peak_Reset(&s);step(&s,0,0,0,&d);step(&s,10,100000,0,&d);step(&s,20,300000,0,&d);
  step(&s,250,200000,0,&d);assert(d.kind==GESTURE_NONE); /* gap breaks evidence */
  /* Same 1.394 lobe ratio as the observed missed KA: only the relaxed profile accepts. */
  Peak_Reset(&s);step(&s,0,0,0,&d);step(&s,10,0,-258440,&d);
  step(&s,20,0,0,&d);step(&s,30,0,360395,&d);step(&s,40,0,300000,&d);
#if SWING_PEAK_RATIO_PROFILE == 1
  assert(d.kind==GESTURE_KA && d.peak_traces[0].reason==1 && s.have_peak);
#else
  assert(d.kind==GESTURE_UNKNOWN && d.peak_traces[0].reason==2 && !s.have_peak);
#endif
  /* Equality is accepted; one mdps below the selected rational boundary is rejected. */
  const int32_t boundary=100000L*PEAK_RATIO_NUM/PEAK_RATIO_DEN;
  for (int below=0;below<=1;below++) {
    Peak_Reset(&s);step(&s,0,0,0,&d);step(&s,10,0,-100000,&d);
    step(&s,20,0,0,&d);step(&s,30,0,boundary-below,&d);step(&s,40,0,boundary-below-50000,&d);
    assert(d.peak_trace_count==1 && d.peak_traces[0].reason==(below ? 2 : 1));
  }
  puts("Peak V1: accepted peaks, rejected cross-axis lockout, gap reset and uint32 wrap passed");
  return 0;
}
