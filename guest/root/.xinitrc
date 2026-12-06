#!/bin/sh
# X session on the VGA console (started on tty1 at boot by
# /usr/local/sbin/hurd-autox, or by hand with startx): icewm, an xterm
# and Chromium.  Closing Chromium leaves icewm; leave X with
# Ctrl+Alt+Backspace or icewm's Logout to get the login prompt.
ulimit -v unlimited      # the Hurd sets RLIMIT_AS to the RAM size
xsetroot -solid '#30343c'
xterm -geometry 100x8+8+8 -T "Hurd SMP: $(nproc) CPUs" -e sh -c 'echo "GNU/Hurd, $(nproc) CPUs: $(cat /proc/cmdline)"; echo "ssh root@$(/usr/local/bin/hurd-ip)   (password hurd)"; exec bash' &
# Chromium fills the screen below the xterm and above the icewm taskbar.
G=$(xdpyinfo | awk '/dimensions:/ {print $2}')
W=${G%x*}; H=${G#*x}
[ -n "$W" ] && [ -n "$H" ] || { W=1280; H=800; }
# Extra flags (one line), e.g. for tests: /etc/chromium-x.flags
FLAGS=$(cat /etc/chromium-x.flags 2>/dev/null)
# GPU process with WebGL through SwiftShader (software Vulkan): touch
# /etc/chromium-x.gpu.  Off by default: the page takes about 10% longer.
if [ -e /etc/chromium-x.gpu ]; then
  GPU="--use-angle=swiftshader --enable-unsafe-swiftshader"
else
  GPU="--disable-gpu"
fi
chromium --ozone-platform=x11 --ipc-connection-timeout=1200 --disable-gpu-watchdog \
  --no-first-run --no-default-browser-check --user-data-dir=/root/.config/chromium-x \
  --disable-background-networking --disable-component-update --disable-sync \
  --disable-domain-reliability --no-pings --disable-field-trial-config $GPU \
  --disable-features=Translate,OptimizationHints,MediaRouter \
  --window-size=$((W - 20)),$((H - 120)) --window-position=10,110 \
  $FLAGS "${CHROMIUM_URL:-https://www.duckduckgo.com}" > /tmp/chromium-x.log 2>&1 &
exec icewm
