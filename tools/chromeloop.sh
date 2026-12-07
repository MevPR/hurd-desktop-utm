#!/bin/sh
# chromeloop.sh N TAG -- start Chromium N times on an Xvfb display of its own.
# Each start forks the GPU, network, storage and renderer processes.
# A child of the browser that still has the browser's arguments (forked,
# not exec'd) after 60 s is reported in /tmp/cl-TAG.result and left running.
N=${1:-100}; TAG=${2:-a}; R=/tmp/cl-$TAG.result; : > $R
# Own X server, so the loop does not depend on the desktop session;
# CL_DISPLAY=:0 uses the desktop's instead.
if [ -n "$CL_DISPLAY" ]; then
  D=$CL_DISPLAY; export XAUTHORITY=/root/.Xauthority
else
  D=:$(( $(printf %d "'$TAG") - 86 ))
  Xvfb $D -screen 0 1280x800x24 -nolisten tcp > /tmp/cl-$TAG.xvfb 2>&1 &
  sleep 5
fi
i=0
while [ $i -lt $N ]; do
  i=$((i+1)); dir=/tmp/cl-$TAG; rm -rf $dir
  DISPLAY=$D /usr/lib/chromium/chrome --no-sandbox \
    --no-zygote --ozone-platform=x11 --ipc-connection-timeout=1200 \
    --disable-gpu-watchdog --no-first-run --no-default-browser-check \
    --user-data-dir=$dir --disable-gpu --disable-background-networking \
    --disable-component-update --disable-sync about:blank > /tmp/cl-$TAG.log 2>&1 &
  b=$!; t=0; stuck=
  while [ $t -lt 240 ]; do
    sleep 5; t=$((t+5))
    ps -e -o pid=,ppid=,args= > /tmp/cl-$TAG.ps
    kids=$(awk -v b=$b '$2 == b && $0 !~ /--type=/ {print $1}' /tmp/cl-$TAG.ps)
    if [ -n "$kids" ]; then
      [ "$kids" = "$stuck" ] && [ $t -ge 60 ] && { echo "STUCK run $i browser $b children $kids" >> $R; exit 1; }
    fi
    stuck=$kids
    [ $(awk -v b=$b '$2 == b && /--type=gpu-process/' /tmp/cl-$TAG.ps | wc -l) -ge 1 ] && \
      [ $(awk -v b=$b '$2 == b && /--type=renderer/' /tmp/cl-$TAG.ps | wc -l) -ge 1 ] && \
      [ -z "$kids" ] && break
  done
  [ $t -ge 240 ] && echo "run $i: slow start (no renderer after 240 s)" >> $R
  kill $b; sleep 3; kill -9 $b 2>/dev/null
  pkill -9 -f -- "--user-data-dir=$dir" 2>/dev/null; sleep 1
  echo "run $i ok $t s" >> $R
done
echo "DONE $N" >> $R
