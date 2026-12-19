# Curated Regulatory Network Datasets

All datasets in this directory are deterministic mathematical and biological logical regulatory network models from published literature (100% open data; no unpublished experimental or personal records).

| File | State Space | Attractors (Asynchronous) | Key Property | Reference |
| --- | --- | --- | --- | --- |
| `lambda_phage.tt` | `{0,1} × {0,1,2}` (6 states) | 1 stable `(1,0)` + 1 cyclic `{(0,1),(0,2)}` | Stepwise vs. asymptotic self-loop; Van Ham spurious local edges vs. Fauré–Kaji preservation | Thieffry & Thomas (1995); Fauré & Kaji (2018) §3.1 |
| `richard_comet_2010.tt` | `{0..3}²` (16 states → 64 Boolean) | 0 stable, 1 cyclic (16 states) | Sustained oscillation with **0 Type-1 local negative circuits**; Fauré–Kaji & Tonello yield 6D Boolean counter-example (Van Ham introduces 16/64 spurious negative-circuit states) | Richard (2010) Ex. 6; Fauré & Kaji (2018) §3.2 |
| `attractor_loss.tt` | `{0,1,2}²` (9 states → 16 Boolean) | 1 stable `(0,0)` + 1 cyclic `{(1,1),(1,2),(2,2)}` | Demonstrates cyclic attractor loss under non-stepwise projection `b_0 ∘ f ∘ ψ` (`straight`), preserved by `faure-kaji` and `tonello` | Fauré & Kaji (2018) §4; Tonello (2019) |
| `tonello_circuit_composition.tt` | `{0,1} × {0,1,2} × {0,1}` (12 states → 16 Boolean) | 1 cyclic | Figure-eight negative circuits `g1 ↔ g2` and `g2 ↔ g3` at `110` unfold into an elementary 4-node positive circuit in the Boolean model | E. Tonello (2017); Fauré & Kaji (2018) Corollary 2 |
| `p53_mdm2.tt` | `{0,1,2} × {0,1}²` (12 states → 16 Boolean) | 0 stable, 1 cyclic (9 states) | Mammalian DNA-damage oscillator driven by a Type-1 functional negative 3-circuit `p53 →(+) Mdm2c →(+) Mdm2n →(−) p53` | Adapted from Abou-Jaoudé, Ouattara & Kaufman (2009) |
| `th_differentiation.tt` | `{0,1,2}²` (9 states → 16 Boolean) | 3 stable `(0,0)`, `(2,0)`, `(0,2)` | Tristable helper T-cell switch (`Tbet`, `GATA3`) illustrating Type-1 positive circuits and multi-basin watersheds | Adapted from Mendoza (2006) |
| `self_loop_duality.tt` | `{0,1,2}` (3 states → 4 Boolean) | 1 stable `(1)` (`10`, `01` in Boolean) | Negative self-loop `f(y) = 2 − y` unfolds into 2-node mutual inhibition `y1 ⊣ y2 ⊣ y1` | Fauré & Kaji (2018) Example 4 |
| `ruet_2017_antipodal.bnet` | `{0,1}⁸` (256 Boolean states) | 192 stable + 1 antipodal cyclic (16 states) | Ruet's 8D Boolean counter-example to Thomas' local negative circuit conjecture (0/256 Type-1 local negative circuits) | Ruet (2017); Fauré & Kaji (2018) Fig. 6 |
