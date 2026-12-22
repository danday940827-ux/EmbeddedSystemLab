/* BLE boot only. Shared detector, FIFO configuration and runtime are unchanged. */
#include "imu_startup.h"
#include "stm32l475e_iot01_accelero.h"
#include "swing_stream.h"
#include <stdio.h>

extern void SENSOR_IO_DeInit(void);
volatile IMU_StartupDiagnostics imu_startup_diagnostics;

static void bus_snapshot(unsigned hand, unsigned attempt) {
  /* BSP may already have reinitialized I2C after an error. This is a
     post-failure snapshot, not the HAL status at the original failing write. */
  printf("IMU_BUS,hand=%u,attempt=%u,post_failure=1,isr=0x%08lx,cr1=0x%08lx,scl=%u,sda=%u\r\n",
    hand,attempt,(unsigned long)DISCOVERY_I2Cx->ISR,
    (unsigned long)DISCOVERY_I2Cx->CR1,
    (unsigned)((DISCOVERY_I2Cx_SCL_SDA_GPIO_PORT->IDR & DISCOVERY_I2Cx_SCL_PIN)!=0),
    (unsigned)((DISCOVERY_I2Cx_SCL_SDA_GPIO_PORT->IDR & DISCOVERY_I2Cx_SDA_PIN)!=0));
}

static void stream_snapshot(unsigned hand, unsigned attempt) {
  /* Readback only: do not change settings or claim which original write failed.
     Stop at the first read error to avoid multiplying BSP's 1s I/O timeout. */
  static const uint8_t regs[]={0x0D,0x0E,0x0A,0x10,0x11,0x06,0x07,0x08,0x09};
  static const uint8_t expected[]={0,0,0x26,0x4C,0x48,0,0,0x09,0};
  for(unsigned i=0;i<sizeof(regs);i++) {
    uint8_t value=0;
    unsigned status=SENSOR_IO_ReadMultiple(LSM6DSL_ACC_GYRO_I2C_ADDRESS_LOW,regs[i],&value,1);
    printf("IMU_REG,hand=%u,attempt=%u,post_failure=1,reg=0x%02x,status=%u,value=0x%02x,expected=0x%02x\r\n",
      hand,attempt,regs[i],status,value,expected[i]);
    if(status!=HAL_OK) break;
  }
}

int IMU_Startup_Init(unsigned hand) {
  uint32_t start=HAL_GetTick();
  imu_startup_diagnostics=(IMU_StartupDiagnostics){0};
  for(unsigned attempt=1;attempt<=IMU_STARTUP_MAX_ATTEMPTS;attempt++) {
    uint8_t identity=0;
    unsigned status;
    imu_startup_diagnostics.attempt=attempt;
    imu_startup_diagnostics.stage=1;
    printf("IMU_INIT,hand=%u,attempt=%u,max=%u,tick=%lu\r\n",
      hand,attempt,IMU_STARTUP_MAX_ATTEMPTS,(unsigned long)HAL_GetTick());
    SENSOR_IO_Init();
    status=SENSOR_IO_ReadMultiple(LSM6DSL_ACC_GYRO_I2C_ADDRESS_LOW,
      LSM6DSL_ACC_GYRO_WHO_AM_I_REG,&identity,1);
    imu_startup_diagnostics.status=status;
    imu_startup_diagnostics.identity=identity;
    printf("IMU_STAGE,hand=%u,attempt=%u,stage=identity,status=%u,value=0x%02x,expected=0x%02x\r\n",
      hand,attempt,status,identity,LSM6DSL_ACC_GYRO_WHO_AM_I);
    if(status==HAL_OK && identity==LSM6DSL_ACC_GYRO_WHO_AM_I) {
      imu_startup_diagnostics.stage=2;
      status=BSP_ACCELERO_Init();
      imu_startup_diagnostics.status=status;
      printf("IMU_STAGE,hand=%u,attempt=%u,stage=bsp_accel,status=%u\r\n",hand,attempt,status);
      if(status==ACCELERO_OK) {
        imu_startup_diagnostics.stage=3;
        int ready=SwingStream_Init();
        imu_startup_diagnostics.status=ready ? 0U : 1U;
        printf("IMU_STAGE,hand=%u,attempt=%u,stage=stream,ready=%u\r\n",hand,attempt,(unsigned)(ready!=0));
        if(ready) {
          imu_startup_diagnostics.stage=4;
          imu_startup_diagnostics.ready=1;
          imu_startup_diagnostics.elapsed_ms=HAL_GetTick()-start;
          printf("IMU_READY,hand=%u,attempt=%u,elapsed_ms=%lu\r\n",hand,attempt,
            (unsigned long)imu_startup_diagnostics.elapsed_ms);
          return 1;
        }
        stream_snapshot(hand,attempt);
      }
    }
    bus_snapshot(hand,attempt);
    imu_startup_diagnostics.elapsed_ms=HAL_GetTick()-start;
    if(attempt<IMU_STARTUP_MAX_ATTEMPTS) {
      unsigned backoff_ms=200U*attempt;
      printf("IMU_RETRY,hand=%u,attempt=%u,next=%u,backoff_ms=%u,action=i2c_reinit\r\n",
        hand,attempt,attempt+1,backoff_ms);
      SENSOR_IO_DeInit();
      HAL_Delay(backoff_ms);
      SENSOR_IO_Init();
    }
  }
  /* Keep the last failing stage in UART; retain an explicit exhausted state. */
  printf("IMU_EXHAUSTED,hand=%u,attempts=%u,last_stage=%lu,status=%lu,elapsed_ms=%lu\r\n",
    hand,IMU_STARTUP_MAX_ATTEMPTS,(unsigned long)imu_startup_diagnostics.stage,
    (unsigned long)imu_startup_diagnostics.status,(unsigned long)imu_startup_diagnostics.elapsed_ms);
  imu_startup_diagnostics.stage=5;
  return 0;
}
