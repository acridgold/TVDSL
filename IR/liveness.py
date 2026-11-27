"""Анализ живости временных на уровне базовых блоков."""
from .cfg import build_cfg

def block_use_def(block):
    use, defs=set(),set()
    for ins in block.instructions:
        use |= ins.uses() - defs
        defs |= ins.defs()
    return use,defs

def analyze_liveness(function):
    blocks=build_cfg(function)
    use_def={b.name:block_use_def(b) for b in blocks}
    live_in={b.name:set() for b in blocks}
    live_out={b.name:set() for b in blocks}
    changed=True
    while changed:
        changed=False
        for b in reversed(blocks):
            out=set().union(*(live_in[s] for s in b.successors if s in live_in)) if b.successors else set()
            use,defs=use_def[b.name]
            inn=use | (out-defs)
            if out!=live_out[b.name] or inn!=live_in[b.name]:
                live_out[b.name],live_in[b.name]=out,inn
                changed=True
    return blocks,live_in,live_out

def instruction_liveness(function):
    blocks, _, _=analyze_liveness(function)
    result={}
    for b in blocks:
        live=set()
        # Точное live-out блока.
        _, _, outs=analyze_liveness(function)
        live=set(outs[b.name])
        for idx in range(len(b.instructions)-1,-1,-1):
            ins=b.instructions[idx]
            result[(b.name,idx)]=(set(live), set(ins.defs()), set(ins.uses()))
            live.difference_update(ins.defs())
            live.update(ins.uses())
    return result
