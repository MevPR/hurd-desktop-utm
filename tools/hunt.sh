#!/bin/sh
# hunt.sh IMG TAG BASEPORT N KERNEL -- N full boots; on failure collect screen, guest state and kernel backtraces
S=$(cd "$(dirname "$0")" && pwd); IMG=$1; T=$2; P0=$3; N=$4; K=$5
O="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o PubkeyAuthentication=no -o LogLevel=ERROR -o ConnectTimeout=10"
cd $S
mon() { (cd run-$T-$r && python3 -c "
import socket,time,sys,re
s=socket.socket(socket.AF_UNIX); s.connect('mon.sock'); time.sleep(0.5); s.recv(65536)
for c in sys.argv[1:]:
    s.send((c+'\n').encode()); time.sleep(1.5)
s.settimeout(1); d=b''
try:
    while True:
        x=s.recv(1<<20)
        if not x: break
        d+=x
except Exception: pass
print('\n'.join(re.findall(r'VM status: [\w ()]+', d.decode(errors='replace'))))" "$@"); }
for r in $(seq 1 $N); do p=$((P0+r))
  SNAP=1 FULL=1 AUTOX=1 EXTRA="-machine vmport=on -action reboot=shutdown,shutdown=pause" PORT=$p LIMIT=300 ./bootbench.py $IMG run-$T-$r --keep > run-$T-$r.out 2>&1 &
  until grep -q "PAINTED\|PAINT_TIMEOUT\|CONSOLE_TIMEOUT\|SSH_TIMEOUT\|Traceback" run-$T-$r.out; do sleep 5; done
  echo "$T$r: $(grep -h 'READY\|PAINT\|TIMEOUT' run-$T-$r.out | tr '\n' ' ')"
  if ! grep -q "PAINTED [0-9]" run-$T-$r.out; then
    D=run-$T-$r; mon "screendump $S/$D/fail.ppm" "info status" > $D/status.txt
    timeout 60 scp -i $S/hunt_key -o IdentitiesOnly=yes -o PubkeyAuthentication=yes -o PasswordAuthentication=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10 -P $p collect.sh root@127.0.0.1:/tmp/ </dev/null >/dev/null 2>&1; timeout 900 ssh -i $S/hunt_key -o IdentitiesOnly=yes -o PubkeyAuthentication=yes -o PasswordAuthentication=no -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10 -p $p root@127.0.0.1 'sh /tmp/collect.sh' > $D/guest.txt 2>&1 </dev/null
    gp=$((p+1000)); mon "gdbserver tcp:127.0.0.1:$gp" > /dev/null
    printf 'command script import $S/machthreads.py\ntarget create %s\ngdb-remote 127.0.0.1:%s\nthread backtrace all -c 14\ntarget variable vm_page_alloc_paused vm_page_laundry_count\nmachthreads\ndetach\nquit\n' "$K" "$gp" > $D/lldb.txt
    timeout 400 lldb -b -s $D/lldb.txt > $D/bt.txt 2>&1
    echo "   -> $(cat $D/status.txt) $(grep -c 'frame #0' $D/bt.txt) cpus; $(grep -m4 'frame #0' $D/bt.txt | sed 's/.*gnumach`//; s/(.*//' | tr '\n' ' ')"
  fi
  pkill -9 -f "hostfwd=tcp:127.0.0.1:$p-"; sleep 2
done
echo "$T DONE"
