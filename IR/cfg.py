"""Разбиение линейного IR на базовые блоки и построение CFG."""
from .ir import BasicBlock

TERMINATORS = {"jump", "branch", "return"}

def build_cfg(function):
    ins = function.instructions
    if not ins:
        return []
    leaders = {0}
    label_to_index = {}
    for i, x in enumerate(ins):
        if x.op == "label":
            label_to_index[x.label] = i
            leaders.add(i)
        if x.op in TERMINATORS and i + 1 < len(ins):
            leaders.add(i + 1)
    ordered = sorted(leaders)
    blocks = []
    for n, start in enumerate(ordered):
        end = ordered[n + 1] if n + 1 < len(ordered) else len(ins)
        chunk = ins[start:end]
        name = chunk[0].label if chunk and chunk[0].op == "label" else f"B{n}"
        blocks.append(BasicBlock(name, list(chunk)))
    label_map = {b.instructions[0].label: b.name for b in blocks
                 if b.instructions and b.instructions[0].op == "label"}
    for i, b in enumerate(blocks):
        last = b.instructions[-1] if b.instructions else None
        if last and last.op == "jump":
            target = label_map.get(last.args[0], last.args[0]); b.successors.add(target)
        elif last and last.op == "branch":
            for target in last.args[1:3]:
                b.successors.add(label_map.get(target, target))
        elif last and last.op == "return":
            pass
        elif i + 1 < len(blocks):
            b.successors.add(blocks[i + 1].name)
    by_name = {b.name: b for b in blocks}
    for b in blocks:
        for s in b.successors:
            if s in by_name: by_name[s].predecessors.add(b.name)
    return blocks

def cfg_to_dot(blocks):
    lines = ["digraph CFG {", "  node [shape=box,fontname=monospace];"]
    for b in blocks:
        body = "\\l".join(str(i).strip() for i in b.instructions) + "\\l"
        lines.append(f'  "{b.name}" [label="{b.name}:\\l{body}"];')
    for b in blocks:
        for s in sorted(b.successors):
            lines.append(f'  "{b.name}" -> "{s}";')
    lines.append("}")
    return "\n".join(lines)
