#ifndef TEST_IMU_BSP_H
#define TEST_IMU_BSP_H
#include <stdint.h>
#define HAL_OK 0U
#define ACCELERO_OK 0U
#define LSM6DSL_ACC_GYRO_I2C_ADDRESS_LOW 0xD4
#define LSM6DSL_ACC_GYRO_WHO_AM_I_REG 0x0F
#define LSM6DSL_ACC_GYRO_WHO_AM_I 0x6A
typedef struct { uint32_t ISR, CR1, IDR; } TestRegisters;
extern TestRegisters test_i2c, test_gpio;
#define DISCOVERY_I2Cx (&test_i2c)
#define DISCOVERY_I2Cx_SCL_SDA_GPIO_PORT (&test_gpio)
#define DISCOVERY_I2Cx_SCL_PIN (1U<<10)
#define DISCOVERY_I2Cx_SDA_PIN (1U<<11)
uint32_t HAL_GetTick(void);
void HAL_Delay(uint32_t ms);
void SENSOR_IO_Init(void);
void SENSOR_IO_DeInit(void);
uint16_t SENSOR_IO_ReadMultiple(uint8_t addr,uint8_t reg,uint8_t *data,uint16_t length);
unsigned BSP_ACCELERO_Init(void);
#endif
