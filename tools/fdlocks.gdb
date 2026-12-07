# gdb -q -batch -readnever -x fdlocks.gdb EXE PID: print the lock word of every
# file descriptor cell (port, ctty) and of _hurd_dtable_lock in a Hurd process.
# Needs libc symbols (libc0.3-dbg).  Offsets: struct hurd_fd { hurd_port port
# (lock 0, users 8, port 16); int flags; hurd_port ctty (lock 32) }.
set $n = *(int *) &_hurd_dtablesize
set $t = *(long *) &_hurd_dtable
printf "dtablesize %d table %#lx\n", $n, $t
set $i = 0
while $i < $n
  set $d = *(long *) ($t + 8 * $i)
  if $d != 0
    printf "fd %3d at %#lx: port.lock %d port %#x  ctty.lock %d\n", $i, $d, *(int *) $d, *(int *) ($d + 16), *(int *) ($d + 32)
  end
  set $i = $i + 1
end
printf "_hurd_dtable_lock %d\n", *(int *) &_hurd_dtable_lock
