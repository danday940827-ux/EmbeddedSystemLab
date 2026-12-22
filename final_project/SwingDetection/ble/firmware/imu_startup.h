#ifndef BLE_IMU_STARTUP_H
#define BLE_IMU_STARTUP_H

#include <stdint.h>

#define IMU_STARTUP_MAX_ATTEMPTS 3U
/* Retained for read-only diagnosis when USB enumeration misses boot UART.
   stage: 1=identity, 2=BSP, 3=stream, 4=ready, 5=exhausted. */
typedef struct {
  uint32_t attempt, stage, status, identity, elapsed_ms, ready;
} IMU_StartupDiagnostics;
extern volatile IMU_StartupDiagnostics imu_startup_diagnostics;
int IMU_Startup_Init(unsigned hand);

#endif
