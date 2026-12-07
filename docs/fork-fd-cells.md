# The rare start hang: fork leaves a descriptor locked in the child

About one start in 30 to 80 of the desktop stopped half-way: X and icewm
were up, Chromium had a window but did not paint, and there was no GPU
process. The kernel was idle. This was a glibc bug in the Hurd's `fork`,
not a kernel one, and it can hit any multi-threaded program that forks.

## Picture

`ps` showed a child of the Chromium browser that still had the
browser's arguments and 0.01–0.03 s of CPU time: forked, never exec'd.
In the kernel (QEMU gdbstub, [`machthreads`](../tools/machthreads.py))
its main thread waited in `gsync_wait`, the futex behind glibc's
low-level locks; the second thread was the signal thread, idle.

gdb in the guest (with `libc0.3-dbg`, `gdb -readnever EXE PID`, then
`x/300a $sp` because the unwinder stops at the MIG stub) gave the
caller:

```
open64 → _hurd_intern_fd → _hurd_alloc_fd → __spin_lock → gsync_wait
```

[`tools/fdlocks.gdb`](../tools/fdlocks.gdb) prints the lock word of every
descriptor cell. In the hanging child exactly one was taken:

```
fd 103 at 0x50937373b90: port.lock 2 port 0x91  ctty.lock 0
_hurd_dtable_lock 1
```

(`2` = locked with a waiter; the dtable lock is the child's own, taken
in `_hurd_alloc_fd`.)

## Cause

Every I/O call on a descriptor (`HURD_FD_PORT_USE`, `_hurd_port_get`,
`_hurd_port_free`, close, dup) takes that descriptor's port cell lock for
a few instructions, without the dtable lock. On the Hurd these spin locks
are low-level locks that sleep in `gsync_wait`.

`_Fork` takes `_hurd_fork_locks` (the dtable lock among them),
`_hurd_id.lock`, `_hurd_siglock`, the malloc locks and the cells of the
standard ports (`_hurd_ports`), then stops every other thread with
`proc_dostop` and copies the address space. It did not take the
descriptor cells. A thread stopped inside one of those short sections
leaves its cell locked in the copy. The child's next `open` allocates a
descriptor, `_hurd_alloc_fd` locks every cell from 0 upwards to find a
free one, and waits for good. Chromium's browser has dozens of threads
doing I/O, so its children (GPU process, utilities, renderers) hit this
now and then; with more CPUs the window is hit more often.

Not the cause: sshd occasionally rejecting the password during these
tests. That was sshpass on the Mac sending an empty password (sshd logs
`Failed none` and never calls PAM); with `SSH_ASKPASS` 0 of 100 logins
failed, with sshpass 5 of 90. Copy-on-write after fork was checked as
well (a child must not see the parent's later writes nor stale pages)
and is correct.

## Fix

[`patches/glibc/local-smp-fork-fd-cells.diff`](../patches/glibc/local-smp-fork-fd-cells.diff)
(Debian glibc 2.43-7, as 2.43-7+smp2; as a commit on upstream glibc:
[hurd-glibc `hurd-fork-fd-cells`](https://github.com/MevPR/hurd-glibc/commits/hurd-fork-fd-cells),
also in `hurd-smp` and `main` there): `_Fork` locks the port and ctty
cells of every descriptor before the standard port cells and before
stopping the other threads, and unlocks them in the parent once the
address space and the rights are copied, and in the child. The dtable lock
is already held, so the table cannot change meanwhile.

Lock order: dtable lock → descriptor port cell → descriptor ctty cell →
standard port cells. That is the order the rest of glibc uses:
`HURD_FD_PORT_USE`, close and dup take a descriptor's port cell before its
ctty cell, and `_hurd_port2fd` holds a descriptor's port cell while it
takes the `CTTYID` standard port cell, so the descriptor cells must come
first (locking them after `_hurd_ports` would deadlock with `open`).

## Testing

[`tests/forkfd.c`](../tests/forkfd.c): 8 threads `fstat`/`pread` on 64
descriptors while the main thread forks; the child only `open`s
`/dev/null` and exits.

| glibc | Result |
|---|---|
| 2.43-7+smp1 | 2 of 500 and 3 of 468 children stuck (the one examined: fd 53's cell locked, waiting in `_hurd_alloc_fd`) |
| 2.43-7+smp2 | 0 of 2000 |

[`tools/chromeloop.sh`](../tools/chromeloop.sh) starts Chromium again and
again on an Xvfb display of its own and stops when a child of the browser
has not exec'd after 60 s (12 and 10 loops in 6 and 5 VMs, each VM
also running the desktop's Chromium):

| glibc | Result |
|---|---|
| 2.43-7+smp1 | a child stuck before exec after 14 starts, with fd 103's cell locked |
| 2.43-7+smp2 | 309 starts, no child stuck |
