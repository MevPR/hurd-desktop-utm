Debian GNU/Hurd x86_64 on several processors - mach-SMP release smp-v1.0
https://github.com/MevPR/mach-SMP/releases/tag/smp-v1.0

Login: root, password "hurd" (change it: passwd).  sshd allows root
logins with password; do not expose port 22 of this VM to a network.

Boots /boot/gnumach-1.8-amd64-smp-v1.0.gz with smp_pset=default (all
CPUs in the default processor set).  The stock uniprocessor kernel is
still in the GRUB menu under "Advanced options".

Installed fixes (originals kept in /root/orig):
  hurd-SMP: libports, libfshelp, libpager, ext2fs(.static), pflocal,
            console (/root/orig/hfix)
  netdde:   libddekit timer fix, binary patch (/root/orig/hfix/netdde)
  glibc:    Debian 2.43-7 rebuilt as 2.43-7+smp1 with the fork fixes of
            hurd-glibc smp-v1.1 (signal thread state; _hurd_id.lock across
            fork), packages held (apt-mark showhold); originals of the
            smp-v1.0 binary patch in /root/orig

Chromium test (as for the release):
  sh /root/chrome-test.sh 1800 run1
  -> screenshots /tmp/shot-run1-*.png (DISPLAY :1 via Xvfb)
Under QEMU without KVM the page appears after 15-20 minutes.

UTM / Chromium desktop (2026-12-03, updated 2026-12-04)
  The VM boots straight into X: icewm, an xterm (CPUs, kernel options,
  the ssh address) and Chromium on https://www.duckduckgo.com, about
  2 minutes from power-on on an M3 Ultra.  Logging out of X (icewm
  menu, or Ctrl+Alt+Backspace) gives the normal login prompt on tty1.
  - no autostart:  touch /etc/hurd-autox.disabled   (then log in, startx)
  - other page:    CHROMIUM_URL=https://example.org startx
  - ssh:           ssh root@<address shown in the xterm / on tty1>
                   (fixed host keys, the same in every copy of this image)
  Files: /usr/local/sbin/hurd-autox (tty1 in /etc/inittab), /root/.xinitrc,
  /etc/X11/xorg.conf (vesa, Hurd console repeaters), the small console
  font /usr/share/hurd/vga-small.bdf (/etc/default/hurd-console), and
  /etc/rc.local.  Originals in /root/orig.
  Kernel /boot/gnumach-1.8-amd64-smp-20261205.gz: smp-v1.0 plus SMP
  fixes for a PS/2 mouse lost wakeup that hung the Hurd console, the
  PIT delay loop that hung AP startup under QEMU 7.2, thread lock
  order deadlocks in thread_dowait/thread_halt and thread_suspend, and
  port reference counts changed without the port lock
  (memory_object_release, device interrupt ports).  The
  20261203 and v1.0 kernels and the stock kernel stay in the GRUB
  menu under "Advanced options".
  Needs the i440FX ("pc") machine with an AHCI controller.

Mouse under X (2026-12-04)
  X uses the vmmouse driver (/usr/lib/xorg/modules/input/vmmouse_drv.so,
  xf86-input-vmmouse 13.2.0 built on this system; Driver "vmmouse" in
  /etc/X11/xorg.conf, original in /root/orig/xorg.conf.mouse).  With QEMU
  option -machine vmport=on (set in the UTM configuration) the pointer is
  absolute: it follows the host pointer, no capture needed.  Without
  vmport, the driver falls back to the PS/2 mouse (relative; in UTM click
  into the window to capture it, Ctrl+Option to release).

Chromium 0hurd3 and libpipe fix (2026-12-05)
  Chromium 157.0.8103.78-0hurd3: identifies as GNU/Hurd (user agent
  "X11; GNU/Hurd x86_64"), built without DCHECKs, and works around
  glibc's fork() copying _hurd_id.lock while it is held.  Started with
  --disable-gpu: without OpenGL the GPU process only does software
  compositing anyway.
  /usr/lib/x86_64-gnu/libpipe.so.0.3 is rebuilt with a fix for
  pipe_pair_select (one select node linked into two pipes' lists made
  pflocal crash under Chromium); Debian's original is in
  /root/orig/hfix/libpipe.so.0.3.debian.

Unclean power-off (2026-12-05)
  /etc/default/rcS sets FSCKFIX=yes, so after a forced stop the boot
  fsck repairs the root file system by itself instead of stopping in
  the maintenance shell.  Shut down with "halt" (or the UTM shutdown
  request) when you can.

glibc 2.43-7+smp1 (2026-12-06)
  libc0.3, libc0.3-dev, libc-bin, libc-dev-bin and libc-gconv-modules-extra
  are Debian's glibc 2.43-7 with two patches from hurd-glibc smp-v1.1:
  fork fetches the signal thread state before resuming it, and fork takes
  _hurd_id.lock, so a child no longer hangs in exec when another thread
  was in access()/getuid() during fork.  The packages are on hold so that
  apt does not replace them with a Debian version without the fixes; to
  return to Debian's: apt-mark unhold libc0.3 libc0.3-dev libc-bin
  libc-dev-bin libc-gconv-modules-extra && apt-get install --allow-downgrades ...

Full HD, graphics driver and GPU (2026-12-06)
  X runs at 1920x1080 (Modes in /etc/X11/xorg.conf; 1280x800 and
  1024x768 as fallbacks); Chromium sizes its window to the screen.
  /usr/local/sbin/hurd-xconf, called by hurd-autox before startx, picks
  the X driver for the graphics card: vmware for QEMU/UTM's vmware-svga
  (PCI 15ad:0405, /etc/X11/xorg.conf.vmware), vesa for the standard VGA
  (/etc/X11/xorg.conf.vesa).  With startx by hand, run hurd-xconf first.
  UTM: Display "vmware-svga" (or "VGA" for vesa).
  GPU: Chromium runs with --disable-gpu.  touch /etc/chromium-x.gpu to
  start it with the GPU process instead (ANGLE on SwiftShader Vulkan):
  WebGL works, the start takes about 10% longer.  Mesa's GLX does not
  work with this Mesa 20.2.6 (glxinfo fails with GLXBadContext), so
  ANGLE on OpenGL is not available.
