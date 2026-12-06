#!/usr/bin/env python3
"""Boot a disk like UTM would, timestamp serial output, detect ssh readiness.
usage: bootbench.py IMG OUTDIR [--keep]
env: SMP MEM PORT EXTRA QEMU, SNAP=1 (throw writes away), FULL=1 AUTOX=1 (wait for X
and Chromium, detect the DuckDuckGo title and the painted logo), LIMIT (s),
GPU (QEMU display device, default VGA), NICOPT (extra e1000 options, e.g. ,addr=0x6)"""
import os, sys, time, subprocess, socket, threading
img, out = sys.argv[1], sys.argv[2]; keep = '--keep' in sys.argv
os.makedirs(out, exist_ok=True)
port = os.environ.get('PORT', '2230'); mon = os.path.join(out, 'mon.sock')
if os.path.exists(mon): os.unlink(mon)
cmd = os.environ.get('QEMU', 'qemu-system-x86_64').split() + ['-nodefaults', '-vga', 'none', '-device', os.environ.get('GPU', 'VGA'),
  '-accel', 'tcg,thread=multi,tb-size=2048', '-machine', 'pc-i440fx-7.2,vmport=off,hpet=off',
  '-cpu', 'core2duo-v1', '-smp', os.environ.get('SMP', '4'), '-m', os.environ.get('MEM', '8192'),
  '-device', 'e1000,mac=52:54:00:12:34:56,netdev=net0' + os.environ.get('NICOPT', ''),
  '-netdev', 'user,id=net0,hostfwd=tcp:127.0.0.1:%s-:22' % port,
  '-drive', 'if=none,media=disk,id=drive0,file=%s,discard=unmap,detect-zeroes=unmap%s' % (img, ',snapshot=on' if os.environ.get('SNAP', '') not in ('', '0') else ''),
  '-device', 'ahci,id=ahci', '-device', 'ide-hd,drive=drive0,bus=ahci.0,bootindex=0',
  '-display', 'none', '-serial', 'stdio', '-monitor', 'unix:%s,server,nowait' % mon] + os.environ.get('EXTRA', '').split()
if os.environ.get('CDROM'):
    cmd = [c.replace('bootindex=0', 'bootindex=1') for c in cmd] + ['-drive', 'if=none,media=cdrom,id=cd0,readonly=on,file=' + os.environ['CDROM'], '-device', 'ide-cd,drive=cd0,bus=ide.1,bootindex=0']
t0 = time.time()
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
log = open(os.path.join(out, 'serial-ts.log'), 'w')
def reader():
    buf = b''
    while True:
        c = p.stdout.read(1)
        if not c: break
        if c in b'\r\n':
            if buf.strip():
                line = buf.decode('utf-8', 'replace')
                log.write('%7.1f %s\n' % (time.time() - t0, line)); log.flush()
            buf = b''
        else: buf += c
threading.Thread(target=reader, daemon=True).start()
def shot(name):
    try:
        s = socket.socket(socket.AF_UNIX); s.connect(mon); s.recv(4096)
        s.send(('screendump %s\n' % os.path.join(out, name)).encode()); time.sleep(0.5); s.close()
    except Exception: pass
ready = None; last = 0
sshopt = ['-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null', '-o', 'PubkeyAuthentication=no', '-o', 'LogLevel=ERROR', '-o', 'ConnectTimeout=5']
while time.time() - t0 < float(os.environ.get('LIMIT', '900')):
    el = time.time() - t0
    if el - last >= 15: shot('t%04d.ppm' % el); last = el
    if el > 30:
        r = subprocess.run(['sshpass', '-p', 'hurd', 'ssh'] + sshopt + ['-p', port, 'root@127.0.0.1', 'true'], capture_output=True, timeout=60) if True else None
        if r.returncode == 0: ready = time.time() - t0; break
    time.sleep(3)
print('SSH_READY %.1f' % ready if ready else 'SSH_TIMEOUT', flush=True)
log.write('SSH_READY %s\n' % ready); log.flush()
shot('ready.ppm')
cons = None
while ready and time.time() - t0 < float(os.environ.get('LIMIT', '900')):
    r = subprocess.run(['sshpass', '-p', 'hurd', 'ssh'] + sshopt + ['-p', port, 'root@127.0.0.1',
        'test -e /dev/cons/kbd && echo OK'], capture_output=True, text=True, timeout=60)
    if 'OK' in r.stdout: cons = time.time() - t0; break
    time.sleep(2)
print('CONSOLE_READY %.1f' % cons if cons else 'CONSOLE_TIMEOUT', flush=True)
log.write('CONSOLE_READY %s\n' % cons); log.flush()
shot('console.ppm')
def keys(text):
    m = {' ':'spc','\n':'ret','-':'minus','.':'dot','/':'slash'}
    s2 = socket.socket(socket.AF_UNIX); s2.connect(mon); s2.recv(4096)
    for ch in text:
        s2.send(('sendkey %s\n' % m.get(ch, ch)).encode()); time.sleep(0.1)
    s2.close()
page = None
if cons and os.environ.get('FULL'):
    if not os.environ.get('AUTOX'):
        keys('root\n'); time.sleep(4); keys('hurd\n'); time.sleep(4); keys('startx\n')
    last = 0
    while time.time() - t0 < float(os.environ.get('LIMIT', '900')):
        el = time.time() - t0
        if el - last >= 15: shot('x%04d.ppm' % el); last = el
        r = subprocess.run(['sshpass', '-p', 'hurd', 'ssh'] + sshopt + ['-p', port, 'root@127.0.0.1',
            'DISPLAY=:0 XAUTHORITY=/root/.Xauthority xwininfo -root -tree 2>/dev/null | grep -c "DuckDuckGo"'], capture_output=True, text=True, timeout=60)
        if r.stdout.strip() not in ('', '0'): page = time.time() - t0; break
        time.sleep(2)
    print('PAGE_READY %.1f' % page if page else 'PAGE_TIMEOUT', flush=True)
    log.write('PAGE_READY %s\n' % page); log.flush()
    def orange(path):
        try:
            d = open(path, 'rb').read()
            parts = d.split(b'\n', 3); w, h = map(int, parts[1].split()); px = parts[3]
            n = 0
            for y in range(200, min(h, 700), 2):
                row = y * w * 3
                for x in range(0, w, 2):
                    r, g, b = px[row + 3*x], px[row + 3*x + 1], px[row + 3*x + 2]
                    if r > 200 and 70 < g < 110 and b < 80: n += 1
            return n
        except Exception: return 0
    painted = None
    while page and time.time() - t0 < float(os.environ.get('LIMIT', '900')):
        f = os.path.join(out, 'p%04d.ppm' % (time.time() - t0)); shot(os.path.basename(f)); time.sleep(1)
        if orange(f) > 200: painted = time.time() - t0; break
        time.sleep(2)
    print('PAINTED %.1f' % painted if painted else 'PAINT_TIMEOUT', flush=True)
    log.write('PAINTED %s\n' % painted); log.flush()
    shot('page.ppm')
    if not painted:
        r = subprocess.run(['sshpass', '-p', 'hurd', 'ssh'] + sshopt + ['-p', port, 'root@127.0.0.1',
            'grep -v "^#[0-9]" /tmp/chromium-x.log | tail -80; echo ====; cat /root/.hurd-autox.log | tail -30; echo ====; grep -E "\(EE\)|\(WW\)|Fatal" /var/log/Xorg.0.log | tail -20; echo ====; ls -la /dev/cons/ /run/hurd-autox.done; ps -e -o pid,args | grep -E "[a]utox|[g]etty|[l]oginpr|[X]org"; ps -e -o pid,args | grep -c [c]hromium; dmesg 2>/dev/null | tail -5'], capture_output=True, text=True, timeout=120)
        open(os.path.join(out, 'fail.txt'), 'w').write(r.stdout + r.stderr)
if not keep:
    subprocess.run(['sshpass', '-p', 'hurd', 'ssh'] + sshopt + ['-p', port, 'root@127.0.0.1', 'sync; (sleep 1; halt) </dev/null >/dev/null 2>&1 &'], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    try: p.wait(240)
    except subprocess.TimeoutExpired: p.kill()
    print('QEMU exited %.1f' % (time.time() - t0))
else:
    print('kept running, pid', p.pid); p.wait()
