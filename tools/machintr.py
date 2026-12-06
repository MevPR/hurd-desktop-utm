import lldb
def intr(debugger, command, result, d):
    t = debugger.GetSelectedTarget(); p = t.GetProcess()
    irqtab = t.FindGlobalVariables('irqtab', 1).GetValueAtIndex(0)
    print('irqtab.tot_num_intr', irqtab.GetChildMemberWithName('tot_num_intr').GetValueAsSigned())
    q = t.FindGlobalVariables('main_intr_queue', 1).GetValueAtIndex(0)
    ut = t.FindFirstType('user_intr_t')
    head = q.GetLoadAddress(); err = lldb.SBError()
    e = p.ReadUnsignedFromMemory(head, 8, err); n = 0
    while e and e != head and n < 50:
        v = t.CreateValueFromAddress('u', lldb.SBAddress(e, t), ut)
        print('entry %s id %d interrupts %d n_unacked %d dst_port %s' % (hex(e),
              v.GetChildMemberWithName('id').GetValueAsSigned(),
              v.GetChildMemberWithName('interrupts').GetValueAsSigned(),
              v.GetChildMemberWithName('n_unacked').GetValueAsSigned(),
              hex(v.GetChildMemberWithName('dst_port').GetValueAsUnsigned())))
        e = p.ReadUnsignedFromMemory(e, 8, err); n += 1
    irq = irqtab.GetChildMemberWithName('irq')
    print('irq map', [irq.GetChildAtIndex(i).GetValueAsUnsigned() for i in range(min(24, irq.GetNumChildren()))])
def __lldb_init_module(debugger, d):
    debugger.HandleCommand('command script add -f machintr.intr machintr')
