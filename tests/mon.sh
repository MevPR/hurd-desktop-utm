#!/bin/sh
# Every 15 s: memory counters and the wait state of every thread, to the
# serial port, so that the last record before a hang survives it.
while :; do
  { echo "=== MON $(date +%T)"; free -m | grep -E "Mem|Swap"; vmstat | grep -E "^free|pageins|pageouts"
    ps -e -T -o pid,th,stat,wait,comm 2>&1; echo "=== END"; } > /dev/com0 2>&1
  sleep 15
done
