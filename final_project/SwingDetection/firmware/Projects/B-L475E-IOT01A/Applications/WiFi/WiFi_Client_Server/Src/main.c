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
#include "mode_control.h"
#include "build_profile.h"
#include "es_wifi_io.h"
#include "stm32l475e_iot01_accelero.h"

/* Set 1 for serial-only diagnostics, 0 for Wi-Fi sensor streaming. */
#define LAB2_SENSOR_ONLY 0
#define ACCEL_PRINT_PERIOD_MS 200U

/* Private defines -----------------------------------------------------------*/

#define TERMINAL_USE

/* Update SSID and PASSWORD with own Access point settings */
#include "wifi_config_local.h"
#include "detector_config.h"

#include "board_profile.h"
uint8_t RemoteIP[] = BOARD_REMOTE_IP;
#define RemotePORT BOARD_REMOTE_PORT

#define WIFI_WRITE_TIMEOUT 200


#if defined (TERMINAL_USE)
#define TERMOUT(...)  printf(__VA_ARGS__)
#else
#define TERMOUT(...)
#endif

#if SWING_DEMO_BUILD
#define DETAILOUT(...) ((void)0)
#else
#define DETAILOUT(...) TERMOUT(__VA_ARGS__)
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
static uint32_t net_send_calls,net_send_failures,net_send_max_ms,net_send_last_ms,net_poll_max_ms;
static unsigned event_queue_high_water;
static int SendLine(const char *line, uint16_t length)
{
  uint16_t offset = 0;
  while (offset < length)
  {
    uint16_t sent = 0, remaining = length - offset;
    uint32_t begin=HAL_GetTick();
    WIFI_Status_t status=WIFI_SendData(0, (const uint8_t *)line + offset, remaining,
                                      &sent, WIFI_WRITE_TIMEOUT);
    net_send_last_ms=(uint32_t)(HAL_GetTick()-begin); net_send_calls++;
    if (net_send_last_ms>net_send_max_ms) net_send_max_ms=net_send_last_ms;
    if (status != WIFI_STATUS_OK || sent == 0 || sent > remaining) {
      net_send_failures++; return 0;
    }
    offset += sent;
  }
  return 1;
}




/* Main-context queues: drop oldest DATA when offline; retain EVENT for retry.
 * No sensor bus or Wi-Fi calls in interrupt context. */
typedef struct { uint32_t seq, ms; int16_t xyz[3]; int32_t gyro[3]; GestureDecision trace; } Sample;
typedef struct { uint32_t id, ms; GestureKind kind; uint32_t epoch,queued_tick,attempts,decision_lag; } Event;
#if !SWING_DEMO_BUILD
static Sample samples[256];
#endif
static Event events[64];
static unsigned sr, sw, sn, er, ew, en;
static uint32_t data_dropped, events_dropped;
static uint32_t accel_clip_samples,gyro_clip_samples,clip_cancelled,last_clip_ms;
static uint8_t last_clip_reason;
static uint32_t gesture_total, sample_gaps, don_total, ka_total, unknown_total;
#if SWING_DEMO_BUILD
static StreamMode stream_mode = MODE_EVENT_ONLY;
#else
static StreamMode stream_mode = MODE_DEBUG;
#endif
static CommandBuffer command_buffer;
static uint32_t last_command_poll, last_heartbeat, last_host_command;
static uint32_t last_diagnostic, recovery_attempt;
#if !SWING_DEMO_BUILD
static uint32_t recovery_dropped;
typedef struct { uint32_t attempt,stage,start,duration,ok; } RecoveryStage;
static RecoveryStage recovery_records[32];
static unsigned recovery_read,recovery_count;
#endif
static void RecordRecovery(uint32_t stage,uint32_t start,int ok) {
#if SWING_DEMO_BUILD
  if (!ok) TERMOUT("RECOVERY FAILED stage=%lu duration=%lu\r\n",
    (unsigned long)stage,(unsigned long)(uint32_t)(HAL_GetTick()-start));
#else
  RecoveryStage record={recovery_attempt,stage,start,(uint32_t)(HAL_GetTick()-start),(uint32_t)(ok!=0)};
  if (recovery_count==32) { recovery_read=(recovery_read+1)%32; recovery_count--; recovery_dropped++; }
  recovery_records[(recovery_read+recovery_count)%32]=record; recovery_count++;
  DETAILOUT("RECOVERY attempt=%lu stage=%lu duration=%lu ok=%lu\r\n",
    (unsigned long)record.attempt,(unsigned long)stage,(unsigned long)record.duration,(unsigned long)record.ok);
#endif
}
static void SamplingDelay(uint32_t delay);
static void RecoveryDelay(void) {
  uint32_t begin=HAL_GetTick();
  SamplingDelay(3000);
  RecordRecovery(5,begin,1);
}

static void QueueSample(uint32_t seq,uint32_t ms,const int16_t *xyz,const int32_t *gyro,const GestureDecision *decision,uint32_t id) {
#if SWING_DEMO_BUILD
  (void)seq; (void)xyz; (void)gyro;
#endif
  gesture_total=id;
  if (decision->cancel_reason) {
    if (decision->cancel_reason&1U) accel_clip_samples++;
    if (decision->cancel_reason&2U) gyro_clip_samples++;
    if (decision->candidate_cancelled) clip_cancelled++;
    last_clip_ms=ms; last_clip_reason=decision->cancel_reason;
    DETAILOUT("CLIP time=%lu reason=%u candidate_cancelled=%u\r\n",(unsigned long)ms,
      (unsigned)last_clip_reason,(unsigned)decision->candidate_cancelled);
  }
  #if !SWING_DEMO_BUILD
  if (stream_mode==MODE_DEBUG) {
  if (sn==256) { sr=(sr+1)%256; sn--; data_dropped++; }
  samples[sw]=(Sample){seq,ms,{xyz[0],xyz[1],xyz[2]},{gyro[0],gyro[1],gyro[2]},*decision};
  sw=(sw+1)%256; sn++;
  }
  #endif
  GestureKind kind=decision->kind;
  if (kind!=GESTURE_NONE)
    DETAILOUT("CANDIDATE src=%u gyro=%s accel=%s result=%s onset=%lu decision=%lu\r\n",
      (unsigned)decision->trigger_mask,Gesture_Name(decision->gyro_kind),Gesture_Name(decision->accel_kind),
      Gesture_Name(kind),(unsigned long)decision->onset_ms,(unsigned long)decision->decision_ms);
  if (kind!=GESTURE_NONE)
    DETAILOUT("DIRECTION early_y=%d early_z=%d accepted=%u\r\n",
      (int)decision->direction_sign[1],(int)decision->direction_sign[2],(unsigned)decision->direction_ok);
  if (kind==GESTURE_UNKNOWN) unknown_total++;
  if (kind==GESTURE_DON || kind==GESTURE_KA) {
    if (kind==GESTURE_DON) don_total++; else ka_total++;
    DETAILOUT("GESTURE %s: id=%lu peak=%lu decision=%lu latency=%lu ms\r\n",
      Gesture_Name(kind),(unsigned long)id,(unsigned long)decision->peak_ms,
      (unsigned long)decision->decision_ms,
      (unsigned long)(uint32_t)(decision->decision_ms-decision->onset_ms));
    if (en==64) { events_dropped++; return; }
    uint32_t epoch,clock_tick,clock_sample;
    SwingStream_GetClock(&epoch,&clock_tick,&clock_sample);
    events[ew]=(Event){id,decision->peak_ms,kind,epoch,HAL_GetTick(),0,(uint32_t)(decision->decision_ms-decision->peak_ms)}; ew=(ew+1)%64; en++;
    if (en>event_queue_high_water) event_queue_high_water=en;
  }
}
static void ServiceSamples(void) {
  static uint32_t last_report;
  int result=SwingStream_Poll(QueueSample);
  uint32_t now=HAL_GetTick();
  if ((uint32_t)(now-last_report)>=5000U) {
    last_report=now;
    DETAILOUT("QUEUES: data=%u events=%u data_drop=%lu event_drop=%lu\r\n",
      sn,en,(unsigned long)data_dropped,(unsigned long)events_dropped);
  }
  if (result<0) sample_gaps++;
  if (result<0) TERMOUT("SAMPLE GAP: %s (detector reset); data_drop=%lu event_drop=%lu\r\n",
    result==-2?"FIFO overrun":"I2C error",(unsigned long)data_dropped,(unsigned long)events_dropped);
}
static void SamplingDelay(uint32_t delay) {
  uint32_t start=HAL_GetTick();
  while ((uint32_t)(HAL_GetTick()-start)<delay) { ServiceSamples(); HAL_Delay(5); }
}
static int FlushQueues(void) {
#if SWING_DEMO_BUILD
  char batch[128];
#else
  char batch[1100]; unsigned n=0, take=0;
#endif
  /* Send events first. Pop only after complete send, enabling reconnect retry. */
  while (en) {
    events[er].attempts++;
    Event e=events[er];
    #if !SWING_DEMO_BUILD
    uint32_t send_tick=HAL_GetTick();
    int len=snprintf(batch,sizeof(batch),
      "EVENT_TIMING,1,%lu,%lu,%lu,%lu,%lu,%u,%lu,%lu\nEVENT_SYNC,1,%lu,%lu,%lu,%s\n",
      (unsigned long)e.epoch,(unsigned long)e.id,(unsigned long)e.queued_tick,
      (unsigned long)send_tick,(unsigned long)(uint32_t)(send_tick-e.queued_tick),en,(unsigned long)e.attempts,(unsigned long)e.decision_lag,
      (unsigned long)e.epoch,(unsigned long)e.id,(unsigned long)e.ms,Gesture_Name(e.kind));
    #else
    int len=snprintf(batch,sizeof(batch),"EVENT_SYNC,1,%lu,%lu,%lu,%s\n",
      (unsigned long)e.epoch,(unsigned long)e.id,(unsigned long)e.ms,Gesture_Name(e.kind));
    #endif
    if (len<=0 || len>=(int)sizeof(batch) || !SendLine(batch,(uint16_t)len)) return 0;
    er=(er+1)%64; en--; ServiceSamples();
  }
  #if !SWING_DEMO_BUILD
  while (take<sn && take<16) {
    Sample *s=&samples[(sr+take)%256];
    GestureDecision *d=&s->trace;
    char line[640]; unsigned used=0;
    for (unsigned j=0;j<d->peak_trace_count;j++) {
      PeakTrace *t=&d->peak_traces[j];
      int count=snprintf(line+used,sizeof(line)-used,"PEAK_TRACE,%lu,%lu,%lu,%u,%u,%ld,%ld\n",
        (unsigned long)s->ms,(unsigned long)t->onset_ms,(unsigned long)t->peak_ms,
        (unsigned)t->axis,(unsigned)t->reason,(long)t->peak_mdps,(long)t->opposite_mdps);
      if (count<=0 || count>=(int)(sizeof(line)-used)) return 0;
      used+=(unsigned)count;
    }
    if (!d->peak_trace_count && (d->started || d->kind || d->cancel_reason || d->gap_cancelled)) {
      int count=snprintf(line,sizeof(line),"TRACE,%lu,%u,%lu,%lu,%lu,%u,%u,%u,%u,%d,%d,%u,%u,%u,%u,%u\n",
        (unsigned long)s->ms,(unsigned)(d->started ? 1 : d->kind ? 2 : 3),
        (unsigned long)d->onset_ms,(unsigned long)d->decision_ms,(unsigned long)d->peak_ms,
        (unsigned)d->kind,(unsigned)d->gyro_kind,(unsigned)d->accel_kind,(unsigned)d->trigger_mask,
        (int)d->direction_sign[1],(int)d->direction_sign[2],(unsigned)d->direction_ok,
        (unsigned)d->cancel_reason,(unsigned)d->candidate_cancelled,(unsigned)d->gap_cancelled,(unsigned)d->duplicate_peak);
      if (count<=0 || count>=(int)sizeof(line)) return 0;
      used=(unsigned)count;
    }
    int len=snprintf(line+used,sizeof(line)-used,"IMU,%lu,%lu,%d,%d,%d,%ld,%ld,%ld\n",
      (unsigned long)s->seq,(unsigned long)s->ms,s->xyz[0],s->xyz[1],s->xyz[2],
      (long)s->gyro[0],(long)s->gyro[1],(long)s->gyro[2]);
    if (len<=0 || (unsigned)len>=sizeof(line)-used) return 0;
    used+=(unsigned)len;
    if (used>=sizeof(batch)-n) break;
    memcpy(batch+n,line,used); n+=used; take++;
  }
  if (n && !SendLine(batch,(uint16_t)n)) return 0;
  sr=(sr+take)%256; sn-=take;
  #endif
  return 1;
}

/* Commands and network I/O stay in main context. No receive on every sample:
 * poll at most 10 Hz with a short module socket-read wait. SPI/AT command
 * overhead is additional; FIFO continues sampling during these calls. */
static int HandleCommand(const char *line) {
  uint32_t id=0;
  StreamMode requested=stream_mode;
  int8_t down=0,left=0;
  int dir=line ? Direction_Parse(line,&id,&down,&left) : 0;
  if (dir) {
    last_host_command=HAL_GetTick();
    if (dir==2) {
      SwingStream_SetDirections(down,left);
      TERMOUT("DIRECTION CONFIG: down=%d left=%d\r\n",(int)down,(int)left);
    }
    SwingStream_GetDirections(&down,&left);
    char ack[80];
    int length=snprintf(ack,sizeof(ack),"ACK,%lu,DIRECTION,%d,%d\n",(unsigned long)id,(int)down,(int)left);
    return length>0 && length<(int)sizeof(ack) && SendLine(ack,(uint16_t)length);
  }
  int result=line ? Mode_Parse(line,&id,&requested) : 0;
  if (result) last_host_command=HAL_GetTick();
  char reply[96];
#if SWING_DEMO_BUILD
  /* Valid DEBUG requests receive an ACK of the actual, fixed event-only mode.
   * Do not touch detector state or expose a raw-data path in demo firmware. */
  requested=MODE_EVENT_ONLY;
#endif
  if (result==2 && requested!=stream_mode) {
    stream_mode=requested;
    sr=sw=sn=0; /* Never replay DATA from before a mode boundary. */
    TERMOUT("MODE: %s\r\n",Mode_Name(stream_mode));
  }
  int n=result ? snprintf(reply,sizeof(reply),"ACK,%lu,MODE,%s\n",
      (unsigned long)id,Mode_Name(stream_mode)) :
      snprintf(reply,sizeof(reply),"ERR,%lu,BAD_COMMAND\n",(unsigned long)id);
  return n>0 && n<(int)sizeof(reply) && SendLine(reply,(uint16_t)n);
}
static int PollCommands(void) {
  uint32_t now=HAL_GetTick();
  if ((uint32_t)(now-last_command_poll)<100U) return 1;
  last_command_poll=now;
  uint8_t data[128]; uint16_t received=0;
  uint32_t poll_begin=HAL_GetTick();
  WIFI_Status_t result=WIFI_ReceiveData(0,data,sizeof(data),&received,10);
  uint32_t poll_ms=(uint32_t)(HAL_GetTick()-poll_begin);
  if (poll_ms>net_poll_max_ms) net_poll_max_ms=poll_ms;
  ServiceSamples();
  if (result!=WIFI_STATUS_OK || received>sizeof(data)) {
    TERMOUT("TCP RX ERROR: reconnecting (status=%d).\r\n",(int)result);
    return 0;
  }
  return Mode_Feed(&command_buffer,data,received,HandleCommand);
}
static int SendHeartbeat(void) {
  uint32_t now=HAL_GetTick();
  if ((uint32_t)(now-last_heartbeat)<1000U) return 1;
#if SWING_DEMO_BUILD
  char line[320];
#else
  char line[640];
#endif
  int n=snprintf(line,sizeof(line),"STATUS,%lu,%s,%lu,%lu,%lu,%lu\n",
    (unsigned long)now,Mode_Name(stream_mode),(unsigned long)gesture_total,
    (unsigned long)data_dropped,(unsigned long)events_dropped,(unsigned long)sample_gaps);
  if (n<=0 || n>=(int)sizeof(line)) return 0;
  uint32_t epoch,clock_tick,clock_sample;
  if (SwingStream_GetClock(&epoch,&clock_tick,&clock_sample)) {
    int extra=snprintf(line+n,sizeof(line)-(unsigned)n,"SAMPLE_CLOCK,1,%lu,%lu,%lu\n",
      (unsigned long)epoch,(unsigned long)clock_tick,(unsigned long)clock_sample);
    if (extra<=0 || extra>=(int)(sizeof(line)-(unsigned)n)) return 0;
    n+=extra;
  }
#if SWING_DEMO_BUILD
  /* One send per heartbeat; append only low-rate health counters. */
  int report_health=(uint32_t)(now-last_diagnostic)>=5000U;
  if (report_health) {
    int extra=snprintf(line+n,sizeof(line)-(unsigned)n,
      "COUNTS,%lu,%lu,%lu,%lu\nDIAG,%lu,%lu,%lu,%lu,%lu,%u\n",
      (unsigned long)now,(unsigned long)don_total,(unsigned long)ka_total,(unsigned long)unknown_total,
      (unsigned long)now,(unsigned long)accel_clip_samples,(unsigned long)gyro_clip_samples,
      (unsigned long)clip_cancelled,(unsigned long)last_clip_ms,(unsigned)last_clip_reason);
    if (extra<=0 || extra>=(int)(sizeof(line)-(unsigned)n)) return 0;
    n+=extra;
  }
  if (!SendLine(line,(uint16_t)n)) return 0;
  last_heartbeat=now;
  if (report_health) last_diagnostic=now;
  return 1;
#else
  unsigned report_count=0;
  while (report_count<recovery_count && report_count<4) {
    RecoveryStage *r=&recovery_records[(recovery_read+report_count)%32];
    int extra=snprintf(line+n,sizeof(line)-(unsigned)n,"RECOVERY,1,%lu,%lu,%lu,%lu,%lu,%lu\n",
      (unsigned long)r->attempt,(unsigned long)r->stage,(unsigned long)r->start,
      (unsigned long)r->duration,(unsigned long)r->ok,(unsigned long)recovery_dropped);
    if (extra<=0 || extra>=(int)(sizeof(line)-(unsigned)n)) return 0;
    n+=extra; report_count++;
  }
  /* Piggyback the clock pair: no extra blocking Wi-Fi send per heartbeat. */
  if (!SendLine(line,(uint16_t)n)) return 0;
  recovery_read=(recovery_read+report_count)%32; recovery_count-=report_count;
  last_heartbeat=now;
  if ((uint32_t)(now-last_diagnostic)<2000U) return 1;
  n=snprintf(line,sizeof(line),"COUNTS,%lu,%lu,%lu,%lu\n",(unsigned long)now,
    (unsigned long)don_total,(unsigned long)ka_total,(unsigned long)unknown_total);
  if (n>0 && n<(int)sizeof(line)) {
    int extra=snprintf(line+n,sizeof(line)-(unsigned)n,"NET_DIAG,1,%lu,%lu,%lu,%lu,%lu,%lu,%u,%u\n",
      (unsigned long)HAL_GetTick(),(unsigned long)net_send_calls,(unsigned long)net_send_failures,
      (unsigned long)net_send_last_ms,(unsigned long)net_send_max_ms,(unsigned long)net_poll_max_ms,
      en,event_queue_high_water);
    if (extra<=0 || extra>=(int)(sizeof(line)-(unsigned)n)) return 0;
    n+=extra;
  }
  if (n<=0 || n>=(int)sizeof(line) || !SendLine(line,(uint16_t)n)) return 0;
  int8_t down,left; SwingStream_GetDirections(&down,&left);
  n=snprintf(line,sizeof(line),"DIRECTION,%d,%d\n",(int)down,(int)left);
  if (n<=0 || n>=(int)sizeof(line) || !SendLine(line,(uint16_t)n)) return 0;
  n=snprintf(line,sizeof(line),"DIAG,%lu,%lu,%lu,%lu,%lu,%u\n",(unsigned long)now,
    (unsigned long)accel_clip_samples,(unsigned long)gyro_clip_samples,(unsigned long)clip_cancelled,
    (unsigned long)last_clip_ms,(unsigned)last_clip_reason);
  if (n<=0 || n>=(int)sizeof(line) || !SendLine(line,(uint16_t)n)) return 0;
  last_diagnostic=now;
  return 1;
#endif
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

  TERMOUT("FIRMWARE " SWING_BUILD_LABEL " " SWING_HAND_LABEL " " SWING_FIRMWARE_VERSION "\r\n");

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
#if SWING_USE_PEAK_V1
#ifdef BOARD_HAND_LEFT
  TERMOUT("LEFT PEAK PROFILE: +GY=DON -GZ=KA; raw IMU unchanged\r\n");
#else
  TERMOUT("GESTURE READY: PEAK_V1 IMU6 104Hz start=90dps drop=40dps ratio=%u/%u lockout=80ms; fixed +GY=DON +GZ=KA\r\n",
    (unsigned)SWING_PEAK_RATIO_NUM,(unsigned)SWING_PEAK_RATIO_DEN);
#endif
#elif GESTURE_RECOVERY_ENABLED
  TERMOUT("GESTURE READY: DON/KA, IMU6 104Hz +/-8g +/-1000dps; trigger=500mg OR 90dps window=200ms cooldown=250ms quiet=4samples\r\n");
#else
  TERMOUT("GESTURE READY: TEMP TEST recovery=OFF (cooldown OFF, quiet OFF); window=200ms, direction/classification ON\r\n");
#endif
  while (1) {
    recovery_attempt++;
    ServiceSamples();
    uint32_t stage_begin=HAL_GetTick();
    TERMOUT("RECOVERY BEGIN wifi_init\r\n");
    WIFI_Status_t stage_status=WIFI_Init();
    RecordRecovery(2,stage_begin,stage_status==WIFI_STATUS_OK);
    if (stage_status!=WIFI_STATUS_OK) {
#ifdef BOARD_HAND_LEFT
      TERMOUT("LEFT WIFI INIT FAILED\r\n");
#endif
      RecoveryDelay(); continue;
    }
    ServiceSamples();
    #ifdef BOARD_HAND_LEFT
    TERMOUT("LEFT WIFI CONNECTING\r\n");
#endif
    stage_begin=HAL_GetTick();
    TERMOUT("RECOVERY BEGIN ap_join\r\n");
    stage_status=WIFI_Connect(SSID,PASSWORD,WIFI_ECN_WPA2_PSK);
    RecordRecovery(3,stage_begin,stage_status==WIFI_STATUS_OK);
    if (stage_status!=WIFI_STATUS_OK) {
#ifdef BOARD_HAND_LEFT
      TERMOUT("LEFT WIFI JOIN FAILED\r\n");
#endif
      RecoveryDelay(); continue;
    }
    ServiceSamples();
#ifdef BOARD_HAND_LEFT
    TERMOUT("LEFT WIFI JOINED; TCP %u.%u.%u.%u:%u\r\n", RemoteIP[0],RemoteIP[1],RemoteIP[2],RemoteIP[3],RemotePORT);
#endif
    stage_begin=HAL_GetTick();
    TERMOUT("RECOVERY BEGIN tcp_connect\r\n");
    stage_status=WIFI_OpenClientConnection(0,WIFI_TCP_PROTOCOL,"SWING",RemoteIP,RemotePORT,0);
    RecordRecovery(4,stage_begin,stage_status==WIFI_STATUS_OK);
    if (stage_status==WIFI_STATUS_OK) {
      TERMOUT("TCP connected; mode=%s, commands enabled.\r\n",Mode_Name(stream_mode));
      memset(&command_buffer,0,sizeof(command_buffer));
      last_command_poll=HAL_GetTick()-100U;
      last_heartbeat=HAL_GetTick()-1000U;
      last_diagnostic=HAL_GetTick()-2000U;
      last_host_command=HAL_GetTick();
      BSP_LED_Off(LED2);
#if SWING_USE_PEAK_V1
      char info[224];
      snprintf(info,sizeof(info),
        SWING_BUILD_RECORD "INFO,IMU6_V1,104,8,1000\nCLASSIFIER,TAIKO_PEAK_V1\n"
        "PEAK_CONFIG,1,104,90000,40000,400,%u,%u,80,55\n",
        (unsigned)SWING_PEAK_RATIO_NUM,(unsigned)SWING_PEAK_RATIO_DEN);
#else
      const char info[]=SWING_BUILD_RECORD "INFO,IMU6_V1,104,8,1000\nCLASSIFIER,TAIKO_DIRECTION_V4\nTRACE_CONFIG,1,104,200,0,1,"
#if GESTURE_DIRECTION_POST_ONSET_ONLY
        "1\n";
#else
        "0\n";
#endif
#endif
      if (SendLine(info,(uint16_t)strlen(info))) {
        while (1) {
        ServiceSamples();
        if ((uint32_t)(HAL_GetTick()-last_host_command)>=6000U) {
          TERMOUT("HOST LEASE TIMEOUT: resetting Wi-Fi and reconnecting\r\n");
          break;
        }
        if (!PollCommands()) break;
        ServiceSamples();
        if (!FlushQueues() || !SendHeartbeat()) break;
        HAL_Delay(5);
        }
      }
    }
    BSP_LED_On(LED2);
    /* Avoid further AT commands on an unresponsive/desynchronized module.
     * Reset only Wi-Fi: retain MCU clock, detector configuration and event retry queue. */
    stage_begin=HAL_GetTick();
    TERMOUT("RECOVERY BEGIN wifi_reset\r\n");
    int reset_status=SPI_WIFI_ResetModule();
    RecordRecovery(1,stage_begin,reset_status==0);
    ServiceSamples();
    RecoveryDelay();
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
