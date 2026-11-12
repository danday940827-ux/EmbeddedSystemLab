/**
 * sensor_sampler.h — 用 TIM6 中斷固定週期讀取加速度計，放入 ring buffer
 *
 *   TIM6 (100 Hz) ISR ──讀 LSM6DSL──> ring buffer ──> main loop 取出、做 FIR、輸出
 *
 * 取樣時間點由硬體 Timer 決定，不會因為 main loop 在 printf 而延遲。
 * TIM6 直接用暫存器設定，不需要在 CubeMX 開 TIM，CubeMX 重新產生程式碼也不會被覆蓋。
 */
#ifndef SENSOR_SAMPLER_H
#define SENSOR_SAMPLER_H

#include "main.h"
#include "arm_math.h"

#define SAMPLER_BUF_SIZE  128U   /* 必須是 2 的次方 */

typedef struct
{
  uint32_t  index;     /* 取樣編號 (0, 1, 2, ...) */
  float32_t acc[3];    /* X, Y, Z (mg) */
} SensorSample_t;

void     Sampler_Start(uint32_t fs_hz);
void     Sampler_Stop(void);
uint32_t Sampler_Available(void);
int      Sampler_Pop(SensorSample_t *s);
uint32_t Sampler_Overflows(void);
uint32_t Sampler_ReadErrors(void);

#endif /* SENSOR_SAMPLER_H */
