# lldb script: list every task and thread of a stopped GNU Mach (x86_64)
# with state, wait event, continuation and a kernel backtrace from the
# saved kernel context.  Usage, attached through QEMU's gdbstub:
#   command script import machthreads.py
#   machthreads [name-substring ...]
import lldb

KERNEL_STACK_SIZE = 4096        # 1 page unless built for Xen PV (MACH_PV_PAGETABLES)
IKS_SIZE = 8 * 8          # struct i386_kernel_state on x86_64: 8 longs
TEXT_LO = 0xffffffff81000000
TEXT_HI = 0xffffffff81100000
TH_STATES = [(0x01, 'WAIT'), (0x02, 'SUSP'), (0x04, 'RUN'), (0x08, 'UNINT'),
             (0x10, 'HALTED'), (0x20, 'IDLE'), (0x0100, 'SWAPPED'),
             (0x0200, 'SW_COMING_IN')]


def sym(target, addr):
    if not addr:
        return '0'
    a = target.ResolveLoadAddress(addr)
    s = a.GetSymbol()
    if s.IsValid():
        off = addr - s.GetStartAddress().GetLoadAddress(target)
        return '%s+0x%x' % (s.GetName(), off)
    return hex(addr)


def u64(process, addr):
    err = lldb.SBError()
    v = process.ReadUnsignedFromMemory(addr, 8, err)
    return v if err.Success() else None


def queue(target, head_addr, elem_type, field):
    """Yield the elements of a Mach queue built with queue_enter: the
    links hold element pointers, and an element's chain is ELEM.FIELD."""
    process = target.GetProcess()
    off = None
    for i in range(elem_type.GetNumberOfFields()):
        f = elem_type.GetFieldAtIndex(i)
        if f.GetName() == field:
            off = f.GetOffsetInBytes()
    elt = u64(process, head_addr)
    n = 0
    while elt and elt != head_addr and n < 5000:
        yield target.CreateValueFromAddress('e', lldb.SBAddress(elt, target), elem_type)
        elt = u64(process, elt + off)
        n += 1


def machthreads(debugger, command, result, internal_dict):
    target = debugger.GetSelectedTarget()
    process = target.GetProcess()
    want = command.split()
    task_t = target.FindFirstType('task')
    thread_t = target.FindFirstType('thread')
    pset = target.FindGlobalVariables('default_pset', 1).GetValueAtIndex(0)
    head = pset.GetChildMemberWithName('tasks').GetLoadAddress()
    out = []
    for task in queue(target, head, task_t, 'pset_tasks'):
        nf = task.GetChildMemberWithName('name')
        err = lldb.SBError()
        name = process.ReadCStringFromMemory(nf.GetLoadAddress(), 64, err) or ''
        if want and not any(w in name for w in want):
            continue
        out.append('TASK %s %s' % (hex(task.GetLoadAddress()), name))
        th_head = task.GetChildMemberWithName('thread_list').GetLoadAddress()
        for th in queue(target, th_head, thread_t, 'thread_list'):
            st = th.GetChildMemberWithName('state').GetValueAsUnsigned()
            sts = '|'.join(n for b, n in TH_STATES if st & b) or hex(st)
            ev = th.GetChildMemberWithName('wait_event').GetValueAsUnsigned()
            ks = th.GetChildMemberWithName('kernel_stack').GetValueAsUnsigned()
            sf = th.GetChildMemberWithName('swap_func').GetValueAsUnsigned()
            line = '  th %s %-18s ev=%s cont=%s' % (hex(th.GetLoadAddress()), sts,
                                                      sym(target, ev), sym(target, sf))
            rcv = th.GetChildMemberWithName('saved').GetChildMemberWithName('receive').GetChildMemberWithName('object').GetValueAsUnsigned()
            if sf and 'mach_msg' in sym(target, sf):
                line += ' rcv-object=%s' % hex(rcv)
            pcb = th.GetChildMemberWithName('pcb')
            try:
                iss = pcb.Dereference().GetChildMemberWithName('iss')
                urip = iss.GetChildMemberWithName('eip').GetValueAsUnsigned()
                line += ' user-rip=%s' % hex(urip)
            except Exception:
                pass
            out.append(line)
            if ks and (st & 0x01):
                # The kernel is built without frame pointers: scan the
                # thread's kernel stack, from the saved stack pointer up,
                # for words that point into kernel code (return addresses,
                # with the odd stale value).
                iks = ks + KERNEL_STACK_SIZE - IKS_SIZE
                rip = u64(process, iks + 3 * 8)
                rsp = u64(process, iks + 1 * 8) or ks
                frames = [sym(target, rip)]
                a = max(rsp, ks)
                while a < iks and len(frames) < 16:
                    w = u64(process, a)
                    if w and TEXT_LO <= w < TEXT_HI:
                        name = sym(target, w)
                        if not name.startswith('0x') and name != frames[-1]:
                            frames.append(name)
                    a += 8
                out.append('      ' + ' < '.join(frames))
    result.AppendMessage('\n'.join(out))


def field_off(t, name):
    for i in range(t.GetNumberOfFields()):
        f = t.GetFieldAtIndex(i)
        if f.GetName() == name:
            return f.GetOffsetInBytes()
    raise KeyError(name)


def rdx_values(target, tree):
    """Yield the stored pointers of a struct rdxtree (kern/rdxtree.c)."""
    process = target.GetProcess()
    node_t = target.FindFirstType('rdxtree_node')
    ent_off = field_off(node_t, 'entries')
    radix = 64
    root = tree.GetChildMemberWithName('root').GetValueAsUnsigned()
    stack = [root]
    while stack:
        p = stack.pop()
        if not p:
            continue
        if p & 1:
            node = p & ~1
            for i in range(radix):
                c = u64(process, node + ent_off + 8 * i)
                if c:
                    stack.append(c)
        else:
            yield p


def mq_info(target, pset_addr):
    """Messages and waiting receivers of a port set (struct ipc_pset)."""
    pset_t = target.FindFirstType('ipc_pset')
    kmsg_t = target.FindFirstType('ipc_kmsg')
    ps = target.CreateValueFromAddress('ps', lldb.SBAddress(pset_addr, target), pset_t)
    mq = ps.GetChildMemberWithName('ips_target').GetChildMemberWithName('ipt_messages')
    base = mq.GetChildMemberWithName('imq_messages').GetChildMemberWithName('ikmq_base').GetValueAsUnsigned()
    ids = []
    k = base
    for _ in range(12):
        if not k:
            break
        km = target.CreateValueFromAddress('k', lldb.SBAddress(k, target), kmsg_t)
        ids.append(km.GetChildMemberWithName('ikm_header').GetChildMemberWithName('msgh_id').GetValueAsSigned())
        k = km.GetChildMemberWithName('ikm_next').GetValueAsUnsigned()
        if k == base:
            break
    waiter = mq.GetChildMemberWithName('imq_threads').GetChildMemberWithName('ithq_base').GetValueAsUnsigned()
    return 'msgs %s receiver-waiting %s' % (ids, 'yes' if waiter else 'no')


def machports(debugger, command, result, internal_dict):
    """machports NAME...: receive rights with queued messages."""
    target = debugger.GetSelectedTarget()
    process = target.GetProcess()
    want = command.split()
    task_t = target.FindFirstType('task')
    space_t = target.FindFirstType('ipc_space')
    entry_t = target.FindFirstType('ipc_entry')
    port_t = target.FindFirstType('ipc_port')
    kmsg_t = target.FindFirstType('ipc_kmsg')
    pset = target.FindGlobalVariables('default_pset', 1).GetValueAtIndex(0)
    head = pset.GetChildMemberWithName('tasks').GetLoadAddress()
    out = []
    for task in queue(target, head, task_t, 'pset_tasks'):
        err = lldb.SBError()
        name = process.ReadCStringFromMemory(task.GetChildMemberWithName('name').GetLoadAddress(), 64, err) or ''
        if want and not any(w in name for w in want):
            continue
        sp = task.GetChildMemberWithName('itk_space').GetValueAsUnsigned()
        if not sp:
            continue
        space = target.CreateValueFromAddress('s', lldb.SBAddress(sp, target), space_t)
        nrecv = 0
        lines = []
        for e in rdx_values(target, space.GetChildMemberWithName('is_map')):
            ent = target.CreateValueFromAddress('e', lldb.SBAddress(e, target), entry_t)
            bits = ent.GetChildMemberWithName('ie_bits').GetValueAsUnsigned()
            if bits & 0x80000:                # MACH_PORT_TYPE_PORT_SET
                obj = ent.GetChildMemberWithName('ie_object').GetValueAsUnsigned()
                lines.append('  pset name %d %s %s' % (
                    ent.GetChildMemberWithName('ie_name').GetValueAsUnsigned(), hex(obj), mq_info(target, obj)))
                continue
            if not (bits & 0x20000):          # MACH_PORT_TYPE_RECEIVE
                continue
            nrecv += 1
            obj = ent.GetChildMemberWithName('ie_object').GetValueAsUnsigned()
            port = target.CreateValueFromAddress('p', lldb.SBAddress(obj, target), port_t)
            cnt = port.GetChildMemberWithName('ip_msgcount').GetValueAsUnsigned()
            mq = port.GetChildMemberWithName('ip_target').GetChildMemberWithName('ipt_messages')
            base = mq.GetChildMemberWithName('imq_messages').GetChildMemberWithName('ikmq_base').GetValueAsUnsigned()
            ids = []
            k = base
            for _ in range(8):
                if not k:
                    break
                km = target.CreateValueFromAddress('k', lldb.SBAddress(k, target), kmsg_t)
                ids.append(km.GetChildMemberWithName('ikm_header').GetChildMemberWithName('msgh_id').GetValueAsSigned())
                k = km.GetChildMemberWithName('ikm_next').GetValueAsUnsigned()
                if k == base:
                    break
            if cnt or base:
                ps = port.GetChildMemberWithName('ip_pset').GetValueAsUnsigned()
                extra = ''
                if ps:
                    extra = ' pset %s %s' % (hex(ps), mq_info(target, ps))
                lines.append('  name %d port %s msgcount %d ids %s%s' % (
                    ent.GetChildMemberWithName('ie_name').GetValueAsUnsigned(), hex(obj), cnt, ids, extra))
        out.append('TASK %s: %d receive rights, %d with messages' % (name, nrecv, len(lines)))
        out.extend(lines)
    result.AppendMessage('\n'.join(out))


def machfind(debugger, command, result, internal_dict):
    """machfind PORTADDR...: which tasks hold a right to these ports."""
    target = debugger.GetSelectedTarget()
    process = target.GetProcess()
    want = set(int(x, 16) for x in command.split())
    task_t = target.FindFirstType('task')
    space_t = target.FindFirstType('ipc_space')
    entry_t = target.FindFirstType('ipc_entry')
    pset = target.FindGlobalVariables('default_pset', 1).GetValueAtIndex(0)
    head = pset.GetChildMemberWithName('tasks').GetLoadAddress()
    out = []
    for task in queue(target, head, task_t, 'pset_tasks'):
        err = lldb.SBError()
        name = process.ReadCStringFromMemory(task.GetChildMemberWithName('name').GetLoadAddress(), 64, err) or ''
        sp = task.GetChildMemberWithName('itk_space').GetValueAsUnsigned()
        if not sp:
            continue
        space = target.CreateValueFromAddress('s', lldb.SBAddress(sp, target), space_t)
        for e in rdx_values(target, space.GetChildMemberWithName('is_map')):
            ent = target.CreateValueFromAddress('e', lldb.SBAddress(e, target), entry_t)
            obj = ent.GetChildMemberWithName('ie_object').GetValueAsUnsigned()
            if obj in want:
                bits = ent.GetChildMemberWithName('ie_bits').GetValueAsUnsigned()
                out.append('%s holds %s as name %d bits %s' % (name, hex(obj),
                           ent.GetChildMemberWithName('ie_name').GetValueAsUnsigned(), hex(bits)))
    result.AppendMessage('\n'.join(out) or 'no task holds them')


def __lldb_init_module(debugger, internal_dict):
    debugger.HandleCommand('command script add -f machthreads.machthreads machthreads')
    debugger.HandleCommand('command script add -f machthreads.machports machports')
    debugger.HandleCommand('command script add -f machthreads.machfind machfind')
