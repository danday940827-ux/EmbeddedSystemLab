#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "gesture_detector.h"

static uint32_t clock_ms;
static unsigned don, ka, unknown;
static void feed(GestureDetector *s,int x,int y,int z,unsigned n) {
  while (n--) {
    int32_t raw[3]={x+GESTURE_BIAS_X_MDPS,y+GESTURE_BIAS_Y_MDPS,z+GESTURE_BIAS_Z_MDPS};
    GestureDecision d;
    GestureKind kind=Gesture_Update(s,raw,clock_ms,&d);
    if (kind==GESTURE_DON) don++;
    if (kind==GESTURE_KA) ka++;
    if (kind==GESTURE_UNKNOWN) unknown++;
    if (kind!=GESTURE_NONE) {
      assert((uint32_t)(d.decision_ms-d.onset_ms)>=200U);
      assert((uint32_t)(d.decision_ms-d.peak_ms)<300U);
    }
    clock_ms+=20;
  }
}
static int replay_file(const char *filename) {
  FILE *file=fopen(filename,"r");
  if (!file) { perror(filename); return 1; }
  GestureDetector s; Gesture_Reset(&s);
  char line[512];
  while (fgets(line,sizeof(line),file)) {
    unsigned long seq,ms,relative;
    int ax,ay,az; long gx,gy,gz;
    if (sscanf(line,"%lu,%lu,%lu,%d,%d,%d,%ld,%ld,%ld",&seq,&ms,&relative,&ax,&ay,&az,&gx,&gy,&gz)!=9) continue;
    int32_t raw[3]={(int32_t)gx,(int32_t)gy,(int32_t)gz};
    GestureDecision d;
    if (Gesture_Update(&s,raw,(uint32_t)relative,&d)!=GESTURE_NONE)
      printf("%s,%lu,%lu,%lu\n",Gesture_Name(d.kind),(unsigned long)d.onset_ms,
             (unsigned long)d.decision_ms,(unsigned long)d.peak_ms);
  }
  fclose(file); return 0;
}
int main(int argc,char **argv) {
  if (argc==3 && !strcmp(argv[1],"--replay")) return replay_file(argv[2]);
  GestureDetector s; Gesture_Reset(&s);
  feed(&s,0,0,0,12);
  feed(&s,0,180000,0,8); feed(&s,0,-160000,0,8); feed(&s,0,0,0,20);
  assert(don==1 && ka==0);
  feed(&s,0,0,180000,16); feed(&s,0,0,0,20);
  assert(don==1 && ka==1);
  feed(&s,180000,0,0,16); feed(&s,0,0,0,20);
  feed(&s,0,-180000,0,16); feed(&s,0,0,0,20);
  assert(don==1 && ka==1 && unknown==2);
  /* Millisecond counter wrap preserves the window and recovery arithmetic. */
  Gesture_Reset(&s); clock_ms=UINT32_MAX-400U;
  feed(&s,0,0,0,12); feed(&s,0,180000,0,16); feed(&s,0,0,0,20);
  assert(don==2);
  /* A gap mid-candidate must not complete a gesture across missing data. */
  Gesture_Reset(&s); feed(&s,0,0,0,12); feed(&s,0,180000,0,3);
  clock_ms+=500; feed(&s,0,180000,0,16); assert(don==2);
  /* Gyro clipping invalidates the candidate and requires quiet recovery. */
  Gesture_Reset(&s); feed(&s,0,0,0,12); feed(&s,0,180000,0,3);
  feed(&s,0,1140000,0,1); feed(&s,0,180000,0,16); assert(don==2);
  /* No periodic triggers while continuously shaking without quiet. */
  Gesture_Reset(&s); feed(&s,0,0,0,12);
  for (unsigned i=0;i<100;i++) feed(&s,0,i%2 ? 180000 : -160000,0,1);
  assert(don==3);
  puts("Gesture C: DON/KA, rebound, UNKNOWN, sustained motion, gap, clipping and tick wrap passed");
  return 0;
}
