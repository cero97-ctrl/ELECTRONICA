#!/usr/bin/env bash
# install_aic8800d80_8d80.sh
# Instala driver+firmware para el dongle USB WiFi AICSemi AIC8800D80 (a69c:8d80)
# en Linux Mint/Ubuntu (x86_64). Probado como referencia: Mint 22.1, kernel 6.8.0-155-generic.
#
# Qué hace: clona radxa-pkg/aic8800, aplica el parche local (PID 8d80 + guard kernel 6.0),
# compila aic_load_fw/aic8800_fdrv contra el kernel activo, instala firmware y módulos, depmod.
# Qué NO hace: no carga módulos, no toca Secure Boot, no configura autoload.
#
# Uso:
#   bash docs/HARDWARE/install_aic8800d80_8d80.sh
#   SRC_DIR=/tmp/aic8800-build bash docs/HARDWARE/install_aic8800d80_8d80.sh   # reutilizar fuente
#
# Requisitos: git, make, gcc, cabeceras del kernel (/lib/modules/$(uname -r)/build), sudo.
# Salida: 0 = instalado (módulos+firmware en el sistema); !=0 = error.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCH="${PATCH:-$SCRIPT_DIR/aic8800d80-8d80-k6.8.patch}"
REPO_URL="${REPO_URL:-https://github.com/radxa-pkg/aic8800.git}"
SRC_DIR="${SRC_DIR:-/tmp/aic8800-build}"
KVER="$(uname -r)"
KBUILD="/lib/modules/${KVER}/build"
FW_SRC="$SRC_DIR/src/USB/driver_fw/fw"
DRV_SRC="$SRC_DIR/src/USB/driver_fw/drivers/aic8800"
MOD_DST="/lib/modules/${KVER}/kernel/drivers/net/wireless/aic8800"

log() { printf '\n[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
die() { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }

[ -f "$PATCH" ] || die "No se encuentra el parche: $PATCH"
command -v make >/dev/null || die "Falta 'make'"
command -v gcc >/dev/null  || die "Falta 'gcc'"
[ -f "$KBUILD/Makefile" ]  || die "Faltan cabeceras del kernel: $KBUILD (instala linux-headers-${KVER})"

log "Dispositivo esperado: a69c:8d80 aicsemi AIC Wlan (AIC8800D80 USB)"
lsusb | grep -i 'a69c:8d80' || echo "  (aviso: el dongle a69c:8d80 no aparece ahora en lsusb; se instala igual)"

log "Estado Secure Boot (solo informativo)"
if command -v mokutil >/dev/null; then
  mokutil --sb-state || true
else
  echo "  mokutil no disponible"
fi

if [ -d "$SRC_DIR/.git" ] || [ -f "$SRC_DIR/src/USB/driver_fw/drivers/aic8800/Makefile" ]; then
  log "Reutilizando fuente existente: $SRC_DIR"
else
  command -v git >/dev/null || die "Falta 'git' (necesario solo para clonar; en modo offline preextrae el fuente)"
  log "Clonando $REPO_URL en $SRC_DIR"
  git clone --depth 1 "$REPO_URL" "$SRC_DIR"
fi

cd "$SRC_DIR"
if [ -d .git ] && command -v git >/dev/null; then
  log "Commit base: $(git rev-parse --short HEAD)"
else
  log "Fuente offline sin .git (no hay commit que reportar)"
fi

log "Aplicando parche $(basename "$PATCH")"
if [ -d .git ] && command -v git >/dev/null; then
  if git apply --check "$PATCH" 2>/dev/null; then
    git apply "$PATCH"
    echo "  parche aplicado"
  elif git apply --reverse --check "$PATCH" 2>/dev/null; then
    echo "  parche ya aplicado (ok)"
  else
    die "El parche no aplica limpio. Revisa $PATCH contra este commit."
  fi
else
  command -v patch >/dev/null || die "Falta 'patch' (y 'git' no está disponible)"
  if patch -p1 --dry-run --forward < "$PATCH" >/dev/null 2>&1; then
    patch -p1 --forward < "$PATCH" >/dev/null
    echo "  parche aplicado (patch -p1)"
  elif patch -p1 --dry-run --reverse < "$PATCH" >/dev/null 2>&1; then
    echo "  parche ya aplicado (ok)"
  else
    die "El parche no aplica limpio con patch -p1. Revisa $PATCH."
  fi
fi

log "Compilando módulos contra $KVER"
cd "$DRV_SRC"
make -j"$(nproc)"

[ -f "$DRV_SRC/aic_load_fw/aic_load_fw.ko" ]   || die "No se generó aic_load_fw.ko"
[ -f "$DRV_SRC/aic8800_fdrv/aic8800_fdrv.ko" ] || die "No se generó aic8800_fdrv.ko"

log "Verificando alias del PID 8d80 en los módulos"
modinfo "$DRV_SRC/aic_load_fw/aic_load_fw.ko"  | grep -q 'vA69Cp8D80d' || die "aic_load_fw.ko no contiene alias para a69c:8d80"
modinfo "$DRV_SRC/aic8800_fdrv/aic8800_fdrv.ko" | grep -q 'vA69Cp8D80d' || die "aic8800_fdrv.ko no contiene alias para a69c:8d80"
echo "  alias a69c:8d80 presente en ambos módulos"

log "Instalando firmware en /lib/firmware/ (requiere sudo)"
sudo mkdir -p /lib/firmware/aic8800D80 /lib/firmware/aic8800
sudo cp -r "$FW_SRC/aic8800D80/." /lib/firmware/aic8800D80/
sudo cp -r "$FW_SRC/aic8800/."    /lib/firmware/aic8800/

log "Instalando módulos en $MOD_DST (requiere sudo)"
sudo mkdir -p "$MOD_DST"
sudo cp "$DRV_SRC/aic_load_fw/aic_load_fw.ko" "$DRV_SRC/aic8800_fdrv/aic8800_fdrv.ko" "$MOD_DST/"
sudo depmod -a "$KVER"

log "Instalación completada (no se cargaron módulos)"
cat <<EOF

Siguiente paso (manual):
  1. Si Secure Boot está habilitado, firma los .ko con tu MOK o desactiva SB (ver doc).
  2. Carga los módulos:
       sudo modprobe cfg80211
       sudo modprobe aic_load_fw
       sudo modprobe aic8800_fdrv
  3. Verifica:
       dmesg | grep -i aic | tail -80
       ip -br link
       nmcli device status

Doc: docs/HARDWARE/wifi_aic8800d80_8d80_instalacion.md
EOF
