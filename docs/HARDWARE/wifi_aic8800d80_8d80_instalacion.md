# Instalación del dongle WiFi USB AIC8800D80 (`a69c:8d80`) — Linux Mint / Ubuntu

> Procedimiento documentado para reproducir en la **mini PC HP EliteDesk 805 G6** (sin WiFi en placa) cuando se active. Diagnosticado en la laptop vieja (Linux Mint 22.1 Xia, kernel `6.8.0-155-generic`, x86_64) el 2026-12-16. **No se instaló/cargó en la laptop vieja** (sin `sudo` no interactivo + Secure Boot habilitado); sí se compiló y se verificó el parche.

## 1. Dispositivo (identificación)

| Campo | Valor |
|---|---|
| USB VID:PID | `a69c:8d80` |
| Descriptor | `aicsemi AIC Wlan` |
| Chip (familia / variante) | **AICSemi AIC8800 / AIC8800D80** (USB, Wi-Fi) |
| USB | 2.0 (480 Mbps), 1 interfaz `Vendor Specific (FF/FF/FF)`, `bMaxPower 500 mA`, `bcdDevice 1.00`, serial `20220103` |
| Driver kernel mainline | **Ninguno** (linux-hardware.org, `usb:a69c-8d80`: sin driver hasta kernel 7.1; 0 probes OK / 72 fallidas) |
| Síntoma sin driver | aparece en `lsusb` pero `ip -br link` no muestra interfaz nueva; `Driver=[none]`; no hay módulo `aic*` cargado |

Evidencia de la variante: `radxa-pkg/aic8800` (y `goecho/aic8800_linux_drvier`) mapean `0x8D80` → `USB_DEVICE_ID_AIC_8800D80` / `PRODUCT_ID_AIC8800D80` en `aic_load_fw` (`aic_compat_8800d80.h` / `aicwf_usb.c`) y empaquetan firmware `aic8800D80/` (`fmacfw_8800d80_u02*.bin`, `fw_patch_8800d80_u02*.bin`, `fw_adid_8800d80_u02.bin`, `lmacfw_rf_8800d80_u02.bin`, etc.). La revisión exacta (U02/U04/…) la reporta el firmware al cargar (confirmar con `dmesg`).

> **Nota BT:** este dongle se anunció como 1 sola interfaz “AIC Wlan” (Wi-Fi). El `0bda:c123 Realtek Bluetooth Radio` (`btusb`) observado en la laptop vieja era **otro** dispositivo (ya presente desde el arranque, *soft blocked* por `rfkill`), no este dongle.

## 2. Verificación previa (en la mini PC)

```bash
# confirmar que es el mismo dispositivo
lsusb | grep -i a69c
lsusb -d a69c:8d80 -v 2>/dev/null | grep -E "idVendor|idProduct|bInterfaceClass|bNumInterfaces|bcdDevice|iProduct"
lsusb -t
dmesg | grep -iE "aic|a69c|8d80" | tail -60

# sistema / requisitos de compilación
uname -r; uname -m
cat /etc/os-release | grep -E 'PRETTY_NAME|VERSION_ID'
mokutil --sb-state            # <- IMPORTANTE (Secure Boot)
command -v dkms gcc make git
ls /lib/modules/$(uname -r)/build/Makefile
```

Resultado esperado: aparece `a69c:8d80 aicsemi AIC Wlan`. Anotar si Secure Boot está `enabled` (ver §7).

## 3. Por qué no basta “instalar un paquete”

- No hay paquete en apt para Mint/Ubuntu (`apt-cache search aic8800` vacío en Mint 22.1).
- El driver es **out-of-tree** (fuente: `radxa-pkg/aic8800`, alternativa `goecho/aic8800_linux_drvier`): dos módulos kernel `aic_load_fw` + `aic8800_fdrv` y blobs de firmware en `/lib/firmware/`.
- **Escollo real del PID `8d80`:** `aic_load_fw` **sí** mapea `0x8D80` → AIC8800D80, pero `aic8800_fdrv` (el que crea la interfaz Wi-Fi) en las fuentes upstream **no** listaba el PID plano `0x8D80` (solo D80N/D80LN/D80WN `0x8d45/46/47` y otros). Sin parche, `aic_load_fw` puede vincular pero `aic8800_fdrv` no se asocia al dongle.
- **Kernel >= 6.0 (Mint 22.x = 6.8):** la firma de `cfg80211_ops::set_monitor_channel` lleva `struct net_device *`; el fuente lo guarda solo para `>= 6.13.0`. Hay que ajustar el guard a `>= 6.0.0`.
- **Secure Boot habilitado:** un módulo out-of-tree compilado localmente no carga (`Key was rejected by service`) salvo que se firme con una llave MOK enrolada o se desactive Secure Boot.

## 4. Fuente y parche

- Fuente: `https://github.com/radxa-pkg/aic8800` (clon probado: commit `d0b8883`).
- Parche (este repo): `docs/HARDWARE/aic8800d80-8d80-k6.8.patch` — **verificado**: aplica limpio (`git apply --check`) sobre un clon fresco de `radxa-pkg/aic8800`.

El parche toca 6 archivos (+18/-11), dentro de `src/USB/driver_fw/drivers/aic8800/`:

- `aic8800_fdrv/aicwf_usb.h`: añade `USB_PRODUCT_ID_AIC8800D80 0x8d80` (y `D40 0x8d40` en la rama BT).
- `aic8800_fdrv/aicwf_usb.c`: añade `0x8D80/0x8D40` al `chipmatch` (mapeados a la familia `PRODUCT_ID_AIC8800D80N`, `aicwf_usb_rx_aggr = true`) y a la tabla de IDs USB (`USB_DEVICE_AND_INTERFACE_INFO` para VID `0xA69C`, clase ff/ff/ff); mensaje de log `AIC8800D80 family (pid=%04x)`.
- `aic8800_fdrv/rwnx_main.c`, `aic8800_fdrv/rwnx_main.h`, `aic8800_fdrv/aic_priv_cmd.c`, `aic8800_fdrv/aic_priv_cmd.h`: cambia el guard de versión `>= KERNEL_VERSION(6, 13, 0)` a `>= KERNEL_VERSION(6, 0, 0)` para casar con la firma de `cfg80211` de kernels 6.x.

> **Incertidumbre honesta (confirmar en hardware):** el mapeo `8d80 -> familia D80N` es la apuesta correcta según `aic_load_fw`/firmware D80, pero la confirmación definitiva la da `dmesg` en la mini PC (revisión U02/U04 y firmware cargado). Si no levanta interfaz, el `dmesg` indicará qué pidió/esperó y se ajusta el mapeo.

## 5. Compilar

```bash
cd /tmp
git clone --depth 1 https://github.com/radxa-pkg/aic8800.git aic8800-build
cd aic8800-build
git apply /RUTA/AL/REPO/docs/HARDWARE/aic8800d80-8d80-k6.8.patch
# (o copia el .patch y aplica: git apply /ruta/aic8800d80-8d80-k6.8.patch)

cd src/USB/driver_fw/drivers/aic8800
make -j"$(nproc)"
```

Artefactos:
- `aic_load_fw/aic_load_fw.ko`
- `aic8800_fdrv/aic8800_fdrv.ko`

Comprobación (deben listar el alias `8D80` y el vermagic del kernel de la mini PC):
```bash
modinfo ./aic_load_fw/aic_load_fw.ko  | grep -E 'filename|alias|vermagic|depends' | head -20
modinfo ./aic8800_fdrv/aic8800_fdrv.ko | grep -E 'filename|alias|vermagic|depends' | head -30
```

Compilación de referencia (laptop vieja): **OK** contra `6.8.0-155-generic` x86_64, gcc-13 (Ubuntu 13.3.0) — solo avisos menores de versión de gcc / BTF.

## 6. Instalar firmware + módulos

```bash
# firmware (la ruta que busca el driver en Ubuntu/Mint es /lib/firmware/aic8800D80)
sudo mkdir -p /lib/firmware/aic8800D80 /lib/firmware/aic8800
sudo cp -r /tmp/aic8800-build/src/USB/driver_fw/fw/aic8800D80/* /lib/firmware/aic8800D80/
sudo cp -r /tmp/aic8800-build/src/USB/driver_fw/fw/aic8800/*    /lib/firmware/aic8800/

# módulos para el kernel activo
sudo mkdir -p /lib/modules/$(uname -r)/kernel/drivers/net/wireless/aic8800
sudo cp aic_load_fw/aic_load_fw.ko aic8800_fdrv/aic8800_fdrv.ko \
        /lib/modules/$(uname -r)/kernel/drivers/net/wireless/aic8800/
sudo depmod -a
```

## 7. Cargar y verificar

```bash
sudo modprobe cfg80211
sudo modprobe aic_load_fw      # o: sudo insmod .../aic_load_fw.ko
sudo modprobe aic8800_fdrv     # o: sudo insmod .../aic8800_fdrv.ko

# verificación
dmesg | grep -i aic | tail -80
ip -br link
iw dev
rfkill list
nmcli device status
```

**Éxito esperado:** `dmesg` muestra el chipmatch `AIC8800D80`/`AIC8800D80 family (pid=8d80)` y la carga de firmware (`fmacfw_8800d80_u02*.bin` etc.), y aparece una interfaz inalámbrica nueva (p. ej. `wlan1`/`wlx...`) en `ip -br link` / `nmcli`.

## 8. Secure Boot (bloqueo probable)

Si `mokutil --sb-state` = `SecureBoot enabled`, `modprobe/insmod` fallará con `Key was rejected by service` / `Required key not available` porque los `.ko` no están firmados con una llave confiada.

Opciones:
- **A (más simple):** desactivar Secure Boot en BIOS/UEFI.
- **B (mantener SB):** generar/enrolar una clave MOK y firmar los módulos:
  ```bash
  # generar llave (una vez) si no existe
  openssl req -new -x509 -newkey rsa:2048 -keyout MOK.priv -outform DER -out MOK.der -days 36500 -subj "/CN=AIC8800 Local Module/"
  # enrolar (pide contraseña de un solo uso) y REINICIAR para confirmar en MOK Manager
  sudo mokutil --import MOK.der

  # tras reiniciar y confirmar la MOK:
  sudo kmodsign sha512 MOK.priv MOK.der /lib/modules/$(uname -r)/kernel/drivers/net/wireless/aic8800/aic_load_fw.ko
  sudo kmodsign sha512 MOK.priv MOK.der /lib/modules/$(uname -r)/kernel/drivers/net/wireless/aic8800/aic8800_fdrv.ko
  sudo depmod -a
  ```
  (ajusta rutas/nombres de la MOK si ya tienes una; hazlo con la mini PC delante por el reinicio/MOK Manager).

## 9. Persistencia y mantenimiento

- Con los `.ko` en `/lib/modules/$(uname -r)/kernel/drivers/net/wireless/aic8800/` + `depmod -a`, `modprobe` los resuelve por nombre. Para autoload al arranque:
  ```bash
  echo -e "aic_load_fw\naic8800_fdrv" | sudo tee /etc/modules-load.d/aic8800.conf
  ```
- **Cada actualización de kernel** hay que recompilar (o usar DKMS). `radxa-pkg/aic8800` trae packaging DKMS (`aic8800-usb-dkms`) pero su `debian/control` está orientado a arm64; en x86/Mint es más directo recompilar a mano o adaptar DKMS. Con Secure Boot + DKMS además hay que integrar la firma MOK.
- **No es driver mainline:** puede romper con kernels futuros. Fijar el commit de la fuente y conservar el parche.

## 10. Script de ayuda

`docs/HARDWARE/install_aic8800d80_8d80.sh` automatiza la parte no interactiva (clonar, aplicar parche, compilar, instalar firmware+módulos, depmod). **No** carga módulos ni toca Secure Boot. Ejecútalo en la mini PC:

```bash
cd /ruta/al/repo
bash docs/HARDWARE/install_aic8800d80_8d80.sh
```

Requiere `sudo` para la instalación (pedirá contraseña). Revisa el script antes de ejecutarlo.

### 10.1 Instalación sin internet (paquete offline)

El script también acepta una fuente ya extraída en `SRC_DIR` (sin `.git`) y en
ese caso aplica el parche con `patch -p1` si `git` no está instalado. Para una
PC nueva sin red, el respaldo `RESPALDO_OPENCODE/wifi_aic8800d80/` lleva el
fuente del driver, el parche, este script y este documento; ver
`README_OFFLINE.md` dentro de esa carpeta. Aun así, compilar exige `make`,
`gcc` y las cabeceras del kernel activo (`linux-headers-$(uname -r)`); si
faltan, conéctate un momento por USB tethering del teléfono o Ethernet para
instalarlos con `apt`.

## 11. Diagnóstico rápido si no levanta

```bash
lsusb -d a69c:8d80 -v            # confirma que sigue siendo el mismo VID:PID
dmesg | grep -iE "aic|firmware|8d80" | tail -120
modinfo aic_load_fw | grep alias
modinfo aic8800_fdrv | grep alias
mokutil --sb-state
rfkill list
```

- `Key was rejected by service` → Secure Boot (§8).
- El módulo carga pero no hay interfaz → revisar en `dmesg` la revisión U02/U04 y qué firmware pidió; ajustar mapeo/familia si hace falta.
- `firmware ... not found` → revisar que los `.bin` estén en `/lib/firmware/aic8800D80/` (nombres exactos).

## 12. Referencias

- Fuente driver: https://github.com/radxa-pkg/aic8800 (commit base del parche: `d0b8883`)
- Alternativa: https://github.com/goecho/aic8800_linux_drvier
- Listado hardware: https://linux-hardware.org/?id=usb:a69c-8d80
- Parche local: `docs/HARDWARE/aic8800d80-8d80-k6.8.patch`
- Script local: `docs/HARDWARE/install_aic8800d80_8d80.sh`
