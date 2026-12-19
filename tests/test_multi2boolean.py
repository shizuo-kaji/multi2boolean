"""Mathematical invariant, format roundtrip, CLI, and hygiene tests for multi2boolean."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import multi2boolean as m2b


REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "preset_key",
    [
        "lambda_phage",
        "richard_comet_2010",
        "attractor_loss",
        "tonello_circuit_composition",
        "p53_mdm2",
        "th_differentiation",
        "self_loop_duality",
    ],
)
def test_proposition1_canonical_stg_equivalence(preset_key: str) -> None:
    """Proposition 1: Gamma(f) == Gamma(f_bar) == Gamma(f_hat) for every multilevel network."""
    net = m2b.load_preset(preset_key)
    f_bar = m2b.asymptoticize(net)
    f_hat = m2b.stepwise(net)

    assert f_bar.is_asymptotic()
    assert f_hat.is_stepwise()

    stg_orig = m2b.build_stg(net)
    stg_bar = m2b.build_stg(f_bar)
    stg_hat = m2b.build_stg(f_hat)
    assert stg_orig == stg_bar == stg_hat


@pytest.mark.parametrize(
    "preset_key",
    [
        "lambda_phage",
        "richard_comet_2010",
        "attractor_loss",
        "tonello_circuit_composition",
        "p53_mdm2",
        "th_differentiation",
        "self_loop_duality",
    ],
)
def test_faure_kaji_theorems_1_and_2_and_proposition_2(preset_key: str) -> None:
    """Verify Theorem 1 (S-symmetry bijection), Proposition 2 (attractors), and Theorem 2 (local IG)."""
    net = m2b.load_preset(preset_key)
    f_bar = m2b.asymptoticize(net)
    b_fk = m2b.convert_to_boolean(net, method="faure-kaji")

    ver = m2b.verify_conversion(net, b_fk)
    assert ver.s_symmetric
    assert ver.admissible_subgraph_isomorphic
    assert ver.full_stg_projection_homomorphism
    assert ver.attractor_surjection_holds
    assert ver.local_regulation_no_spurious
    assert ver.local_regulation_complete
    assert ver.spurious_local_edge_states == 0
    assert ver.preserves_absence_of_type1_neg

    # Contrast: Tonello is admissible-forward-invariant on Im(b_0)
    b_et = m2b.convert_to_boolean(net, method="tonello")
    ver_et = m2b.verify_conversion(net, b_et)
    assert ver_et.admissible_forward_invariant
    assert ver_et.admissible_subgraph_isomorphic
    assert ver_et.attractor_surjection_holds

    # Theorem 1 inverse debinarization recovers f_bar identically
    recovered = m2b.debinarize(b_fk)
    assert recovered.table == f_bar.table


def test_lambda_phage_paper_claims() -> None:
    """Section 3.1 (Figs. 1-3): Lambda phage attractors, stepwise self-loop, and Van Ham spurious edges."""
    net = m2b.load_preset("lambda_phage")
    f_bar = m2b.asymptoticize(net)

    # Stepwise has positive self-loop cro ->(+) cro; asymptotic does not (Fig. 2 left)
    ig_step = m2b.analyze_interactions(net)
    ig_asym = m2b.analyze_interactions(f_bar)
    step_edges = {(e.source, e.target, e.sign) for e in ig_step.global_edges}
    asym_edges = {(e.source, e.target, e.sign) for e in ig_asym.global_edges}
    assert (1, 1, 1) in step_edges
    assert (1, 1, 1) not in asym_edges

    # Multilevel attractors: stable (1,0) and 2-state cycle {(0,1), (0,2)}
    dyn_m = m2b.analyze_dynamics(f_bar)
    assert dyn_m.stable_states == ((1, 0),)
    assert len(dyn_m.cyclic_attractors) == 1
    assert dyn_m.cyclic_attractors[0].states == ((0, 1), (0, 2))

    # Faure-Kaji lifts 2-state cycle to 3-state parallel cycle {001, 010, 011}
    b_fk = m2b.convert_to_boolean(net, method="faure-kaji")
    dyn_fk = m2b.analyze_dynamics(b_fk)
    assert dyn_fk.stable_states == ((1, 0, 0),)
    assert dyn_fk.cyclic_attractors[0].states == ((0, 0, 1), (0, 1, 0), (0, 1, 1))

    # Van Ham creates spurious local edges cro1 -| cI at 011 and cro2 -> cro1 at 100 (Fig. 3 centre)
    b_vh = m2b.convert_to_boolean(net, method="van-ham")
    ig_vh = m2b.analyze_interactions(b_vh)
    # Variables are ('cI', 'cro1', 'cro2') -> indices 0, 1, 2
    assert (1, 0, -1) in ig_vh.local_graphs[(0, 1, 1)]
    assert (2, 1, 1) in ig_vh.local_graphs[(1, 0, 0)]


def test_richard_comet_counterexample_across_methods() -> None:
    """Section 3.2: Richard-Comet (2010) has 0 stable states & 0 Type-1(-) circuits; Van Ham breaks it."""
    rc = m2b.load_preset("richard_comet_2010")
    dyn_rc = m2b.analyze_dynamics(rc)
    ig_rc = m2b.analyze_interactions(rc)
    assert len(dyn_rc.stable_states) == 0
    assert len(dyn_rc.cyclic_attractors) == 1
    assert len(ig_rc.type1_negative_circuits) == 0

    for method in ("faure-kaji", "tonello"):
        bnet = m2b.convert_to_boolean(rc, method=method)
        dyn_b = m2b.analyze_dynamics(bnet)
        ig_b = m2b.analyze_interactions(bnet)
        assert bnet.n_states == 64
        assert len(dyn_b.stable_states) == 0
        assert len(dyn_b.cyclic_attractors) == 1
        assert len(ig_b.type1_negative_circuits) == 0
        assert len(ig_b.states_with_type1_negative) == 0

    # Van Ham / bioLQM introduces spurious Type-1 negative circuits at 16 of 64 states
    b_vh = m2b.convert_to_boolean(rc, method="van-ham")
    ig_vh = m2b.analyze_interactions(b_vh)
    assert len(ig_vh.states_with_type1_negative) == 16


def test_attractor_loss_under_straight_projection() -> None:
    """Non-stepwise 'straight' conversion loses the cyclic attractor {(1,1),(1,2),(2,2)}."""
    net = m2b.load_preset("attractor_loss")
    dyn_m = m2b.analyze_dynamics(net)
    assert len(dyn_m.stable_states) == 1
    assert len(dyn_m.cyclic_attractors) == 1

    b_st = m2b.convert_to_boolean(net, method="straight")
    dyn_st = m2b.analyze_dynamics(b_st)
    assert len(dyn_st.stable_states) == 1
    assert len(dyn_st.cyclic_attractors) == 0

    for method in ("faure-kaji", "tonello", "van-ham"):
        b_ok = m2b.convert_to_boolean(net, method=method)
        dyn_ok = m2b.analyze_dynamics(b_ok)
        assert len(dyn_ok.stable_states) == 1
        assert len(dyn_ok.cyclic_attractors) == 1


def test_tonello_figure_eight_circuit_composition() -> None:
    """Tonello's Corollary 2 example: no multi-node Type-1(+) in multilevel, 4-node Type-1(+) in Boolean."""
    net = m2b.load_preset("tonello_circuit_composition")
    ig_m = m2b.analyze_interactions(m2b.asymptoticize(net))
    multi_node_pos_m = [c for c in ig_m.type1_positive_circuits if len(c.nodes) > 1]
    assert len(multi_node_pos_m) == 0

    b_fk = m2b.convert_to_boolean(net, method="faure-kaji")
    ig_fk = m2b.analyze_interactions(b_fk)
    four_node_pos = [c for c in ig_fk.type1_positive_circuits if len(c.nodes) == 4]
    assert len(four_node_pos) >= 1


def test_ruet_2017_8d_antipodal_counterexample() -> None:
    """Ruet (2017) 8D Boolean benchmark: 192 fixed points, 16-state cycle, 0/256 Type-1(-) states."""
    ruet = m2b.load_preset("ruet_2017_antipodal")
    assert ruet.n_states == 256
    dyn = m2b.analyze_dynamics(ruet)
    ig = m2b.analyze_interactions(ruet)
    assert len(dyn.stable_states) == 192
    assert len(dyn.cyclic_attractors) == 1
    assert len(dyn.cyclic_attractors[0].states) == 16
    assert len(ig.states_with_type1_negative) == 0


def test_multi_digit_level_support_and_io_roundtrips(tmp_path: Path) -> None:
    """Support max_value >= 10 (overcoming 2017 Perl single-digit limit) and all file formats."""
    big = m2b.MultilevelNetwork.from_callable(
        variables=("A",),
        max_values=(10,),
        func=lambda s: (10 - s[0],),
        name="level10_osc",
    )
    tt_path = tmp_path / "big.tt"
    m2b.save_network(big, tt_path)
    big_loaded = m2b.load_network(tt_path)
    assert big_loaded.max_values == (10,)
    assert big_loaded.table == big.table

    # Roundtrip Boolean conversions through .tt, .bnet, .ginml, .zginml, .json
    b_fk = m2b.convert_to_boolean(m2b.load_preset("lambda_phage"), method="faure-kaji")
    for ext in ("tt", "bnet", "ginml", "zginml", "json"):
        out_p = tmp_path / f"phage_fk.{ext}"
        m2b.save_network(b_fk, out_p)
        reloaded = m2b.load_network(out_p)
        assert reloaded.variables == b_fk.variables
        assert reloaded.table == b_fk.table


def test_cli_subcommands_and_legacy_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from multi2boolean.cli import main

    # `compare --json`
    rc = main(["compare", "attractor_loss", "--json"])
    assert rc == 0
    cmp_data = json.loads(capsys.readouterr().out)
    assert cmp_data["methods"]["faure-kaji"]["cyclic"] == 1
    assert cmp_data["methods"]["straight"]["cyclic"] == 0

    # Legacy Perl-style invocation `multi2boolean -t input.tt`
    in_tt = REPO_ROOT / "data" / "lambda_phage.tt"
    rc2 = main(["-t", str(in_tt)])
    assert rc2 == 0
    out_tt = capsys.readouterr().out
    parsed_et = m2b.parse_tt_text(out_tt)
    expected_et = m2b.convert_to_boolean(m2b.load_preset("lambda_phage"), method="tonello")
    assert parsed_et.table == expected_et.table

    # Export .bnet via CLI
    out_bnet = tmp_path / "rc_fk.bnet"
    assert main(["convert", "richard_comet_2010", "-m", "faure-kaji", "-o", str(out_bnet)]) == 0
    assert m2b.load_network(out_bnet).n_states == 64


def test_repository_confidentiality_and_hygiene() -> None:
    """Ensure private submission correspondence markers and temp caches never enter public repo."""
    forbidden_markers = [
        "DO NOT PUBLISH",
        "Suggested reviewers",
        "@univmed.fr",
        "@mi.fu-berlin.de",
        "@ulb.ac.be",
    ]
    text_exts = {".py", ".md", ".cff", ".toml", ".yml", ".yaml", ".html", ".css", ".js", ".json", ".svg", ".tt", ".bnet"}
    for path in REPO_ROOT.rglob("*"):
        if ".git" in path.parts or path.is_dir():
            continue
        if path.name == "test_multi2boolean.py":
            continue
        if path.suffix.lower() in text_exts:
            txt = path.read_text(encoding="utf-8")
            for tok in forbidden_markers:
                assert tok not in txt, f"Forbidden marker '{tok}' leaked into {path}"
