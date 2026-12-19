/**
 * High-DPI HTML5 Canvas renderers for State Transition Graphs,
 * Signed Interaction Graphs, and Trajectory Timelines.
 */

import { formatState, hammingProject, stateToIndex } from "./engine.js";

const GENE_COLORS = ["#1d4ed8", "#b45309", "#0f766e", "#7c3aed", "#be123c", "#0369a1"];

function setupHiDPI(canvas) {
  const rect = canvas.getBoundingClientRect();
  const w = Math.max(260, Math.round(rect.width || 560));
  const h = Math.max(160, Math.round(rect.height || 360));
  const dpr = Math.max(1, window.devicePixelRatio || 1);
  const targetW = Math.round(w * dpr);
  const targetH = Math.round(h * dpr);
  if (canvas.width !== targetW || canvas.height !== targetH) {
    canvas.width = targetW;
    canvas.height = targetH;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

function drawArrowSegment(ctx, x1, y1, x2, y2, headLen = 7.5, curveOffset = 0, tBar = false) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const dist = Math.hypot(dx, dy);
  if (dist < 1e-3) return;
  const ux = dx / dist;
  const uy = dy / dist;
  const nx = -uy;
  const ny = ux;

  ctx.beginPath();
  let endAngle;
  if (Math.abs(curveOffset) > 0.5) {
    const cx = (x1 + x2) / 2 + nx * curveOffset;
    const cy = (y1 + y2) / 2 + ny * curveOffset;
    ctx.moveTo(x1, y1);
    ctx.quadraticCurveTo(cx, cy, x2, y2);
    endAngle = Math.atan2(y2 - cy, x2 - cx);
  } else {
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    endAngle = Math.atan2(dy, dx);
  }
  ctx.stroke();

  if (tBar) {
    const barHalf = headLen * 0.72;
    const px = -Math.sin(endAngle);
    const py = Math.cos(endAngle);
    ctx.beginPath();
    ctx.moveTo(x2 - Math.cos(endAngle) * 1.5 + px * barHalf, y2 - Math.sin(endAngle) * 1.5 + py * barHalf);
    ctx.lineTo(x2 - Math.cos(endAngle) * 1.5 - px * barHalf, y2 - Math.sin(endAngle) * 1.5 - py * barHalf);
    ctx.stroke();
  } else {
    const spread = 0.44;
    ctx.beginPath();
    ctx.moveTo(x2, y2);
    ctx.lineTo(
      x2 - headLen * Math.cos(endAngle - spread),
      y2 - headLen * Math.sin(endAngle - spread)
    );
    ctx.lineTo(
      x2 - headLen * Math.cos(endAngle + spread),
      y2 - headLen * Math.sin(endAngle + spread)
    );
    ctx.closePath();
    ctx.fill();
  }
}

function computeSTGLayout(net, dyn, w, h, parentMultiNet) {
  const padX = 38;
  const padY = 34;
  const usableW = Math.max(120, w - 2 * padX);
  const usableH = Math.max(100, h - 2 * padY);

  const coords = new Map(); // stateIdx -> {x, y}
  const fiberBoxes = []; // optional macro-cells for Boolean fiber grid
  let nodeRadius = 17;
  let truncatedInfo = false;

  // Case A: Large Boolean state space (> 64 states, e.g. Ruet 2017 256-state 8D model)
  if (net.nStates > 64) {
    truncatedInfo = true;
    nodeRadius = 10.5;
    const activeStates = [];
    for (let u = 0; u < net.nStates; u++) {
      if (dyn.adj[u].length > 0 || dyn.stateRole[u] >= 0) {
        if (dyn.stateRole[u] >= 0 && dyn.attractors[dyn.stateRole[u]].kind === "stable") {
          continue; // skip isolated fixed points
        }
        activeStates.push(u);
      }
    }
    const cycSet = new Set();
    const orderedCycle = [];
    if (dyn.attractors.some((a) => a.kind === "cyclic")) {
      const cyc = dyn.attractors.find((a) => a.kind === "cyclic");
      for (const s of cyc.states) cycSet.add(s);
      let cur = cyc.states[0];
      const visited = new Set([cur]);
      orderedCycle.push(cur);
      while (orderedCycle.length < cyc.states.length) {
        const nxt = dyn.adj[cur].find((nb) => cycSet.has(nb) && !visited.has(nb));
        if (nxt === undefined) break;
        visited.add(nxt);
        orderedCycle.push(nxt);
        cur = nxt;
      }
      for (const s of cyc.states) if (!visited.has(s)) orderedCycle.push(s);
    }

    const cx = w / 2;
    const cy = h / 2;
    const minDim = Math.min(w - 24, h - 20);
    const innerR = minDim * 0.255;
    const outerR1 = minDim * 0.375;
    const outerR2 = minDim * 0.468;

    const cycleAngles = new Map();
    orderedCycle.forEach((s, i) => {
      const ang = (2 * Math.PI * i) / Math.max(1, orderedCycle.length) - Math.PI / 2;
      cycleAngles.set(s, ang);
      coords.set(s, { x: cx + innerR * Math.cos(ang), y: cy + innerR * Math.sin(ang) });
    });

    // Sort feeders by nearest cycle neighbor angle, then assign uniform non-overlapping slots on 2 outer rings
    const feeders = activeStates
      .filter((s) => !cycSet.has(s))
      .map((s, rawIdx) => {
        const cycNbr = dyn.adj[s].find((nb) => cycleAngles.has(nb));
        const hint =
          cycNbr !== undefined
            ? cycleAngles.get(cycNbr)
            : (2 * Math.PI * rawIdx) / Math.max(1, activeStates.length) - Math.PI / 2;
        return { s, hint };
      })
      .sort((a, b) => a.hint - b.hint);

    const ring1 = [];
    const ring2 = [];
    feeders.forEach((item, idx) => {
      if (idx % 2 === 0) ring1.push(item.s);
      else ring2.push(item.s);
    });
    ring1.forEach((s, i) => {
      const ang = (2 * Math.PI * i) / Math.max(1, ring1.length) - Math.PI / 2;
      coords.set(s, { x: cx + outerR1 * Math.cos(ang), y: cy + outerR1 * Math.sin(ang) });
    });
    ring2.forEach((s, i) => {
      const ang =
        (2 * Math.PI * (i + 0.5)) / Math.max(1, ring2.length) - Math.PI / 2;
      coords.set(s, { x: cx + outerR2 * Math.cos(ang), y: cy + outerR2 * Math.sin(ang) });
    });
    return { coords, fiberBoxes, nodeRadius, truncatedInfo };
  }

  // Case B: 1D Multilevel network (e.g. Example 4: y in {0,1,2})
  if (!net.groups && net.nVars === 1) {
    nodeRadius = 21;
    const m = net.maxValues[0];
    for (let i = 0; i <= m; i++) {
      const x = m === 0 ? w / 2 : padX + 30 + (i / m) * (usableW - 60);
      coords.set(i, { x, y: h / 2 });
    }
    return { coords, fiberBoxes, nodeRadius, truncatedInfo };
  }

  // Case C: 2D Multilevel grid (e.g. Lambda Phage 2x3, Richard-Comet 4x4, Attractor Loss 3x3, Th1/Th2 3x3)
  if (!net.groups && net.nVars === 2) {
    const m0 = net.maxValues[0];
    const m1 = net.maxValues[1];
    nodeRadius = net.nStates <= 9 ? 20 : 17;
    const innerPad = 22;
    for (let idx = 0; idx < net.nStates; idx++) {
      const [v0, v1] = net.states[idx];
      const x =
        m0 === 0
          ? w / 2
          : padX + innerPad + (v0 / m0) * (usableW - 2 * innerPad);
      const y =
        m1 === 0
          ? h / 2
          : h - padY - innerPad - (v1 / m1) * (usableH - 2 * innerPad);
      coords.set(idx, { x, y });
    }
    return { coords, fiberBoxes, nodeRadius, truncatedInfo };
  }

  // Case D: Boolean conversion of a 1D multilevel network (Example 4 diamond: 00 -> {10,01} <- 11)
  if (net.groups && net.groups.length === 1 && parentMultiNet) {
    const m0 = parentMultiNet.maxValues[0];
    const buckets = Array.from({ length: m0 + 1 }, () => []);
    for (let idx = 0; idx < net.nStates; idx++) {
      const wgt = net.states[idx].reduce((a, b) => a + b, 0);
      buckets[wgt].push(idx);
    }
    nodeRadius = net.nStates <= 16 ? 19 : 14;
    for (let wgt = 0; wgt <= m0; wgt++) {
      const list = buckets[wgt];
      const x = padX + 24 + (wgt / Math.max(1, m0)) * (usableW - 48);
      list.forEach((sIdx, r) => {
        const y =
          list.length === 1
            ? h / 2
            : padY + 24 + (r / (list.length - 1)) * (usableH - 48);
        coords.set(sIdx, { x, y });
      });
    }
    return { coords, fiberBoxes, nodeRadius, truncatedInfo };
  }

  // Case E: Boolean conversion of a 2D multilevel network (Fiber-Clustered Grid matching Figs. 1 & 5!)
  if (net.groups && net.groups.length === 2 && parentMultiNet && net.nStates <= 64) {
    const m0 = parentMultiNet.maxValues[0];
    const m1 = parentMultiNet.maxValues[1];
    const cols = m0 + 1;
    const rows = m1 + 1;
    const outerPadX = net.nStates >= 64 ? 14 : padX;
    const outerPadY = net.nStates >= 64 ? 14 : padY;
    const gridW = Math.max(160, w - 2 * outerPadX);
    const gridH = Math.max(160, h - 2 * outerPadY);
    const gap = net.nStates <= 16 ? 12 : 6;
    const cellW = (gridW - gap * (cols - 1)) / cols;
    const cellH = (gridH - gap * (rows - 1)) / rows;
    nodeRadius = net.nStates <= 8 ? 17 : net.nStates <= 16 ? 14.5 : 9.2;

    const fibers = new Map();
    for (let bIdx = 0; bIdx < net.nStates; bIdx++) {
      const y = hammingProject(net.states[bIdx], parentMultiNet.maxValues);
      const key = `${y[0]},${y[1]}`;
      if (!fibers.has(key)) fibers.set(key, []);
      fibers.get(key).push(bIdx);
    }

    for (let y0 = 0; y0 <= m0; y0++) {
      for (let y1 = 0; y1 <= m1; y1++) {
        const cx0 = outerPadX + y0 * (cellW + gap);
        const cy0 = outerPadY + (m1 - y1) * (cellH + gap);
        const list = fibers.get(`${y0},${y1}`) || [];
        list.sort((a, b) => {
          const admA = net.admissibleMask ? net.admissibleMask[a] : 0;
          const admB = net.admissibleMask ? net.admissibleMask[b] : 0;
          if (admA !== admB) return admB - admA;
          return a - b;
        });
        fiberBoxes.push({
          x: cx0,
          y: cy0,
          w: cellW,
          h: cellH,
          label: `ψ=(${y0},${y1})`,
          multiIdx: stateToIndex([y0, y1], parentMultiNet.strides),
        });

        const k = list.length;
        const subCols = Math.ceil(Math.sqrt(k));
        const subRows = Math.ceil(k / subCols);
        const headerOffset = 14;
        const innerH = Math.max(20, cellH - headerOffset);
        const marginX = Math.min(cellW * 0.2, net.nStates >= 64 ? 21 : 26);
        const marginY = Math.min(innerH * 0.22, net.nStates >= 64 ? 11 : 15);

        list.forEach((bIdx, pos) => {
          const sc = pos % subCols;
          const sr = Math.floor(pos / subCols);
          const px =
            subCols === 1
              ? cx0 + cellW / 2
              : cx0 + marginX + (sc / (subCols - 1)) * (cellW - 2 * marginX);
          const py =
            subRows === 1
              ? cy0 + headerOffset + innerH / 2
              : cy0 + headerOffset + marginY + (sr / (subRows - 1)) * (innerH - 2 * marginY);
          coords.set(bIdx, { x: px, y: py });
        });
      }
    }
    return { coords, fiberBoxes, nodeRadius, truncatedInfo };
  }

  // Case F: General layered Hamming-sum layout (3+ genes, e.g. p53-Mdm2 & Tonello 3-gene)
  const maxSum = net.maxValues.reduce((a, b) => a + b, 0);
  const layers = Array.from({ length: maxSum + 1 }, () => []);
  for (let idx = 0; idx < net.nStates; idx++) {
    const s = net.states[idx].reduce((a, b) => a + b, 0);
    layers[s].push(idx);
  }
  const nonEmpty = layers.filter((l) => l.length > 0);
  nodeRadius = net.nStates <= 16 ? 16 : 11.5;

  nonEmpty.forEach((layer, colIdx) => {
    const x =
      nonEmpty.length === 1
        ? w / 2
        : padX + 16 + (colIdx / (nonEmpty.length - 1)) * (usableW - 32);
    layer.forEach((sIdx, rowIdx) => {
      const y =
        layer.length === 1
          ? h / 2
          : padY + 14 + (rowIdx / (layer.length - 1)) * (usableH - 28);
      coords.set(sIdx, { x, y });
    });
  });
  return { coords, fiberBoxes, nodeRadius, truncatedInfo };
}

export function drawSTGCanvas(canvas, net, dyn, opts = {}) {
  const {
    parentMultiNet = null,
    selectedIdx = -1,
    highlightedFiberSet = null,
    walkEdge = null,
  } = opts;
  const { ctx, w, h } = setupHiDPI(canvas);
  const { coords, fiberBoxes, nodeRadius, truncatedInfo } = computeSTGLayout(
    net,
    dyn,
    w,
    h,
    parentMultiNet
  );

  // 1. Optional axis / fiber boxes
  for (const fb of fiberBoxes) {
    const isMatched =
      highlightedFiberSet && fb.multiIdx === opts.selectedMultiIdx;
    ctx.fillStyle = isMatched ? "rgba(219, 234, 254, 0.55)" : "rgba(241, 245, 249, 0.65)";
    ctx.strokeStyle = isMatched ? "#60a5fa" : "#e2e8f0";
    ctx.lineWidth = isMatched ? 1.5 : 1;
    ctx.beginPath();
    ctx.roundRect(fb.x, fb.y, fb.w, fb.h, 6);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = isMatched ? "#1d4ed8" : "#94a3b8";
    ctx.font = "600 9.5px Inter, system-ui, sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText(fb.label, fb.x + 5, fb.y + 3);
  }

  // Axis captions for 2D multilevel grid
  if (!net.groups && net.nVars === 2) {
    ctx.fillStyle = "#64748b";
    ctx.font = "600 11px Inter, system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(`${net.variables[0]} →`, w / 2, h - 10);
    ctx.save();
    ctx.translate(12, h / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillText(`${net.variables[1]} →`, 0, 0);
    ctx.restore();
  }

  // 2. Build bidirectional edge lookup to curve antiparallel edges
  const edgePairSet = new Set();
  for (const [u, v] of dyn.edges) {
    if (coords.has(u) && coords.has(v)) edgePairSet.add(`${u}->${v}`);
  }

  // 3. Draw directed transitions
  for (const [u, v] of dyn.edges) {
    const p1 = coords.get(u);
    const p2 = coords.get(v);
    if (!p1 || !p2) continue;

    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 2 * nodeRadius + 1) continue;

    const ux = dx / dist;
    const uy = dy / dist;
    const bidir = edgePairSet.has(`${v}->${u}`);
    const curve = bidir ? 10 : 0;

    const roleU = dyn.stateRole[u];
    const roleV = dyn.stateRole[v];
    const inSameCycle =
      roleU >= 0 && roleU === roleV && dyn.attractors[roleU].kind === "cyclic";
    const isWalkStep = walkEdge && walkEdge[0] === u && walkEdge[1] === v;

    let color = "#94a3b8";
    let lw = net.nStates >= 64 ? 1.15 : 1.45;
    if (inSameCycle) {
      color = "#d97706";
      lw = net.nStates >= 64 ? 1.85 : 2.2;
    }
    if (isWalkStep) {
      color = "#1d4ed8";
      lw = 2.8;
    }

    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = lw;
    const startPad = nodeRadius + 1.5;
    const endPad = nodeRadius + 2.5;
    drawArrowSegment(
      ctx,
      p1.x + ux * startPad,
      p1.y + uy * startPad,
      p2.x - ux * endPad,
      p2.y - uy * endPad,
      net.nStates >= 64 ? 5.8 : 7.2,
      curve,
      false
    );
  }

  // 4. Draw state nodes
  const hitNodes = [];
  const fontSize = nodeRadius <= 10 ? 7.3 : nodeRadius <= 11 ? 7.8 : nodeRadius <= 15 ? 10 : 11.5;
  ctx.font = `700 ${fontSize}px "JetBrains Mono", Consolas, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  for (const [idx, pt] of coords.entries()) {
    const role = dyn.stateRole[idx];
    const isSelected = idx === selectedIdx;
    const inFiber = highlightedFiberSet ? highlightedFiberSet.has(idx) : false;
    const isNonAdm = net.admissibleMask && !net.admissibleMask[idx];

    let fill = "#ffffff";
    let stroke = "#64748b";
    let lw = 1.5;

    if (isNonAdm) {
      fill = "#f8fafc";
      stroke = "#94a3b8";
    }
    if (role >= 0) {
      const kind = dyn.attractors[role].kind;
      if (kind === "stable") {
        fill = "#ccfbf1";
        stroke = "#0f766e";
        lw = 2.3;
      } else {
        fill = "#fef3c7";
        stroke = "#b45309";
        lw = 2.1;
      }
    }
    if (inFiber && !isSelected) {
      fill = role >= 0 ? fill : "#eff6ff";
      stroke = "#2563eb";
      lw = 2.2;
    }
    if (isSelected) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, nodeRadius + 5, 0, 2 * Math.PI);
      ctx.fillStyle = "rgba(37, 99, 235, 0.20)";
      ctx.fill();
      ctx.restore();
      stroke = "#1d4ed8";
      lw = 2.8;
    }

    ctx.save();
    if (isNonAdm && !isSelected) {
      ctx.setLineDash([3, 2.5]);
    }
    ctx.fillStyle = fill;
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lw;

    const label = formatState(net.states[idx], net.maxValues);
    const padPill = nodeRadius <= 10.5 ? 5 : 9;
    const pillW = Math.max(nodeRadius * 1.9, label.length * (fontSize * 0.6) + padPill);
    const pillH = nodeRadius * 1.65;
    ctx.beginPath();
    ctx.roundRect(pt.x - pillW / 2, pt.y - pillH / 2, pillW, pillH, 6);
    ctx.fill();
    ctx.stroke();
    ctx.restore();

    ctx.fillStyle = "#0f172a";
    ctx.fillText(label, pt.x, pt.y + 0.5);

    hitNodes.push({ idx, x: pt.x, y: pt.y, r: Math.max(pillW, pillH) / 2 + 3 });
  }

  return { hitNodes, truncatedInfo };
}

export function drawIGCanvas(canvas, net, edges, highlightKeys = new Set()) {
  const { ctx, w, h } = setupHiDPI(canvas);
  const cx = w / 2;
  const cy = h / 2;
  const n = net.nVars;
  const R = Math.min(w, h) * (n <= 2 ? 0.24 : n <= 4 ? 0.30 : 0.33);
  const nodeR = n <= 4 ? 22 : 18;

  const pts = net.variables.map((_, i) => {
    if (n === 1) return { x: cx, y: cy, ang: -Math.PI / 2 };
    const ang = (2 * Math.PI * i) / n - Math.PI / 2;
    return { x: cx + R * Math.cos(ang), y: cy + R * Math.sin(ang), ang };
  });

  // Group edges by (source, target) to separate dual + / - or antiparallel pairs
  const pairSet = new Set(edges.map((e) => `${e.source}:${e.target}:${e.sign}`));
  const hasReverse = (u, v) => pairSet.has(`${v}:${u}:1`) || pairSet.has(`${v}:${u}:-1`);
  const hasBothSigns = (u, v) => pairSet.has(`${u}:${v}:1`) && pairSet.has(`${u}:${v}:-1`);

  if (edges.length === 0) {
    ctx.fillStyle = "#94a3b8";
    ctx.font = "500 12px Inter, system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("(no active regulatory edges)", cx, h - 16);
  }

  // Draw edges
  for (const e of edges) {
    const key = `${e.source}:${e.target}:${e.sign > 0 ? "+" : "-"}`;
    const isHot = highlightKeys.has(key);
    const baseColor = e.sign > 0 ? "#15803d" : "#b91c1c";

    if (e.source === e.target) {
      // Outward self-loop
      const p = pts[e.source];
      const dualSelf = hasBothSigns(e.source, e.target);
      const loopAng = p.ang + (dualSelf ? (e.sign > 0 ? -0.38 : 0.38) : 0);
      const loopDist = nodeR + 16;
      const lx = p.x + Math.cos(loopAng) * loopDist;
      const ly = p.y + Math.sin(loopAng) * loopDist;
      const loopR = 13;

      if (isHot) {
        ctx.save();
        ctx.strokeStyle = "rgba(245, 158, 11, 0.35)";
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.arc(lx, ly, loopR, 0, 2 * Math.PI);
        ctx.stroke();
        ctx.restore();
      }

      ctx.strokeStyle = baseColor;
      ctx.fillStyle = baseColor;
      ctx.lineWidth = isHot ? 2.4 : 1.75;
      const aStart = loopAng + Math.PI + 0.52;
      const aEnd = loopAng + Math.PI - 0.55 + 2 * Math.PI;
      ctx.beginPath();
      ctx.arc(lx, ly, loopR, aStart, aEnd);
      ctx.stroke();

      const tipX = lx + loopR * Math.cos(aEnd);
      const tipY = ly + loopR * Math.sin(aEnd);
      const tang = aEnd + Math.PI / 2;
      if (e.sign < 0) {
        const px = -Math.sin(tang) * 5;
        const py = Math.cos(tang) * 5;
        ctx.beginPath();
        ctx.moveTo(tipX + px, tipY + py);
        ctx.lineTo(tipX - px, tipY - py);
        ctx.stroke();
      } else {
        ctx.beginPath();
        ctx.moveTo(tipX, tipY);
        ctx.lineTo(tipX - 6.5 * Math.cos(tang - 0.48), tipY - 6.5 * Math.sin(tang - 0.48));
        ctx.lineTo(tipX - 6.5 * Math.cos(tang + 0.48), tipY - 6.5 * Math.sin(tang + 0.48));
        ctx.closePath();
        ctx.fill();
      }
      continue;
    }

    const p1 = pts[e.source];
    const p2 = pts[e.target];
    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const dist = Math.hypot(dx, dy);
    const ux = dx / dist;
    const uy = dy / dist;

    let curve = 0;
    if (hasBothSigns(e.source, e.target)) {
      curve = e.sign > 0 ? 18 : -18;
    } else if (hasReverse(e.source, e.target)) {
      curve = 16;
    }

    if (isHot) {
      ctx.save();
      ctx.strokeStyle = "rgba(245, 158, 11, 0.35)";
      ctx.fillStyle = "rgba(245, 158, 11, 0.35)";
      ctx.lineWidth = 6.5;
      drawArrowSegment(
        ctx,
        p1.x + ux * (nodeR + 2),
        p1.y + uy * (nodeR + 2),
        p2.x - ux * (nodeR + 4),
        p2.y - uy * (nodeR + 4),
        8,
        curve,
        e.sign < 0
      );
      ctx.restore();
    }

    ctx.strokeStyle = baseColor;
    ctx.fillStyle = baseColor;
    ctx.lineWidth = isHot ? 2.4 : 1.8;
    drawArrowSegment(
      ctx,
      p1.x + ux * (nodeR + 2),
      p1.y + uy * (nodeR + 2),
      p2.x - ux * (nodeR + 4),
      p2.y - uy * (nodeR + 4),
      7.8,
      curve,
      e.sign < 0
    );
  }

  // Draw variable nodes
  const parentIndexMap = new Int32Array(n);
  if (net.groups) {
    for (const g of net.groups) {
      for (const bi of g.booleanIndices) parentIndexMap[bi] = g.parentIndex;
    }
  } else {
    for (let i = 0; i < n; i++) parentIndexMap[i] = i;
  }

  ctx.font = `700 ${n <= 4 ? 12 : 10.8}px Inter, system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";

  pts.forEach((p, idx) => {
    const col = GENE_COLORS[parentIndexMap[idx] % GENE_COLORS.length];
    ctx.fillStyle = "#ffffff";
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    ctx.arc(p.x, p.y, nodeR, 0, 2 * Math.PI);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#0f172a";
    ctx.fillText(net.variables[idx], p.x, p.y + 0.5);
  });
}

export function drawTimelineCanvas(canvas, multiNet, boolNet, boolWalk, activeStep) {
  const { ctx, w, h } = setupHiDPI(canvas);
  const padL = 44;
  const padR = 20;
  const padT = 26;
  const padB = 30;
  const plotW = Math.max(120, w - padL - padR);
  const plotH = Math.max(70, h - padT - padB);

  const maxLvl = Math.max(1, ...multiNet.maxValues);
  const T = Math.max(1, boolWalk.length - 1);

  const xOf = (t) => padL + (t / T) * plotW;
  const yOf = (lvl) => padT + plotH - (lvl / maxLvl) * plotH;

  // Grid & non-colliding integer Y-axis ticks
  ctx.strokeStyle = "#e2e8f0";
  ctx.lineWidth = 1;
  ctx.fillStyle = "#64748b";
  ctx.font = "600 11px Inter, system-ui, sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";

  const yStep = maxLvl > 6 ? Math.ceil(maxLvl / 5) : 1;
  for (let lv = 0; lv <= maxLvl; lv += yStep) {
    const py = yOf(lv);
    ctx.beginPath();
    ctx.moveTo(padL, py);
    ctx.lineTo(padL + plotW, py);
    ctx.stroke();
    ctx.fillText(String(lv), padL - 8, py);
  }

  // X-axis ticks
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const tStep = Math.max(1, Math.ceil(T / 10));
  for (let t = 0; t <= T; t += tStep) {
    const px = xOf(t);
    ctx.fillText(`t=${t}`, px, padT + plotH + 7);
  }

  // Compute projected multilevel series y(t) = psi(x(t))
  const projectedSeries = boolWalk.map((bIdx) =>
    boolNet.groups && !multiNet.isBoolean
      ? hammingProject(boolNet.states[bIdx], multiNet.maxValues)
      : boolNet.states[bIdx]
  );

  const nPlotGenes = Math.min(6, multiNet.nVars);
  for (let g = 0; g < nPlotGenes; g++) {
    const col = GENE_COLORS[g % GENE_COLORS.length];
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    for (let t = 0; t <= T; t++) {
      const px = xOf(t);
      const py = yOf(projectedSeries[t][g]) + (g - (nPlotGenes - 1) / 2) * 1.4;
      if (t === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();

    // Dots
    ctx.fillStyle = col;
    for (let t = 0; t <= T; t++) {
      const px = xOf(t);
      const py = yOf(projectedSeries[t][g]) + (g - (nPlotGenes - 1) / 2) * 1.4;
      ctx.beginPath();
      ctx.arc(px, py, t === activeStep ? 4.2 : 2.5, 0, 2 * Math.PI);
      ctx.fill();
    }
  }

  // Inline legend top-right
  let lx = padL + 8;
  ctx.font = "700 11px Inter, system-ui, sans-serif";
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  for (let g = 0; g < nPlotGenes; g++) {
    const col = GENE_COLORS[g % GENE_COLORS.length];
    ctx.fillStyle = col;
    const label = `ψ(${multiNet.variables[g]})`;
    ctx.fillRect(lx, 4, 10, 10);
    ctx.fillStyle = "#1e293b";
    ctx.fillText(label, lx + 14, 3);
    lx += ctx.measureText(label).width + 28;
  }

  // Scrub cursor
  const curX = xOf(Math.min(T, Math.max(0, activeStep)));
  ctx.save();
  ctx.strokeStyle = "#1d4ed8";
  ctx.lineWidth = 1.6;
  ctx.setLineDash([4, 3]);
  ctx.beginPath();
  ctx.moveTo(curX, padT);
  ctx.lineTo(curX, padT + plotH);
  ctx.stroke();
  ctx.restore();

  return {
    xToStep(clientX) {
      const r = canvas.getBoundingClientRect();
      const relX = clientX - r.left - padL;
      const ratio = Math.max(0, Math.min(1, relX / plotW));
      return Math.round(ratio * T);
    },
  };
}
