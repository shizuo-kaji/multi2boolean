"""Command-line interface for multi2boolean."""

from __future__ import annotations

import argparse
from functools import partial
import http.server
import json
from pathlib import Path
import sys
from typing import Sequence
import webbrowser

from . import __version__
from .analyze import analyze_dynamics, analyze_interactions, verify_conversion
from .convert import asymptoticize, convert_to_boolean, normalize_method, stepwise
from .io import (
    format_bnet,
    format_ginml,
    format_tt,
    load_network,
    save_network,
    to_json_dict,
)
from .models import MultilevelNetwork, format_state
from .presets import PRESET_MAP, list_presets, load_preset


def _resolve_input(target: str) -> MultilevelNetwork:
    if target in PRESET_MAP:
        return load_preset(target)
    p = Path(target)
    if p.exists():
        return load_network(p)
    raise FileNotFoundError(
        f"Input '{target}' is neither an existing file nor a built-in preset name "
        f"({', '.join(PRESET_MAP.keys())})."
    )


def _cmd_presets(_args: argparse.Namespace) -> int:
    for spec in list_presets():
        net = load_preset(spec.key)
        dims = " x ".join(f"{{0..{m}}}" for m in net.max_values)
        print(f"{spec.key:28s}  [{spec.category}]")
        print(f"  Variables : {', '.join(net.variables)}  ({dims}, {net.n_states} states)")
        print(f"  Title     : {spec.title_en} / {spec.title_ja}")
        print(f"  Reference : {spec.reference}")
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    net = _resolve_input(args.input)
    if args.canonical == "asymptotic":
        out_net = asymptoticize(net)
    elif args.canonical == "stepwise":
        out_net = stepwise(net)
    else:
        out_net = convert_to_boolean(net, method=args.method, separator=args.separator)

    if args.output:
        save_network(
            out_net,
            args.output,
            fmt=args.format,
            admissible_only_care=args.admissible_care,
        )
    else:
        fmt = (args.format or "tt").lower()
        if fmt == "tt":
            sys.stdout.write(format_tt(out_net))
        elif fmt == "bnet":
            sys.stdout.write(format_bnet(out_net, admissible_only_care=args.admissible_care))
        elif fmt == "ginml":
            sys.stdout.write(format_ginml(out_net))
        elif fmt == "json":
            sys.stdout.write(json.dumps(to_json_dict(out_net), indent=2, ensure_ascii=False) + "\n")
        else:
            raise ValueError(f"Unsupported stdout format '{fmt}'.")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    net = _resolve_input(args.input)
    if args.canonical == "asymptotic":
        net = asymptoticize(net)
    elif args.canonical == "stepwise":
        net = stepwise(net)

    dyn = analyze_dynamics(net, mode=args.mode)
    ig = analyze_interactions(net)

    summary = {
        "name": net.name,
        "variables": list(net.variables),
        "max_values": list(net.max_values),
        "n_states": net.n_states,
        "is_boolean": net.is_boolean,
        "is_asymptotic": net.is_asymptotic(),
        "is_stepwise": net.is_stepwise(),
        "dynamics": {
            "mode": dyn.mode,
            "n_edges": dyn.n_edges,
            "n_attractors": len(dyn.attractors),
            "n_stable_states": len(dyn.stable_states),
            "n_cyclic_attractors": len(dyn.cyclic_attractors),
            "watershed_states": dyn.watershed_count,
            "attractors": [
                {
                    "kind": a.kind,
                    "size": len(a.states),
                    "states": [format_state(s, net.max_values) for s in a.states[:16]],
                    "strict_basin_size": a.strict_basin_size,
                    "weak_basin_size": a.weak_basin_size,
                }
                for a in dyn.attractors
            ],
        },
        "interactions": {
            "n_global_edges": len(ig.global_edges),
            "global_edges": [
                f"{net.variables[e.source]} --({e.sign_str})--> {net.variables[e.target]}"
                for e in ig.global_edges
            ],
            "n_global_positive_circuits": len(ig.global_positive_circuits),
            "n_global_negative_circuits": len(ig.global_negative_circuits),
            "n_type1_positive_circuits": len(ig.type1_positive_circuits),
            "n_type1_negative_circuits": len(ig.type1_negative_circuits),
            "states_with_type1_positive": len(ig.states_with_type1_positive),
            "states_with_type1_negative": len(ig.states_with_type1_negative),
            "refutes_local_negative_conjecture": (
                len(dyn.stable_states) == 0 and len(ig.type1_negative_circuits) == 0
            )
            or (len(dyn.cyclic_attractors) > 0 and len(ig.type1_negative_circuits) == 0),
        },
    }

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    print(f"Network      : {net.name or '(unnamed)'}")
    print(f"Variables    : {', '.join(f'{v} in {{0..{m}}}' for v, m in zip(net.variables, net.max_values))}")
    print(
        f"Properties   : {net.n_states} states | boolean={net.is_boolean} | "
        f"asymptotic={net.is_asymptotic()} | stepwise={net.is_stepwise()}"
    )
    print(
        f"STG ({dyn.mode}) : {dyn.n_edges} edges | {len(dyn.stable_states)} stable | "
        f"{len(dyn.cyclic_attractors)} cyclic | {dyn.watershed_count} multi-basin watershed states"
    )
    for a in dyn.attractors:
        sample = ", ".join(format_state(s, net.max_values) for s in a.states[:8])
        if len(a.states) > 8:
            sample += f", ... ({len(a.states)} states)"
        print(
            f"  - [{a.kind.upper():6s}] {{{sample}}} "
            f"(strict basin={a.strict_basin_size}, weak basin={a.weak_basin_size})"
        )
    print(
        f"Interactions : {len(ig.global_edges)} global signed edges | "
        f"global circuits (+:{len(ig.global_positive_circuits)}, -:{len(ig.global_negative_circuits)}) | "
        f"Type-1 functional (+:{len(ig.type1_positive_circuits)}, -:{len(ig.type1_negative_circuits)})"
    )
    print(
        f"Type-1 states: {len(ig.states_with_type1_positive)}/{net.n_states} with local (+) circuit, "
        f"{len(ig.states_with_type1_negative)}/{net.n_states} with local (-) circuit"
    )
    if summary["interactions"]["refutes_local_negative_conjecture"]:
        print(
            "Diagnostic   : Counter-example to Thomas' local negative circuit conjecture "
            "(sustained asynchronous oscillation with zero Type-1 local negative circuits)."
        )
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    net = _resolve_input(args.input)
    if net.is_boolean:
        print(f"Note: '{net.name}' is already Boolean ({net.n_states} states).")
    f_bar = asymptoticize(net)
    dyn_m = analyze_dynamics(f_bar)
    ig_m = analyze_interactions(f_bar)

    methods = ("faure-kaji", "tonello", "van-ham", "straight")
    rows = []
    for m in methods:
        bnet = convert_to_boolean(net, method=m)
        dyn_b = analyze_dynamics(bnet)
        ig_b = analyze_interactions(bnet)
        ver = verify_conversion(net, bnet)
        rows.append((m, bnet, dyn_b, ig_b, ver))

    if args.json:
        payload = {
            "multilevel": {
                "name": net.name,
                "n_states": net.n_states,
                "n_edges": dyn_m.n_edges,
                "stable": len(dyn_m.stable_states),
                "cyclic": len(dyn_m.cyclic_attractors),
                "type1_neg_states": len(ig_m.states_with_type1_negative),
            },
            "methods": {
                m: {
                    "n_states": b.n_states,
                    "n_edges": db.n_edges,
                    "stable": len(db.stable_states),
                    "cyclic": len(db.cyclic_attractors),
                    "s_symmetric": v.s_symmetric,
                    "full_stg_homomorphism": v.full_stg_projection_homomorphism,
                    "attractor_surjection": v.attractor_surjection_holds,
                    "no_spurious_local_edges": v.local_regulation_no_spurious,
                    "spurious_local_edge_states": v.spurious_local_edge_states,
                    "type1_neg_states": v.boolean_type1_neg_states,
                }
                for m, b, db, _ib, v in rows
            },
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(
        f"Multilevel (asymptotic f_bar): {net.n_states} states, {dyn_m.n_edges} STG edges, "
        f"stable={len(dyn_m.stable_states)}, cyclic={len(dyn_m.cyclic_attractors)}, "
        f"Type-1(-) states={len(ig_m.states_with_type1_negative)}"
    )
    print("-" * 98)
    print(
        f"{'Method':12s} | {'States':>6s} | {'Edges':>5s} | {'Stab/Cyc':>8s} | "
        f"{'S-Sym':>5s} | {'STG Hom':>7s} | {'AttrOK':>6s} | {'LocalRegOK':>10s} | {'Type1(-) st':>11s}"
    )
    print("-" * 98)
    for m, bnet, dyn_b, _ig_b, ver in rows:
        sc = f"{len(dyn_b.stable_states)}/{len(dyn_b.cyclic_attractors)}"
        loc_ok = "YES" if ver.local_regulation_no_spurious else f"NO ({ver.spurious_local_edge_states})"
        print(
            f"{m:12s} | {bnet.n_states:6d} | {dyn_b.n_edges:5d} | {sc:>8s} | "
            f"{('YES' if ver.s_symmetric else 'no'):>5s} | "
            f"{('YES' if ver.full_stg_projection_homomorphism else 'no'):>7s} | "
            f"{('YES' if ver.attractor_surjection_holds else 'NO'):>6s} | "
            f"{loc_ok:>10s} | {ver.boolean_type1_neg_states:5d}/{bnet.n_states:<5d}"
        )
    return 0


def _find_docs_dir(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit).resolve()
        if not p.is_dir():
            raise FileNotFoundError(f"Docs directory not found: {p}")
        return p
    # Check relative to package repo root or cwd
    candidates = [
        Path.cwd() / "docs",
        Path(__file__).resolve().parents[2] / "docs",
    ]
    for c in candidates:
        if (c / "index.html").exists():
            return c
    raise FileNotFoundError("Could not locate docs/index.html. Pass --dir explicitly.")


def _cmd_serve(args: argparse.Namespace) -> int:
    docs_dir = _find_docs_dir(args.dir)
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(docs_dir))
    url = f"http://{args.host}:{args.port}/"
    with http.server.ThreadingHTTPServer((args.host, args.port), handler) as httpd:
        print(f"Serving multi2boolean interactive web demo from {docs_dir}")
        print(f"Open {url} in your browser (Ctrl+C to stop).")
        if args.open:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped server.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="multi2boolean",
        description=(
            "Convert multilevel regulatory networks to Boolean dynamics and analyze "
            "state transition graphs, attractors, and Type-1 functional circuits."
        ),
    )
    parser.add_argument("--version", action="version", version=f"multi2boolean {__version__}")

    # Legacy single-command compatibility: `multi2boolean [-t | -s | -v] input.tt`
    sub = parser.add_subparsers(dest="command")

    p_presets = sub.add_parser("presets", help="List built-in biological and theoretical presets.")
    p_presets.set_defaults(func=_cmd_presets)

    p_conv = sub.add_parser("convert", help="Convert a multilevel network to Boolean or canonical form.")
    p_conv.add_argument("input", help="Path to .tt/.bnet/.ginml/.zginml/.json file or preset key.")
    p_conv.add_argument(
        "-m",
        "--method",
        default="faure-kaji",
        help="Conversion method: faure-kaji (default), tonello, van-ham, straight.",
    )
    p_conv.add_argument(
        "--canonical",
        choices=("asymptotic", "stepwise"),
        help="Output canonical multilevel evolution function (f_bar or f_hat) instead of binarizing.",
    )
    p_conv.add_argument("-o", "--output", help="Output file path (default: stdout).")
    p_conv.add_argument(
        "-f",
        "--format",
        choices=("tt", "bnet", "ginml", "zginml", "json"),
        help="Output format (inferred from --output extension, or 'tt' for stdout).",
    )
    p_conv.add_argument(
        "--separator",
        default="",
        help="Separator between variable name and Boolean index (default '' -> x1, x2).",
    )
    p_conv.add_argument(
        "--admissible-care",
        action="store_true",
        help="When exporting .bnet, treat non-admissible Van Ham states as don't-cares.",
    )
    p_conv.set_defaults(func=_cmd_convert)

    p_ana = sub.add_parser("analyze", help="Analyze STG attractors, basins, and Type-1 circuits.")
    p_ana.add_argument("input", help="Path to network file or preset key.")
    p_ana.add_argument(
        "--mode",
        choices=("asynchronous", "synchronous"),
        default="asynchronous",
        help="State transition update scheme (default: asynchronous).",
    )
    p_ana.add_argument(
        "--canonical",
        choices=("asymptotic", "stepwise"),
        help="Canonicalize multilevel function before interaction analysis.",
    )
    p_ana.add_argument("--json", action="store_true", help="Emit machine-readable JSON summary.")
    p_ana.set_defaults(func=_cmd_analyze)

    p_cmp = sub.add_parser(
        "compare",
        help="Compare all four Boolean conversion methods (Fauré–Kaji, Tonello, Van Ham, Straight).",
    )
    p_cmp.add_argument("input", help="Path to multilevel network file or preset key.")
    p_cmp.add_argument("--json", action="store_true", help="Emit machine-readable JSON comparison.")
    p_cmp.set_defaults(func=_cmd_compare)

    p_srv = sub.add_parser("serve", help="Serve the local interactive web demo (docs/).")
    p_srv.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1).")
    p_srv.add_argument("--port", type=int, default=8765, help="Port number (default: 8765).")
    p_srv.add_argument("--dir", help="Explicit path to docs/ directory.")
    p_srv.add_argument("--open", action="store_true", help="Open browser automatically.")
    p_srv.set_defaults(func=_cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)

    # Seamless backward compatibility with 2017 Perl CLI: `multi2boolean [-t|-s|-v] file.tt`
    known_subcommands = {"presets", "convert", "analyze", "compare", "serve", "-h", "--help", "--version"}
    if raw_args and raw_args[0] not in known_subcommands:
        legacy_method = "faure-kaji"
        filtered: list[str] = []
        for a in raw_args:
            if a == "-t":
                legacy_method = "tonello"
            elif a == "-s":
                legacy_method = "straight"
            elif a == "-v":
                legacy_method = "van-ham"
            else:
                filtered.append(a)
        raw_args = ["convert", "-m", legacy_method] + filtered

    parser = build_parser()
    args = parser.parse_args(raw_args)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    normalize_check = getattr(args, "method", None)
    if normalize_check is not None:
        args.method = normalize_method(normalize_check)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
