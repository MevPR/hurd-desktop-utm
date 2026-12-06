#!/bin/sh
# utmbench.sh NAME  -- start the UTM VM "Hurd SMP Chromium", time boot, page title and paint.
# Finds the VM by its MAC (Shared network) or uses SSHPORT (Emulated network with port forward).
N=${1:-run}; U=${UTMCTL:-/Applications/UTM.app/Contents/MacOS/utmctl}; VM=${VM:-"Hurd SMP Chromium"}
MAC=${MAC:-52:54:00:1a:89:a0}; MACN=$(echo $MAC | awk -F: 'BEGIN{OFS=":"}{for(i=1;i<=NF;i++) sub(/^0/,"",$i); $1=$1; print}'); OUT=${OUT:-/tmp/utmbench-$N}; mkdir -p $OUT
O="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o LogLevel=ERROR -o ConnectTimeout=4"
t0=$(python3 -c 'import time;print(time.time())'); el(){ python3 -c "import time;print('%.1f'%(time.time()-$t0))"; }
$U start "$VM" || exit 1
host=; port=22
while :; do
  if [ -n "$SSHPORT" ]; then host=127.0.0.1; port=$SSHPORT
  else ip=$(arp -an | grep -i -E " at (${MAC}|${MACN}) " | sed 's/.*(\(.*\)).*/\1/' | head -1); [ -z "$ip" ] && ip=$GUESTIP; [ -n "$ip" ] && host=$ip; fi
  if [ -n "$host" ] && sshpass -p hurd ssh $O -p $port root@$host true 2>/dev/null; then echo "SSH_READY $(el) $host"; break; fi
  [ -z "$SSHPORT" ] && ping -c1 -t1 192.168.64.255 >/dev/null 2>&1
  sleep 2; [ $(el | cut -d. -f1) -gt 400 ] && { echo SSH_TIMEOUT; exit 1; }
done
s(){ timeout 40 sshpass -p hurd ssh $O -p $port root@$host "$@" </dev/null; }
while :; do r=$(s 'DISPLAY=:0 XAUTHORITY=/root/.Xauthority xwininfo -root -tree 2>/dev/null | grep -c DuckDuckGo'); [ -n "$r" ] && [ "$r" != 0 ] && { echo "PAGE_READY $(el)"; break; }; sleep 2; [ $(el | cut -d. -f1) -gt 400 ] && { echo PAGE_TIMEOUT; break; }; done
while :; do s 'DISPLAY=:0 XAUTHORITY=/root/.Xauthority xwd -root -silent' > $OUT/shot.xwd 2>/dev/null
  n=$(python3 - $OUT/shot.xwd <<'PY'
import sys,struct
d=open(sys.argv[1],'rb').read()
if len(d)<100: print(0); sys.exit()
h=struct.unpack('>25I',d[:100]); hs,w,ht,bpl,ncol=h[0],h[4],h[5],h[12],h[19]
off=hs+ncol*12; n=0
for y in range(200,min(ht,700),2):
  row=off+y*bpl
  for x in range(0,w,2):
    b,g,r=d[row+4*x],d[row+4*x+1],d[row+4*x+2]
    if r>200 and 70<g<110 and b<80: n+=1
print(n)
PY
)
  [ "$n" -gt 200 ] && { echo "PAINTED $(el)"; break; }; sleep 2; [ $(el | cut -d. -f1) -gt 450 ] && { echo PAINT_TIMEOUT; break; }; done
