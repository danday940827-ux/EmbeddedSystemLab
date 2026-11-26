#ifndef TEST_ACCEL_H
#define TEST_ACCEL_H
#include <stdint.h>
#define LSM6DSL_ACC_GYRO_I2C_ADDRESS_LOW 0xD4
int SENSOR_IO_ReadMultiple(uint8_t addr,uint8_t reg,uint8_t *data,uint16_t n);
void SENSOR_IO_Write(uint8_t addr,uint8_t reg,uint8_t value);
#endif
