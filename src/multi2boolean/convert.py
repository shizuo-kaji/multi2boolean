"""Canonicalization and multilevel-to-Boolean conversion algorithms.

Implements:
- Canonical asymptotic (f_bar) and stepwise (f_hat) evolution functions (Proposition 1)
- Faure-Kaji symmetric circuit-preserving binarization B(f_bar) (Definition 4)
- Tonello stepwise admissible-target extension b_0 o f_hat o psi (Section 2.3; Tonello 2019)
- Van Ham / bioLQM continuity-preserving Booleanization F_VH (Van Ham 1979; Didier et al. 2011)
- Straight (non-stepwise) projection b_0 o f o psi
- Linear-time S-symmetry check and exact inverse de-binarization (Theorem 1)
"""

from __future__ import annotations

from itertools import product
from typing import Sequence

from .models import MultilevelNetwork, State, VariableGroup

METHOD_ALIASES: dict[str, str] = {
    "faure-kaji": "faure-kaji",
    "fk": "faure-kaji",
    "symmetric": "faure-kaji",
    "tonello": "tonello",
    "et": "tonello",
    "van-ham": "van-ham",
    "vh": "van-ham",
    "biolqm": "van-ham",
    "straight": "straight",
    "st": "straight",
    "naive": "straight",
}


def normalize_method(method: str) -> str:
    key = method.strip().lower().replace("_", "-")
    if key not in METHOD_ALIASES:
        valid = ", ".join(sorted({"faure-kaji", "tonello", "van-ham", "straight"}))
        raise ValueError(f"Unknown conversion method '{method}'. Expected one of: {valid}")
    return METHOD_ALIASES[key]


def asymptoticize(net: MultilevelNetwork) -> MultilevelNetwork:
    """Return the unique asymptotic evolution function f_bar with Gamma(f_bar) = Gamma(f)."""
    table: dict[State, State] = {}
    for x, fx in net.table.items():
        out = []
        for xi, fxi, mi in zip(x, fx, net.max_values):
            if fxi > xi:
                out.append(mi)
            elif fxi < xi:
                out.append(0)
            else:
                out.append(xi)
        table[x] = tuple(out)
    return MultilevelNetwork(
        variables=net.variables,
        max_values=net.max_values,
        table=table,
        name=f"{net.name}_asymptotic" if net.name else "asymptotic",
        description=net.description,
        reference=net.reference,
        groups=net.groups,
        admissible_states=net.admissible_states,
        conversion_method=net.conversion_method,
    )


def stepwise(net: MultilevelNetwork) -> MultilevelNetwork:
    """Return the unique stepwise (unitary) evolution function f_hat with Gamma(f_hat) = Gamma(f)."""
    table: dict[State, State] = {}
    for x, fx in net.table.items():
        out = []
        for xi, fxi in zip(x, fx):
            if fxi > xi:
                out.append(xi + 1)
            elif fxi < xi:
                out.append(xi - 1)
            else:
                out.append(xi)
        table[x] = tuple(out)
    return MultilevelNetwork(
        variables=net.variables,
        max_values=net.max_values,
        table=table,
        name=f"{net.name}_stepwise" if net.name else "stepwise",
        description=net.description,
        reference=net.reference,
        groups=net.groups,
        admissible_states=net.admissible_states,
        conversion_method=net.conversion_method,
    )


def van_ham_encode(y: Sequence[int], max_values: Sequence[int]) -> State:
    """Van Ham unary embedding b_0: M -> B^l where (b_0)_i(k) = (1^k, 0^{m_i - k})."""
    bits: list[int] = []
    for yi, mi in zip(y, max_values):
        bits.extend([1] * yi + [0] * (mi - yi))
    return tuple(bits)


def hamming_project(x: Sequence[int], max_values: Sequence[int]) -> State:
    """Surjective Hamming-weight projection psi: B^l -> M where psi_i(x) = sum_{j=1}^{m_i} x_{i,j}."""
    y: list[int] = []
    offset = 0
    for mi in max_values:
        y.append(sum(x[offset : offset + mi]))
        offset += mi
    return tuple(y)


def prefix_project(x: Sequence[int], max_values: Sequence[int]) -> State:
    """Ordered threshold prefix decoder pi_VH: B^l -> M used by Van Ham / bioLQM."""
    y: list[int] = []
    offset = 0
    for mi in max_values:
        lvl = 0
        for b in x[offset : offset + mi]:
            if b == 1:
                lvl += 1
            else:
                break
        y.append(lvl)
        offset += mi
    return tuple(y)


def _build_variable_groups(
    variables: Sequence[str], max_values: Sequence[int], separator: str = ""
) -> tuple[tuple[str, ...], tuple[VariableGroup, ...]]:
    """Build collision-free Boolean sub-variable names preserving legacy naming where safe."""
    for sep in (separator, "_", "__b"):
        names: list[str] = []
        groups: list[VariableGroup] = []
        for idx, (var, mi) in enumerate(zip(variables, max_values)):
            start = len(names)
            if mi == 1:
                sub_names = (var,)
            else:
                sub_names = tuple(f"{var}{sep}{j}" for j in range(1, mi + 1))
            names.extend(sub_names)
            groups.append(
                VariableGroup(
                    parent_index=idx,
                    parent_name=var,
                    max_value=mi,
                    boolean_names=sub_names,
                    boolean_indices=tuple(range(start, start + mi)),
                )
            )
        if len(set(names)) == len(names):
            return tuple(names), tuple(groups)
    raise ValueError(f"Could not build unique Boolean variable names for {variables}.")


def convert_to_boolean(
    net: MultilevelNetwork,
    method: str = "faure-kaji",
    *,
    separator: str = "",
) -> MultilevelNetwork:
    """Convert a multilevel network f: M -> M into a Boolean network F: B^l -> B^l.

    Parameters
    ----------
    net : MultilevelNetwork
        Input multilevel regulatory network.
    method : {'faure-kaji', 'tonello', 'van-ham', 'straight'}
        - 'faure-kaji': S-symmetric circuit-preserving binarization B(f_bar) (Faure & Kaji 2018).
        - 'tonello': Stepwise admissible-image extension b_0 o f_hat o psi (Tonello 2019).
        - 'van-ham': Continuity-preserving ordered-threshold extension F_VH (Van Ham 1979 / bioLQM).
        - 'straight': Direct non-stepwise projection b_0 o f o psi.
    separator : str
        Optional separator between parent variable name and threshold index (default '' -> x1, x2).
    """
    canonical = normalize_method(method)
    bool_vars, groups = _build_variable_groups(net.variables, net.max_values, separator=separator)
    total_bits = sum(net.max_values)
    bool_max = (1,) * total_bits
    admissible = frozenset(van_ham_encode(y, net.max_values) for y in net.states())

    f_hat = stepwise(net) if canonical == "tonello" else None

    bool_table: dict[State, State] = {}
    for x in product((0, 1), repeat=total_bits):
        if canonical == "faure-kaji":
            y = hamming_project(x, net.max_values)
            fy = net.table[y]
            out: list[int] = []
            for grp, yi, fyi in zip(groups, y, fy):
                if fyi > yi:
                    out.extend([1] * grp.max_value)
                elif fyi < yi:
                    out.extend([0] * grp.max_value)
                else:
                    out.extend(x[idx] for idx in grp.boolean_indices)
            bool_table[x] = tuple(out)

        elif canonical == "tonello":
            assert f_hat is not None
            y = hamming_project(x, net.max_values)
            bool_table[x] = van_ham_encode(f_hat.table[y], net.max_values)

        elif canonical == "straight":
            y = hamming_project(x, net.max_values)
            bool_table[x] = van_ham_encode(net.table[y], net.max_values)

        elif canonical == "van-ham":
            y_vh = prefix_project(x, net.max_values)
            fy_vh = net.table[y_vh]
            out_vh: list[int] = []
            for grp, target_lvl in zip(groups, fy_vh):
                bits = [x[idx] for idx in grp.boolean_indices]
                m = grp.max_value
                for k in range(1, m + 1):
                    prev_b = 1 if k == 1 else bits[k - 2]
                    next_b = 0 if k == m else bits[k]
                    h_k = 1 if target_lvl >= k else 0
                    out_vh.append((prev_b & h_k) | next_b)
            bool_table[x] = tuple(out_vh)

    return MultilevelNetwork(
        variables=bool_vars,
        max_values=bool_max,
        table=bool_table,
        name=f"{net.name}_{canonical}" if net.name else canonical,
        description=net.description,
        reference=net.reference,
        groups=groups,
        admissible_states=admissible,
        conversion_method=canonical,
    )


def is_s_symmetric(
    bool_net: MultilevelNetwork,
    groups: Sequence[VariableGroup] | None = None,
) -> bool:
    """Check S = S_{m_1} x ... x S_{m_n} equivariance (Definition 5) in O(|B^l| * l) time."""
    if not bool_net.is_boolean:
        return False
    grps = groups if groups is not None else bool_net.groups
    if not grps:
        return True
    max_values = tuple(g.max_value for g in grps)

    # F is S-equivariant iff F_{i,j}(x) depends solely on (psi(x), i, x_{i,j}).
    seen: dict[tuple[State, int, int], int] = {}
    for x, fx in bool_net.table.items():
        y = hamming_project(x, max_values)
        for grp in grps:
            for idx in grp.boolean_indices:
                key = (y, grp.parent_index, x[idx])
                val = fx[idx]
                prev = seen.get(key)
                if prev is None:
                    seen[key] = val
                elif prev != val:
                    return False
    return True


def debinarize(
    bool_net: MultilevelNetwork,
    groups: Sequence[VariableGroup] | None = None,
) -> MultilevelNetwork:
    """Inverse of Faure-Kaji binarization (Theorem 1 / Eq. 3): recover asymptotic f on M."""
    if not bool_net.is_boolean:
        raise ValueError("debinarize requires a Boolean network.")
    grps = groups if groups is not None else bool_net.groups
    if not grps:
        raise ValueError("Variable groups are required to debinarize a Boolean network.")
    if not is_s_symmetric(bool_net, grps):
        raise ValueError("Boolean network is not S-symmetric; cannot debinarize unambiguously.")

    max_values = tuple(g.max_value for g in grps)
    parent_vars = tuple(g.parent_name for g in grps)
    multi_table: dict[State, State] = {}

    for y in product(*(range(m + 1) for m in max_values)):
        rep_x = van_ham_encode(y, max_values)
        fx = bool_net.table[rep_x]
        # Verify fiber monotonicity (no simultaneous up & down transitions in B(Gamma))
        for grp in grps:
            b0_vals = [fx[idx] for idx in grp.boolean_indices if rep_x[idx] == 0]
            b1_vals = [fx[idx] for idx in grp.boolean_indices if rep_x[idx] == 1]
            if b0_vals and b1_vals and b0_vals[0] > b1_vals[0]:
                raise ValueError(
                    f"S-symmetric network violates grid-graph monotonicity at fiber {y} "
                    f"for variable '{grp.parent_name}' (flips 0->1 and 1->0 simultaneously)."
                )
        multi_table[y] = hamming_project(fx, max_values)

    return MultilevelNetwork(
        variables=parent_vars,
        max_values=max_values,
        table=multi_table,
        name=f"{bool_net.name}_debinarized" if bool_net.name else "debinarized",
    )
