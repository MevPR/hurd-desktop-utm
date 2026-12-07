#!/bin/sh
# Run in the guest after a failed start: process tree, logs, and gdb
# backtraces of children that were forked but did not exec (same
# arguments as their parent), plus the children of xinit.
ps -e -o pid=,ppid=,stat=,time=,args= > /tmp/ps.txt
echo "==== ps"; cut -c1-170 /tmp/ps.txt
awk '{pid=$1; ppid=$2; $1=$2=$3=$4=""; a[pid]=$0; p[pid]=ppid} END {for (x in a) if (x > 20 && p[x] in a && a[x] == a[p[x]]) print x}' /tmp/ps.txt > /tmp/stuck.txt
x=$(awk '$5 ~ /xinit$/ {print $1}' /tmp/ps.txt | head -1)
[ -n "$x" ] && awk -v x=$x '$2 == x {print $1}' /tmp/ps.txt >> /tmp/stuck.txt
echo "==== candidates: $(tr '\n' ' ' < /tmp/stuck.txt)"
for p in $(sort -u /tmp/stuck.txt); do
  echo "==== gdb $p: $(awk -v p=$p '$1 == p' /tmp/ps.txt | cut -c1-120)"
  exe=$(awk -v p=$p '$1 == p {print $5}' /tmp/ps.txt)
  case $exe in /*) ;; *) exe=$(command -v "$exe") ;; esac
  timeout 600 gdb -q -batch -readnever -ex "info threads" -ex "thread apply all bt 20" -ex "info sharedlibrary" "$exe" $p 2>&1 | grep -v "^\[New\|^warning" | head -120
done
echo "==== autox"; cat /root/.hurd-autox.log
echo "==== chromium"; grep -v dbus /tmp/chromium-x.log 2>/dev/null | tail -25
echo "==== Xorg"; grep -E "\(EE\)|Fatal" /var/log/Xorg.0.log | tail -10
