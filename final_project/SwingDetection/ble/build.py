"""Build standalone BLE firmware; never modifies IDE outputs or flashes.

Usage: python build.py [--hand right|left] [--gcc /path/to/arm-none-eabi-gcc]
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
SWING = ROOT.parent
FW = SWING / 'firmware'
APP = FW / 'Projects/B-L475E-IOT01A/Applications/WiFi/WiFi_Client_Server'
IDE = APP / 'STM32CubeIDE'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hand', choices=['right', 'left'], default='right')
    parser.add_argument('--gcc', default=os.environ.get('ARM_GCC') or shutil.which('arm-none-eabi-gcc'))
    args = parser.parse_args()
    if not args.gcc:
        candidates = sorted(Path('C:/ST').glob('STM32CubeIDE_*/STM32CubeIDE/plugins/*gnu-tools*/tools/bin/arm-none-eabi-gcc.exe'))
        if not candidates:
            parser.error('Set ARM_GCC or --gcc to the installed ARM GCC executable')
        args.gcc = str(candidates[-1])
    gcc = Path(args.gcc).resolve()
    out = ROOT / 'build' / args.hand
    out.mkdir(parents=True, exist_ok=True)
    vendor = ROOT / 'vendor/BlueNRG-MS'
    includes = [ROOT/'firmware', APP/'Inc', APP.parent/'Common/Inc',
                FW/'Drivers/CMSIS/Include', FW/'Drivers/CMSIS/Device/ST/STM32L4xx/Include',
                FW/'Drivers/STM32L4xx_HAL_Driver/Inc', FW/'Drivers/BSP/B-L475E-IOT01',
                vendor/'includes', vendor/'utils', vendor/'hci/hci_tl_patterns/Basic']
    sources = [ROOT/'firmware/main.c', ROOT/'firmware/ble_bus.c', ROOT/'firmware/imu_startup.c',
               IDE/'Application/User/swing_stream.c', IDE/'Application/User/syscalls.c',
               IDE/'Application/User/sysmem.c', APP/'Src/system_stm32l4xx.c',
               IDE/'Application/Startup/startup_stm32l475vgtx.s',
               FW/'Drivers/BSP/B-L475E-IOT01/stm32l475e_iot01.c',
               FW/'Drivers/BSP/B-L475E-IOT01/stm32l475e_iot01_accelero.c',
               FW/'Drivers/BSP/Components/lsm6dsl/lsm6dsl.c',
               vendor/'hci/hci_le.c', vendor/'hci/hci_tl_patterns/Basic/hci_tl.c',
               vendor/'utils/ble_list.c']
    sources += [vendor/'hci/controller'/name for name in
                ['bluenrg_gap_aci.c','bluenrg_gatt_aci.c','bluenrg_hal_aci.c','bluenrg_l2cap_aci.c']]
    hal = ['hal','hal_cortex','hal_dma','hal_flash','hal_flash_ex','hal_gpio',
           'hal_i2c','hal_i2c_ex','hal_pwr','hal_pwr_ex','hal_rcc','hal_rcc_ex',
           'hal_spi','hal_spi_ex','hal_uart','hal_uart_ex']
    sources += [FW/'Drivers/STM32L4xx_HAL_Driver/Src'/f'stm32l4xx_{name}.c' for name in hal]
    arch = ['-mcpu=cortex-m4','-mthumb','-mfpu=fpv4-sp-d16','-mfloat-abi=hard']
    flags = arch + ['-std=gnu11','-Os','-g3','-DUSE_HAL_DRIVER','-DUSE_STM32L475E_IOT01',
                    '-DSTM32L475xx','-ffunction-sections','-fdata-sections','-Wall','-Wextra',
                    '--specs=nano.specs']
    if args.hand == 'left':
        flags += ['-DBOARD_HAND_LEFT']
    flags += [f'-I{path}' for path in includes]
    objects = []
    for i, source in enumerate(sources):
        obj = out / f'{i:02}_{source.stem}.o'
        strict = ['-Werror'] if source.parent == ROOT/'firmware' else []
        subprocess.run([str(gcc), *flags, *strict, '-c', str(source), '-o', str(obj)], check=True)
        objects.append(str(obj))
    elf = out/'SwingBLE.elf'
    subprocess.run([str(gcc),*arch,'-o',str(elf),*objects,
                    f'-T{IDE / "STM32L475VGTX_FLASH.ld"}', '--specs=nosys.specs',
                    '--specs=nano.specs','-static','-Wl,--gc-sections',f'-Wl,-Map={out / "SwingBLE.map"}',
                    '-Wl,--start-group','-lc','-lm','-Wl,--end-group'],check=True)
    suffix = '.exe' if gcc.suffix == '.exe' else ''
    subprocess.run([str(gcc.with_name('arm-none-eabi-objcopy'+suffix)), '-O','ihex',str(elf),str(out/'SwingBLE.hex')],check=True)
    subprocess.run([str(gcc.with_name('arm-none-eabi-size'+suffix)),str(elf)],check=True)
    print(f'BLE {args.hand}: {elf}; no board flashed')


if __name__ == '__main__':
    main()
