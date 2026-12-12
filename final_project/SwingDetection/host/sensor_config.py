"""Supported physical units; old four-g recordings remain readable."""
DEFAULT_CONFIG = ('IMU6_V1', 104, 8, 1000)
SUPPORTED_CONFIGS = (('IMU6_V1', 52, 4, 1000), ('IMU6_V1', 52, 8, 1000), DEFAULT_CONFIG)


def accel_clip_mg(config):
    if config not in SUPPORTED_CONFIGS:
        raise ValueError('Unsupported IMU configuration')
    return config[2] * 975
