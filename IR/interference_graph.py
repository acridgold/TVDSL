"""Построение графа конфликтов временных по информации о живости."""
from .liveness import analyze_liveness

def build_interference_graph(function):
    blocks, _, live_out=analyze_liveness(function)
    graph={}
    for b in blocks:
        live=set(live_out[b.name])
        for ins in reversed(b.instructions):
            defs=ins.defs()
            for d in defs:
                if not d.startswith("%"):
                    continue
                graph.setdefault(d,set())
                for v in live:
                    if v.startswith("%") and v != d:
                        graph[d].add(v); graph.setdefault(v,set()).add(d)
            live.difference_update(defs)
            live.update(ins.uses())
            for v in live:
                if v.startswith("%"): graph.setdefault(v,set())
    return graph

def graph_to_dot(graph):
    lines=["graph Interference {"]
    for v, neighbors in sorted(graph.items()):
        lines.append(f'  "{v}";')
        for n in sorted(neighbors):
            if v<n: lines.append(f'  "{v}" -- "{n}";')
    lines.append("}")
    return "\n".join(lines)
