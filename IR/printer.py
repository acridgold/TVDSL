"""Текстовый/JSON вывод IR."""
import json

def format_ir(module):
    out=[]
    for fn in module.functions:
        out.append(f"function {fn.name}({', '.join(fn.params)}):")
        out.extend(str(i) for i in fn.instructions)
        out.append("")
    return "\n".join(out)

def json_ir(module, indent=2):
    return json.dumps(module.to_dict(), ensure_ascii=False, indent=indent)
