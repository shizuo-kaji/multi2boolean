"""Dynamical, regulatory, and circuit-functionality analysis for discrete networks.

Implements:
- Asynchronous unitary STG Gamma(f) (Eq. 1) and synchronous STG
- Iterative Tarjan SCC attractor decomposition (stable states & cyclic attractors)
- Strict/weak basins of attraction and multi-basin watershed states
- Forward & backward discrete partial derivatives, local Gf(x), and global Gf(M) (Definition 1)
- Elementary signed circuit enumeration and exact Type-1 circuit functionality (Definition 2)
- Automated verification of Faure & Kaji (2018) homomorphisms, symmetry, and circuit preservation
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Literal, Sequence

from .convert import (
    asymptoticize,
    hamming_project,
    is_s_symmetric,
    van_ham_encode,
)
from .models import MultilevelNetwork, State


@dataclass(frozen=True)
class Attractor:
    index: int
    kind: Literal["stable", "cyclic"]
    states: tuple[State, ...]
    strict_basin_size: int
    weak_basin_size: int


@dataclass(frozen=True)
class DynamicsReport:
    mode: Literal["asynchronous", "synchronous"]
    n_states: int
    n_edges: int
    edges: tuple[tuple[State, State], ...]
    attractors: tuple[Attractor, ...]
    watershed_count: int
    state_basins: dict[State, tuple[int, ...]]

    @property
    def stable_states(self) -> tuple[State, ...]:
        return tuple(a.states[0] for a in self.attractors if a.kind == "stable")

    @property
    def cyclic_attractors(self) -> tuple[Attractor, ...]:
        return tuple(a for a in self.attractors if a.kind == "cyclic")


@dataclass(frozen=True)
class SignedEdge:
    source: int
    target: int
    sign: Literal[1, -1]
    witness_states: tuple[State, ...]

    @property
    def sign_str(self) -> str:
        return "+" if self.sign > 0 else "-"


@dataclass(frozen=True)
class SignedCircuit:
    nodes: tuple[int, ...]
    edge_signs: tuple[Literal[1, -1], ...]
    sign: Literal[1, -1]
    functional_states: tuple[State, ...]

    @property
    def is_type1_functional(self) -> bool:
        return len(self.functional_states) > 0

    @property
    def sign_str(self) -> str:
        return "+" if self.sign > 0 else "-"

    def format_circuit(self, variables: Sequence[str]) -> str:
        parts: list[str] = []
        for idx, node in enumerate(self.nodes):
            sgn = "+" if self.edge_signs[idx] > 0 else "-"
            parts.append(f"{variables[node]} --({sgn})--> ")
        parts.append(variables[self.nodes[0]])
        return "".join(parts)


@dataclass(frozen=True)
class InteractionReport:
    variables: tuple[str, ...]
    local_graphs: dict[State, tuple[tuple[int, int, Literal[1, -1]], ...]]
    global_edges: tuple[SignedEdge, ...]
    circuits: tuple[SignedCircuit, ...]
    states_with_type1_positive: tuple[State, ...]
    states_with_type1_negative: tuple[State, ...]

    @property
    def global_positive_circuits(self) -> tuple[SignedCircuit, ...]:
        return tuple(c for c in self.circuits if c.sign > 0)

    @property
    def global_negative_circuits(self) -> tuple[SignedCircuit, ...]:
        return tuple(c for c in self.circuits if c.sign < 0)

    @property
    def type1_positive_circuits(self) -> tuple[SignedCircuit, ...]:
        return tuple(c for c in self.circuits if c.sign > 0 and c.is_type1_functional)

    @property
    def type1_negative_circuits(self) -> tuple[SignedCircuit, ...]:
        return tuple(c for c in self.circuits if c.sign < 0 and c.is_type1_functional)


@dataclass(frozen=True)
class ConversionVerification:
    method: str
    s_symmetric: bool
    admissible_forward_invariant: bool
    admissible_subgraph_isomorphic: bool
    full_stg_projection_homomorphism: bool
    attractor_surjection_holds: bool
    local_regulation_no_spurious: bool
    local_regulation_complete: bool
    spurious_local_edge_states: int
    multilevel_type1_neg_states: int
    boolean_type1_neg_states: int
    preserves_absence_of_type1_neg: bool


def build_stg(
    net: MultilevelNetwork,
    mode: Literal["asynchronous", "synchronous"] = "asynchronous",
) -> dict[State, list[State]]:
    """Build adjacency list of the asynchronous (unitary) or synchronous STG."""
    states = net.states()
    adj: dict[State, list[State]] = {x: [] for x in states}
    if mode == "asynchronous":
        for x in states:
            fx = net.table[x]
            for j in range(net.n_vars):
                if fx[j] > x[j]:
                    nxt = list(x)
                    nxt[j] += 1
                    adj[x].append(tuple(nxt))
                elif fx[j] < x[j]:
                    nxt = list(x)
                    nxt[j] -= 1
                    adj[x].append(tuple(nxt))
    elif mode == "synchronous":
        for x in states:
            fx = net.table[x]
            if fx != x:
                adj[x].append(fx)
    else:
        raise ValueError(f"Unknown update mode '{mode}'.")
    return adj


def _iterative_tarjan_scc(states: Sequence[State], adj: dict[State, list[State]]) -> list[list[State]]:
    """Non-recursive Tarjan strongly connected components algorithm."""
    index_counter = 0
    indices: dict[State, int] = {}
    lowlink: dict[State, int] = {}
    on_stack: set[State] = set()
    tarjan_stack: list[State] = []
    sccs: list[list[State]] = []

    for root in states:
        if root in indices:
            continue
        call_stack: list[tuple[State, int]] = [(root, 0)]
        indices[root] = lowlink[root] = index_counter
        index_counter += 1
        tarjan_stack.append(root)
        on_stack.add(root)

        while call_stack:
            v, edge_idx = call_stack[-1]
            neighbors = adj[v]
            if edge_idx < len(neighbors):
                call_stack[-1] = (v, edge_idx + 1)
                w = neighbors[edge_idx]
                if w not in indices:
                    indices[w] = lowlink[w] = index_counter
                    index_counter += 1
                    tarjan_stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, 0))
                elif w in on_stack:
                    if indices[w] < lowlink[v]:
                        lowlink[v] = indices[w]
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[v] < lowlink[parent]:
                        lowlink[parent] = lowlink[v]
                if lowlink[v] == indices[v]:
                    comp: list[State] = []
                    while True:
                        w = tarjan_stack.pop()
                        on_stack.remove(w)
                        comp.append(w)
                        if w == v:
                            break
                    sccs.append(comp)
    return sccs


def analyze_dynamics(
    net: MultilevelNetwork,
    mode: Literal["asynchronous", "synchronous"] = "asynchronous",
) -> DynamicsReport:
    """Compute STG, terminal SCC attractors, and strict/weak basins of attraction."""
    states = net.states()
    adj = build_stg(net, mode=mode)
    rev_adj: dict[State, list[State]] = {x: [] for x in states}
    edges: list[tuple[State, State]] = []
    for u in states:
        for v in adj[u]:
            edges.append((u, v))
            rev_adj[v].append(u)

    sccs = _iterative_tarjan_scc(states, adj)
    raw_attractors: list[tuple[State, ...]] = []
    for comp in sccs:
        comp_set = set(comp)
        if all(w in comp_set for u in comp for w in adj[u]):
            raw_attractors.append(tuple(sorted(comp)))

    # Sort attractors deterministically: stable states first, then cyclic by size & min state
    raw_attractors.sort(key=lambda c: (0 if len(c) == 1 else 1, len(c), c[0]))

    # Reverse BFS from each attractor to determine weak & strict basins
    weak_sets: list[set[State]] = []
    for comp in raw_attractors:
        visited = set(comp)
        q: deque[State] = deque(comp)
        while q:
            cur = q.popleft()
            for prev in rev_adj[cur]:
                if prev not in visited:
                    visited.add(prev)
                    q.append(prev)
        weak_sets.append(visited)

    state_basins: dict[State, tuple[int, ...]] = {}
    watershed_count = 0
    for x in states:
        reachable = tuple(idx for idx, ws in enumerate(weak_sets) if x in ws)
        state_basins[x] = reachable
        if len(reachable) > 1:
            watershed_count += 1

    attractors: list[Attractor] = []
    for idx, comp in enumerate(raw_attractors):
        strict_cnt = sum(1 for x in weak_sets[idx] if state_basins[x] == (idx,))
        attractors.append(
            Attractor(
                index=idx,
                kind="stable" if len(comp) == 1 else "cyclic",
                states=comp,
                strict_basin_size=strict_cnt,
                weak_basin_size=len(weak_sets[idx]),
            )
        )

    return DynamicsReport(
        mode=mode,
        n_states=len(states),
        n_edges=len(edges),
        edges=tuple(edges),
        attractors=tuple(attractors),
        watershed_count=watershed_count,
        state_basins=state_basins,
    )


def analyze_interactions(
    net: MultilevelNetwork,
    *,
    max_circuit_length: int | None = None,
) -> InteractionReport:
    """Compute local interaction graphs Gf(x), global Gf(M), and Type-1 functional circuits."""
    states = net.states()
    n = net.n_vars
    local_graphs: dict[State, tuple[tuple[int, int, Literal[1, -1]], ...]] = {}
    witness_map: dict[tuple[int, int, Literal[1, -1]], list[State]] = {}

    for x in states:
        fx = net.table[x]
        loc_edges: set[tuple[int, int, Literal[1, -1]]] = set()
        for j, mj in enumerate(net.max_values):
            # Forward discrete partial derivative: d^+_j f_i(x) = f_i(x + e_j) - f_i(x)
            if x[j] < mj:
                xp = list(x)
                xp[j] += 1
                fxp = net.table[tuple(xp)]
                for i in range(n):
                    diff = fxp[i] - fx[i]
                    if diff > 0:
                        loc_edges.add((j, i, 1))
                    elif diff < 0:
                        loc_edges.add((j, i, -1))
            # Backward discrete partial derivative: d^-_j f_i(x) = f_i(x) - f_i(x - e_j)
            if x[j] > 0:
                xm = list(x)
                xm[j] -= 1
                fxm = net.table[tuple(xm)]
                for i in range(n):
                    diff = fx[i] - fxm[i]
                    if diff > 0:
                        loc_edges.add((j, i, 1))
                    elif diff < 0:
                        loc_edges.add((j, i, -1))

        sorted_loc = tuple(sorted(loc_edges))
        local_graphs[x] = sorted_loc
        for e in sorted_loc:
            witness_map.setdefault(e, []).append(x)

    global_edges = tuple(
        SignedEdge(source=j, target=i, sign=sgn, witness_states=tuple(w))
        for (j, i, sgn), w in sorted(witness_map.items())
    )
    witness_sets: dict[tuple[int, int, Literal[1, -1]], set[State]] = {
        (e.source, e.target, e.sign): set(e.witness_states) for e in global_edges
    }

    # Build signed adjacency for elementary circuit search
    signed_adj: dict[int, list[tuple[int, Literal[1, -1]]]] = {u: [] for u in range(n)}
    for e in global_edges:
        signed_adj[e.source].append((e.target, e.sign))

    limit = max_circuit_length if max_circuit_length is not None else n
    circuits: list[SignedCircuit] = []
    pos_state_set: set[State] = set()
    neg_state_set: set[State] = set()

    for start in range(n):
        # Stack entries: (current_node, visited_mask, nodes_tuple, edge_signs_tuple)
        stack: list[tuple[int, int, tuple[int, ...], tuple[Literal[1, -1], ...]]] = [
            (start, 1 << start, (start,), ())
        ]
        while stack:
            u, vis_mask, path_nodes, path_signs = stack.pop()
            for v, esgn in signed_adj[u]:
                if v == start:
                    full_signs = path_signs + (esgn,)
                    neg_cnt = sum(1 for s in full_signs if s < 0)
                    c_sign: Literal[1, -1] = -1 if (neg_cnt % 2 == 1) else 1
                    # Intersect witness sets of all edges in the circuit (Definition 2)
                    common: set[State] | None = None
                    for idx, src in enumerate(path_nodes):
                        dst = path_nodes[(idx + 1) % len(path_nodes)]
                        wset = witness_sets[(src, dst, full_signs[idx])]
                        common = set(wset) if common is None else (common & wset)
                        if not common:
                            break
                    func_states = tuple(sorted(common)) if common else ()
                    circuits.append(
                        SignedCircuit(
                            nodes=path_nodes,
                            edge_signs=full_signs,
                            sign=c_sign,
                            functional_states=func_states,
                        )
                    )
                    if func_states:
                        if c_sign > 0:
                            pos_state_set.update(func_states)
                        else:
                            neg_state_set.update(func_states)
                elif v > start and not (vis_mask & (1 << v)) and len(path_nodes) < limit:
                    stack.append((v, vis_mask | (1 << v), path_nodes + (v,), path_signs + (esgn,)))

    circuits.sort(key=lambda c: (len(c.nodes), c.nodes, c.edge_signs))

    return InteractionReport(
        variables=net.variables,
        local_graphs=local_graphs,
        global_edges=global_edges,
        circuits=tuple(circuits),
        states_with_type1_positive=tuple(sorted(pos_state_set)),
        states_with_type1_negative=tuple(sorted(neg_state_set)),
    )


def verify_conversion(
    multilevel_net: MultilevelNetwork,
    boolean_net: MultilevelNetwork,
) -> ConversionVerification:
    """Machine-verify dynamical & regulatory preservation theorems between f and F."""
    if not boolean_net.is_boolean or not boolean_net.groups:
        raise ValueError("boolean_net must be a converted Boolean network with variable groups.")

    f_bar = asymptoticize(multilevel_net)
    max_vals = multilevel_net.max_values
    admissible = boolean_net.admissible_states or frozenset(
        van_ham_encode(y, max_vals) for y in multilevel_net.states()
    )

    dyn_m = analyze_dynamics(f_bar, mode="asynchronous")
    dyn_b = analyze_dynamics(boolean_net, mode="asynchronous")
    ig_m = analyze_interactions(f_bar)
    ig_b = analyze_interactions(boolean_net)

    m_edge_set = set(dyn_m.edges)
    b_edge_set = set(dyn_b.edges)

    # 1. Admissible forward invariance & induced-subgraph embedding isomorphism (b_0~: Gamma(f) -> Gamma(F))
    admissible_invariant = all(
        (v in admissible) for (u, v) in b_edge_set if u in admissible
    )
    embedded_m_edges = {
        (van_ham_encode(u, max_vals), van_ham_encode(v, max_vals)) for (u, v) in m_edge_set
    }
    restricted_b_edges = {(u, v) for (u, v) in b_edge_set if u in admissible and v in admissible}
    admissible_sub_iso = embedded_m_edges == restricted_b_edges

    # 2. Full STG projection homomorphism psi~: Gamma(F) -> Gamma(f)
    full_stg_homo = all(
        (hamming_project(u, max_vals), hamming_project(v, max_vals)) in m_edge_set
        for (u, v) in b_edge_set
    )

    # 3. Attractor surjection psi(Attr(F)) == Attr(f)
    m_atts = {a.states for a in dyn_m.attractors}
    projected_b_atts = {
        tuple(sorted({hamming_project(x, max_vals) for x in a.states}))
        for a in dyn_b.attractors
    }
    attr_surj = projected_b_atts == m_atts

    # 4. Local regulation homomorphism (Theorem 2): map Boolean var idx -> parent multilevel var idx
    idx_to_parent: dict[int, int] = {}
    for grp in boolean_net.groups:
        for b_idx in grp.boolean_indices:
            idx_to_parent[b_idx] = grp.parent_index

    no_spurious = True
    complete = True
    spurious_count = 0
    for x, loc_b in ig_b.local_graphs.items():
        y = hamming_project(x, max_vals)
        target_set = set(ig_m.local_graphs[y])
        projected_set = {(idx_to_parent[u], idx_to_parent[v], sgn) for (u, v, sgn) in loc_b}
        if not projected_set.issubset(target_set):
            no_spurious = False
            spurious_count += 1
        if not target_set.issubset(projected_set):
            complete = False

    m_neg = len(ig_m.states_with_type1_negative)
    b_neg = len(ig_b.states_with_type1_negative)

    return ConversionVerification(
        method=boolean_net.conversion_method or "unknown",
        s_symmetric=is_s_symmetric(boolean_net),
        admissible_forward_invariant=admissible_invariant,
        admissible_subgraph_isomorphic=admissible_sub_iso,
        full_stg_projection_homomorphism=full_stg_homo,
        attractor_surjection_holds=attr_surj,
        local_regulation_no_spurious=no_spurious,
        local_regulation_complete=complete,
        spurious_local_edge_states=spurious_count,
        multilevel_type1_neg_states=m_neg,
        boolean_type1_neg_states=b_neg,
        preserves_absence_of_type1_neg=(b_neg == 0) if (m_neg == 0) else True,
    )
