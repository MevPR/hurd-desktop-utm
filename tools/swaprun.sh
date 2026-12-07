#!/bin/sh
# swaprun.sh N PORT -- 1 GB boot with swap disk N, Chromium, memcheck 1536 MB; report DONE or no answer
S=$(cd "$(dirname "$0")" && pwd); N=$1; P=$2; cd $S
O="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o LogLevel=ERROR -o ConnectTimeout=20"
rm -rf run-sr$N
SNAP=1 FULL=1 AUTOX=1 MEM=1024 GPU=vmware-svga EXTRA="-machine vmport=on -drive if=none,id=swapd,file=$S/swapdisk$N.qcow2,format=qcow2 -device ide-hd,drive=swapd,bus=ahci.1" PORT=$P LIMIT=1500 ./bootbench2.py swapfix.qcow2 run-sr$N --keep > run-sr$N.out 2>&1 &
until grep -q "PAINTED\|PAINT_TIMEOUT\|CONSOLE_TIMEOUT\|SSH_TIMEOUT\|Traceback" run-sr$N.out; do sleep 5; done
echo "sr$N boot: $(grep -h 'READY\|PAINT\|TIMEOUT' run-sr$N.out | tr '\n' ' ')"
for i in 1 2 3 4 5 6; do timeout 300 sshpass -p hurd ssh $O -p $P root@127.0.0.1 'swapon -S | tail -1; cd /root; nohup sh -c "./memcheck 1536 3 4 > /root/mc.out 2>&1" >/dev/null 2>&1 </dev/null & sleep 2; echo started' </dev/null 2>/dev/null | grep -q started && break; sleep 15; done
t0=$(date +%s)
while [ $(( $(date +%s)-t0 )) -lt 7000 ]; do
  r=$(timeout 240 sshpass -p hurd ssh $O -p $P root@127.0.0.1 'cat /root/mc.out' </dev/null 2>/dev/null)
  case "$r" in *memcheck*) echo "sr$N DONE after $(( $(date +%s)-t0 )) s: $r"; exit 0;; esac
  sleep 240
done
echo "sr$N NOT DONE after $(( $(date +%s)-t0 )) s"
