/**
  ******************************************************************************
  * @file    Wifi/WiFi_Client_Server/src/main.c
  * @author  MCD Application Team
  * @brief   This file provides main program functions
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2017 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "swing_stream.h"
#include "stm32l475e_iot01_accelero.h"

/* Set 1 for serial-only diagnostics, 0 for Wi-Fi sensor streaming. */
#define LAB2_SENSOR_ONLY 0
#define ACCEL_PRINT_PERIOD_MS 200U

/* Private defines -----------------------------------------------------------*/

#define TERMINAL_USE

/* Update SSID and PASSWORD with own Access point settings */
#include "wifi_config_local.h"

uint8_t RemoteIP[] = {10,156,82,1};
#define RemotePORT	8002

#define WIFI_WRITE_TIMEOUT 200


#if defined (TERMINAL_USE)
#define TERMOUT(...)  printf(__VA_ARGS__)
#else
#define TERMOUT(...)
#endif

/* Private variables ---------------------------------------------------------*/
#if defined (TERMINAL_USE)
extern UART_HandleTypeDef hDiscoUart;
#endif /* TERMINAL_USE */


/* Private function prototypes -----------------------------------------------*/
#if defined (TERMINAL_USE)
#ifdef __GNUC__
/* With GCC, small TERMOUT (option LD Linker->Libraries->Small TERMOUT
   set to 'Yes') calls __io_putchar() */
#define PUTCHAR_PROTOTYPE int __io_putchar(int ch)
#else
#define PUTCHAR_PROTOTYPE int fputc(int ch, FILE *f)
#endif /* __GNUC__ */
#endif /* TERMINAL_USE */

static void SystemClock_Config(void);
static int SendLine(const char *line, uint16_t length)
{
  uint16_t offset = 0;
  while (offset < length)
  {
    uint16_t sent = 0, remaining = length - offset;
    if (WIFI_SendData(0, (const uint8_t *)line + offset, remaining,
                      &sent, WIFI_WRITE_TIMEOUT) != WIFI_STATUS_OK ||
        sent == 0 || sent > remaining) return 0;
    offset += sent;
  }
  return 1;
}




/* Main-context queues: drop oldest DATA when offline; retain EVENT for retry.
 * No sensor bus or Wi-Fi calls in interrupt context. */
typedef struct { uint32_t seq, ms; int16_t xyz[3]; } Sample;
typedef struct { uint32_t id, ms; } Event;
static Sample samples[256];
static Event events[64];
static unsigned sr, sw, sn, er, ew, en;
static uint32_t data_dropped, events_dropped;
static void QueueSample(uint32_t seq,uint32_t ms,const int16_t *xyz,int swing,uint32_t id) {
  if (sn==256) { sr=(sr+1)%256; sn--; data_dropped++; }
  samples[sw]=(Sample){seq,ms,{xyz[0],xyz[1],xyz[2]}};
  sw=(sw+1)%256; sn++;
  if (swing) {
    if (en==64) { events_dropped++; return; }
    events[ew]=(Event){id,ms}; ew=(ew+1)%64; en++;
  }
}
static void ServiceSamples(void) {
  static uint32_t last_report;
  int result=SwingStream_Poll(QueueSample);
  uint32_t now=HAL_GetTick();
  if ((uint32_t)(now-last_report)>=5000U) {
    last_report=now;
    TERMOUT("QUEUES: data=%u events=%u data_drop=%lu event_drop=%lu\r\n",
      sn,en,(unsigned long)data_dropped,(unsigned long)events_dropped);
  }
  if (result<0) TERMOUT("SAMPLE GAP: %s (detector reset); data_drop=%lu event_drop=%lu\r\n",
    result==-2?"FIFO overrun":"I2C error",(unsigned long)data_dropped,(unsigned long)events_dropped);
}
static void SamplingDelay(uint32_t delay) {
  uint32_t start=HAL_GetTick();
  while ((uint32_t)(HAL_GetTick()-start)<delay) { ServiceSamples(); HAL_Delay(5); }
}
static int FlushQueues(void) {
  char batch[1100]; unsigned n=0, take=0;
  /* Send events first. Pop only after complete send, enabling reconnect retry. */
  while (en) {
    Event e=events[er];
    int len=snprintf(batch,sizeof(batch),"EVENT,%lu,%lu,SWING\n",(unsigned long)e.id,(unsigned long)e.ms);
    if (!SendLine(batch,(uint16_t)len)) return 0;
    er=(er+1)%64; en--; ServiceSamples();
  }
  while (take<sn && take<16) {
    Sample *s=&samples[(sr+take)%256];
    int len=snprintf(batch+n,sizeof(batch)-n,"DATA,%lu,%lu,%d,%d,%d\n",
      (unsigned long)s->seq,(unsigned long)s->ms,s->xyz[0],s->xyz[1],s->xyz[2]);
    if (len<=0 || (unsigned)len>=sizeof(batch)-n) break;
    n+=(unsigned)len; take++;
  }
  if (n && !SendLine(batch,(uint16_t)n)) return 0;
  sr=(sr+take)%256; sn-=take;
  return 1;
}

extern  SPI_HandleTypeDef hspi;

/* Private functions ---------------------------------------------------------*/

/**
  * @brief  Main program
  * @param  None
  * @retval None
  */
int main(void)
{
  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* Configure the system clock */
  SystemClock_Config();
  /* Configure LED2 */
  BSP_LED_Init(LED2);

#if defined (TERMINAL_USE)
  /* Initialize all configured peripherals */
  hDiscoUart.Instance = DISCOVERY_COM1;
  hDiscoUart.Init.BaudRate = 115200;
  hDiscoUart.Init.WordLength = UART_WORDLENGTH_8B;
  hDiscoUart.Init.StopBits = UART_STOPBITS_1;
  hDiscoUart.Init.Parity = UART_PARITY_NONE;
  hDiscoUart.Init.Mode = UART_MODE_TX_RX;
  hDiscoUart.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  hDiscoUart.Init.OverSampling = UART_OVERSAMPLING_16;
  hDiscoUart.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  hDiscoUart.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;

  BSP_COM_Init(COM1, &hDiscoUart);
#endif /* TERMINAL_USE */

  /* BSP configures LSM6DSL at 52 Hz, +/-2 g, BDU and auto-increment. */
  if (BSP_ACCELERO_Init() != ACCELERO_OK)
  {
    TERMOUT("ACCEL ERROR: LSM6DSL initialization failed. Reset to retry.\r\n");
    while (1)
    {
      BSP_LED_Toggle(LED2);
      HAL_Delay(500);
    }
  }
  HAL_Delay(100); /* Allow initial samples to settle. */
  TERMOUT("ACCEL OK: ODR=52Hz, range=+/-2g, unit=mg\r\n");
#if LAB2_SENSOR_ONLY
  TERMOUT("Sensor-only check: seq,time_ms,ax_mg,ay_mg,az_mg (5 readings/s)\r\n");
  uint32_t sample_seq = 0;
  uint32_t last_sample = HAL_GetTick();
  while (1)
  {
    uint32_t now = HAL_GetTick();
    if ((uint32_t)(now - last_sample) >= ACCEL_PRINT_PERIOD_MS)
    {
      int16_t xyz[3] = {0};
      last_sample = now;
      BSP_ACCELERO_AccGetXYZ(xyz);
      TERMOUT("ACCEL,%lu,%lu,%d,%d,%d\r\n",
              (unsigned long)sample_seq++, (unsigned long)now,
              (int)xyz[0], (int)xyz[1], (int)xyz[2]);
    }
    HAL_Delay(1);
  }
#endif

  if (!SwingStream_Init()) {
    TERMOUT("FIFO ERROR: reset to retry.\r\n");
    while (1) HAL_Delay(500);
  }
  TERMOUT("SWING READY: FIFO 52Hz +/-2g; high=800mg low=250mg cooldown=700ms quiet=250ms\r\n");
  while (1) {
    ServiceSamples();
    if (WIFI_Init()!=WIFI_STATUS_OK) { SamplingDelay(3000); continue; }
    ServiceSamples();
    if (WIFI_Connect(SSID,PASSWORD,WIFI_ECN_WPA2_PSK)!=WIFI_STATUS_OK) {
      SamplingDelay(3000); continue;
    }
    ServiceSamples();
    if (WIFI_OpenClientConnection(0,WIFI_TCP_PROTOCOL,"SWING",RemoteIP,RemotePORT,0)==WIFI_STATUS_OK) {
      TERMOUT("TCP connected; streaming buffered 52Hz samples.\r\n");
      BSP_LED_Off(LED2);
      while (1) {
        ServiceSamples();
        if (!FlushQueues()) break;
        HAL_Delay(5);
      }
    }
    BSP_LED_On(LED2);
    WIFI_CloseClientConnection(0);
    ServiceSamples();
    WIFI_Disconnect();
    SamplingDelay(3000);
  }

}

/**
  * @brief  System Clock Configuration
  *         The system Clock is configured as follow :
  *            System Clock source            = PLL (MSI)
  *            SYSCLK(Hz)                     = 80000000
  *            HCLK(Hz)                       = 80000000
  *            AHB Prescaler                  = 1
  *            APB1 Prescaler                 = 1
  *            APB2 Prescaler                 = 1
  *            MSI Frequency(Hz)              = 4000000
  *            PLL_M                          = 1
  *            PLL_N                          = 40
  *            PLL_R                          = 2
  *            PLL_P                          = 7
  *            PLL_Q                          = 4
  *            Flash Latency(WS)              = 4
  * @param  None
  * @retval None
  */
static void SystemClock_Config(void)
{
  RCC_ClkInitTypeDef RCC_ClkInitStruct;
  RCC_OscInitTypeDef RCC_OscInitStruct;

  /* MSI is enabled after System reset, activate PLL with MSI as source */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_MSI;
  RCC_OscInitStruct.MSIState = RCC_MSI_ON;
  RCC_OscInitStruct.MSIClockRange = RCC_MSIRANGE_6;
  RCC_OscInitStruct.MSICalibrationValue = RCC_MSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_MSI;
  RCC_OscInitStruct.PLL.PLLM = 1;
  RCC_OscInitStruct.PLL.PLLN = 40;
  RCC_OscInitStruct.PLL.PLLR = 2;
  RCC_OscInitStruct.PLL.PLLP = 7;
  RCC_OscInitStruct.PLL.PLLQ = 4;
  if(HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    /* Initialization Error */
    while(1);
  }

  /* Select PLL as system clock source and configure the HCLK, PCLK1 and PCLK2
     clocks dividers */
  RCC_ClkInitStruct.ClockType = (RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2);
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
  if(HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_4) != HAL_OK)
  {
    /* Initialization Error */
    while(1);
  }
}

#if defined (TERMINAL_USE)
/**
  * @brief  Retargets the C library TERMOUT function to the USART.
  * @param  None
  * @retval None
  */
PUTCHAR_PROTOTYPE
{
  /* Place your implementation of fputc here */
  /* e.g. write a character to the USART1 and Loop until the end of transmission */
  HAL_UART_Transmit(&hDiscoUart, (uint8_t *)&ch, 1, 0xFFFF);

  return ch;
}
#endif /* TERMINAL_USE */

#ifdef USE_FULL_ASSERT

/**
   * @brief Reports the name of the source file and the source line number
   * where the assert_param error has occurred.
   * @param file: pointer to the source file name
   * @param line: assert_param error line source number
   * @retval None
   */
void assert_failed(uint8_t* file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
    ex: TERMOUT("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */

}

#endif

/**
  * @brief  EXTI line detection callback.
  * @param  GPIO_Pin: Specifies the port pin connected to corresponding EXTI line.
  * @retval None
  */
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin)
{
  switch (GPIO_Pin)
  {
    case (GPIO_PIN_11):
    {
      /* Significant motion is not used by SwingDetection. */
      break;
    }
    case (GPIO_PIN_1):
    {
      SPI_WIFI_ISR();
      break;
    }
    default:
    {
      break;
    }
  }
}

void SPI3_IRQHandler(void)
{
  HAL_SPI_IRQHandler(&hspi);
}
