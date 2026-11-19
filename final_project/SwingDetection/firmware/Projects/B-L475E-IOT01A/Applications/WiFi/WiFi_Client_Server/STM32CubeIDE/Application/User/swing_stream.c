#include "main.h"
#include "stm32l475e_iot01_accelero.h"
#include "swing_stream.h"
#include "swing_detector.h"
#include <string.h>
#define ADDR LSM6DSL_ACC_GYRO_I2C_ADDRESS_LOW
static SwingDetector detector;
static uint32_t origin, index_, seq, event_id;
static uint8_t discard;
static int read_regs(uint8_t reg, uint8_t *data, uint16_t n) {
  return SENSOR_IO_ReadMultiple(ADDR,reg,data,n)==HAL_OK;
}
static int write_reg(uint8_t reg, uint8_t value) {
  uint8_t check=0; SENSOR_IO_Write(ADDR,reg,value);
  return read_regs(reg,&check,1) && check==value;
}
int SwingStream_Init(void) {
  /* Accel-only, no decimation, 52 Hz continuous FIFO. Disable motion IRQ. */
  if (!write_reg(0x0D,0) || !write_reg(0x0E,0) ||
      !write_reg(0x0A,0) || !write_reg(0x06,0) ||
      !write_reg(0x07,0) || !write_reg(0x08,1) ||
      !write_reg(0x09,0) || !write_reg(0x0A,0x1E)) return 0;
  origin=HAL_GetTick(); index_=0; discard=1;
  memset(&detector,0,sizeof(detector));
  return 1;
}
int SwingStream_Poll(void (*sample)(uint32_t,uint32_t,const int16_t *,int,uint32_t)) {
  uint8_t status[2];
  if (!read_regs(0x3A,status,2)) return -1;
  if (status[1]&0x40) { /* FIFO overrun: do not invent samples or continuity. */
    seq++; return SwingStream_Init() ? -2 : -1;
  }
  unsigned words=((unsigned)(status[1]&15)<<8)|status[0];
  unsigned count=words/3;
  for (unsigned i=0;i<count;i++) {
    int16_t xyz[3];
    for (int axis=0;axis<3;axis++) {
      uint8_t b[2];
      if (!read_regs(0x3E,b,2)) {
        seq++; SwingStream_Init(); return -1;
      }
      int16_t raw=(int16_t)((uint16_t)b[0]|((uint16_t)b[1]<<8));
      xyz[axis]=(int16_t)(((int32_t)raw*61)/1000); /* +/-2g: 0.061 mg/LSB */
    }
    uint32_t ms=origin+(uint32_t)(((uint64_t)++index_*1000U)/52U);
    if (discard) { discard=0; continue; }
    int swing=Swing_Update(&detector,xyz,ms);
    if (swing) event_id++;
    sample(seq++,ms,xyz,swing,event_id);
  }
  return (int)count;
}
