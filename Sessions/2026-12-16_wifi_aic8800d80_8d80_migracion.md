# 2026-12-16 — wifi_aic8800d80_8d80_migracion

## Tema
Identificación y procedimiento de instalación del dongle USB WiFi AICSemi AIC8800D80 (`a69c:8d80`) para la mini PC nueva (migración).

## Contexto
- En la laptop vieja (Linux Mint 22.1 Xia, kernel `6.8.0-155-generic`, x86_64, 4 GB RAM, Secure Boot enabled) se conectó un pendrive WiFi USB que no era reconocido como interfaz de red. Se pidió identificar el chip exacto y ver qué driver/firmware haría falta.
- El usuario aclaró que la laptop vieja es solo la máquina de trabajo actual: el dongle es para la **mini PC HP EliteDesk 805 G6** (recién llegada, sin WiFi en placa, aún sin monitor DisplayPort). Se pidió documentar el procedimiento de forma reproducible/ejecutable para cuando se active la mini PC (parte del proceso de migración).

## Decisiones (usuario)
1. Proceder con la identificación y la preparación del procedimiento de instalación (confirmado al pasar a modo Build). La instalación real NO se ejecutó en esta laptop: el destino es la mini PC.
2. Guardar los pasos de forma que se puedan ejecutar en la nueva PC (esta sesión).

## Actividades
- **Detección (laptop vieja):** `lsusb` confirmó `Bus 001 Device 005 ID a69c:8d80 aicsemi AIC Wlan` (USB 2.0 480 Mbps, 1 interfaz `Vendor Specific FF/FF/FF`, `bMaxPower 500mA`, `bcdDevice 1.00`, serial `20220103`, `Driver=[none]`). Sin interfaz Wi-Fi nueva en `ip -br link`; sin módulo `aic*` cargado (`lsmod`); `modinfo aic8800_fdrv` inexistente.
- **Contexto sistema:** Mint 22.1, kernel `6.8.0-155-generic`, x86_64, `dkms/gcc/make` y headers presentes, `mokutil --sb-state = SecureBoot enabled`, sin paquetes `aic8800` en apt.
- **Identificación de chip:** familia **AICSemi AIC8800**, variante **AIC8800D80 (USB, Wi-Fi)**, VID:PID `0xA69C:0x8D80`. Evidencia: `radxa-pkg/aic8800` (y `goecho`) mapean `0x8D80` → `USB_DEVICE_ID_AIC_8800D80` / `PRODUCT_ID_AIC8800D80` en `aic_load_fw` (`aic_compat_8800d80.h` / `aicwf_usb.c`) y empaquetan firmware `aic8800D80/` (`fmacfw_8800d80_u02*.bin`, `fw_patch_8800d80_u02*.bin`, `fw_adid_8800d80_u02.bin`, `lmacfw_rf_8800d80_u02.bin`, etc.). linux-hardware.org `usb:a69c-8d80`: sin driver mainline hasta kernel 7.1 (0 probes OK / 72 fallidas). Revisión exacta (U02/U04) queda por confirmar con `dmesg` en la mini PC.
- **Escollo real detectado:** `aic_load_fw` sí reconoce `0x8D80` (D80), pero `aic8800_fdrv` upstream no listaba el PID plano `0x8D80` (solo D80N/D80LN/D80WN y otros) ni contemplaba la firma `cfg80211 set_monitor_channel` de kernels >= 6.0 (solo guardaba >= 6.13).
- **Parche preparado y verificado:** sobre `radxa-pkg/aic8800` commit `d0b8883` (clon en `/tmp/aic8800-build`). Cambios (+18/-11, 6 archivos en `src/USB/driver_fw/drivers/aic8800/aic8800_fdrv/`): `aicwf_usb.h` (IDs 0x8D80/0x8D40), `aicwf_usb.c` (tabla USB + chipmatch → familia `PRODUCT_ID_AIC8800D80N`, log `AIC8800D80 family`), `rwnx_main.c/.h` y `aic_priv_cmd.c/.h` (guard `KERNEL_VERSION(6,13,0)` → `(6,0,0)`). Parche exportado y comprobado: `git apply --check` limpio sobre clon fresco.
- **Compilación de referencia:** `make -j2` en `src/USB/driver_fw/drivers/aic8800` contra `6.8.0-155-generic` x86_64 → **OK** (solo avisos menores gcc/BTF). `modinfo` confirmó alias `usb:vA69Cp8D80d...` en ambos `.ko` (`aic_load_fw.ko`, `aic8800_fdrv.ko`). No se instaló/cargó (sin sudo no interactivo; Secure Boot habilitado rechazaría módulos no firmados con MOK).
- **Artefactos guardados en el repo (reproducibles en la mini PC):**
  - `docs/HARDWARE/wifi_aic8800d80_8d80_instalacion.md` — procedimiento completo (verificación, por qué hace falta parche, compilación, instalación firmware+módulos, carga, Secure Boot/MOK, persistencia/DKMS, diagnóstico).
  - `docs/HARDWARE/aic8800d80-8d80-k6.8.patch` — parche aplicable (`git apply --check` OK sobre radxa-pkg/aic8800).
  - `docs/HARDWARE/install_aic8800d80_8d80.sh` — script ejecutable (`bash -n` OK) que automatiza clonar/parchear/compilar/instalar firmware+módulos/depmod; **no** carga módulos ni toca Secure Boot.
- **Nota de entorno:** el BT `0bda:c123 Realtek Bluetooth Radio` (`btusb`) visto en la laptop es otro dispositivo (ya presente, soft-blocked por rfkill), no el dongle AIC.

## Pendientes
- Ejecutar el procedimiento en la **mini PC HP EliteDesk 805 G6** cuando tenga monitor/esté activa (destino real del dongle). Usar `bash docs/HARDWARE/install_aic8800d80_8d80.sh` y luego los pasos manuales de carga/verificación del .md.
- Resolver Secure Boot en la mini PC (desactivar en BIOS o enrolar MOK y firmar los `.ko`) antes de cargar módulos.
- Confirmar en `dmesg` la revisión U02/U04 y que la interfaz Wi-Fi sube; si no, ajustar el mapeo de familia 8d80 según lo que reporte el driver.
- Decidir persistencia (autoload `/etc/modules-load.d/aic8800.conf` y estrategia ante actualizaciones de kernel: recompilar a mano o adaptar DKMS + firma MOK).
- No se hizo commit/push en esta sesión; los archivos quedan listos en el árbol de trabajo.
