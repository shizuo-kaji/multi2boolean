"""multi2boolean — Circuit-preserving mappings and analysis from multilevel to Boolean dynamics."""

from .analyze import (
    Attractor,
    ConversionVerification,
    DynamicsReport,
    InteractionReport,
    SignedCircuit,
    SignedEdge,
    analyze_dynamics,
    analyze_interactions,
    build_stg,
    verify_conversion,
)
from .convert import (
    asymptoticize,
    convert_to_boolean,
    debinarize,
    hamming_project,
    is_s_symmetric,
    prefix_project,
    stepwise,
    van_ham_encode,
)
from .io import (
    format_bnet,
    format_ginml,
    format_tt,
    load_network,
    parse_bnet_text,
    parse_ginml_text,
    parse_tt_text,
    save_network,
)
from .logic import synthesize_boolean_expressions
from .models import MultilevelNetwork, State, VariableGroup, format_state
from .presets import PRESET_MAP, PresetSpec, list_presets, load_preset

__version__ = "2.0.0"

__all__ = [
    "__version__",
    "Attractor",
    "ConversionVerification",
    "DynamicsReport",
    "InteractionReport",
    "MultilevelNetwork",
    "PRESET_MAP",
    "PresetSpec",
    "SignedCircuit",
    "SignedEdge",
    "State",
    "VariableGroup",
    "analyze_dynamics",
    "analyze_interactions",
    "asymptoticize",
    "build_stg",
    "convert_to_boolean",
    "debinarize",
    "format_bnet",
    "format_ginml",
    "format_state",
    "format_tt",
    "hamming_project",
    "is_s_symmetric",
    "list_presets",
    "load_network",
    "load_preset",
    "parse_bnet_text",
    "parse_ginml_text",
    "parse_tt_text",
    "prefix_project",
    "save_network",
    "stepwise",
    "synthesize_boolean_expressions",
    "van_ham_encode",
    "verify_conversion",
]
