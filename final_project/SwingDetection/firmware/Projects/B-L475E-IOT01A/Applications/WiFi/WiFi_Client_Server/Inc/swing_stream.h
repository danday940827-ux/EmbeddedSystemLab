#ifndef SWING_STREAM_H
#define SWING_STREAM_H
#include <stdint.h>
int SwingStream_Init(void);
int SwingStream_Poll(void (*sample)(uint32_t,uint32_t,const int16_t *,int,uint32_t));
#endif
