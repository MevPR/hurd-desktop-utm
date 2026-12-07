# hurd-desktop-utm

Debian GNU/Hurd x86_64 as a small desktop on a Mac: a UTM (and plain QEMU)
image that boots the SMP GNU Mach kernel on four processors straight into
X with icewm and Chromium, in about two minutes on an Apple M3 Ultra
(emulated x86_64, no KVM).

This repository holds what turns the Debian GNU/Hurd system into that
desktop, the tools used to test and debug it, findings, and the
ready-to-run images (see [Releases](https://github.com/MevPR/hurd-desktop-utm/releases)).
The kernel, Hurd and glibc fixes it runs on live in their own repositories:

| Repository | What |
|---|---|
| [mach-SMP](https://github.com/MevPR/mach-SMP) | GNU Mach with all CPUs usable (`smp_pset=default`) and the SMP fixes |
| [hurd-SMP](https://github.com/MevPR/hurd-SMP) | fixes to the Hurd libraries and servers |
| [hurd-glibc](https://github.com/MevPR/hurd-glibc) | fixes to glibc's Hurd port |
| [chromium-hurd](https://github.com/MevPR/chromium-hurd) | Chromium for the Hurd |
| **hurd-desktop-utm** (this one) | the desktop image for UTM/QEMU, test and debug tools |

## Getting it

From the [latest release](https://github.com/MevPR/hurd-desktop-utm/releases/latest):

- **UTM**: download `Hurd-Desktop-v1.1.utm.zip`, unzip it and open the
  `.utm` bundle (double-click, or File → Open in UTM). Start it and keep
  the window visible.
- **QEMU**: download `hurd-desktop-v1.1.qcow2`, `hurd-desktop-swap-2G.qcow2`
  and [`run-hurd-desktop.sh`](run-hurd-desktop.sh), then run
  `sh run-hurd-desktop.sh` (`MEM=1G`, `CPUS=2`, `HEADLESS=1`, `SWAP=` to
  leave out the swap disk).

Login `root`, password `hurd`: change it with `passwd`. Each copy generates
its own ssh host keys on the first boot.

## The desktop

- Boots on tty1 into X (`guest/usr/local/sbin/hurd-autox`, from
  `/etc/inittab`): icewm, an xterm with the number of CPUs and the ssh
  address, and Chromium on https://www.duckduckgo.com
  (`guest/root/.xinitrc`). Leaving X gives the normal login prompt;
  `touch /etc/hurd-autox.disabled` turns the autostart off.
- 1920×1080 (`Modes` in the X configuration, 1280×800 and 1024×768 as
  fallbacks); Chromium sizes its window to the screen.
- X driver chosen per graphics card by `guest/usr/local/sbin/hurd-xconf`:
  `vmware` for QEMU/UTM's vmware-svga (PCI 15ad:0405, 2D acceleration
  without a kernel driver), `vesa` for the standard VGA.
- Absolute mouse through the vmmouse X driver and QEMU's `vmport`.
- Chromium runs with `--disable-gpu`; `touch /etc/chromium-x.gpu` starts
  it with the GPU process instead (ANGLE on SwiftShader Vulkan, WebGL
  works, the start takes about 10% longer). Mesa 20.2.6 on the Hurd has
  no working GLX client, so ANGLE on OpenGL is not available.
- After a forced power-off the boot repairs the root file system by
  itself (`FSCKFIX=yes` in `guest/etc/default/rcS`).
- Swap on a second disk (`/dev/wd1s1`, 2 GB in the release), so the system
  also runs with 1 GB of memory; it boots without that disk as well. This
  needs the [three swap fixes](docs/swap-deadlocks.md), which the image has.

UTM settings that matter: machine i440FX ("pc", not q35) with the
additional QEMU arguments `-device ahci,id=ahci`,
`-device ide-hd,drive=<drive id>,bus=ahci.0,bootindex=0`,
`-device ide-hd,drive=<swap drive id>,bus=ahci.1` and `-machine vmport=on`
(UTM names a drive `drive` followed by its identifier, and both drives use
the interface "None"); display "vmware-svga" (or "VGA"); network "Shared".
Keep the UTM window visible while it boots: macOS App Nap throttles a
hidden VM to a fraction of its speed.

## Findings

- [Swap on Debian GNU/Hurd: three deadlocks](docs/swap-deadlocks.md):
  why the system stopped as soon as it had to page, and the fixes
  ([gnumach](patches/gnumach), [netdde](patches/netdde)).
- [The rare start hang: fork leaves a descriptor locked in the child](docs/fork-fd-cells.md):
  a glibc bug in the Hurd's fork that made about one start in 30 to 80
  stop without a GPU process ([glibc](patches/glibc)).
- [The X session that ended by itself: pflocal released passed ports twice](docs/x-session-siglost.md):
  a failed `sendmsg` with descriptors made pflocal release the rights
  twice, and a client such as icewm could lose its socket to the X server
  ([hurd](patches/hurd)).

## Tools

| File | What |
|---|---|
| `tools/bootbench.py` | boots an image under QEMU the way UTM does and times ssh, console, page title and the painted DuckDuckGo logo |
| `tools/hunt.sh` | runs N boots and, on a failure, collects the screen, the guest's process tree and gdb backtraces of stuck children, and every kernel thread through QEMU's gdbstub |
| `tools/collect.sh` | the in-guest part of that collection |
| `tools/utmbench.sh` | the same timing for the VM in real UTM |
| `tools/machthreads.py` | lldb commands for a stopped GNU Mach (x86_64) through QEMU's gdbstub: `machthreads` (every task and thread with state, wait event, continuation, receive object and kernel backtrace), `machports` (receive rights and port sets with queued messages and waiting receivers), `machfind` (which tasks hold rights to given ports) |
| `tools/machintr.py` | lldb command `machintr`: user-space interrupt handlers of GNU Mach with their unacknowledged count |
| `tools/machksusp.py` | lldb command `machksusp` for a debug kernel that logs who suspends kernel threads |
| `tools/chromeloop.sh` | in the guest: starts Chromium again and again on an Xvfb display of its own (or the desktop's, `CL_DISPLAY=:0`) and stops when a child of the browser has not exec'd |
| `tools/machbogus.py` | lldb command `machbogus`: logs the user stack of every task the kernel reports for using a port name it does not have ("bogus port") |
| `tools/fdlocks.gdb` | gdb script: the lock word of every file descriptor cell of a Hurd process |
| `tools/swaprun.sh` | one 1 GB boot with a swap disk, Chromium and memcheck, reporting whether memcheck completes |
| `tools/finalize-image.sh` | in-guest cleanup before an image is shipped |
| `tests/memcheck.c` | fills more memory than the RAM with a pattern and checks it on every pass |
| `tests/forkfd.c` | forks while other threads do I/O on descriptors; reports children that hang before `open` returns |
| `tests/sendports.c` | sends a descriptor over a Unix socket whose peer is closed; pflocal released the passed port twice |
| `tests/mon.sh` | writes memory counters and every thread's wait state to the serial port every 15 s, so the last record before a hang survives it |
| `tests/webgl.html` | draws with WebGL, reads the pixel back and puts the result and the renderer into the page title |

Using the lldb commands, with QEMU started with a monitor socket:

```sh
echo 'gdbserver tcp:127.0.0.1:1234' | socat - UNIX-CONNECT:mon.sock
lldb -o 'command script import tools/machthreads.py' \
     -o 'target create gnumach' -o 'gdb-remote 127.0.0.1:1234' \
     -o 'machthreads rumpdisk mach-defpager'
```

`gnumach` is the unstripped kernel the image boots, from the kernel build.

## Work by

Magnus Reimann, done together with Claude (an AI model by Anthropic).
