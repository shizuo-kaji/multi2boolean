# multi2boolean — Circuit-Preserving Mapping from Multilevel to Boolean Dynamics

**Interactive Web Demo (GitHub Pages): [https://shizuo-kaji.github.io/multi2boolean/](https://shizuo-kaji.github.io/multi2boolean/)**

Companion software and interactive visualization for:

> Adrien Fauré and Shizuo Kaji, *"A circuit-preserving mapping from multilevel to Boolean dynamics"*, **Journal of Theoretical Biology** **440** (2018), 71–79. DOI: [10.1016/j.jtbi.2017.12.013](https://doi.org/10.1016/j.jtbi.2017.12.013)

Using the [Interactive Web Demo](https://shizuo-kaji.github.io/multi2boolean/), visiting researchers can compare multilevel and converted Boolean state transition graphs side by side, scrub asynchronous trajectories across $\psi$-fibers, inspect local signed interaction graphs and Type-1 functional circuits at every state, synthesize minimal Quine–McCluskey Boolean expressions (`.bnet`), and drag-and-drop their own `.tt`, `.bnet`, `.ginml`, `.zginml`, or `.json` models locally in the browser without installing anything.

![Conversion and Analysis Pipeline](docs/assets/scheme.svg)

---

## Overview & Mathematical Methods

Discrete logical models of biological regulatory networks frequently combine Boolean and multilevel variables $M = \prod_{i=1}^n \{0, 1, \dots, m_i\}$ to capture multiple expression thresholds, whereas many theoretical results and analysis packages apply strictly to Boolean networks $\mathbb{B}^l = \{0, 1\}^l$ ($l = \sum_{i=1}^n m_i$).

Van Ham's unary prefix embedding $b_0: M \hookrightarrow \mathbb{B}^l$, $(b_0)_i(k) = (1^k, 0^{m_i - k})$, provides an injective neighbour- and global-regulation-preserving representation on the admissible subset $\mathrm{Im}(b_0) \subset \mathbb{B}^l$, but leaves $\mathbb{B}^l \setminus \mathrm{Im}(b_0)$ as non-admissible states whose extension can introduce spurious local regulatory circuits.

This repository unifies four conversion schemes together with canonical multilevel representations, exact attractor and basin decomposition, signed partial-derivative interaction graphs, and Type-1 local functional circuit verification:

| Method (`--method`) | Definition on $x \in \mathbb{B}^l$ | Full $\mathbb{B}^l$ STG Homomorphism $\tilde{\psi}$ | $\mathbb{S}$-Symmetric | Attractors Preserved | Spurious Local Edges | Preserves Zero Type-1 $( - )$ Circuits |
| --- | --- | --- | --- | --- | --- | --- |
| **`faure-kaji`** (default) | $\mathbb{B}(\bar{f})_{i,j}(x) \in \{0, x_{i,j}, 1\}$ via $\psi_i(x) = \sum_j x_{i,j}$ | **Yes** ($\tilde{\psi}: \Gamma(\mathbb{B}(\bar{f})) \twoheadrightarrow \Gamma(f)$) | **Yes** ($\prod S_{m_i}$) | **Yes** (Prop. 2) | **None** ($G\mathbb{B}(\bar{f})(x) \twoheadrightarrow G\bar{f}(\psi(x))$) | **Yes** (Cor. 2) |
| **`tonello`** | $(b_0 \circ \hat{f} \circ \psi)(x)$ using stepwise $\hat{f}$ | On $\mathrm{Im}(b_0)$ | No | **Yes** | Relative to $\hat{f}$ | **Yes** |
| **`van-ham`** | $(F_{\mathrm{VH}})_{i,k}(x) = (x_{i,k-1} \land [f_i(\pi_{\mathrm{VH}}(x)) \ge k]) \lor x_{i,k+1}$ | On $\mathrm{Im}(b_0)$ | No | **Yes** | Possible outside $\mathrm{Im}(b_0)$ | **No** (e.g. 16/64 on Richard–Comet) |
| **`straight`** | $(b_0 \circ f \circ \psi)(x)$ without stepwising $f$ | No | No | **No** (can lose cyclic attractors) | Possible | Not guaranteed |

Here $\bar{f}$ and $\hat{f}$ denote the unique **asymptotic** ($\bar{f}_i(y) \in \{0, y_i, m_i\}$) and **stepwise** ($\hat{f}_i(y) \in \{y_i - 1, y_i, y_i + 1\}$) evolution functions sharing the asynchronous state transition graph $\Gamma(f)$ (Proposition 1).

---

## Curated Benchmark Models & Open Data Guarantee

All datasets in [`data/`](data/) and [`docs/data/presets.json`](docs/data/presets.json) are deterministic mathematical and logical gene regulatory network models from published literature, containing zero unpublished experimental or personal records:

| Preset Key / File | Space ($M \to \mathbb{B}^l$) | Asynchronous Attractors | Key Theoretical / Biological Feature |
| --- | --- | --- | --- |
| `lambda_phage` ([`data/lambda_phage.tt`](data/lambda_phage.tt)) | $\{0,1\}\times\{0,1,2\} \to \mathbb{B}^3$ | 1 stable `(1,0)` + 1 cyclic `{(0,1),(0,2)}` | Lysis–lysogeny switch (Thieffry & Thomas 1995); compares stepwise vs. asymptotic self-loops and Van Ham's spurious local edges at `011` and `100` (§3.1, Figs. 1–3). |
| `richard_comet_2010` ([`data/richard_comet_2010.tt`](data/richard_comet_2010.tt)) | $\{0..3\}^2 \to \mathbb{B}^6$ | 0 stable, 1 cyclic (16 → 64 states) | Richard (2010) multilevel counter-example to Thomas' local negative circuit conjecture. `faure-kaji` and `tonello` preserve **0/64** Type-1 local negative circuits; `van-ham` introduces spurious local negative circuits at **16/64** states (§3.2, Figs. 4–5). |
| `attractor_loss` ([`data/attractor_loss.tt`](data/attractor_loss.tt)) | $\{0,1,2\}^2 \to \mathbb{B}^4$ | 1 stable `(0,0)` + 1 cyclic `{(1,1),(1,2),(2,2)}` | Target jump $f(1,2)=(2,0)$ causes non-stepwise `straight` projection to leak through non-admissible states to `0000`, losing the cyclic attractor; `faure-kaji` and `tonello` preserve both attractors. |
| `tonello_circuit_composition` ([`data/tonello_circuit_composition.tt`](data/tonello_circuit_composition.tt)) | $\{0,1\}\times\{0,1,2\}\times\{0,1\} \to \mathbb{B}^4$ | 0 stable, 1 cyclic | E. Tonello's example showing two figure-eight negative 2-circuits sharing a multilevel node at `110` unfolding into a 4-node elementary Boolean positive circuit (Corollary 2 note). |
| `p53_mdm2` ([`data/p53_mdm2.tt`](data/p53_mdm2.tt)) | $\{0,1,2\}\times\{0,1\}^2 \to \mathbb{B}^4$ | 0 stable, 1 cyclic (9 states) | Mammalian DNA-damage negative-feedback oscillator (`p53`, `Mdm2c`, `Mdm2n`; adapted from Abou-Jaoudé et al. 2009) driven by a canonical Type-1 negative 3-circuit. |
| `th_differentiation` ([`data/th_differentiation.tt`](data/th_differentiation.tt)) | $\{0,1,2\}^2 \to \mathbb{B}^4$ | 3 stable `(0,0)`, `(2,0)`, `(0,2)` | Helper T-cell tristable switch (`Tbet`, `GATA3`; adapted from Mendoza 2006) illustrating Type-1 positive circuits and multi-basin asynchronous watersheds. |
| `self_loop_duality` ([`data/self_loop_duality.tt`](data/self_loop_duality.tt)) | $\{0,1,2\} \to \mathbb{B}^2$ | 1 stable `(1)` (`10`, `01` in $\mathbb{B}^2$) | Minimal negative self-loop $f(y)=2-y$ unfolding into symmetric fixed points and mutual inhibition $y_1 \dashv y_2 \dashv y_1$ (Example 4). |
| `ruet_2017_antipodal` ([`data/ruet_2017_antipodal.bnet`](data/ruet_2017_antipodal.bnet)) | $\mathbb{B}^8$ (256 states) | 192 stable + 1 cyclic (16 states) | Paul Ruet's 8-variable Boolean counter-example featuring an antipodal attractive cycle with **0/256** Type-1 local negative circuits (Ruet 2017; Fig. 6). |

---

## Installation & Command-Line Usage

Requires Python $\ge 3.10$ and `numpy`.

```bash
pip install git+https://github.com/shizuo-kaji/multi2boolean.git
```

For local development from a clone:

```bash
pip install -e ".[dev]"
pytest
```

### CLI Commands

```bash
# List all built-in regulatory network presets
multi2boolean presets

# Quantitative comparison of all 4 Booleanization methods on Richard-Comet (2010)
multi2boolean compare richard_comet_2010

# Convert a multilevel Truth Table (.tt) or GINsim (.ginml / .zginml) model to BoolNet (.bnet)
multi2boolean convert data/lambda_phage.tt --method faure-kaji -o phage_fk.bnet

# Export converted model as GINsim 2.2 XML (.ginml), zipped (.zginml), Truth Table (.tt), or JSON
multi2boolean convert data/richard_comet_2010.tt --method tonello -o richard_et.ginml

# Inspect asynchronous attractors, watersheds, and Type-1 functional circuits
multi2boolean analyze data/p53_mdm2.tt

# Legacy 2017 CLI flags remain supported (-t for Tonello, -s for Straight, -v for Van Ham)
multi2boolean data/lambda_phage.tt > out_fk.tt
multi2boolean -t data/lambda_phage.tt > out_tonello.tt

# Serve the interactive web demo locally at http://127.0.0.1:8765/
multi2boolean serve --open
```

*(Note: The original 2017 standalone Perl implementation `multi2boolean.pl` is preserved on branch [`legacy-v1`](https://github.com/shizuo-kaji/multi2boolean/tree/legacy-v1).)*

### Python API Quickstart

```python
import multi2boolean as m2b

net = m2b.load_preset("richard_comet_2010")          # or m2b.load_network("model.zginml")
bool_fk = m2b.convert_to_boolean(net, method="faure-kaji")

dyn = m2b.analyze_dynamics(bool_fk, mode="asynchronous")
ig = m2b.analyze_interactions(bool_fk)
ver = m2b.verify_conversion(net, bool_fk)

print("States:", bool_fk.n_states, "Stable:", len(dyn.stable_states), "Cyclic:", len(dyn.cyclic_attractors))
print("Type-1 negative circuit states:", len(ig.states_with_type1_negative))
print("Theorem 1 inverse de-binarization matches f_bar:", m2b.debinarize(bool_fk).table == m2b.asymptoticize(net).table)
print(m2b.format_bnet(bool_fk))
```

---

## Citation

If you use `multi2boolean` in your research, please cite:

- Adrien Fauré and Shizuo Kaji, *"A circuit-preserving mapping from multilevel to Boolean dynamics"*, **Journal of Theoretical Biology** **440** (2018), 71–79. DOI: [10.1016/j.jtbi.2017.12.013](https://doi.org/10.1016/j.jtbi.2017.12.013)

```bibtex
@article{FaureKaji2018,
  author  = {Faur{\'e}, Adrien and Kaji, Shizuo},
  title   = {A circuit-preserving mapping from multilevel to {Boolean} dynamics},
  journal = {Journal of Theoretical Biology},
  volume  = {440},
  pages   = {71--79},
  year    = {2018},
  doi     = {10.1016/j.jtbi.2017.12.013}
}
```

### Related References

- E. Tonello, *"On the conversion of multivalued to Boolean dynamics"*, *Discrete Applied Mathematics* **259** (2019), 193–204 (`doi:10.1016/j.dam.2018.10.045`, `arXiv:1703.06746`).
- A. Richard, *"Negative circuits and sustained oscillations in asynchronous automata networks"*, *Advances in Applied Mathematics* **44** (4) (2010), 378–392 (`doi:10.1016/j.aam.2009.11.011`).
- P. Ruet, *"Negative local feedbacks in Boolean networks"*, *Discrete Applied Mathematics* **221** (2017), 1–17 (`doi:10.1016/j.dam.2017.01.001`).
- G. Didier, É. Remy, and C. Chaouiya, *"Mapping multivalued onto Boolean dynamics"*, *Journal of Theoretical Biology* **270** (1) (2011), 177–184 (`doi:10.1016/j.jtbi.2010.09.017`).
- P. Van Ham, *"Kinetic logic: a Boolean approach to the analysis of complex regulatory systems"*, *Lecture Notes in Biomathematics* **29** (1979), 326–343.

---

## Acknowledgments & License

The authors thank Paul Ruet for explaining his construction in Ruet (2017), Elisa Tonello for fruitful discussions and examples on circuit composition, and Yuki Ikawa and Sergey Tishchenko for their help in the early stages of the project. Partially supported by **JST PRESTO Grant Number JPMJPR16E3**, Japan.

Consolidation and modernization of the research codebase, documentation, and interactive GitHub Pages visualization were carried out with the assistance of Google Gemini.

Released under the [MIT License](LICENSE).
