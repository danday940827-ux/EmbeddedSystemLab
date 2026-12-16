"""Build a host harness around the actual SPI send/receive function bodies."""
from pathlib import Path
source=(Path(__file__).resolve().parents[1]/'firmware/Projects/B-L475E-IOT01A/Applications/WiFi/Common/Src/es_wifi_io.c').read_text()
def body(name):
 start=source.index('int16_t '+name+'(');pos=source.index('{',start);depth=1;end=pos+1
 while depth:
  depth+=(source[end]=='{')-(source[end]=='}');end+=1
 return source[start:end]
stubs=r'''
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#define HAL_OK 0
#define ES_WIFI_ERROR_SPI_FAILED -1
#define ES_WIFI_ERROR_WAITING_DRDY_FALLING -2
#define ES_WIFI_ERROR_STUFFING_FOREVER -3
#define ES_WIFI_DATA_SIZE 1400
#define WIFI_DISABLE_NSS() ((void)0)
#define WIFI_ENABLE_NSS() ((void)0)
#define UNLOCK_SPI() ((void)0)
#define LOCK_SPI() ((void)0)
#define WIFI_IS_CMDDATA_READY() ready
static int hspi,spi_rx_event,spi_tx_event,cmddata_rdy_rising_event;
static int ready,fail_rx,fail_tx,aborts,sticky;
static uint32_t tick;
static uint32_t HAL_GetTick(void){return tick++;}
static void SPI_WIFI_DelayUs(int v){(void)v;}
static int wait_cmddata_rdy_rising_event(int v){(void)v;return 0;}
static int wait_cmddata_rdy_high(int v){(void)v;return 0;}
static int wait_spi_rx_event(int v){(void)v;return fail_rx?-1:0;}
static int wait_spi_tx_event(int v){(void)v;return fail_tx?-1:0;}
static int HAL_SPI_Abort(int *v){(void)v;aborts++;return 0;}
static int HAL_SPI_Receive_IT(int *v,uint8_t *p,int n){(void)v;(void)n;p[0]=1;p[1]=2;if(!sticky)ready=0;return 0;}
static int HAL_SPI_Transmit_IT(int *v,uint8_t *p,int n){(void)v;(void)p;(void)n;return 0;}
static void SPI_WIFI_ResetModule(void){}
'''
tests=r'''
int main(void){
 uint8_t data[1400]={0};
 fail_tx=1;assert(SPI_WIFI_SendData(data,4,250)<0);assert(aborts==1);
 fail_tx=0;assert(SPI_WIFI_SendData(data,3,250)==3);
 ready=1;fail_rx=1;assert(SPI_WIFI_ReceiveData(data,1400,250)<0);assert(aborts==2);
 ready=1;fail_rx=0;assert(SPI_WIFI_ReceiveData(data,1400,250)==2);
 ready=1;sticky=1;tick=0;assert(SPI_WIFI_ReceiveData(data,0,20)<0);assert(tick<25);
 puts("SPI completion errors and total receive deadline OK");
}
'''
Path('tmp').mkdir(exist_ok=True)
Path('tmp/test_wifi_io_timeout.c').write_text(stubs+body('SPI_WIFI_ReceiveData')+body('SPI_WIFI_SendData')+tests)
