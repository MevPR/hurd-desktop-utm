# The X session that ended by itself: pflocal released passed ports twice

Rarely, the desktop's X session ended on its own: icewm exited, xinit
then stopped the X server, and tty1 showed the login prompt. It was seen
once in 90 boots and, with Chromium started again and again on the
desktop, about once per VM-hour. The cause was in pflocal, the Hurd's
server for Unix sockets, and was the same before and after the glibc fork
fix of v1.1.

## Picture

With `exec icewm` in `.xinitrc` replaced by
`icewm; echo "icewm exited: status $?"`, the session log said:

```
Resource lost
icewm exited: status 160
xinit: connection to X server lost
```

160 = 128 + 32, and signal 32 on the Hurd is `SIGLOST`. glibc raises it
when an I/O call on a descriptor finds the server's port gone
(`EMACH_SEND_INVALID_DEST`, `EMIG_SERVER_DIED`): icewm's socket to the X
server had died under it. icewm did not crash.

Shortly before, the kernel had logged, in the syslog:

```
task /hurd/pflocal(13) looked up a bogus port 140 for 21131   (twice)
task /hurd/pflocal(13) looked up a bogus port 140 for 26115   (twice)
task /hurd/pflocal(13) deallocating a bogus port 140
```

and messages like the last one every 10 to 30 minutes. pflocal was
replying to (`21131` = reply to `io_select_timeout`, `26115` = reply to
`socket_recv`) and releasing port names it no longer had: something in
pflocal released rights that were not its own any more.

## Who releases them

[`tools/machbogus.py`](../tools/machbogus.py) is an lldb command for the
running kernel (QEMU gdbstub): it breaks on the kernel's `printf`, keeps
only the "bogus port" messages, and logs the task's user registers and
user stack. The first catch:

```
cpu 3 task /hurd/pflocal(13): deallocating a bogus port 717
cpu 2 task /hurd/pflocal(13): deallocating a bogus port 717
```

Two pflocal threads at the same moment, with the same user stack, which
gdb in the guest resolved to

```
mach_msg_server_timeout+230 → mach_msg_destroy+160 → mach_port_deallocate
```

That is glibc's RPC server loop after a server function returned an
error: it destroys the request message and with it the port rights the
message carried (the usual MIG convention).

## Cause

`S_socket_send` (pflocal/socket.c), when the send failed, also released
the ports passed with the message itself and then returned the error:

```c
      if (err)
	/* The send failed, so free any resources it would have consumed
	   (mig gets rid of memory, but we have to do everything else). */
	{ ...
	  while (num_ports-- > 0)
	    mach_port_deallocate (mach_task_self (), *ports++);
	}
```

So every failed `sendmsg` with descriptors (`SCM_RIGHTS`) released the
rights twice. The common failure is `EPIPE`, the peer having gone, and
Chromium's IPC passes descriptors over Unix sockets all the time while its
processes come and go. Usually the second release only hits an empty name
(the "bogus port" message). When pflocal has meanwhile reused the name for
another right, the second release takes that one away: the reply port of
another RPC (the replies to name 140 above) or a client's socket port, and
that client gets `SIGLOST`. If the client is icewm, the session ends.

## Fix

[`patches/hurd/0001-pflocal-do-not-release-the-ports-of-a-failed-send-tw.patch`](../patches/hurd/0001-pflocal-do-not-release-the-ports-of-a-failed-send-tw.patch),
on current upstream Hurd:

- `S_socket_send` leaves the ports to the destruction of the request and
  only drops its own reference to the source address.
- `pipe_send` (libpipe) could fail after it had queued a control packet
  holding the ports, while waiting for room for the data; the ports then
  belonged to the queue (a reader may already have taken them). It now
  reports the send as done with the amount written so far, as it already
  did for partial writes, so the ports are not released by the caller too.

## Testing

[`tests/sendports.c`](../tests/sendports.c) sends a descriptor over a
socket whose peer is closed, so that every send fails with `EPIPE`:

| pflocal | 200 sends |
|---|---|
| Debian 0.9.git20261028 (+ earlier fixes) | 199 `EPIPE`, 190 "pflocal deallocating a bogus port" (the other 9 released whatever the name denoted by then) |
| with the fix | 194 `EPIPE`, no message |

[`tools/chromeloop.sh`](../tools/chromeloop.sh) with `CL_DISPLAY=:0`
(Chromium started again and again on the desktop, two loops per VM, the
desktop's own Chromium running too), 6 VMs:

| pflocal | Result |
|---|---|
| Debian 0.9.git20261028 (+ earlier fixes) | "bogus port" messages from pflocal within minutes in every VM; one X session ended after 59 minutes (icewm: `SIGLOST`) |
| with the fix | 90 minutes, about 540 Chromium starts: no message, no X session ended |
