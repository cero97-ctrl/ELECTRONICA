# 2026-12-19 — instalacion_mint_y_transferencia_respaldos

## Tema
Instalación de Linux Mint 22.3 MATE en la PC nueva (HP EliteDesk 805 G6) y
preparación de la transferencia de los respaldos; pausa por falta de pendrive.

## Contexto
- La HP llegó con Windows 11 Pro y BitLocker heredado; no se intentó recuperar
  Windows. La BIOS ya tenía Secure Boot desactivado y se arrancó desde el lector
  USB/SD (`UEFI - SDMMC M121 USB 2.0 SD/MMC READER`) con la ISO de Linux Mint
  22.3 MATE, reconocido tras guardar la BIOS con el PIN `1183`.
- En la sesión live se comprobó que la **WiFi interna** (`wlp3s0`) funciona y
  detecta redes; se conectó a `Simplefibra-4936`. El dongle USB AIC8800D80
  (`aicsemi AIC Wlan`) queda solo como reserva: no hace falta instalar su driver
  offline para la conexión actual.
- El pendrive de Mint apareció en la laptop vieja como `USB 2.0 SD/MMC Reader`
  (3,8 GB, ISO9660) con `/EFI/boot/bootx64.efi`; se confirmó que era el mismo
  dispositivo que la HP listaba como `SDMMC M121`.

## Decisiones (usuario)
1. **Push a GitHub autorizado** para los 6 commits locales acumulados:
   el operador eligió `Sí, haz push` para que la PC nueva pueda clonar el repo
   completo.
2. **Transferencia de respaldos por pendrive USB** (no por SCP/SSH en red).
3. La transferencia queda **en pausa** porque el operador no dispone de un
   pendrive en este momento; no se copió nada a ningún medio extraíble.
4. Se preparó un único archivo `electronica_transfer_2026-12-19.tar` con ambos
   respaldos; se verificó que **no contiene** `/home/cero/.respaldo_privado.pass`.

## Actividades
- **Instalación de Linux Mint en la HP:** el instalador se inició en la sesión
  live y, tras reiniciar, la PC nueva arrancó desde el disco interno NVMe con
  Linux Mint 22.3 MATE; `uname -r` devolvió `6.14.0-37-generic`. `nmcli device
  status` mostró `wlp3s0` (`wifi`) conectado a `Simplefibra-4936`; `eno1` sin
  uso. El dongle AIC8800D80 queda enumerado por USB pero sin interfaz `wlan`
  asociada; no se instaló su driver porque la WiFi interna funciona.
- **Push de los 6 commits locales:** `git push origin master` subió
  `02ee7a9..7844fb1`; los commits incluyen los flujos de respaldo, manifiestos
  conda, bitácora del 2026-12-18 y la documentación/instalador del WiFi
  AIC8800D80. Los untracked intencionales permanecieron intactos.
- **Paquete de transferencia:** creado en la laptop vieja
  `/home/cero/electronica_transfer_2026-12-19.tar` (105 MB, modo 0600) con
  `RESPALDO_OPENCODE` y `RESPALDO_PRIVADO_ELECTRONICA`; 27 entradas, sin
  passphrase. SHA-256:
  `34e6f1bed8190cce05ecedcee3712ebd0f0ea95f4e9c5780d36fa78607312266`,
  guardado en `electronica_transfer_2026-12-19.tar.sha256` y verificado con
  `sha256sum -c`. No se copió al pendrive porque no hay uno conectado.
- Sin cambios en los untracked intencionales ni push adicional tras crear esta
  bitácora.

## Pendientes
- Cuando el operador consiga un pendrive: insertarlo en la laptop vieja y copiar
  `electronica_transfer_2026-12-19.tar` y su `.sha256`; conectar el pendrive a la
  PC nueva, verificar la suma y extraer con `tar -xf` en `/home/cero` (los
  archivos tienen permisos 0600/0700). Si el pendrive es el de Mint, se puede
  reformatear porque la instalación ya terminó (se pierde la ISO).
- Llevar la passphrase de `/home/cero/.respaldo_privado.pass` **por separado**
  o teclearla en la PC nueva; no está incluida en el archivo de transferencia.
- En la PC nueva: clonar `https://github.com/cero97-ctrl/ELECTRONICA.git`,
  restaurar credenciales y datos privados según los `README_RESTAURACION.md` y
  verificar con sus scripts de `--check`; recrear entornos conda desde
  `RESPALDO_OPENCODE/entorno_conda/`.
- Mover ambos respaldos a un disco externo cifrado cuando esté disponible y
  borrar las copias de `~/` tras verificar; mantener la passphrase separada.
- El commit de esta bitácora queda local (1 por delante de `origin/master`); no
  se hizo push adicional.
- **Cerrado 2026-12-21:** la transferencia a la PC nueva y la clonación de
  ELECTRONICA se completaron; ver `Sessions/2026-12-21_verificacion_entorno_pc_nueva.md`.
