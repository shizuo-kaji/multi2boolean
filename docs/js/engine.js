/**
 * Client-side ES2022 mathematical & file-parsing engine for multi2boolean.
 * All computations run locally using typed integer/float buffers.
 */

export function enumerateStates(maxValues) {
  const n = maxValues.length;
  let total = 1;
  for (let i = 0; i < n; i++) total *= maxValues[i] + 1;
  const states = new Array(total);
  const strides = new Int32Array(n);
  let s = 1;
  for (let i = n - 1; i >= 0; i--) {
    strides[i] = s;
    s *= maxValues[i] + 1;
  }
  for (let idx = 0; idx < total; idx++) {
    const st = new Array(n);
    let rem = idx;
    for (let i = 0; i < n; i++) {
      st[i] = Math.floor(rem / strides[i]);
      rem %= strides[i];
    }
    states[idx] = st;
  }
  return { states, strides, total };
}

export function stateToIndex(state, strides) {
  let idx = 0;
  for (let i = 0; i < state.length; i++) idx += state[i] * strides[i];
  return idx;
}

export function formatState(state, maxValues) {
  let multiDigit = false;
  for (let i = 0; i < maxValues.length; i++) {
    if (maxValues[i] > 9 || state[i] > 9) {
      multiDigit = true;
      break;
    }
  }
  return multiDigit ? state.join(",") : state.join("");
}

export function createNetwork({
  variables,
  maxValues,
  table,
  name = "custom_model",
  groups = null,
  admissibleMask = null,
  conversionMethod = null,
}) {
  const mv = maxValues.map((m) => Number(m));
  const { states, strides, total } = enumerateStates(mv);
  if (table.length !== total) {
    throw new Error(`Expected ${total} truth-table rows, got ${table.length}.`);
  }
  const targetIndices = new Int32Array(total);
  for (let idx = 0; idx < total; idx++) {
    const t = table[idx];
    for (let j = 0; j < mv.length; j++) {
      if (t[j] < 0 || t[j] > mv[j]) {
        throw new Error(`Target value ${t[j]} out of range [0, ${mv[j]}] at state ${idx}.`);
      }
    }
    targetIndices[idx] = stateToIndex(t, strides);
  }
  const isBoolean = mv.every((m) => m === 1);
  return {
    name,
    variables: [...variables],
    maxValues: mv,
    nVars: variables.length,
    nStates: total,
    states,
    strides,
    table: table.map((r) => [...r]),
    targetIndices,
    isBoolean,
    groups,
    admissibleMask,
    conversionMethod,
  };
}

export function canonicalizeNetwork(net, mode) {
  if (mode === "raw" || net.isBoolean) return net;
  const newTable = new Array(net.nStates);
  for (let idx = 0; idx < net.nStates; idx++) {
    const x = net.states[idx];
    const fx = net.table[idx];
    const row = new Array(net.nVars);
    for (let i = 0; i < net.nVars; i++) {
      if (mode === "asymptotic") {
        row[i] = fx[i] > x[i] ? net.maxValues[i] : fx[i] < x[i] ? 0 : x[i];
      } else if (mode === "stepwise") {
        row[i] = fx[i] > x[i] ? x[i] + 1 : fx[i] < x[i] ? x[i] - 1 : x[i];
      } else {
        row[i] = fx[i];
      }
    }
    newTable[idx] = row;
  }
  return createNetwork({
    variables: net.variables,
    maxValues: net.maxValues,
    table: newTable,
    name: net.name,
    groups: net.groups,
    admissibleMask: net.admissibleMask,
    conversionMethod: net.conversionMethod,
  });
}

export function vanHamEncode(y, maxValues) {
  const bits = [];
  for (let i = 0; i < y.length; i++) {
    const yi = y[i];
    const mi = maxValues[i];
    for (let k = 0; k < mi; k++) bits.push(k < yi ? 1 : 0);
  }
  return bits;
}

export function hammingProject(x, maxValues) {
  const y = new Array(maxValues.length);
  let off = 0;
  for (let i = 0; i < maxValues.length; i++) {
    let s = 0;
    for (let k = 0; k < maxValues[i]; k++) s += x[off + k];
    y[i] = s;
    off += maxValues[i];
  }
  return y;
}

export function prefixProject(x, maxValues) {
  const y = new Array(maxValues.length);
  let off = 0;
  for (let i = 0; i < maxValues.length; i++) {
    let lvl = 0;
    for (let k = 0; k < maxValues[i]; k++) {
      if (x[off + k] === 1) lvl++;
      else break;
    }
    y[i] = lvl;
    off += maxValues[i];
  }
  return y;
}

function buildBooleanGroups(variables, maxValues) {
  for (const sep of ["", "_", "__b"]) {
    const names = [];
    const groups = [];
    for (let i = 0; i < variables.length; i++) {
      const m = maxValues[i];
      const start = names.length;
      const subNames = [];
      const subIdx = [];
      if (m === 1) {
        subNames.push(variables[i]);
        subIdx.push(start);
      } else {
        for (let j = 1; j <= m; j++) {
          subNames.push(`${variables[i]}${sep}${j}`);
          subIdx.push(start + j - 1);
        }
      }
      names.push(...subNames);
      groups.push({
        parentIndex: i,
        parentName: variables[i],
        maxValue: m,
        booleanNames: subNames,
        booleanIndices: subIdx,
      });
    }
    if (new Set(names).size === names.length) {
      return { boolVars: names, groups };
    }
  }
  throw new Error("Could not construct unique Boolean variable names.");
}

export function convertToBoolean(net, method = "faure-kaji") {
  if (net.isBoolean && !net.groups) {
    const adm = new Uint8Array(net.nStates);
    adm.fill(1);
    const trivialGroups = net.variables.map((v, idx) => ({
      parentIndex: idx,
      parentName: v,
      maxValue: 1,
      booleanNames: [v],
      booleanIndices: [idx],
    }));
    return createNetwork({
      variables: net.variables,
      maxValues: net.maxValues,
      table: net.table,
      name: net.name,
      groups: trivialGroups,
      admissibleMask: adm,
      conversionMethod: method,
    });
  }

  const { boolVars, groups } = buildBooleanGroups(net.variables, net.maxValues);
  const totalBits = net.maxValues.reduce((a, b) => a + b, 0);
  const boolMax = new Array(totalBits).fill(1);
  const { states: boolStates, strides: boolStrides, total: nBool } = enumerateStates(boolMax);

  const admissibleMask = new Uint8Array(nBool);
  for (let mIdx = 0; mIdx < net.nStates; mIdx++) {
    const enc = vanHamEncode(net.states[mIdx], net.maxValues);
    admissibleMask[stateToIndex(enc, boolStrides)] = 1;
  }

  const fHat = method === "tonello" ? canonicalizeNetwork(net, "stepwise") : null;
  const boolTable = new Array(nBool);

  for (let bIdx = 0; bIdx < nBool; bIdx++) {
    const x = boolStates[bIdx];
    if (method === "faure-kaji") {
      const y = hammingProject(x, net.maxValues);
      const fy = net.table[stateToIndex(y, net.strides)];
      const out = [];
      for (let g = 0; g < groups.length; g++) {
        const grp = groups[g];
        if (fy[g] > y[g]) {
          for (let k = 0; k < grp.maxValue; k++) out.push(1);
        } else if (fy[g] < y[g]) {
          for (let k = 0; k < grp.maxValue; k++) out.push(0);
        } else {
          for (const bi of grp.booleanIndices) out.push(x[bi]);
        }
      }
      boolTable[bIdx] = out;
    } else if (method === "tonello") {
      const y = hammingProject(x, net.maxValues);
      const fy = fHat.table[stateToIndex(y, fHat.strides)];
      boolTable[bIdx] = vanHamEncode(fy, net.maxValues);
    } else if (method === "straight") {
      const y = hammingProject(x, net.maxValues);
      const fy = net.table[stateToIndex(y, net.strides)];
      boolTable[bIdx] = vanHamEncode(fy, net.maxValues);
    } else if (method === "van-ham") {
      const yVh = prefixProject(x, net.maxValues);
      const fy = net.table[stateToIndex(yVh, net.strides)];
      const out = [];
      for (let g = 0; g < groups.length; g++) {
        const grp = groups[g];
        const targetLvl = fy[g];
        const m = grp.maxValue;
        for (let k = 1; k <= m; k++) {
          const prevB = k === 1 ? 1 : x[grp.booleanIndices[k - 2]];
          const nextB = k === m ? 0 : x[grp.booleanIndices[k]];
          const hk = targetLvl >= k ? 1 : 0;
          out.push((prevB & hk) | nextB);
        }
      }
      boolTable[bIdx] = out;
    } else {
      throw new Error(`Unknown method: ${method}`);
    }
  }

  return createNetwork({
    variables: boolVars,
    maxValues: boolMax,
    table: boolTable,
    name: `${net.name}_${method}`,
    groups,
    admissibleMask,
    conversionMethod: method,
  });
}

export function analyzeDynamics(net, mode = "asynchronous") {
  const N = net.nStates;
  const adj = Array.from({ length: N }, () => []);
  const revAdj = Array.from({ length: N }, () => []);
  const edges = [];

  if (mode === "asynchronous") {
    for (let u = 0; u < N; u++) {
      const x = net.states[u];
      const fx = net.table[u];
      for (let j = 0; j < net.nVars; j++) {
        if (fx[j] > x[j]) {
          const v = u + net.strides[j];
          adj[u].push(v);
          revAdj[v].push(u);
          edges.push([u, v]);
        } else if (fx[j] < x[j]) {
          const v = u - net.strides[j];
          adj[u].push(v);
          revAdj[v].push(u);
          edges.push([u, v]);
        }
      }
    }
  } else {
    for (let u = 0; u < N; u++) {
      const v = net.targetIndices[u];
      if (v !== u) {
        adj[u].push(v);
        revAdj[v].push(u);
        edges.push([u, v]);
      }
    }
  }

  // Iterative Tarjan SCC
  const indices = new Int32Array(N).fill(-1);
  const lowlink = new Int32Array(N);
  const onStack = new Uint8Array(N);
  const tarjanStack = [];
  let indexCounter = 0;
  const sccs = [];

  for (let root = 0; root < N; root++) {
    if (indices[root] !== -1) continue;
    const callStack = [[root, 0]];
    indices[root] = lowlink[root] = indexCounter++;
    tarjanStack.push(root);
    onStack[root] = 1;

    while (callStack.length > 0) {
      const top = callStack[callStack.length - 1];
      const v = top[0];
      const eIdx = top[1];
      const nbrs = adj[v];
      if (eIdx < nbrs.length) {
        top[1] = eIdx + 1;
        const w = nbrs[eIdx];
        if (indices[w] === -1) {
          indices[w] = lowlink[w] = indexCounter++;
          tarjanStack.push(w);
          onStack[w] = 1;
          callStack.push([w, 0]);
        } else if (onStack[w]) {
          if (indices[w] < lowlink[v]) lowlink[v] = indices[w];
        }
      } else {
        callStack.pop();
        if (callStack.length > 0) {
          const parent = callStack[callStack.length - 1][0];
          if (lowlink[v] < lowlink[parent]) lowlink[parent] = lowlink[v];
        }
        if (lowlink[v] === indices[v]) {
          const comp = [];
          while (true) {
            const w = tarjanStack.pop();
            onStack[w] = 0;
            comp.push(w);
            if (w === v) break;
          }
          comp.sort((a, b) => a - b);
          sccs.push(comp);
        }
      }
    }
  }

  const rawAttractors = [];
  for (const comp of sccs) {
    const cset = new Set(comp);
    let terminal = true;
    for (const u of comp) {
      for (const w of adj[u]) {
        if (!cset.has(w)) {
          terminal = false;
          break;
        }
      }
      if (!terminal) break;
    }
    if (terminal) rawAttractors.push(comp);
  }
  rawAttractors.sort((a, b) => {
    const ka = a.length === 1 ? 0 : 1;
    const kb = b.length === 1 ? 0 : 1;
    if (ka !== kb) return ka - kb;
    if (a.length !== b.length) return a.length - b.length;
    return a[0] - b[0];
  });

  // Reverse BFS for basins
  const stateRole = new Int32Array(N).fill(-1); // >=0 attractor idx if inside attractor
  const attractorKind = new Array(rawAttractors.length);
  const weakSets = rawAttractors.map((comp, aIdx) => {
    attractorKind[aIdx] = comp.length === 1 ? "stable" : "cyclic";
    const vis = new Uint8Array(N);
    const q = [];
    for (const s of comp) {
      stateRole[s] = aIdx;
      vis[s] = 1;
      q.push(s);
    }
    let head = 0;
    while (head < q.length) {
      const cur = q[head++];
      for (const prev of revAdj[cur]) {
        if (!vis[prev]) {
          vis[prev] = 1;
          q.push(prev);
        }
      }
    }
    return vis;
  });

  const stateBasins = Array.from({ length: N }, () => []);
  let watershedCount = 0;
  for (let u = 0; u < N; u++) {
    for (let aIdx = 0; aIdx < weakSets.length; aIdx++) {
      if (weakSets[aIdx][u]) stateBasins[u].push(aIdx);
    }
    if (stateBasins[u].length > 1) watershedCount++;
  }

  const attractors = rawAttractors.map((comp, aIdx) => {
    let strictSize = 0;
    let weakSize = 0;
    for (let u = 0; u < N; u++) {
      if (weakSets[aIdx][u]) {
        weakSize++;
        if (stateBasins[u].length === 1) strictSize++;
      }
    }
    return {
      index: aIdx,
      kind: attractorKind[aIdx],
      states: comp,
      strictBasinSize: strictSize,
      weakBasinSize: weakSize,
    };
  });

  const stableCount = attractors.filter((a) => a.kind === "stable").length;
  const cyclicCount = attractors.filter((a) => a.kind === "cyclic").length;

  return {
    mode,
    nStates: N,
    nEdges: edges.length,
    adj,
    edges,
    attractors,
    stableCount,
    cyclicCount,
    watershedCount,
    stateRole,
    stateBasins,
  };
}

export function analyzeInteractions(net) {
  const N = net.nStates;
  const n = net.nVars;
  const localGraphs = new Array(N);
  const witnessMap = new Map(); // key "j:i:sgn" -> Set of state indices

  for (let u = 0; u < N; u++) {
    const x = net.states[u];
    const fx = net.table[u];
    const edgeSet = new Map();

    for (let j = 0; j < n; j++) {
      const stride = net.strides[j];
      if (x[j] < net.maxValues[j]) {
        const fxp = net.table[u + stride];
        for (let i = 0; i < n; i++) {
          const d = fxp[i] - fx[i];
          if (d > 0) edgeSet.set(`${j}:${i}:+`, { source: j, target: i, sign: 1 });
          else if (d < 0) edgeSet.set(`${j}:${i}:-`, { source: j, target: i, sign: -1 });
        }
      }
      if (x[j] > 0) {
        const fxm = net.table[u - stride];
        for (let i = 0; i < n; i++) {
          const d = fx[i] - fxm[i];
          if (d > 0) edgeSet.set(`${j}:${i}:+`, { source: j, target: i, sign: 1 });
          else if (d < 0) edgeSet.set(`${j}:${i}:-`, { source: j, target: i, sign: -1 });
        }
      }
    }

    const locList = Array.from(edgeSet.values()).sort(
      (a, b) => a.source - b.source || a.target - b.target || b.sign - a.sign
    );
    localGraphs[u] = locList;
    for (const [k, e] of edgeSet.entries()) {
      if (!witnessMap.has(k)) witnessMap.set(k, { ...e, witnesses: [] });
      witnessMap.get(k).witnesses.push(u);
    }
  }

  const globalEdges = Array.from(witnessMap.values()).sort(
    (a, b) => a.source - b.source || a.target - b.target || b.sign - a.sign
  );

  const witnessSets = new Map();
  const signedAdj = Array.from({ length: n }, () => []);
  for (const e of globalEdges) {
    const key = `${e.source}:${e.target}:${e.sign > 0 ? "+" : "-"}`;
    witnessSets.set(key, new Set(e.witnesses));
    signedAdj[e.source].push({ target: e.target, sign: e.sign });
  }

  const circuits = [];
  const type1PosMask = new Uint8Array(N);
  const type1NegMask = new Uint8Array(N);
  const localType1Edges = Array.from({ length: N }, () => new Set());

  for (let start = 0; start < n; start++) {
    const stack = [{ u: start, mask: 1 << start, nodes: [start], signs: [] }];
    while (stack.length > 0) {
      const { u, mask, nodes, signs } = stack.pop();
      for (const { target: v, sign: esgn } of signedAdj[u]) {
        if (v === start) {
          const fullSigns = [...signs, esgn];
          let negCnt = 0;
          for (const s of fullSigns) if (s < 0) negCnt++;
          const cSign = negCnt % 2 === 1 ? -1 : 1;

          let common = null;
          for (let k = 0; k < nodes.length; k++) {
            const src = nodes[k];
            const dst = nodes[(k + 1) % nodes.length];
            const key = `${src}:${dst}:${fullSigns[k] > 0 ? "+" : "-"}`;
            const wset = witnessSets.get(key);
            if (common === null) {
              common = new Set(wset);
            } else {
              for (const item of common) {
                if (!wset.has(item)) common.delete(item);
              }
            }
            if (common.size === 0) break;
          }
          const funcStates = common ? Array.from(common).sort((a, b) => a - b) : [];
          circuits.push({
            nodes,
            edgeSigns: fullSigns,
            sign: cSign,
            functionalStates: funcStates,
          });
          for (const stIdx of funcStates) {
            if (cSign > 0) type1PosMask[stIdx] = 1;
            else type1NegMask[stIdx] = 1;
            for (let k = 0; k < nodes.length; k++) {
              const src = nodes[k];
              const dst = nodes[(k + 1) % nodes.length];
              localType1Edges[stIdx].add(`${src}:${dst}:${fullSigns[k] > 0 ? "+" : "-"}`);
            }
          }
        } else if (v > start && !(mask & (1 << v))) {
          stack.push({
            u: v,
            mask: mask | (1 << v),
            nodes: [...nodes, v],
            signs: [...signs, esgn],
          });
        }
      }
    }
  }

  circuits.sort((a, b) => a.nodes.length - b.nodes.length || a.nodes[0] - b.nodes[0]);
  let statesWithType1Pos = 0;
  let statesWithType1Neg = 0;
  for (let u = 0; u < N; u++) {
    if (type1PosMask[u]) statesWithType1Pos++;
    if (type1NegMask[u]) statesWithType1Neg++;
  }

  return {
    localGraphs,
    globalEdges,
    circuits,
    type1PosMask,
    type1NegMask,
    localType1Edges,
    statesWithType1Pos,
    statesWithType1Neg,
    nType1PosCircuits: circuits.filter((c) => c.sign > 0 && c.functionalStates.length > 0).length,
    nType1NegCircuits: circuits.filter((c) => c.sign < 0 && c.functionalStates.length > 0).length,
  };
}

export function verifyConversion(multiNet, boolNet, dynMulti, igMulti, dynBool, igBool) {
  const maxVals = multiNet.maxValues;
  const groups = boolNet.groups;

  // 1. S-symmetry in O(|B^l| * l)
  let sSymmetric = true;
  const symMap = new Map();
  for (let bIdx = 0; bIdx < boolNet.nStates && sSymmetric; bIdx++) {
    const x = boolNet.states[bIdx];
    const fx = boolNet.table[bIdx];
    const yIdx = stateToIndex(hammingProject(x, maxVals), multiNet.strides);
    for (const grp of groups) {
      for (const bi of grp.booleanIndices) {
        const key = `${yIdx}:${grp.parentIndex}:${x[bi]}`;
        const prev = symMap.get(key);
        if (prev === undefined) symMap.set(key, fx[bi]);
        else if (prev !== fx[bi]) {
          sSymmetric = false;
          break;
        }
      }
    }
  }

  // 2. Full STG projection homomorphism psi~
  const multiEdgeSet = new Set(dynMulti.edges.map(([u, v]) => `${u}->${v}`));
  let fullStgHom = true;
  for (const [bu, bv] of dynBool.edges) {
    const mu = stateToIndex(hammingProject(boolNet.states[bu], maxVals), multiNet.strides);
    const mv = stateToIndex(hammingProject(boolNet.states[bv], maxVals), multiNet.strides);
    if (!multiEdgeSet.has(`${mu}->${mv}`)) {
      fullStgHom = false;
      break;
    }
  }

  // 3. Attractor surjection
  const mAttKeys = new Set(dynMulti.attractors.map((a) => a.states.join(",")));
  const bProjKeys = new Set(
    dynBool.attractors.map((a) => {
      const proj = new Set(
        a.states.map((bi) =>
          stateToIndex(hammingProject(boolNet.states[bi], maxVals), multiNet.strides)
        )
      );
      return Array.from(proj)
        .sort((p, q) => p - q)
        .join(",");
    })
  );
  let attrOk = mAttKeys.size === bProjKeys.size;
  if (attrOk) {
    for (const k of mAttKeys) if (!bProjKeys.has(k)) attrOk = false;
  }

  // 4. Local regulation preservation (vs asymptotic f_bar)
  const idxToParent = new Int32Array(boolNet.nVars);
  for (const grp of groups) {
    for (const bi of grp.booleanIndices) idxToParent[bi] = grp.parentIndex;
  }
  let spuriousStates = 0;
  for (let bIdx = 0; bIdx < boolNet.nStates; bIdx++) {
    const yIdx = stateToIndex(hammingProject(boolNet.states[bIdx], maxVals), multiNet.strides);
    const allowed = new Set(
      igMulti.localGraphs[yIdx].map((e) => `${e.source}:${e.target}:${e.sign}`)
    );
    let hasSpurious = false;
    for (const eb of igBool.localGraphs[bIdx]) {
      const pk = `${idxToParent[eb.source]}:${idxToParent[eb.target]}:${eb.sign}`;
      if (!allowed.has(pk)) {
        hasSpurious = true;
        break;
      }
    }
    if (hasSpurious) spuriousStates++;
  }

  return {
    sSymmetric,
    fullStgHom,
    attrOk,
    noSpuriousLocal: spuriousStates === 0,
    spuriousStates,
    type1NegStates: igBool.statesWithType1Neg,
  };
}

export function simulateWalk(net, dyn, startIdx, steps = 20, rngSeed = 42) {
  let state = rngSeed >>> 0;
  const rand = () => {
    state = (1664525 * state + 1013904223) >>> 0;
    return state / 4294967296;
  };
  const path = [startIdx];
  let cur = startIdx;
  for (let t = 0; t < steps; t++) {
    const nbrs = dyn.adj[cur];
    if (!nbrs || nbrs.length === 0) {
      path.push(cur);
    } else {
      const pick = nbrs[Math.floor(rand() * nbrs.length)];
      path.push(pick);
      cur = pick;
    }
  }
  return path;
}

// ---------------------------------------------------------------------------
// Quine-McCluskey minimal DNF synthesis in JS
// ---------------------------------------------------------------------------

function popcount(x) {
  let c = 0;
  let v = x;
  while (v) {
    v &= v - 1;
    c++;
  }
  return c;
}

function varToLatex(v) {
  const m = /^([A-Za-z]+)_?(\d+)$/.exec(v);
  if (m) {
    const base = m[1].length > 1 ? `\\mathrm{${m[1]}}` : m[1];
    return `${base}_{${m[2]}}`;
  }
  return v.length > 1 ? `\\mathrm{${v}}` : v;
}

export function synthesizeBooleanFormulas(boolNet, admissibleOnlyCare = false) {
  const n = boolNet.nVars;
  const N = boolNet.nStates;
  const fullMask = (1 << n) - 1;
  const useCare = admissibleOnlyCare && boolNet.admissibleMask;

  return boolNet.variables.map((varName, varIdx) => {
    const onSet = new Set();
    const dcSet = new Set();
    for (let idx = 0; idx < N; idx++) {
      if (useCare && !boolNet.admissibleMask[idx]) {
        dcSet.add(idx);
      } else if (boolNet.table[idx][varIdx] === 1) {
        onSet.add(idx);
      }
    }
    if (onSet.size === 0) return { variable: varName, bnet: "0", latex: "0", terms: 0 };
    if (onSet.size + dcSet.size === N) return { variable: varName, bnet: "1", latex: "1", terms: 1 };

    // Quine-McCluskey prime implicants
    let current = new Map();
    for (const m of onSet) current.set(`${m}:${fullMask}`, { val: m, mask: fullMask });
    for (const m of dcSet) current.set(`${m}:${fullMask}`, { val: m, mask: fullMask });

    const primesMap = new Map();
    while (current.size > 0) {
      const items = Array.from(current.values());
      const used = new Set();
      const next = new Map();

      const byMaskOnes = new Map();
      for (let i = 0; i < items.length; i++) {
        const it = items[i];
        const key = `${it.mask}:${popcount(it.val & it.mask)}`;
        if (!byMaskOnes.has(key)) byMaskOnes.set(key, []);
        byMaskOnes.get(key).push(i);
      }

      const masks = new Set(items.map((it) => it.mask));
      for (const msk of masks) {
        const maxO = popcount(msk);
        for (let k = 0; k < maxO; k++) {
          const g1 = byMaskOnes.get(`${msk}:${k}`) || [];
          const g2 = byMaskOnes.get(`${msk}:${k + 1}`) || [];
          for (const i1 of g1) {
            const a = items[i1];
            for (const i2 of g2) {
              const b = items[i2];
              const diff = (a.val ^ b.val) & msk;
              if (diff !== 0 && (diff & (diff - 1)) === 0) {
                used.add(i1);
                used.add(i2);
                const nMask = msk & ~diff;
                const nVal = a.val & nMask;
                next.set(`${nVal}:${nMask}`, { val: nVal, mask: nMask });
              }
            }
          }
        }
      }
      for (let i = 0; i < items.length; i++) {
        if (!used.has(i)) {
          const it = items[i];
          primesMap.set(`${it.val}:${it.mask}`, it);
        }
      }
      current = next;
    }

    const primes = Array.from(primesMap.values()).sort(
      (a, b) => popcount(a.mask) - popcount(b.mask) || a.val - b.val
    );
    const uncovered = new Set(onSet);
    const chosen = [];

    // Essential prime implicants + greedy minimum-literal cover
    const covers = primes.map((p) => {
      const s = new Set();
      for (const m of uncovered) {
        if ((m & p.mask) === (p.val & p.mask)) s.add(m);
      }
      return s;
    });

    const chosenSet = new Set();
    let changed = true;
    while (changed && uncovered.size > 0) {
      changed = false;
      for (const m of Array.from(uncovered)) {
        if (!uncovered.has(m)) continue;
        let owner = -1;
        let cnt = 0;
        for (let pi = 0; pi < primes.length; pi++) {
          if (covers[pi].has(m)) {
            owner = pi;
            cnt++;
            if (cnt > 1) break;
          }
        }
        if (cnt === 1) {
          changed = true;
          if (!chosenSet.has(owner)) {
            chosenSet.add(owner);
            chosen.push(primes[owner]);
          }
          for (const covM of covers[owner]) uncovered.delete(covM);
        }
      }
    }

    while (uncovered.size > 0) {
      let bestIdx = -1;
      let bestGain = -1;
      let bestLit = 999;
      for (let pi = 0; pi < primes.length; pi++) {
        if (chosenSet.has(pi)) continue;
        let gain = 0;
        for (const m of covers[pi]) if (uncovered.has(m)) gain++;
        const lit = popcount(primes[pi].mask);
        if (gain > bestGain || (gain === bestGain && lit < bestLit)) {
          bestGain = gain;
          bestLit = lit;
          bestIdx = pi;
        }
      }
      if (bestIdx < 0 || bestGain <= 0) break;
      chosenSet.add(bestIdx);
      chosen.push(primes[bestIdx]);
      for (const covM of covers[bestIdx]) uncovered.delete(covM);
    }

    chosen.sort((a, b) => popcount(a.mask) - popcount(b.mask) || b.val - a.val);

    const bnetTerms = chosen.map((p) => {
      if (p.mask === 0) return "1";
      const lits = [];
      for (let i = 0; i < n; i++) {
        const bit = n - 1 - i;
        if ((p.mask >> bit) & 1) {
          lits.push((p.val >> bit) & 1 ? boolNet.variables[i] : `!${boolNet.variables[i]}`);
        }
      }
      return lits.length === 1 ? lits[0] : `(${lits.join(" & ")})`;
    });
    let bnetStr = bnetTerms.join(" | ");
    if (bnetTerms.length === 1 && bnetStr.startsWith("(") && bnetStr.endsWith(")")) {
      bnetStr = bnetStr.slice(1, -1);
    }

    const latexTerms = chosen.map((p) => {
      if (p.mask === 0) return "1";
      const lits = [];
      for (let i = 0; i < n; i++) {
        const bit = n - 1 - i;
        if ((p.mask >> bit) & 1) {
          const tv = varToLatex(boolNet.variables[i]);
          lits.push((p.val >> bit) & 1 ? tv : `\\neg ${tv}`);
        }
      }
      const term = lits.join(" \\land ");
      return chosen.length > 1 && lits.length > 1 ? `(${term})` : term;
    });

    return {
      variable: varName,
      bnet: bnetStr,
      latex: latexTerms.join(" \\lor "),
      terms: chosen.length,
    };
  });
}

// ---------------------------------------------------------------------------
// File Parsers & Exporters (.tt, .bnet, .ginml, .zginml, .json)
// ---------------------------------------------------------------------------

function parseStateToken(tok, nVars) {
  if (nVars === 1 && /^\d+$/.test(tok)) return [Number(tok)];
  if (tok.includes(",")) {
    const parts = tok.split(",").map(Number);
    if (parts.length !== nVars || parts.some(Number.isNaN)) {
      throw new Error(`Invalid state token '${tok}'.`);
    }
    return parts;
  }
  if (tok.length !== nVars || !/^\d+$/.test(tok)) {
    throw new Error(`Invalid compact state token '${tok}' for ${nVars} variables.`);
  }
  return Array.from(tok, (ch) => Number(ch));
}

export function parseTT(text, name = "custom_tt") {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.split("#")[0].trim())
    .filter(Boolean);
  if (lines.length < 2) throw new Error("Truth table requires a header line and state rows.");
  const variables = lines[0].split(/\s+/);
  const nVars = variables.length;
  const maxValues = new Array(nVars).fill(1);
  const rowMap = new Map();

  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(/\s+/);
    let src;
    let dst;
    if (cols.length === 2) {
      src = parseStateToken(cols[0], nVars);
      dst = parseStateToken(cols[1], nVars);
    } else if (cols.length === 2 * nVars) {
      src = cols.slice(0, nVars).map(Number);
      dst = cols.slice(nVars).map(Number);
    } else {
      throw new Error(`Malformed .tt row at line ${i + 1}: '${lines[i]}'`);
    }
    for (let j = 0; j < nVars; j++) {
      if (src[j] > maxValues[j]) maxValues[j] = src[j];
      if (dst[j] > maxValues[j]) maxValues[j] = dst[j];
    }
    rowMap.set(src.join(","), dst);
  }

  const { states } = enumerateStates(maxValues);
  const table = states.map((s) => {
    const key = s.join(",");
    if (!rowMap.has(key)) throw new Error(`Missing truth-table entry for state (${key}).`);
    return rowMap.get(key);
  });
  return createNetwork({ variables, maxValues, table, name });
}

function evalBoolTokens(tokens, env, knownVars) {
  let pos = 0;
  const peek = () => (pos < tokens.length ? tokens[pos] : null);
  const consume = () => tokens[pos++];

  function parseOr() {
    let v = parseXor();
    while (["|", "||", "+", "OR", "or"].includes(peek())) {
      consume();
      const r = parseXor();
      v = v || r;
    }
    return v;
  }
  function parseXor() {
    let v = parseAnd();
    while (["^", "XOR", "xor"].includes(peek())) {
      consume();
      const r = parseAnd();
      v = Boolean(v ^ r);
    }
    return v;
  }
  function parseAnd() {
    let v = parseNot();
    while (["&", "&&", "*", "AND", "and"].includes(peek())) {
      consume();
      const r = parseNot();
      v = v && r;
    }
    return v;
  }
  function parseNot() {
    if (["!", "~", "NOT", "not"].includes(peek())) {
      consume();
      return !parseNot();
    }
    return parseAtom();
  }
  function parseAtom() {
    if (peek() === "(") {
      consume();
      const v = parseOr();
      if (consume() !== ")") throw new Error("Unclosed '(' in logical formula.");
      return v;
    }
    const tok = consume();
    if (tok === undefined) throw new Error("Unexpected end of logical formula.");
    if (tok.includes(":")) {
      const [vn, lv] = tok.split(":");
      return env[vn] === Number(lv);
    }
    if (knownVars.has(tok)) return env[tok] >= 1;
    if (tok === "0" || tok.toLowerCase() === "false") return false;
    if (tok === "1" || tok.toLowerCase() === "true") return true;
    throw new Error(`Unknown symbol '${tok}' in logical formula.`);
  }
  const out = parseOr();
  if (pos < tokens.length) throw new Error(`Unexpected token '${tokens[pos]}'.`);
  return out;
}

function tokenizeExpr(expr) {
  const re = /(&&|\|\||[!~&|+*^()])|([A-Za-z0-9_]+(?::\d+)?)/g;
  const out = [];
  let m;
  while ((m = re.exec(expr)) !== null) {
    out.push(m[1] || m[2]);
  }
  return out;
}

export function parseBnet(text, name = "custom_bnet") {
  const rules = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.split("#")[0].trim();
    if (!line || /^targets\s*,\s*factors$/i.test(line)) continue;
    const comma = line.indexOf(",");
    if (comma < 0) throw new Error(`Expected 'target, formula' in .bnet line: '${line}'`);
    const v = line.slice(0, comma).trim();
    const expr = line.slice(comma + 1).trim();
    rules.push([v, tokenizeExpr(expr)]);
  }
  if (!rules.length) throw new Error("No Boolean rules found in .bnet input.");
  const variables = rules.map((r) => r[0]);
  const known = new Set(variables);
  const maxValues = new Array(variables.length).fill(1);
  const { states } = enumerateStates(maxValues);
  const table = states.map((st) => {
    const env = {};
    for (let i = 0; i < variables.length; i++) env[variables[i]] = st[i];
    return rules.map(([, toks]) => (evalBoolTokens(toks, env, known) ? 1 : 0));
  });
  return createNetwork({ variables, maxValues, table, name });
}

export function parseGinml(xmlText, name = "ginml_model") {
  const doc = new DOMParser().parseFromString(xmlText, "application/xml");
  const graph = doc.querySelector("graph");
  if (!graph) throw new Error("GINML has no <graph> root.");
  const nodeElems = new Map();
  for (const ne of graph.querySelectorAll("node")) {
    nodeElems.set(ne.getAttribute("id"), ne);
  }
  const nodeOrder = (graph.getAttribute("nodeorder") || "").trim();
  const variables = nodeOrder ? nodeOrder.split(/\s+/) : Array.from(nodeElems.keys());
  const maxValues = variables.map((v) => Number(nodeElems.get(v)?.getAttribute("maxvalue") || 1));
  const knownVars = new Set(variables);

  const incoming = new Map(variables.map((v) => [v, []]));
  for (const edge of graph.querySelectorAll("edge")) {
    const eid = edge.getAttribute("id");
    const src = edge.getAttribute("from");
    const dst = edge.getAttribute("to");
    const effects = (edge.getAttribute("effects") || "").trim();
    if (effects) {
      const ths = effects
        .split(/\s+/)
        .map((p) => Number(p.split(":")[0]))
        .sort((a, b) => a - b);
      for (let i = 0; i < ths.length; i++) {
        const low = ths[i];
        const high = i + 1 < ths.length ? ths[i + 1] - 1 : null;
        incoming.get(dst).push({ ids: ths.length === 1 ? [`${eid}:${low}`, eid] : [`${eid}:${low}`], src, low, high });
      }
    } else {
      const low = Number(edge.getAttribute("minvalue") || 1);
      const maxAttr = edge.getAttribute("maxvalue");
      const high = maxAttr !== null ? Number(maxAttr) : null;
      incoming.get(dst).push({ ids: [eid], src, low, high });
    }
  }

  const refIds = new Set();
  const specs = new Map();
  for (const v of variables) {
    const ne = nodeElems.get(v);
    const baseVal = Number(ne.getAttribute("basevalue") || 0);
    const valExps = [];
    for (const vt of ne.querySelectorAll("value")) {
      const valInt = Number(vt.getAttribute("val"));
      const exps = [];
      for (const et of vt.querySelectorAll("exp")) {
        const s = (et.getAttribute("str") || "").trim();
        if (s) exps.push(tokenizeExpr(s));
      }
      if (exps.length) valExps.push([valInt, exps]);
    }
    const params = new Map();
    for (const pt of ne.querySelectorAll("parameter")) {
      const ids = (pt.getAttribute("idActiveInteractions") || "")
        .trim()
        .split(/\s+/)
        .filter(Boolean)
        .sort();
      for (const id of ids) refIds.add(id);
      params.set(ids.join(" "), Number(pt.getAttribute("val")));
    }
    specs.set(v, { baseVal, valExps, params });
  }

  const resolvedIncoming = new Map();
  for (const [v, list] of incoming.entries()) {
    resolvedIncoming.set(
      v,
      list.map((item) => ({
        iid: item.ids.find((cand) => refIds.has(cand)) || item.ids[0],
        src: item.src,
        low: item.low,
        high: item.high,
      }))
    );
  }

  const { states } = enumerateStates(maxValues);
  const table = states.map((st) => {
    const env = {};
    for (let i = 0; i < variables.length; i++) env[variables[i]] = st[i];
    return variables.map((v) => {
      const { baseVal, valExps, params } = specs.get(v);
      if (valExps.length > 0) {
        for (const [valInt, exps] of valExps) {
          if (exps.some((toks) => evalBoolTokens(toks, env, knownVars))) return valInt;
        }
        return baseVal;
      }
      const active = resolvedIncoming
        .get(v)
        .filter((it) => env[it.src] >= it.low && (it.high === null || env[it.src] <= it.high))
        .map((it) => it.iid)
        .sort()
        .join(" ");
      return params.has(active) ? params.get(active) : baseVal;
    });
  });
  return createNetwork({ variables, maxValues, table, name: graph.getAttribute("id") || name });
}

export async function extractGinmlFromZip(arrayBuffer) {
  const bytes = new Uint8Array(arrayBuffer);
  const view = new DataView(arrayBuffer);
  let offset = 0;
  while (offset + 30 <= bytes.length) {
    const sig = view.getUint32(offset, true);
    if (sig !== 0x04034b50) break;
    const method = view.getUint16(offset + 8, true);
    const compSize = view.getUint32(offset + 18, true);
    const nameLen = view.getUint16(offset + 26, true);
    const extraLen = view.getUint16(offset + 28, true);
    const entryName = new TextDecoder().decode(bytes.subarray(offset + 30, offset + 30 + nameLen));
    const dataStart = offset + 30 + nameLen + extraLen;
    const compData = bytes.subarray(dataStart, dataStart + compSize);

    if (entryName.endsWith(".ginml")) {
      if (method === 0) {
        return new TextDecoder().decode(compData);
      }
      if (method === 8 && typeof DecompressionStream !== "undefined") {
        const ds = new DecompressionStream("deflate-raw");
        const writer = ds.writable.getWriter();
        writer.write(compData);
        writer.close();
        const resp = new Response(ds.readable);
        return await resp.text();
      }
      throw new Error(`Unsupported ZIP compression method ${method}.`);
    }
    offset = dataStart + compSize;
  }
  throw new Error("No .ginml entry found inside .zginml archive.");
}

export function parseAnyNetworkText(text, filename = "custom.tt") {
  const trimmed = text.trim();
  const stem = filename.replace(/\.[^.]+$/, "") || "custom";
  if (trimmed.startsWith("<?xml") || trimmed.startsWith("<gxl")) {
    return parseGinml(trimmed, stem);
  }
  if (trimmed.startsWith("{")) {
    const obj = JSON.parse(trimmed);
    const variables = obj.variables;
    const maxValues = obj.max_values || obj.maxValues;
    const { states } = enumerateStates(maxValues);
    const table = Array.isArray(obj.table)
      ? obj.table
      : states.map((s) => obj.table[formatState(s, maxValues)]);
    return createNetwork({ variables, maxValues, table, name: obj.name || stem });
  }
  const firstActive = trimmed
    .split(/\r?\n/)
    .map((l) => l.split("#")[0].trim())
    .find(Boolean);
  if (firstActive && firstActive.includes(",")) {
    return parseBnet(trimmed, stem);
  }
  return parseTT(trimmed, stem);
}

export function exportTT(net) {
  const rows = [net.variables.join("\t")];
  for (let i = 0; i < net.nStates; i++) {
    rows.push(
      `${formatState(net.states[i], net.maxValues)}\t${formatState(net.table[i], net.maxValues)}`
    );
  }
  return rows.join("\n") + "\n";
}

export function exportBnet(boolNet, admissibleCare = false) {
  const formulas = synthesizeBooleanFormulas(boolNet, admissibleCare);
  return (
    ["targets, factors", ...formulas.map((f) => `${f.variable}, ${f.bnet}`)].join("\n") + "\n"
  );
}

export function exportGinml(boolNet) {
  const formulas = synthesizeBooleanFormulas(boolNet, false);
  const ig = analyzeInteractions(boolNet);
  const gid = (boolNet.name || "model").replace(/[^A-Za-z0-9_]/g, "_");
  const lines = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<!DOCTYPE gxl SYSTEM "http://ginsim.org/GINML_2_2.dtd">',
    '<gxl xmlns:xlink="http://www.w3.org/1999/xlink">',
    `  <graph class="regulatory" id="${gid}" nodeorder="${boolNet.variables.join(" ")}">`,
  ];
  const R = 120;
  formulas.forEach((f, idx) => {
    const ang = (2 * Math.PI * idx) / boolNet.nVars - Math.PI / 2;
    const x = Math.round(180 + R * Math.cos(ang));
    const y = Math.round(180 + R * Math.sin(ang));
    lines.push(`    <node id="${f.variable}" maxvalue="1">`);
    if (f.bnet !== "0") {
      const expr = f.bnet === "1" ? `${f.variable} | !${f.variable}` : f.bnet;
      lines.push('      <value val="1">');
      lines.push(`        <exp str="${expr.replace(/&/g, "&amp;")}"/>`);
      lines.push("      </value>");
    }
    lines.push(`      <nodevisualsetting x="${x}" y="${y}" style=""/>`);
    lines.push("    </node>");
  });
  const pairMap = new Map();
  for (const e of ig.globalEdges) {
    const k = `${e.source}:${e.target}`;
    if (!pairMap.has(k)) pairMap.set(k, new Set());
    pairMap.get(k).add(e.sign);
  }
  for (const [k, sset] of pairMap.entries()) {
    const [si, ti] = k.split(":").map(Number);
    const sv = boolNet.variables[si];
    const tv = boolNet.variables[ti];
    const signStr = sset.size === 2 ? "dual" : sset.has(1) ? "positive" : "negative";
    lines.push(`    <edge id="${sv}:${tv}" from="${sv}" to="${tv}" minvalue="1" sign="${signStr}"/>`);
  }
  lines.push("  </graph>", "</gxl>", "");
  return lines.join("\n");
}

export function exportJSON(net) {
  const tableObj = {};
  for (let i = 0; i < net.nStates; i++) {
    tableObj[formatState(net.states[i], net.maxValues)] = net.table[i];
  }
  return (
    JSON.stringify(
      {
        name: net.name,
        variables: net.variables,
        max_values: net.maxValues,
        conversion_method: net.conversionMethod,
        table: tableObj,
      },
      null,
      2
    ) + "\n"
  );
}

// ---------------------------------------------------------------------------
// Synthetic Multilevel Regulatory Network Generator
// ---------------------------------------------------------------------------

export function generateSyntheticModel({ nGenes = 2, maxLevel = 2, topology = "oscillator_ring", seed = 7 }) {
  const n = Math.max(2, Math.min(3, Number(nGenes)));
  const m = Math.max(1, Math.min(3, Number(maxLevel)));
  const variables = Array.from({ length: n }, (_, i) => `g${i + 1}`);
  const maxValues = new Array(n).fill(m);
  const { states } = enumerateStates(maxValues);

  let rng = (Number(seed) || 1) >>> 0;
  const nextRand = () => {
    rng = (1664525 * rng + 1013904223) >>> 0;
    return rng / 4294967296;
  };

  const thr = Math.max(1, Math.ceil(m / 2));
  const table = states.map((s) => {
    if (topology === "oscillator_ring") {
      // g1 ->(+) g2 ->(+) ... ->(+) gn ->(-) g1
      return s.map((_, i) => {
        const prev = s[(i + n - 1) % n];
        if (i === 0) return prev >= thr ? 0 : m;
        return prev >= thr ? m : 0;
      });
    }
    if (topology === "mutual_toggle") {
      // Cross-inhibition + high-threshold self-activation
      return s.map((val, i) => {
        const otherMax = Math.max(...s.filter((_, j) => j !== i));
        if (val >= m && otherMax < m) return m;
        if (val >= thr && otherMax === 0) return m;
        if (otherMax === 0 && val > 0) return m;
        return 0;
      });
    }
    if (topology === "threshold_cascade") {
      // Graded multi-threshold cascade with terminal negative feedback
      return s.map((_, i) => {
        if (i === 0) return s[n - 1] >= m ? 0 : m;
        return s[i - 1];
      });
    }
    // Seeded random multilevel dynamics
    return s.map(() => Math.floor(nextRand() * (m + 1)));
  });

  return createNetwork({
    variables,
    maxValues,
    table,
    name: `synthetic_${topology}_n${n}_m${m}_s${seed}`,
  });
}
