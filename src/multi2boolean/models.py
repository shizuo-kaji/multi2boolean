"""Core data structures for multilevel and Boolean regulatory networks."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product
from typing import Iterable, Sequence

import numpy as np

State = tuple[int, ...]


@dataclass(frozen=True)
class VariableGroup:
    """Mapping from one multilevel variable to its Boolean sub-variables."""

    parent_index: int
    parent_name: str
    max_value: int
    boolean_names: tuple[str, ...]
    boolean_indices: tuple[int, ...]


@dataclass
class MultilevelNetwork:
    """Discrete evolution function f: M -> M on M = prod_{i=1}^n {0, ..., m_i}."""

    variables: tuple[str, ...]
    max_values: tuple[int, ...]
    table: dict[State, State]
    name: str = ""
    description: str = ""
    reference: str = ""
    groups: tuple[VariableGroup, ...] | None = None
    admissible_states: frozenset[State] | None = None
    conversion_method: str | None = None
    _states_cache: tuple[State, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.variables = tuple(self.variables)
        self.max_values = tuple(int(m) for m in self.max_values)
        if not self.variables:
            raise ValueError("Network must contain at least one variable.")
        if len(self.variables) != len(self.max_values):
            raise ValueError(
                f"variables length ({len(self.variables)}) != max_values length ({len(self.max_values)})."
            )
        if len(set(self.variables)) != len(self.variables):
            raise ValueError(f"Duplicate variable names: {self.variables}")
        if any(m < 1 for m in self.max_values):
            raise ValueError(f"All max_values must be >= 1, got {self.max_values}.")

        all_states = tuple(product(*(range(m + 1) for m in self.max_values)))
        self._states_cache = all_states

        normalized: dict[State, State] = {}
        for s in all_states:
            if s not in self.table:
                raise ValueError(f"Truth table is missing source state {s}.")
            t = tuple(int(v) for v in self.table[s])
            if len(t) != len(self.max_values):
                raise ValueError(f"Target state {t} for source {s} has wrong dimension.")
            for i, (val, m) in enumerate(zip(t, self.max_values)):
                if not (0 <= val <= m):
                    raise ValueError(
                        f"Target value {val} for variable '{self.variables[i]}' at state {s} "
                        f"is outside [0, {m}]."
                    )
            normalized[s] = t
        if len(self.table) != len(all_states):
            extra = set(self.table.keys()) - set(all_states)
            if extra:
                raise ValueError(f"Truth table contains out-of-domain states: {sorted(extra)[:3]}")
        self.table = normalized

    @property
    def n_vars(self) -> int:
        return len(self.variables)

    @property
    def n_states(self) -> int:
        return len(self._states_cache)

    @property
    def is_boolean(self) -> bool:
        return all(m == 1 for m in self.max_values)

    def states(self) -> tuple[State, ...]:
        return self._states_cache

    def evaluate(self, state: Sequence[int]) -> State:
        return self.table[tuple(int(v) for v in state)]

    def to_numpy(self) -> tuple[np.ndarray, np.ndarray]:
        """Return (X, F) arrays of shape (n_states, n_vars) in lexicographic state order."""
        xs = np.asarray(self._states_cache, dtype=np.int64)
        fs = np.asarray([self.table[s] for s in self._states_cache], dtype=np.int64)
        return xs, fs

    def is_asymptotic(self) -> bool:
        """Return True iff f_i(x) in {0, x_i, m_i} for all x in M and all i."""
        for x, fx in self.table.items():
            for xi, fxi, mi in zip(x, fx, self.max_values):
                if fxi not in (0, xi, mi):
                    return False
        return True

    def is_stepwise(self) -> bool:
        """Return True iff |f_i(x) - x_i| <= 1 for all x in M and all i."""
        for x, fx in self.table.items():
            for xi, fxi in zip(x, fx):
                if abs(fxi - xi) > 1:
                    return False
        return True

    @classmethod
    def from_callable(
        cls,
        variables: Sequence[str],
        max_values: Sequence[int],
        func,
        *,
        name: str = "",
        description: str = "",
        reference: str = "",
    ) -> "MultilevelNetwork":
        max_t = tuple(int(m) for m in max_values)
        table: dict[State, State] = {}
        for s in product(*(range(m + 1) for m in max_t)):
            table[s] = tuple(int(v) for v in func(s))
        return cls(
            variables=tuple(variables),
            max_values=max_t,
            table=table,
            name=name,
            description=description,
            reference=reference,
        )


def format_state(state: Iterable[int], max_values: Sequence[int] | None = None) -> str:
    """Format state compactly ('02') when max<=9, or comma-separated ('0,10') otherwise."""
    vals = [int(v) for v in state]
    if max_values is not None and any(m > 9 for m in max_values):
        return ",".join(str(v) for v in vals)
    if any(v > 9 or v < 0 for v in vals):
        return ",".join(str(v) for v in vals)
    return "".join(str(v) for v in vals)
