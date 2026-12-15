#include "main.h"
#include "stm32l475e_iot01_accelero.h"
#include "swing_stream.h"
#include "detector_config.h"
#include "peak_detector.h"
#include <string.h>
#define ADDR LSM6DSL_ACC_GYRO_I2C_ADDRESS_LOW
#if SWING_USE_PEAK_V1
static PeakDetector detector;
#define Stream_Reset() Peak_Reset(&detector)
#else
static GestureDetector detector;
#define Stream_Reset() Gesture_Reset(&detector)
#endif
static int8_t down_sign,left_sign;
void SwingStream_SetDirections(int8_t down,int8_t left) {
  down_sign=down; left_sign=left; Stream_Reset();
#if !SWING_USE_PEAK_V1
  detector.down_sign=down; detector.left_sign=left;
#endif
}
void SwingStream_GetDirections(int8_t *down,int8_t *left) { *down=down_sign; *left=left_sign; }
static uint32_t origin, index_, seq, event_id;
static uint32_t clock_epoch, clock_tick, clock_sample;
static uint8_t clock_ready;
int SwingStream_GetClock(uint32_t *epoch,uint32_t *tick_ms,uint32_t *sample_ms) {
  *epoch=clock_epoch; *tick_ms=clock_tick; *sample_ms=clock_sample;
  return clock_ready;
}
static uint8_t discard;
static int read_regs(uint8_t reg, uint8_t *data, uint16_t n) {
  return SENSOR_IO_ReadMultiple(ADDR,reg,data,n)==HAL_OK;
}
static int write_reg(uint8_t reg, uint8_t value) {
  uint8_t check=0; SENSOR_IO_Write(ADDR,reg,value);
  return read_regs(reg,&check,1) && check==value;
}
int SwingStream_Init(void) {
  /* Six axes at 104 Hz: gyro +/-1000 dps, accel +/-8 g. Gyro XYZ precedes accel XYZ. */
  if (!write_reg(0x0D,0) || !write_reg(0x0E,0) ||
      !write_reg(0x0A,0) || !write_reg(0x10,0x4C) ||
      !write_reg(0x11,0x48) || !write_reg(0x06,0) ||
      !write_reg(0x07,0) || !write_reg(0x08,0x09) ||
      !write_reg(0x09,0)) return 0;
  HAL_Delay(100); /* Let gyro settle before starting the joint FIFO pattern. */
  if (!write_reg(0x0A,0x26)) return 0;
  origin=HAL_GetTick(); index_=0; discard=1;
  clock_epoch++; clock_ready=0;
  Stream_Reset();
#if !SWING_USE_PEAK_V1
  detector.down_sign=down_sign; detector.left_sign=left_sign;
#endif
  return 1;
}
int SwingStream_Poll(void (*sample)(uint32_t,uint32_t,const int16_t *,const int32_t *,const GestureDecision *,uint32_t)) {
  uint8_t status[4];
  if (!read_regs(0x3A,status,4)) return -1;
  uint32_t snapshot_tick=HAL_GetTick();
  if (status[1]&0x40) { /* FIFO overrun: do not invent samples or continuity. */
    seq++; return SwingStream_Init() ? -2 : -1;
  }
  unsigned words=((unsigned)(status[1]&7)<<8)|status[0];
  unsigned count=words/6;
  unsigned pattern=status[2]|((unsigned)(status[3]&3)<<8);
  if (count && pattern!=0) { seq++; return SwingStream_Init() ? -2 : -1; }
  if (count) {
    /* Timestamp the newest complete frame in this FIFO snapshot, before draining.
     * This pairs the sample-count clock with HAL time without changing detection.
     * A <1 sample age / I2C status-read bias remains and is calibrated on the host.
     */
    clock_tick=snapshot_tick;
    clock_sample=origin+(uint32_t)(((uint64_t)(index_+count)*1000U)/104U);
    clock_ready=1;
  }
  for (unsigned i=0;i<count;i++) {
    int16_t xyz[3]; int32_t gyro[3];
    for (int axis=0;axis<6;axis++) {
      uint8_t b[2];
      if (!read_regs(0x3E,b,2)) {
        seq++; SwingStream_Init(); return -1;
      }
      int16_t raw=(int16_t)((uint16_t)b[0]|((uint16_t)b[1]<<8));
      if (axis<3) gyro[axis]=(int32_t)raw*35; /* +/-1000 dps: 35 mdps/LSB */
      else xyz[axis-3]=(int16_t)(((int32_t)raw*244)/1000);
    }
    uint32_t ms=origin+(uint32_t)(((uint64_t)++index_*1000U)/104U);
    if (discard) { discard=0; continue; }
    GestureDecision decision;
    #if SWING_USE_PEAK_V1
    GestureKind kind=Peak_Update(&detector,xyz,gyro,ms,&decision);
#else
    GestureKind kind=Gesture_Update(&detector,xyz,gyro,ms,&decision);
#endif
    if (kind==GESTURE_DON || kind==GESTURE_KA) event_id++;
    sample(seq++,ms,xyz,gyro,&decision,event_id);
  }
  return (int)count;
}
