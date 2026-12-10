"""Верхний уровень: Funny-текст -> спецификации, вывод wp, список VC, проверки."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import proj_paths  # noqa: F401
from checker import check_text
from logic import IMP, fmt, simplify
from normalize import Norm, extract_variants, normalize
from wp import VC, WP, Step


@dataclass
class FunctionReport:
    norm: Norm
    steps: List[Step]
    vcs: List[VC]
    warnings: List[str]
    types: Dict[str, str]
    wp_body: object = None
    results: Dict[str, dict] = field(default_factory=dict)      # vc.id -> {"bounded":..., "smt":...}
    contract: Optional[dict] = None


class SourceError(Exception):
    pass


def analyze_source(source: str, only: Optional[str] = None):
    """Возвращает (список FunctionReport, словарь функций Norm)."""
    checked = check_text(source)
    if not checked.ok:
        raise SourceError("\n".join(checked.lines()))
    variants = extract_variants(source)
    norms = {f.name: normalize(f, variants) for f in checked.program.functions}
    reports = []
    for name, norm in norms.items():
        if only and name != only:
            continue
        w = WP(norm, norms)
        wp_body = w.wp(norm.body, norm.post)
        main = VC("main", f"{name}: P ⇒ wp(тело, Q)", norm.line, IMP(norm.pre, wp_body))
        side = sorted(w.vcs, key=lambda v: v.line)
        vcs = [main] + side
        for i, v in enumerate(vcs):
            v.id = f"VC{i}"
        reports.append(FunctionReport(norm, w.steps, vcs, w.warnings, w.types, wp_body))
    return reports, norms


# ---- текстовый вывод --------------------------------------------------------------------------

def render_spec(fr: FunctionReport) -> List[str]:
    n = fr.norm
    return [f"P (requires): {fmt(simplify(n.pre))}", f"Q (ensures):  {fmt(simplify(n.post))}"]


def render_trace(fr: FunctionReport, raw: bool = False, compact: bool = False) -> List[str]:
    out = []
    for st in fr.steps:
        pad = "    " * st.depth
        out.append(f"{pad}[{st.rule}] {st.stmt}   (стр. {st.line})" + (f"   // {st.note}" if st.note else ""))
        out.append(f"{pad}    Q  = {fmt(simplify(st.post, compact))}")
        out.append(f"{pad}    wp = {fmt(simplify(st.pre, compact))}")
        if raw:
            out.append(f"{pad}    wp(без упрощения) = {fmt(st.pre)}")
    return out


def status_text(res: dict) -> str:
    parts = []
    b = res.get("bounded")
    if b:
        parts.append(f"область: ок ({b['checked']} наборов)" if b["valid"]
                     else f"область: КОНТРПРИМЕР {b['cex']} ({b['why']})")
    s = res.get("smt")
    if s:
        parts.append(f"z3: {s['status']}" + (f" {s['detail']}" if s["status"] == "counterexample" else ""))
    return "; ".join(parts)


def render_vcs(fr: FunctionReport, compact: bool = False) -> List[str]:
    out = []
    for v in fr.vcs:
        out.append(f"{v.id} [{v.kind}] {v.title}")
        out.append(f"    {fmt(simplify(v.formula, compact))}")
        st = status_text(fr.results.get(v.id, {}))
        if st:
            out.append(f"    -> {st}")
    return out
