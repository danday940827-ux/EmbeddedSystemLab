/**
 * lsm6dsl_simple.h — 板上 LSM6DSL（3 軸加速度計 + 3 軸陀螺儀）的精簡驅動
 * 直接使用 CubeMX 產生的 hi2c2（PB10 = SCL, PB11 = SDA）
 */
#ifndef LSM6DSL_SIMPLE_H
#define LSM6DSL_SIMPLE_H

#include "main.h"
#include "arm_math.h"

#define LSM6DSL_I2C_ADDR      0xD4U   /* 7-bit 0x6A 左移一位 (SA0 = 0) */
#define LSM6DSL_WHO_AM_I_REG  0x0FU
#define LSM6DSL_WHO_AM_I_VAL  0x6AU
#define LSM6DSL_CTRL1_XL      0x10U   /* 加速度計 ODR / 量程 */
#define LSM6DSL_CTRL2_G       0x11U   /* 陀螺儀 ODR / 量程 */
#define LSM6DSL_CTRL3_C       0x12U   /* BDU, IF_INC */
#define LSM6DSL_OUTX_L_G      0x22U
#define LSM6DSL_OUTX_L_XL     0x28U

#define LSM6DSL_ACC_SENS_2G   0.061f  /* mg / LSB   (±2 g)     */
#define LSM6DSL_GYRO_SENS_250 8.75f   /* mdps / LSB (±250 dps) */

/* 回傳 0 = 成功；-1 = I2C 失敗；-2 = WHO_AM_I 不符 */
int LSM6DSL_Init(I2C_HandleTypeDef *hi2c);
int LSM6DSL_ReadAccel_mg(float32_t acc_mg[3]);
int LSM6DSL_ReadGyro_dps(float32_t gyro_dps[3]);

#endif /* LSM6DSL_SIMPLE_H */
