// Build the thesis paper (.docx) from numbers.json + figures.  usage: node build.js <data_dir> <out.docx>
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  HeadingLevel, BorderStyle, ShadingType, LevelFormat, PageBreak, Footer, PageNumber, TabStopType,
} = require("docx");

const dataDir = process.argv[2];
const outFile = process.argv[3];
const N = JSON.parse(fs.readFileSync(path.join(dataDir, "numbers.json"), "utf8"));
const FIG = (f) => path.join(dataDir, "fig", f);
const FIG1 = process.argv[4]; // original Figure 1 (caching diagram)
const TESTS = process.argv[5] || "all";
const EMBED_MIN = process.argv[6] || null;

// ------------------------------------------------------------------ numbers
const NAME = { full_history: "Full history", rolling_window: "Sliding window", periodic_summary: "Periodic summarisation",
  running_summary: "Incremental summarisation", bm25: "BM25 retrieval", dense: "Dense retrieval", hybrid: "Hybrid retrieval" };
const lc = (s) => (s === "bm25" ? "BM25 retrieval" : NAME[s].toLowerCase());
const B = N.scen.baseline, C = N.scen.conservative, O = N.scen.optimistic;
const order = N.order;
const others = order.filter((s) => s !== "full_history");
const fh = B.full_history;
const usd = (v, d = 3) => "US$" + v.toFixed(d);
const pct = (v, d = 1) => v.toFixed(d) + "%";
const int = (v) => Math.round(v).toLocaleString("en-US");
const x = (v, d = 1) => v.toFixed(d);
const mn = (a) => Math.min(...a), mx = (a) => Math.max(...a);
const tokRatio = others.map((s) => fh.input / B[s].input);
const cheapAlt = others.reduce((a, s) => (B[s].cost < B[a].cost ? s : a), others[0]);
const consOrder = Object.keys(C).sort((a, b) => C[a].cost - C[b].cost);
const consCheapest = consOrder[0];
const nocacheMult = others.map((s) => fh.nocache / B[s].nocache);
const T = (k) => N.scen[k];
const rStar = N.r_hit_star, pStar = N.p_fail_star;
const P = N.presets;
const pr = (k) => P[k];
const flash = pr("v4_flash_peak_official_nov2026"), flashOff = pr("v4_flash_offpeak_official_nov2026"),
  pro = pr("v4_pro_peak_official_nov2026"), proOff = pr("v4_pro_offpeak_official_nov2026"), legacy = pr("ref_hit_10pct_unverified");
const TU = N.turn;
const tw = TU.warm, tcs = TU.cold_sessions, sw = TU.session_warm, scold = TU.session_cold;
const turnOrder = (k) => Object.keys(TU[k]).sort((a, b) => TU[k][a].cost - TU[k][b].cost);
const ctx = N.answer_ctx;
const cpq = N.calls_per_q;
const nq = N.n_questions;
const TQ = N.turn_n_questions;
const TSUB = TQ < nq ? ` (${TQ}-question pilot sample)` : "";
const sessions = cpq.full_history.continuation;
const runsBudget = (costs) => 360 * Object.values(costs).reduce((a, b) => a + b, 0);
const budgetBase = runsBudget(Object.fromEntries(Object.entries(B).map(([k, v]) => [k, v.cost])));
const budgetCons = runsBudget(Object.fromEntries(Object.entries(C).map(([k, v]) => [k, v.cost])));
const budgetFlash = runsBudget(flash.cost);
const accRatio = Object.fromEntries(others.map((s) => [s, B[s].cost / fh.cost]));
const consRatio = C.full_history.cost / C[consCheapest].cost;
const aud = N.audit;
const fhConsRank = C.full_history.rank;
const consWorst = consOrder[consOrder.length - 1];
const fhConsPlace = fhConsRank === 7 ? "the most expensive strategy" : "the second most expensive strategy";
const fhConsBehind = fhConsRank === 7 ? "" : `, just behind ${NAME[consWorst].toLowerCase()},`;
const QT = { "single-session-user": "Single-session (user)", "single-session-assistant": "Single-session (assistant)",
  "single-session-preference": "Single-session (preference)", "multi-session": "Multi-session",
  "temporal-reasoning": "Temporal reasoning", "knowledge-update": "Knowledge update" };

// sanity: claims written in prose below assume these hold; fail loudly if the data disagree
const assert = (c, m) => { if (!c) { console.error("CLAIM CHECK FAILED: " + m); process.exitCode = 2; } };
assert(order[0] === "full_history", "full history cheapest under baseline");
assert(cheapAlt === "dense", "dense is the cheapest alternative");
assert(C.full_history.rank >= 6, "full history among the two most expensive under conservative");
assert(Math.abs(P.config_yaml.cost.full_history - flashOff.cost.full_history) < 1e-9, "main prices = V4-Flash off-peak");
assert(B.periodic_summary.hit_rate < fh.hit_rate && B.periodic_summary.hit_rate > B.running_summary.hit_rate, "H2 hit rate");
assert(B.periodic_summary.cost > fh.cost && B.periodic_summary.cost < B.running_summary.cost, "H2 cost");
assert(turnOrder("cold_sessions").slice(-1)[0] === "full_history", "FH most expensive per-turn cold");
assert(B.running_summary.rank === 7, "incremental summarisation most expensive in main design");
assert(C.full_history.cost / C[consOrder[0]].cost > 1.68, "conservative cost gap exceeds published accuracy ratio 1.68");
assert(sw.running_summary.rank > tcs.running_summary.rank, "incremental summarisation improves under per-turn cold");

// ------------------------------------------------------------------ text helpers
const FONT = "Times New Roman";
// reference list, keyed; printed in order of first citation
const REFS = {
  liu: "N. F. Liu, K. Lin, J. Hewitt, A. Paranjape, M. Bevilacqua, F. Petroni and P. Liang, “Lost in the Middle: How Language Models Use Long Contexts,” Transactions of the Association for Computational Linguistics, vol. 12, pp. 157–173, 2024. https://doi.org/10.1162/tacl_a_00638",
  lme: "D. Wu, H. Wang, W. Yu, Y. Zhang, K.-W. Chang and D. Yu, “LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory,” in Proc. ICLR, 2025. https://arxiv.org/abs/2410.10813",
  locomo: "A. Maharana, D.-H. Lee, S. Tulyakov, M. Bansal, F. Barbieri and Y. Fang, “Evaluating Very Long-Term Conversational Memory of LLM Agents,” in Proc. ACL, 2024. https://arxiv.org/abs/2402.17753",
  mab: "Y. Hu, Y. Wang and J. McAuley, “Evaluating Memory in LLM Agents via Incremental Multi-Turn Interactions,” in Proc. ICLR, 2026. https://arxiv.org/abs/2507.05257",
  patel: "V. Patel, “Supersede: Diagnosing and Training the Memory-Update Gap in LLM Agents,” arXiv:2606.27472, Jun. 2026, preprint. https://arxiv.org/abs/2606.27472",
  wang: "Q. Wang, Y. Fu, Y. Cao, S. Wang, Z. Tian and L. Ding, “Recursively Summarizing Enables Long-Term Dialogue Memory in Large Language Models,” Neurocomputing, vol. 639, art. 130193, 2025. https://doi.org/10.1016/j.neucom.2025.130193",
  memgpt: "C. Packer, S. Wooders, K. Lin, V. Fang, S. G. Patil, I. Stoica and J. E. Gonzalez, “MemGPT: Towards LLMs as Operating Systems,” arXiv:2310.08560, 2023. https://arxiv.org/abs/2310.08560",
  mem0: "P. Chhikara, D. Khant, S. Aryan, T. Singh and D. Yadav, “Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory,” in Proc. ECAI 2025, Frontiers in Artificial Intelligence and Applications. https://doi.org/10.3233/FAIA251160",
  memdelta: "K. Wang, “MemDelta: Controlled Baselines and Hidden Confounds in Agent Memory Evaluation,” arXiv:2606.29914, Jun. 2026, preprint. https://arxiv.org/abs/2606.29914",
  gautam: "I. Gautam and K. K.C., “Retrieval Beats Cheap Structured Memory: A Cost–Retention Study of LLM Agent Memory on Real Long-Conversation Benchmarks,” Preprints.org, Aug. 2026, preprint. https://doi.org/10.20944/preprints202608.1369.v1",
  pk1: "N. Pollertlam and W. Kornsuwannawit, “Beyond the Context Window: A Cost-Performance Analysis of Fact-Based Memory vs. Long-Context LLMs for Persistent Agents,” arXiv:2603.04814, Mar. 2026, preprint. https://arxiv.org/abs/2603.04814",
  pk2: "N. Pollertlam and W. Kornsuwannawit, “Total Recall at What Cost? Benchmarking the Serving Cost of Agentic Memory Systems,” arXiv:2608.11879, Aug. 2026, preprint. https://arxiv.org/abs/2608.11879",
  mishra: "S. Mishra and S. Mishra, “When Does Memory Help? A Cost-Aware Evaluation of Long-Term Memory in Tool-Using LLM Agents,” arXiv:2609.05441, 2026, preprint. https://arxiv.org/abs/2609.05441",
  omri: "Y. Omri, Z. Gan, Z. Broveak, R. Geens, Z. He, A. Pentland, M. Verhelst, T. Weissman and T. Tambe, “Agent Memory: Characterization and System Implications of Stateful Long-Horizon Workloads,” arXiv:2606.06448, 2026, preprint. https://arxiv.org/abs/2606.06448",
  du: "P. Du, “Memory for Autonomous LLM Agents: Mechanisms, Evaluation, and Emerging Frontiers,” arXiv:2603.07670, Mar. 2026, preprint. https://arxiv.org/abs/2603.07670",
  lindenbauer: "T. Lindenbauer, I. Slinko, L. Felder, E. Bogomolov and Y. Zharov, “The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management,” NeurIPS DL4C Workshop, 2025. https://arxiv.org/abs/2508.21433",
  acon: "M. Kang et al., “ACON: Optimizing Context Compression for Long-horizon LLM Agents,” in Proc. ICML, PMLR vol. 306, 2026. https://arxiv.org/abs/2510.00615",
  condense: "R. Chintalapati, S. Raskar, A. Acharya, J. Willard, P. Emami and S. Horawalavithana, “Evaluating Memory Condensation Strategies for Coding Agents in Data-Driven Scientific Discovery,” arXiv:2605.18854, May 2026, preprint. https://arxiv.org/abs/2605.18854",
  satish: "R. Satish, P. Sinha, A. Kawada and N. J. Yadwadkar, “Beyond Token Savings: A Systematic Study of Context Compression in LLM Agents,” arXiv:2609.32961, Sep. 2026, preprint. https://arxiv.org/abs/2609.32961",
  gim: "I. Gim, G. Chen, S.-s. Lee, N. Sarda, A. Khandelwal and L. Zhong, “Prompt Cache: Modular Attention Reuse for Low-Latency Inference,” in Proc. MLSys, 2024. https://arxiv.org/abs/2311.04934",
  vllm: "W. Kwon, Z. Li, S. Zhuang, Y. Sheng, L. Zheng, C. H. Yu, J. E. Gonzalez, H. Zhang and I. Stoica, “Efficient Memory Management for Large Language Model Serving with PagedAttention,” in Proc. ACM SOSP, 2023. https://arxiv.org/abs/2309.06180",
  sglang: "L. Zheng et al., “SGLang: Efficient Execution of Structured Language Model Programs,” in Proc. NeurIPS, 2024. https://arxiv.org/abs/2312.07104",
  lumer: "E. Lumer, F. Nizar, A. Jangiti, K. Frank, A. Gulati, M. Phadate and V. K. Subbiah, “Don’t Break the Cache: An Evaluation of Prompt Caching for Long-Horizon Agentic Tasks,” arXiv:2601.06007, 2026, preprint. https://arxiv.org/abs/2601.06007",
  tokenpilot: "B. Xu et al., “TokenPilot: Cache-Efficient Context Management for LLM Agents,” arXiv:2606.17016, 2026, preprint. https://arxiv.org/abs/2606.17016",
  weinberger: "S. Weinberger and A. Hozez, “Token Reduction Is Not Cost Reduction: An Empirical Study of End-to-End Efficiency in API-Based Coding Agents,” arXiv:2607.12161, Jul. 2026, preprint. https://arxiv.org/abs/2607.12161",
  tracelab: "K. Zhu et al., “TraceLab: Characterizing Coding Agent Workloads for LLM Serving,” arXiv:2606.30560, Jun. 2026, preprint. https://arxiv.org/abs/2606.30560",
  bm25: "S. Robertson and H. Zaragoza, “The Probabilistic Relevance Framework: BM25 and Beyond,” Foundations and Trends in Information Retrieval, vol. 3, no. 4, pp. 333–389, 2009. https://doi.org/10.1561/1500000019",
  dpr: "V. Karpukhin et al., “Dense Passage Retrieval for Open-Domain Question Answering,” in Proc. EMNLP, pp. 6769–6781, 2020. https://arxiv.org/abs/2004.04906",
  rrf: "G. V. Cormack, C. L. A. Clarke and S. Büttcher, “Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods,” in Proc. ACM SIGIR, pp. 758–759, 2009. https://doi.org/10.1145/1571941.1572114",
  bge: "S. Xiao et al., “C-Pack: Packaged Resources to Advance General Chinese Embedding,” arXiv:2309.07597, 2023 (introduces the BGE embedding models). https://arxiv.org/abs/2309.07597",
  deepseek: "DeepSeek, “Models & Pricing” and “Context Caching,” DeepSeek API Documentation, accessed Nov. 2026. https://api-docs.deepseek.com/quick_start/pricing",
  kapoor: "S. Kapoor, B. Stroebl, Z. S. Siegel, N. Nadgir and A. Narayanan, “AI Agents That Matter,” Transactions on Machine Learning Research, 2025. https://arxiv.org/abs/2407.01502",
  mtbench: "L. Zheng et al., “Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena,” in Proc. NeurIPS Datasets and Benchmarks Track, 2023. https://arxiv.org/abs/2306.05685",
  mcnemar: "Q. McNemar, “Note on the Sampling Error of the Difference Between Correlated Proportions or Percentages,” Psychometrika, vol. 12, no. 2, pp. 153–157, 1947. https://doi.org/10.1007/BF02295996",
  holm: "S. Holm, “A Simple Sequentially Rejective Multiple Test Procedure,” Scandinavian Journal of Statistics, vol. 6, no. 2, pp. 65–70, 1979.",
  efron: "B. Efron and R. J. Tibshirani, An Introduction to the Bootstrap. New York, NY, USA: Chapman & Hall, 1993.",
};
// citations: write [@key] or [@a,@b] in the text; numbers are given in order of first appearance
const CITED = [];
function citeText(text) {
  return text.replace(/\[@([a-z0-9_,@]+)\]/g, (_, body) => {
    const nums = body.split(",").map((k) => {
      k = k.replace(/^@/, "");
      if (!(k in REFS)) { console.error("UNKNOWN CITATION KEY: " + k); process.exitCode = 2; }
      if (!CITED.includes(k)) CITED.push(k);
      return CITED.indexOf(k) + 1;
    }).sort((a, b) => a - b);
    const parts = [];
    for (let i = 0; i < nums.length; ) {
      let j = i; while (j + 1 < nums.length && nums[j + 1] === nums[j] + 1) j++;
      parts.push(j - i >= 2 ? `[${nums[i]}]–[${nums[j]}]` : nums.slice(i, j + 1).map((n) => `[${n}]`).join(", "));
      i = j + 1;
    }
    return parts.join(", ");
  });
}
function runs(text, base = {}) {
  // **bold**, *italic*
  text = citeText(text);
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ ...base, text: t.slice(2, -2), bold: true }));
    else out.push(new TextRun({ ...base, text: t.slice(1, -1), italics: true }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const p = (text, o = {}) => new Paragraph({ children: runs(text, o.run || {}), alignment: o.align || AlignmentType.JUSTIFIED,
  spacing: { after: o.after ?? 120, line: 300 }, keepNext: o.keepNext, indent: o.indent });
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const bullet = (t) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, children: runs(t),
  alignment: AlignmentType.JUSTIFIED, spacing: { after: 80, line: 300 } });
let numRef = 0;
const numbered = (items) => { const ref = "num" + (numRef++); return items.map((t) => new Paragraph({
  numbering: { reference: ref, level: 0 }, children: runs(t), alignment: AlignmentType.JUSTIFIED, spacing: { after: 80, line: 300 } })); };
const numberedRefs = [];
const note = (t) => new Paragraph({ children: runs(t, { size: 20, color: "444444" }), spacing: { before: 60, after: 200 } });
let eqn = 0;
const eq = (t) => { eqn += 1; return new Paragraph({ tabStops: [{ type: TabStopType.CENTER, position: 4513 }, { type: TabStopType.RIGHT, position: 9026 }],
  spacing: { before: 120, after: 120 }, children: [new TextRun({ text: "\t" + t, italics: false }), new TextRun("\t(" + eqn + ")")] }); };

let tabN = 0, figN = 0;
const tcap = (t) => { tabN += 1; return new Paragraph({ children: [new TextRun({ text: `Table ${tabN}. `, bold: true }), ...runs(t)],
  spacing: { before: 200, after: 80 }, keepNext: true }); };
function figure(file, widthPx, heightPx, caption, w = 600) {
  figN += 1;
  const buf = fs.readFileSync(file);
  const h = Math.round((w * heightPx) / widthPx);
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 160, after: 60 },
      children: [new ImageRun({ type: "png", data: buf, transformation: { width: w, height: h } })] }),
    new Paragraph({ children: [new TextRun({ text: `Figure ${figN}. `, bold: true }), ...runs(caption)], spacing: { after: 220 },
      alignment: AlignmentType.JUSTIFIED }),
  ];
}
function pngSize(file) { const b = fs.readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; }
const fig = (file, caption, width) => { const [w, h] = pngSize(file); return figure(file, w, h, caption, width); };

const border = { style: BorderStyle.SINGLE, size: 4, color: "999999" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(header, rows, widths, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const nRows = rows.length;
  const cell = (t, i, head, rowIdx) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: head ? { fill: "E8EEF6", type: ShadingType.CLEAR, color: "auto" } : (opts.highlight && opts.highlight(rowIdx) ? { fill: "F3F7FC", type: ShadingType.CLEAR, color: "auto" } : undefined),
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: [new Paragraph({ keepNext: head || rowIdx < nRows - 1, alignment: i === 0 || opts.leftAll ? AlignmentType.LEFT : AlignmentType.CENTER,
      children: runs(String(t), { size: 19, bold: head }) })],
  });
  return new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: header.map((t, i) => cell(t, i, true)) }),
      ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, false, ri)) }))] });
}
const center = (t, o = {}) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: o.after ?? 80 },
  children: [new TextRun({ text: t, size: o.size || 24, bold: o.bold, color: o.color })] });

// sensitivity runs (Section 4.9): each run changes one setting for the strategies it affects
const SENS = N.sens || {};
function sensRows() {
  const runs = [
    ["summary_500", "Summary length 500 tokens", ["periodic_summary", "running_summary"]],
    [null, "Summary length 1,000 tokens (main design)", ["periodic_summary", "running_summary"]],
    ["summary_1500", "Summary length 1,500 tokens", ["periodic_summary", "running_summary"]],
    ["window_4000", "Window 4,000 tokens", ["rolling_window"]],
    [null, "Window 8,000 tokens (main design)", ["rolling_window"]],
    ["window_16000", "Window 16,000 tokens", ["rolling_window"]],
  ];
  const rows = [];
  for (const [key, label, strats] of runs) {
    if (key && !SENS[key]) return null;
    const costs = Object.fromEntries(Object.keys(B).map((s) => [s, B[s].cost]));
    for (const s of strats) if (key) costs[s] = SENS[key].baseline[s].cost;
    const sorted = Object.keys(costs).sort((a, b) => costs[a] - costs[b]);
    for (const s of strats) {
      const ch = 100 * (costs[s] / B[s].cost - 1);
      const ties = Object.keys(B).filter((o) => !strats.includes(o) && B[o].lo <= costs[s] && costs[s] <= B[o].hi);
      const rk = sorted.indexOf(s) + 1;
      const tied = ties.map((o) => sorted.indexOf(o) + 1);
      rows.push({ key, label, s, cost: costs[s], change: ch, rank: rk, ties, cheapest: sorted[0],
        rankLabel: ties.length ? `${Math.min(rk, ...tied)}–${Math.max(rk, ...tied)} (tie)` : String(rk) });
    }
  }
  return rows;
}
const SR = sensRows();
const sget = (key, s) => SR.find((r) => r.key === key && r.s === s);
function sensSection() {
  if (!SR) return [];
  const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + x(Math.abs(v), 0) + "%";
  const fhAlways = SR.every((r) => r.cheapest === "full_history");
  const p5 = sget("summary_500", "periodic_summary"), p15 = sget("summary_1500", "periodic_summary");
  const r5 = sget("summary_500", "running_summary"), r15 = sget("summary_1500", "running_summary");
  const w4 = sget("window_4000", "rolling_window"), w16 = sget("window_16000", "rolling_window");
  const tieText = (r) => `ties with ${r.ties.map((o) => NAME[o].toLowerCase()).join(" and ")} at ${r.label.replace("Summary length ", "")}`;
  const moves = (name, a, b) => {
    const t = [a, b].filter((r) => r.ties.length);
    const base = [a, b].filter((r) => !r.ties.length);
    if (t.length && base.length) return `${name} stays at rank ${base[0].rank} and ${tieText(t[0])}, within the uncertainty of the estimates.`;
    return a.rank === b.rank ? `${name} stays at rank ${a.rank} in both.` : `${name} moves between rank ${Math.min(a.rank, b.rank)} and rank ${Math.max(a.rank, b.rank)}.`;
  };
  return [
    h2("4.9 Sensitivity to summary length and window size"),
    p(`Two settings drive the cost of three strategies and are single choices in the main design. Simulated summaries are 1,000 tokens long, and output costs four times as much as uncached input, so summary length sets much of the cost of both summarisation strategies. The sliding window keeps 8,000 tokens. Both settings were re-simulated on all ${nq} questions: summaries of 500 and 1,500 tokens, and windows of 4,000 and 16,000 tokens. Everything else, including the prices, is unchanged.`),
    tcap(`Cost per conversation when summary length or window size changes (baseline cache, ${nq} questions; rank among all seven strategies, 1 = cheapest)`),
    table(["Setting", "Strategy", "Cost per conversation (US$)", "Change from main design", "Rank"],
      SR.map((r) => [r.label, NAME[r.s], x(r.cost, 4), r.key ? sign(r.change) : "–", r.rankLabel]),
      [2900, 2300, 1500, 1426, 900], { highlight: (i) => !SR[i].key }),
    note("Source: reports/offline7/sensitivity/. Each row changes one setting; the other strategies keep their main-design costs. A tie means the cost lies inside the other strategy's 95% bootstrap interval (Table 5)."),
    p(`Summary length matters, as expected. Going from 1,000 to 500 tokens changes the cost of incremental summarisation by ${sign(r5.change)} and of periodic summarisation by ${sign(p5.change)}; going to 1,500 tokens changes them by ${sign(r15.change)} and ${sign(p15.change)}. ${moves("Periodic summarisation", p5, p15)} ${moves("Incremental summarisation", r5, r15)} The window size moves the sliding window's cost almost in step with the tokens it sends: ${sign(w4.change)} at 4,000 tokens and ${sign(w16.change)} at 16,000, because it gets few cache hits. ${w4.rank === 2 ? `At 4,000 tokens it becomes the cheapest alternative to full history, just ahead of dense retrieval (${usd(w4.cost)} against ${usd(B.dense.cost)}), but with half as much context, which matters for accuracy (Section 4.7). ` : ""}${fhAlways ? "Under the baseline cache full history stays the cheapest strategy in every variant, but the order of the alternatives does move." : "In at least one variant full history is no longer the cheapest strategy under the baseline cache."}`),
  ];
}

// ------------------------------------------------------------------ content
const body = [];
const add = (...xs) => xs.flat().forEach((e) => body.push(e));

// cover
add(center("University of Engineering and Technology (UET), Lahore", { size: 28, bold: true, after: 60 }),
  center("Department of Computer Science", { size: 26, after: 600 }),
  center("MS Thesis Research Paper", { size: 24, after: 600 }),
  center("The Cost of Remembering", { size: 44, bold: true, after: 240 }),
  center("Cost per Correct Answer for Memory and Compaction Strategies in Long-", { size: 30, after: 40 }),
  center("Horizon LLM Agents under Real Prompt-Cache Billing", { size: 30, after: 900 }),
  center("Submitted by", { size: 24, after: 60 }),
  center("Bilal Ghafoor", { size: 28, bold: true, after: 60 }),
  center("MS Computer Science (MSCS), Weekend", { after: 500 }),
  center("Course: Advanced Research Methodologies", { after: 60 }),
  center("27 November 2026"),
  new Paragraph({ children: [new PageBreak()] }));

// abstract
const coldRatio = tcs.full_history.cost / tcs[turnOrder("cold_sessions")[0]].cost;
const coldTimesWord = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][Math.round(coldRatio)] || x(coldRatio, 0);
assert(/summary/.test(turnOrder("cold_sessions")[0]), "abstract/conclusion: a summarisation strategy must be cheapest per-turn with cold sessions");
assert(order[0] === "full_history" && SR.every((r) => r.cheapest === "full_history"), "conclusion: full history must stay first under baseline in every sensitivity variant");
assert(consCheapest === "dense", "conclusion RQ2: dense retrieval must be cheapest under the conservative cache");
add(h1("Abstract"),
  p("An AI assistant that remembers everything looks like the most expensive one to run. Every call resends the whole conversation, so the usual advice is to trim it: keep a recent window, write a summary, or retrieve only what seems relevant. That advice assumes every token costs the same. With prompt caching it doesn't. Providers now bill input they have already seen at a fraction of the price, and a history that only grows at the end is mostly input they have already seen."),
  p(`This paper asks whether that changes which memory strategy is cheapest. I replayed ${nq} long conversations from LongMemEval_S (about 105,000 tokens and ${Math.round(sessions)} sessions each) through seven memory strategies: full history, a sliding window, two kinds of summarisation, and BM25, dense and hybrid retrieval. Every prompt was tokenized exactly and billed with a token-level model of DeepSeek's prefix cache, under several cache scenarios, price ratios and patterns of use.`),
  p(`The result turns the usual advice upside down, but only under the right conditions. Full history sends ${x(mn(tokRatio), 0)} to ${x(mx(tokRatio), 0)} times more tokens than any other strategy, yet it is the cheapest, at ${usd(fh.cost)} per conversation, because ${pct(fh.hit_rate, 0)} of its input is billed at the cached price. Its lead is fragile. It disappears if more than ${pct(100 * pStar.dense)} of cache lookups fail, if cached tokens cost more than ${pct(100 * rStar.dense)} of the normal price, or if the cache is empty when each session begins. When the assistant answers every turn and sessions start cold, full history costs about ${coldTimesWord} times as much as the cheapest option, and summarisation wins.`),
  p("The lesson is simple: a memory strategy cannot be chosen by counting tokens. Its cost depends on the provider's cache rules, the price of cached tokens, and how often users come back. The paper gives the break-even point for each strategy and the accuracy each would need to win on cost per correct answer, which sets clear targets for a measured study."),
  p("**Keywords:** LLM agents, conversational memory, prompt caching, inference cost, retrieval, summarisation, LongMemEval, simulation."));

add(new Paragraph({ children: [new PageBreak()] }), h2("Key findings at a glance"),
  table(["Question", `What the simulation shows (${nq} questions)`], [
    ["Does sending fewer tokens cost less?", `Not necessarily. Full history sends ${x(fh.input / 1e6, 2)} million input tokens per conversation and costs ${usd(fh.cost)}. The sliding window sends ${x(B.rolling_window.input / 1e6, 2)} million and costs ${usd(B.rolling_window.cost)}.`],
    ["Is full history always the cheapest?", "No. It is cheapest only if the cache reuses partial prompts, survives between sessions and is cheap to read. Otherwise it is among the most expensive."],
    ["What is the strongest low-cost alternative?", "Dense retrieval when the assistant is called once per session; summarisation when it is called on every turn."],
    ["What decides the ranking?", "The provider's cache rules, the price of cached tokens, and how often and how far apart the assistant is used."],
    ["What is still unknown?", "Accuracy, and how a real provider cache behaves. Both need measured runs, which are future work."],
  ], [2700, 6326], { leftAll: true }));

// 1 introduction
add(h1("1. Introduction"), h2("1.1 Background"),
  p("Imagine telling an assistant in March that you are vegetarian, that your daughter starts school in September, and that you have moved to a new flat. In June you ask it to plan a family dinner near your new home. A good assistant should simply know all three. Large language models cannot do this on their own. A model remembers nothing between calls, so whatever it should know has to be sent to it again, inside the prompt, every time it is used."),
  p(`The simplest way to do this is to send the whole conversation with every call. Nothing is lost, but the prompt keeps growing. In the benchmark used in this paper [@lme], one user's history reaches about 105,000 tokens over roughly ${Math.round(sessions)} sessions, and resending all of it again and again looks wasteful. This is why memory strategies exist. A sliding window keeps only the most recent turns. Summarisation replaces old turns with a short summary. Retrieval stores the old turns and brings back only the few that look relevant to the current question. Each one sends far fewer tokens than the full history.`),
  p("Most cost comparisons stop there. They count the tokens each strategy sends, multiply by a price, and conclude that the strategy with the fewest tokens is the cheapest [@gautam,@mishra]. That reasoning would be sound if every token cost the same. Today it often does not. Many providers offer prompt caching: if the start of a new prompt is identical to the start of a recent one, that part is billed at a much lower price. At the DeepSeek prices used in this study [@deepseek], a cached input token costs one fiftieth of an uncached one."),
  h2("1.2 Problem statement"),
  p("Prompt caching rewards prompts that grow only at the end, and full history is exactly that kind of prompt. Each new call repeats the previous one and adds a little at the end, so almost all of its input can be served from the cache. The strategies designed to save tokens behave the opposite way. A sliding window drops its oldest turns, a summary is rewritten, and a retrieval step returns different turns each time. In each case the start of the prompt changes, and little of it can be cached (Figure 1)."),
  ...(FIG1 ? fig(FIG1, "Why caching favours some strategies. Each row shows the prompt of one call and of the next. Parts that are unchanged from the start of the prompt are cached and cheap; anything new, rewritten or moved is billed at the full price. S1, S2 and so on are sessions.", 470) : []),
  p("This creates a real possibility that the usual advice is wrong. The strategy that sends the most tokens could be the cheapest in dollars, and a strategy chosen to save money could save almost nothing. Agent studies have already seen this happen: compressing a context can raise the bill because it breaks the cached prefix [@lumer,@weinberger,@satish]. Yet the studies that compare conversational memory strategies either price tokens without a cache discount, assume a fixed discount, or do not control for caching at all [@gautam,@mishra,@pk1,@pk2,@mab], so they cannot show whether, or when, the ranking flips."),
  p("The answer depends on details that token counts hide: whether the provider reuses part of a prompt or only whole requests, how long cached entries survive, how cheap cached tokens are, and how often and how far apart users come back. A developer who ignores them may pick the wrong memory strategy and pay for it on every call."),
  p("The problem this paper addresses is therefore not which memory strategy is best overall, which also depends on accuracy. It is narrower and more practical: how much does prompt-cache billing change the cost ranking of conversational memory strategies, and under which cache rules, prices and patterns of use does each strategy come out cheapest?"),
  h2("1.3 Research gap"),
  p("Section 2 reviews this work in detail, and Table 1 sets the closest studies side by side. Taken together, they leave one question open. The studies of conversational memory each fix a single cache assumption or leave caching uncontrolled, so their cost rankings hold only for that assumption. The studies of caching show how much the cache matters, but they use agent tasks rather than long conversations. Section 2.7 shows that their results agree with one another once the cache assumption is taken into account."),
  p("No study has asked how much the cost ranking of conversational memory strategies depends on cache rules, cached-token prices and usage patterns, with exact token accounting on full-length histories. This paper answers that question by simulation. It does not measure accuracy or real provider billing; it builds and validates the instrument for doing so and states the conditions a measured study has to check."),
  h2("1.4 Research objectives"),
  ...numbered([
    "Compare the cost of seven common memory strategies on the same long conversations, with the same prompt layout and call schedule.",
    "Account for cached, uncached and output tokens exactly, using the model family's own tokenizer and chat template.",
    "Find out whether cache billing changes which strategy is cheapest, and which cache and price assumptions that answer depends on.",
    "Test how the pattern of use (calls per session or per turn, and gaps that empty the cache) changes the ranking.",
    "Translate the cost results into the accuracy each strategy would need to win on cost per correct answer.",
  ]),
  h2("1.5 Research questions"),
  ...numbered([
    "**RQ1.** How much does each of the seven strategies cost per conversation with and without prompt-cache billing, and does cache billing change which strategy is cheapest?",
    "**RQ2.** Which assumptions about the cache and the price of cached tokens does the ranking depend on, and where are the break-even points?",
    "**RQ3.** How does the way the assistant is used, one call per session or one per turn, with or without gaps that empty the cache, change the ranking?",
    "**RQ4.** Given these costs, how much more accurate would a strategy have to be to win on cost per correct answer?",
  ]),
  h2("1.6 Hypotheses"),
  p("The research proposal stated six hypotheses before any simulation was run. Three concern cost and can be tested here; they are restated below. The other three concern accuracy (which strategy answers best, and where the accuracy gap is largest) and are left to the measured study described in Section 8."),
  ...numbered([
    "**H1.** Without caching, full history is by far the most expensive strategy. With cache billing its cost drops sharply and the cost ranking changes.",
    "**H2.** Periodic summarisation falls between full history and incremental summarisation in both cache-hit rate and cost, because its prompt start stays the same between two rewrites.",
    "**H3.** BM25, dense and hybrid retrieval all get very few cache hits, and differences in their cost come from how much text they retrieve.",
  ]),
  h2("1.7 Contributions"),
  ...[
    `A token-exact cost comparison of seven memory strategies on ${nq} full-length LongMemEval_S histories, under one prompt layout, one call schedule and one cache model.`,
    "A map of the conditions that decide the ranking: break-even cached-token prices, the share of failed cache lookups each comparison can tolerate, and the effect of call frequency and cache expiry.",
    "Accuracy thresholds that turn the cost results into concrete, testable targets for measured studies.",
    "An open, tested pipeline that reproduces every result in this paper without an API key and is ready to run against a real provider.",
  ].map(bullet),
  h2("1.8 Scope"),
  p("This is a simulation study. Every cost and cache figure comes from replaying real benchmark conversations through a simulated cache; the model's replies are placeholders, so no accuracy is reported. The paper does not propose a new memory algorithm, and cost per correct answer is not a new metric [@pk2], and reporting cost together with accuracy has been argued for before [@kapoor]. Its contribution is a careful, reproducible account of how cache billing changes the cost of existing strategies, and of what a measured study must establish."));

// 2 literature
const rStarMin = mn(others.map((s) => rStar[s]));
const bm25NoCacheShare = 100 * B.bm25.nocache / fh.nocache;
assert(rStarMin === rStar.dense && rStarMin < 0.1, "synthesis: dense retrieval must set the lowest break-even ratio, below 0.1");
add(h1("2. Literature Review"),
  p("The question of this paper sits where four lines of work meet: studies of how well models use long contexts, memory benchmarks and memory strategies, studies of what memory systems cost, and work on prompt caching. This section reviews each line, then sets the findings side by side to show where they agree, where they disagree, and why. The papers closest to this one are discussed in most detail."),
  h2("2.1 A longer context is not always a better memory"),
  p("Keeping everything in the prompt does not guarantee that the model uses it. Liu et al. [@liu] moved the needed information to different positions in long inputs and found that models answered best when it was near the beginning or the end, and markedly worse when it was in the middle. The LongMemEval authors [@lme] saw the same effect on chat histories: long-context models lost 30% to 60% of their accuracy when they had to read a whole history of about 115,000 tokens instead of only the sessions that held the answer."),
  p("The advantage of full context also depends on the model. In a controlled comparison on LongMemEval_S, Wang [@memdelta] found that full context and plain retrieval were within three points of each other with GPT-4o-mini (49.8% and 47.2%), while the order reversed between other model families. Full history may therefore be expensive without being the most accurate, which is why cost alone cannot settle the choice of strategy, and why this paper turns its cost results into accuracy thresholds rather than a verdict."),
  h2("2.2 Benchmarks for long-term memory"),
  p("LongMemEval [@lme] is the benchmark used here. It has 500 hand-written questions, each hidden in its own timestamped user–assistant history, and tests information extraction, reasoning across sessions, reasoning about time, knowledge updates and abstention. In the standard small setting, LongMemEval_S, a history has about 50 sessions and 115,000 tokens. Answers are graded by a GPT-4o judge that agreed with human experts on more than 97% of checked cases. LoCoMo [@locomo] is the other common benchmark: ten conversations of about 300 turns and 9,000 tokens on average over up to 35 sessions, so its histories are an order of magnitude shorter. MemoryAgentBench [@mab] adds tasks in which information arrives in chunks over many turns."),
  p("These benchmarks measure accuracy. None of them reports cache hits or billed cost as part of its main results; a recent survey notes that none of the current benchmarks systematically reports efficiency metrics alongside effectiveness [@du]. Accuracy also varies by question type in ways that matter for cheap memories. Patel [@patel] found that replacing full context with a small, self-maintained memory lowered accuracy on LongMemEval's knowledge-update questions from 92% to 77% with a frontier model. That figure comes from the short oracle histories, which contain only the evidence sessions; on LongMemEval_S histories the drop was larger (68% to 28% with a smaller model). A cheaper memory can keep serving an outdated fact, so any saving has to be weighed against this risk."),
  h2("2.3 Memory strategies"),
  p("**Summarisation.** Wang et al. [@wang] keep a running summary of earlier dialogue and update it after each session from the previous summary and the new session. On short multi-session dialogues this improved the consistency of responses, while human checks found a few per cent of the summary content to be missing or wrong. MemGPT [@memgpt] uses the same idea when its context fills: old messages are evicted and a new recursive summary is written. Neither paper measures what the summary calls cost; Wang et al. name the cost of calling the model as a limitation. Summaries can also lose facts over time: in the LongMemEval study of commercial assistants, ChatGPT often recorded a fact correctly and later altered it when it compressed the history [@lme]. A summary can be rewritten after every session (incremental) or only every few sessions (periodic); both are tested here."),
  p("**Structured memory.** Mem0 [@mem0] extracts facts from the conversation, updates them and retrieves them when needed. Its answer prompts are short, about 1,800 tokens of memory against 26,000 for full context on LoCoMo, but its reported token saving counts only the tokens used to answer, not the model calls that extract and update the facts. When those calls are counted, the picture changes: Wang [@memdelta] reports that Mem0 matched plain retrieval on LongMemEval_S at about fifty times the write-side cost, and Gautam and K.C. [@gautam] found that a cheap fact extractor was the weakest memory they tested, while a stronger one fixed the quality but cost more than full context on short histories."),
  p("**Retrieval.** Instead of compressing, retrieval stores the original turns and fetches the relevant ones. BM25 [@bm25] ranks turns by shared keywords. Dense retrieval [@dpr] turns each text into a vector with an embedding model [@bge] and ranks by similarity of meaning, so it can match a question to a turn that uses different words; on LongMemEval, dense retrievers found the evidence more often than BM25 [@lme]. Hybrid retrieval combines both rankings, commonly with reciprocal rank fusion [@rrf]."),
  p("The study closest in design to this one is by Gautam and K.C. [@gautam]. They compared seven strategies, including full context, truncation, a running summary and BM25, under one harness and one judge. On LoCoMo, BM25 cut input tokens by 98% and cost to 4.8% of full context while keeping retention level with it (39.4% against 30.6%, not a significant difference). On LongMemEval they used only the short oracle histories, and full context kept a clear lead on temporal and multi-session questions. Their costs were priced from token counts without any cache discount."),
  h2("2.4 The cost of memory systems"),
  p("A second group of studies prices memory directly. Pollertlam and Kornsuwannawit [@pk1] compared a Mem0-based memory with long-context GPT-5-mini on LongMemEval_S. Long context was more accurate (82.4% against 49.0%), and at a 100,000-token context the memory system became cheaper after about ten questions. Two features of their cost model matter here: every question re-reads the same fixed history, and cached input is given a flat 90% discount from the second question on, without measuring cache hits per request. In a later study [@pk2] the same authors compared three memory systems with a rolling window and full-transcript resubmission on generated dialogues of up to 400 turns. A cost model based only on conversation length and message size predicted the two simple baselines well but missed the memory systems' cost by 18% to 69%, and no system was both the cheapest and the most accurate. They reported cost per correct answer, but measured input as total tokens without separating cached from uncached ones."),
  p("Mishra and Mishra [@mishra] measured six memory conditions in tool-using agents with explicit cost accounting and no prompt caching. Replaying the full history cost 2.7 times as much per episode as using no memory, and was never the most economical choice. Omri et al. [@omri] profiled ten memory systems on LongMemEval_S histories on local hardware and found that building the memory dominated the energy use of most LLM-based systems, with energy per correct answer varying by more than 45 times between systems. More generally, Kapoor et al. [@kapoor] argue that agents should be compared on cost and accuracy together, since agents of similar accuracy can differ in cost by almost two orders of magnitude."),
  h2("2.5 Context compaction in agents"),
  p("Work on software and research agents tells a consistent story about compaction. Lindenbauer et al. [@lindenbauer] found that simply hiding old tool outputs halved cost and performed as well as LLM summaries. Chintalapati et al. [@condense] compared eight condensation strategies for coding agents and found that the LLM-based ones increased total token use by 24% to 94% because of the summary calls themselves, with no significant gain in quality. ACON [@acon] learns compression guidelines that cut peak context by 26% to 54%, but its cost figures exclude input caching, and its authors note that compressing the history usually invalidates the existing KV cache."),
  p("Satish et al. [@satish] ran about 35,000 agent runs over 65 compression policies and priced them with a cached-token discount. Policies that used about 0.6 times the tokens of full context still cost 0.71 to 0.95 times as much, and summarisation triggered at a short threshold had an input cost 1.10 times that of keeping everything, because a policy that keeps rewriting the context also keeps destroying the reusable prefix. This is the same mechanism this paper studies, observed in agent tasks rather than in conversational memory."),
  h2("2.6 Prompt caching and real API cost"),
  p("Prompt caching grew out of serving systems that reuse the attention state of a repeated prompt start. Prompt Cache [@gim] precomputes the attention states of reusable prompt segments and cut time to first token by up to eight times on GPUs. vLLM [@vllm] lets requests share the memory blocks of a common prefix, although its own chatbot experiment does not keep a conversation's cache between rounds because that would take memory from other requests. SGLang [@sglang] stores cached prefixes in a radix tree with least-recently-used eviction and reported hit rates of 52% to 74% in production, mostly from shared system prompts and multi-turn chat histories. Commercial APIs expose the same idea as a price: tokens that match a cached prefix are billed at a discount [@deepseek]. Provider internals are not public, so these systems describe the mechanism, not the exact rules a provider applies."),
  p("Studies of billed cost confirm that the discount is large and fragile. Lumer et al. [@lumer] measured prompt caching on long agent tasks across three providers and found cost reductions of 41% to 80%, driven mainly by a long stable system prompt. Among the caching layouts they tested, costs differed by only a few points, but they warn that summarising or pruning old tool calls breaks the cached representation. TokenPilot [@tokenpilot] keeps the prompt prefix byte-identical while removing less useful context, and cut cost by up to 87%. Weinberger and Hozez [@weinberger] showed that compressing about 38% of tool-output tokens in coding agents was followed by a 6.8% rise in billed cost, because the extra turns it caused re-sent the cached context, and cache traffic made up most of the bill."),
  p("Real usage logs show both sides of the cache. In about 4,300 coding-agent sessions, TraceLab [@tracelab] measured a prefix-cache hit rate of 95.7%, yet hits fell off after a few minutes of inactivity and almost every request missed after an hour; cache reads were still the largest part of the cost. These studies establish that caching, context management and cost are tightly connected, but they were done on tool-using and coding agents, not on long-term conversational memory."),
  h2("2.7 Synthesis: why the studies disagree about full history"),
  p("Read together, the cost studies seem to disagree. Most find full history the expensive option and recommend retrieval or summaries [@gautam,@pk1,@pk2,@mishra]. The caching studies find that rewriting the prompt can erase the savings of a smaller context [@lumer,@weinberger,@satish]. MemoryAgentBench [@mab] even estimates cost with caching switched on and still finds BM25 retrieval cheaper than long context."),
  p(`The difference lies in the cache assumption rather than in the strategies. Gautam and K.C. and Mishra and Mishra apply no cache discount; Pollertlam and Kornsuwannawit apply a flat 90% discount in one study and at most a 50% discount, not controlled, in the other; MemoryAgentBench applies a flat 50% to 75% discount. In the terms of this paper, these are price ratios of 0.1 to 1.0 for a cached token, and the break-even analysis of Section 4.4 places every one of them above ${x(rStarMin, 3)}, the ratio at which full history loses first place to dense retrieval. Their conclusions are therefore what this paper's model would predict for their assumptions. The case they leave open is the one that current low-cost providers create: a cached token at one fiftieth of the normal price, partial-prefix reuse inside a message, and a cache that may or may not survive between sessions.`),
  p(`The serving and trace studies add the second half of the answer. Prefix caches are evicted under memory pressure and after periods of inactivity [@vllm,@sglang,@tracelab], and Omri et al. argue that prefix caching fails across sessions for exactly this reason [@omri]. Whether full history benefits from the cache therefore depends on how the assistant is used, not only on the price. This paper tests both factors, the price ratio and the usage pattern, on the same conversations. Without a cache its results agree with the earlier studies: BM25 costs about ${x(bm25NoCacheShare, 0)}% of full history, in line with the 4.8% Gautam and K.C. report on shorter LoCoMo histories.`),
  h2("2.8 Summary of the gap"),
  p("Table 1 sets the closest studies side by side. Each covers part of the question; none varies the cache rules, the cached-token price and the pattern of use for conversational memory strategies on the same full-length histories with exact token accounting.", { keepNext: true }),
  tcap("What the closest studies cover"),
  table(["Study", "Strategies compared", "Histories", "Cache treatment", "Accuracy"], [
    ["Gautam and K.C. [@gautam]", "Seven", "LoCoMo full; LongMemEval oracle only", "None", "Yes"],
    ["Pollertlam and Kornsuwannawit [@pk1]", "Two", "LongMemEval_S, fixed history re-read", "Flat 90% discount, assumed", "Yes"],
    ["Pollertlam and Kornsuwannawit [@pk2]", "Five", "Generated, up to 400 turns", "Total tokens; cache not controlled", "Yes, on separate data"],
    ["Mishra and Mishra [@mishra]", "Six", "Short tool-use task sequences", "None", "Yes (task success)"],
    ["Hu et al. [@mab]", "Three", "Benchmark contexts, questions amortised", "Flat 50–75% discount, estimated", "Yes"],
    ["Omri et al. [@omri]", "Ten", "LongMemEval_S", "Energy on local serving, not billing", "Yes"],
    ["Satish et al. [@satish]", "65 compression policies", "Agent trajectories", "Cached tokens at 10%, estimated", "Yes (task success)"],
    ["Lumer et al. [@lumer]", "No (prompt layouts)", "Agent sessions", "Measured billing", "No"],
    ["This paper", "Seven", "LongMemEval_S, full length", "Token-exact simulation; rules, prices and usage varied", "No (thresholds only)"],
  ], [2426, 1500, 1900, 1900, 1300], { highlight: (i) => i === 8 }));

// 3 method
add(h1("3. Methodology"), h2("3.1 Research design"),
  p("The study is a controlled simulation experiment. The only thing that changes between conditions is the memory strategy. The questions, the prompt layout, the call schedule, the tokenizer, the cache model and the prices are fixed, so a difference in cost can be traced to the strategy. Because the cache model is an assumption, the main results are repeated under several cache scenarios, price settings and call patterns, and every conclusion is stated with the conditions under which it holds. Figure 2 shows the pipeline."),
  ...fig(FIG("fig2_pipeline.png"), "The simulation pipeline. The left column repeats for every session of a conversation; the right column turns the logged token counts into costs. Only the highlighted step, the memory strategy, differs between conditions.", 440),
  h2("3.2 Dataset and sampling"),
  p(`The study uses the cleaned LongMemEval_S benchmark [@lme]. Each of its 500 questions has its own timestamped chat history; in the sample used here a history has about ${Math.round(sessions)} sessions and about 105,000 tokens. Questions fall into six types: single-session user, single-session assistant, single-session preference, multi-session, temporal reasoning and knowledge update.`),
  p(`A fixed sample was drawn once with random seed 2026: ${nq} questions, 20 per type, plus a separate pilot sample of 10 questions used for development. The sample file is frozen; its SHA-256 hash is pinned in a unit test, and an audit script re-draws the sample from the seed and checks that it comes out the same.`),
  h2("3.3 Model, tokenizer and prices"),
  p("The simulated provider is DeepSeek, whose API reports cache-hit and cache-miss input tokens for every request and bills them at different prices [@deepseek]. Prompts are tokenized with the DeepSeek-V3 tokenizer and rendered with its chat template, so token counts and cache prefixes are compared on exact token IDs."),
  p("The prices are DeepSeek's official list prices for its current fast model, deepseek-flash (DeepSeek-V4.1-Flash), at off-peak hours, as published on 27 November 2026 [@deepseek]: US$0.003 per million cache-hit tokens, US$0.15 per million cache-miss tokens and US$0.60 per million output tokens, a hit-to-miss ratio of 1 to 50. These are called the configured prices below. Section 4.5 repeats the analysis at peak prices and for the larger V4-Pro model, and Section 4.4 over a grid of price ratios. Rankings depend only on the ratios between the three prices, not on their level."),
  p("The tokenizer and the priced model do not match: tokens are counted with DeepSeek-V3's tokenizer but billed at V4.1-Flash prices, so the V3 tokenizer is a proxy. It was used because it is published, runs locally without an API key, and is the tokenizer the whole pipeline was built and tested with. If the newer model splits text differently, every token count changes. A difference that is roughly proportional across strategies would rescale all costs without changing their order, because every strategy is counted with the same tokenizer, but this has not been checked; a measured run would use the counts the provider reports."),
  h2("3.4 The seven memory strategies"),
  p("Each strategy only decides what text the model sees. Table 2 lists them with their settings."),
  tcap("Memory strategies and settings"),
  table(["Strategy", "Family", "What the model sees", "Setting", "Start of the prompt"], [
    ["Full history", "Baseline", "The whole conversation so far, in date order", "About 105,000 tokens at the end", "Stable; only grows at the end"],
    ["Sliding window", "Truncation", "The most recent turns only", "Last 8,000 content tokens", "Shifts every session"],
    ["Periodic summarisation", "Compression", "A summary rewritten every 5 sessions, plus the sessions since that rewrite", "Summary capped at 1,500 tokens", "Stable for 5 sessions, then changes"],
    ["Incremental summarisation [@wang]", "Compression", "A summary rewritten after every session, plus the current session", "Summary capped at 1,500 tokens", "Changes every session"],
    ["BM25 retrieval [@bm25]", "Sparse retrieval", "The 10 past turns with the best keyword match, plus the current session", "Top 10 turns", "Changes every call"],
    ["Dense retrieval [@dpr]", "Dense retrieval", "The 10 past turns closest in meaning, plus the current session", "Top 10 turns; bge-small-en-v1.5 [@bge]", "Changes every call"],
    ["Hybrid retrieval [@rrf]", "Sparse + dense", "The 10 past turns from the fused BM25 and dense rankings, plus the current session", "Top 10 turns; reciprocal rank fusion, k = 60", "Changes every call"],
  ], [1700, 1250, 2576, 1800, 1700]),
  p("The research proposal named four strategies: full history, sliding window, incremental summarisation and BM25. Periodic summarisation, dense retrieval and hybrid retrieval were added so that each family is represented by its common variants. Periodic summarisation matters most for the research question, because it is the only compressing strategy whose prompt start stays unchanged for several calls. After the extension the original four strategies still produce byte-identical prompts.", { after: 120 }),
  p(`**Dense and hybrid retrieval.** Every turn is embedded once by a small model that runs on the local machine, so it needs no API and adds nothing to the bill${EMBED_MIN ? ` (embedding all turns of the ${nq} histories took about ${EMBED_MIN} minutes on a laptop CPU)` : ""}. A turn's vector depends only on that turn, so it cannot leak information from later sessions. During a session the search query is the average of that session's turn vectors; for the final question it is the embedded question. Hybrid retrieval ranks past turns twice, by BM25 and by vector similarity, and merges the rankings with reciprocal rank fusion [@rrf].`),
  h2("3.5 Replay procedure"),
  p("Each conversation is replayed in the order it happened. For one question and one strategy:"),
  ...numbered([
    "Sort the sessions by timestamp, so that no strategy ever sees the future.",
    "For each session, build the context with the strategy and make one short continuation call. This call stands for the assistant replying during that session; it is how the cost of carrying memory into every session is counted.",
    "For the two summarisation strategies, make a summary call when a rewrite is due (after every session, or after every fifth session).",
    "After the last session, make the answer call: the strategy's context, the question date and the benchmark question.",
    "Log every call with its prompt token IDs, cache-hit tokens, cache-miss tokens and output tokens.",
  ]),
  p("Every request has the same two-message layout. The system message starts with a run identifier and then gives fixed instructions; the user message holds the strategy's context followed by a fixed instruction. The identifier is unique to each question, strategy and run, so one run can never reuse another's cache and every run pays for its own memory. Replies to continuation calls are never added to the history, so every strategy sees exactly the same conversation."),
  p("This main design, one call per session with sessions replayed back to back, is the most favourable case for caching. Section 4.6 relaxes both parts of it."),
  h2("3.6 Cache simulation"),
  p("The simulator keeps, for each run, the token IDs of recent prompts. When a new prompt arrives it finds the longest shared prefix with a remembered prompt, rounds it down to whole 64-token blocks, and bills that part as cache hits and the rest as misses. Simulated output lengths are fixed: 100 tokens for a continuation, 30 for an answer and 1,000 for a summary. Table 3 lists the three main scenarios. Five further assumption tests change one rule at a time: reuse of whole messages only, reuse of whole earlier requests only, 256-token blocks, a cache-construction delay on its own, and one cache shared by all runs."),
  tcap("Cache scenarios (assumptions, not measurements)"),
  table(["Scenario", "Prefix matching", "Earlier prompts remembered", "Latest prompt already cached", "Lookups that fail", "Purpose"], [
    ["Optimistic", "Any shared token prefix", "All", "Yes", "0%", "Upper bound on the cache benefit"],
    ["Baseline", "Any shared token prefix", "Last 4", "Yes", "0%", "Documented cache behaviour"],
    ["Conservative", "Any shared token prefix", "Last 4", "No", "10%", "Lower bound for a best-effort cache"],
  ], [1400, 1650, 1450, 1450, 1200, 1876]),
  h2("3.7 Cost accounting and metrics"),
  p("Let T_hit, T_miss and T_out be the cache-hit, cache-miss and output tokens of a call, and p_hit, p_miss and p_out the corresponding prices per token. The billed cost of a call is", { keepNext: true }),
  eq("c = T_hit · p_hit + T_miss · p_miss + T_out · p_out"),
  p(`Every benchmark question comes with its own conversation, so the unit of cost is one conversation. A strategy's cost per conversation is the sum of Equation (1) over all of its calls for one conversation, averaged over the ${nq} conversations: carrying the memory through about ${Math.round(sessions)} sessions (one continuation call per session, plus any summary calls) and then answering the conversation's question. It is not the cost of a single answer, which is a small part of it. Because each conversation has exactly one question, cost per conversation and cost per conversation are the same number, and cost per correct answer (Section 3.9) divides it by accuracy. To answer RQ1, a counterfactual cost is computed from the same calls with all input billed at the miss price:`, { keepNext: true }),
  eq("c_nocache = (T_hit + T_miss) · p_miss + T_out · p_out"),
  p("The cache-hit rate is T_hit / (T_hit + T_miss) summed over all calls. Confidence intervals for cost per conversation come from a bootstrap [@efron] with 2,000 resamples over conversations. They cover only the variation between questions, not uncertainty about the cache model itself, which is the larger source of uncertainty; that is examined separately through the cache scenarios, assumption tests and price ratios. Embedding for dense and hybrid retrieval runs locally and is not part of the billed cost."),
  h2("3.8 Break-even analysis"),
  p("Dividing every price by p_miss does not change which strategy is cheaper, so a ranking depends only on r_hit = p_hit / p_miss and r_out = p_out / p_miss. Full history (subscript f) is cheaper than an alternative a exactly when r_hit is below", { keepNext: true }),
  eq("r* = [ (M_a − M_f) + (O_a − O_f) · r_out ] / (H_f − H_a)"),
  p("where H, M and O are the hit, miss and output tokens per conversation. The same comparison gives the share of failed cache lookups that full history can tolerate before it loses."),
  h2("3.9 Accuracy thresholds"),
  p("The main metric of a measured study would be cost per correct answer, the total cost divided by the number of correct answers [@pk2,@kapoor]. Since cost per correct answer equals c / A for accuracy A, strategy f has a lower cost per correct answer than strategy a exactly when", { keepNext: true }),
  eq("A_f / A_a > c_f / c_a"),
  p("The simulated cost ratio therefore fixes how much more accurate one strategy must be than another to win. These are thresholds for a future measurement, not results."),
  h2("3.10 Validation checks"),
  p("Before any cost is reported, the pipeline is checked in four ways."),
  ...[
    "**Input audit.** Every question is replayed through all seven strategies with a stub model. The audit checks that no context contains a later session, that retrieved excerpts come only from earlier sessions, that summary prompts contain only the sessions they should, and that all strategies get the same call schedule, question and date.",
    "**Simulator invariants.** For every call and scenario: hits never exceed the matched prefix, matched prefixes are whole blocks, the first call of every run is a full miss, and the more generous scenario never gets fewer hits.",
    "**Run isolation.** One cache shared by all runs must give exactly the same hits as separate caches, which shows that the run identifier keeps runs apart.",
    `**Unit tests.** ${TESTS} automated tests cover the cache simulator, the cost formulas, chronology and leak detection, sample integrity, token accounting and all seven strategies.`,
  ].map(bullet),
  h2("3.11 Tools and reproducibility"),
  p("The pipeline is written in Python. It records its full configuration, code version and input hashes with every run, and it can be resumed after an interruption. Every number in Section 4 can be reproduced without an API key; the commands are in Appendix A."));

// 4 results
const rows6 = order.map((s) => [NAME[s], int(B[s].input), pct(B[s].hit_rate), `${x(B[s].cost, 4)} (${x(B[s].lo, 4)}–${x(B[s].hi, 4)})`, x(B[s].nocache, 4)]);
add(h1("4. Results"),
  p(`All figures in this section are simulated: token counts are exact, cache hits follow the stated scenario, and costs use the configured prices unless stated otherwise. Results are for the ${nq}-question sample${TQ < nq ? `, except the call-pattern test in Section 4.6, which was run on the ${TQ}-question pilot sample because it makes about five times as many calls` : ""}.`),
  h2("4.1 Validation"),
  tcap("Validation checks"),
  table(["Check", "Scope", "Result"], [
    ["Sample reproduces from the seed; hash unchanged", `${nq} main + 10 pilot questions`, "Pass"],
    ["Future information in any context", "Seven strategies", `Pass (${aud.strategy_inputs.future_leaks} leaks)`],
    ["Current session missing from the context", "Seven strategies", `Pass (${aud.strategy_inputs.current_session_missing} cases)`],
    ["Retrieved excerpts come only from earlier sessions", "BM25, dense, hybrid", `Pass (${aud.strategy_inputs.bm25_excerpt_leaks} leaks)`],
    ["Summary prompts contain only the allowed sessions", "Both summary strategies", `Pass (${aud.strategy_inputs.summary_prompt_violations} violations)`],
    ["Same session order, call schedule, question and date", "Seven strategies", aud.strategy_inputs.identical_call_schedule_all ? "Pass (identical)" : "FAIL"],
    ["Run identifier isolates runs", "Shared-cache test", N.invariants.isolation ? "Pass (hits identical)" : "FAIL"],
    ["Simulator invariants", "All calls, all scenarios", `${N.invariants.passed === N.invariants.n ? "Pass" : "FAIL"} (${N.invariants.passed} of ${N.invariants.n})`],
    ["Unit tests", "Whole code base", `Pass (${TESTS})`],
  ], [4200, 2626, 2200]),
  p(`The audit also found properties of the data that should be disclosed. In ${aud.chronology.n_raw_order_unsorted} of the ${aud.n_questions_audited} audited questions the raw histories are not in time order; the replay sorts them. ${aud.chronology.n_questions_with_sessions_after_question_date ? `In ${aud.chronology.n_questions_with_sessions_after_question_date} questions some sessions are dated after the question date, by at most ${x(aud.chronology.max_days_after_question_date, 1)} days; they are kept, and every strategy replays them alike.` : "No session is dated after its question."} The sliding window's limit counts turn content only, so with session headers its rendered context reaches at most ${int(aud.rolling_window.max_rendered_tokens)} tokens, ${pct(100 * (aud.rolling_window.max_rendered_tokens / 8000 - 1))} above the nominal 8,000.`),
  h2("4.2 Cost of the seven strategies"),
  p(`With the cache working as documented (baseline scenario), full history is the cheapest strategy at ${usd(fh.cost)} per conversation, although it sends far more tokens than any other. Table 5 gives the figures and Figure 3 sets tokens against dollars.`),
  tcap(`Tokens, cache-hit rate and cost per conversation of about ${Math.round(sessions)} sessions plus its question (${nq} questions, baseline cache scenario; 95% bootstrap interval in brackets)`),
  table(["Strategy", "Input tokens per conversation", "Cache-hit rate", "Cost with cache (US$)", "Cost without cache (US$)"], rows6,
    [2300, 1500, 1200, 2326, 1700], { highlight: (i) => i === 0 }),
  note("Source: reports/offline7/main/scenario_summary_SIMULATED.csv."),
  ...fig(FIG("fig3_tokens_vs_cost.png"), "Tokens sent (left) against cost (right) for the seven strategies (baseline cache). Full history sends by far the most tokens, but almost all of them are cached, so it costs the least."),
  p("Three things stand out."),
  bullet(`**Tokens and dollars point in opposite directions.** Full history sends ${x(mn(tokRatio), 0)} to ${x(mx(tokRatio), 0)} times more input tokens than the other strategies. Without a cache it would cost ${usd(fh.nocache)} per conversation, ${x(mn(nocacheMult), 0)} to ${x(mx(nocacheMult), 0)} times more than any other. With the cache it is the cheapest, because ${pct(fh.hit_rate)} of its input is billed at the low price.`),
  bullet(`**Periodic summarisation is the middle case.** About ${pct(B.periodic_summary.hit_rate, 0)} of its input is served from the cache. It costs ${usd(B.periodic_summary.cost)} per conversation against ${usd(B.running_summary.cost)} for incremental summarisation, mainly because it makes about ${x(cpq.periodic_summary.summary, 0)} summary calls per conversation instead of about ${x(cpq.running_summary.summary, 0)}.`),
  bullet(`**Dense retrieval is cheaper than BM25, but not because of caching.** Both get almost no cache hits (${pct(B.dense.hit_rate)} and ${pct(B.bm25.hit_rate)}). Dense retrieval sends ${pct(100 * (1 - B.dense.input / B.bm25.input), 0)} fewer tokens because the turns it selects are shorter. Whether those shorter turns answer the questions as well is unknown until accuracy is measured.`),
  p(`The ranking is stable across question types. Full history is the cheapest strategy in ${Object.values(N.per_type_cheapest).filter((s) => s === "full_history").length} of the 6 types under the baseline scenario (Appendix B).`),
  h2("4.3 The ranking depends on how the cache behaves"),
  p(`Under the conservative scenario the order turns around. Full history becomes ${fhConsPlace} at ${usd(C.full_history.cost)} per conversation${fhConsBehind} and ${lc(consCheapest)} becomes the cheapest at ${usd(C[consCheapest].cost)} (Table 6, Figure 4).`),
  tcap("Cache-hit rate and cost per conversation under the conservative scenario, and cost rank in each scenario (1 = cheapest)"),
  table(["Strategy", "Hit rate, conservative", "Cost, conservative (US$)", "Rank, baseline", "Rank, conservative"],
    order.map((s) => [NAME[s], pct(C[s].hit_rate), x(C[s].cost, 4), String(B[s].rank), String(C[s].rank)]),
    [2500, 1700, 1926, 1450, 1450], { highlight: (i) => i === 0 }),
  ...fig(FIG("fig4_scenarios.png"), "Cost per conversation under two cache assumptions. The two strategies that depend on the cache, full history and periodic summarisation, move; the other five barely change."),
  p(`A drop in full history's hit rate from ${pct(fh.hit_rate)} to ${pct(C.full_history.hit_rate)} is enough to roughly triple its cost, because each uncached token costs fifty times more than a cached one. The conservative scenario combines two things: the latest prompt is not yet cached when the next one arrives, and 10% of lookups fail. ${T("test_build_lag_only").full_history.rank > 1 ? `The construction delay alone already costs full history its lead (${usd(T("test_build_lag_only").full_history.cost)}, rank ${T("test_build_lag_only").full_history.rank}), because in the main design the call that would reuse a session's prompt is the very next one.` : `The construction delay alone raises full history's cost to ${usd(T("test_build_lag_only").full_history.cost)} but leaves it the cheapest.`}`),
  p(`One assumption carries the whole result: that the provider can reuse part of a message as a cached prefix. Every prompt ends with a fixed instruction inside the same user message as the context, so no earlier request is ever a complete prefix of the next. If the provider reused only whole messages${Math.abs(T("test_request_prefix").full_history.cost - T("test_message_boundary").full_history.cost) < 0.001 ? " or whole requests" : ""}, full history would get ${pct(T("test_message_boundary").full_history.hit_rate)} cache hits and cost ${usd(T("test_message_boundary").full_history.cost)} per conversation, about ${x(T("test_message_boundary").full_history.cost / T("test_message_boundary")[cheapAlt].cost, 0)} times the cheapest strategy. Changing the block size to 256 tokens leaves the ranking unchanged (full history ${usd(T("test_block_256").full_history.cost)}, rank ${T("test_block_256").full_history.rank}), and sharing one cache across all runs gives exactly the same hits as separate caches.`),
  h2("4.4 Price sensitivity and break-even points"),
  p(`Rankings depend on the ratio between the cache-hit and cache-miss prices. The configured ratio is 0.020 (1 to 50). Under the baseline scenario full history stays cheaper than a given strategy only while that ratio is below the value in Table 7.`),
  tcap("Hit-to-miss price ratio below which full history is cheaper, and the share of failed cache lookups it can tolerate (baseline scenario, configured prices)"),
  table(["Compared with", "Break-even price ratio r*", "Failed lookups full history can tolerate"],
    others.map((s) => [NAME[s], x(rStar[s], 3), pStar[s] != null ? pct(100 * pStar[s]) : "–"]), [3400, 2800, 2826]),
  ...fig(FIG("fig5_price_ratio.png"), "Cost per conversation as the price of cached tokens rises (baseline cache; miss and output prices fixed). Full history depends heavily on that price; the other strategies hardly at all. Triangles mark the hit-to-miss ratios of V4-Pro and of the earlier deepseek-chat price (Table 8)."),
  p(`Dense retrieval sets the margin. At the configured prices full history needs a cache-hit rate of at least ${pct(100 * N.ref_hit_rate_star)} to stay the cheapest, and the simulation gives it ${pct(fh.hit_rate)}. If more than ${pct(100 * pStar.dense)} of cache lookups failed, or if cached tokens cost more than ${pct(100 * rStar.dense)} of the normal price, dense retrieval would be cheaper.`),
  h2("4.5 Other DeepSeek prices"),
  p("DeepSeek charges double at peak hours and offers a larger model, V4-Pro, at a different price ratio. Table 8 repeats the baseline analysis at each of its official prices [@deepseek], and at the price of its earlier deepseek-chat model, which is no longer listed."),
  tcap("Cost per conversation at DeepSeek's official prices, 27 November 2026 (baseline cache; US$ per million tokens)"),
  table(["Price setting", "Hit / miss / output", "Ratio r_hit", "Full history (US$)", "Cheapest strategy", "Rank of full history"], [
    ["V4-Flash, off-peak (used throughout)", "0.003 / 0.15 / 0.60", x(flashOff.r_hit, 3), x(flashOff.cost.full_history, 4), NAME[flashOff.cheapest], String(flashOff.rank.full_history)],
    ["V4-Flash, peak", "0.006 / 0.30 / 1.20", x(flash.r_hit, 3), x(flash.cost.full_history, 4), NAME[flash.cheapest], String(flash.rank.full_history)],
    ["V4-Pro, off-peak", "0.022 / 0.66 / 1.98", x(proOff.r_hit, 3), x(proOff.cost.full_history, 4), NAME[proOff.cheapest], String(proOff.rank.full_history)],
    ["V4-Pro, peak", "0.044 / 1.32 / 3.96", x(pro.r_hit, 3), x(pro.cost.full_history, 4), NAME[pro.cheapest], String(pro.rank.full_history)],
    ["Earlier deepseek-chat (no longer listed)", "0.028 / 0.28 / 0.42", x(legacy.r_hit, 3), x(legacy.cost.full_history, 4), NAME[legacy.cheapest], String(legacy.rank.full_history)],
  ], [1900, 1800, 1050, 1350, 1750, 1176]),
  note("Source: DeepSeek pricing page [@deepseek], accessed 27 November 2026; results in reports/offline7/main/cost_presets_SIMULATED.csv. Off-peak prices are half of peak; peak hours are 01:00–04:00 and 06:00–10:00 UTC on weekdays. The deepseek-chat price is the late-2025 list price, shown for comparison."),
  p(`Peak prices are exactly double the off-peak ones, so every cost doubles and the ranking stays the same. V4-Pro's ratio of ${x(pro.r_hit, 3)} is close to the break-even point against dense retrieval (${x(rStar.dense, 3)}), so the comparison there is ${pro.cheapest === "full_history" ? "decided by a thin margin" : "already reversed"}; full history ranks ${pro.rank.full_history} of 7. At the earlier deepseek-chat price, where a cached token cost a tenth of an uncached one, ${lc(legacy.cheapest)} is the cheapest and full history ranks ${legacy.rank.full_history} of 7. The same provider's own price changes are enough to move the result.`),
  h2("4.6 Calls per turn and cache expiry"),
  p(`The main design makes one call per session and replays sessions back to back, so the cache never expires. Real use differs in two ways. An assistant answers every user turn, not once per session. And sessions in the benchmark are days apart, so a provider's cache would be empty when a new session begins. Both were tested by a second simulation${TSUB} that makes one call after every user turn (about ${Math.round(tw.full_history.calls)} calls per conversation instead of about ${Math.round(sessions)}) and compares a cache that never expires with one that is empty at the start of every session and warm inside it.`),
  tcap(`Cost per conversation (US$) under four call patterns${TSUB} (cost rank in brackets, 1 = cheapest)`),
  table(["Strategy", "Per session, cache never expires (main design)", "Per session, cold cache at each session", "Per turn, cache never expires", "Per turn, cold cache at each session"],
    order.map((s) => [NAME[s], ...["session_warm", "session_cold", "warm", "cold_sessions"].map((k) => `${x(TU[k][s].cost, 3)} (${TU[k][s].rank})`)]),
    [2226, 1700, 1700, 1700, 1700], { highlight: (i) => i === 0 }),
  note((TQ < nq ? "Source: reports/offline7/turnlevel/turnlevel_summary_SIMULATED.csv." : "Source: reports/offline7/turnlevel_main/turnlevel_summary_SIMULATED.csv.") + " With one call per session and a cold cache at every session no call can find a cache entry, so that column equals the cost without caching." + (TQ < nq ? " The first column agrees with Table 5 to within a few tenths of a cent." : " The first column repeats Table 5.")),
  ...fig(FIG("fig6_replay_patterns.png"), `Cost per conversation under four call patterns${TSUB}. Full history goes from the cheapest strategy in the main design to the most expensive when the cache is cold at the start of each session.`),
  p(`Under the most realistic pattern, one call per turn with a cold cache at each session, full history is the most expensive strategy at ${usd(tcs.full_history.cost)} per conversation, about ${x(tcs.full_history.cost / tcs[turnOrder("cold_sessions")[0]].cost, 0)} times the cheapest. Its cache-hit rate is still high (${pct(tcs.full_history.hit_rate)}), because calls inside a session reuse each other, but the first call of every session pays full price for the whole history.`),
  bullet(`**Full history needs both conditions.** It is cheapest only when the cache survives between sessions and the assistant is called rarely. With a warm cache but one call per turn, ${lc(turnOrder("warm")[0])} is cheaper (${usd(tw[turnOrder("warm")[0]].cost)} against ${usd(tw.full_history.cost)}).`),
  bullet(`**Summarisation gains most from per-turn calls.** Inside a session a summary stays fixed at the start of the prompt, so later turns reuse it. Incremental summarisation moves from rank ${sw.running_summary.rank} in the main design to rank ${tcs.running_summary.rank} under the realistic pattern.`),
  bullet("**Retrieval and the sliding window lose ground.** Their context changes on every call, so they get little reuse even inside a session, and they now pay for about five times as many calls."),
  h2("4.7 How much context each strategy has when it answers"),
  p("The strategies do not give the model the same amount of text when the question is asked (Table 10). This does not affect cost comparisons, but it matters for any accuracy comparison."),
  tcap(`Size of the prompt when the question is answered (${nq} questions)`),
  table(["Strategy", "Mean prompt tokens", "Smallest", "Largest", "Share of full history"],
    Object.keys(ctx).sort((a, b) => ctx[b].mean - ctx[a].mean).map((s) => [NAME[s], int(ctx[s].mean), int(ctx[s].min), int(ctx[s].max), pct(ctx[s].share)]),
    [2826, 1700, 1500, 1500, 1500]),
  note("Summary lengths are simulator placeholders (about 1,000 tokens); real summaries may be up to 1,500 tokens."),
  p(`The sliding window has about ${x(ctx.rolling_window.mean / ctx.dense.mean, 0)} times as much text as dense retrieval and ${x(ctx.rolling_window.mean / ctx.running_summary.mean, 0)} times as much as the incremental summary. Accuracy differences between these strategies would therefore mix two things: the kind of strategy and the amount of text it was given.`),
  h2("4.8 What the costs imply for cost per correct answer"),
  p("By Equation (4), each cost ratio turns into the accuracy ratio a strategy must reach to win on cost per correct answer."),
  bullet(`**Baseline scenario.** Full history is the cheapest per conversation, so another strategy wins only if it is more accurate than full history by at least its cost ratio: ${others.map((s) => `${x(accRatio[s], 2)} times for ${lc(s)}`).join(", ")}.`),
  bullet(`**Conservative scenario.** Full history is ${fhConsRank === 7 ? "the most expensive" : "the second most expensive"}, so it wins against ${lc(consCheapest)} only if it is at least ${x(consRatio, 2)} times as accurate. Even a perfect full-history score would require ${lc(consCheapest)} to answer fewer than ${pct(100 / consRatio, 0)} of questions correctly.`),
  p("Published results give a sense of scale, although they are not predictions for this setup. On LongMemEval, full context scored 82.4% against 49.0% for a fact-based memory system [@pk1], a ratio of 1.68. On knowledge-update questions bounded memory lowered accuracy from 92% to 77% on short histories [@patel], a ratio of 1.19 computed from those figures. On LongMemEval's temporal and multi-session questions, full context scored 53.1% against 42.9% for BM25 and 18.9% for a running summary [@gautam], ratios of 1.24 and 2.81, and in a controlled comparison full context and retrieval were within a few points of each other [@memdelta]. Ratios of this size are comparable to the cost ratios above, so under the baseline scenario the accuracy side could plausibly decide the comparison either way, while under the conservative scenario the cost gap against retrieval is larger than any accuracy gap between full context and retrieval reported so far."),
  ...sensSection(),
  h2("4.10 Status of the hypotheses"),
  tcap("Status of the cost hypotheses"),
  table(["Hypothesis", "Evidence", "Status"], [
    ["H1: caching sharply lowers full-history cost and changes the ranking", `Cost falls by ${pct(100 * (1 - fh.cost / fh.nocache), 0)}; full history moves from rank 7 without cache to rank 1 under the baseline cache. Not when the cache is cold at each session (Table 9).`, "Supported for the main design only"],
    ["H2: periodic summarisation falls between full history and incremental summarisation", `Hit rate ${pct(B.periodic_summary.hit_rate)}, between ${pct(fh.hit_rate)} and ${pct(B.running_summary.hit_rate)}; cost ${usd(B.periodic_summary.cost)}, between ${usd(fh.cost)} and ${usd(B.running_summary.cost)}.`, "Supported"],
    ["H3: retrieval gets few cache hits; cost follows retrieved text", `Hit rates ${pct(mn(["bm25", "dense", "hybrid"].map((s) => B[s].hit_rate)))} to ${pct(mx(["bm25", "dense", "hybrid"].map((s) => B[s].hit_rate)))}; cost order follows input tokens.`, "Supported"],
  ], [3000, 4026, 2000], { leftAll: true }));

// 5 discussion
add(h1("5. Discussion"),
  p("The idea that started this project was simple: caching might make the most wasteful-looking memory strategy the cheapest. The simulation agrees, but only under conditions that are easy to break. The provider must reuse partial prompt prefixes, the cached entry must still be there when the next call arrives, and cached tokens must stay very cheap."),
  p("That makes the finding more useful, not less. If real billing matches the baseline scenario, then the common advice to save money by summarising or truncating is poor advice for this kind of workload. If it matches the conservative scenario, then cost models that assume ideal caching, such as a flat 90% discount [@pk1], overstate the benefit, and retrieval is the economical choice. Either way, token counts alone point to the wrong answer in at least one of the two cases."),
  p(`The results also explain why earlier studies disagree. Without a cache this simulation reproduces their conclusion: full history is by far the most expensive strategy, and BM25 costs about ${x(bm25NoCacheShare, 0)}% of it, close to the 4.8% Gautam and K.C. measured on LoCoMo [@gautam]. With a discount of 50% to 90%, as assumed by Pollertlam and Kornsuwannawit [@pk1] and MemoryAgentBench [@mab], the break-even analysis still favours retrieval. Only when cached tokens become very cheap, as on current DeepSeek prices, and the cache survives between sessions, does full history come out ahead. The earlier results and this one are therefore points on the same curve, not contradictions.`),
  p("Extending the comparison to seven strategies added two insights. First, periodic summarisation shows that the choice is not all or nothing. Rewriting the summary less often keeps part of the prompt stable and recovers about half of the cache benefit while the prompt stays small; the rewrite interval becomes a setting that trades cache reuse against freshness. Second, dense retrieval is a much stronger cost competitor than BM25. It narrows the margin by which full history wins, so the headline now depends on full history keeping a cache-hit rate above about " + pct(100 * N.ref_hit_rate_star, 0) + "."),
  p("The simulation also shows where summarisation spends its money. Incremental summarisation is the most expensive alternative in the main design, not because its prompts are long but because it pays for a summary call after every session and gets no cache hits. This matches what agent studies found: LLM-based condensation adds tokens of its own [@condense,@lindenbauer], and rewriting a context destroys the cached prefix that would otherwise have made it cheap [@satish,@lumer]. When calls are made on every turn, the same stable summary becomes an advantage."),
  p("The call-pattern test adds the most important qualification. The main design is the best case for full history. An assistant used in long sittings with many turns behaves like the warm-cache case; an assistant used for a few turns every few days behaves like the cold case, where full history is the most expensive option. Real traces suggest both cases are common: coding agents reach cache-hit rates above 95% during active work, but almost every request misses after an hour of inactivity [@tracelab]. The answer to RQ3 is therefore that usage matters as much as the strategy itself."),
  p("For practitioners the results suggest a short checklist before choosing a memory strategy to save money:"),
  ...numbered([
    "Find out whether the provider reuses partial prefixes inside a message, and how long cached entries live.",
    "Compute the provider's hit-to-miss price ratio and compare it with the break-even values in Table 7.",
    "Look at how users return: long sittings favour stable prompts such as full history or periodic summaries; short visits days apart favour retrieval or summaries.",
    "Measure the cache-hit rate on a few real conversations before committing; a small drop can triple the cost of a cache-dependent strategy.",
  ]),
  p("None of this says which strategy is best overall, because that needs accuracy. A strategy that costs half as much but answers half as many questions correctly is no cheaper per correct answer. The thresholds in Section 4.8 state exactly how accurate each strategy must be to win, which gives a measured study clear targets."));

// 6 limitations
add(h1("6. Limitations and Threats to Validity"),
  ...[
    "**Simulation is not measurement.** Cache-hit rates come from assumed cache rules. The 10% lookup-failure rate in the conservative scenario is a placeholder, not a measured value.",
    "**No accuracy.** The model's replies are placeholders. Nothing in this paper says how well any strategy answers questions, so no strategy is recommended overall.",
    "**The main design favours full history.** It makes one call per session and never lets the cache expire. Section 4.6 shows that the ranking reverses under other call patterns.",
    ...(TQ < nq ? [`**Call-pattern test on a subsample.** The per-turn simulation in Section 4.6 covers ${TQ} questions, not ${nq}. For the main design the ${TQ}-question and ${nq}-question costs agree closely, but the per-turn figures have not yet been repeated on the full sample.`] : []),
    "**Unequal context at answer time.** The strategies give the model between about 1% and 100% of the history when the question is asked (Table 10).",
    "**Prices.** The prices are DeepSeek's list prices on 27 November 2026 and will change. Every ranking claim is therefore also stated as a function of the price ratio.",
    "**Placeholder output lengths.** Simulated replies have fixed lengths (100 tokens for a continuation, 30 for an answer, 1,000 for a summary). Section 4.9 tests summaries of 500 and 1,500 tokens.",
    "**Tokenizer.** Token counts come from the DeepSeek-V3 tokenizer, used as a proxy for the priced V4.1-Flash model (Section 3.3). Real billing would use the provider's own counts.",
    "**Fixed settings.** Summary length and window size are tested in Section 4.9, but the summary cap (1,500 tokens), rewrite interval (5 sessions) and number of retrieved turns (10) are single choices.",
    "**Embedding model.** The embedding model reads at most 512 tokens of a turn; about one fifth of turns are longer and are ranked on their first part only. The full turn is still shown to the model when retrieved.",
    `**One provider, one benchmark.** Results reflect DeepSeek's cache design and prices and LongMemEval's synthetic dialogues. They may not transfer to other providers or to agents that use tools. The sample has ${nq} questions; bootstrap intervals in Table 5 are narrow, but they reflect only question-to-question variation. The main uncertainty is the cache model, which is why every result is reported under several scenarios.`,
  ].map(bullet));

// 7 conclusion
add(h1("7. Conclusion"),
  p("An assistant that remembers everything looks like the most expensive one to run. This paper asked whether prompt caching changes that, and found that it can, but only under conditions a developer can check. The four research questions are answered as follows."),
  bullet(`**RQ1, cost with and without caching.** In the main design, caching cuts the cost of full history by ${pct(100 * (1 - fh.cost / fh.nocache), 0)} and moves it from the most expensive strategy to the cheapest, at ${usd(fh.cost)} per conversation, even though it sends ${x(mn(tokRatio), 0)} to ${x(mx(tokRatio), 0)} times more tokens than any other. Counting tokens alone gives the wrong ranking.`),
  bullet(`**RQ2, assumptions and break-even points.** The lead is narrow. Full history stays cheapest only while the provider reuses part of a message, its cache-hit rate stays above ${pct(100 * N.ref_hit_rate_star)}, and cached tokens cost less than ${pct(100 * rStar.dense)} of the normal price. Under the conservative cache it becomes ${fhConsPlace}, and ${lc(consCheapest)} the cheapest. Changing the summary length or window size moves the other strategies but leaves full history first under the baseline cache.`),
  bullet(`**RQ3, the pattern of use.** When the assistant answers every turn and each session starts with an empty cache, full history costs about ${coldTimesWord} times as much as the cheapest strategy, and summarisation wins. With one call per session, dense retrieval is the strongest low-cost option.`),
  bullet(`**RQ4, accuracy needed to win.** Under the baseline cache, another strategy beats full history on cost per correct answer only if it is ${x(mn(others.map((s) => accRatio[s])), 2)} to ${x(mx(others.map((s) => accRatio[s])), 2)} times as accurate. Under the conservative cache, full history would need to be ${x(consRatio, 2)} times as accurate as ${lc(consCheapest)}, a larger gap than any accuracy difference between full context and retrieval reported so far.`),
  p("The main contribution is to show, with exact token accounting on full-length histories, that the cost of a memory strategy is not a fixed property of the strategy. It depends on three things that can be checked in advance: whether the provider caches partial prompts, how cheap cached tokens are, and how often and how far apart users return. These results come from simulation; no accuracy was measured and no real bill was paid. The break-even points and accuracy thresholds turn them into concrete targets for the measured study described next."),
  p("So the assistant that remembers everything is sometimes the cheapest one and sometimes the most expensive. The difference lies not in the strategy but in the cache and the user. The take-home message is simple: do not choose a memory strategy by counting tokens. Check how your provider bills cached input and how your users actually return, then choose."));

// 8 future work
add(h1("8. Future Work"),
  p(`**A measured study.** The most important next step is to run the same pipeline against the real API, which requires funding. The design is ready: a one-question smoke test to confirm that full history actually gets partial-prefix cache hits, a ten-question pilot to calibrate the cache scenarios and check the grading, and a full run of ${nq} questions × 7 strategies × 3 runs with LongMemEval's official judge [@lme], a 10% hand check of the judge [@mtbench], McNemar tests with Holm correction for accuracy [@mcnemar,@holm] and bootstrap intervals for cost per correct answer [@efron]. From the simulation, generation for the full run is projected at about US$${Math.round(budgetBase / 5) * 5} to US$${Math.round(budgetCons / 5) * 5} at the configured prices, or about US$${Math.round(budgetFlash / 5) * 5} at V4-Flash peak prices. Accuracy alone can be measured much more cheaply, because the continuation calls exist only to measure cost and their replies never enter the history.`),
  ...[
    "**Equal context budgets.** Give every strategy the same number of tokens at answer time, so that accuracy differences reflect the strategy and not the amount of text.",
    `**Realistic call patterns.** ${TQ < nq ? `Repeat the per-turn simulation on all ${nq} questions, and m` : "M"}easure the per-turn pattern with real gaps between sessions, to see how provider cache lifetimes behave in practice.`,
    "**Cache-friendly prompt layouts.** Place the changing part of the prompt at the end, or keep a stable prefix in front of retrieved text, and measure how much cache benefit the cheaper strategies can recover.",
    "**Vary the settings.** Test several summary rewrite intervals and numbers of retrieved turns, and measure how window size and summary length trade cost against accuracy.",
    "**More providers and benchmarks.** Repeat the comparison on providers with different cache rules and price ratios, on LoCoMo and the longer LongMemEval_M histories, and on tool-using agents.",
    "**Structured memory and stronger retrieval.** Add fact-based memory such as Mem0 [@mem0], larger embedding models and a re-ranking step, including the cost of embedding through a paid API.",
    "**Latency.** Report response time together with cost, because cached prompts are usually also faster.",
  ].map(bullet));

// references (in order of first citation)
{ const unused = Object.keys(REFS).filter((k) => !CITED.includes(k));
  if (unused.length) { console.error("UNCITED REFERENCES: " + unused.join(", ")); process.exitCode = 2; } }
add(h1("References"), ...CITED.map((k, i) => new Paragraph({ children: [new TextRun({ text: `[${i + 1}] ${REFS[k]}`, size: 21 })],
  indent: { left: 540, hanging: 540 }, spacing: { after: 80 } })));

// appendix A
add(h1("Appendix A. Reproducibility"),
  p("All results can be reproduced without an API key. The code is available from the author on request and will be made public on publication."),
  tcap("Reproducibility details"),
  table(["Item", "Value"], [
    ["Sample file SHA-256", aud.sample_file_sha256],
    ["Dataset SHA-256", aud.dataset_sha256],
    ["Sampling seed", "2026"],
    ["Tokenizer", "deepseek-ai/DeepSeek-V3 (local copy, exact chat template)"],
    ["Embedding model", "BAAI/bge-small-en-v1.5, run locally with ONNX"],
    ["Simulated outputs", TQ < nq ? "reports/offline7/main/, reports/offline7/audit/, reports/offline7/turnlevel/" : "reports/offline7/main/, reports/offline7/audit/, reports/offline7/turnlevel_main/"],
    ["Automated tests", `${TESTS} passed`],
  ], [2600, 6426], { leftAll: true }),
  p("Commands, run from the repository root:", { keepNext: true }),
  ...["python scripts/embed_turns.py --sample main",
    "python scripts/audit_inputs.py --samples main pilot --report-dir reports/offline7/audit",
    "python scripts/simulate_scenarios.py --sample main --out experiments/offline_main7 --report-dir reports/offline7/main",
    "python scripts/cost_sensitivity.py --sample main --report-dir reports/offline7/main",
    TQ < nq ? "python scripts/simulate_turn_level.py --sample pilot" : "python scripts/simulate_turn_level.py --sample main --report-dir reports/offline7/turnlevel_main",
    "# sensitivity (Section 4.9); likewise summary_1500, window_4000, window_16000",
    "python scripts/simulate_scenarios.py --sample main --config config/sensitivity/summary_500.yaml --strategies periodic_summary running_summary --out experiments/sens_summary_500 --report-dir reports/offline7/sensitivity/summary_500",
    "python -m pytest"].map((c) => new Paragraph({ children: [new TextRun({ text: c, font: "Courier New", size: 18 })], spacing: { after: 40 } })));

// appendix B
const types = Object.keys(N.per_type);
add(h1("Appendix B. Cost by Question Type"),
  tcap("Cost per conversation (US$) by question type, baseline cache scenario (cheapest in each row in bold)"),
  table(["Question type", ...order.map((s) => NAME[s].replace(" summarisation", " summ.").replace(" retrieval", ""))],
    types.map((t) => { const c = N.per_type[t]; const best = N.per_type_cheapest[t];
      return [QT[t] || t, ...order.map((s) => (s === best ? `**${x(c[s], 4)}**` : x(c[s], 4)))]; }),
    [1920, 1016, 1016, 1016, 1016, 1016, 1016, 1010]),
  note("Source: reports/offline7/main/unit_tokens_SIMULATED.csv, 20 questions per type."));

// ------------------------------------------------------------------ document
const numberingConfig = [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
  style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] }];
for (let i = 0; i < numRef; i++) numberingConfig.push({ reference: "num" + i, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.",
  alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 360 } } } }] });

const doc = new Document({
  creator: "Bilal Ghafoor", title: "The Cost of Remembering",
  styles: {
    default: { document: { run: { font: FONT, size: 24 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: "1F3864" }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "1F3864" }, paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: numberingConfig },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], size: 20 })] })] }) },
    children: body,
  }],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(outFile, b); console.log("wrote", outFile, "tables", tabN, "figures", figN, "equations", eqn); });
