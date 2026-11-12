/**
 * sensor_fir.h — Lab7 Part B：加速度計低通 FIR 濾波器參數與測試資料
 * 係數與測試資料由 pc_tools/design_sensor_fir.py 產生（sensor_fir_data.c）
 */
#ifndef SENSOR_FIR_H
#define SENSOR_FIR_H

#include "arm_math.h"

#define SENSOR_FS_HZ        100U   /* 取樣率 (Hz)：TIM6 每 10 ms 觸發一次 */
#define SENSOR_FC_HZ        5U     /* 低通截止頻率 (Hz) */
#define SENSOR_NUM_TAPS     29U    /* fir1(28, 5/50) */
#define SENSOR_BLOCK_SIZE   10U    /* 每收滿 10 筆 (100 ms) 處理一次 */
#define SENSOR_TEST_LEN     300U   /* 已知訊號測試長度 (3 秒) */
#define SENSOR_SNR_THRESHOLD 100.0f /* float32 對 double 參考值，SNR 應遠大於 100 dB */

extern const float32_t sensorFirCoeffs[SENSOR_NUM_TAPS];
extern float32_t sensorTestInput[SENSOR_TEST_LEN];  /* sin(1Hz) + 0.5 sin(20Hz) */
extern float32_t sensorTestRef[SENSOR_TEST_LEN];    /* PC (scipy) 算出的參考輸出 */

#endif /* SENSOR_FIR_H */
