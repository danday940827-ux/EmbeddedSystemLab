#ifndef SWING_STREAM_H
#define SWING_STREAM_H
#include <stdint.h>
#include "gesture_detector.h"
int SwingStream_Init(void);
int SwingStream_GetClock(uint32_t *epoch,uint32_t *tick_ms,uint32_t *sample_ms);
void SwingStream_SetDirections(int8_t down,int8_t left);
void SwingStream_GetDirections(int8_t *down,int8_t *left);
int SwingStream_Poll(void (*sample)(uint32_t,uint32_t,const int16_t *,const int32_t *,const GestureDecision *,uint32_t));
#endif
