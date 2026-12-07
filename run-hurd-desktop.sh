#!/bin/sh
# Start the hurd-desktop-utm v1.2 Debian GNU/Hurd image under QEMU.
#   sh run-hurd-desktop.sh                  4 CPUs, 8 GB, window
#   CPUS=2 MEM=1G sh run-hurd-desktop.sh    with less memory (pages to swap)
#   HEADLESS=1 sh run-hurd-desktop.sh       no window; log in with ssh
#   SWAP= sh run-hurd-desktop.sh            without the swap disk
# ssh: ssh -p 2222 root@localhost   (password "hurd"; change it)
# Boots into X with Chromium on duckduckgo.com (about 2 minutes emulated
# on an M3 Ultra).  The mouse is absolute through vmport (vmmouse driver),
# the display is vmware-svga at 1920x1080.
# The second disk (hurd-desktop-swap-2G.qcow2) is swap; the image boots
# without it as well.  Needs QEMU >= 5.1 (zstd-compressed qcow2).
IMG=${IMG:-hurd-desktop-v1.2.qcow2}
SWAP=${SWAP-hurd-desktop-swap-2G.qcow2}
CPUS=${CPUS:-4}
MEM=${MEM:-8G}
SSH_PORT=${SSH_PORT:-2222}
if [ -w /dev/kvm ] && [ "$(uname -m)" = x86_64 ]; then
  ACCEL="-accel kvm -cpu host"
else
  ACCEL="-accel tcg,thread=multi -cpu core2duo-v1"   # emulation: slow
fi
[ -n "$HEADLESS" ] && DISPLAY_OPT="-display none" || DISPLAY_OPT=""
if [ -n "$SWAP" ] && [ -f "$SWAP" ]; then
  SWAP_OPT="-drive id=swap,file=$SWAP,if=none,format=qcow2,cache=writeback -device ide-hd,drive=swap,bus=ahci.1"
else
  SWAP_OPT=""
fi
exec qemu-system-x86_64 -machine pc,vmport=on -m "$MEM" -smp "$CPUS" $ACCEL $DISPLAY_OPT \
  -vga none -device vmware-svga \
  -device ahci,id=ahci \
  -drive id=disk,file="$IMG",if=none,format=qcow2,cache=writeback \
  -device ide-hd,drive=disk,bus=ahci.0 \
  $SWAP_OPT \
  -nic user,model=e1000,hostfwd=tcp::"$SSH_PORT"-:22 \
  -serial file:hurd-serial.log
