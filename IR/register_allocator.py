"""Жадная раскраска графа конфликтов."""
from .interference_graph import build_interference_graph

def greedy_color(graph):
    colors={}
    order=sorted(graph, key=lambda v:(-len(graph[v]),v))
    for node in order:
        unavailable={colors[n] for n in graph[node] if n in colors}
        color=0
        while color in unavailable: color+=1
        colors[node]=color
    return colors

def allocate_registers(function):
    graph=build_interference_graph(function)
    colors=greedy_color(graph)
    return {"graph":graph,"colors":colors,
            "color_count":len(set(colors.values()))}
