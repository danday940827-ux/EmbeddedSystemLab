/**
 * sensor_sampler.c — TIM6 週期中斷 + LSM6DSL 讀取 + ring buffer
 */
#include "sensor_sampler.h"
#include "lsm6dsl_simple.h"

static SensorSample_t    s_buf[SAMPLER_BUF_SIZE];
static volatile uint32_t s_head = 0;      /* ISR 寫入位置 */
static volatile uint32_t s_tail = 0;      /* main loop 讀取位置 */
static volatile uint32_t s_index = 0;
static volatile uint32_t s_overflow = 0;
static volatile uint32_t s_readErr = 0;

void Sampler_Start(uint32_t fs_hz)
{
  /* TIM6 時脈 = PCLK1（APB1 有分頻時為 2 倍） */
  uint32_t timclk = HAL_RCC_GetPCLK1Freq();
  if ((RCC->CFGR & RCC_CFGR_PPRE1) != RCC_CFGR_PPRE1_DIV1) timclk *= 2U;

  __HAL_RCC_TIM6_CLK_ENABLE();
  TIM6->CR1  = 0;
  TIM6->PSC  = (timclk / 10000U) - 1U;     /* 計數頻率 10 kHz */
  TIM6->ARR  = (10000U / fs_hz) - 1U;      /* 100 Hz -> ARR = 99 */
  TIM6->EGR  = TIM_EGR_UG;                 /* 載入 PSC/ARR */
  TIM6->SR   = 0;
  TIM6->DIER = TIM_DIER_UIE;               /* 開 update 中斷 */

  /* 優先權 5：比 SysTick (0) 低，ISR 中呼叫 HAL_I2C 時 HAL_GetTick 仍會前進 */
  HAL_NVIC_SetPriority(TIM6_DAC_IRQn, 5, 0);
  HAL_NVIC_EnableIRQ(TIM6_DAC_IRQn);
  TIM6->CR1 = TIM_CR1_CEN;
}

void Sampler_Stop(void)
{
  TIM6->CR1 = 0;
  HAL_NVIC_DisableIRQ(TIM6_DAC_IRQn);
}

/* TIM6 中斷：每 1/fs 秒讀一次加速度計 (I2C 讀 6 bytes 約 0.7 ms) */
void TIM6_DAC_IRQHandler(void)
{
  if (TIM6->SR & TIM_SR_UIF)
  {
    TIM6->SR = ~TIM_SR_UIF;

    SensorSample_t s;
    s.index = s_index++;
    if (LSM6DSL_ReadAccel_mg(s.acc) != 0)
    {
      s_readErr++;
      return;
    }

    uint32_t next = (s_head + 1U) & (SAMPLER_BUF_SIZE - 1U);
    if (next == s_tail)
    {
      s_overflow++;          /* main loop 來不及處理，丟掉這筆 */
      return;
    }
    s_buf[s_head] = s;
    s_head = next;
  }
}

uint32_t Sampler_Available(void)
{
  return (s_head - s_tail) & (SAMPLER_BUF_SIZE - 1U);
}

int Sampler_Pop(SensorSample_t *s)
{
  if (s_tail == s_head) return 0;
  *s = s_buf[s_tail];
  s_tail = (s_tail + 1U) & (SAMPLER_BUF_SIZE - 1U);
  return 1;
}

uint32_t Sampler_Overflows(void)  { return s_overflow; }
uint32_t Sampler_ReadErrors(void) { return s_readErr; }
