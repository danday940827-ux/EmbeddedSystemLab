/* Execute the real boot helper against deterministic fault-injection stubs. */
#include "imu_startup.h"
#include "stm32l475e_iot01_accelero.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
TestRegisters test_i2c={0x1234,1,0},test_gpio={0,0,3U<<10};
static unsigned scenario,ids,bsp_calls,stream_calls,inits,deinits,snapshots,delays;
static uint32_t tick;
uint32_t HAL_GetTick(void) { return tick; }
void HAL_Delay(uint32_t ms) {
  assert(ms==200U || ms==400U);
  assert(ms==200U*(delays+1U));
  delays++;tick+=ms;
}
void SENSOR_IO_Init(void) { inits++; }
void SENSOR_IO_DeInit(void) { deinits++; }
uint16_t SENSOR_IO_ReadMultiple(uint8_t addr,uint8_t reg,uint8_t *data,uint16_t length) {
  assert(addr==0xD4 && length==1);
  if(reg==0x0F) {
    ids++;*data=0x6A;
    if(scenario==1 && ids==1) return 1; /* transient bus failure */
    if(scenario==2) *data=0;             /* wrong sensor, never configure */
    if(scenario==6) return 3;            /* persistent HAL timeout */
    return 0;
  }
  snapshots++;*data=0;
  if(scenario==5) return 1; /* snapshot stops on first read failure */
  return 0;
}
unsigned BSP_ACCELERO_Init(void) {
  bsp_calls++;
  return scenario==3 && bsp_calls==1 ? 1U : 0U;
}
int SwingStream_Init(void) {
  stream_calls++;
  return !((scenario==4 || scenario==5) && stream_calls==1);
}
int main(int argc,char **argv) {
  assert(argc==2);scenario=(unsigned)atoi(argv[1]);assert(scenario<=6);
  int success=IMU_Startup_Init(2);
  if(scenario==2 || scenario==6) {
    assert(!success && ids==3 && bsp_calls==0 && stream_calls==0);
    assert(deinits==2 && delays==2 && tick==600);
    assert(imu_startup_diagnostics.stage==5 && !imu_startup_diagnostics.ready);
  } else {
    unsigned attempts=scenario==0 ? 1U : 2U;
    assert(success && ids==attempts && deinits==attempts-1 && delays==attempts-1);
    assert(imu_startup_diagnostics.attempt==attempts);
    assert(imu_startup_diagnostics.stage==4 && imu_startup_diagnostics.ready);
    assert(imu_startup_diagnostics.elapsed_ms==(scenario==0 ? 0U : 200U));
    assert(bsp_calls==(scenario==0 || scenario==1 ? 1U : 2U));
    assert(stream_calls==(scenario<=3 ? 1U : 2U));
  }
  assert(snapshots==(scenario==4 ? 9U : scenario==5 ? 1U : 0U));
  assert(inits==ids+deinits);
  puts("FAULT_INJECTION_PASS");return 0;
}
