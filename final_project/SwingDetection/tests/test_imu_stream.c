#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "swing_stream.h"
static uint8_t regs[256], overrun, pattern;
static uint32_t tick;
static int16_t fifo[2400];
static unsigned words, pos, calls, dons, kas;
uint32_t HAL_GetTick(void) { return tick; }
void HAL_Delay(uint32_t ms) { tick+=ms; }
void SENSOR_IO_Write(uint8_t addr,uint8_t reg,uint8_t value) {
  (void)addr; regs[reg]=value;
  if (reg==0x0A && value==0) { pos=words=0; overrun=pattern=0; }
}
int SENSOR_IO_ReadMultiple(uint8_t addr,uint8_t reg,uint8_t *data,uint16_t n) {
  (void)addr;
  if (reg==0x3A) {
    assert(n==4);
    unsigned left=words-pos;
    data[0]=(uint8_t)left; data[1]=(uint8_t)((left>>8)|overrun); data[2]=pattern; data[3]=0;
  } else if (reg==0x3E) {
    assert(n==2 && pos<words);
    uint16_t value=(uint16_t)fifo[pos++]; data[0]=(uint8_t)value; data[1]=(uint8_t)(value>>8);
  } else { assert(n==1); data[0]=regs[reg]; }
  return 0;
}
static void sample(uint32_t seq,uint32_t ms,const int16_t *acc,const int32_t *gyro,const GestureDecision *decision,uint32_t id) {
  if (calls==0) {
    assert(seq==0 && ms==119 && decision->kind==GESTURE_NONE && id==0);
    assert(gyro[0]==3500 && gyro[1]==-7000 && gyro[2]==10500);
  }
  if (decision->kind==GESTURE_DON) { dons++; assert(id==1); }
  if (decision->kind==GESTURE_KA) { kas++; assert(id==2); }
  if(calls==0) assert(acc[0]==1000 && acc[1]==-1000 && acc[2]==0);
  calls++;
}
static void frames(int16_t gy,int16_t gz,unsigned n) {
  while (n--) {
    const int16_t v[6]={0,gy,gz,4099,gz ? 2050 : -4099,gy ? 6150 : 0};
    memcpy(fifo+words,v,sizeof(v)); words+=6;
  }
}
int main(void) {
  SwingStream_SetDirections(1,1);
  assert(SwingStream_Init());
  assert(regs[0x10]==0x4C && regs[0x11]==0x48 && regs[0x08]==9 && regs[0x0A]==0x26);
  const int16_t pair[6]={100,-200,300,4099,-4099,0};
  memcpy(fifo,pair,sizeof(pair)); memcpy(fifo+6,pair,sizeof(pair)); words=12;
  assert(SwingStream_Poll(sample)==2 && calls==1); /* first pair discarded */
  assert(SwingStream_Poll(sample)==0);
  words=pos=0;
  frames(0,0,24); frames(5000,0,12); frames(0,0,90);
  frames(0,5000,16); frames(0,0,80);
  assert(SwingStream_Poll(sample)==222 && dons==1 && kas==1 && calls==223);
  overrun=0x40;
  assert(SwingStream_Poll(sample)==-2 && calls==223);
  words=6; pos=0; pattern=3;
  assert(SwingStream_Poll(sample)==-2 && calls==223);
  puts("IMU stream: units, ordering, DON/KA callbacks and IDs, startup discard, overflow/alignment reset passed");
  return 0;
}
