/**
 * lsm6dsl_simple.c — LSM6DSL 精簡驅動（暫存器定義參考 BSP 的 lsm6dsl.h）
 */
#include "lsm6dsl_simple.h"

static I2C_HandleTypeDef *s_hi2c = NULL;

static int write_reg(uint8_t reg, uint8_t val)
{
  return (HAL_I2C_Mem_Write(s_hi2c, LSM6DSL_I2C_ADDR, reg, I2C_MEMADD_SIZE_8BIT,
                            &val, 1, 10) == HAL_OK) ? 0 : -1;
}

static int read_regs(uint8_t reg, uint8_t *buf, uint16_t len)
{
  return (HAL_I2C_Mem_Read(s_hi2c, LSM6DSL_I2C_ADDR, reg, I2C_MEMADD_SIZE_8BIT,
                           buf, len, 10) == HAL_OK) ? 0 : -1;
}

int LSM6DSL_Init(I2C_HandleTypeDef *hi2c)
{
  uint8_t id = 0;
  s_hi2c = hi2c;

  if (read_regs(LSM6DSL_WHO_AM_I_REG, &id, 1) != 0) return -1;
  if (id != LSM6DSL_WHO_AM_I_VAL)                   return -2;

  /* CTRL3_C: BDU = 1 (讀取高低位元組時不會被更新), IF_INC = 1 (連續讀取自動遞增位址) */
  if (write_reg(LSM6DSL_CTRL3_C, 0x44) != 0) return -1;
  /* CTRL1_XL: ODR = 104 Hz (0100), FS = ±2 g (00) */
  if (write_reg(LSM6DSL_CTRL1_XL, 0x40) != 0) return -1;
  /* CTRL2_G : ODR = 104 Hz (0100), FS = ±250 dps (00) */
  if (write_reg(LSM6DSL_CTRL2_G, 0x40) != 0) return -1;

  HAL_Delay(20);   /* 等第一筆資料出來 */
  return 0;
}

static int read_xyz(uint8_t reg, float32_t sens, float32_t out[3])
{
  uint8_t b[6];
  if (read_regs(reg, b, 6) != 0) return -1;
  for (int i = 0; i < 3; i++)
  {
    int16_t raw = (int16_t)((uint16_t)b[2 * i + 1] << 8 | b[2 * i]);
    out[i] = (float32_t)raw * sens;
  }
  return 0;
}

int LSM6DSL_ReadAccel_mg(float32_t acc_mg[3])
{
  return read_xyz(LSM6DSL_OUTX_L_XL, LSM6DSL_ACC_SENS_2G, acc_mg);
}

int LSM6DSL_ReadGyro_dps(float32_t gyro_dps[3])
{
  int r = read_xyz(LSM6DSL_OUTX_L_G, LSM6DSL_GYRO_SENS_250, gyro_dps);
  for (int i = 0; i < 3; i++) gyro_dps[i] *= 0.001f;   /* mdps -> dps */
  return r;
}
