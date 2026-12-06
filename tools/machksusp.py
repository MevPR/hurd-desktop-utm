import lldb
def ksusp(debugger, command, result, d):
    t = debugger.GetSelectedTarget(); p = t.GetProcess(); err = lldb.SBError()
    cnt = t.FindGlobalVariables('ksusp_log_count', 1).GetValueAtIndex(0).GetValueAsUnsigned()
    log = t.FindGlobalVariables('ksusp_log', 1).GetValueAtIndex(0)
    print('ksusp_log_count', cnt)
    def sym(a):
        s = t.ResolveLoadAddress(a).GetSymbol()
        return '%s+0x%x' % (s.GetName(), a - s.GetStartAddress().GetLoadAddress(t)) if s.IsValid() else hex(a)
    def tname(task):
        if not task: return '-'
        tt = t.FindFirstType('task')
        v = t.CreateValueFromAddress('x', lldb.SBAddress(task, t), tt)
        return p.ReadCStringFromMemory(v.GetChildMemberWithName('name').GetLoadAddress(), 64, err) or '?'
    for i in range(min(cnt, 32)):
        e = log.GetChildAtIndex((cnt - 1 - i) % 32)
        g = lambda n: e.GetChildMemberWithName(n).GetValueAsUnsigned()
        how = {1: 'thread_hold', 2: 'thread_halt', 3: 'thread_suspend'}.get(g('how'), '?')
        print('%-14s thread %s caller %s by %s (thread %s)' % (how, hex(g('thread')), sym(g('caller')), tname(g('by_task')), hex(g('by_thread'))))
def __lldb_init_module(debugger, d):
    debugger.HandleCommand('command script add -f ksusp.ksusp ksusp')
