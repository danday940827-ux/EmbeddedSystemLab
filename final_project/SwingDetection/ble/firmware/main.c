/* BLE experiment v0.1. Separate entry point; stable Wi-Fi main is untouched. */
#include "main.h"
#include "swing_stream.h"
#include "imu_startup.h"
#include "hci.h"
#include "hci_le.h"
#include "hci_tl.h"
#include "bluenrg_aci.h"
#include "bluenrg_gatt_server.h"
#include "bluenrg_gap.h"
#include <string.h>

#ifdef BOARD_HAND_LEFT
#define HAND 1
#define NAME "SwingBLE-L"
#else
#define HAND 2
#define NAME "SwingBLE-R"
#endif
extern int ble_irq(void);
extern UART_HandleTypeDef hDiscoUart;
static uint16_t service,tx_char,rx_char;
static uint16_t connection_handle;
static uint32_t connection_tick;
static uint8_t request_parameters;
static uint8_t connected,subscribed,advertise=1,ping_pending;
static uint32_t last_host_activity;
static uint32_t boot_reset_csr,boot_flash_optr,ble_initializations;
static uint8_t boot_info_pending;
static uint32_t ping_token,heartbeat,last_heartbeat,dropped,send_failures;
static uint8_t queue[32][20];
static unsigned head,count;
static void put32(uint8_t *p,uint32_t n) { for(unsigned i=0;i<4;i++) p[i]=(uint8_t)(n>>(i*8)); }
static uint32_t get32(const uint8_t *p) { return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void packet(uint8_t *p,uint8_t type,uint8_t flags,uint32_t a,uint32_t b,uint32_t c,uint32_t d) {
  p[0]=1;p[1]=type;p[2]=HAND;p[3]=flags;
  put32(p+4,a);put32(p+8,b);put32(p+12,c);put32(p+16,d);
}
static void sample(uint32_t seq,uint32_t ms,const int16_t *xyz,const int32_t *gyro,const GestureDecision *decision,uint32_t id) {
  (void)seq;(void)ms;(void)xyz;(void)gyro;
  if(decision->kind!=GESTURE_DON && decision->kind!=GESTURE_KA) return;
  /* Never replay hits made while disconnected or before subscription. */
  if(!connected || !subscribed) return;
  if(count==32) { dropped++; return; }
  uint32_t epoch,tick,clock_ms; SwingStream_GetClock(&epoch,&tick,&clock_ms);
  packet(queue[(head+count)%32],1,decision->kind==GESTURE_DON ? 1 : 2,
         id,decision->peak_ms,epoch,HAL_GetTick()); count++;
}
static void user_event(void *data) {
  hci_uart_pckt *uart=data;
  if(uart->type!=HCI_EVENT_PKT) return;
  hci_event_pckt *event=(void *)uart->data;
  if(event->evt==EVT_DISCONN_COMPLETE) {
    evt_disconn_complete *dc=(void *)event->data;
    connected=0;subscribed=0;advertise=1;count=0;ping_pending=0;request_parameters=0;
    printf("BLE DISCONNECTED tick=%lu status=0x%02x reason=0x%02x\r\n",
      (unsigned long)HAL_GetTick(),dc->status,dc->reason);
  } else if(event->evt==EVT_LE_META_EVENT) {
    evt_le_meta_event *meta=(void *)event->data;
    if(meta->subevent==EVT_LE_CONN_COMPLETE) {
      evt_le_connection_complete *cc=(void *)meta->data;
      if(cc->status==0) {
        connected=1;subscribed=0;count=0;
        last_host_activity=HAL_GetTick();
        connection_handle=cc->handle;connection_tick=HAL_GetTick();request_parameters=1;
        printf("BLE CONNECTED interval=%u (1.25ms units)\r\n",cc->interval);
      } else advertise=1;
    } else if(meta->subevent==EVT_LE_CONN_UPDATE_COMPLETE) {
      evt_le_connection_update_complete *updated=(void *)meta->data;
      printf("BLE INTERVAL status=%u interval=%u (1.25ms units)\r\n",updated->status,updated->interval);
    }
  } else if(event->evt==EVT_VENDOR) {
    evt_blue_aci *vendor=(void *)event->data;
    if(vendor->ecode==EVT_BLUE_GATT_ATTRIBUTE_MODIFIED) {
      evt_gatt_attr_modified_IDB05A1 *modified=(void *)vendor->data;
      if(modified->attr_handle==tx_char+2 && modified->data_length==2) {
        subscribed=(modified->att_data[0]&1)!=0;count=0;
        boot_info_pending=subscribed;
        last_host_activity=HAL_GetTick();
        printf("BLE NOTIFY %u\r\n",subscribed);
      } else if(modified->attr_handle==rx_char+1 && modified->data_length==5 && modified->att_data[0]==1) {
        ping_token=get32(modified->att_data+1);ping_pending=1;
        last_host_activity=HAL_GetTick();
      }
    }
  }
}
static int check(int status,const char *stage) {
  if(status) printf("BLE FAILED %s status=0x%02x\r\n",stage,status);
  return status==0;
}
static int ble_init(void) {
  const uint8_t service_uuid[16]={0xa1,0x10,0xe0,0x81,0xd4,0x3e,0x93,0xb4,0xad,0x4c,0xe9,0xa1,0x00,0x00,0x75,0x47};
  uint8_t uuid[16];uint16_t gap,name,appearance;
  connected=0;subscribed=0;advertise=1;ping_pending=0;request_parameters=0;
  boot_info_pending=0;ble_initializations++;
  head=0;count=0;service=0;tx_char=0;rx_char=0;
  hci_init(user_event,NULL);
  if(!check(hci_reset(),"reset")) return 0;
  HAL_Delay(10);
  /* Static random address derived from MCU UID. Distinct from public addresses. */
  uint8_t address[6];uint32_t uid=HAL_GetUIDw0()^HAL_GetUIDw1()^HAL_GetUIDw2();
  put32(address,uid);address[4]=(uint8_t)(HAL_GetUIDw1()>>8);address[5]=0xc0|HAND;
  if(!check(hci_le_set_random_address(address),"address")) return 0;
  if(!check(aci_gatt_init(),"gatt")) return 0;
  if(!check(aci_gap_init_IDB05A1(GAP_PERIPHERAL_ROLE_IDB05A1,0,sizeof(NAME)-1,&gap,&name,&appearance),"gap")) return 0;
  if(!check(aci_gatt_update_char_value(gap,name,0,sizeof(NAME)-1,(uint8_t *)NAME),"name")) return 0;
  if(!check(aci_gatt_add_serv(UUID_TYPE_128,service_uuid,PRIMARY_SERVICE,8,&service),"service")) return 0;
  memcpy(uuid,service_uuid,16);uuid[12]=1;
  if(!check(aci_gatt_add_char(service,UUID_TYPE_128,uuid,20,CHAR_PROP_NOTIFY,ATTR_PERMISSION_NONE,GATT_NOTIFY_ATTRIBUTE_WRITE,16,0,&tx_char),"notify")) return 0;
  uuid[12]=2;
  if(!check(aci_gatt_add_char(service,UUID_TYPE_128,uuid,5,CHAR_PROP_WRITE,ATTR_PERMISSION_NONE,GATT_NOTIFY_ATTRIBUTE_WRITE,16,0,&rx_char),"command")) return 0;
  return check(aci_hal_set_tx_power_level(1,4),"power");
}
static void clock_init(void) {
  RCC_OscInitTypeDef o={0};RCC_ClkInitTypeDef c={0};
  o.OscillatorType=RCC_OSCILLATORTYPE_MSI;o.MSIState=RCC_MSI_ON;o.MSIClockRange=RCC_MSIRANGE_6;
  o.MSICalibrationValue=RCC_MSICALIBRATION_DEFAULT;o.PLL.PLLState=RCC_PLL_ON;
  o.PLL.PLLSource=RCC_PLLSOURCE_MSI;o.PLL.PLLM=1;o.PLL.PLLN=40;o.PLL.PLLR=2;o.PLL.PLLP=7;o.PLL.PLLQ=4;
  if(HAL_RCC_OscConfig(&o)!=HAL_OK) while(1) {}
  c.ClockType=RCC_CLOCKTYPE_SYSCLK|RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  c.SYSCLKSource=RCC_SYSCLKSOURCE_PLLCLK;c.AHBCLKDivider=RCC_SYSCLK_DIV1;
  c.APB1CLKDivider=RCC_HCLK_DIV1;c.APB2CLKDivider=RCC_HCLK_DIV1;
  if(HAL_RCC_ClockConfig(&c,FLASH_LATENCY_4)!=HAL_OK) while(1) {}
}
int __io_putchar(int ch) { HAL_UART_Transmit(&hDiscoUart,(uint8_t *)&ch,1,50);return ch; }
void SysTick_Handler(void) { HAL_IncTick(); }
void EXTI15_10_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_11); }
int main(void) {
  /* Capture once before HAL/peripheral initialization. Flags can accumulate;
     clear them only after preserving this boot's snapshot in RAM. */
  boot_reset_csr=RCC->CSR;
  boot_flash_optr=FLASH->OPTR;
  __HAL_RCC_CLEAR_RESET_FLAGS();
  HAL_Init();clock_init();
  hDiscoUart.Instance=DISCOVERY_COM1;
  hDiscoUart.Init.BaudRate=115200;hDiscoUart.Init.WordLength=UART_WORDLENGTH_8B;
  hDiscoUart.Init.StopBits=UART_STOPBITS_1;hDiscoUart.Init.Parity=UART_PARITY_NONE;
  hDiscoUart.Init.Mode=UART_MODE_TX_RX;hDiscoUart.Init.HwFlowCtl=UART_HWCONTROL_NONE;
  hDiscoUart.Init.OverSampling=UART_OVERSAMPLING_16;
  BSP_COM_Init(COM1,&hDiscoUart);BSP_LED_Init(LED2);
  printf("\r\nBLE v0.1.3 " NAME "\r\n");
  printf("BOOT_RESET,1,%u,csr=0x%08lx,optr=0x%08lx,BOR=%u,PIN=%u,SFT=%u,IWDG=%u,WWDG=%u,LOWPOWER=%u,OPTION=%u,FIREWALL=%u\r\n",
    HAND,(unsigned long)boot_reset_csr,(unsigned long)boot_flash_optr,
    (unsigned)((boot_reset_csr&RCC_CSR_BORRSTF)!=0),(unsigned)((boot_reset_csr&RCC_CSR_PINRSTF)!=0),
    (unsigned)((boot_reset_csr&RCC_CSR_SFTRSTF)!=0),(unsigned)((boot_reset_csr&RCC_CSR_IWDGRSTF)!=0),
    (unsigned)((boot_reset_csr&RCC_CSR_WWDGRSTF)!=0),(unsigned)((boot_reset_csr&RCC_CSR_LPWRRSTF)!=0),
    (unsigned)((boot_reset_csr&RCC_CSR_OBLRSTF)!=0),(unsigned)((boot_reset_csr&RCC_CSR_FWRSTF)!=0));
  printf("BOOT_RESET_CLEARED,csr=0x%08lx\r\n",(unsigned long)RCC->CSR);
  /* BLE can be temporarily unavailable during USB/power startup. Retry instead
     of remaining forever in the former failure-only HAL_Delay loop. */
  while(!ble_init()) { printf("BLE INIT RETRY in 500ms\r\n");HAL_Delay(500); }
  if(!IMU_Startup_Init(HAND)) {
    while(1) {
      printf("IMU_STOPPED,hand=%u,attempts=%u,tick=%lu; power-cycle and retain logs\r\n",
        HAND,IMU_STARTUP_MAX_ATTEMPTS,(unsigned long)HAL_GetTick());
      HAL_Delay(5000);
    }
  }
  printf("BLE READY 104Hz PEAK_V1; waiting for central\r\n");
  for(;;) {
    SwingStream_Poll(sample);
    /* Poll level IRQ: no SPI or HCI list operations in interrupt context. */
    for(unsigned i=0;i<5 && ble_irq();i++) if(hci_notify_asynch_evt(NULL)) break;
    hci_user_evt_proc();
    /* The game sends a ping every 500ms. Recover a stale controller/connection
       even if its disconnect event was lost. Allow extra time for discovery. */
    uint32_t lease_ms=subscribed ? 8000U : 15000U;
    if(connected && (uint32_t)(HAL_GetTick()-last_host_activity)>=lease_ms) {
      printf("BLE RECOVERY host lease expired tick=%lu init=%lu\r\n",
        (unsigned long)HAL_GetTick(),(unsigned long)ble_initializations);
      while(!ble_init()) {
        printf("BLE RECOVERY RETRY in 500ms\r\n");
        HAL_Delay(500);
      }
      /* Drain/recover the existing FIFO before processing newly connected hits. */
      SwingStream_Poll(sample);
    }
    if(advertise) {
      static uint32_t retry;
      if((int32_t)(HAL_GetTick()-retry)>=0) {
        const char local_name[]="\x09" NAME;
        int status=aci_gap_set_discoverable(ADV_IND,160,240,STATIC_RANDOM_ADDR,NO_WHITE_LIST_USE,
                    sizeof(local_name)-1,local_name,0,NULL,6,12);
        if(check(status,"advertise")) { advertise=0;printf("BLE ADVERTISING\r\n"); }
        retry=HAL_GetTick()+1000;
      }
    }
    if(connected && subscribed) {
      /* Let discovery settle; central may reject or select other parameters. */
      if(request_parameters && (uint32_t)(HAL_GetTick()-connection_tick)>=5000) {
        int status=aci_l2cap_connection_parameter_update_request(connection_handle,6,12,0,400);
        printf("BLE REQUEST 7.5-15ms status=0x%02x\r\n",status);request_parameters=0;
      }
      uint8_t p[20];uint32_t epoch,tick,ms;int ready=SwingStream_GetClock(&epoch,&tick,&ms);
      if(boot_info_pending) {
        packet(p,4,0,boot_reset_csr,boot_flash_optr,ble_initializations,0x00000103U);
        if(aci_gatt_update_char_value(service,tx_char,0,20,p)==0) boot_info_pending=0;
        else send_failures++;
      } else if(count) {
        if((uint32_t)(HAL_GetTick()-get32(queue[head]+16))>250) { head=(head+1)%32;count--;dropped++; }
        else if(aci_gatt_update_char_value(service,tx_char,0,20,queue[head])==0) { head=(head+1)%32;count--; }
        else send_failures++;
      } else if(ping_pending) {
        packet(p,3,ready,ping_token,tick,epoch,ms);
        if(aci_gatt_update_char_value(service,tx_char,0,20,p)==0) ping_pending=0;else send_failures++;
      } else if((uint32_t)(HAL_GetTick()-last_heartbeat)>=1000) {
        packet(p,2,ready,heartbeat,HAL_GetTick(),dropped,send_failures);
        if(aci_gatt_update_char_value(service,tx_char,0,20,p)==0) { heartbeat++;last_heartbeat=HAL_GetTick(); }
        else send_failures++;
      }
    }
    HAL_Delay(1);
  }
}
