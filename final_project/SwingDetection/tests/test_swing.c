#include <assert.h>
#include <stdio.h>
#include "swing_detector.h"
static uint32_t t;
static int feed(SwingDetector *s,int x,int y,int z,unsigned n) {
  int events=0;
  while(n--) { int16_t v[3]={(int16_t)x,(int16_t)y,(int16_t)z}; events+=Swing_Update(s,v,t);t+=20; }
  return events;
}
int main(void) {
  SwingDetector s={0};
  assert(feed(&s,0,0,1000,100)==0);
  assert(feed(&s,100,0,1000,10)==0);
  assert(feed(&s,1800,0,1000,1)==1);
  /* Ongoing shaking never provides 250 ms of quiet. */
  int count=0;
  for(int i=0;i<100;i++) count+=feed(&s,i%2?1800:-1800,0,1000,1);
  assert(count==0);
  assert(feed(&s,0,0,1000,100)==0);
  assert(feed(&s,0,-1800,1000,1)==1);
  assert(feed(&s,0,1800,1000,1)==0);
  assert(feed(&s,0,0,1000,100)==0);
  assert(feed(&s,0,0,-1800,1)==1);
  /* Startup while moving must not emit a swing. */
  s=(SwingDetector){0};
  assert(feed(&s,1800,0,0,1)==0);
  assert(feed(&s,-1800,0,0,1)==0);
  /* Unsigned timing across HAL tick rollover. */
  s=(SwingDetector){0}; t=0xFFFFFE00U;
  assert(feed(&s,0,0,1000,100)==0);
  assert(feed(&s,-1800,0,1000,1)==1);
  puts("Swing detector: static/noise, XYZ, sustained shaking, recovery, cooldown, startup, tick wrap passed");
}
