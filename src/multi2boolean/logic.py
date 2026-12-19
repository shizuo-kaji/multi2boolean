"""Exact Boolean formula synthesis (Quine-McCluskey + minimal DNF cover) and .bnet parser."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Sequence

from .models import MultilevelNetwork, State


@dataclass(frozen=True)
class Implicant:
    """Conjunction term represented by bitmasks (mask: active bit=1, don't-care=0; value: literal bit)."""

    value: int
    mask: int
    n_vars: int

    def covers(self, minterm: int) -> bool:
        return (minterm & self.mask) == (self.value & self.mask)

    @property
    def literal_count(self) -> int:
        return self.mask.bit_count()

    def can_combine(self, other: "Implicant") -> bool:
        if self.mask != other.mask:
            return False
        diff = (self.value ^ other.value) & self.mask
        return diff != 0 and (diff & (diff - 1)) == 0

    def combine(self, other: "Implicant") -> "Implicant":
        diff = (self.value ^ other.value) & self.mask
        new_mask = self.mask & ~diff
        return Implicant(value=self.value & new_mask, mask=new_mask, n_vars=self.n_vars)

    def format_bnet(self, variables: Sequence[str]) -> str:
        if self.mask == 0:
            return "1"
        lits: list[str] = []
        for i, var in enumerate(variables):
            bit_pos = self.n_vars - 1 - i
            if (self.mask >> bit_pos) & 1:
                if (self.value >> bit_pos) & 1:
                    lits.append(var)
                else:
                    lits.append(f"!{var}")
        return " & ".join(lits) if len(lits) == 1 else "(" + " & ".join(lits) + ")"

    def format_latex(self, variables: Sequence[str]) -> str:
        if self.mask == 0:
            return "1"
        lits: list[str] = []
        for i, var in enumerate(variables):
            bit_pos = self.n_vars - 1 - i
            if (self.mask >> bit_pos) & 1:
                tex_v = _var_to_latex(var)
                if (self.value >> bit_pos) & 1:
                    lits.append(tex_v)
                else:
                    lits.append(rf"\neg {tex_v}")
        return r" \land ".join(lits)


def _var_to_latex(var: str) -> str:
    m = re.match(r"^([A-Za-z]+)_?(\d+)$", var)
    if m:
        base, sub = m.group(1), m.group(2)
        return rf"\mathrm{{{base}}}_{{{sub}}}" if len(base) > 1 else f"{base}_{{{sub}}}"
    return rf"\mathrm{{{var}}}" if len(var) > 1 else var


def _state_to_int(state: State) -> int:
    acc = 0
    for b in state:
        acc = (acc << 1) | int(b)
    return acc


def generate_prime_implicants(
    on_set: set[int],
    dont_care_set: set[int],
    n_vars: int,
) -> list[Implicant]:
    """Quine-McCluskey prime implicant generation over on_set U dont_care_set."""
    full_mask = (1 << n_vars) - 1
    current = {Implicant(value=m, mask=full_mask, n_vars=n_vars) for m in (on_set | dont_care_set)}
    primes: set[Implicant] = set()

    while current:
        by_ones: dict[tuple[int, int], list[Implicant]] = {}
        for imp in current:
            key = (imp.mask, (imp.value & imp.mask).bit_count())
            by_ones.setdefault(key, []).append(imp)

        used: set[Implicant] = set()
        next_level: set[Implicant] = set()

        masks = {imp.mask for imp in current}
        for msk in masks:
            max_ones = msk.bit_count()
            for k in range(max_ones):
                g1 = by_ones.get((msk, k), [])
                g2 = by_ones.get((msk, k + 1), [])
                if not g1 or not g2:
                    continue
                for a in g1:
                    for b in g2:
                        diff = (a.value ^ b.value) & msk
                        if diff != 0 and (diff & (diff - 1)) == 0:
                            used.add(a)
                            used.add(b)
                            next_level.add(a.combine(b))

        for imp in current:
            if imp not in used:
                primes.add(imp)
        current = next_level

    return sorted(primes, key=lambda p: (p.literal_count, -p.mask, p.value))


def select_minimal_cover(primes: Sequence[Implicant], on_set: set[int]) -> list[Implicant]:
    """Select minimum-cost prime implicant cover of on_set (essential + exact B&B / greedy fallback)."""
    if not on_set:
        return []
    uncovered = set(on_set)
    chosen: list[Implicant] = []

    cov_map: dict[Implicant, set[int]] = {
        p: {m for m in uncovered if p.covers(m)} for p in primes
    }
    active_primes = [p for p in primes if cov_map[p]]

    # 1. Iterative essential prime implicants + dominance reduction
    changed = True
    while changed and uncovered:
        changed = False
        minterm_owners: dict[int, list[Implicant]] = {m: [] for m in uncovered}
        for p in active_primes:
            for m in cov_map[p] & uncovered:
                minterm_owners[m].append(p)

        essentials: set[Implicant] = set()
        for m, owners in minterm_owners.items():
            if len(owners) == 1:
                essentials.add(owners[0])

        if essentials:
            changed = True
            for e in sorted(essentials, key=lambda p: (p.literal_count, p.value)):
                chosen.append(e)
                uncovered -= cov_map[e]
            active_primes = [p for p in active_primes if p not in essentials and (cov_map[p] & uncovered)]

    if not uncovered:
        return chosen

    # 2. Exact branch-and-bound for moderate residual problems, else greedy literal-ratio cover
    rem_primes = sorted(
        active_primes,
        key=lambda p: (-len(cov_map[p] & uncovered), p.literal_count, p.value),
    )
    if len(rem_primes) <= 28 and len(uncovered) <= 64:
        best: list[Implicant] | None = None
        best_cost = (10**9, 10**9)

        def cost_of(imps: Sequence[Implicant]) -> tuple[int, int]:
            return (len(imps), sum(p.literal_count for p in imps))

        def search(rem: set[int], current: list[Implicant], avail: list[Implicant]) -> None:
            nonlocal best, best_cost
            cur_cost = cost_of(current)
            if cur_cost >= best_cost:
                return
            if not rem:
                best = list(current)
                best_cost = cur_cost
                return
            # Pick most constrained uncovered minterm
            owners_map: dict[int, list[Implicant]] = {}
            for m in rem:
                owners = [p for p in avail if m in cov_map[p]]
                if not owners:
                    return
                owners_map[m] = owners
            pivot_m = min(rem, key=lambda m: len(owners_map[m]))
            candidates = sorted(
                owners_map[pivot_m],
                key=lambda p: (-len(cov_map[p] & rem), p.literal_count),
            )
            used_set: set[Implicant] = set()
            for cand in candidates:
                current.append(cand)
                next_avail = [p for p in avail if p != cand and p not in used_set and (cov_map[p] & (rem - cov_map[cand]))]
                search(rem - cov_map[cand], current, next_avail)
                current.pop()
                used_set.add(cand)

        search(set(uncovered), [], rem_primes)
        if best is not None:
            return chosen + best

    while uncovered:
        best_p = max(
            rem_primes,
            key=lambda p: (len(cov_map[p] & uncovered), -p.literal_count, -p.value),
        )
        chosen.append(best_p)
        uncovered -= cov_map[best_p]
        rem_primes = [p for p in rem_primes if cov_map[p] & uncovered]

    return chosen


def synthesize_boolean_expressions(
    bool_net: MultilevelNetwork,
    *,
    admissible_only_care: bool = False,
) -> dict[str, dict[str, str]]:
    """Synthesize minimal DNF Boolean expressions (bnet and LaTeX) for every variable.

    If admissible_only_care=True and bool_net.admissible_states is set, non-admissible
    states are treated as don't-cares during Quine-McCluskey minimization.
    """
    if not bool_net.is_boolean:
        raise ValueError("Boolean expression synthesis requires a Boolean network.")

    n_vars = bool_net.n_vars
    care_states = (
        bool_net.admissible_states
        if (admissible_only_care and bool_net.admissible_states)
        else None
    )

    result: dict[str, dict[str, str]] = {}
    for var_idx, var_name in enumerate(bool_net.variables):
        on_set: set[int] = set()
        dc_set: set[int] = set()
        for x, fx in bool_net.table.items():
            m = _state_to_int(x)
            if care_states is not None and x not in care_states:
                dc_set.add(m)
            elif fx[var_idx] == 1:
                on_set.add(m)

        if not on_set:
            result[var_name] = {"bnet": "0", "latex": "0", "terms": "0"}
            continue
        if len(on_set) + len(dc_set) == (1 << n_vars):
            result[var_name] = {"bnet": "1", "latex": "1", "terms": "1"}
            continue

        primes = generate_prime_implicants(on_set, dc_set, n_vars)
        cover = select_minimal_cover(primes, on_set)
        cover_sorted = sorted(cover, key=lambda p: (p.literal_count, -p.value))

        bnet_terms = [p.format_bnet(bool_net.variables) for p in cover_sorted]
        if len(bnet_terms) == 1 and bnet_terms[0].startswith("(") and bnet_terms[0].endswith(")"):
            bnet_str = bnet_terms[0][1:-1]
        else:
            bnet_str = " | ".join(bnet_terms)

        latex_terms = [
            f"({p.format_latex(bool_net.variables)})"
            if (len(cover_sorted) > 1 and p.literal_count > 1)
            else p.format_latex(bool_net.variables)
            for p in cover_sorted
        ]
        latex_str = r" \lor ".join(latex_terms)
        result[var_name] = {
            "bnet": bnet_str,
            "latex": latex_str,
            "terms": str(len(cover_sorted)),
        }

    return result


def format_bnet(bool_net: MultilevelNetwork, *, admissible_only_care: bool = False) -> str:
    """Export a Boolean network in BoolNet (.bnet) format."""
    exprs = synthesize_boolean_expressions(bool_net, admissible_only_care=admissible_only_care)
    lines = ["targets, factors"]
    for var in bool_net.variables:
        lines.append(f"{var}, {exprs[var]['bnet']}")
    return "\n".join(lines) + "\n"


# Safe recursive-descent Boolean expression evaluator (no Python eval()!)
_TOKEN_RE = re.compile(
    r"\s*(?:(&&|\|\||[!~&|+*^()])|([A-Za-z_][A-Za-z0-9_]*|\d+))\s*"
)


class _BoolExprEvaluator:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0

    def peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self, expected: str | None = None) -> str:
        tok = self.peek()
        if tok is None:
            raise ValueError("Unexpected end of Boolean expression.")
        if expected is not None and tok != expected:
            raise ValueError(f"Expected '{expected}', got '{tok}'.")
        self.pos += 1
        return tok

    def parse_or(self, env: dict[str, int]) -> int:
        val = self.parse_xor(env)
        while self.peek() in ("|", "||", "+", "OR", "or"):
            self.consume()
            rhs = self.parse_xor(env)
            val = val | rhs
        return val

    def parse_xor(self, env: dict[str, int]) -> int:
        val = self.parse_and(env)
        while self.peek() in ("^", "XOR", "xor"):
            self.consume()
            rhs = self.parse_and(env)
            val = val ^ rhs
        return val

    def parse_and(self, env: dict[str, int]) -> int:
        val = self.parse_not(env)
        while self.peek() in ("&", "&&", "*", "AND", "and"):
            self.consume()
            rhs = self.parse_not(env)
            val = val & rhs
        return val

    def parse_not(self, env: dict[str, int]) -> int:
        if self.peek() in ("!", "~", "NOT", "not"):
            self.consume()
            return 1 - self.parse_not(env)
        return self.parse_atom(env)

    def parse_atom(self, env: dict[str, int]) -> int:
        tok = self.peek()
        if tok == "(":
            self.consume("(")
            val = self.parse_or(env)
            self.consume(")")
            return val
        tok = self.consume()
        if tok in ("0", "FALSE", "False", "false"):
            return 0
        if tok in ("1", "TRUE", "True", "true"):
            return 1
        if tok not in env:
            raise ValueError(f"Unknown variable '{tok}' in Boolean expression.")
        return env[tok]


def tokenize_boolean_expr(expr: str) -> list[str]:
    pos = 0
    tokens: list[str] = []
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            raise ValueError(f"Invalid syntax in Boolean expression near: {expr[pos:pos+20]!r}")
        op, ident = m.group(1), m.group(2)
        tokens.append(op if op is not None else ident)
        pos = m.end()
    if not tokens:
        raise ValueError("Empty Boolean expression.")
    return tokens


def evaluate_boolean_expr(tokens: list[str], env: dict[str, int]) -> int:
    ev = _BoolExprEvaluator(tokens)
    res = ev.parse_or(env)
    if ev.peek() is not None:
        raise ValueError(f"Unexpected trailing token '{ev.peek()}' in Boolean expression.")
    return res


def parse_bnet_text(text: str, *, name: str = "") -> MultilevelNetwork:
    """Parse a BoolNet (.bnet) text into a Boolean MultilevelNetwork."""
    rules: list[tuple[str, list[str]]] = []
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if re.match(r"^targets\s*,\s*factors$", line, flags=re.IGNORECASE):
            continue
        if "," not in line:
            raise ValueError(f"Expected 'target, expression' in .bnet line: {raw_line!r}")
        target, expr = line.split(",", 1)
        var = target.strip()
        if not var:
            raise ValueError(f"Empty target variable in .bnet line: {raw_line!r}")
        rules.append((var, tokenize_boolean_expr(expr.strip())))

    if not rules:
        raise ValueError("No rules found in .bnet input.")

    variables = tuple(v for v, _ in rules)
    token_map = {v: toks for v, toks in rules}

    def eval_state(state: Iterable[int]) -> State:
        st_tuple = tuple(int(b) for b in state)
        env = dict(zip(variables, st_tuple))
        return tuple(evaluate_boolean_expr(token_map[v], env) for v in variables)

    return MultilevelNetwork.from_callable(
        variables=variables,
        max_values=(1,) * len(variables),
        func=eval_state,
        name=name,
    )
