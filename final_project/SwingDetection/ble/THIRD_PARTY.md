# ST BlueNRG-MS source

Source: https://github.com/STMicroelectronics/x-cube-ble1

Pinned revision: `6acf7ba4d5a783408443ab44e0b604f188e5d103`.
Downloaded 2026-12-19. The `vendor/BlueNRG-MS` directory is copied from
`Middlewares/ST/BlueNRG-MS`; its original SLA0077 license and copyright notices
are retained. `firmware/bluenrg_conf.h` and `firmware/ble_list_utils.h` come from
the same revision's NUCLEO-L476RG SampleApp (SLA0077).

Local adaptation: `hci/hci_tl_patterns/Basic/hci_tl.c` polls the BLE level IRQ
and calls `hci_notify_asynch_evt(NULL)` inside the synchronous command response
wait loop. All SPI/HCI work stays in main context. The remaining vendor code is
unchanged. The B-L475E-IOT01A SPI bus implementation is in `firmware/ble_bus.c`.

Pin reference: https://github.com/zephyrproject-rtos/zephyr/blob/main/boards/st/disco_l475_iot1/disco_l475_iot1.dts
and the MB1297 board schematic. SPI3 PC10/11/12, CS PD13, reset PA8, IRQ PE6;
other shared SPI clients are deselected (Wi-Fi PE0, Sub-GHz PD9).
