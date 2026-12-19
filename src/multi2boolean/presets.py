"""Curated library of multilevel and Boolean regulatory network benchmarks."""

from __future__ import annotations

from dataclasses import dataclass

from .io import parse_bnet_text, parse_tt_text
from .models import MultilevelNetwork


@dataclass(frozen=True)
class PresetSpec:
    key: str
    title_en: str
    title_ja: str
    category: str
    summary_en: str
    summary_ja: str
    highlight_en: str
    highlight_ja: str
    reference: str
    format: str
    source_text: str


PRESET_SPECS: tuple[PresetSpec, ...] = (
    PresetSpec(
        key="lambda_phage",
        title_en="Bacteriophage λ Lysis–Lysogeny Switch",
        title_ja="λファージ 溶菌・溶原転換スイッチ",
        category="Biological Benchmark",
        summary_en=(
            "Two-gene regulatory switch (cI ∈ {0,1}, cro ∈ {0,1,2}) with a lysogenic stable state "
            "(1,0) and a lytic homeostatic cyclic attractor {(0,1), (0,2)}."
        ),
        summary_ja=(
            "cI ∈ {0,1} と cro ∈ {0,1,2} の相互抑制＋cro自己抑制モデル。溶原安定状態 (1,0) と"
            "溶菌ホメオスタシス周期アトラクタ {(0,1), (0,2)} が共存する（論文 §3.1, Table 1, Figs. 1–3）。"
        ),
        highlight_en=(
            "Stepwise table representation; compares Van Ham's spurious local edges at 011 (cro1 ⊣ cI) "
            "and 100 (cro2 → cro1) against Fauré–Kaji's exact local interaction homomorphism."
        ),
        highlight_ja=(
            "Van Ham 法では状態 011 で cro1 ⊣ cI、100 で cro2 → cro1 の偽の局所相互作用が生じるのに対し、"
            "Fauré–Kaji 法は全状態で元の局所相互作用グラフを正確に保存する。"
        ),
        reference="Thieffry & Thomas (1995) Bull. Math. Biol. 57(2), 277–297; Fauré & Kaji (2018) §3.1",
        format="tt",
        source_text="""# Stepwise truth table (Table 1 of Faure & Kaji 2018)
cI cro
00\t11
01\t02
02\t01
10\t10
11\t00
12\t01
""",
    ),
    PresetSpec(
        key="richard_comet_2010",
        title_en="Richard–Comet Multilevel Counter-Example (Thomas' Conjecture)",
        title_ja="Richard–Comet 多値反例（Thomas 局所負回路予想）",
        category="Theoretical Counter-Example",
        summary_en=(
            "Two 4-level variables (x, y ∈ {0,1,2,3}) exhibiting sustained asynchronous oscillations "
            "(zero stable states) with zero Type-1 functional negative circuits."
        ),
        summary_ja=(
            "x, y ∈ {0,1,2,3}（16状態 → ブール64状態）。安定状態を持たず持続振動するにもかかわらず、"
            "Type-1（局所）機能的負回路を1つも持たない反例（論文 §3.2, Figs. 4–5）。"
        ),
        highlight_en=(
            "Van Ham / bioLQM introduces spurious Type-1 local negative circuits at 16/64 Boolean states, "
            "destroying the counter-example; Fauré–Kaji and Tonello preserve 0/64 local negative circuits "
            "and 0 stable states, yielding a 6-variable Boolean counter-example."
        ),
        highlight_ja=(
            "Van Ham / bioLQM 変換では 64 状態中 16 状態に偽の局所負回路が発生して反例性が崩れるが、"
            "Fauré–Kaji 法および Tonello 法では全 64 状態で局所負回路 0・安定状態 0 が保たれ、"
            "6変数ブール反例が構成される。"
        ),
        reference="Richard (2010) Adv. Appl. Math. 44(4), 378–392, Example 6; Fauré & Kaji (2018) §3.2",
        format="tt",
        source_text="""x y
00\t03
01\t03
02\t03
03\t33
10\t00
11\t00
12\t03
13\t33
20\t00
21\t30
22\t33
23\t33
30\t00
31\t30
32\t30
33\t30
""",
    ),
    PresetSpec(
        key="attractor_loss",
        title_en="Cyclic Attractor Loss under Non-Stepwise Projection",
        title_ja="非段階的（Straight）変換における周期アトラクタ消失例",
        category="Conversion Pitfall",
        summary_en=(
            "Two 3-level variables (x, y ∈ {0,1,2}) with both a fixed point (0,0) and a 3-state cyclic "
            "attractor {(1,1), (1,2), (2,2)} involving a 2-level target jump f(1,2) = (2,0)."
        ),
        summary_ja=(
            "x, y ∈ {0,1,2}。安定状態 (0,0) と周期アトラクタ {(1,1), (1,2), (2,2)} を持つが、"
            "f(1,2) = (2,0) に2段階の目標値ジャンプを含む検証モデル。"
        ),
        highlight_en=(
            "Naive projection b_0 ∘ f ∘ ψ ('Straight') allows asynchronous escape through non-admissible "
            "states 1111 → 0111 → 0101 → 1101 → 0000, losing the cyclic attractor completely! "
            "Both Fauré–Kaji (7-state parallel cycle) and Tonello (3-state admissible cycle) preserve it."
        ),
        highlight_ja=(
            "単純射影 b_0 ∘ f ∘ ψ（Straight 法）では非許容状態 0111 → 0101 → 1101 を経由して軌道が"
            "0000 へ流出し周期アトラクタが消失する。一方 Fauré–Kaji 法と Tonello 法は両アトラクタを厳密に保存する。"
        ),
        reference="Fauré & Kaji (2018) §4; Tonello (2019) Discrete Appl. Math. 259, 193–204",
        format="tt",
        source_text="""x y
00\t00
01\t00
02\t00
10\t00
11\t12
12\t20
20\t00
21\t00
22\t02
""",
    ),
    PresetSpec(
        key="tonello_circuit_composition",
        title_en="Figure-Eight Negative Circuits Unfolding into a Boolean Positive Circuit",
        title_ja="8の字型2重負回路の合成によるブール正回路の出現（Tonello の例）",
        category="Circuit Theory",
        summary_en=(
            "Three-gene network (g1 ∈ {0,1}, g2 ∈ {0,1,2}, g3 ∈ {0,1}) constructed by E. Tonello to "
            "illustrate why the converse of Corollary 2 requires care."
        ),
        summary_ja=(
            "E. Tonello による Corollary 2 逆方向の反例（g1 ∈ {0,1}, g2 ∈ {0,1,2}, g3 ∈ {0,1}）。"
            "元の多値モデルには複数変数にまたがる初等的な局所正回路が存在しない。"
        ),
        highlight_en=(
            "At multilevel state 110, Gf(110) consists of two negative 2-circuits g1 ↔ g2 and g2 ↔ g3 "
            "sharing g2. Splitting g2 into (g2_1, g2_2) unfolds their figure-eight composition into "
            "a 4-node elementary positive circuit in the Boolean network."
        ),
        highlight_ja=(
            "多値状態 110 の局所グラフは g2 を共有する2つの負回路 g1 ↔ g2 と g2 ↔ g3（8の字）のみだが、"
            "g2 を (g2_1, g2_2) に二値分割すると4頂点の初等的局所正回路へ展開される。"
        ),
        reference="E. Tonello (personal communication, 2017); Fauré & Kaji (2018) Corollary 2 & Acknowledgements",
        format="tt",
        source_text="""g1 g2 g3
000\t100
001\t100
010\t100
011\t100
020\t010
021\t110
100\t111
101\t111
110\t110
111\t120
120\t010
121\t120
""",
    ),
    PresetSpec(
        key="p53_mdm2",
        title_en="p53–Mdm2 DNA-Damage Negative-Feedback Oscillator",
        title_ja="p53–Mdm2 DNA損傷応答・負フィードバック振動回路",
        category="Biological Benchmark",
        summary_en=(
            "Three-component mammalian DNA-damage core (p53 ∈ {0,1,2}, Mdm2_cyt ∈ {0,1}, Mdm2_nuc ∈ {0,1}) "
            "driven by a canonical Type-1 functional negative 3-circuit."
        ),
        summary_ja=(
            "DNA損傷時の腫瘍抑制因子 p53 ∈ {0,1,2} と細胞質・核内 Mdm2 ∈ {0,1} の論理モデル。"
            "高閾値 p53 が細胞質 Mdm2 を誘導し、核移行した Mdm2 が p53 を分解する。"
        ),
        highlight_en=(
            "Contrasts directly with Richard–Comet: here sustained oscillations (unique 9-state cyclic "
            "attractor, 0 stable states) ARE driven by a Type-1 negative circuit "
            "p53 →(+) Mdm2_cyt →(+) Mdm2_nuc →(−) p53, preserved across Booleanization."
        ),
        highlight_ja=(
            "Richard–Comet 反例との対比モデル：こちらは古典的 Thomas 則に従い、"
            "Type-1 局所負回路 p53 →(+) Mdm2_cyt →(+) Mdm2_nuc →(−) p53 によって一意の周期アトラクタが生じる。"
        ),
        reference="Adapted from Abou-Jaoudé, Ouattara & Kaufman (2009) J. Theor. Biol. 258(4), 561–577",
        format="tt",
        source_text="""p53 Mdm2c Mdm2n
000\t200
001\t000
010\t201
011\t001
100\t200
101\t000
110\t201
111\t001
200\t210
201\t010
210\t211
211\t011
""",
    ),
    PresetSpec(
        key="th_differentiation",
        title_en="Th1 / Th2 Helper T-Cell Tristable Differentiation Switch",
        title_ja="Th1 / Th2 ヘルパーT細胞分化 3安定トグルスイッチ",
        category="Biological Benchmark",
        summary_en=(
            "Master transcription factors Tbet ∈ {0,1,2} and GATA3 ∈ {0,1,2} with mutual inhibition "
            "and threshold-dependent auto-activation, producing Th0, Th1, and Th2 cell-fate attractors."
        ),
        summary_ja=(
            "免疫細胞分化を制御する転写因子 Tbet ∈ {0,1,2} と GATA3 ∈ {0,1,2} の相互抑制＋自己活性化モデル。"
            "未分化 Th0 (0,0)、Th1 (2,0)、Th2 (0,2) の3安定状態と分水嶺（watershed）を形成する。"
        ),
        highlight_en=(
            "Illustrates Thomas' first rule (multistability requires Type-1 functional positive circuits) "
            "and asynchronous basin watersheds where intermediate states can commit to multiple fates."
        ),
        highlight_ja=(
            "Thomas の第1法則（多重安定性と Type-1 機能的正回路の対応）および非同期更新順序によって"
            "複数の細胞運命へ分岐しうる分水嶺状態（watershed）を視覚的に確認できる。"
        ),
        reference="Adapted from Mendoza (2006) BioSystems 84(2), 101–114; Remy, Ruet & Thieffry (2008)",
        format="tt",
        source_text="""Tbet GATA3
00\t00
01\t02
02\t02
10\t20
11\t00
12\t02
20\t20
21\t20
22\t00
""",
    ),
    PresetSpec(
        key="self_loop_duality",
        title_en="Negative Self-Loop Unfolding (Example 4: f(y) = 2 − y)",
        title_ja="負の自己ループの二値展開と対称安定点（論文 Example 4）",
        category="Circuit Theory",
        summary_en=(
            "Minimal 1-variable 3-level system y ∈ {0,1,2} with f(y) = 2 − y: 0 → 1 ← 2 converges "
            "to unique stable state y = 1."
        ),
        summary_ja=(
            "1変数3値モデル f(y) = 2 − y（0 → 1 ← 2）。単一の安定点 y = 1 と負の自己ループのみを持つ"
            "最小モデル（論文 §2.2 Example 4）。"
        ),
        highlight_en=(
            "Under Fauré–Kaji B(f), y = 1 splits into two symmetric Boolean fixed points 10 and 01, "
            "and the negative self-loop unfolds into mutual inhibition y1 ⊣ y2 ⊣ y1 (a 2-node positive circuit)."
        ),
        highlight_ja=(
            "Fauré–Kaji 二値化では安定点 y = 1 が対称な2つのブール安定点 10, 01 に分裂し、"
            "負の自己ループが2頂点の相互抑制正回路 y1 ⊣ y2 ⊣ y1 として展開される様子が直観的に分かる。"
        ),
        reference="Fauré & Kaji (2018) J. Theor. Biol. 440, 71–79, Example 4",
        format="tt",
        source_text="""y
0\t2
1\t1
2\t0
""",
    ),
    PresetSpec(
        key="ruet_2017_antipodal",
        title_en="Ruet's 8-Variable Boolean Antipodal Attractive Cycle",
        title_ja="Ruet の 8変数ブール対蹠アトラクティブ周期反例",
        category="Theoretical Counter-Example",
        summary_en=(
            "Paul Ruet's 8-dimensional Boolean network (256 states) possessing a 16-state antipodal "
            "attractive cycle, 192 stable states, and zero Type-1 functional negative circuits."
        ),
        summary_ja=(
            "Paul Ruet (2017) による8変数ブール反例（256状態）。16状態の対蹠的アトラクティブ周期軌道と"
            "192個の安定状態を持ち、全256状態で Type-1 局所負回路を1つも持たない（論文 Fig. 6）。"
        ),
        highlight_en=(
            "Included as a native Boolean benchmark to compare Ruet's 8D attractive-cycle construction "
            "(192 fixed points + 1 cycle) against Fauré–Kaji's 6D binarized Richard–Comet construction "
            "(0 fixed points, 64 states)."
        ),
        highlight_ja=(
            "Ruet の8次元構成（256状態・安定点192個＋16状態魅力サイクル）と、Fauré–Kaji 法による"
            "6次元構成（64状態・安定点0個）を直接比較できるブール基準モデル。"
        ),
        reference="Ruet (2017) Discrete Appl. Math. 221, 1–17; Fauré & Kaji (2018) Fig. 6",
        format="bnet",
        source_text="""# Ruet (2017) 8-variable Boolean counter-example (exact minimal DNF of RuetAntipodalNoLocalNegative.zginml)
targets, factors
x1, (x1 & !x6) | (x1 & !x5) | (x1 & x2 & !x8) | (x1 & x3 & !x4) | (x1 & !x2 & !x7) | (x1 & !x3 & !x7) | (x1 & !x2 & !x3) | (x2 & !x3 & !x4 & !x5 & !x6 & !x7) | (!x2 & x3 & !x5 & !x6 & !x7 & !x8) | (!x2 & !x3 & !x4 & !x5 & !x6 & !x8)
x2, (x2 & !x7) | (x2 & !x6) | (x1 & x2 & x3) | (x2 & x4 & !x5) | (x2 & !x3 & !x4) | (x2 & !x3 & !x8) | (x2 & !x4 & !x8) | (x1 & !x3 & x4 & !x6 & !x7 & !x8) | (x1 & !x3 & !x4 & !x5 & !x6 & !x7) | (x3 & !x4 & !x5 & !x6 & !x7 & !x8)
x3, (x3 & !x7) | (x3 & !x8) | (x1 & x3 & !x5) | (x1 & x3 & !x4) | (x2 & x3 & x4) | (x3 & x5 & !x6) | (x3 & !x4 & !x5) | (x1 & x2 & !x4 & x5 & !x7 & !x8) | (x1 & x4 & !x5 & !x6 & !x7 & !x8) | (x2 & !x4 & !x5 & !x6 & !x7 & !x8)
x4, (x1 & x4) | (x4 & !x8) | (x2 & x4 & !x5) | (x2 & x4 & !x6) | (x3 & x4 & x5) | (x4 & x6 & !x7) | (x4 & !x5 & !x6) | (x1 & x2 & x3 & !x5 & x6 & !x8) | (x1 & x2 & x5 & !x6 & !x7 & !x8) | (x1 & x3 & !x5 & !x6 & !x7 & !x8)
x5, (x1 & x5) | (x2 & x5) | (x3 & x5 & !x6) | (x3 & x5 & !x7) | (x4 & x5 & x6) | (x5 & x7 & !x8) | (x5 & !x6 & !x7) | (x1 & x2 & x3 & x4 & !x6 & x7) | (x1 & x2 & x3 & x6 & !x7 & !x8) | (x1 & x2 & x4 & !x6 & !x7 & !x8)
x6, (x2 & x6) | (x3 & x6) | (x1 & x6 & x8) | (x4 & x6 & !x8) | (x4 & x6 & !x7) | (x5 & x6 & x7) | (x6 & !x7 & !x8) | (x1 & x2 & x3 & x4 & x7 & !x8) | (x1 & x2 & x3 & x5 & !x7 & !x8) | (x2 & x3 & x4 & x5 & !x7 & x8)
x7, (x3 & x7) | (x4 & x7) | (x1 & x5 & x7) | (x1 & x7 & !x8) | (!x1 & x2 & x7) | (x5 & x7 & !x8) | (x6 & x7 & x8) | (x1 & x2 & x3 & x4 & x5 & x8) | (x1 & x2 & x3 & x4 & x6 & !x8) | (!x1 & x3 & x4 & x5 & x6 & !x8)
x8, (x4 & x8) | (x5 & x8) | (x1 & x2 & x8) | (x1 & x6 & x8) | (x2 & x6 & x8) | (!x2 & x3 & x8) | (!x1 & x7 & x8) | (x1 & x2 & x3 & x4 & x5 & x7) | (x1 & !x2 & x4 & x5 & x6 & x7) | (!x1 & x2 & x3 & x4 & x5 & x6)
""",
    ),
)

PRESET_MAP: dict[str, PresetSpec] = {p.key: p for p in PRESET_SPECS}


def list_presets() -> tuple[PresetSpec, ...]:
    return PRESET_SPECS


def load_preset(key: str) -> MultilevelNetwork:
    if key not in PRESET_MAP:
        valid = ", ".join(PRESET_MAP.keys())
        raise KeyError(f"Unknown preset '{key}'. Available presets: {valid}")
    spec = PRESET_MAP[key]
    if spec.format == "bnet":
        net = parse_bnet_text(spec.source_text, name=spec.key)
    else:
        net = parse_tt_text(spec.source_text, name=spec.key)
    net.description = spec.summary_en
    net.reference = spec.reference
    return net
