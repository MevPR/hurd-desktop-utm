# Swap on Debian GNU/Hurd: three deadlocks

With 1 GB of memory and a swap partition, Debian GNU/Hurd amd64 stopped
within minutes as soon as programs used more memory than the RAM: no
ssh, a frozen screen, all processors idle. This happened with the SMP
kernel on 4 CPUs, with 1 CPU, and with Debian's own uniprocessor kernel
(GNU Mach 1.8+git20261028), so it is not an SMP problem; with 8 GB the
system never pages and the paths involved are never taken.

Three independent deadlocks were found, each one only after the
previous one was out of the way. With the three fixes, a program that
fills and checks 1.5 GB of memory on a 1 GB system with Chromium
running completes with no error and the system recovers (see
[Testing](#testing)).

## Setup and method

- Swap: a second virtual disk on the AHCI controller (`/dev/wd1`), one
  partition of type 82, `mkswap.linux /dev/wd1s1`, an `/etc/fstab` entry.
  The Hurd's default pager (`mach-defpager`) is always running.
- Load: Chromium on duckduckgo.com plus [`tests/memcheck.c`](../tests/memcheck.c),
  which fills 1536 MB with a pattern depending on block, word and pass
  and checks it on the next pass (4 threads, 3 passes).
- Diagnosis: the guest stops answering, so everything was read from the
  stopped kernel through QEMU's gdbstub with the lldb commands in
  [`tools/machthreads.py`](../tools/machthreads.py) (threads and their
  waits, ports and queued messages, which task holds a right) and
  [`tools/machintr.py`](../tools/machintr.py) (user interrupt handlers).
  The kernel has no frame pointers; `machthreads` scans each waiting
  thread's kernel stack for return addresses.

## 1. netdde holds the disk's interrupt line

Picture: `vm_page_alloc_paused` set, `vm_page_laundry_count` stuck at the
pageout daemon's limit (5), 90–170 threads asleep on
`vm_page_alloc_paused`. The pages sent to the default pager are never
released: three `memory_object_data_return` (2208) messages sit on one of
mach-defpager's port sets with no thread receiving there, because the
threads serving it wait for `device_write` replies whose send-once rights
rumpdisk holds. rumpdisk is idle: the disk's completion interrupts never
arrive.

`machintr`: IRQ 11 has two handlers, rumpdisk's (AHCI) and netdde's
(e1000), and netdde's has `n_unacked 1`. The kernel masks a user
interrupt line until its handler acknowledges it, and libirqhelp
acknowledges only after the driver's handler returned. netdde's threads
were waiting for memory (one on `vm_page_alloc_paused`, two in page
faults), so the shared line stayed masked, the disk could not complete
the swap writes, and the memory netdde waited for never came.

Moving the NIC to another PCI slot (another IRQ) made this picture
disappear, which confirmed it. UTM does not let you choose the slot.

**Fix** ([patch](../patches/netdde/wire-memory-and-threads.patch)): netdde
wires all its memory and makes every thread VM-privileged, as rumpdisk
does. `thread_wire` only works on the calling thread, so netdde
interposes `pthread_create` (exported from the executable, it also
serves libirqhelp and libddekit) to call it first in each new thread.

## 2. gsync faults with the task's map locked

Picture (with the NIC on its own IRQ): rumpdisk's threads wait in the
kernel on a `struct lock`, rumpdisk's own `vm_map` lock: `read_count`
1, `want_write` 1, eleven waiters. One rumpdisk thread is in
`gsync_wait` → `vm_map_lookup` → `lock_read`; the writers are
`vm_map_remove` (thread termination, `vm_deallocate`),
`vm_map_copyout_page_list` and `vm_map_copyin`; another thread waits in
`gsync_wake` on a gsync bucket's kmutex.

`gsync_wait` and `gsync_wake` look the futex address up with
`vm_map_lookup` and keep the map locked for reading while they `copyin`
the expected value (or `copyout` the new one with `GSYNC_MUTATE`), holding
the bucket's kmutex as well. When the futex page is paged out, the copy
faults and `vm_fault` locks the same map for reading again. Read locks are
not recursive and give way to waiting writers, so the fault waits behind
the writer, the writer waits for our read lock, and everything that hashes
to the bucket waits for us. When this hits rumpdisk, the swap path stops.
Upstream GNU Mach has the same code (`gsync: Use copyin()/copyout() to
access user memory`).

**Fix** ([patch](../patches/gnumach/0001-gsync-do-not-touch-user-memory-with-the-task-s-map-l.patch)):
for a task-local address (key: map and address) release the map lock
before touching user memory, and fault the word in first with no lock
held. Checking the value and queueing the waiter stay under the bucket
lock, so no wakeup can be missed. Remote tasks keep the old path
(`temp_mapping`, no copyin).

## 3. vm_fault waits with a placeholder page

Picture: memory is fine (allocations not paused, laundry 0), the pageout
daemon is idle, but 61 threads of exec, proc, auth, init, term, pflocal
and others are in page faults on the same event: a busy, *fictitious*
placeholder page in a one-page anonymous object referenced 70 times. One
pflocal thread is `SUSP|SWAPPED` with continuation `vm_fault_continue`:
woken, but suspended.

When `vm_fault_page` goes down a shadow chain it leaves a busy placeholder
(`first_m`) in the first object, and other faults on that page wait for
it. If it finds a busy page further down, it waits for it with `first_m`
still busy (and saves `first_m` for its continuation). If the thread is
suspended during that interruptible wait (`hurd_thread_cancel` does that
to interrupt an RPC), the wakeup leaves it stopped, still holding the
placeholder, and whoever is to resume it may fault on the same page.

**Fix** ([patch](../patches/gnumach/0002-vm_fault-do-not-wait-for-a-busy-page-while-holding-a.patch)):
when a placeholder is held, back off (release everything, wait, retry the
fault), as `vm_fault_page` already does for its other waits.

The gnumach patches apply to upstream GNU Mach (written against
`c5c121ae`) and to mach-SMP's `smp-integration2`; with them the gnumach
test suite passes (13 of 13, test-multiboot skipped), `test-gsync`
included.

## Things ruled out on the way

- The pageout daemon looked *suspended* (`TH_SUSP`, `suspend_count` 1).
  It is the kernel's startup thread and carries that flag from its
  creation; a debug kernel logging every suspension of a kernel thread
  logged none. It wakes up on its timeout as it should.
- Making all of rumpdisk's threads VM-privileged (debug kernel) did not
  help: rumpdisk was not waiting for memory.
- ext2fs does not need to be wired: swap does not go through the file
  system, and file pages have their own laundry limit.

## Testing

| Configuration (1 GB, swap, Chromium, memcheck 1536 MB × 3) | Result |
|---|---|
| Debian kernel or SMP kernel, no fixes | stops within 4 minutes, every time |
| NIC on its own IRQ, no fixes | stops (deadlock 2 or 3) |
| gsync fix only, NIC on its own IRQ | stops (deadlock 3) |
| all three fixes, shared IRQ as in UTM | memcheck completes with 0 errors in 4 of 4 runs (57 to 70 minutes each, up to 229 MB of swap in use) |
| all three fixes, 8 GB, no swap (regression) | 15 of 15 boots to a painted page |

Under emulation (QEMU TCG) the heaviest paging takes most of an hour,
during which ssh does not answer; the system then continues normally.
