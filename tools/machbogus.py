# lldb command "machbogus LOGFILE [TASK]" for a running GNU Mach (x86_64)
# under QEMU's gdbstub: whenever the kernel reports a task using a port
# name it does not have ("deallocating a bogus port", "looked up a bogus
# port"), append the task, the name, the kernel backtrace and the task's
# user registers and user stack to LOGFILE, and continue.  With TASK, only
# tasks whose name contains it are logged.  It breaks on the kernel's
# printf, which is rarely called, and looks at the format string.
#
#   lldb -o 'command script import tools/machbogus.py' \
#        -o 'target create gnumach' -o 'gdb-remote 127.0.0.1:1234' \
#        -o 'machbogus /tmp/bogus.log pflocal' -o 'continue'
#
# The user stack is read through the page tables of the CPU that hit the
# breakpoint, which runs the task in its system call.  Symbolize the
# addresses in the guest, e.g. with /proc/PID/maps and "gdb -batch -ex
# 'info symbol OFFSET' LIBRARY".

import lldb
import time

STATE = {}
KERNEL_STACK_SIZE = 4096


def u64(process, addr):
    err = lldb.SBError()
    v = process.ReadUnsignedFromMemory(addr, 8, err)
    return v if err.Success() else None


def on_hit(frame, bp_loc, extra_args, internal_dict):
    # Stopped at the entry of the kernel's printf: only "task %.*s ... a
    # bogus port %lu ..." messages are of interest; their arguments give
    # the task name (length in rsi, pointer in rdx) and the port name (rcx).
    thread = frame.GetThread()
    process = thread.GetProcess()
    target = process.GetTarget()
    err = lldb.SBError()
    reg = lambda r: frame.FindRegister(r).GetValueAsUnsigned()
    fmt = process.ReadCStringFromMemory(reg('rdi'), 120, err) or ''
    if 'bogus port' not in fmt:
        return False
    n = min(reg('rsi'), 64)
    task = process.ReadCStringFromMemory(reg('rdx'), n + 1, err)[:n] if n else '?'
    want = STATE.get('task')
    if want and want not in task:
        return False
    what = fmt.split('%.*s', 1)[-1].split('%lu')[0].strip()
    rsp = frame.GetSP()
    top = (rsp & ~(KERNEL_STACK_SIZE - 1)) + KERNEL_STACK_SIZE
    iks = top - target.FindFirstType('i386_kernel_state').GetByteSize()
    ss = u64(process, iks - 8)
    out = ['==== %s cpu %d task %s: %s %d%s' % (
        time.strftime('%H:%M:%S'), thread.GetIndexID(), task, what,
        reg('rcx'), (' for msgid %d' % reg('r8')) if 'for %d' in fmt else '')]
    out.append('kernel: ' + ' < '.join(
        str(f.GetFunctionName() or hex(f.GetPC())) for f in thread.frames[1:10]))
    if ss:
        st = target.FindFirstType('i386_saved_state')
        regs = {}
        for i in range(st.GetNumberOfFields()):
            f = st.GetFieldAtIndex(i)
            regs[f.GetName()] = u64(process, ss + f.GetOffsetInBytes())
        out.append('user: rip %#x rsp %#x rbp %#x rdi %#x rsi %#x' % (
            regs.get('eip') or 0, regs.get('uesp') or 0, regs.get('ebp') or 0,
            regs.get('edi') or 0, regs.get('esi') or 0))
        usp = regs.get('uesp') or 0
        words = []
        for i in range(128):
            w = u64(process, usp + 8 * i)
            if w is None:
                break
            words.append('%#x' % w)
        out.append('ustack: ' + ' '.join(words))
    with open(STATE['log'], 'a') as f:
        f.write('\n'.join(out) + '\n')
    return False


def machbogus(debugger, command, result, internal_dict):
    args = command.split()
    STATE['log'] = args[0] if args else '/tmp/machbogus.log'
    STATE['task'] = args[1] if len(args) > 1 and args[1] != '-' else None
    target = debugger.GetSelectedTarget()
    bp = target.BreakpointCreateByName('printf')
    bp.SetScriptCallbackFunction('machbogus.on_hit')
    result.AppendMessage('machbogus: breakpoint on printf (%d locations), logging to %s'
                         % (bp.GetNumLocations(), STATE['log']))


def __lldb_init_module(debugger, internal_dict):
    debugger.HandleCommand('command script add -f machbogus.machbogus machbogus')
