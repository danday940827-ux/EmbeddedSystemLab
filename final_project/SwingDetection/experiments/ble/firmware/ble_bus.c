/* Experimental B-L475E-IOT01A BlueNRG-MS transport. Main context only. */
#include "stm32l4xx_hal.h"
#include "hci_tl.h"
#include <string.h>
static SPI_HandleTypeDef spi;
static void cs(GPIO_PinState state) { HAL_GPIO_WritePin(GPIOD,GPIO_PIN_13,state); }
static int xfer(uint8_t *tx,uint8_t *rx,uint16_t n) {
  return HAL_SPI_TransmitReceive(&spi,tx,rx,n,5)==HAL_OK;
}
int ble_irq(void) { return HAL_GPIO_ReadPin(GPIOE,GPIO_PIN_6)==GPIO_PIN_SET; }
static int32_t init(void *unused) {
  (void)unused;
  __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE(); __HAL_RCC_GPIOE_CLK_ENABLE(); __HAL_RCC_SPI3_CLK_ENABLE();
  GPIO_InitTypeDef g={0};
  /* SPI3 is shared: deselect Wi-Fi (PE0) and Sub-GHz (PD9). */
  HAL_GPIO_WritePin(GPIOE,GPIO_PIN_0,GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOD,GPIO_PIN_9|GPIO_PIN_13,GPIO_PIN_SET);
  g.Mode=GPIO_MODE_OUTPUT_PP; g.Speed=GPIO_SPEED_FREQ_HIGH;
  g.Pin=GPIO_PIN_0; HAL_GPIO_Init(GPIOE,&g);
  g.Pin=GPIO_PIN_9|GPIO_PIN_13; HAL_GPIO_Init(GPIOD,&g);
  g.Pin=GPIO_PIN_8; HAL_GPIO_Init(GPIOA,&g);
  g.Pin=GPIO_PIN_6; g.Mode=GPIO_MODE_INPUT; g.Pull=GPIO_PULLDOWN; HAL_GPIO_Init(GPIOE,&g);
  g.Pin=GPIO_PIN_10|GPIO_PIN_11|GPIO_PIN_12; g.Mode=GPIO_MODE_AF_PP;
  g.Pull=GPIO_NOPULL; g.Alternate=GPIO_AF6_SPI3; HAL_GPIO_Init(GPIOC,&g);
  spi.Instance=SPI3; spi.Init.Mode=SPI_MODE_MASTER; spi.Init.Direction=SPI_DIRECTION_2LINES;
  spi.Init.DataSize=SPI_DATASIZE_8BIT; spi.Init.CLKPolarity=SPI_POLARITY_LOW;
  spi.Init.CLKPhase=SPI_PHASE_1EDGE; spi.Init.NSS=SPI_NSS_SOFT;
  spi.Init.BaudRatePrescaler=SPI_BAUDRATEPRESCALER_64; /* 1.25 MHz at 80 MHz */
  spi.Init.FirstBit=SPI_FIRSTBIT_MSB; spi.Init.TIMode=SPI_TIMODE_DISABLE;
  spi.Init.CRCCalculation=SPI_CRCCALCULATION_DISABLE; spi.Init.CRCPolynomial=7;
  return HAL_SPI_Init(&spi)==HAL_OK ? 0 : -1;
}
static int32_t reset(void) {
  cs(GPIO_PIN_SET); HAL_GPIO_WritePin(GPIOA,GPIO_PIN_8,GPIO_PIN_RESET); HAL_Delay(5);
  HAL_GPIO_WritePin(GPIOA,GPIO_PIN_8,GPIO_PIN_SET); HAL_Delay(10); return 0;
}
static int32_t receive(uint8_t *buffer,uint16_t size) {
  uint8_t tx[128],rx[5]; uint16_t n=0;
  memset(tx,0xff,sizeof(tx)); tx[0]=0x0b; memset(tx+1,0,4);
  cs(GPIO_PIN_RESET);
  if (xfer(tx,rx,5) && rx[0]==2) {
    n=(uint16_t)(rx[3]|((uint16_t)rx[4]<<8));
    if(n>size) n=size;
    if(n>sizeof(tx)) n=sizeof(tx);
    memset(tx,0xff,sizeof(tx));
    if(n && !xfer(tx,buffer,n)) n=0;
  }
  cs(GPIO_PIN_SET); return n;
}
static int32_t send(uint8_t *buffer,uint16_t size) {
  uint8_t tx[5]={0x0a,0,0,0,0},rx[128]; uint32_t start=HAL_GetTick();
  if(size>sizeof(rx)) return -1;
  do {
    cs(GPIO_PIN_RESET);
    int ready=xfer(tx,rx,5) && rx[0]==2 && (uint16_t)(rx[1]|((uint16_t)rx[2]<<8))>=size;
    if(ready) { int ok=xfer(buffer,rx,size); cs(GPIO_PIN_SET); return ok ? 0 : -1; }
    cs(GPIO_PIN_SET);
  } while((uint32_t)(HAL_GetTick()-start)<15);
  return -1;
}
static int32_t tick(void) { return (int32_t)HAL_GetTick(); }
void hci_tl_lowlevel_init(void) {
  tHciIO io={0}; io.Init=init; io.Reset=reset; io.Receive=receive;
  io.Send=send; io.GetTick=tick; hci_register_io_bus(&io);
}
