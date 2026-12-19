/**
 * Main interactive controller for the multi2boolean GitHub Pages web demo.
 */

import {
  analyzeDynamics,
  analyzeInteractions,
  canonicalizeNetwork,
  convertToBoolean,
  createNetwork,
  exportBnet,
  exportGinml,
  exportJSON,
  exportTT,
  extractGinmlFromZip,
  formatState,
  generateSyntheticModel,
  hammingProject,
  parseAnyNetworkText,
  simulateWalk,
  stateToIndex,
  synthesizeBooleanFormulas,
  vanHamEncode,
  verifyConversion,
} from "./engine.js";
import { I18N } from "./i18n.js";
import { drawIGCanvas, drawSTGCanvas, drawTimelineCanvas } from "./render.js";

const state = {
  lang: "ja",
  presets: [],
  activePresetKey: "lambda_phage",
  customMeta: null,
  rawMultiNet: null,
  multiNet: null,
  boolNet: null,
  method: "faure-kaji",
  updateMode: "asynchronous",
  canonicalMode: "asymptotic",
  igScope: "local",
  admissibleCare: false,

  dynMulti: null,
  igMulti: null,
  dynBool: null,
  igBool: null,

  selectedMultiIdx: 0,
  selectedBoolIdx: 0,

  walkSeed: 17,
  walkHorizon: 18,
  boolWalk: [0],
  activeStep: 0,
  playing: false,
  playSpeedMs: 550,
  playTimer: null,

  multiHits: [],
  boolHits: [],
  timelineScrubber: null,
};

function t(key) {
  return I18N[state.lang][key] || I18N.en[key] || key;
}

function renderLatex(el, tex, displayMode = false) {
  if (window.katex) {
    window.katex.render(tex, el, { throwOnError: false, displayMode });
  } else {
    el.textContent = tex;
  }
}

function renderAllStaticMath() {
  if (!window.katex) return;
  document.querySelectorAll("[data-tex]").forEach((el) => {
    const tex = el.getAttribute("data-tex");
    const disp = el.getAttribute("data-display") === "true";
    renderLatex(el, tex, disp);
  });
}

function applyTranslations() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (I18N[state.lang][key]) {
      el.textContent = I18N[state.lang][key];
    }
  });
  // Refresh preset selector titles
  const sel = document.getElementById("preset-select");
  for (const opt of sel.options) {
    const p = state.presets.find((x) => x.key === opt.value);
    if (p) {
      opt.textContent = state.lang === "ja" ? p.title_ja : p.title_en;
    } else if (opt.value === "__custom__" && state.customMeta) {
      opt.textContent = `[Custom] ${state.customMeta.name}`;
    }
  }
  updatePlayButtonLabel();
  refreshBannerAndTables();
  redrawActiveCanvases();
}

function recomputeAll(resetSelection = false) {
  if (!state.rawMultiNet) return;
  state.multiNet = canonicalizeNetwork(state.rawMultiNet, state.canonicalMode);
  state.boolNet = convertToBoolean(state.rawMultiNet, state.method);

  state.dynMulti = analyzeDynamics(state.multiNet, state.updateMode);
  state.igMulti = analyzeInteractions(state.multiNet);
  state.dynBool = analyzeDynamics(state.boolNet, state.updateMode);
  state.igBool = analyzeInteractions(state.boolNet);

  if (resetSelection || state.selectedBoolIdx >= state.boolNet.nStates) {
    // Pick an informative initial state (e.g. non-fixed or high threshold)
    let initBool = 0;
    for (let u = 0; u < state.boolNet.nStates; u++) {
      if (state.dynBool.adj[u].length > 0) {
        initBool = u;
        break;
      }
    }
    state.selectedBoolIdx = initBool;
  }
  syncMultiFromBool();
  rebuildWalk(state.selectedBoolIdx);
  populateStateSelector();
  refreshBannerAndTables();
  redrawActiveCanvases();
}

function syncMultiFromBool() {
  if (state.rawMultiNet.isBoolean && !state.rawMultiNet.groups) {
    state.selectedMultiIdx = Math.min(state.selectedBoolIdx, state.multiNet.nStates - 1);
    return;
  }
  const y = hammingProject(state.boolNet.states[state.selectedBoolIdx], state.multiNet.maxValues);
  state.selectedMultiIdx = stateToIndex(y, state.multiNet.strides);
}

function selectMultiState(mIdx) {
  state.selectedMultiIdx = Math.max(0, Math.min(state.multiNet.nStates - 1, mIdx));
  if (state.rawMultiNet.isBoolean) {
    state.selectedBoolIdx = state.selectedMultiIdx;
  } else {
    const enc = vanHamEncode(state.multiNet.states[state.selectedMultiIdx], state.multiNet.maxValues);
    state.selectedBoolIdx = stateToIndex(enc, state.boolNet.strides);
  }
  rebuildWalk(state.selectedBoolIdx);
  syncStateDropdown();
  updateInspectorAndCircuits();
  redrawActiveCanvases();
}

function selectBoolState(bIdx, keepWalk = false) {
  state.selectedBoolIdx = Math.max(0, Math.min(state.boolNet.nStates - 1, bIdx));
  syncMultiFromBool();
  if (!keepWalk) {
    rebuildWalk(state.selectedBoolIdx);
  }
  syncStateDropdown();
  updateInspectorAndCircuits();
  redrawActiveCanvases();
}

function rebuildWalk(startBoolIdx) {
  state.boolWalk = simulateWalk(
    state.boolNet,
    state.dynBool,
    startBoolIdx,
    state.walkHorizon,
    state.walkSeed
  );
  state.activeStep = 0;
}

function populateStateSelector() {
  const sel = document.getElementById("ig-state-select");
  if (!sel) return;
  sel.innerHTML = "";
  for (let i = 0; i < state.boolNet.nStates; i++) {
    const opt = document.createElement("option");
    opt.value = String(i);
    const bStr = formatState(state.boolNet.states[i], state.boolNet.maxValues);
    const y = hammingProject(state.boolNet.states[i], state.multiNet.maxValues);
    const mStr = formatState(y, state.multiNet.maxValues);
    const adm = !state.boolNet.admissibleMask || state.boolNet.admissibleMask[i] ? "" : " (non-adm)";
    opt.textContent = `x = ${bStr}  [ψ=${mStr}]${adm}`;
    sel.appendChild(opt);
  }
  syncStateDropdown();
}

function syncStateDropdown() {
  const sel = document.getElementById("ig-state-select");
  if (sel) sel.value = String(state.selectedBoolIdx);
}

function getCurrentFiberSet() {
  const set = new Set();
  if (state.rawMultiNet.isBoolean) {
    set.add(state.selectedBoolIdx);
    return set;
  }
  const targetY = state.multiNet.states[state.selectedMultiIdx];
  for (let bIdx = 0; bIdx < state.boolNet.nStates; bIdx++) {
    const y = hammingProject(state.boolNet.states[bIdx], state.multiNet.maxValues);
    let eq = true;
    for (let k = 0; k < y.length; k++) {
      if (y[k] !== targetY[k]) {
        eq = false;
        break;
      }
    }
    if (eq) set.add(bIdx);
  }
  return set;
}

function refreshBannerAndTables() {
  if (!state.multiNet || !state.boolNet) return;

  const preset = state.presets.find((p) => p.key === state.activePresetKey);
  const titleEl = document.getElementById("preset-title");
  const catEl = document.getElementById("preset-category");
  const diagEl = document.getElementById("preset-diagnostic");
  const descEl = document.getElementById("preset-desc");
  const hiEl = document.getElementById("preset-highlight");

  if (preset) {
    titleEl.textContent = state.lang === "ja" ? preset.title_ja : preset.title_en;
    catEl.textContent = preset.category;
    descEl.textContent = state.lang === "ja" ? preset.summary_ja : preset.summary_en;
    hiEl.textContent = state.lang === "ja" ? preset.highlight_ja : preset.highlight_en;
    hiEl.style.display = "block";
  } else if (state.customMeta) {
    titleEl.textContent = state.customMeta.name;
    catEl.textContent = state.lang === "ja" ? "カスタム／生成モデル" : "Custom / Generated";
    descEl.textContent = state.customMeta.summary;
    hiEl.style.display = "none";
  }

  const isCounterBool =
    (state.dynBool.stableCount === 0 || state.dynBool.cyclicCount > 0) &&
    state.igBool.statesWithType1Neg === 0;
  if (isCounterBool) {
    diagEl.style.display = "inline-flex";
    diagEl.className = "badge badge-counter";
    diagEl.textContent =
      state.lang === "ja"
        ? "Thomas 局所負回路予想のブール反例 (局所負回路 0)"
        : "Counter-Example to Thomas' Local (−) Conjecture";
  } else if (
    state.igMulti.statesWithType1Neg === 0 &&
    state.igBool.statesWithType1Neg > 0
  ) {
    diagEl.style.display = "inline-flex";
    diagEl.className = "badge badge-warn";
    diagEl.textContent =
      state.lang === "ja"
        ? `偽の Type-1 負回路が発生 (${state.igBool.statesWithType1Neg}/${state.boolNet.nStates} 状態)`
        : `Spurious Type-1 (−) Circuits (${state.igBool.statesWithType1Neg}/${state.boolNet.nStates} states)`;
  } else {
    diagEl.style.display = "none";
  }

  // KPI boxes
  const dimsStr = state.multiNet.maxValues.map((m) => `{0..${m}}`).join("×");
  document.getElementById("kpi-multi").textContent = `${state.multiNet.nStates} (${dimsStr})`;
  document.getElementById("kpi-bool").textContent = `${state.boolNet.nStates} (B^${state.boolNet.nVars})`;
  document.getElementById("kpi-attr").textContent =
    `${state.dynMulti.stableCount}/${state.dynMulti.cyclicCount} → ${state.dynBool.stableCount}/${state.dynBool.cyclicCount}`;
  document.getElementById("kpi-type1").textContent =
    `${state.igMulti.statesWithType1Neg}/${state.multiNet.nStates} → ${state.igBool.statesWithType1Neg}/${state.boolNet.nStates}`;

  const ruetNote = document.getElementById("ruet-note");
  if (ruetNote) {
    ruetNote.style.display = state.boolNet.nStates > 64 ? "block" : "none";
  }

  updateInspectorAndCircuits();
  renderComparisonTable();
  renderFormulaTable();
}

function formatRoleBadge(dyn, idx) {
  const r = dyn.stateRole[idx];
  if (r >= 0) {
    const a = dyn.attractors[r];
    if (a.kind === "stable") {
      return state.lang === "ja" ? `安定状態 #${r + 1}` : `Stable State #${r + 1}`;
    }
    return state.lang === "ja"
      ? `周期アトラクタ #${r + 1} (${a.states.length} 状態)`
      : `Cyclic Attractor #${r + 1} (${a.states.length} states)`;
  }
  const basins = dyn.stateBasins[idx];
  if (basins.length > 1) {
    return state.lang === "ja"
      ? `分水嶺 (${basins.length} 個のアトラクタへ到達可能)`
      : `Watershed (reaches ${basins.length} attractors)`;
  }
  if (basins.length === 1) {
    return state.lang === "ja"
      ? `アトラクタ #${basins[0] + 1} の純吸引域`
      : `Strict basin of Attractor #${basins[0] + 1}`;
  }
  return "-";
}

function updateInspectorAndCircuits() {
  if (!state.multiNet || !state.boolNet) return;
  const mIdx = state.selectedMultiIdx;
  const bIdx = state.selectedBoolIdx;

  const yStr = formatState(state.multiNet.states[mIdx], state.multiNet.maxValues);
  const fyStr = formatState(state.multiNet.table[mIdx], state.multiNet.maxValues);
  const xStr = formatState(state.boolNet.states[bIdx], state.boolNet.maxValues);
  const fxStr = formatState(state.boolNet.table[bIdx], state.boolNet.maxValues);
  const isAdm = !state.boolNet.admissibleMask || state.boolNet.admissibleMask[bIdx] === 1;

  document.getElementById("insp-multi-state").textContent = `${yStr}  →  f(y) = ${fyStr}`;
  document.getElementById("insp-bool-state").textContent =
    `${xStr}  →  F(x) = ${fxStr}  ${isAdm ? "[∈ Im b₀]" : "[∉ Im b₀]"}`;
  document.getElementById("insp-multi-role").textContent = formatRoleBadge(state.dynMulti, mIdx);
  document.getElementById("insp-bool-role").textContent = formatRoleBadge(state.dynBool, bIdx);

  renderCircuitList("circuits-multi-list", state.multiNet, state.igMulti, true);
  renderCircuitList("circuits-bool-list", state.boolNet, state.igBool, false);
}

function renderCircuitList(containerId, net, ig, isMulti) {
  const ul = document.getElementById(containerId);
  if (!ul) return;
  ul.innerHTML = "";
  if (ig.circuits.length === 0) {
    const li = document.createElement("li");
    li.textContent = state.lang === "ja" ? "初等回路なし" : "No elementary circuits";
    ul.appendChild(li);
    return;
  }

  const sorted = [...ig.circuits].sort(
    (a, b) => b.functionalStates.length - a.functionalStates.length || a.nodes.length - b.nodes.length
  );
  for (const c of sorted.slice(0, 24)) {
    const li = document.createElement("li");
    const chain = c.nodes
      .map((nIdx, k) => `${net.variables[nIdx]} ${c.edgeSigns[k] > 0 ? "→(+)" : "→(−)"} `)
      .join("") + net.variables[c.nodes[0]];

    const left = document.createElement("span");
    left.className = "mono";
    left.textContent = chain;

    const right = document.createElement("span");
    const sgnLabel = c.sign > 0 ? "+" : "−";
    if (c.functionalStates.length > 0) {
      right.className = `badge ${c.sign > 0 ? "badge-ok" : "badge-warn"}`;
      right.style.cursor = "pointer";
      const exSt = formatState(net.states[c.functionalStates[0]], net.maxValues);
      right.textContent = `Type-1 (${sgnLabel}) @ ${exSt} (${c.functionalStates.length})`;
      right.title =
        state.lang === "ja"
          ? "クリックしてこの機能回路が活性な状態へ移動"
          : "Click to inspect witness state in Local Graph view";
      right.addEventListener("click", () => {
        state.igScope = "local";
        const scopeSel = document.getElementById("ig-scope-select");
        if (scopeSel) scopeSel.value = "local";
        if (isMulti) selectMultiState(c.functionalStates[0]);
        else selectBoolState(c.functionalStates[0]);
      });
    } else {
      right.className = "badge badge-cat";
      right.textContent = `Global only (${sgnLabel})`;
    }
    li.append(left, right);
    ul.appendChild(li);
  }
}

function renderComparisonTable() {
  const tbody = document.getElementById("cmp-tbody");
  if (!tbody) return;
  tbody.innerHTML = "";

  const fBar = canonicalizeNetwork(state.rawMultiNet, "asymptotic");
  const dynBar = analyzeDynamics(fBar, state.updateMode);
  const igBar = analyzeInteractions(fBar);

  const methodSpecs = [
    ["faure-kaji", t("methodFK")],
    ["tonello", t("methodET")],
    ["van-ham", t("methodVH")],
    ["straight", t("methodST")],
  ];

  const yesTxt = state.lang === "ja" ? "成立" : "YES";
  const noTxt = state.lang === "ja" ? "不成立" : "NO";

  for (const [mKey, mLabel] of methodSpecs) {
    const bNet =
      mKey === state.method ? state.boolNet : convertToBoolean(state.rawMultiNet, mKey);
    const dB =
      mKey === state.method ? state.dynBool : analyzeDynamics(bNet, state.updateMode);
    const iB = mKey === state.method ? state.igBool : analyzeInteractions(bNet);
    const ver = verifyConversion(fBar, bNet, dynBar, igBar, dB, iB);

    const tr = document.createElement("tr");
    if (mKey === state.method) tr.className = "active-row";
    tr.style.cursor = "pointer";
    tr.addEventListener("click", () => {
      state.method = mKey;
      document.getElementById("method-select").value = mKey;
      recomputeAll(false);
    });

    const locText = ver.noSpuriousLocal
      ? `<span class="cell-yes">${yesTxt} (0)</span>`
      : `<span class="cell-no">${noTxt} (${ver.spuriousStates})</span>`;

    const negWarn =
      igBar.statesWithType1Neg === 0 && ver.type1NegStates > 0
        ? "cell-no"
        : "mono";

    tr.innerHTML = `
      <td><strong>${mLabel}</strong></td>
      <td>${bNet.nStates}</td>
      <td>${dB.nEdges}</td>
      <td>${dB.stableCount} / ${dB.cyclicCount}</td>
      <td class="${ver.sSymmetric ? "cell-yes" : "cell-neutral"}">${ver.sSymmetric ? yesTxt : noTxt}</td>
      <td class="${ver.fullStgHom ? "cell-yes" : "cell-neutral"}">${ver.fullStgHom ? yesTxt : noTxt}</td>
      <td class="${ver.attrOk ? "cell-yes" : "cell-no"}">${ver.attrOk ? yesTxt : noTxt}</td>
      <td>${locText}</td>
      <td class="${negWarn}">${ver.type1NegStates} / ${bNet.nStates}</td>
    `;
    tbody.appendChild(tr);
  }
}

function renderFormulaTable() {
  const tbody = document.getElementById("formula-tbody");
  if (!tbody || !state.boolNet) return;
  tbody.innerHTML = "";

  if (state.boolNet.nVars > 8) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td colspan="3">(${state.boolNet.nVars} variables — export .bnet in the I/O tab)</td>`;
    tbody.appendChild(tr);
    return;
  }

  const formulas = synthesizeBooleanFormulas(state.boolNet, state.admissibleCare);
  for (const f of formulas) {
    const tr = document.createElement("tr");
    const tdVar = document.createElement("td");
    tdVar.className = "mono";
    tdVar.innerHTML = `<strong>${f.variable}</strong>`;

    const tdTex = document.createElement("td");
    renderLatex(tdTex, f.latex, false);

    const tdBnet = document.createElement("td");
    tdBnet.className = "mono";
    tdBnet.textContent = f.bnet;

    tr.append(tdVar, tdTex, tdBnet);
    tbody.appendChild(tr);
  }
}

function redrawActiveCanvases() {
  if (!state.multiNet || !state.boolNet) return;

  const activeTab = document.querySelector(".tab-panel.active")?.id;

  if (activeTab === "panel-stg") {
    const fiberSet = getCurrentFiberSet();
    const boolEdge =
      state.activeStep > 0 && state.activeStep < state.boolWalk.length
        ? [state.boolWalk[state.activeStep - 1], state.boolWalk[state.activeStep]]
        : null;
    const multiEdge =
      boolEdge && !state.rawMultiNet.isBoolean
        ? [
            stateToIndex(
              hammingProject(state.boolNet.states[boolEdge[0]], state.multiNet.maxValues),
              state.multiNet.strides
            ),
            stateToIndex(
              hammingProject(state.boolNet.states[boolEdge[1]], state.multiNet.maxValues),
              state.multiNet.strides
            ),
          ]
        : boolEdge;

    const multiRes = drawSTGCanvas(
      document.getElementById("canvas-stg-multi"),
      state.multiNet,
      state.dynMulti,
      {
        selectedIdx: state.selectedMultiIdx,
        walkEdge: multiEdge,
      }
    );
    state.multiHits = multiRes.hitNodes;

    const boolRes = drawSTGCanvas(
      document.getElementById("canvas-stg-bool"),
      state.boolNet,
      state.dynBool,
      {
        parentMultiNet: state.rawMultiNet.isBoolean ? null : state.multiNet,
        selectedIdx: state.selectedBoolIdx,
        selectedMultiIdx: state.selectedMultiIdx,
        highlightedFiberSet: fiberSet,
        walkEdge: boolEdge,
      }
    );
    state.boolHits = boolRes.hitNodes;

    state.timelineScrubber = drawTimelineCanvas(
      document.getElementById("canvas-timeline"),
      state.multiNet,
      state.boolNet,
      state.boolWalk,
      state.activeStep
    );
  } else if (activeTab === "panel-ig") {
    const mEdges =
      state.igScope === "global"
        ? state.igMulti.globalEdges
        : state.igMulti.localGraphs[state.selectedMultiIdx];
    const mHot =
      state.igScope === "local"
        ? state.igMulti.localType1Edges[state.selectedMultiIdx]
        : new Set();

    const bEdges =
      state.igScope === "global"
        ? state.igBool.globalEdges
        : state.igBool.localGraphs[state.selectedBoolIdx];
    const bHot =
      state.igScope === "local"
        ? state.igBool.localType1Edges[state.selectedBoolIdx]
        : new Set();

    drawIGCanvas(document.getElementById("canvas-ig-multi"), state.multiNet, mEdges, mHot);
    drawIGCanvas(document.getElementById("canvas-ig-bool"), state.boolNet, bEdges, bHot);
  }
}

function loadPresetByKey(key) {
  const p = state.presets.find((x) => x.key === key);
  if (!p) return;
  state.activePresetKey = key;
  state.customMeta = null;
  state.rawMultiNet = createNetwork({
    variables: p.variables,
    maxValues: p.max_values,
    table: p.table,
    name: p.key,
  });
  document.getElementById("custom-editor").value = p.source_text;
  recomputeAll(true);
}

function loadCustomNetwork(net, sourceText, summaryText) {
  state.activePresetKey = "__custom__";
  state.customMeta = {
    name: net.name || "custom_model",
    summary:
      summaryText ||
      `${net.variables.join(", ")} (${net.nStates} states, max=[${net.maxValues.join(",")}])`,
  };
  const sel = document.getElementById("preset-select");
  let customOpt = Array.from(sel.options).find((o) => o.value === "__custom__");
  if (!customOpt) {
    customOpt = document.createElement("option");
    customOpt.value = "__custom__";
    sel.appendChild(customOpt);
  }
  customOpt.textContent = `[Custom] ${state.customMeta.name}`;
  sel.value = "__custom__";

  state.rawMultiNet = net;
  if (sourceText) {
    document.getElementById("custom-editor").value = sourceText;
  }
  recomputeAll(true);
}

function updatePlayButtonLabel() {
  const btn = document.getElementById("btn-play");
  if (btn) btn.textContent = state.playing ? t("btnPause") : t("btnPlay");
}

function stopPlayback() {
  state.playing = false;
  if (state.playTimer) {
    clearInterval(state.playTimer);
    state.playTimer = null;
  }
  updatePlayButtonLabel();
}

function togglePlayback() {
  if (state.playing) {
    stopPlayback();
    return;
  }
  state.playing = true;
  updatePlayButtonLabel();
  state.playTimer = setInterval(() => {
    if (state.activeStep + 1 < state.boolWalk.length) {
      state.activeStep++;
    } else {
      state.activeStep = 0;
    }
    selectBoolState(state.boolWalk[state.activeStep], true);
  }, state.playSpeedMs);
}

function downloadText(filename, content, mime = "text/plain;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function bindEvents() {
  // Language toggle
  document.getElementById("lang-toggle").addEventListener("click", () => {
    state.lang = state.lang === "ja" ? "en" : "ja";
    applyTranslations();
  });

  // Top controls
  document.getElementById("preset-select").addEventListener("change", (e) => {
    if (e.target.value !== "__custom__") {
      stopPlayback();
      loadPresetByKey(e.target.value);
    }
  });
  document.getElementById("method-select").addEventListener("change", (e) => {
    state.method = e.target.value;
    recomputeAll(false);
  });
  document.getElementById("update-select").addEventListener("change", (e) => {
    state.updateMode = e.target.value;
    recomputeAll(false);
  });
  document.getElementById("canonical-select").addEventListener("change", (e) => {
    state.canonicalMode = e.target.value;
    recomputeAll(false);
  });

  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const panel = document.getElementById(btn.getAttribute("data-target"));
      if (panel) panel.classList.add("active");
      redrawActiveCanvases();
    });
  });

  // STG canvas click probing
  document.getElementById("canvas-stg-multi").addEventListener("click", (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const mx = e.clientX - r.left;
    const my = e.clientY - r.top;
    const hit = state.multiHits.find((n) => Math.hypot(mx - n.x, my - n.y) <= n.r);
    if (hit) {
      stopPlayback();
      selectMultiState(hit.idx);
    }
  });

  document.getElementById("canvas-stg-bool").addEventListener("click", (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    const mx = e.clientX - r.left;
    const my = e.clientY - r.top;
    const hit = state.boolHits.find((n) => Math.hypot(mx - n.x, my - n.y) <= n.r);
    if (hit) {
      stopPlayback();
      selectBoolState(hit.idx);
    }
  });

  // Timeline click & drag scrubbing
  const tlCanvas = document.getElementById("canvas-timeline");
  let draggingTimeline = false;
  const scrubAt = (clientX) => {
    if (!state.timelineScrubber) return;
    stopPlayback();
    const step = state.timelineScrubber.xToStep(clientX);
    state.activeStep = step;
    selectBoolState(state.boolWalk[step], true);
  };
  tlCanvas.addEventListener("pointerdown", (e) => {
    draggingTimeline = true;
    tlCanvas.setPointerCapture(e.pointerId);
    scrubAt(e.clientX);
  });
  tlCanvas.addEventListener("pointermove", (e) => {
    if (draggingTimeline) scrubAt(e.clientX);
  });
  tlCanvas.addEventListener("pointerup", () => {
    draggingTimeline = false;
  });

  // Simulation controls
  document.getElementById("btn-play").addEventListener("click", togglePlayback);
  document.getElementById("btn-step").addEventListener("click", () => {
    stopPlayback();
    state.activeStep = (state.activeStep + 1) % state.boolWalk.length;
    selectBoolState(state.boolWalk[state.activeStep], true);
  });
  document.getElementById("btn-resample").addEventListener("click", () => {
    stopPlayback();
    state.walkSeed = (state.walkSeed + 37) % 100000;
    rebuildWalk(state.selectedBoolIdx);
    redrawActiveCanvases();
  });
  document.getElementById("speed-slider").addEventListener("input", (e) => {
    const val = Number(e.target.value);
    state.playSpeedMs = Math.round(1100 - val * 180);
    document.getElementById("speed-val").textContent = `${val}×`;
    if (state.playing) {
      stopPlayback();
      togglePlayback();
    }
  });
  document.getElementById("horizon-slider").addEventListener("input", (e) => {
    state.walkHorizon = Number(e.target.value);
    document.getElementById("horizon-val").textContent = String(state.walkHorizon);
    rebuildWalk(state.selectedBoolIdx);
    redrawActiveCanvases();
  });

  // Interaction tab controls
  document.getElementById("ig-scope-select").addEventListener("change", (e) => {
    state.igScope = e.target.value;
    redrawActiveCanvases();
  });
  document.getElementById("ig-state-select").addEventListener("change", (e) => {
    selectBoolState(Number(e.target.value));
  });
  document.getElementById("chk-admissible-care").addEventListener("change", (e) => {
    state.admissibleCare = e.target.checked;
    renderFormulaTable();
  });
  document.getElementById("btn-copy-bnet").addEventListener("click", async () => {
    const txt = exportBnet(state.boolNet, state.admissibleCare);
    await navigator.clipboard.writeText(txt);
  });

  // File Drag-and-Drop & Upload
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const ioStatus = document.getElementById("io-status");

  const handleFile = async (file) => {
    try {
      let net;
      let rawTxt = "";
      if (file.name.toLowerCase().endsWith(".zginml")) {
        const buf = await file.arrayBuffer();
        rawTxt = await extractGinmlFromZip(buf);
        net = parseAnyNetworkText(rawTxt, file.name);
      } else {
        rawTxt = await file.text();
        net = parseAnyNetworkText(rawTxt, file.name);
      }
      if (net.nStates > 512) {
        throw new Error(`Model has ${net.nStates} states; browser interactive limit is 512 states.`);
      }
      loadCustomNetwork(net, exportTT(net), `Imported from ${file.name}`);
      ioStatus.className = "status-msg ok";
      ioStatus.textContent =
        state.lang === "ja"
          ? `${file.name} を読み込みました (${net.nStates} 状態)`
          : `Loaded ${file.name} (${net.nStates} states).`;
    } catch (err) {
      ioStatus.className = "status-msg error";
      ioStatus.textContent = String(err.message || err);
    }
  };

  dropzone.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", (e) => {
    if (e.target.files?.[0]) handleFile(e.target.files[0]);
  });
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer?.files?.[0]) handleFile(e.dataTransfer.files[0]);
  });

  // Editor apply
  document.getElementById("btn-apply-editor").addEventListener("click", () => {
    try {
      const txt = document.getElementById("custom-editor").value;
      const net = parseAnyNetworkText(txt, "edited_model");
      loadCustomNetwork(net, txt, "Loaded from editor");
      ioStatus.className = "status-msg ok";
      ioStatus.textContent =
        state.lang === "ja"
          ? `モデルを更新しました (${net.nStates} 状態 → ブール ${state.boolNet.nStates} 状態)`
          : `Updated model (${net.nStates} states → ${state.boolNet.nStates} Boolean states).`;
    } catch (err) {
      ioStatus.className = "status-msg error";
      ioStatus.textContent = String(err.message || err);
    }
  });

  // Synthetic Generator
  const runGenerator = () => {
    const topology = document.getElementById("gen-topology").value;
    const nGenes = Number(document.getElementById("gen-genes").value);
    const maxLevel = Number(document.getElementById("gen-level").value);
    const seed = Number(document.getElementById("gen-seed").value);
    document.getElementById("gen-genes-val").textContent = String(nGenes);
    document.getElementById("gen-level-val").textContent = String(maxLevel);
    document.getElementById("gen-seed-val").textContent = String(seed);

    const net = generateSyntheticModel({ nGenes, maxLevel, topology, seed });
    loadCustomNetwork(
      net,
      exportTT(net),
      `Synthetic ${topology} (n=${nGenes}, m=${maxLevel}, seed=${seed})`
    );
  };
  document.getElementById("btn-generate").addEventListener("click", runGenerator);
  for (const id of ["gen-genes", "gen-level", "gen-seed"]) {
    document.getElementById(id).addEventListener("input", (e) => {
      document.getElementById(`${id}-val`).textContent = e.target.value;
    });
  }

  // Exports
  document.getElementById("btn-dl-tt").addEventListener("click", () => {
    downloadText(`${state.boolNet.name}.tt`, exportTT(state.boolNet));
  });
  document.getElementById("btn-dl-bnet").addEventListener("click", () => {
    downloadText(`${state.boolNet.name}.bnet`, exportBnet(state.boolNet, state.admissibleCare));
  });
  document.getElementById("btn-dl-ginml").addEventListener("click", () => {
    downloadText(`${state.boolNet.name}.ginml`, exportGinml(state.boolNet), "application/xml");
  });
  document.getElementById("btn-dl-json").addEventListener("click", () => {
    downloadText(`${state.boolNet.name}.json`, exportJSON(state.boolNet), "application/json");
  });

  // Copy BibTeX
  document.getElementById("btn-copy-bib").addEventListener("click", async () => {
    const bib = document.getElementById("bibtex-block").textContent;
    await navigator.clipboard.writeText(bib);
  });

  window.addEventListener("resize", () => redrawActiveCanvases());
}

async function init() {
  const resp = await fetch("./data/presets.json");
  const payload = await resp.json();
  state.presets = payload.presets;

  const sel = document.getElementById("preset-select");
  sel.innerHTML = "";
  for (const p of state.presets) {
    const opt = document.createElement("option");
    opt.value = p.key;
    opt.textContent = state.lang === "ja" ? p.title_ja : p.title_en;
    sel.appendChild(opt);
  }
  sel.value = state.activePresetKey;

  bindEvents();
  renderAllStaticMath();
  loadPresetByKey(state.activePresetKey);
  applyTranslations();
}

window.addEventListener("DOMContentLoaded", init);
