"""Unified I/O for Truth Table (.tt), BoolNet (.bnet), GINsim (.ginml/.zginml), and JSON (.json)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import re
from typing import Sequence
import xml.etree.ElementTree as ET
import zipfile

from .analyze import analyze_interactions
from .logic import format_bnet, parse_bnet_text, synthesize_boolean_expressions
from .models import MultilevelNetwork, State, VariableGroup, format_state


# ---------------------------------------------------------------------------
# Truth Table (.tt) parser and formatter
# ---------------------------------------------------------------------------


def _parse_state_token(token: str, n_vars: int) -> State:
    if n_vars == 1 and token.isdigit():
        return (int(token),)
    if "," in token:
        parts = token.split(",")
        if len(parts) != n_vars:
            raise ValueError(f"Expected {n_vars} comma-separated levels in '{token}'.")
        return tuple(int(p) for p in parts)
    if ":" in token:
        parts = token.split(":")
        if len(parts) != n_vars:
            raise ValueError(f"Expected {n_vars} colon-separated levels in '{token}'.")
        return tuple(int(p) for p in parts)
    if len(token) != n_vars or not token.isdigit():
        raise ValueError(
            f"Cannot parse state token '{token}' for {n_vars} variables "
            "(use compact digits '02' for levels <=9 or comma-separated '0,10' for levels >=10)."
        )
    return tuple(int(ch) for ch in token)


def parse_tt_text(text: str, *, name: str = "") -> MultilevelNetwork:
    """Parse GINsim / extended Truth Table (.tt) text into a MultilevelNetwork."""
    lines = []
    for raw in text.splitlines():
        stripped = raw.split("#", 1)[0].strip()
        if stripped:
            lines.append(stripped)
    if len(lines) < 2:
        raise ValueError("Truth table (.tt) must contain a variable header line and state rows.")

    variables = tuple(lines[0].split())
    n_vars = len(variables)
    table: dict[State, State] = {}
    max_vals = [0] * n_vars

    for row_idx, line in enumerate(lines[1:], start=2):
        cols = line.split()
        if len(cols) == 2:
            src = _parse_state_token(cols[0], n_vars)
            dst = _parse_state_token(cols[1], n_vars)
        elif len(cols) == 2 * n_vars:
            src = tuple(int(c) for c in cols[:n_vars])
            dst = tuple(int(c) for c in cols[n_vars:])
        else:
            raise ValueError(
                f"Invalid .tt row at line {row_idx}: {line!r} "
                f"(expected 2 state tokens or {2 * n_vars} integer columns)."
            )
        if src in table and table[src] != dst:
            raise ValueError(
                f"Conflicting target states for source {src} in .tt: {table[src]} vs {dst}."
            )
        table[src] = dst
        for i in range(n_vars):
            if src[i] > max_vals[i]:
                max_vals[i] = src[i]
            if dst[i] > max_vals[i]:
                max_vals[i] = dst[i]

    max_tuple = tuple(max(1, m) for m in max_vals)
    return MultilevelNetwork(
        variables=variables,
        max_values=max_tuple,
        table=table,
        name=name,
    )


def format_tt(net: MultilevelNetwork) -> str:
    """Format a MultilevelNetwork in GINsim-compatible Truth Table (.tt) format."""
    header = "\t".join(net.variables)
    rows = [header]
    for s in net.states():
        t = net.table[s]
        rows.append(f"{format_state(s, net.max_values)}\t{format_state(t, net.max_values)}")
    return "\n".join(rows) + "\n"


# ---------------------------------------------------------------------------
# GINsim (.ginml / .zginml) parser and exporter
# ---------------------------------------------------------------------------

_GIN_EXP_TOKEN_RE = re.compile(
    r"\s*(?:([!&|()])|([A-Za-z0-9_]+(?::\d+)?))\s*"
)


class _GinExpParser:
    def __init__(self, tokens: list[str], known_vars: set[str]) -> None:
        self.tokens = tokens
        self.known_vars = known_vars
        self.pos = 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self, expected: str | None = None) -> str:
        tok = self.peek()
        if tok is None:
            raise ValueError("Unexpected end of GINML expression.")
        if expected is not None and tok != expected:
            raise ValueError(f"Expected '{expected}', got '{tok}' in GINML expression.")
        self.pos += 1
        return tok

    def parse_or(self, env: dict[str, int]) -> bool:
        val = self.parse_and(env)
        while self.peek() == "|":
            self.consume("|")
            rhs = self.parse_and(env)
            val = val or rhs
        return val

    def parse_and(self, env: dict[str, int]) -> bool:
        val = self.parse_not(env)
        while self.peek() == "&":
            self.consume("&")
            rhs = self.parse_not(env)
            val = val and rhs
        return val

    def parse_not(self, env: dict[str, int]) -> bool:
        if self.peek() == "!":
            self.consume("!")
            return not self.parse_not(env)
        return self.parse_atom(env)

    def parse_atom(self, env: dict[str, int]) -> bool:
        if self.peek() == "(":
            self.consume("(")
            val = self.parse_or(env)
            self.consume(")")
            return val
        tok = self.consume()
        if ":" in tok:
            var, lvl_str = tok.split(":", 1)
            if var not in env:
                raise ValueError(f"Unknown variable '{var}' in GINML token '{tok}'.")
            return env[var] == int(lvl_str)
        if tok in self.known_vars:
            return env[tok] >= 1
        if tok == "0":
            return False
        if tok == "1":
            return True
        raise ValueError(f"Unknown identifier '{tok}' in GINML expression.")


def _eval_ginml_exp(expr: str, env: dict[str, int], known_vars: set[str]) -> bool:
    pos = 0
    tokens: list[str] = []
    while pos < len(expr):
        m = _GIN_EXP_TOKEN_RE.match(expr, pos)
        if not m:
            raise ValueError(f"Invalid GINML expression syntax near: {expr[pos:pos+20]!r}")
        op, ident = m.group(1), m.group(2)
        tokens.append(op if op is not None else ident)
        pos = m.end()
    parser = _GinExpParser(tokens, known_vars)
    res = parser.parse_or(env)
    if parser.peek() is not None:
        raise ValueError(f"Trailing token '{parser.peek()}' in GINML expression.")
    return res


def parse_ginml_text(xml_text: str, *, name: str = "") -> MultilevelNetwork:
    """Parse GINsim 2.1 / 2.2 XML (.ginml) supporting both <parameter> and <value><exp>."""
    root = ET.fromstring(xml_text)
    graph = root.find("graph")
    if graph is None:
        raise ValueError("GINML document has no <graph> element.")

    graph_id = name or graph.attrib.get("id", "ginml_model")
    node_elems = {n.attrib["id"]: n for n in graph.findall("node")}
    if not node_elems:
        raise ValueError("GINML <graph> contains no <node> elements.")

    if "nodeorder" in graph.attrib and graph.attrib["nodeorder"].strip():
        variables = tuple(graph.attrib["nodeorder"].split())
    else:
        variables = tuple(node_elems.keys())

    max_values = tuple(int(node_elems[v].attrib.get("maxvalue", "1")) for v in variables)
    known_vars = set(variables)

    # Parse interaction thresholds per target node:
    # maps target_var -> list of (interaction_id, from_var, low_inclusive, high_inclusive_or_None)
    incoming_interactions: dict[str, list[tuple[str, str, int, int | None]]] = {
        v: [] for v in variables
    }
    for edge in graph.findall("edge"):
        eid = edge.attrib["id"]
        src = edge.attrib["from"]
        dst = edge.attrib["to"]
        if "effects" in edge.attrib and edge.attrib["effects"].strip():
            # e.g. effects="1:positive 3:positive"
            thresholds = sorted(
                int(part.split(":", 1)[0]) for part in edge.attrib["effects"].split()
            )
            for idx, low in enumerate(thresholds):
                high = (thresholds[idx + 1] - 1) if (idx + 1 < len(thresholds)) else None
                if len(thresholds) == 1:
                    # Register both bare eid and eid:low? Wait: in GINML, single-effect edges may be referenced by eid:low or eid
                    incoming_interactions[dst].append((f"{eid}:{low}", src, low, high))
                    incoming_interactions[dst].append((eid, src, low, high))
                else:
                    incoming_interactions[dst].append((f"{eid}:{low}", src, low, high))
        else:
            low = int(edge.attrib.get("minvalue", "1"))
            high = int(edge.attrib["maxvalue"]) if "maxvalue" in edge.attrib else None
            incoming_interactions[dst].append((eid, src, low, high))

    # Pre-extract per-node rules
    node_specs = {}
    referenced_ids: set[str] = set()
    for var in variables:
        ne = node_elems[var]
        base_val = int(ne.attrib.get("basevalue", "0"))
        val_exps: list[tuple[int, list[str]]] = []
        for vtag in ne.findall("value"):
            v_int = int(vtag.attrib["val"])
            exps = [
                etag.attrib["str"].strip()
                for etag in vtag.findall("exp")
                if etag.attrib.get("str", "").strip()
            ]
            if exps:
                val_exps.append((v_int, exps))
        params: dict[frozenset[str], int] = {}
        for ptag in ne.findall("parameter"):
            active_ids = frozenset(ptag.attrib.get("idActiveInteractions", "").split())
            referenced_ids.update(active_ids)
            params[active_ids] = int(ptag.attrib["val"])
        node_specs[var] = (base_val, val_exps, params)

    # Filter incoming_interactions to only IDs that can match parameter sets cleanly
    # (for single-effect `effects="1:positive"`, avoid double-counting `eid` and `eid:1`)
    cleaned_incoming: dict[str, list[tuple[str, str, int, int | None]]] = {}
    for var, items in incoming_interactions.items():
        by_range: dict[tuple[str, int, int | None], list[str]] = {}
        for iid, src, low, high in items:
            by_range.setdefault((src, low, high), []).append(iid)
        chosen: list[tuple[str, str, int, int | None]] = []
        for (src, low, high), iids in by_range.items():
            if len(iids) == 1:
                chosen.append((iids[0], src, low, high))
            else:
                pick = next((cand for cand in iids if cand in referenced_ids), iids[0])
                chosen.append((pick, src, low, high))
        cleaned_incoming[var] = chosen

    def eval_state(state: Sequence[int]) -> State:
        env = dict(zip(variables, state))
        out: list[int] = []
        for var in variables:
            base_val, val_exps, params = node_specs[var]
            if val_exps:
                assigned = base_val
                for v_int, exps in val_exps:
                    if any(_eval_ginml_exp(e, env, known_vars) for e in exps):
                        assigned = v_int
                        break
                out.append(assigned)
            else:
                active = frozenset(
                    iid
                    for (iid, src, low, high) in cleaned_incoming[var]
                    if env[src] >= low and (high is None or env[src] <= high)
                )
                out.append(params.get(active, base_val))
        return tuple(out)

    return MultilevelNetwork.from_callable(
        variables=variables,
        max_values=max_values,
        func=eval_state,
        name=graph_id,
    )


def format_ginml(net: MultilevelNetwork) -> str:
    """Export a MultilevelNetwork to GINsim 2.2 XML (.ginml) using <value><exp> rules."""
    import math

    graph_id = re.sub(r"[^A-Za-z0-9_]", "_", net.name or "multi2boolean_model")
    nodeorder = " ".join(net.variables)
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE gxl SYSTEM "http://ginsim.org/GINML_2_2.dtd">',
        '<gxl xmlns:xlink="http://www.w3.org/1999/xlink">',
        f'  <graph class="regulatory" id="{graph_id}" nodeorder="{nodeorder}">',
        '    <nodestyle background="#ffffff" foreground="#1e293b" text="#0f172a" shape="RECTANGLE" width="55" height="28"/>',
        '    <edgestyle color="#334155" pattern="SIMPLE" line_width="2" properties="positive:#15803d negative:#b91c1c dual:#1d4ed8"/>',
    ]

    bool_exprs = synthesize_boolean_expressions(net) if net.is_boolean else None
    radius = max(90, 38 * net.n_vars)
    cx, cy = radius + 60, radius + 60

    for idx, (var, mv) in enumerate(zip(net.variables, net.max_values)):
        angle = 2.0 * math.pi * idx / max(1, net.n_vars) - math.pi / 2.0
        px = int(round(cx + radius * math.cos(angle)))
        py = int(round(cy + radius * math.sin(angle)))
        lines.append(f'    <node id="{var}" maxvalue="{mv}">')
        if bool_exprs is not None:
            expr = bool_exprs[var]["bnet"]
            if expr == "1":
                # Tautology: var | !var in GINML expression syntax
                gin_expr = f"{var} | !{var}"
                esc = gin_expr.replace("&", "&amp;")
                lines.append('      <value val="1">')
                lines.append(f'        <exp str="{esc}"/>')
                lines.append("      </value>")
            elif expr != "0":
                esc = expr.replace("&", "&amp;")
                lines.append('      <value val="1">')
                lines.append(f'        <exp str="{esc}"/>')
                lines.append("      </value>")
        else:
            for target_val in range(mv, 0, -1):
                clauses: list[str] = []
                for s, t in net.table.items():
                    if t[idx] == target_val:
                        lits = []
                        for v_name, sv, v_max in zip(net.variables, s, net.max_values):
                            if sv == 0:
                                lits.append(f"!{v_name}")
                            elif v_max == 1:
                                lits.append(v_name)
                            else:
                                lits.append(f"{v_name}:{sv}")
                        clauses.append(" & ".join(lits))
                if clauses:
                    lines.append(f'      <value val="{target_val}">')
                    for cl in clauses:
                        lines.append(f'        <exp str="{cl.replace("&", "&amp;")}"/>')
                    lines.append("      </value>")
        lines.append(f'      <nodevisualsetting x="{px}" y="{py}" style=""/>')
        lines.append("    </node>")

    ig = analyze_interactions(net)
    pair_signs: dict[tuple[int, int], set[int]] = {}
    for e in ig.global_edges:
        pair_signs.setdefault((e.source, e.target), set()).add(e.sign)

    for (src_i, dst_i), signs in sorted(pair_signs.items()):
        src_v = net.variables[src_i]
        dst_v = net.variables[dst_i]
        if signs == {1}:
            sgn_str = "positive"
        elif signs == {-1}:
            sgn_str = "negative"
        else:
            sgn_str = "dual"
        lines.append(
            f'    <edge id="{src_v}:{dst_v}" from="{src_v}" to="{dst_v}" minvalue="1" sign="{sgn_str}">'
        )
        lines.append('      <edgevisualsetting style=""/>')
        lines.append("    </edge>")

    lines.append("  </graph>")
    lines.append("</gxl>\n")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# JSON (.json) serialization
# ---------------------------------------------------------------------------


def to_json_dict(net: MultilevelNetwork) -> dict:
    data: dict = {
        "name": net.name,
        "description": net.description,
        "reference": net.reference,
        "variables": list(net.variables),
        "max_values": list(net.max_values),
        "conversion_method": net.conversion_method,
        "table": {
            format_state(s, net.max_values): list(net.table[s]) for s in net.states()
        },
    }
    if net.groups:
        data["groups"] = [
            {
                "parent_index": g.parent_index,
                "parent_name": g.parent_name,
                "max_value": g.max_value,
                "boolean_names": list(g.boolean_names),
                "boolean_indices": list(g.boolean_indices),
            }
            for g in net.groups
        ]
    if net.admissible_states:
        data["admissible_states"] = [
            format_state(s, net.max_values) for s in sorted(net.admissible_states)
        ]
    return data


def from_json_dict(data: dict) -> MultilevelNetwork:
    variables = tuple(data["variables"])
    max_values = tuple(int(m) for m in data["max_values"])
    n_vars = len(variables)
    table: dict[State, State] = {}
    for k, v in data["table"].items():
        s = _parse_state_token(str(k), n_vars)
        table[s] = tuple(int(x) for x in v)

    groups = None
    if data.get("groups"):
        groups = tuple(
            VariableGroup(
                parent_index=int(g["parent_index"]),
                parent_name=str(g["parent_name"]),
                max_value=int(g["max_value"]),
                boolean_names=tuple(g["boolean_names"]),
                boolean_indices=tuple(int(i) for i in g["boolean_indices"]),
            )
            for g in data["groups"]
        )
    admissible = None
    if data.get("admissible_states"):
        admissible = frozenset(
            _parse_state_token(str(s), n_vars) for s in data["admissible_states"]
        )

    return MultilevelNetwork(
        variables=variables,
        max_values=max_values,
        table=table,
        name=str(data.get("name", "")),
        description=str(data.get("description", "")),
        reference=str(data.get("reference", "")),
        groups=groups,
        admissible_states=admissible,
        conversion_method=data.get("conversion_method"),
    )


# ---------------------------------------------------------------------------
# Unified file loader & saver
# ---------------------------------------------------------------------------


def load_network(path: str | Path, *, fmt: str | None = None) -> MultilevelNetwork:
    """Load a network from .tt, .bnet, .ginml, .zginml, or .json."""
    p = Path(path)
    ext = (fmt or p.suffix.lstrip(".")).lower()
    stem = p.stem

    if ext == "zginml":
        with zipfile.ZipFile(p, "r") as zf:
            ginml_entries = [n for n in zf.namelist() if n.endswith(".ginml")]
            if not ginml_entries:
                raise ValueError(f"Archive {p} contains no .ginml entry.")
            xml_text = zf.read(ginml_entries[0]).decode("utf-8")
        return parse_ginml_text(xml_text, name=stem)

    text = p.read_text(encoding="utf-8")
    if ext == "ginml" or text.lstrip().startswith("<?xml") or "<gxl" in text[:300]:
        return parse_ginml_text(text, name=stem)
    if ext == "json" or text.lstrip().startswith("{"):
        return from_json_dict(json.loads(text))
    if ext == "bnet" or "," in text.splitlines()[0]:
        return parse_bnet_text(text, name=stem)
    return parse_tt_text(text, name=stem)


def save_network(
    net: MultilevelNetwork,
    path: str | Path,
    *,
    fmt: str | None = None,
    admissible_only_care: bool = False,
) -> None:
    """Save a MultilevelNetwork to .tt, .bnet, .ginml, .zginml, or .json."""
    p = Path(path)
    ext = (fmt or p.suffix.lstrip(".")).lower()

    if ext == "tt":
        p.write_text(format_tt(net), encoding="utf-8")
    elif ext == "bnet":
        p.write_text(format_bnet(net, admissible_only_care=admissible_only_care), encoding="utf-8")
    elif ext == "ginml":
        p.write_text(format_ginml(net), encoding="utf-8")
    elif ext == "zginml":
        xml_bytes = format_ginml(net).encode("utf-8")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("GINsim-data/regulatoryGraph.ginml", xml_bytes)
        p.write_bytes(buf.getvalue())
    elif ext == "json":
        p.write_text(
            json.dumps(to_json_dict(net), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    else:
        raise ValueError(f"Unsupported output format '{ext}'. Expected tt, bnet, ginml, zginml, or json.")
