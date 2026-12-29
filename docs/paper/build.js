// Build the thesis paper (.docx) from numbers.json + figures.  usage: node build.js <data_dir> <out.docx>
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  HeadingLevel, BorderStyle, ShadingType, LevelFormat, PageBreak, Footer, PageNumber, TabStopType, SectionType, FootnoteReferenceRun, LineNumberRestartFormat,
} = require("docx");
// IEEE=1 builds the IEEE two-column conference layout from the same text and numbers
const IEEE = process.env.IEEE === "1";
// NEUCOM=1: Elsevier Neurocomputing submission (single-column Word, title page with postal address and
// corresponding author, at most 7 keywords, unshaded tables, line numbers, declarations before the references)
const NEUCOM = !IEEE && process.env.NEUCOM === "1";
const FIGFILES = [];   // figure files in order, for the separate artwork uploads
const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII"];
const ieeeRefs = (t) => t
  .replace(/\bSections ((?:\d+\.\d+(?:, | and )?)+)/g, (_, l) => "Sections " + l.replace(/(\d+)\.(\d+)/g, (_m, a, b) => `${ROMAN[+a]}-${String.fromCharCode(64 + +b)}`))
  .replace(/\bSection (\d+)(?:\.(\d+))?/g, (_, a, b) => `Section ${ROMAN[+a]}${b ? "-" + String.fromCharCode(64 + +b) : ""}`)
  .replace(/\bTables (\d+) and (\d+)/g, (_, a, b) => `Tables ${ROMAN[+a]} and ${ROMAN[+b]}`)
  .replace(/\bTable (\d+)/g, (_, a) => `Table ${ROMAN[+a]}`)
  .replace(/\bFigure (\d+)/g, "Fig. $1");
// IEEE geometry (US Letter): text width 10,440 twips, two 5,040-twip columns with a 360-twip gap
const COLW = 5040, FULLW = 10440, COLPX = 336;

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
  pro = pr("v4_pro_peak_official_nov2026"), proOff = pr("v4_pro_offpeak_official_nov2026"), launch = pr("v4_flash_launch_official_apr2026");
// providers (Section 4.5): ranks among the seven strategies only, using the cheaper of caching on and off
const PV = N.providers;
const PVK = ["deepseek_v41_flash_offpeak", "deepseek_v4_flash_launch", "anthropic_sonnet55_5m", "anthropic_sonnet55_1h", "openai_gpt56_terra", "google_gemini38_flash"];
const PVL = { deepseek_v41_flash_offpeak: "DeepSeek V4.1-Flash, off-peak", deepseek_v4_flash_launch: "DeepSeek V4-Flash, launch price",
  anthropic_sonnet55_5m: "Anthropic Sonnet 5.5, 5-min cache", anthropic_sonnet55_1h: "Anthropic Sonnet 5.5, 1-hour cache",
  openai_gpt56_terra: "OpenAI GPT-5.6 Terra", google_gemini38_flash: "Google Gemini 3.8 Flash" };
const pvC = (k, pat, s) => PV[k].cost[pat][s].best;
const pvRank = (k, pat, s) => 1 + order.filter((t) => pvC(k, pat, t) < pvC(k, pat, s)).length;
const pvCheapest = (k, pat) => order.reduce((a, t) => (pvC(k, pat, t) < pvC(k, pat, a) ? t : a), order[0]);

// cache-friendly layout variants (Section 4.7): each variant is ranked as if it replaced its original
const VAR = N.variants;
const VPAIRS = [["rolling_window", "rolling_window_periodic", "Sliding window, moved every 5 sessions"],
  ["bm25", "bm25_tail", "BM25, retrieved turns last"], ["dense", "dense_tail", "Dense, retrieved turns last"],
  ["hybrid", "hybrid_tail", "Hybrid, retrieved turns last"]];
const VCOLS = ["s:baseline", "s:conservative", "t:warm", "t:cold_sessions"];
const baseCost = (col, st) => (col[0] === "s" ? N.scen[col.slice(2)][st].cost : TU[col.slice(2)][st].cost);
const varCost = (col, v) => (col[0] === "s" ? VAR.session[col.slice(2)][v].cost : VAR.turn[col.slice(2)][v].cost);
const varHit = (col, v) => (col[0] === "s" ? VAR.session[col.slice(2)][v].hit_rate : VAR.turn[col.slice(2)][v].hit_rate);
const baseRank = (col, st) => 1 + order.filter((t) => baseCost(col, t) < baseCost(col, st)).length;
const varRank = (col, base, v) => 1 + order.filter((t) => t !== base && baseCost(col, t) < varCost(col, v)).length;
const pw = "rolling_window_periodic";

// evidence check (Section 4.9)
const EV = N.evidence;
const EVS = ["full_history", "dense", "hybrid", "bm25", "rolling_window", "rolling_window_periodic", "periodic_summary", "running_summary"];
const EVN = { ...NAME, rolling_window_periodic: "Sliding window, moved every 5 sessions" };
const isSum = (k) => k === "periodic_summary" || k === "running_summary";
const evCostMain = (k) => (k === "rolling_window_periodic" ? VAR.session.baseline[k].cost : B[k].cost);
const evCostCold = (k) => (k === "rolling_window_periodic" ? VAR.turn.cold_sessions[k].cost : TU.cold_sessions[k].cost);
const perAns = (c, k) => c / (EV.all[k] / 100);

// free accuracy pilot (Section 4.10)
const AP = N.acc_pilot;
const APS = Object.keys(AP.cpc).sort((a, b) => AP.cpc[a] - AP.cpc[b]);
const apAcc = (k) => AP.correct[k] / AP.n[k];

// real cache hits on NVIDIA's free endpoint (Section 4.11)
const NV = N.nv, NVS = N.nv.s, NVA = N.nv.acc;
const NVK = ["full_history", "periodic_summary", "rolling_window", "dense", "hybrid", "bm25", "running_summary"];
const NVD = N.nv.fh_minus_dense;                            // full history minus dense, per question, measured shares
const nvLost = NVS.full_history.calls_no_hit_after_first;
const nvLater = NVS.full_history.real_calls - NVS.full_history.n_questions;  // calls after the first of each conversation
const nvLostPct = 100 * NVS.full_history.calls_no_hit_though_possible / NVS.full_history.calls_hit_possible;   // only calls that could have hit
const nvUp = 100 * (NVS.full_history.cost_measured_share / NVS.full_history.cost_sim - 1);
// cache-expiry test on the same endpoint (scripts/cache_expiry.py)
const NVE = NV.meta.expiry;
const nvFhGapMin = Math.ceil(NV.meta.max_gap_s_by_strategy.full_history / 60);   // longest pause between full-history calls
const nvFhLostGapMin = Math.ceil(NV.meta.lost_max_gap_s_by_strategy.full_history / 60);
const nvExpHit = N.nv.ex[0].probe_hit_share;
// cache lifetimes on the benchmark's own timestamps, chat layout, coarse units, retrieval depth (v14)
const LS = N.life.session, LTU = N.life.turnlevel, FD = N.fh_dense, GP = N.gaps, CH = N.chat, B21 = N.b2112, TK = N.topk, RW = N.rewrite, PL = N.prov_life;
const LIFES = [["ttl_5m", "5 min"], ["ttl_1h", "1 h"], ["ttl_6h", "6 h"], ["ttl_12h", "12 h"], ["ttl_24h", "1 day"], ["ttl_48h", "2 days"],
  ["ttl_72h", "3 days"], ["ttl_168h", "7 days"], ["ttl_336h", "14 days"], ["never", "Never expires"]];
const lifeBest = (D, l) => Object.keys(D[l]).reduce((a, b) => (D[l][b].cost < D[l][a].cost ? b : a));
const TK_ = (k, st) => (k === 10 ? { cost: B[st].cost, all: N.evidence.all[st], r_star: N.r_hit_star[st], p_star: N.p_fail_star[st] } : TK[String(k)][st]);
// table numbers by key, checked against the captions when they are built
const TN = Object.fromEntries(["studies", "strategies", "scenarios", "validation", "costs", "conservative", "rules", "breakeven", "dsprices", "providers",
  "lifeS", "lifeT", "variants", "context", "evidence", "topk", "nv", "sens", "hyp", "repro", "types", "acc"].map((k, i) => [k, i + 1]));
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
const PR = N.paired, CX = N.chrono_excl, IV = N.interval;
const fhConsRank = C.full_history.rank;
const consWorst = consOrder[consOrder.length - 1];
const fhConsPlace = fhConsRank === 7 ? "the most expensive strategy" : "the second most expensive strategy";
const fhConsBehind = fhConsRank === 7 ? "" : `, against ${usd(C[consWorst].cost)} for ${NAME[consWorst].toLowerCase()},`;
const QT = { "single-session-user": "Single-session (user)", "single-session-assistant": "Single-session (assistant)",
  "single-session-preference": "Single-session (preference)", "multi-session": "Multi-session",
  "temporal-reasoning": "Temporal reasoning", "knowledge-update": "Knowledge update" };

// sanity: claims written in prose below assume these hold; fail loudly if the data disagree
const assert = (c, m) => { if (!c) { console.error("CLAIM CHECK FAILED: " + m); process.exitCode = 2; } };
assert(NV.meta.n_questions === 10 && NV.meta.n_questions_all_strategies === 10 && NVK.every((k) => NVS[k].n_questions === 10 && NVA[k].n === 10), "nv: all seven strategies on all 10 questions");
assert(NVD.n === 10 && NVD.n_dense_cheaper === 10 && NVD.lo > 0 && NVK.every((k) => k === "dense" || NVS.dense.cost_measured_share < NVS[k].cost_measured_share), "nv: dense cheapest of seven, and cheaper than full history on every question");
assert(NVK.every((k) => NVS[k].real_calls === NVS[k].sim_calls), "nv: real run makes exactly the simulated calls");
assert(["dense", "hybrid", "bm25", "running_summary"].every((k) => NVS[k].real_hit_share === 0), "nv: retrieval and running summary no hits");
assert(NVS.full_history.real_hit_share > NVS.periodic_summary.real_hit_share && NVS.periodic_summary.real_hit_share > NVS.rolling_window.real_hit_share && NVS.rolling_window.real_hit_share > 0, "nv: same hit ranking as simulator");
assert(NV.meta.repeat_max_abs_diff_pp < 1, "nv: repeat within 1 point");
assert(Math.abs(NVS.full_history.real_hit_share - NVS.full_history.sim_hit_share) < 0.015 && NV.meta.max_prompt_tokens <= 110000, "nv: full history within 1.5 points of the prediction");
assert(NVE.survived_max_min === 5 && NVE.expired_min_min === 15 && NVE.controls_all_hit && NVE.monotone, "expiry: lasts 5 to 15 min, controls hit");
assert(nvFhGapMin <= NVE.survived_max_min && nvFhGapMin === 3 && nvFhLostGapMin === 3, "expiry: no full-history pause longer than the cache lifetime");
assert(pct(100 * nvExpHit, 0) === "98%" && NVE.prompt_tokens === 25840, "expiry: prompt size and hit share");
assert(["periodic_summary", "rolling_window"].every((k) => NVS.full_history.cost_measured_share < NVS[k].cost_measured_share), "nv: FH still cheaper than periodic and window");
assert(NVA.full_history.correct > NVA.periodic_summary.correct && NVA.periodic_summary.correct > NVA.rolling_window.correct && NVA.rolling_window.correct - NVA.rolling_window.correct_abs === 1, "nv accuracy pattern");
assert(order[0] === "full_history", "full history cheapest under baseline");
assert(cheapAlt === "dense", "dense is the cheapest alternative");
assert(C.full_history.rank >= 6, "full history among the two most expensive under conservative");
assert(Math.abs(P.config_yaml.cost.full_history - flashOff.cost.full_history) < 1e-9, "main prices = V4-Flash off-peak");
assert(B.periodic_summary.hit_rate < fh.hit_rate && B.periodic_summary.hit_rate > B.running_summary.hit_rate, "H2 hit rate");
assert(B.periodic_summary.cost > fh.cost && B.periodic_summary.cost < B.running_summary.cost, "H2 cost");
assert(turnOrder("cold_sessions").slice(-1)[0] === "full_history", "FH most expensive per-turn cold");
assert(B.running_summary.rank === 7, "incremental summarisation most expensive in main design");
assert(sw.running_summary.rank > tcs.running_summary.rank, "incremental summarisation improves under per-turn cold");
assert(PVK.every((k) => pvRank(k, "warm", "full_history") > 1), "FH never cheapest for any provider even with warm cache");
assert(PVK.every((k) => pvRank(k, "warm", "full_history") >= pvRank("deepseek_v41_flash_offpeak", "warm", "full_history")), "best FH rank at DeepSeek current price");
assert(pvRank("openai_gpt56_terra", "warm", "full_history") === pvRank("google_gemini38_flash", "warm", "full_history"), "OpenAI and Google same FH rank");
assert(pvRank("anthropic_sonnet55_5m", "warm", "full_history") < pvRank("openai_gpt56_terra", "warm", "full_history"), "Anthropic better than OpenAI for FH");
assert(launch.rank.full_history >= 6 && launch.cheapest !== "full_history", "launch price reverses result");
assert(varRank("s:baseline", "rolling_window", pw) === 2 && varCost("s:baseline", pw) < 0.6 * B.rolling_window.cost, "periodic window: rank 2, cost roughly halved");
assert(order.every((t) => varCost("t:warm", pw) < TU.warm[t].cost), "periodic window cheapest of all per-turn warm");
assert(varRank("t:cold_sessions", "rolling_window", pw) < TU.cold_sessions.rolling_window.rank, "periodic window improves per-turn cold");
assert(VPAIRS.slice(1).every(([b, v]) => VCOLS.every((c) => varCost(c, v) >= baseCost(c, b) - 1e-9)), "tail layouts never cheaper");
assert(VPAIRS.slice(1).every(([b, v]) => varHit("t:warm", v) < TU.warm[b].hit_rate), "tail layouts fewer hits per turn");
assert(VPAIRS.slice(1).every(([b, v]) => varHit("s:baseline", v) < 0.5), "tail layouts ~0 hits per session");
assert(EV.all.full_history === 100, "evidence: full history keeps all evidence");
assert(["bm25", "dense", "hybrid"].every((k) => EV.all[k] >= 60 && EV.all[k] < 100) && EV.all.bm25 < EV.all.hybrid, "evidence: retrieval range");
assert(pct(EV.all.bm25, 0) === "68%" && pct(EV.all.hybrid, 0) === "78%" && pct(EV.all.rolling_window, 0) === "6%", "abstract: evidence 68-78% retrieval, 6% window");
assert(["bm25", "dense", "hybrid"].every((k) => EV.all[k] === EV.all[k + "_tail"]), "evidence: tail variants identical");
assert(EV.all.rolling_window_periodic < 15, "evidence: periodic window rarely keeps answer");
assert(["dense", "hybrid", "bm25", "rolling_window", "rolling_window_periodic"].every((k) => perAns(evCostMain(k), k) > fh.cost), "evidence: FH cheapest per answerable question, main design");
assert(perAns(evCostCold("dense"), "dense") < tcs.full_history.cost, "evidence: dense cheaper per answerable question, per-turn cold");
assert(EV.by_type["single-session-preference"].bm25 <= 30, "evidence: BM25 weak on preference");
assert(APS[0] === "full_history", "pilot: full history lowest cost per correct answer");
assert(["full_history", "dense", "hybrid", "bm25"].every((k) => AP.correct[k] === 8 && AP.n[k] === 10), "pilot: 8/10 for FH and retrieval");
assert(AP.correct.rolling_window === 1 && AP.correct_nonabs.rolling_window === 0, "pilot: sliding window 1/10, none outside abstention");
assert(AP.correct.periodic_summary <= 4 && AP.correct.running_summary <= 4, "pilot: summaries 30-40%");
assert(AP.temporal_correct === 0, "pilot: no strategy answered a temporal question");
assert(AP.meta.hand_check.agreement === 1 && AP.meta.hand_check.n === 7, "pilot: hand check 7/7");
assert(AP.meta.n_questions === 10 && AP.meta.n_abstention === 2, "pilot: 10 questions, 2 abstention");
assert(NVA.dense.correct === 9 && NVA.bm25.correct === 8 && NVA.hybrid.correct === 8 && NVA.full_history.correct === 7 && NVA.running_summary.correct === 5 && NVA.periodic_summary.correct === 4 && NVA.rolling_window.correct === 3, "pilot 2: counts used in Appendix C and the Fisher tests");
assert(AP.correct.periodic_summary === 3 && AP.correct.rolling_window === 1, "pilot 1: Fisher tests in the text");

// ------------------------------------------------------------------ text helpers
const FONT = "Times New Roman";
// reference list, keyed; printed in order of first citation
const REFS = {
  liu: "N. F. Liu, K. Lin, J. Hewitt, A. Paranjape, M. Bevilacqua, F. Petroni and P. Liang, “Lost in the Middle: How Language Models Use Long Contexts,” Transactions of the Association for Computational Linguistics, vol. 12, pp. 157–173, 2024. https://doi.org/10.1162/tacl_a_00638",
  lme: "D. Wu, H. Wang, W. Yu, Y. Zhang, K.-W. Chang and D. Yu, “LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory,” in Proc. ICLR, 2025. https://arxiv.org/abs/2410.10813",
  locomo: "A. Maharana, D.-H. Lee, S. Tulyakov, M. Bansal, F. Barbieri and Y. Fang, “Evaluating Very Long-Term Conversational Memory of LLM Agents,” in Proc. ACL, 2024. https://arxiv.org/abs/2402.17753",
  mab: "Y. Hu, Y. Wang and J. McAuley, “Evaluating Memory in LLM Agents via Incremental Multi-Turn Interactions,” in Proc. ICLR, 2026. https://arxiv.org/abs/2507.05257",
  patel: "V. Patel, “Supersede: Diagnosing and Training the Memory-Update Gap in LLM Agents,” arXiv:2606.27472, Jun. 2026, preprint. https://arxiv.org/abs/2606.27472",
  memdelta: "K. Wang, “MemDelta: Controlled Baselines and Hidden Confounds in Agent Memory Evaluation,” arXiv:2606.29914, Jun. 2026, preprint. https://arxiv.org/abs/2606.29914",
  condense: "R. Chintalapati, S. Raskar, A. Acharya, J. Willard, P. Emami and S. Horawalavithana, “Evaluating Memory Condensation Strategies for Coding Agents in Data-Driven Scientific Discovery,” arXiv:2605.18854, May 2026, preprint. https://arxiv.org/abs/2605.18854",
  du: "P. Du, “Memory for Autonomous LLM Agents: Mechanisms, Evaluation, and Emerging Frontiers,” arXiv:2603.07670, Mar. 2026, preprint. https://arxiv.org/abs/2603.07670",
  wang: "Q. Wang, Y. Fu, Y. Cao, S. Wang, Z. Tian and L. Ding, “Recursively Summarizing Enables Long-Term Dialogue Memory in Large Language Models,” Neurocomputing, vol. 639, art. 130193, 2025. https://doi.org/10.1016/j.neucom.2025.130193",
  memgpt: "C. Packer, S. Wooders, K. Lin, V. Fang, S. G. Patil, I. Stoica and J. E. Gonzalez, “MemGPT: Towards LLMs as Operating Systems,” arXiv:2310.08560, 2023. https://arxiv.org/abs/2310.08560",
  mem0: "P. Chhikara, D. Khant, S. Aryan, T. Singh and D. Yadav, “Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory,” in Proc. ECAI 2025, Frontiers in Artificial Intelligence and Applications. https://doi.org/10.3233/FAIA251160",
  gautam: "I. Gautam and K. K.C., “Retrieval Beats Cheap Structured Memory: A Cost–Retention Study of LLM Agent Memory on Real Long-Conversation Benchmarks,” Preprints.org, Aug. 2026, preprint. https://doi.org/10.20944/preprints202608.1369.v1",
  pk1: "N. Pollertlam and W. Kornsuwannawit, “Beyond the Context Window: A Cost-Performance Analysis of Fact-Based Memory vs. Long-Context LLMs for Persistent Agents,” arXiv:2603.04814, Mar. 2026, preprint. https://arxiv.org/abs/2603.04814",
  pk2: "N. Pollertlam and W. Kornsuwannawit, “Total Recall at What Cost? Benchmarking the Serving Cost of Agentic Memory Systems,” arXiv:2608.11879, Aug. 2026, preprint. https://arxiv.org/abs/2608.11879",
  mishra: "S. Mishra and S. Mishra, “When Does Memory Help? A Cost-Aware Evaluation of Long-Term Memory in Tool-Using LLM Agents,” arXiv:2609.05441, 2026, preprint. https://arxiv.org/abs/2609.05441",
  omri: "Y. Omri, Z. Gan, Z. Broveak, R. Geens, Z. He, A. Pentland, M. Verhelst, T. Weissman and T. Tambe, “Agent Memory: Characterization and System Implications of Stateful Long-Horizon Workloads,” in Proc. IEEE Int. Symp. Workload Characterization (IISWC), 2026. https://doi.org/10.1109/IISWC71020.2026.00040",
  wolff: "B. Wolff and J. Bennati, “Cost and Accuracy of Long-Term Memory in Distributed Multi-Agent Systems Based on Large Language Models,” in Proc. IEEE 50th Annu. Computers, Software, and Applications Conf. (COMPSAC), 2026. https://doi.org/10.1109/COMPSAC69091.2026.00015",
  lindenbauer: "T. Lindenbauer, I. Slinko, L. Felder, E. Bogomolov and Y. Zharov, “The Complexity Trap: Simple Observation Masking Is as Efficient as LLM Summarization for Agent Context Management,” NeurIPS DL4C Workshop, 2025. https://arxiv.org/abs/2508.21433",
  satish: "R. Satish, P. Sinha, A. Kawada and N. J. Yadwadkar, “Beyond Token Savings: A Systematic Study of Context Compression in LLM Agents,” arXiv:2609.32961, Sep. 2026, preprint. https://arxiv.org/abs/2609.32961",
  gim: "I. Gim, G. Chen, S.-s. Lee, N. Sarda, A. Khandelwal and L. Zhong, “Prompt Cache: Modular Attention Reuse for Low-Latency Inference,” in Proc. MLSys, 2024. https://arxiv.org/abs/2311.04934",
  vllm: "W. Kwon, Z. Li, S. Zhuang, Y. Sheng, L. Zheng, C. H. Yu, J. E. Gonzalez, H. Zhang and I. Stoica, “Efficient Memory Management for Large Language Model Serving with PagedAttention,” in Proc. ACM SOSP, 2023. https://arxiv.org/abs/2309.06180",
  sglang: "L. Zheng et al., “SGLang: Efficient Execution of Structured Language Model Programs,” in Proc. NeurIPS, 2024. https://arxiv.org/abs/2312.07104",
  lumer: "E. Lumer, F. Nizar, A. Jangiti, K. Frank, A. Gulati, M. Phadate and V. K. Subbiah, “Don’t Break the Cache: An Evaluation of Prompt Caching for Long-Horizon Agentic Tasks,” arXiv:2601.06007, 2026, preprint. https://arxiv.org/abs/2601.06007",
  tokenpilot: "B. Xu, Z. Xue et al., “TokenPilot: Cache-Efficient Context Management for LLM Agents,” in Findings of the Association for Computational Linguistics: EMNLP 2026. https://doi.org/10.18653/2026.findings-emnlp.899",
  weinberger: "S. Weinberger and A. Hozez, “Token Reduction Is Not Cost Reduction,” arXiv:2607.12161, Jul. 2026, preprint. https://arxiv.org/abs/2607.12161",
  tracelab: "K. Zhu et al., “TraceLab: Characterizing Coding Agent Workloads for LLM Serving,” arXiv:2606.30560, Jun. 2026, preprint. https://arxiv.org/abs/2606.30560",
  bm25: "S. Robertson and H. Zaragoza, “The Probabilistic Relevance Framework: BM25 and Beyond,” Foundations and Trends in Information Retrieval, vol. 3, no. 4, pp. 333–389, 2009. https://doi.org/10.1561/1500000019",
  dpr: "V. Karpukhin et al., “Dense Passage Retrieval for Open-Domain Question Answering,” in Proc. EMNLP, pp. 6769–6781, 2020. https://arxiv.org/abs/2004.04906",
  rrf: "G. V. Cormack, C. L. A. Clarke and S. Büttcher, “Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods,” in Proc. ACM SIGIR, pp. 758–759, 2009. https://doi.org/10.1145/1571941.1572114",
  bge: "S. Xiao et al., “C-Pack: Packed Resources for General Chinese Embeddings,” in Proc. ACM SIGIR, 2024 (introduces the BGE embedding models, including the English bge-small-en-v1.5 used here). https://doi.org/10.1145/3626772.3657878",
  deepseek: "DeepSeek, “Models & Pricing” and “Context Caching,” DeepSeek API Documentation, accessed Nov. and Dec. 2026. https://api-docs.deepseek.com/quick_start/pricing and https://api-docs.deepseek.com/guides/kv_cache",
  dsnews: "DeepSeek, “DeepSeek V4 Preview Release” (24 Apr. 2026) and “DeepSeek-V4.1-Flash Release” (10 Sep. 2026), DeepSeek API Documentation, News, accessed Dec. 2026. https://api-docs.deepseek.com/news/news260424/",
  anthropic: "Anthropic, “Pricing” and “Prompt caching,” Claude Platform Documentation, accessed Dec. 2026. https://platform.claude.com/docs/en/about-claude/pricing",
  openai: "OpenAI, “Pricing” and “Prompt caching,” OpenAI API Documentation, accessed Dec. 2026. https://developers.openai.com/api/docs/pricing",
  nvidia: "NVIDIA, “NVIDIA API Catalog: Nemotron 3.5 Lightning (nvidia/nemotron-3.5-lightning-30b-a3b), free OpenAI-compatible endpoint,” accessed Dec. 2026. https://build.nvidia.com",
  google: "Google, “Gemini API pricing” and “Context caching,” Google AI Studio Documentation, accessed Dec. 2026. https://aistudio.google.com/docs/pricing",
  kapoor: "S. Kapoor, B. Stroebl, Z. S. Siegel, N. Nadgir and A. Narayanan, “AI Agents That Matter,” Transactions on Machine Learning Research, 2025. https://arxiv.org/abs/2407.01502",
  efron: "B. Efron and R. J. Tibshirani, An Introduction to the Bootstrap. New York, NY, USA: Chapman & Hall, 1993.",
  // journal papers added 2026-12-20 (base papers: wang, liang)
  zhang: "Z. Zhang, Q. Dai, X. Bo, C. Ma, R. Li, X. Chen, J. Zhu, Z. Dong and J.-R. Wen, “A Survey on the Memory Mechanism of Large Language Model-based Agents,” ACM Transactions on Information Systems, vol. 43, no. 6, art. 155, pp. 1–47, 2025. https://doi.org/10.1145/3748302",
  liang: "B. Liang, C. Ke, R. Zhao, Q. Zhu, L. Gui, Y. Yu, H. Wang, R. Xu and K.-F. Wong, “Meta-Memory for Large Language Models,” IEEE Transactions on Audio, Speech and Language Processing, vol. 34, pp. 2774–2787, 2026. https://doi.org/10.1109/TASLPRO.2026.3692286",
  livectx: "Y. Liu and C. Wang, “LiveCtx: Context Selection at Query Time for Long Conversational Histories,” Discover Computing, vol. 29, art. 855, 2026. https://doi.org/10.1007/s10791-026-10807-5",
  he: "Z. He, W. Lin, H. Zheng, F. Zhang, M. W. Jones, L. Aitchison, X. Xu, M. Liu, H.-N. Liang, P. O. Kristensson and J. Shen, “Human-Inspired Perspectives: A Survey on AI Long-Term Memory,” Proceedings of the IEEE, vol. 114, no. 3, pp. 484–515, 2026. https://doi.org/10.1109/JPROC.2026.3713201",
  guan: "S. Guan, J. Wang, J. Bian, B. Zhu, J.-G. Lou and H. Xiong, “Evaluating LLM-based Agents for Multi-turn Conversations: A Survey,” ACM Transactions on Intelligent Systems and Technology, vol. 17, no. 4, art. 85, pp. 1–40, 2026. https://doi.org/10.1145/3793671",
  qin: "R. Qin, Z. Li, W. He, J. Cui, H. Tang, F. Ren, T. Ma, S. Cai, Y. Zhang, M. Zhang, Y. Wu, W. Zheng and X. Xu, “Mooncake: A KVCache-centric Disaggregated Architecture for LLM Serving,” ACM Transactions on Storage, vol. 22, no. 4, art. 37, pp. 1–38, 2026. https://doi.org/10.1145/3773772",
  bai: "Z. Bai, B. Gao, F. Xu, H. Zhao, Z. Zhou and W.-F. Wong, “FairCache: Demystifying Cache-Induced Unfairness in Multi-Tenant Large Language Model Serving,” IEEE Transactions on Parallel and Distributed Systems, vol. 37, no. 11, pp. 2390–2406, 2026. https://doi.org/10.1109/TPDS.2026.3729988",
  hudpc: "J. Hu, W. Zhang, Y. Wang, Y. Hu, B. Xiao, M. Tan and Q. Du, “Dynamic Prompt Compression for Efficient Inference of Large Language Models,” IEEE Transactions on Knowledge and Data Engineering, vol. 38, no. 5, pp. 2731–2744, 2026. https://doi.org/10.1109/TKDE.2026.3669558",
};
// citations: write [@key] or [@a,@b] in the text; numbers are given in order of first appearance
const CITED = [];
// REF_ORDER: keys in order of first appearance in the finished document (docs/paper/ref_order.py,
// from a first pass). Without it, numbers follow the order in which the code builds the text,
// which differs where tables and figures were moved to fix the column layout.
const REF_ORDER = process.env.REF_ORDER ? JSON.parse(fs.readFileSync(process.env.REF_ORDER, "utf8")) : null;
const refNum = (k) => (REF_ORDER ? REF_ORDER.indexOf(k) : CITED.indexOf(k)) + 1;
function citeText(text) {
  return text.replace(/\[@([a-z0-9_,@]+)\]/g, (_, body) => {
    const nums = body.split(",").map((k) => {
      k = k.replace(/^@/, "");
      if (!(k in REFS)) { console.error("UNKNOWN CITATION KEY: " + k); process.exitCode = 2; }
      if (!CITED.includes(k)) CITED.push(k);
      if (REF_ORDER && !REF_ORDER.includes(k)) { console.error("CITATION NOT IN REF_ORDER: " + k); process.exitCode = 2; }
      return refNum(k);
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
const TR = (o) => Object.assign(new TextRun(o), { __o: o });
// math variables written as X_sub (T_hit, p_miss, r_out, c_nocache, M_f, A_a ...) are typeset with a real subscript
const MATHVAR = /\b([TpcrMOHA])_(hit|miss|out|nocache|f|a)\b/;
function subRuns(o) {
  const out = [], re = new RegExp(MATHVAR.source, "g"); let last = 0, m;
  while ((m = re.exec(o.text))) {
    if (m.index > last) out.push(new TextRun({ ...o, text: o.text.slice(last, m.index) }));
    out.push(new TextRun({ ...o, text: m[1] }), new TextRun({ ...o, text: m[2], subScript: true }));
    last = m.index + m[0].length;
  }
  if (last < o.text.length) out.push(new TextRun({ ...o, text: o.text.slice(last) }));
  return out;
}
// journal wording: "base paper" is thesis vocabulary
const NEUCOM_WORDS = [[", the first base paper of this study,", ","], [", the second base paper,", ","],
  ["starting with the two base papers", "starting with Wang et al. [@wang] and Liang et al. [@liang]"],
  ["The two base papers and LiveCtx", "These two studies and LiveCtx"],
  ["left open by the two base papers", "left open by the two closest memory studies"],
  ["that the base papers left open", "that the closest memory studies left open"], [" (base paper)", ""]];
function runs(text, base = {}) {
  if (NEUCOM) for (const [a, b] of NEUCOM_WORDS) text = text.split(a).join(b);
  // **bold**, *italic*
  text = citeText(text);
  if (IEEE) text = ieeeRefs(text);
  const out = [];
  // Benchmark name as in its source paper: "LongMemEval" with a subscript S.
  out.push = function (r) {
    const o = r.__o, parts = o && typeof o.text === "string" ? o.text.split(/LongMemEval[_-]([SM])\b/) : null;
    if (!parts || (parts.length === 1 && !MATHVAR.test(o.text))) return Array.prototype.push.call(this, r);
    // split() with a capture group interleaves text and the subscript letter (S or M)
    parts.forEach((t, i) => {
      if (i % 2 === 1) { Array.prototype.push.call(this, new TextRun({ ...o, text: "LongMemEval" }), new TextRun({ ...o, text: t, subScript: true })); return; }
      if (t) Array.prototype.push.call(this, ...subRuns({ ...o, text: t }));
    });
    return this.length;
  };
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(TR({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(TR({ ...base, text: t.slice(2, -2), bold: true }));
    else out.push(TR({ ...base, text: t.slice(1, -1), italics: true }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(TR({ text: text.slice(last), ...base }));
  return out;
}
const p = (text, o = {}) => IEEE
  ? new Paragraph({ children: runs(text, o.run || {}), alignment: o.align || AlignmentType.JUSTIFIED,
    spacing: { after: 0, line: 240 }, keepNext: o.keepNext, indent: o.indent || { firstLine: 202 } })
  : new Paragraph({ children: runs(text, o.run || {}), alignment: o.align || AlignmentType.JUSTIFIED,
    spacing: { after: o.after ?? 120, line: 300 }, keepNext: o.keepNext, indent: o.indent });
const ieeeH1 = (t) => { const m = t.match(/^(\d+)\. (.*)$/); if (m) return `${ROMAN[+m[1]]}. ${m[2]}`;
  const a = t.match(/^Appendix ([A-Z])\. (.*)$/); return a ? `Appendix ${a[1]}: ${a[2]}` : t; };
const ieeeH2 = (t) => { const m = t.match(/^(\d+)\.(\d+) (.*)$/); return m ? `${String.fromCharCode(64 + +m[2])}. ${m[3]}` : t; };
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(IEEE ? ieeeH1(t) : t)],
  alignment: IEEE ? AlignmentType.CENTER : undefined });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(IEEE ? ieeeH2(t) : t)] });
const bullet = (t) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, children: runs(t),
  alignment: IEEE ? AlignmentType.LEFT : AlignmentType.JUSTIFIED, spacing: IEEE ? { after: 20, line: 240 } : { after: 80, line: 300 } });
let numRef = 0;
const numbered = (items) => { const ref = "num" + (numRef++); return items.map((t) => new Paragraph({
  numbering: { reference: ref, level: 0 }, children: runs(t), alignment: IEEE ? AlignmentType.LEFT : AlignmentType.JUSTIFIED,
  spacing: IEEE ? { after: 20, line: 240 } : { after: 80, line: 300 } })); };
const numberedRefs = [];
const note = (t) => { const n = new Paragraph({ children: runs(t, { size: IEEE ? 14 : 20, color: "444444" }),
  spacing: IEEE ? { before: 40, after: 160 } : { before: 60, after: 200 } }); n.__note = true; return n; };
let eqn = 0;
const eq = (t) => { eqn += 1; return new Paragraph({ tabStops: IEEE
    ? [{ type: TabStopType.CENTER, position: COLW / 2 }, { type: TabStopType.RIGHT, position: COLW }]
    : [{ type: TabStopType.CENTER, position: 4513 }, { type: TabStopType.RIGHT, position: 9026 }],
  spacing: { before: 120, after: 120 }, children: [...subRuns({ text: "\t" + t, italics: false, size: IEEE ? 18 : undefined }), new TextRun("\t(" + eqn + ")")] }); };

let tabN = 0, figN = 0;
const tcap = (t, key) => { tabN += 1;
  if (TN[key] !== tabN) { console.error(`TABLE ORDER: ${key} is table ${tabN}, expected ${TN[key]}`); process.exitCode = 2; }
  if (IEEE) { // IEEE: "TABLE IV" on its own line, then the caption in small caps, both centred above the table
    const a = new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 160, after: 0 },
      children: [new TextRun({ text: `TABLE ${ROMAN[tabN]}`, size: 16 })] });
    const b = new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { after: 80 },
      children: runs(t, { size: 16, smallCaps: true }) });
    a.__cap = b.__cap = true; return [a, b]; }
  return new Paragraph({ children: [new TextRun({ text: `Table ${tabN}. `, bold: true }), ...runs(t)],
  spacing: { before: 200, after: 80 }, keepNext: true }); };
function figure(file, widthPx, heightPx, caption, w = 600, wide = false) {
  figN += 1;
  FIGFILES.push(file);
  const buf = fs.readFileSync(file);
  if (IEEE) w = wide ? 2 * COLPX + 24 : COLPX;   // a wide figure spans both columns
  const h = Math.round((w * heightPx) / widthPx);
  const img = new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 160, after: 60 },
      children: [new ImageRun({ type: "png", data: buf, transformation: { width: w, height: h } })] });
  img.__figImg = true;
  const capP = (para) => { if (IEEE && wide) { img.__wideFig = true; para.__wideFig = true; } return para; };
  return [
    img,
    capP(
    IEEE ? new Paragraph({ children: [new TextRun({ text: `Fig. ${figN}. `, size: 16 }), ...runs(caption, { size: 16 })],
      spacing: { after: 200, line: 220 }, alignment: AlignmentType.JUSTIFIED })
    : new Paragraph({ children: [new TextRun({ text: `Figure ${figN}. `, bold: true }), ...runs(caption)], spacing: { after: 220 },
      alignment: AlignmentType.JUSTIFIED })),
  ];
}
function pngSize(file) { const b = fs.readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; }
const fig = (file, caption, width, wide = false) => { const [w, h] = pngSize(file); return figure(file, w, h, caption, width, wide); };

const border = { style: BorderStyle.SINGLE, size: 4, color: "999999" };
const noBorder = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const borders = NEUCOM ? { top: border, bottom: border, left: noBorder, right: noBorder }   // journal: no vertical rules
  : { top: border, bottom: border, left: border, right: border };
function table(header, rows, widths, opts = {}) {
  let total = widths.reduce((a, b) => a + b, 0);
  // IEEE: tables of four or more columns span both columns; smaller ones fit one column
  const wide = IEEE && header.length >= 4;
  if (IEEE) { const target = wide ? FULLW : COLW; widths = widths.map((w) => Math.floor((w * target) / total)); total = widths.reduce((a, b) => a + b, 0); }
  const nRows = rows.length;
  const cell = (t, i, head, rowIdx) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA },
    shading: NEUCOM ? undefined : head ? { fill: IEEE ? "EDEDED" : "E8EEF6", type: ShadingType.CLEAR, color: "auto" } : (opts.highlight && opts.highlight(rowIdx) ? { fill: IEEE ? "F5F5F5" : "F3F7FC", type: ShadingType.CLEAR, color: "auto" } : undefined),
    margins: IEEE ? { top: 20, bottom: 20, left: 60, right: 60 } : { top: 50, bottom: 50, left: 90, right: 90 },
    children: [new Paragraph({ keepNext: head || rowIdx < nRows - 1, alignment: i === 0 || opts.leftAll ? AlignmentType.LEFT : AlignmentType.CENTER,
      spacing: IEEE ? { after: 0, line: 220 } : undefined,
      children: runs(String(t), { size: IEEE ? 15 : 19, bold: head }) })],
  });
  const tbl = new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: header.map((t, i) => cell(t, i, true)) }),
      ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, false, ri)) }))] });
  tbl.__wide = wide;
  return tbl;
}
const center = (t, o = {}) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: o.after ?? 80 },
  children: [new TextRun({ text: t, size: o.size || 24, bold: o.bold, italics: o.italic, color: o.color })] });

// sensitivity runs (Section 4.12): each run changes one setting for the strategies it affects
const SENS = N.sens || {};
function sensRows() {
  const runs = [
    ["summary_500", "Summary length 500 tokens", ["periodic_summary", "running_summary"]],
    ["summary_1000", "Summary length 1,000 tokens", ["periodic_summary", "running_summary"]],
    [null, "Summary length 1,450 tokens (main design)", ["periodic_summary", "running_summary"]],
    ["summary_1500", "Summary length 1,500 tokens", ["periodic_summary", "running_summary"]],
    ["window_4000", "Window 4,000 tokens", ["rolling_window"]],
    [null, "Window 8,000 tokens (main design)", ["rolling_window"]],
    ["window_16000", "Window 16,000 tokens", ["rolling_window"]],
    ["rewrite_3", "Summary rewritten every 3 sessions", ["periodic_summary"]],
    [null, "Summary rewritten every 5 sessions (main design)", ["periodic_summary"]],
    ["rewrite_10", "Summary rewritten every 10 sessions", ["periodic_summary"]],
  ];
  const rows = [];
  for (const [key, label, strats] of runs) {
    if (key && !SENS[key]) return null;
    const costs = Object.fromEntries(Object.keys(B).map((s) => [s, B[s].cost]));
    for (const s of strats) if (key) costs[s] = SENS[key].baseline[s].cost;
    const sorted = Object.keys(costs).sort((a, b) => costs[a] - costs[b]);
    for (const s of strats) {
      const ch = 100 * (costs[s] / B[s].cost - 1);
      const ties = key ? ((PR.sens_ties[key] || {})[s] || []) : s === "periodic_summary" ? ["hybrid"] : [];   // paired bootstrap (scripts/paired_tests.py)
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
    h2("4.12 Sensitivity to summary length, rewrite interval and window size"),
    p(`Three settings drive the cost of the summaries and the sliding window and are single choices in the main design. Simulated summaries are 1,450 tokens long, periodic summaries are rewritten every five sessions, and the window keeps 8,000 tokens. Each setting was re-simulated on all ${nq} questions while everything else, including the prices, stayed unchanged. Table ${TN.sens} lists the results. The number of retrieved turns was varied in Section 4.9.`),
    p(`Summary length matters, as expected. Shortening the summaries from 1,450 to 500 tokens changes the cost of incremental summarisation by ${sign(r5.change)} and that of periodic summarisation by ${sign(p5.change)}. ${moves("Periodic summarisation", p5, p15)} ${moves("Incremental summarisation", r5, r15)} The window size moves the sliding window's cost almost in step with the tokens it sends (${sign(w4.change)} at 4,000 tokens and ${sign(w16.change)} at 16,000), because it gets few cache hits. ${w4.rank === 2 ? `At 4,000 tokens it becomes the cheapest alternative to full history, just ahead of dense retrieval (${usd(w4.cost)} against ${usd(B.dense.cost)}), but with half as much context. Dense retrieval is therefore the cheapest alternative only at the main settings. ` : ""}Under the baseline cache full history stays the cheapest strategy in every variant of this table.`),
    p(`The best rewrite interval depends on the lifetime of the cache. With a cache that never expires, rewriting every ten sessions instead of five lowers the cost of periodic summarisation from ${usd(B.periodic_summary.cost)} to ${usd(RW["10"].baseline)}, because the start of the prompt stays unchanged for longer. With a lifetime of one hour it raises it from ${usd(LS.ttl_1h.periodic_summary.cost)} to ${usd(RW["10"].ttl_1h)}, because the unsummarised sessions are then usually billed at the full price. Rewriting every three sessions does the opposite.`),
    tcap(`Cost per conversation when summary length, window size or rewrite interval changes (baseline cache, ${nq} questions; rank among all seven strategies, 1 = cheapest)`, "sens"),
    table(["Setting", "Strategy", "Cost per conversation (US$)", "Change from main design", "Rank"],
      SR.map((r) => [r.label, NAME[r.s], x(r.cost, 4), r.key ? sign(r.change) : "–", r.rankLabel]),
      [2900, 2300, 1500, 1426, 900], { highlight: (i) => !SR[i].key }),
    note("Source: reports/v14/sensitivity/. Each row changes one setting; the other strategies keep their main-design costs. A tie means that the 95% paired bootstrap interval of the difference between the two strategies' costs on the same conversations contains zero."),
  ];
}

// v14 helpers
const rankIn = (D, k) => 1 + order.filter((t) => D[t].cost < D[k].cost).length;
const cheapIn = (D) => order.reduce((a, t) => (D[t].cost < D[a].cost ? t : a), order[0]);
const bestIn = (D) => order.reduce((a, t) => (D[t].best < D[a].best ? t : a), order[0]);
// chat layout with 2,112-token units: only full history and dense retrieval were run. The others keep their 64-token
// costs, a lower bound because 2,112 is a multiple of 64, and even those are above both.
const CH21 = { ...CH.baseline, ...N.chat2112 };
assert(order.filter((s) => !N.chat2112[s]).every((s) => CH.baseline[s].cost > Math.max(N.chat2112.full_history.cost, N.chat2112.dense.cost)), "chat layout, 2,112 units: rank of full history is settled by the two simulated strategies");
const RULES = [["Any shared prefix, 64-token units (baseline)", B, CH.baseline], ["Whole messages only", T("test_message_boundary"), CH.test_message_boundary],
  ["Whole earlier requests only", T("test_request_prefix"), CH.test_request_prefix], ["Units of 1,024 tokens", IV.test_block_1024, CH.test_block_1024],
  ["Units of 2,112 tokens", B21.block_2112, CH21], ["Units of 4,096 tokens", IV.test_block_4096, CH.test_block_4096],
  ["Construction delay and 10% failed lookups (conservative)", C, CH.conservative]];
const PROWS = [["deepseek_v41_flash_offpeak", "6", "6 hours"], ["deepseek_v41_flash_offpeak", "72", "3 days"], ["deepseek_v4_flash_launch", "6", "6 hours"], ["deepseek_v4_flash_launch", "72", "3 days"],
  ["anthropic_sonnet55_5m", "0.083333", "5 minutes"], ["anthropic_sonnet55_1h", "1", "1 hour"], ["openai_gpt56_terra", "0.5", "30 minutes"], ["google_gemini38_flash", "24", "1 day"]];
const A1 = { star: PV.anthropic_sonnet55_1h.r_hit_star.session_warm.dense, denseOff: PL.session.anthropic_sonnet55_1h.never.dense.off, fhOn: PL.session.anthropic_sonnet55_1h.never.full_history.on };
const XC = N.cross, OL = N.other_life, AN = N.answerable;
const U64 = N.units["64"], U1K = N.units["1024"], U2K = N.units["2112"];
{
  const T = ["ttl_5m", "ttl_1h", "ttl_6h", "ttl_12h", "ttl_24h", "ttl_48h", "ttl_72h", "ttl_168h", "ttl_336h", "never"];
  const first = (o) => Object.keys(o).find((s) => o[s].rank === 1);
  assert(U64.mean === XC.dense.mean && U64.clear === XC.dense.clear && U64.mean === 8 && U1K.mean === 12 && U1K.clear === 14 && U2K.mean === null, "crossing at 8 days (64), 12 days (1,024), never (2,112)");
  assert(T.every((l) => first(U2K.session[l]) === "dense"), "2,112 units: dense cheapest per session at every lifetime");
  assert([U64, U1K, U2K].every((u) => T.slice(0, 8).every((l) => first(u.session[l]) === "dense")), "dense cheapest per session up to seven days at every unit size");
  assert([[U64, 1], [U1K, 2], [U2K, 3]].every(([u, i]) => T.every((l, j) => first(u.turn[l]) === (j < i ? "dense" : "periodic_summary"))), "per turn: periodic cheapest from 1, 6 and 12 hours");
  assert(["ttl_24h", "ttl_48h", "ttl_72h"].every((l) => [U64, U1K, U2K].every((u) => u.session[l].full_history.cost / u.session[l].dense.cost > 1.2)), "one to three days: at least 1.2 times dense at every unit size");
  assert(U2K.never.lo > 0 && U2K.never.dense_cheaper === 87, "2,112 units without expiry: dense clearly cheaper, 87 of 120");
}
const lifeTable = (D, extra) => table(["Strategy", ...LIFES.map(([, t]) => t)], order.map((s) => [NAME[s], ...LIFES.map(([k]) => `${x(D[k][s].cost, 3)} (${D[k][s].rank})`)]).concat(extra.map(([lab, o]) => [lab, ...LIFES.map(([k]) => x(o[k], 3))])),
  [1700, ...LIFES.map(() => 800)], { highlight: (i) => i === 0 });
const FDD = Object.keys(FD).filter((k) => k !== "never").map((k) => [parseInt(k), FD[k]]).sort((a, b) => a[0] - b[0]);
const LSO = [["Dense retrieval, 5 turns", "dense_k5"], ["Dense retrieval, 20 turns", "dense_k20"], ["Sliding window, 4,000 tokens", "window_4000"], ["Sliding window, moved every 5 sessions", "window_periodic"]];
const FDZ = FDD.filter(([, v]) => v.lo <= 0 && v.hi >= 0).map(([k]) => k);            // lifetimes (days) with no clear difference
const FDW = FDD.find(([, v]) => v.hi < 0)[0];                                          // first lifetime at which full history is clearly cheaper
// ------------------------------------------------------------------ v14 claim checks
{
  const c = N.cross, o = N.other_life, a = N.answerable;
  assert(c.dense.mean === 8 && c.dense.clear === FDW && c.dense_k5.mean === null && c.dense_k20.mean === 3 && c.window_4000.mean === 12 && c.window_periodic.mean === 18, "crossings of the other settings");
  assert(c.dense_without_one_day_histories.mean === 9 && c.dense_native_chat_layout.mean === 11, "crossings without one-day histories and in the chat layout");
  assert(["ttl_24h", "ttl_48h", "ttl_72h"].every((k) => o.session.window_4000[k] < LS[k].dense.cost) && o.session.window_periodic.ttl_24h > LS.ttl_24h.dense.cost && o.session.window_periodic.ttl_48h < LS.ttl_48h.dense.cost, "windows cheaper than dense at one to three days");
  assert(["ttl_6h", "ttl_12h", "ttl_24h", "ttl_48h", "ttl_72h", "ttl_168h", "ttl_336h", "never"].every((k) => o.turn.rolling_window_periodic[k] < LTU[k].periodic_summary.cost) && o.turn.rolling_window_periodic.ttl_1h > LTU.ttl_1h.periodic_summary.cost, "per turn: stepped window cheapest from six hours");
  assert(["ttl_5m", "ttl_1h"].every((k) => o.session.window_periodic[k] > LS[k].rolling_window.cost) && o.session.window_periodic.ttl_6h < LS.ttl_6h.rolling_window.cost, "stepped window dearer than the ordinary one up to one hour");
  assert(a[3].fh < a[3].dense && a[4].hi > 0 && a[5].hi < 0 && a[2].fh > a[2].dense, "answerable: lower mean from 3 days, clear from 5");
}
assert(LIFES.slice(0, 8).every(([k]) => lifeBest(LS, k) === "dense") && ["ttl_336h", "never"].every((k) => lifeBest(LS, k) === "full_history"), "lifetimes per session: dense to 7 days, full history from 14");
assert(LIFES.slice(1).every(([k]) => lifeBest(LTU, k) === "periodic_summary") && lifeBest(LTU, "ttl_5m") === "dense" && LTU.never.full_history.rank === 2, "lifetimes per turn");
assert(FD["7d"].diff > 0 && FD["8d"].diff < 0, "mean crossing at about eight days");
assert(x(LS.ttl_72h.full_history.cost / LS.ttl_72h.dense.cost, 1) === "1.2" && x(LS.ttl_24h.full_history.cost / LS.ttl_24h.dense.cost, 1) === "1.8", "abstract: 1.2 to 1.8 times");
assert(FDZ.every((k, i) => i === 0 || FDD.findIndex(([d]) => d === k) === FDD.findIndex(([d]) => d === FDZ[i - 1]) + 1) && FDW > FDZ[FDZ.length - 1], "zero-crossing range is contiguous");
assert(x(GP.median_h, 1) === "3.4" && usd(B.dense.cost) === "US$0.033", "abstract: 3.4 hours, dense US$0.033");
assert(["anthropic_sonnet55_5m", "anthropic_sonnet55_1h", "openai_gpt56_terra", "google_gemini38_flash", "deepseek_v4_flash_launch"].every((k) => ["session", "turn"].every((D) => Object.values(PL[D][k]).every((g) => bestIn(g) !== "full_history"))), "providers: full history never cheapest, any lifetime");
assert(PROWS.every(([k, h]) => bestIn(PL.session[k][h]) === "dense" && ["dense", "periodic_summary"].includes(bestIn(PL.turn[k][h]))), "providers: cheapest at documented lifetimes");
assert(bestIn(PL.session.deepseek_v41_flash_offpeak.never) === "full_history" && bestIn(PL.turn.deepseek_v41_flash_offpeak.never) !== "full_history", "providers: DeepSeek never expires");
assert(PV.anthropic_sonnet55_1h.hit / PV.anthropic_sonnet55_1h.miss < A1.star && A1.denseOff < A1.fhOn && A1.denseOff < PL.session.anthropic_sonnet55_1h.never.dense.on, "Anthropic 1-hour explanation");
assert(pct(TK_(10, "dense").all, 0) === "74%" && pct(TK_(50, "dense").all, 0) === "95%" && x(TK_(50, "dense").cost / TK_(10, "dense").cost, 1) === "2.6", "abstract: evidence 74%, 95%, 2.6 times");
assert(TK_(5, "dense").cost < fh.cost && TK_(5, "dense").p_star < 0, "top-5 dense cheaper than full history");
assert(cheapIn(B21.block_2112) === "dense" && rankIn(CH.test_request_prefix, "full_history") === 1 && T("test_request_prefix").full_history.hit_rate === 0 && T("test_message_boundary").full_history.hit_rate === 0, "rules table claims");
assert(cheapIn(IV.test_block_1024) === "full_history" && IV.test_block_4096.full_history.cost - IV.test_block_4096.dense.cost > B21.block_2112.full_history.cost - B21.block_2112.dense.cost && T("test_block_256").full_history.rank === 1, "unit spacing");
assert(LS.ttl_72h.full_history.cost < 100 * LS.ttl_72h.dense.cost / EV.all.dense && LS.ttl_48h.full_history.cost > 100 * LS.ttl_48h.dense.cost / EV.all.dense, "per answerable question: crossing between 2 and 3 days");
assert(RW["10"].baseline < B.periodic_summary.cost && RW["10"].ttl_1h > LS.ttl_1h.periodic_summary.cost && RW["3"].baseline > B.periodic_summary.cost && RW["3"].ttl_1h < LS.ttl_1h.periodic_summary.cost, "rewrite interval claims");
assert(NVS.full_history.calls_no_hit_though_possible === 13, "endpoint: 13 failed lookups, 12 of them early (previous prompt under 11,000 tokens)");
assert(NV.meta.cache_block_tokens === 2112 && NVS.dense.cost_measured_common < NVS.full_history.cost_measured_common, "endpoint: 2,112-token units, dense cheaper");
assert(["ttl_5m", "ttl_1h", "ttl_6h", "ttl_12h"].every((k) => LTU[k].running_summary.cost < LTU[k].full_history.cost) && LTU.ttl_24h.running_summary.cost > LTU.ttl_24h.full_history.cost, "discussion: incremental below full history up to 12 hours per turn");
assert(tw.periodic_summary.cost < tw.full_history.cost && tw.periodic_summary.cost < tw.running_summary.cost, "H2 note: periodic cheaper than both per turn");

// ------------------------------------------------------------------ content
const body = [];
const add = (...xs) => xs.flat(Infinity).forEach((e) => body.push(e));

// course submission details (roll number, course, instructor): kept out of the public repository in
// docs/paper/submission.json (gitignored); the build simply leaves them out when the file is absent
const SUBF = path.join(__dirname, "submission.json");
const SUBD = fs.existsSync(SUBF) ? JSON.parse(fs.readFileSync(SUBF, "utf8")) : {};
const SUBNOTE = SUBD.footnote || "";   // IEEE style: course details go in a first-page footnote, not the author block
const EMAIL = SUBD.email || "bilalghafoor1010@gmail.com";   // a submission copy may use another address
// cover (IEEE: a title and author block above the two columns instead of a cover page)
const TITLE = IEEE ? [
  center("The Cost of Remembering: When Does Full History Become the Cheapest Memory Strategy for LLM Agents?", { size: 44, after: 240 }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 20 },
    children: [new TextRun({ text: "Bilal Abdul Ghafoor", size: 22 }), ...(SUBNOTE ? [new FootnoteReferenceRun(1)] : [])] }),
  center("Department of Computer Science", { size: 20, italic: true, after: 20 }),
  center("University of Engineering and Technology (UET), Lahore, Pakistan", { size: 20, after: 20 }),
  center(EMAIL, { size: 20, after: 360 }),
] : null;
if (NEUCOM) add(
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 300 }, children: [new TextRun({
    text: "The Cost of Remembering: When Does Full History Become the Cheapest Memory Strategy for LLM Agents?", bold: true, size: 32 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 }, children: [
    new TextRun({ text: "Bilal Abdul Ghafoor", size: 24 }), new TextRun({ text: "a,*", superScript: true, size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 }, children: [
    new TextRun({ text: "a", superScript: true, italics: true }),
    new TextRun({ text: "Department of Computer Science, University of Engineering and Technology, G.T. Road, Lahore 54890, Pakistan", italics: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 360 }, children: [
    new TextRun({ text: "*", superScript: true, size: 20 }), new TextRun({ text: `Corresponding author. E-mail address: ${EMAIL}`, size: 20 })] }));
if (!IEEE && !NEUCOM) add(center("University of Engineering and Technology (UET), Lahore", { size: 28, bold: true, after: 60 }),
  center("Department of Computer Science", { size: 26, after: 600 }),
  center("MS Thesis Research Paper", { size: 24, after: 600 }),
  center("The Cost of Remembering:", { size: 44, bold: true, after: 240 }),
  center("When Does Full History Become the Cheapest", { size: 30, after: 40 }),
  center("Memory Strategy for LLM Agents?", { size: 30, after: 900 }),
  center("Submitted by", { size: 24, after: 60 }),
  center("Bilal Abdul Ghafoor", { size: 28, bold: true, after: 60 }),
  center("MS Computer Science (MSCS), Weekend", { after: 500 }),
  center("Course: Advanced Research Methodologies", { after: 60 }),
  center("27 November 2026"),
  new Paragraph({ children: [new PageBreak()] }));

assert(PR && CX && CX.ranks_unchanged && aud.chronology.n_sessions_after_question_day === 0, "chronology: day-level cutoff holds and ranks are unchanged without same-day questions");
assert(PR.n_ties.baseline === 1 && PR.n_ties.conservative === 0 && PR.n_ties.optimistic === 0 && Math.abs(B.periodic_summary.cost - B.hybrid.cost) < 0.0005, "paired: the only tie is periodic summarisation with hybrid retrieval");
assert(IV && IV.test_block_1024.full_history.rank === 1 && IV.test_block_4096.full_history.rank === 2, "interval: FH cheapest at 1,024-token units, rank 2 at 4,096");
// abstract
const coldRatio = tcs.full_history.cost / tcs[turnOrder("cold_sessions")[0]].cost;
const coldTimesWord = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][Math.round(coldRatio)] || x(coldRatio, 0);
assert(turnOrder("cold_sessions")[0] === "dense" && turnOrder("warm")[0] === "periodic_summary", "per turn: dense cheapest with an empty cache at each session, periodic summarisation without expiry");
assert(order[0] === "full_history" && SR.every((r) => r.cheapest === "full_history"), "conclusion: full history must stay first under baseline in every sensitivity variant");
assert(consCheapest === "dense", "conclusion RQ2: dense retrieval must be cheapest under the conservative cache");
// Abstract: the author's own wording, placed verbatim. Its numbers are typed in, so they are checked
// against the data here; the build fails if a re-run ever changes them.
assert(nq === 120 && Math.round(sessions) === 48, "abstract: 120 histories of 48 sessions");
assert(usd(fh.cost) === "US$0.027" && pct(fh.hit_rate, 0) === "96%", "abstract: full history US$0.027, 96% cached");
assert(order[0] === "full_history", "abstract: full history must be cheapest under the baseline cache");
assert(pct(100 * pStar.dense) === "1.6%" && pct(100 * rStar.dense) === "3.5%", "abstract: break-even 1.6% failed lookups, 3.5% price ratio");
assert(Math.abs(flashOff.r_hit - 0.02) < 1e-9, "abstract: cached token costs 2% at current DeepSeek price");
assert(launch.cheapest !== "full_history" && ["session_warm", "session_cold", "warm", "cold_sessions"].every((pt) => pvRank("deepseek_v4_flash_launch", pt, "full_history") !== 1), "abstract: launch price, FH never cheapest");
assert(["anthropic_sonnet55_5m", "anthropic_sonnet55_1h", "openai_gpt56_terra", "google_gemini38_flash"].every((k) => ["session_warm", "session_cold", "warm", "cold_sessions"].every((pt) => pvRank(k, pt, "full_history") > 1)), "abstract: other providers, FH never cheapest");
const ABSTRACT = [
  "Keeping the full conversation history in large language model (LLM) agents is considered costly, motivating sliding windows, summarisation and retrieval. Token-based comparisons overlook prompt caching, which discounts reused prefixes. This study asks when full history becomes the cheapest of seven strategies, replayed over 120 LongMemEval-S histories averaging 105,000 tokens, using simulated prefix caching, a proxy tokenizer and their own timestamps (median gap between sessions 3.4 hours). At DeepSeek's current prices, where cached tokens cost 2% of uncached ones, full history has the lowest mean cost only with one call per session and a cache that lasts about eight days with 64-token units (US$0.027 per conversation without expiry, US$0.033 for dense retrieval) or twelve with 1,024-token units. With the 2,112-token units measured on a real endpoint, not DeepSeek's, it never does, and dense retrieval was cheaper there on all ten questions. With lifetimes of one to three days, full history costs at least 1.2 times as much as dense retrieval. With one call per turn, periodic summarisation is cheapest from 1–12 hours upward, depending on unit size, and full history never is. With five retrieved turns instead of ten, full history never becomes cheaper. At the Anthropic, OpenAI and Google prices tested, full history is never cheapest. Retrieval is cheap partly because it retrieves little. Ten turns hold all the evidence for 74% of questions, and fifty for 95% at 2.6 times the cost. Cache lifetime, unit size, call frequency and required evidence decide the cheapest strategy, not token counts alone.",
];
assert(tcs.full_history.rank === 7, "full history most expensive per turn with cold sessions");
console.log("abstract words", ABSTRACT[0].split(/\s+/).length);
assert(ABSTRACT[0].split(/\s+/).length <= 250 && NVE.expired_min_min === 15, "abstract: at most 250 words, cache expiry within 15 minutes");
// Neurocomputing: 1 to 7 keywords, none built with "and" or "of"
const NEUCOM_KEYWORDS = ["Large language models", "LLM agents", "Prompt caching", "Conversational memory", "Context management", "Inference cost", "Retrieval"];
assert(NEUCOM_KEYWORDS.length <= 7 && NEUCOM_KEYWORDS.every((k) => !/\b(and|of)\b/.test(k)), "neurocomputing: at most 7 keywords, no 'and'/'of'");
const KEYWORDS = "Large Language Models, Prompt Caching, Memory Compaction, Conversational Memory, Context Management, Cost Optimisation, LLM Agents, Prefix Caching.";
if (IEEE) add(
  ...ABSTRACT.map((t, i) => new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: i === ABSTRACT.length - 1 ? 120 : 60, line: 220 },
    children: [...(i === 0 ? [new TextRun({ text: "Abstract", bold: true, italics: true, size: 18 }), new TextRun({ text: "—", bold: true, size: 18 })] : []),
      ...runs(t, { bold: true, size: 18 })] })),
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 200, line: 220 }, children: [
    new TextRun({ text: "Index Terms", bold: true, italics: true, size: 18 }), new TextRun({ text: "—", bold: true, size: 18 }),
    ...runs(KEYWORDS, { bold: true, size: 18 })] }));
else if (NEUCOM) add(h1("Abstract"), ...ABSTRACT.map((t) => p(t)), p("**Keywords:** " + NEUCOM_KEYWORDS.join("; ")));
else add(h1("Abstract"), ...ABSTRACT.map((t) => p(t)), p("**Keywords:** " + KEYWORDS));

if (!IEEE && !NEUCOM) add(new Paragraph({ children: [new PageBreak()] }), h2("Key findings at a glance"),
  table(["Question", `What the simulation shows (${nq} questions)`], [
    ["Does sending fewer tokens cost less?", `Not necessarily. Full history sends ${x(fh.input / 1e6, 2)} million input tokens per conversation and costs ${usd(fh.cost)}. The sliding window sends ${x(B.rolling_window.input / 1e6, 2)} million and costs ${usd(B.rolling_window.cost)}.`],
    ["Is full history always the cheapest?", "No. At the main settings it is cheapest only with one call per session, very cheap cached tokens, small cache units and a cache that survives for about eight days or longer."],
    ["What is the strongest low-cost alternative?", "Dense retrieval when the assistant is called once per session, and periodic summarisation when it is called on every turn."],
    ["What decides the ranking?", "The provider's cache rules, the price of cached tokens, and how often and how far apart the assistant is used."],
    ["What is still unknown?", "Accuracy at full scale, and how DeepSeek's own cache behaves. Small pilots on free endpoints give first measurements of both."],
  ], [2700, 6326], { leftAll: true }));

// 1 introduction
add(h1("1. Introduction"), h2("1.1 Background"),
  p("Conversational assistants built on large language models (LLMs) are increasingly expected to retain information across many sessions with the same user, such as stated preferences, personal circumstances and facts that are later revised [@lme,@locomo]. LLMs, however, are stateless at inference time: a model retains no information between calls, and any knowledge it is expected to use must be supplied again in the prompt of each request [@memgpt]. Memory is regarded as the component that turns a language model into an agent able to accumulate experience over time [@zhang,@he]. Long-term conversational memory is thus mainly a problem of deciding which part of the interaction history is included in each prompt."),
  p(`The most direct approach is to resend the complete conversation history with every call. This approach loses no information, but the prompt grows with every turn. In LongMemEval_S [@lme], the benchmark used in this study, a single user history reaches approximately 105,000 tokens across about ${Math.round(sessions)} sessions. A range of memory strategies has been proposed to reduce this volume [@du,@zhang]. A sliding window retains only the most recent turns, summarisation replaces earlier turns with a condensed summary [@wang,@liang], and retrieval-based memory stores past turns externally and inserts only those judged relevant to the current query [@mem0,@bm25,@dpr]. Each of these strategies transmits substantially fewer tokens than the full history.`),
  p("Existing cost comparisons of these strategies typically estimate cost as the number of tokens transmitted multiplied by a uniform per-token price, and consequently identify the strategy with the fewest tokens as the least expensive [@gautam,@mishra]. Work on prompt compression follows the same reasoning and treats every removed token as a saving [@hudpc]. This estimate is valid only when every input token is billed at the same rate. That assumption no longer holds for many commercial providers, which now offer prompt caching: when the beginning of a new prompt is identical to the beginning of a recently processed prompt, the repeated prefix is billed at a reduced rate [@gim,@deepseek]. At the DeepSeek prices adopted in this study [@deepseek], a cached input token costs one fiftieth of an uncached input token."),
  h2("1.2 Key concepts and definitions"),
  p("A *token* is the unit in which a language model processes and bills text, and providers charge separately for *input tokens*, the *prompt* of one *call*, and for *output tokens*. A conversation consists of *turns* grouped into *sessions*, which are often hours or days apart. Because the model retains nothing between calls, the *conversational memory* of an assistant is whatever earlier text is placed in each prompt."),
  p("*Prompt caching* stores the computation of recently processed prompts so that a later prompt that begins with the same tokens, the shared *prefix*, can reuse it [@gim,@vllm,@qin]. Reused tokens are *cache hits* and are billed at a reduced price, while the remaining input tokens are *cache misses* and are billed at the full price [@deepseek]. Matching is strictly by prefix, so a change near the start of a prompt turns every later token into a miss. Some providers also charge a premium for *writing* a prefix into the cache. Entries are kept only for a limited *time to live* (TTL) or until the memory is needed. A *warm* cache still holds the previous prefix, whereas a *cold* cache does not. The *price ratio* r_hit is the hit price divided by the miss price."),
  p("A *memory strategy* decides which part of the history enters each prompt. The seven strategies studied here cover the complete, recent and retrieved forms of textual memory distinguished by Zhang et al. [@zhang], together with summarisation: *full history* (every turn, in order); a *sliding window* (the most recent turns within a token budget); *incremental* and *periodic summarisation* (a model-written summary of older sessions, rewritten after every session [@wang] or after a fixed number of sessions); and *retrieval* of the most relevant past turns by keyword score (*BM25*) [@bm25], by similarity of *embeddings* (*dense retrieval*) [@dpr,@bge], or by both rankings fused with reciprocal rank fusion (*hybrid retrieval*) [@rrf]."),
  p("*Cost per correct answer* is total cost divided by the number of correctly answered questions [@pk2]. A *break-even point* is the value of a parameter at which two strategies cost the same. A *simulation*, as used here, replays real conversations through a software model of the provider's cache and prices, so that token counts come from a real tokenizer, used here as a proxy, while cache behaviour follows stated assumptions."),
  h2("1.3 Problem statement"),
  p("Prompt caching rewards a particular prompt structure: a prompt that extends the previous prompt without modifying it. Under the full-history strategy, each call reproduces the preceding prompt in its entirety and appends only the most recent turns, so nearly all of its input matches a cached prefix and is billed at the reduced rate. Token-saving strategies produce the opposite structure. A sliding window discards its oldest turns, a summary is periodically regenerated, and a retriever selects a different set of past turns for each query. Each of these operations alters the beginning of the prompt, so the cached prefix is invalidated and most of the input is billed at the full uncached price (Figure 1)."),
  p("This creates a conflict between two measures of efficiency. The number of tokens transmitted and the amount billed are no longer proportional, and a ranking of memory strategies by the former need not agree with a ranking by the latter. A strategy that transmits several times more tokens may prove to be the least expensive, whereas a strategy adopted specifically to reduce cost may yield little or no saving. This effect has been reported for tool-using and coding agents, where context compression was found to raise total cost by invalidating the cached prefix [@lumer,@weinberger,@satish]. Existing comparisons of conversational memory strategies, however, either price all input tokens at a single rate, apply a fixed assumed discount, or leave caching uncontrolled [@gautam,@mishra,@pk1,@pk2,@mab,@wolff]. None of these designs can determine whether cache billing changes the cost ranking, or under what conditions it does so."),
  p("The answer cannot be derived from token counts alone, because it depends on properties of both the provider and the workload: whether the cache reuses partial prefixes or only identical requests, how long cached entries are retained, the price of a cached token relative to an uncached one, and how frequently and at what intervals users return to the conversation. A practitioner who selects a memory strategy without regard to these factors risks a systematically higher operating cost, and because that cost is incurred on every call, the error accumulates over the lifetime of a deployed assistant. Section 5 turns these factors into a short checklist for practitioners."),
  p("The problem addressed in this study can be stated as follows. Given a fixed conversational workload and a provider that bills cached input tokens at a reduced rate, the study seeks to determine to what extent prompt-cache billing changes the cost ranking of conversational memory strategies, and under which cache policies, price ratios and usage patterns each strategy is the least expensive. The study deliberately does not ask which strategy is best overall, since that judgement also depends on answer accuracy, which is addressed here only indirectly, through the accuracy each strategy would require to compete on cost per correct answer."),
  ...(FIG1 ? fig(FIG1, "Why caching favours some strategies. Each row shows the prompt of one call and of the next. Parts that are unchanged from the start of the prompt are cached and cheap, while anything new, rewritten or moved is billed at the full price. S1, S2 and so on are sessions.", 470) : []),
  h2(NEUCOM ? "1.4 Closest studies and research gap" : "1.4 Base papers and research gap"),
  p("This study builds on two journal articles on long-term conversational memory. The first, by Wang et al. [@wang], introduced recursive summarisation, which corresponds to the incremental summarisation strategy of this study, and proposed it as a way for a model to handle very long conversations without an expensive extension of its context window. Its authors state as a limitation that the method does not account for the cost of calling the model. The second, by Liang et al. [@liang], proposed a self-managed memory that is updated and compressed as each new session arrives and evaluated it on LongMemEval, the benchmark used here. It reports efficiency only as the number of memory tokens and the response latency. Neither study measures billed cost, and neither considers prompt caching, so both rest on the assumption that fewer tokens mean a lower cost. A recent comparison of context policies on LongMemEval_S likewise leaves cost outside its scope and notes that a fair cost comparison would require matched billing and cache conditions [@livectx]. The present study supplies that missing comparison for the strategies these papers propose and compare."),
  p("Section 2 reviews the related literature, and Table 1 compares the most closely related studies. Two limitations emerge. First, studies of conversational memory each adopt a single cache assumption or leave caching uncontrolled, so their cost rankings are valid only under that assumption. Second, studies of prompt caching demonstrate its effect on cost, but they examine agent tasks rather than long multi-session conversations. Section 2.7 shows that the apparently conflicting findings of these studies become consistent once their cache assumptions are taken into account."),
  p("To the best of our knowledge, no prior study has examined how the cost ranking of conversational memory strategies depends on cache policy, cached-token price and usage pattern, using token-level accounting on full-length conversation histories. This study addresses that gap through simulation. It does not measure actual provider billing, and it measures accuracy and real cache hits only in small pilots. It develops and tests the instrument required for such measurement and specifies the conditions that a measured study must verify."),
  h2("1.5 Research objectives"),
  ...numbered([
    "Compare the cost of seven common memory strategies on the same long conversations, with the same prompt layout and call schedule.",
    "Account for cached, uncached and output tokens call by call, using the published DeepSeek-V3 tokenizer and chat template as a proxy for the priced model.",
    "Find out whether cache billing changes which strategy is cheapest, and which cache and price assumptions that answer depends on.",
    "Test how the pattern of use (calls per session or per turn) and the lifetime of the cache, set against the gaps between sessions, change the ranking.",
    "Translate the cost results into the accuracy each strategy would need to win on cost per correct answer.",
  ]),
  h2("1.6 Research questions"),
  ...numbered([
    "**RQ1.** How much does each of the seven strategies cost per conversation with and without prompt-cache billing, and does cache billing change which strategy is cheapest?",
    "**RQ2.** Which assumptions about the cache and the price of cached tokens does the ranking depend on, and where are the break-even points?",
    "**RQ3.** How do the way the assistant is used, one call per session or one per turn, and the time a cached prompt survives between sessions change the ranking?",
    "**RQ4.** Given these costs, how much more accurate would a strategy have to be to win on cost per correct answer?",
  ]),
  h2("1.7 Hypotheses"),
  p("Three cost hypotheses are tested. H1 was written before any simulation, as one of the four hypotheses of the original design with four strategies. H2 and H3 were added when the study was extended to seven strategies, after the results for the first four were known, so they are not predictions made in advance of all data. The remaining hypotheses concern accuracy and are left to the measured study described in Section 8."),
  ...numbered([
    "**H1.** Without caching, full history is the most expensive strategy by a wide margin. Under cache billing its cost decreases substantially and the cost ranking of the strategies changes.",
    "**H2.** Periodic summarisation falls between full history and incremental summarisation in both cache-hit rate and cost, because its prompt start stays the same between two rewrites.",
    "**H3.** BM25, dense and hybrid retrieval all get very few cache hits, and differences in their cost come from how much text they retrieve.",
  ]),
  h2("1.8 Contributions"),
  ...[
    `A token-level cost comparison of seven memory strategies on ${nq} full-length LongMemEval_S histories, under one prompt layout, one call schedule and one cache model, with tokens counted by a proxy tokenizer.`,
    "A map of the conditions that decide the ranking: break-even cached-token prices, the share of failed cache lookups each comparison can tolerate, call frequency, and cache lifetimes from five minutes to two weeks applied to the benchmark's own timestamps.",
    "A joint view of cost and evidence, which shows that the cost advantage of retrieval depends on how many turns it retrieves and therefore on how often the answer is still in the prompt.",
    "Accuracy thresholds that turn the cost results into concrete, testable targets for measured studies.",
    "An open, tested pipeline that reproduces every simulated result in this paper without an API key, and that has already been run against a real provider cache on a free endpoint.",
  ].map(bullet),
  h2("1.9 Scope"),
  p("This is a simulation study. All cost figures, and all cache figures except those measured in Section 4.10, are obtained by replaying real benchmark conversations through a simulated prompt cache. In the simulation, model responses are replaced by fixed-length placeholders, so accuracy is measured only in small pilots with free models (Appendix C). A free endpoint that reports cache hits was used to check the simulated hit rates (Section 4.10). DeepSeek's own cache was not measured. The study does not propose a new memory algorithm. Cost per correct answer is an established metric [@pk2], and the joint reporting of cost and accuracy has been advocated in prior work [@kapoor]. The contribution of this study is a systematic and reproducible analysis of how cache billing affects the cost of existing strategies, together with a specification of what a measured study must establish."));

// 2 literature
const rStarMin = mn(others.map((s) => rStar[s]));
const bm25NoCacheShare = 100 * B.bm25.nocache / fh.nocache;
assert(rStarMin === rStar.dense && rStarMin < 0.1, "synthesis: dense retrieval must set the lowest break-even ratio, below 0.1");
add(h1("2. Literature Review"),
  p("The question of this paper sits where four lines of work meet: studies of how well models use long contexts, memory benchmarks and memory strategies, studies of what memory systems cost, and work on prompt caching. This section reviews each line, then sets the findings side by side to show where they agree, where they disagree, and why. The papers closest to this one are discussed in most detail."),
  h2("2.1 A longer context is not always a better memory"),
  p("Keeping everything in the prompt does not guarantee that the model uses it. Liu et al. [@liu] moved the needed information to different positions in long inputs and found that models answered best when it was near the beginning or the end, and markedly worse when it was in the middle. The LongMemEval authors [@lme] saw the same effect on chat histories: long-context models lost 30% to 60% of their accuracy when they had to read a whole history of about 115,000 tokens instead of only the sessions that held the answer."),
  p("The advantage of full context also depends on the model. In a controlled comparison on LongMemEval_S, Wang [@memdelta] found that full context and plain retrieval were within three points of each other with GPT-4o-mini (49.8% and 47.2%), while the order reversed between other model families. So full history may be expensive without being the most accurate, which is why cost alone cannot settle the choice of strategy, and why this paper turns its cost results into accuracy thresholds rather than a verdict."),
  h2("2.2 Benchmarks for long-term memory"),
  p("LongMemEval [@lme] is the benchmark used here. It has 500 hand-written questions, each hidden in its own timestamped user–assistant history, and tests information extraction, reasoning across sessions, reasoning about time, knowledge updates and abstention. In the standard small setting, LongMemEval_S, a history has about 50 sessions and 115,000 tokens. Answers are graded by a GPT-4o judge that agreed with human experts on more than 97% of checked cases. LoCoMo [@locomo] is the other common benchmark. Its paper describes 50 dialogues of about 300 turns and 9,000 tokens on average over up to 35 sessions, and the cost studies discussed below use longer conversations from it, for which one of them reports a full context of about 26,000 tokens [@mem0]. Its histories are thus several times shorter than those of LongMemEval_S. MemoryAgentBench [@mab] adds tasks in which information arrives in chunks over many turns."),
  p("These benchmarks measure accuracy. None of them reports cache hits or billed cost as part of its main results, and a recent survey notes that none of the current benchmarks systematically reports efficiency metrics alongside effectiveness [@du]. A systematic review of about 250 sources on evaluating multi-turn conversational agents reaches a similar picture: memory is assessed by how well context is retained and retrieved, while cost appears only as the cost of running the evaluation itself, such as human annotation or calls to a judge model [@guan]. Accuracy also varies by question type in ways that matter for cheap memories. Patel [@patel] found that replacing full context with a small, self-maintained memory lowered accuracy on LongMemEval's knowledge-update questions from 92% to 77% with a frontier model. That figure comes from the short oracle histories, which contain only the evidence sessions. When the conversation was made 24 times longer, the accuracy of such a memory fell from 68% to 28% with a smaller model (25 questions), and a proportionally larger memory did not recover it. A cheaper memory can keep serving an outdated fact, so any saving has to be weighed against this risk."),
  h2("2.3 Memory strategies"),
  p("Zhang et al. [@zhang] survey the memory mechanisms of LLM-based agents and divide textual memory into complete, recent and retrieved interactions. They note that storing every interaction preserves the most information but brings a high computational cost, and that every piece of textual memory placed in the prompt adds to the cost and time of each call. The survey treats this cost as computation and does not consider how providers bill repeated prompt content."),
  p("**Summarisation.** Wang et al. [@wang], the first base paper of this study, keep a running summary of earlier dialogue and update it after each session from the previous summary and the new session. On multi-session dialogues of under 4,000 tokens this improved the consistency of responses with GPT-3.5 and open models, and the summary complemented both long-context models and BM25 and dense retrieval, while human checks found a few per cent of the summary content to be missing or wrong. MemGPT [@memgpt] uses the same idea when its context fills: old messages are evicted and a new recursive summary is written. Neither paper measures what the summary calls cost, although Wang et al. name the cost of calling the model as a limitation. Summaries can also lose facts over time: in the LongMemEval study of commercial assistants, ChatGPT often recorded a fact correctly and later altered it when it compressed the history [@lme]. A summary can be rewritten after every session (incremental) or only every few sessions (periodic), and both are tested here."),
  p("**Self-managed memory.** Liang et al. [@liang], the second base paper, propose Meta-Memory for Memory Management (M4), in which the model itself decides what to store, organises the memory as a chronological chain of nodes, corrects nodes that conflict with new information and compresses older nodes when a new session arrives, and retrieves nodes step by step with a self-reflective check. M4 was evaluated on two multi-session dialogue datasets, on LongMemEval with 500 questions of about 50 sessions each, and on LoCoMo, and it gave better results than the memory baselines it was compared with. Its efficiency is reported only as memory size and latency: compression reduced the stored memory by more than half, and the self-reflective retrieval added about a quarter to the response time. Billed cost is not measured. Because the memory is rewritten as sessions arrive, it has the same prompt structure as a summary, and its token savings would face the same loss of cached prefixes."),
  p("**Structured memory.** Mem0 [@mem0] extracts facts from the conversation, updates them and retrieves them when needed. Its answer prompts are short, about 1,800 tokens of memory against 26,000 for full context on LoCoMo, but its reported token saving counts only the tokens used to answer, not the model calls that extract and update the facts. When those calls are counted, the picture changes: Wang [@memdelta] reports that Mem0 matched plain retrieval on two of the six question types of LongMemEval_S (88 questions) at about fifty times the write-side cost, and Gautam and K.C. [@gautam] found that a cheap fact extractor was the weakest memory they tested, while a stronger one fixed the quality but cost more than full context on short histories."),
  p("**Retrieval.** Instead of compressing, retrieval stores the original turns and fetches the relevant ones. BM25 [@bm25] ranks turns by shared keywords. Dense retrieval [@dpr] turns each text into a vector with an embedding model [@bge] and ranks by similarity of meaning, so it can match a question to a turn that uses different words. On LongMemEval, dense retrievers found the evidence more often than BM25 [@lme]. Hybrid retrieval combines both rankings, commonly with reciprocal rank fusion [@rrf]."),
  p("Liu and Wang [@livectx] compared these families directly on all 500 LongMemEval_S questions under a common request budget. Keeping only recent turns reached 24% to 25% accuracy and a rolling summary about 34%, against 73% to 74% for plain retrieval and about 80% for their LiveCtx policy, which sends the full history when it fits and otherwise retrieves whole sessions and compresses them only when necessary. They report calls and tokens but state that cost and latency rankings remain outside their study, because a fair comparison would need matched billing and cache conditions. Their accuracy results complement the cost results of this paper on the same benchmark."),
  p("The study closest in design to this one is by Gautam and K.C. [@gautam]. They compared seven strategies, including full context, truncation, a running summary and BM25, under one harness and one judge. On LoCoMo, BM25 cut input tokens by 98% and cost to 4.8% of full context while keeping retention level with it (39.4% against 30.6%, not a significant difference). On LongMemEval they used only the short oracle histories. There full context kept a clear lead on temporal, multi-session and abstention questions (53.1% against 42.9% for BM25), and BM25 still cost 85.9% as much as full context, because there was little history to leave out. Their costs were priced from token counts without any cache discount."),
  h2("2.4 The cost of memory systems"),
  p("A second group of studies prices memory directly. Pollertlam and Kornsuwannawit [@pk1] compared a Mem0-based memory with long-context GPT-5-mini on LongMemEval_S. Long context was more accurate (82.4% against 49.0%), and at a 100,000-token context the memory system became cheaper after about ten questions. Two features of their cost model matter here: every question re-reads the same fixed history, and cached input is given a flat 90% discount from the second question on, without measuring cache hits per request. In a later study [@pk2] the same authors compared three memory systems with a rolling window and full-transcript resubmission on generated dialogues of up to 400 turns. A cost model based only on conversation length and message size predicted the two simple baselines well but missed the memory systems' cost by 18% to 69%, and no system was both the cheapest and the most accurate. They reported cost per correct answer, but measured input as total tokens without separating cached from uncached ones."),
  p("Mishra and Mishra [@mishra] measured six memory conditions in tool-using agents with explicit cost accounting and no prompt caching. In the easiest setting of their first domain, replaying the full history cost 2.7 times as much per episode as using no memory, and was never the most economical choice. Wolff and Bennati [@wolff] compared three commercial memory frameworks with retrieval and full-context baselines on LoCoMo under one independent harness and priced every run as a total cost of ownership, including compute, storage and network. Full context had the highest total cost, US$10.22 against US$0.65 for retrieval, and was beaten on both cost and accuracy. Cached input was priced at half the normal rate, but the number of cache hits was not reported. Omri et al. [@omri] profiled ten memory systems on LongMemEval_S histories on local hardware and found that building the memory dominated the energy use of most LLM-based systems, with energy per correct answer varying by more than 45 times between systems. More generally, Kapoor et al. [@kapoor] argue that agents should be compared on cost and accuracy together, since agents of similar accuracy can differ in cost by almost two orders of magnitude."),
  h2("2.5 Context compaction in agents"),
  p("Work on software and research agents tells a consistent story about compaction. Lindenbauer et al. [@lindenbauer] found that simply hiding old tool outputs halved cost and performed as well as LLM summaries. Chintalapati et al. [@condense] compared eight condensation strategies for coding agents and found that the LLM-based ones increased total token use by 24% to 94% because of the summary calls themselves, with no significant gain in quality."),
  p("Prompt compression pursues the same goal at the level of individual tokens. Hu et al. [@hudpc] train an agent that removes redundant tokens from a prompt step by step, arguing that long prompts add computational and financial overhead, and keep output quality close to that of the uncompressed prompt at high compression ratios. Like most compression work, their study equates fewer tokens with lower cost and does not consider caching, although a prompt from which tokens are removed no longer shares its prefix with the previous one."),
  p("Satish et al. [@satish] ran about 35,000 agent runs over 65 compression policies and priced them with a cached-token discount. Policies that used about 0.6 times the tokens of full context still cost 0.71 to 0.95 times as much, and summarisation triggered at a short threshold had an input cost 1.10 times that of keeping everything, because a policy that keeps rewriting the context also keeps destroying the reusable prefix. This is the same mechanism this paper studies, observed in agent tasks rather than in conversational memory."),
  h2("2.6 Prompt caching and real API cost"),
  p("Prompt caching grew out of serving systems that reuse the attention state of a repeated prompt start. Prompt Cache [@gim] precomputes the attention states of reusable prompt segments and cut time to first token by up to eight times on GPUs. vLLM [@vllm] lets requests share the memory blocks of a common prefix, although its own chatbot experiment does not keep a conversation's cache between rounds because that would take memory from other requests. SGLang [@sglang] stores cached prefixes in a radix tree with least-recently-used eviction and reported hit rates of 52% to 74% in production, mostly from shared system prompts and multi-turn chat histories. Mooncake [@qin], the serving platform of the Kimi chatbot, keeps a cluster-wide prefix cache across GPU, CPU memory and SSD. In its real conversation trace about 40% of input tokens were reusable from the cache, yet in production the hit rate peaked at about 50% and fell below 20% at busy hours until the eviction policy was adapted to the workload. FairCache [@bai] shows that cache hits change the effective cost of a request: in shared serving systems the first request to process a shared prefix bears its full computation cost, while later requests that reuse it are counted as almost free. Commercial APIs expose the same idea as a price: tokens that match a cached prefix are billed at a discount [@deepseek]. Provider internals are not public, so these systems describe the mechanism, not the exact rules a provider applies."),
  p("Studies of billed cost confirm that the discount is large and fragile. Lumer et al. [@lumer] measured prompt caching on long agent tasks across three providers and found cost reductions of 41% to 80%, driven mainly by a long stable system prompt. Among the caching layouts they tested, the savings differed by only a few points for three of the four models and more widely for Gemini 2.5 Pro (28% to 41%), and they warn that summarising or pruning old tool calls breaks the cached representation. TokenPilot [@tokenpilot] keeps the prompt prefix byte-identical while removing less useful context, and cut cost by up to 87%. Weinberger and Hozez [@weinberger] showed that compressing about 38% of tool-output tokens in coding agents was followed by a 6.8% rise in billed cost, because the extra turns it caused re-sent the cached context, and cache traffic made up most of the bill."),
  p("Real usage logs show both sides of the cache. In about 4,300 coding-agent sessions, TraceLab [@tracelab] measured a prefix-cache hit rate of 95.7%. Hits fell off after a few minutes of inactivity and almost every request missed after an hour, but cache reads were still the largest part of the cost. These studies establish that caching, context management and cost are tightly connected, but they were done on tool-using and coding agents, not on long-term conversational memory."),
  h2("2.7 Synthesis: why the studies disagree about full history"),
  p("Read together, the cost studies seem to disagree. Most find full history the expensive option and recommend retrieval or summaries [@gautam,@pk1,@pk2,@mishra,@wolff], in line with the view of the memory literature that a complete history is costly and a summary avoids that cost [@zhang,@wang]. The caching studies find that rewriting the prompt can erase the savings of a smaller context [@lumer,@weinberger,@satish]. MemoryAgentBench [@mab] even estimates cost with caching switched on and still finds BM25 retrieval cheaper than long context."),
  p(`The difference lies in the cache assumption rather than in the strategies. Gautam and K.C. and Mishra and Mishra apply no cache discount. Pollertlam and Kornsuwannawit apply a flat 90% discount in one study and at most a 50% discount, not controlled, in the other. MemoryAgentBench applies a flat 50% to 75% discount, and Wolff and Bennati price cached input at half the normal rate without reporting how much of it was cached. In the terms of this paper, these are price ratios of 0.1 to 1.0 for a cached token, and the break-even analysis of Section 4.4 places every one of them above ${x(rStarMin, 3)}, the ratio at which full history loses first place to dense retrieval with ten retrieved turns. Their conclusions are what this paper's model would predict for their assumptions. The case they leave open is the one that current low-cost providers create: a cached token at one fiftieth of the normal price, partial-prefix reuse inside a message, and a cache that may or may not survive between sessions.`),
  p(`The serving and trace studies add the second half of the answer. Prefix caches are evicted under memory pressure and after periods of inactivity [@vllm,@sglang,@tracelab,@qin], and Omri et al. argue that prefix caching fails across sessions for exactly this reason [@omri]. Whether full history benefits from the cache thus depends on how the assistant is used, not only on the price. This paper tests both factors, the price ratio and the usage pattern, on the same conversations. Without a cache its results agree with the direction of the earlier studies. BM25 costs about ${x(bm25NoCacheShare, 0)}% of full history here. Gautam and K.C. report 4.8% on LoCoMo and 85.9% on short LongMemEval histories, so the size of the saving depends strongly on the benchmark and the length of the history.`),
  h2("2.8 Summary of the gap"),
  p("Table 1 sets the closest studies side by side, starting with the two base papers. Each covers part of the question, but none varies the cache rules, the cached-token price and the pattern of use for conversational memory strategies on the same full-length histories with token-level accounting. The two base papers and LiveCtx compare the same families of strategies as this study, but report efficiency, if at all, in tokens or latency rather than billed cost. The remaining studies price memory, but each under a single cache assumption or on agent tasks rather than conversations."),
  tcap("What the closest studies cover", "studies"),
  table(["Study", "Strategies compared", "Histories", "Cache treatment", "Accuracy"], [
    ["Wang et al. [@wang] (base paper)", "Four (summary, full context, BM25, dense)", "MSC and Carecall, under 4,000 tokens", "None; model-call cost named as a limitation", "Yes"],
    ["Liang et al. [@liang] (base paper)", "Six (M4 and five memory baselines)", "CC, MSC, LongMemEval, LoCoMo", "None; memory tokens and latency only", "Yes"],
    ["Liu and Wang [@livectx]", "Seven context policies", "LongMemEval_S, 500 questions", "None; billing and cache named as needed for cost", "Yes"],
    ["Gautam and K.C. [@gautam]", "Seven", "LoCoMo full; LongMemEval oracle only", "None", "Yes"],
    ["Pollertlam and Kornsuwannawit [@pk1]", "Two", "LongMemEval_S, fixed history re-read", "Flat 90% discount, assumed", "Yes"],
    ["Pollertlam and Kornsuwannawit [@pk2]", "Five", "Generated, up to 400 turns", "Total tokens; cache not controlled", "Yes, on separate data"],
    ["Mishra and Mishra [@mishra]", "Six", "Short tool-use task sequences", "None", "Yes (task success)"],
    ["Hu et al. [@mab]", "Three", "Benchmark contexts, questions amortised", "Flat 50–75% discount, estimated", "Yes"],
    ["Wolff and Bennati [@wolff]", "Five", "LoCoMo, 10 conversations", "Cached input at 50%; hits not reported", "Yes"],
    ["Omri et al. [@omri]", "Ten", "LongMemEval_S", "Energy on local serving, not billing", "Yes"],
    ["Satish et al. [@satish]", "65 compression policies", "Agent trajectories", "Cached tokens at 10%, estimated", "Yes (task success)"],
    ["Lumer et al. [@lumer]", "No (prompt layouts)", "Agent sessions", "Measured billing", "No"],
    ["This paper", "Seven", "LongMemEval_S, full length", "Token-level simulation (proxy tokenizer); rules, lifetimes, prices and usage varied", "Small pilots only"],
  ], [2426, 1500, 1900, 1900, 1300], { highlight: (i) => i === 12 }));

// 3 method
add(h1("3. Methodology"), h2("3.1 Research design"),
  p("The study is a controlled simulation experiment. The only thing that changes between conditions is the memory strategy. The questions, the prompt layout, the call schedule, the tokenizer, the cache model and the prices are fixed, so a difference in cost can be traced to the strategy. Because the cache model is an assumption, the main results are repeated under several cache scenarios, price settings and call patterns, and every conclusion is stated with the conditions under which it holds. The methodology is shown in Figure 2."),
  ...fig(FIG("fig2_pipeline.png"), "Methodology of the study. Each sampled history is replayed one session at a time through one of the seven memory strategies, every prompt is passed to the prefix-cache simulator, and the resulting token counts are priced and analysed. Only the memory strategy differs between the main conditions, and the cache rules are varied as scenarios. The dashed boxes are the validation checks (Sections 4.1, 4.9 and 4.10 and Appendix C).", 600, true),
  h2("3.2 Dataset and sampling"),
  p(`The study uses the cleaned LongMemEval_S benchmark [@lme]. Each of its 500 questions has its own timestamped chat history. In the sample used here a history has about ${Math.round(sessions)} sessions and about 105,000 tokens. Questions fall into six types: single-session user, single-session assistant, single-session preference, multi-session, temporal reasoning and knowledge update.`),
  p(`A fixed sample was drawn once with random seed 2026: ${nq} questions, 20 per type, plus a separate pilot sample of 10 questions used for development. The sample file is frozen. Its SHA-256 hash is pinned in a unit test, and an audit script re-draws the sample from the seed and checks that it comes out the same.`),
  p(`The timestamps matter for this study because they decide whether a cached prompt is still alive when the user returns. The median gap between two sessions in the sample is ${x(GP.median_h, 1)} hours. ${pct(GP["share_within_1h_%"], 0)} of the gaps are at most one hour, ${pct(GP["share_within_6h_%"], 0)} at most six hours, ${pct(GP["share_within_24h_%"], 0)} at most one day and ${pct(GP["share_within_72h_%"], 0)} at most three days, while the longest is ${x(GP.max_h / 24, 0)} days. A conversation spans a median of ${x(GP.median_span_days, 0)} days. In ${GP.n_one_day_histories} of the ${nq} histories all sessions fall on a single day, and without them the median gap is ${x(GP.median_h_without_one_day, 1)} hours. These timestamps were assigned by the benchmark's authors, so they are realistic in form but are not a record of real users.`),
  h2("3.3 Model, tokenizer and prices"),
  p("The simulated provider is DeepSeek, whose API reports cache-hit and cache-miss input tokens for every request and bills them at different prices [@deepseek]. Prompts are tokenized with the DeepSeek-V3 tokenizer and rendered with its chat template, so cache prefixes are compared on the exact token IDs of the rendered prompts. These counts are exact for the V3 tokenizer, not necessarily for the priced model, so every cost in this paper is an estimate based on a proxy tokenizer."),
  p("The prices are DeepSeek's official list prices for its current fast model, deepseek-flash (DeepSeek-V4.1-Flash), at off-peak hours, as published on 27 November 2026 [@deepseek]: US$0.003 per million cache-hit tokens, US$0.15 per million cache-miss tokens and US$0.60 per million output tokens, a hit-to-miss ratio of 1 to 50. These are called the configured prices below. Section 4.5 repeats the analysis at peak prices and for the larger V4-Pro model, and Section 4.4 over a grid of price ratios. Rankings depend only on the ratios between the three prices, not on their level."),
  p("Because the prices of one provider may not generalise, Section 4.5 also prices the same simulated token counts under the billing models of four providers, using their official prices on 21 December 2026 [@deepseek,@anthropic,@openai,@google]. The providers differ in two respects besides price. Anthropic and OpenAI charge a premium for writing a prefix into the cache, 1.25 times the uncached price for their default cache lifetimes of five and thirty minutes and more for longer lifetimes, whereas DeepSeek and Google currently charge nothing extra. Their documented cache lifetimes range from five minutes to about one day. DeepSeek states only that unused entries are cleared within a few hours to a few days [@deepseek], so lifetimes of 6 hours and 3 days are both tested for it. Section 4.5 applies each lifetime to the benchmark's gaps between sessions. DeepSeek's own prices have also changed: when V4-Flash was released on 24 April 2026 a cache hit cost one fifth of a miss (US$0.028 against US$0.14 per million tokens), whereas V4.1-Flash, which replaced it on 10 September 2026, charges one fiftieth [@dsnews]."),
  p("The tokenizer and the priced model do not match: tokens are counted with DeepSeek-V3's tokenizer but billed at V4.1-Flash prices, so the V3 tokenizer is a proxy. It was used because it is published, runs locally without an API key, and is the tokenizer the whole pipeline was built and tested with. If the newer model splits text differently, every token count changes. A difference that is roughly proportional across strategies would rescale all costs without changing their order, because every strategy is counted with the same tokenizer, but this has not been checked, and a measured run would use the counts the provider reports. Reasoning tokens, which some current models produce before a reply and bill as output, are not modelled."),
  h2("3.4 The seven memory strategies"),
  p("Each strategy only decides what text the model sees. Table 2 lists them with their settings."),
  p("The study began with four strategies: full history, sliding window, incremental summarisation and BM25. Periodic summarisation, dense retrieval and hybrid retrieval were then added so that each family is represented by its common variants. Periodic summarisation matters most for the research question, because it is the only compressing strategy whose prompt start stays unchanged for several calls. After the extension the original four strategies still produce byte-identical prompts.", { after: 120 }),
  tcap("Memory strategies and settings", "strategies"),
  table(["Strategy", "Family", "What the model sees", "Setting", "Start of the prompt"], [
    ["Full history", "Baseline", "The whole conversation so far, in date order", "About 105,000 tokens at the end", "Stable; only grows at the end"],
    ["Sliding window", "Truncation", "The most recent turns only", "Last 8,000 content tokens", "Shifts every session"],
    ["Periodic summarisation", "Compression", "A summary rewritten every 5 sessions, plus the sessions since that rewrite", "Summary capped at 1,500 tokens", "Stable for 5 sessions, then changes"],
    ["Incremental summarisation [@wang]", "Compression", "A summary rewritten after every session, plus the current session", "Summary capped at 1,500 tokens", "Changes every session"],
    ["BM25 retrieval [@bm25]", "Sparse retrieval", "The 10 past turns with the best keyword match, plus the current session", "Top 10 turns", "Changes every call"],
    ["Dense retrieval [@dpr]", "Dense retrieval", "The 10 past turns closest in meaning, plus the current session", "Top 10 turns; bge-small-en-v1.5 [@bge]", "Changes every call"],
    ["Hybrid retrieval [@rrf]", "Sparse + dense", "The 10 past turns from the fused BM25 and dense rankings, plus the current session", "Top 10 turns; reciprocal rank fusion, k = 60", "Changes every call"],
  ], [1700, 1250, 2576, 1800, 1700]),
  p(`**Dense and hybrid retrieval.** Every turn is embedded once by a small model that runs on the local machine, so it needs no API and adds nothing to the bill${EMBED_MIN ? ` (embedding all turns of the ${nq} histories took about ${EMBED_MIN} minutes on a laptop CPU)` : ""}. A turn's vector depends only on that turn, so it cannot leak information from later sessions. During a session the search query is the average of that session's turn vectors, because no question has been asked yet and the session's own content is the only guide to which past turns are relevant. For the final question the query is the embedded question. Hybrid retrieval ranks past turns twice, by BM25 and by vector similarity, and merges the rankings with reciprocal rank fusion [@rrf].`),
  p("**Cache-friendly layouts.** The retrieval strategies place the retrieved turns before the current session, and the sliding window moves its starting point at every session, and both choices change the start of the prompt. To test how much of the cache benefit a different layout can recover, four variants were simulated in addition to the seven strategies (Section 4.7). In the three *tail* variants of the retrieval strategies the prompt begins with the current session and the retrieved turns follow it, so that within a session the start of the prompt only grows. The text shown is the same as in the original strategy, only reordered. In the *periodic sliding window* the starting point of the window moves only every five sessions, to the point that the ordinary window would choose, and newer turns are appended in between, so the prompt may exceed the 8,000-token budget until the next move."),
  h2("3.5 Replay procedure"),
  p("Each conversation is replayed in the order it happened. For one question and one strategy:"),
  ...numbered([
    "Sort the sessions by timestamp, so that no strategy ever sees the future.",
    "For each session, build the context with the strategy and make one short continuation call. This call stands for the assistant replying during that session, and it is how the cost of carrying memory into every session is counted.",
    "For the two summarisation strategies, make a summary call when a rewrite is due (after every session, or after every fifth session).",
    "After the last session, make the answer call: the strategy's context, the question date and the benchmark question.",
    "Log every call with its prompt token IDs, cache-hit tokens, cache-miss tokens and output tokens.",
  ]),
  p("Every request has the same two-message layout. The system message starts with a run identifier and then gives fixed instructions, and the user message holds the strategy's context followed by a fixed instruction. The identifier is unique to each question, strategy and run, so one run can never reuse another's cache and every run pays for its own memory. In deployment the fixed instructions would be the same for all users and could also be cached across conversations. They are shorter than 80 tokens, so under the baseline cache of the main design this would save at most about US$0.001 per conversation and would not change the ranking. Replies to continuation calls are never added to the history, so every strategy sees exactly the same conversation."),
  p("This main design makes one call per session and assumes that a cached prompt never expires. It is the most favourable case for caching, and it serves as a reference in which one assumption can be changed at a time. Section 4.6 relaxes both parts of it. The prompt layout is also varied. Many applications send every past turn as its own chat message instead of one block of text, so Section 4.3 repeats the main design in that native chat layout, with the fixed instruction moved to the system message."),
  h2("3.6 Cache simulation"),
  p("DeepSeek's documentation describes its cache in terms of prefix units [@deepseek]. Each request leaves one unit at the end of its input and one at the end of its output, a common prefix found across requests is stored as a unit, and long inputs are cut into further units at fixed token intervals. A request hits the cache only for a unit it matches in full, a unit must first be written to disk, which takes seconds, and hits are given on a best-effort basis. The current documentation does not publish the interval, so the simulator treats it as an assumption. It keeps, for each run, the token IDs of recent prompts. When a new prompt arrives it finds the longest shared prefix with a remembered prompt, rounds it down to whole 64-token blocks, which is the same as a prefix unit every 64 tokens, and bills that part as cache hits and the rest as misses. Units every 256, 1,024 and 4,096 tokens are tested as well. A cached prompt can also be given a lifetime. It then expires when more than that time has passed since the last call that contained it, measured on the timestamps of the sessions. Simulated output lengths are fixed at 100 tokens for a continuation, 30 for an answer and 1,450 for a summary. The summary length is close to the real summaries of the two pilots, which averaged between 1,261 and 1,467 tokens with a median at or just below the cap of 1,500. Real continuation replies were shorter (about 45 tokens on average on the real endpoint of Section 4.10), but every strategy makes the same continuation calls, so their length adds the same amount to every cost. Table 3 lists the three main scenarios. Five further assumption tests change one rule at a time: reuse of whole messages only, reuse of whole earlier requests only, 256-token blocks, a cache-construction delay on its own, and one cache shared by all runs. Three more change the unit interval to 1,024, 2,112 and 4,096 tokens, of which 2,112 is the interval measured on a real endpoint (Section 4.10)."),
  tcap("Cache scenarios (assumptions, not measurements)", "scenarios"),
  table(["Scenario", "Prefix matching", "Earlier prompts remembered", "Latest prompt already cached", "Lookups that fail", "Purpose"], [
    ["Optimistic", "Any shared token prefix", "All", "Yes", "0%", "Most favourable case"],
    ["Baseline", "Any shared token prefix", "Last 4", "Yes", "0%", "Assumed main case (units every 64 tokens, usable at once)"],
    ["Conservative", "Any shared token prefix", "Last 4", "No", "10%", "Pessimistic case for a best-effort cache"],
  ], [1400, 1650, 1450, 1450, 1200, 1876]),
  h2("3.7 Cost accounting and metrics"),
  p("Let T_hit, T_miss and T_out be the cache-hit, cache-miss and output tokens of a call, and p_hit, p_miss and p_out the corresponding prices per token. The billed cost of a call is", { keepNext: true }),
  eq("c = T_hit · p_hit + T_miss · p_miss + T_out · p_out"),
  p(`Every benchmark question comes with its own conversation, so the unit of cost is one conversation. A strategy's cost per conversation is the sum of Equation (1) over all of its calls for one conversation, averaged over the ${nq} conversations: carrying the memory through about ${Math.round(sessions)} sessions (one continuation call per session, plus any summary calls) and then answering the conversation's question. It is not the cost of a single answer, which is a small part of it. Because each conversation has exactly one question, cost per conversation and cost per question are the same number, and cost per correct answer (Section 3.9) divides it by accuracy. To answer RQ1, a counterfactual cost is computed from the same calls with all input billed at the miss price:`, { keepNext: true }),
  eq("c_nocache = (T_hit + T_miss) · p_miss + T_out · p_out"),
  p(`The cache-hit rate is T_hit / (T_hit + T_miss) summed over all calls. Confidence intervals for cost per conversation come from a bootstrap [@efron] with 2,000 resamples over conversations. Two strategies are compared with a paired bootstrap, which resamples the per-conversation difference in their costs, and they are called tied only when the 95% interval of that difference contains zero. In the main design the only tie is between periodic summarisation and hybrid retrieval under the baseline cache. These intervals cover only the variation between questions, not uncertainty about the cache model itself, which is the larger source of uncertainty. That is examined separately through the cache scenarios, assumption tests and price ratios. Embedding for dense and hybrid retrieval runs locally and is not part of the billed cost.`),
  h2("3.8 Break-even analysis"),
  p("Dividing every price by p_miss does not change which strategy is cheaper, so a ranking depends only on r_hit = p_hit / p_miss and r_out = p_out / p_miss. If both strategies use the cache, full history (subscript f) is cheaper than an alternative a exactly when r_hit is below", { keepNext: true }),
  eq("r* = [ w · (M_a − M_f) + (O_a − O_f) · r_out ] / (H_f − H_a)"),
  p("where H, M and O are the hit, miss and output tokens per conversation and w is the price of a missed token that is written to the cache, as a multiple of the uncached price (w = 1 for DeepSeek, which charges no write premium, and w = 1.25 for a five-minute cache at Anthropic). A write premium raises r* whenever the alternative misses more tokens than full history. The same comparison gives the share of failed cache lookups that full history can tolerate before it loses."),
  h2("3.9 Accuracy thresholds"),
  p("The main metric of a measured study would be cost per correct answer, the total cost divided by the number of correct answers [@pk2,@kapoor]. Since cost per correct answer equals c / A for accuracy A, strategy f has a lower cost per correct answer than strategy a exactly when", { keepNext: true }),
  eq("A_f / A_a > c_f / c_a"),
  p("The simulated cost ratio fixes how much more accurate one strategy must be than another to win. These are thresholds for a future measurement, not results."),
  p("The main study does not measure accuracy, but one part of it can be bounded without a model. LongMemEval marks the turns that hold each answer, so the answer-time prompt of every strategy can be searched for them. A strategy whose prompt no longer contains the evidence cannot read the answer from it, so the share of questions with all evidence present is an approximate ceiling on its accuracy (Section 4.9). It is not a strict bound, because a model can guess or infer an answer from part of the evidence. This happened four times in the pilots of Appendix C."),
  p("Accuracy was also measured directly, but only in a pilot on the 10 pilot questions (Appendix C), which are separate from the main sample. Each strategy answered every question once at temperature 0, with a free model (Gemini 3.5 Flash-Lite) in place of the DeepSeek model. The per-session reply calls were skipped, because their replies are never added to the history and do not change what the model sees at the question. The answers were graded with the official LongMemEval judge prompts [@lme] by a second free model (Gemini 3.1 Flash-Lite), and a random 10% of the judgements were checked by hand. Cost per correct answer combines this measured accuracy with the simulated cost of the same questions."),
  h2("3.10 Validation checks"),
  p("Before any cost is reported, the pipeline is checked in five ways."),
  ...[
    "**Input audit.** Every question is replayed through all seven strategies with a stub model. The audit checks that no context contains a later session, that retrieved excerpts come only from earlier sessions, that summary prompts contain only the sessions they should, and that all strategies get the same call schedule, question and date.",
    "**Simulator invariants.** For every call and scenario: hits never exceed the matched prefix, matched prefixes are whole blocks, the first call of every run is a full miss, and the more generous scenario never gets fewer hits.",
    "**Run isolation.** One cache shared by all runs must give exactly the same hits as separate caches, which shows that the run identifier keeps runs apart.",
    `**Unit tests.** ${TESTS} automated tests cover the cache simulator, the cost formulas, chronology and leak detection, sample integrity, token accounting, all seven strategies, the four layout variants, cache lifetimes and the chat layout.`,
    "**Real-cache check.** The ten pilot questions were replayed through the same pipeline on NVIDIA's free API endpoint (build.nvidia.com) [@nvidia], which is OpenAI-compatible and reports for every request how many prompt tokens were served from its cache (usage.prompt_tokens_details.cached_tokens). DeepSeek V4-Flash and V4.1-Flash had reached end of life on that endpoint (7 August and 16 November 2026), so the free model Nemotron 3.5 Lightning (model ID nvidia/nemotron-3.5-lightning-30b-a3b, a 30-billion-parameter mixture-of-experts model) was used instead. Its reasoning mode was switched off, temperature was 0, and the prompts, strategies, settings and output limits were those of the main design. The free tier allows about 40 requests per minute, so calls were spaced 1.6 s apart and retried after rate-limit errors. Prompts of up to 110,000 tokens were accepted. Answers were graded with the same judge as the accuracy pilot (Gemini 3.1 Flash-Lite). The measured share of input tokens served from the cache is compared with the simulated share for the same conversations, using the block size that the endpoint's own counts reveal (Section 4.10). A separate cache-expiry test measured how long the endpoint keeps a cached prompt. Seven copies of one full-history prompt of 25,840 tokens, each with its own session identifier, were sent together to write them to the cache. Each copy was then sent once more after its own gap of 0, 5, 15 or 30 minutes or 1, 2 or 3 hours, and at once a third time as a control.",
  ].map(bullet),
  h2("3.11 Tools and reproducibility"),
  p(`The pipeline is written in Python. It records its full configuration, code version and input hashes with every run, and it can be resumed after an interruption. Every simulated number in Section 4 can be reproduced without an API key. The measurements in Section 4.10 and Appendix C need free keys to repeat, and the repository holds their summarised results but not the raw call logs. The code, configuration files and simulated results are publicly available at https://github.com/bilalghafoor1009dev/ms_rm_thesis under the MIT licence, and the details and commands are in Appendix A (Table ${TN.repro}).`));

// 4 results
const rows6 = order.map((s) => [NAME[s], int(B[s].input), pct(B[s].hit_rate), `${x(B[s].cost, 4)} (${x(B[s].lo, 4)}–${x(B[s].hi, 4)})`, x(B[s].nocache, 4)]);
add(h1("4. Results"),
  p(`All figures in this section are simulated unless stated otherwise: token counts come from the DeepSeek-V3 tokenizer, which stands in for the priced model, cache hits follow the stated scenario, and costs use the configured prices. The exceptions are the cache hits measured on a real endpoint in Section 4.10 and the accuracy measured in Appendix C. Results are for the ${nq}-question sample${TQ < nq ? `, except the call-pattern test in Section 4.6, which was run on the ${TQ}-question pilot sample because it makes about five times as many calls` : ""}.`),
  h2("4.1 Validation"),
  p("Before any cost was computed, the pipeline and its outputs were checked, and Table 4 lists the checks and their results."),
  p(`The audit also found properties of the data that should be disclosed. In ${aud.chronology.n_raw_order_unsorted} of the ${aud.n_questions_audited} audited questions the raw histories are not in time order, so the replay sorts them. ${aud.chronology.n_questions_with_sessions_after_question_date ? `In ${aud.chronology.n_questions_with_sessions_after_question_date} questions some sessions carry a later time on the same day as the question, by at most ${x(24 * aud.chronology.max_days_after_question_date, 0)} hours, and no session is dated on a later day. In ${aud.chronology.n_questions_with_evidence_after_question_date} of them these sessions hold the evidence for the answer, and in 12 of the 22 audited temporal-reasoning questions the whole history falls on the question's day, so the times within that day are an artefact of the benchmark rather than later events. The temporal cutoff is therefore the question's calendar day, and the replay always asks the question after the last session. Removing the ${CX.n_excluded} questions changes no rank in any of the three cache scenarios (full history ${usd(CX.baseline.full_history.cost_excl)} per conversation on the remaining ${CX.n_kept}, against ${usd(CX.baseline.full_history.cost_all)} on all ${nq}).` : "No session is dated after its question."} The sliding window's limit counts turn content only, so with session headers its rendered context reaches at most ${int(aud.rolling_window.max_rendered_tokens)} tokens, ${pct(100 * (aud.rolling_window.max_rendered_tokens / 8000 - 1))} above the nominal 8,000.`),
  tcap("Validation checks", "validation"),
  table(["Check", "Scope", "Result"], [
    ["Sample reproduces from the seed; hash unchanged", `${nq} main + 10 pilot questions`, "Pass"],
    ["A session later in the replay shown in any context", "Seven strategies", `Pass (${aud.strategy_inputs.future_leaks} leaks)`],
    ["Session dated after the question's day", `${nq} main + 10 pilot questions`, `Pass (${aud.chronology.n_sessions_after_question_day} sessions)`],
    [`Ranks without the ${CX.n_excluded} questions with later same-day sessions`, "Main design, three scenarios", CX.ranks_unchanged ? "Pass (unchanged)" : "FAIL"],
    ["Current session missing from the context", "Seven strategies", `Pass (${aud.strategy_inputs.current_session_missing} cases)`],
    ["Retrieved excerpts come only from earlier sessions", "BM25, dense, hybrid", `Pass (${aud.strategy_inputs.bm25_excerpt_leaks} leaks)`],
    ["Summary prompts contain only the allowed sessions", "Both summary strategies", `Pass (${aud.strategy_inputs.summary_prompt_violations} violations)`],
    ["Same session order, call schedule, question and date", "Seven strategies", aud.strategy_inputs.identical_call_schedule_all ? "Pass (identical)" : "FAIL"],
    ["Run identifier isolates runs", "Shared-cache test", N.invariants.isolation ? "Pass (hits identical)" : "FAIL"],
    ["Simulator invariants", "All calls, all scenarios", `${N.invariants.passed === N.invariants.n ? "Pass" : "FAIL"} (${N.invariants.passed} of ${N.invariants.n})`],
    ["Unit tests", "Whole code base", `Pass (${TESTS})`],
  ], [4200, 2626, 2200]),
  h2("4.2 Cost of the seven strategies"),
  p(`Under the baseline cache scenario, with one call per session and a cache that never expires, full history is the cheapest strategy at ${usd(fh.cost)} per conversation, although it sends far more tokens than any other. Table 5 gives the figures and Figure 3 sets tokens against dollars.`),
  ...fig(FIG("fig3_tokens_vs_cost.png"), "Tokens sent (left) against cost (right) for the seven strategies (baseline cache). Full history sends by far the most tokens, but almost all of them are cached, so it costs the least."),
  p(`Full history sends ${x(mn(tokRatio), 0)} to ${x(mx(tokRatio), 0)} times more input tokens than the other strategies. Without a cache it would cost ${usd(fh.nocache)} per conversation, ${x(mn(nocacheMult), 0)} to ${x(mx(nocacheMult), 0)} times more than any other. With the cache it is the cheapest, because ${pct(fh.hit_rate)} of its input is billed at the low price.`),
  tcap(`Tokens, cache-hit rate and cost per conversation of about ${Math.round(sessions)} sessions plus its question (${nq} questions, baseline cache scenario; 95% bootstrap interval in brackets)`, "costs"),
  table(["Strategy", "Input tokens per conversation", "Cache-hit rate", "Cost with cache (US$)", "Cost without cache (US$)"], rows6,
    [2300, 1500, 1200, 2326, 1700], { highlight: (i) => i === 0 }),
  note("Source: reports/v14/main/scenario_summary_SIMULATED.csv."),
  p(`Periodic summarisation sits between the two. About ${pct(B.periodic_summary.hit_rate, 0)} of its input is served from the cache, and it costs ${usd(B.periodic_summary.cost)} per conversation against ${usd(B.running_summary.cost)} for incremental summarisation, mainly because it makes about ${x(cpq.periodic_summary.summary, 0)} summary calls per conversation instead of about ${x(cpq.running_summary.summary, 0)}.`),
  p(`Dense retrieval is cheaper than BM25, but caching has little to do with it. Both get almost no cache hits (${pct(B.dense.hit_rate)} and ${pct(B.bm25.hit_rate)}). Dense retrieval sends ${pct(100 * (1 - B.dense.input / B.bm25.input), 0)} fewer tokens because the turns it selects are shorter. Over all questions it is not less likely to hold the answer, although it is for three of the six question types (Section 4.9).`),
  p(`The ranking is stable across question types. Full history is the cheapest strategy in ${Object.values(N.per_type_cheapest).filter((s) => s === "full_history").length} of the 6 types under the baseline scenario (Appendix B, Table ${TN.types}).`),
  h2("4.3 The ranking depends on how the cache behaves"),
  p(`Under the conservative scenario the order turns around. Full history becomes ${fhConsPlace} at ${usd(C.full_history.cost)} per conversation${fhConsBehind} and ${lc(consCheapest)} becomes the cheapest at ${usd(C[consCheapest].cost)} (Table 6, Figure 4).`),
  ...fig(FIG("fig4_scenarios.png"), "Cost per conversation under two cache assumptions. The two strategies that depend on the cache, full history and periodic summarisation, move; the other five barely change."),
  p(`A drop in full history's hit rate from ${pct(fh.hit_rate)} to ${pct(C.full_history.hit_rate)} is enough to roughly triple its cost, because each uncached token costs fifty times more than a cached one. The conservative scenario assumes that the latest prompt is not yet cached when the next one arrives and that 10% of lookups fail. ${T("test_build_lag_only").full_history.rank > 1 ? `The construction delay alone already costs full history its lead (${usd(T("test_build_lag_only").full_history.cost)}, rank ${T("test_build_lag_only").full_history.rank}), because in the main design the call that would reuse a session's prompt is the very next one. With hours between sessions a delay of a few seconds would not matter. The conservative scenario is therefore a stress test, realistic only for calls that follow each other at once, and not a forecast for one call per session.` : `The construction delay alone raises full history's cost to ${usd(T("test_build_lag_only").full_history.cost)} but leaves it the cheapest.`}`),
  tcap("Cache-hit rate and cost per conversation under the conservative scenario, and cost rank in each scenario (1 = cheapest)", "conservative"),
  table(["Strategy", "Hit rate, conservative", "Cost, conservative (US$)", "Rank, baseline", "Rank, conservative"],
    order.map((s) => [NAME[s], pct(C[s].hit_rate), x(C[s].cost, 4), String(B[s].rank), String(C[s].rank)]),
    [2500, 1700, 1926, 1450, 1450], { highlight: (i) => i === 0 }),
  p(`The result also depends on how the provider matches prompts and on how the application lays them out. In the main design every prompt ends with a fixed instruction inside the same user message as the context, so no earlier request is ever a complete prefix of the next, and full history depends on the provider reusing part of a message. If only whole messages or whole requests could be reused, it would get no cache hits and cost ${usd(T("test_message_boundary").full_history.cost)}. This weakness belongs to the layout and not to the strategy. When every past turn is sent as its own chat message, each request extends the one before it, and full history costs ${usd(CH.test_request_prefix.full_history.cost)} and stays the cheapest strategy even if only whole earlier requests are reused. Table ${TN.rules} compares the two layouts under each matching rule.`),
  tcap("Cost per conversation of full history (cost rank in brackets) and the cheapest strategy, by cache rule and message layout (US$, cache never expires)", "rules"),
  table(["Cache rule", "Full history, one message", "Cheapest, one message", "Full history, native chat messages", "Cheapest, native chat messages"],
    RULES.map(([lab, a, b]) => [lab, ...[a, b].flatMap((D) => (D ? [`${x(D.full_history.cost, 4)} (${rankIn(D, "full_history")})`, `${NAME[cheapIn(D)]} (${x(D[cheapIn(D)].cost, 4)})`] : ["–", "–"]))]),
    [2826, 1500, 1700, 1500, 1500]),
  note("Source: reports/v14/main/, interval/, block2112/ and chat_layout/. The unit of 2,112 tokens is the one measured on NVIDIA's endpoint (Section 4.10). For the chat layout it was simulated for full history and dense retrieval only, since the other strategies are dearer than both even with 64-token units."),
  p(`The spacing of the cached units matters as well, because up to one unit at the end of every reusable prefix is billed as a miss. Units of 256 tokens leave the ranking unchanged, and with units of 1,024 tokens full history costs ${usd(IV.test_block_1024.full_history.cost)} and still ranks ${IV.test_block_1024.full_history.rank === 1 ? "first" : IV.test_block_1024.full_history.rank}. With units of 2,112 tokens it costs ${usd(B21.block_2112.full_history.cost, 4)} and dense retrieval is slightly cheaper at ${usd(B21.block_2112.dense.cost, 4)}, and with units of 4,096 tokens the gap widens. DeepSeek does not publish its interval, so this condition has to be measured before the baseline result can be relied on. Sharing one cache across all runs gives exactly the same hits as separate caches.`),
  h2("4.4 Price sensitivity and break-even points"),
  p(`Rankings depend on the ratio between the cache-hit and cache-miss prices. The configured ratio is 0.020 (1 to 50). Under the baseline scenario full history stays cheaper than a given strategy only while that ratio is below the value in Table ${TN.breakeven}. How the cost of each strategy changes as that ratio rises is shown in Figure 5.`),
  tcap("Hit-to-miss price ratio below which full history is cheaper, and the share of failed cache lookups it can tolerate (baseline scenario, configured prices)", "breakeven"),
  table(["Compared with", "Break-even price ratio r*", "Failed lookups full history can tolerate"],
    others.map((s) => [NAME[s], x(rStar[s], 3), pStar[s] != null ? pct(100 * pStar[s]) : "–"]), [3400, 2800, 2826]),
  ...fig(FIG("fig5_price_ratio.png"), "Cost per conversation as the price of cached tokens rises (baseline cache; miss and output prices fixed). Full history depends heavily on that price, while the other strategies hardly change. Triangles mark the hit-to-miss ratios of V4-Pro and of V4-Flash at its launch price (Table 9)."),
  p(`The margin is set by dense retrieval. At the configured prices full history needs a cache-hit rate of at least ${pct(100 * N.ref_hit_rate_star)} to stay the cheapest, and the simulation gives it ${pct(fh.hit_rate)}. If more than ${pct(100 * pStar.dense)} of cache lookups failed, or if cached tokens cost more than ${pct(100 * rStar.dense)} of the normal price, dense retrieval would be cheaper. These two thresholds hold for ten retrieved turns and a cache that never expires. Section 4.6 varies the lifetime of the cache and Section 4.9 the number of retrieved turns, and both move them.`),
  h2("4.5 Other prices and other providers"),
  p("DeepSeek charges double at peak hours and offers a larger model, V4-Pro, at a different price ratio. Table 9 repeats the baseline analysis at each of its official prices [@deepseek], and at the price at which V4-Flash was launched in April 2026 [@dsnews]."),
  p(`Peak prices are exactly double the off-peak ones, so every cost doubles and the ranking stays the same. V4-Pro's ratio of ${x(pro.r_hit, 3)} is close to the break-even point against dense retrieval (${x(rStar.dense, 3)}), so the comparison there is ${pro.cheapest === "full_history" ? "decided by a thin margin" : "already reversed"}, and full history ranks ${pro.rank.full_history} of 7. At the price at which V4-Flash was launched, when a cached token cost a fifth of an uncached one, ${lc(launch.cheapest)} is the cheapest strategy and full history ranks ${launch.rank.full_history} of 7 even under the baseline cache. A single price change by the same provider, five months apart, is enough to reverse the result.`),
  tcap("Cost per conversation at DeepSeek's official prices: current prices of 27 November 2026 and the launch price of V4-Flash (baseline cache; US$ per million tokens)", "dsprices"),
  table(["Price setting", "Hit / miss / output", "Ratio r_hit", "Full history (US$)", "Cheapest strategy", "Rank of full history"], [
    ["V4.1-Flash, off-peak (used throughout)", "0.003 / 0.15 / 0.60", x(flashOff.r_hit, 3), x(flashOff.cost.full_history, 4), NAME[flashOff.cheapest], String(flashOff.rank.full_history)],
    ["V4.1-Flash, peak", "0.006 / 0.30 / 1.20", x(flash.r_hit, 3), x(flash.cost.full_history, 4), NAME[flash.cheapest], String(flash.rank.full_history)],
    ["V4-Pro, off-peak", "0.022 / 0.66 / 1.98", x(proOff.r_hit, 3), x(proOff.cost.full_history, 4), NAME[proOff.cheapest], String(proOff.rank.full_history)],
    ["V4-Pro, peak", "0.044 / 1.32 / 3.96", x(pro.r_hit, 3), x(pro.cost.full_history, 4), NAME[pro.cheapest], String(pro.rank.full_history)],
    ["V4-Flash at launch, 24 April 2026 [@dsnews]", "0.028 / 0.14 / 0.28", x(launch.r_hit, 3), x(launch.cost.full_history, 4), NAME[launch.cheapest], String(launch.rank.full_history)],
  ], [1900, 1800, 1050, 1350, 1750, 1176]),
  note("Source: DeepSeek pricing page [@deepseek], accessed 27 November 2026; results in reports/v14/main/cost_presets_SIMULATED.csv. Off-peak prices are half of peak; peak hours are 01:00–04:00 and 06:00–10:00 UTC on weekdays. The launch price was replaced on 10 September 2026 [@dsnews]."),
  p(`Table ${TN.providers} applies the billing models of DeepSeek and three other providers to both call patterns, including the write premium of Equation (3). Each provider's documented cache lifetime is applied to the benchmark's gaps between sessions. A session that begins within that lifetime finds the previous prompt in the cache, and any other session starts without it. For each strategy the cheaper of caching on and caching off is taken, since a deployer can switch caching off when the write premium outweighs the discount.`),
  tcap("Cost per conversation under the billing models of four providers, with each documented cache lifetime applied to the benchmark's gaps between sessions (official prices of 21 December 2026, US$ per million tokens; cost rank of full history in brackets)", "providers"),
  table(["Provider and model", "Hit / miss / output", "Write premium", "Cache lifetime", "Per session: full history", "Per session: cheapest", "Per turn: full history", "Per turn: cheapest", "Rank of full history if the cache never expired (session / turn)"],
    PROWS.map(([k, h, lab]) => [PVL[k], `${PV[k].hit} / ${PV[k].miss} / ${PV[k].output}`, `${x(PV[k].write, 2)}×`, lab,
      ...["session", "turn"].flatMap((D) => { const g = PL[D][k][h]; const c = bestIn(g); return [`${x(g.full_history.best, 3)} (${g.full_history.rank})`, `${NAME[c]} (${x(g[c].best, 3)})`]; }),
      `${PL.session[k].never.full_history.rank} / ${PL.turn[k].never.full_history.rank}`]),
    [1500, 1150, 700, 800, 950, 1250, 950, 1300, 1000]),
  note("Sources: [@deepseek,@dsnews,@anthropic,@openai,@google]; results in reports/v14/lifetime/provider_lifetimes_SIMULATED.csv. The write premium multiplies the uncached price of every missed prompt token. Full history costs the same per session in both Anthropic rows because at these lifetimes it is cheaper with caching switched off (with caching on it would cost US$" + x(PL.session.anthropic_sonnet55_5m["0.083333"].full_history.on, 3) + " and US$" + x(PL.session.anthropic_sonnet55_1h["1"].full_history.on, 3) + "), so neither the premium nor the lifetime enters. All rows use 64-token units. Calls within a session are taken to follow each other within the lifetime. Minimum cacheable prompt lengths (512 to 4,096 tokens) are not modelled. OpenAI documents its 30 minutes as a minimum and Google its day as a maximum, so the costs that depend on the cache are pessimistic for OpenAI and optimistic for Google."),
  p(`At its documented lifetime no provider makes full history the cheapest strategy. With one call per session dense retrieval is the cheapest in every row, and with one call per turn it is dense retrieval or periodic summarisation. At the Anthropic, OpenAI and Google prices, and at DeepSeek's launch price, full history would not be the cheapest even if the cache never expired. Only at DeepSeek's current price, and only with one call per session, does a cache that never expires put it first.`),
  p(`The one-hour cache at Anthropic needs a comment. Its price ratio of ${x(PV.anthropic_sonnet55_1h.hit / PV.anthropic_sonnet55_1h.miss, 3)} lies below the break-even value that Equation (3) gives for its write premium (${x(A1.star, 3)} against dense retrieval, one call per session, cache never expiring), which would seem to favour full history. That comparison assumes that both strategies use the cache. Dense retrieval gets almost no cache hits, so a deployer would switch caching off for it and avoid the premium. It then costs ${usd(A1.denseOff)}, less than the ${usd(A1.fhOn)} that full history costs with this cache if it never expires. The second figure is not in Table ${TN.providers}, which gives costs at the documented lifetime, but in the results file named under it. The condition r_hit < r* is therefore sufficient only when no write premium is charged.`),
  h2("4.6 Calls per turn and cache lifetime"),
  p(`The main design makes one call per session and never lets the cache expire. Real use differs in two ways. An assistant answers every user turn, and a provider keeps a cached prompt only for a limited time. Both assumptions were relaxed. A second simulation makes one call after every user turn (about ${Math.round(tw.full_history.calls)} calls per conversation instead of about ${Math.round(sessions)}), and in both simulations the lifetime of the cache was varied from five minutes to two weeks and applied to the benchmark's gaps between sessions (Section 3.2). Tables ${TN.lifeS} and ${TN.lifeT} give the results for the 64-token units of the baseline scenario, and Figure 6 plots them. Coarser units are taken up at the end of this section.`),
  tcap("Cost per conversation (US$) by cache lifetime, one call per session, 64-token units (cost rank among the seven strategies in brackets, 1 = cheapest; the last four rows are other settings and are not ranked)", "lifeS"),
  lifeTable(LS, LSO.map(([l, k]) => [l, OL.session[k]])),
  note("Source: reports/v14/lifetime/session_lifetimes_SIMULATED.csv and other_settings_lifetimes_SIMULATED.csv. The last column repeats Table 5. A session keeps its cache hits if it starts within the lifetime of the previous session. This rule matches the full simulator exactly for full history and to within " + pct(100 * GP.rule_vs_simulator_max_rel_diff) + " for every other strategy."),
  p(`With one call per session, dense retrieval is the cheapest of the seven strategies at their main settings at every lifetime tested up to seven days. Full history costs ${x(LS.ttl_24h.full_history.cost / LS.ttl_24h.dense.cost, 1)} times as much as dense retrieval if the cache lasts one day, ${x(LS.ttl_48h.full_history.cost / LS.ttl_48h.dense.cost, 1)} times as much at two days and ${x(LS.ttl_72h.full_history.cost / LS.ttl_72h.dense.cost, 1)} times as much at three days. With 64-token units the two mean costs cross at a lifetime of about eight days. The crossing point is uncertain, since the 95% paired interval of the difference contains zero for lifetimes from ${FDZ[0]} to ${FDZ[FDZ.length - 1]} days. Full history is clearly cheaper from ${FDW} days upward.`),
  p(`This crossing belongs to the main settings. With five retrieved turns dense retrieval is cheaper than full history at every lifetime, and with twenty turns full history has the lower mean cost from about ${XC.dense_k20.mean} days. Two versions of the sliding window are also cheap. Full history overtakes a window of 4,000 tokens at about ${XC.window_4000.mean} days, and the window that moves every five sessions (Section 4.7) only at about ${XC.window_periodic.mean} days. The 4,000-token window is cheaper than dense retrieval with ten turns at every lifetime in the table, but it holds all the evidence for only ${pct(N.evidence_w4000, 0)} of questions and the stepped window for ${pct(EV.all.rolling_window_periodic, 0)} (Section 4.9). The crossing against dense retrieval also moves from about 8 to about ${XC.dense_without_one_day_histories.mean} days without the ${GP.n_one_day_histories} histories that fall on a single day, and to about ${XC.dense_native_chat_layout.mean} days when every turn is sent as its own chat message.`),
  p(`The mean hides a difference between conversations. With a lifetime of one day full history is still cheaper than dense retrieval in ${pct(FD["1d"].share, 0)} of the conversations, and with three days in ${pct(FD["3d"].share, 0)}. Its mean cost is driven by the conversations with a few long gaps, each of which bills the whole history once at the full price. An application whose users return every day would therefore see a lower cost for full history than the mean suggests.`),
  ...fig(FIG("fig6_lifetimes.png"), "Cost per conversation against the lifetime of the cache, for the two call patterns with 64-token units (log scale). Full history depends on the lifetime far more than any other strategy, followed by periodic summarisation.", undefined, true),
  tcap("Cost per conversation (US$) by cache lifetime, one call per user turn, 64-token units (cost rank among the seven strategies in brackets, 1 = cheapest; the last row is a variant and is not ranked)", "lifeT"),
  lifeTable(LTU, [["Sliding window, moved every 5 sessions", OL.turn.rolling_window_periodic]]),
  note("Source: reports/v14/lifetime/turnlevel_lifetimes_SIMULATED.csv. Calls within a session are taken to follow each other without a pause longer than the lifetime, which is optimistic for the shortest lifetimes. In this design the lifetime rule was not compared with the full simulator. It is exact for full history and an upper bound on the hits of the other strategies."),
  p(`With one call per turn full history is never the cheapest strategy, whatever the lifetime. Of the seven strategies periodic summarisation is the cheapest from one hour upward (${usd(LTU.ttl_1h.periodic_summary.cost)} at one hour and ${usd(LTU.never.periodic_summary.cost)} without expiry), and dense retrieval is the cheapest at five minutes. The window that moves every five sessions is cheaper still from six hours upward, but it rarely holds the evidence (Section 4.9). Full history falls from ${usd(LTU.ttl_5m.full_history.cost)} at five minutes to ${usd(LTU.never.full_history.cost)} without expiry, where it ranks second. If every session began with an empty cache it would cost ${usd(tcs.full_history.cost)}, about ${x(tcs.full_history.cost / tcs[turnOrder("cold_sessions")[0]].cost, 0)} times the cheapest strategy, although ${pct(tcs.full_history.hit_rate, 0)} of its input would still be cached, because the first call of every session pays the full price for the whole history.`),
  p(`Periodic summarisation gains the most from calls at every turn, because within a session the summary stays fixed at the start of the prompt and later turns reuse it. Retrieval and the sliding window lose ground. Their context changes from call to call, so they get little reuse even inside a session, and they now pay for about five times as many calls. Longer waits therefore favour different strategies in the two patterns. If users return after a day or two, dense retrieval is the safe choice for an assistant that is called once per visit, and periodic summarisation for one that answers every turn.`),
  p(`**Coarser cache units.** These lifetimes assume cached units of 64 tokens. The analysis was repeated with units of 1,024 tokens and with the 2,112 tokens measured on a real endpoint (Section 4.10). With one call per session and 1,024-token units, full history has the lower mean cost only from about ${U1K.mean} days instead of ${U64.mean}, and is clearly cheaper from ${U1K.clear} days instead of ${U64.clear}. With 2,112-token units it is never cheaper than dense retrieval. Even if the cache never expires it costs US$${x(U2K.never.diff, 4)} more per conversation (95% paired interval US$${x(U2K.never.lo, 4)} to US$${x(U2K.never.hi, 4)}). With one call per turn periodic summarisation is the cheapest from one hour upward with 64-token units, from six hours with 1,024 and from twelve hours with 2,112, among the lifetimes tested. Dense retrieval is the cheapest below these lifetimes, and full history is not the cheapest at any of them. The crossing at eight days is therefore a result for finely spaced units and not a general one, and DeepSeek does not publish the spacing of its units (reports/v14/lifetime/units_lifetimes_SIMULATED.csv and units_crossings_SIMULATED.csv).`),
  h2("4.7 Cache-friendly prompt layouts"),
  p(`The sliding window and the retrieval strategies get few cache hits because the start of their prompts keeps changing (Section 3.4). Table ${TN.variants} shows how much of the cache benefit the two layouts of Section 3.4 recover, in the main design and with one call per turn, for a cache that never expires and for one that is empty at the start of every session. Each variant is ranked as if it replaced its original among the seven strategies.`),
  tcap("Cost per conversation (US$) of the original strategies and their cache-friendly variants (rank among seven strategies in brackets, 1 = cheapest)", "variants"),
  table(["Strategy", "Per session, baseline cache", "Per session, conservative cache", "Per turn, cache never expires", "Per turn, cold cache at each session"],
    VPAIRS.flatMap(([b, v, lab]) => [[NAME[b], ...VCOLS.map((c) => `${x(baseCost(c, b), 3)} (${baseRank(c, b)})`)],
      [lab, ...VCOLS.map((c) => `${x(varCost(c, v), 3)} (${varRank(c, b, v)})`)]]),
    [2626, 1600, 1600, 1600, 1600], { highlight: (i) => i === 1 }),
  note("Source: reports/v14/variants/ (main/ and turnlevel_main/), " + nq + " questions, same prices and cache rules as the seven strategies."),
  p(`Moving the window only every five sessions is the more effective change. In the main design it lowers the cost of the sliding window from ${usd(B.rolling_window.cost)} to ${usd(varCost("s:baseline", pw))} per conversation, second only to full history (${usd(fh.cost)}), because the start of the prompt now stays unchanged for five sessions and the cache-hit rate rises from ${pct(B.rolling_window.hit_rate)} to ${pct(varHit("s:baseline", pw))}. With one call per turn and a cache that survives between sessions it is the cheapest of all strategies, at ${usd(varCost("t:warm", pw))} against ${usd(tw.full_history.cost)} for full history, and with a cold cache at each session it moves from rank ${TU.cold_sessions.rolling_window.rank} to rank ${varRank("t:cold_sessions", "rolling_window", pw)}. The saving is bought with more text: between two moves the window grows past its budget, so it sends ${x(VAR.session.baseline[pw].input / B.rolling_window.input, 1)} times as many tokens as the ordinary window. Section 4.9 shows that neither window usually still holds the answer when the question is asked.`),
  p(`Placing the retrieved turns after the current session does not help. In the main design every call begins a new session, so neither layout finds a cached prefix and both cost about the same. With one call per turn the variants cost more than the originals (dense retrieval ${usd(varCost("t:warm", "dense_tail"))} against ${usd(tw.dense.cost)} with a cache that never expires). Within a session the retrieved turns often stay the same from one call to the next, so in the original layout the whole block of excerpts is reused, whereas in the tail layout only the growing current session in front of it can be. Moving the changing part of a prompt to the end pays only when that part changes on every call. A block that stays the same for several calls is better placed first.`),
  h2("4.8 How much context each strategy has when it answers"),
  p("The strategies do not give the model the same amount of text when the question is asked (Table 14). This does not affect cost comparisons, but it matters for any accuracy comparison."),
  p(`The sliding window has about ${x(ctx.rolling_window.mean / ctx.dense.mean, 0)} times as much text as dense retrieval and ${x(ctx.rolling_window.mean / ctx.running_summary.mean, 0)} times as much as the incremental summary. Any accuracy difference between these strategies would mix the kind of strategy with the amount of text it was given.`),
  tcap(`Size of the prompt when the question is answered (${nq} questions)`, "context"),
  table(["Strategy", "Mean prompt tokens", "Smallest", "Largest", "Share of full history"],
    Object.keys(ctx).sort((a, b) => ctx[b].mean - ctx[a].mean).map((s) => [NAME[s], int(ctx[s].mean), int(ctx[s].min), int(ctx[s].max), pct(ctx[s].share)]),
    [2826, 1700, 1500, 1500, 1500]),
  note("Summary lengths are simulator placeholders (1,450 tokens), and real summaries are capped at 1,500 tokens."),
  h2("4.9 Is the answer still in the prompt, and what does it cost to keep it there?"),
  p(`Table ${TN.context} shows how much text each strategy keeps, but not whether that text is what the question needs. LongMemEval marks the turns that contain each answer, so for the ${EV.n_questions} questions that have an answer (the ${EV.excluded} abstention questions are left out) the answer-time prompt of every strategy was searched for those turns. Table ${TN.evidence} gives the share of questions for which all evidence turns are present, and the cost per answerable question, which is the cost per conversation divided by that share. The share is an approximate ceiling on accuracy, not a strict one, because a model sometimes answers correctly from part of the evidence (Section 3.9).`),
  tcap(`Evidence present in the prompt when the question is answered (${EV.n_questions} questions with an answer), and cost per answerable question (US$)`, "evidence"),
  table(["Strategy", "All evidence present", "Some evidence present", "Cost per answerable question, main design", "Cost per answerable question, per turn with an empty cache at each session"],
    EVS.map((k) => [EVN[k], pct(EV.all[k], 0), pct(EV.any[k], 0), isSum(k) ? "–" : x(perAns(evCostMain(k), k), 3), isSum(k) ? "–" : x(perAns(evCostCold(k), k), 3)]),
    [2626, 1500, 1500, 1700, 1700], { highlight: (i) => i === 0 }),
  note("Source: reports/v14/evidence/ (scripts/evidence_check.py; no model, no API). The variants with retrieved turns last show the same text as their originals and give identical shares. Simulated summaries are placeholders, so for the two summary strategies only evidence kept word for word is counted; a real summary may still carry the fact, and no cost per answerable question is given."),
  p(`Only full history keeps the evidence for every question. The retrieval strategies keep all of it for ${pct(EV.all.bm25, 0)} (BM25) to ${pct(EV.all.hybrid, 0)} (hybrid) of questions and lose it most often on preference and multi-session questions. BM25 keeps it for ${pct(EV.by_type["single-session-preference"].bm25, 0)} of preference and ${pct(EV.by_type["multi-session"].bm25, 0)} of multi-session questions, and dense retrieval for ${pct(EV.by_type["single-session-preference"].dense, 0)} and ${pct(EV.by_type["multi-session"].dense, 0)}. Dense retrieval also keeps it for only ${pct(EV.by_type["temporal-reasoning"].dense, 0)} of temporal questions, against ${pct(EV.by_type["temporal-reasoning"].bm25, 0)} for BM25. The sliding window keeps it for just ${pct(EV.all.rolling_window, 0)}, because in most questions the answer lies further back than the last 8,000 tokens. The variant that moves every five sessions does little better (${pct(EV.all.rolling_window_periodic, 0)}), so the saving reported in Section 4.7 buys a prompt that rarely holds the answer.`),
  p(`Counted per answerable question, full history is the cheapest strategy in the main design (${usd(fh.cost)}, against ${usd(perAns(evCostMain("dense"), "dense"))} for dense retrieval). Its advantage then also survives shorter cache lifetimes (64-token units). At three days it costs ${usd(LS.ttl_72h.full_history.cost)} per answerable question against ${usd(100 * LS.ttl_72h.dense.cost / EV.all.dense)} for dense retrieval, and at two days it costs ${usd(LS.ttl_48h.full_history.cost)} and dense retrieval is cheaper. The 95% bootstrap interval of the difference excludes zero only from about five days. The measure has a limit, because most of the cost comes from the calls made during the sessions, while the evidence is checked only for the final question. With one call per turn and an empty cache at each session dense retrieval stays cheaper (${usd(perAns(evCostCold("dense"), "dense"))} against ${usd(tcs.full_history.cost)}).`),
  p(`**The number of retrieved turns.** Ten retrieved turns are a choice, and Table ${TN.topk} varies it. Retrieving five turns lowers the cost of dense retrieval to ${usd(TK_(5, "dense").cost)}, below full history (${usd(fh.cost)}) even when the cache never expires, but the prompt then holds all the evidence for only ${pct(TK_(5, "dense").all, 0)} of questions. With twenty turns it holds it for ${pct(TK_(20, "dense").all, 0)} at ${usd(TK_(20, "dense").cost)}, and with fifty for ${pct(TK_(50, "dense").all, 0)} at ${usd(TK_(50, "dense").cost)}, ${x(TK_(50, "dense").cost / TK_(10, "dense").cost, 1)} times the cost at ten turns.`),
  tcap(`Effect of the number of retrieved turns on cost and evidence (one call per session, baseline cache), and the thresholds of Section 4.4 for full history (${usd(fh.cost, 4)} per conversation, all evidence for 100% of questions)`, "topk"),
  table(["Strategy", "Retrieved turns", "Cost per conversation (US$)", "All evidence present", "Cost per answerable question (US$)", "Break-even price ratio r*", "Failed lookups full history can tolerate"],
    ["dense", "hybrid", "bm25"].flatMap((s) => [5, 10, 20, 50].map((k) => { const t = TK_(k, s); return [NAME[s], String(k), x(t.cost, 4), pct(t.all, 0), x(100 * t.cost / t.all, 3), x(t.r_star, 3), t.p_star > 0 ? pct(100 * t.p_star) : "none"]; })),
    [1900, 900, 1300, 1200, 1400, 1200, 1300], { highlight: (i) => i % 4 === 1 }),
  note("Source: the folders topk_5, topk_20 and topk_50 of reports/v14/sensitivity/ and the matching evidence folders of reports/v14/. Shaded rows are the main design. “None” means that full history is dearer even if no lookup fails."),
  p(`The thresholds of Section 4.4 are therefore not constants of the problem. Against dense retrieval the tolerated share of failed lookups is negative with five turns, ${pct(100 * TK_(10, "dense").p_star)} with ten, ${pct(100 * TK_(20, "dense").p_star)} with twenty and ${pct(100 * TK_(50, "dense").p_star, 0)} with fifty. Retrieval is cheap partly because it retrieves little. A comparison of cost alone rewards the strategy that finds the answer less often, so cost and evidence should be reported together.`),
  h2("4.10 Cache hits measured on a real endpoint"),
  p(`The simulator was checked against a real provider cache (Section 3.10). NVIDIA's free endpoint [@nvidia] reports the cached prompt tokens of every request. This is not DeepSeek's cache, and the check cannot show how DeepSeek's cache behaves. All ${NV.meta.n_nonzero_cached_counts} non-zero cached counts it reported were multiples of ${int(NV.meta.cache_block_tokens)} tokens, so it caches in units of ${int(NV.meta.cache_block_tokens)} tokens and not in the 64-token units assumed in the baseline scenario. The ${NV.meta.n_questions} pilot questions were replayed on it with Nemotron 3.5 Lightning as the model, in ${NV.meta.real_calls.toLocaleString("en-US")} real calls, exactly the calls the simulator makes. All seven strategies were run on all ${NV.meta.n_questions} questions. Table ${TN.nv} compares the measured share of input tokens served from the cache with the share the simulator predicts for units of ${int(NV.meta.cache_block_tokens)} tokens.`),
  p(`With the right unit size the simulator predicts the cache of this endpoint closely. Full history had ${pct(100 * NVS.full_history.real_hit_share)} of its input served from the cache, against ${pct(100 * NVS.full_history.sim_hit_share)} predicted, and the sliding window ${pct(100 * NVS.rolling_window.real_hit_share)} against ${pct(100 * NVS.rolling_window.sim_hit_share)}. Periodic summarisation reached ${pct(100 * NVS.periodic_summary.real_hit_share)} against ${pct(100 * NVS.periodic_summary.sim_hit_share)}. The four other strategies got no cache hits at all, against at most ${pct(100 * NVS.bm25.sim_hit_share)} predicted, so only the order of the first three could be checked. When one question was run twice, the measured shares differed by at most ${x(NV.meta.repeat_max_abs_diff_pp, 1)} points.`),
  tcap(`Share of input tokens served from the cache, measured on a free endpoint and simulated with the same ${int(NV.meta.cache_block_tokens)}-token units, and cost per conversation at DeepSeek V4.1-Flash prices with each share (US$)`, "nv"),
  table(["Strategy", "Measured hit share", "Simulated hit share", "Cost with simulated share", "Cost with measured share"],
    NVK.map((k) => [NAME[k], pct(100 * NVS[k].real_hit_share), pct(100 * NVS[k].sim_hit_share), x(NVS[k].cost_sim, 3), x(NVS[k].cost_measured_share, 3)]),
    [2626, 1600, 1600, 1600, 1600], { highlight: (i) => i === 0 }),
  note(`Source: reports/v14/nvidia_validation/ (scripts/real_vs_sim.py). Model ${NV.meta.model[0]} on build.nvidia.com, 21–22 and 28 December 2026, one run at temperature 0. The two tokenizers count differently, so costs apply each hit share to the simulator's token totals. Costs are means over the ${NV.meta.n_questions} pilot questions.`),
  p(`Few lookups failed. Of the ${NVS.full_history.calls_hit_possible} full-history calls whose previous prompt was long enough to fill a cache unit, ${NVS.full_history.calls_no_hit_though_possible} (${pct(nvLostPct)}) found nothing in the cache, all within ${nvFhLostGapMin} minutes of the call before, presumably because the shared endpoint sent them to a server without the entry. Twelve of the 13 came early in a conversation, when the prompt was still short, so the measured share of cached tokens is only ${x(100 * (NVS.full_history.sim_hit_share - NVS.full_history.real_hit_share), 1)} points below the predicted one. This figure should not be compared directly with the ${pct(100 * pStar.dense)} of Table ${TN.breakeven}, which assumes failures spread evenly over all tokens.`),
  p(`The coarser units matter more than the failures. At DeepSeek's prices with the measured shares, dense retrieval costs ${usd(NVS.dense.cost_measured_share)} per conversation and full history ${usd(NVS.full_history.cost_measured_share)}. Dense retrieval is the cheapest of the seven strategies on this endpoint and is cheaper than full history on each of the ${NV.meta.n_questions} questions. The mean difference is US$${x(NVD.mean, 4)} (paired bootstrap 95% interval US$${x(NVD.lo, 4)} to US$${x(NVD.hi, 4)}). The simulation with ${int(NV.meta.cache_block_tokens)}-token units on all ${nq} questions agrees in direction but not in size (Table ${TN.rules}). There the mean difference is US$${x(U2K.never.diff, 4)} (95% interval US$${x(U2K.never.lo, 4)} to US$${x(U2K.never.hi, 4)}), and dense retrieval is cheaper on ${U2K.never.dense_cheaper} of the ${nq}. On the ten pilot questions the simulated difference is US$${x(NVS.full_history.cost_sim - NVS.dense.cost_sim, 4)}, so the rest of the measured difference comes from the lower hit share that full history reached on the real endpoint. The baseline ranking was therefore not reproduced on the only real cache that was tested. Ten questions are still a small sample, so the size of the difference is only a rough estimate.`),
  p(`A separate test showed how long a cached prompt lasts on this endpoint. Sent again after 0 or ${NVE.survived_max_min} minutes, a prompt of ${NVE.prompt_tokens.toLocaleString("en-US")} tokens had ${pct(100 * nvExpHit, 0)} of its tokens served from the cache. Sent again after ${NVE.expired_min_min}, 30, 60, 120 or 180 minutes, it had none. Each control call made straight afterwards found the prompt cached again, so these misses were expiry and not a server without the entry. A cached prompt therefore lasts between ${NVE.survived_max_min} and ${NVE.expired_min_min} minutes on this endpoint. No full-history call in the pilot came more than ${nvFhGapMin} minutes after the one before it, so expiry did not affect Table ${TN.nv}. In use it would, since only ${pct(GP["share_within_1h_%"], 0)} of the sessions in the sample begin within an hour of the previous one, and at such lifetimes full history is among the most expensive strategies (Tables ${TN.lifeS} and ${TN.lifeT}).`),
  h2("4.11 What the costs imply for cost per correct answer"),
  p("By Equation (4), each cost ratio turns into the accuracy ratio a strategy must reach to win on cost per correct answer."),
  p(`Under the baseline scenario full history is the cheapest per conversation, so another strategy wins only if it is more accurate than full history by at least its cost ratio. That ratio is ${others.map((s) => `${x(accRatio[s], 2)} for ${lc(s)}`).join(", ")}.`),
  p(`Under the conservative scenario full history is ${fhConsRank === 7 ? "the most expensive" : "the second most expensive"}, so it wins against ${lc(consCheapest)} only if it is at least ${x(consRatio, 2)} times as accurate. Even a perfect full-history score would require ${lc(consCheapest)} to answer fewer than ${pct(100 / consRatio, 0)} of questions correctly.`),
  p("Published results give a sense of scale, although they are not predictions for this setup. On LongMemEval, full context scored 82.4% against 49.0% for a fact-based memory system [@pk1], a ratio of 1.68. On knowledge-update questions bounded memory lowered accuracy from 92% to 77% on short histories [@patel], a ratio of 1.19 computed from those figures. On LongMemEval's temporal, multi-session and abstention questions, full context scored 53.1% against 42.9% for BM25 and 18.9% for a running summary [@gautam], ratios of 1.24 and 2.81. In a controlled comparison the direction depended on the model. Full context and retrieval were within three points of each other with GPT-4o-mini, full context gained 14 points with Gemini, and retrieval gained 31 points with Claude Sonnet [@memdelta]. Ratios of this size are comparable to the cost ratios above, so accuracy could decide the comparison either way."),
  ...sensSection(),
  h2("4.13 Status of the hypotheses"),
  p(`Table ${TN.hyp} summarises the evidence for each cost hypothesis and whether it is supported.`),
  tcap("Status of the cost hypotheses", "hyp"),
  table(["Hypothesis", "Evidence", "Status"], [
    ["H1: caching sharply lowers full-history cost and changes the ranking", `Cost falls by ${pct(100 * (1 - fh.cost / fh.nocache), 0)}; full history moves from rank 7 without cache to rank 1 under the baseline cache. With the benchmark's session gaps it is first among the seven strategies only if the cache lasts about eight days or longer with 64-token units (Table ${TN.lifeS}), and never with 2,112-token units.`, "Supported for the main design only"],
    ["H2: periodic summarisation falls between full history and incremental summarisation", `Hit rate ${pct(B.periodic_summary.hit_rate)}, between ${pct(fh.hit_rate)} and ${pct(B.running_summary.hit_rate)}; cost ${usd(B.periodic_summary.cost)}, between ${usd(fh.cost)} and ${usd(B.running_summary.cost)}. With one call per turn it is cheaper than both.`, "Supported for the main design only"],
    ["H3: retrieval gets few cache hits; cost follows retrieved text", `Hit rates ${pct(mn(["bm25", "dense", "hybrid"].map((s) => B[s].hit_rate)))} to ${pct(mx(["bm25", "dense", "hybrid"].map((s) => B[s].hit_rate)))}; cost order follows input tokens.`, "Supported"],
  ], [3000, 4026, 2000], { leftAll: true }));

// 5 discussion
add(h1("5. Discussion"),
  p(`The results confirm that prompt caching can make the strategy that transmits the most tokens the least expensive, but the conditions are narrow. The assistant must be called about once per session, the cached prompt must survive the gaps between sessions, which on this benchmark means a lifetime of about eight days or longer against dense retrieval with ten turns and 64-token units, cached units must be closely spaced (with 1,024 tokens the lifetime rises to about ${U1K.mean} days, and with 2,112 no lifetime is long enough), and cached tokens must be very cheap relative to uncached ones. At the documented cache lifetimes of the providers examined here, these conditions are not met together.`),
  p("These conditions can be checked before deployment. Where they hold, the common recommendation to reduce cost by summarising or truncating the history is not supported. Where they do not hold, cost models that assume ideal caching, such as a flat 90% discount [@pk1], overstate the benefit, and retrieval or periodic summarisation is the economical choice. A ranking based on token counts alone cannot tell the two situations apart."),
  p(`The results also explain why earlier studies disagree. Without a cache this simulation reproduces their conclusion: full history is by far the most expensive strategy, and BM25 costs about ${x(bm25NoCacheShare, 0)}% of it, between the 4.8% on LoCoMo and the 85.9% on short LongMemEval histories measured by Gautam and K.C. [@gautam]. With a discount of 50% to 90%, as assumed by Pollertlam and Kornsuwannawit [@pk1] and MemoryAgentBench [@mab], the break-even analysis still favours dense retrieval with ten turns, although not every retrieval setting with twenty or fifty turns (Table ${TN.topk}). Only when cached tokens become very cheap, as on current DeepSeek prices, and the cache survives for long enough between sessions, does full history come out ahead. The earlier results and this one do not contradict each other.`),
  p(`The results also answer the limitation left open by the two base papers. Wang et al. [@wang] proposed a recursive summary as an alternative to an expensive extension of the context window, and named the cost of calling the model as the factor they did not measure. They made no claim about billing. When their method is priced here, the shorter prompt lowers the bill below that of full history only in some usage patterns. In the main design, incremental summarisation is the most expensive of the seven strategies, because every rewrite produces a new prompt start and a summary call of its own. With one call per turn it costs less than full history when the cache lasts twelve hours or less, although periodic summarisation or dense retrieval is cheaper still. Liang et al. [@liang] reduced the stored memory by more than half, but measured that saving in tokens. Because their memory is updated and compressed as sessions arrive, it shares the prompt structure of a summary, and the results here suggest that such a saving in tokens need not become a saving in the bill. The same applies to prompt compression [@hudpc]. The LiveCtx policy [@livectx], which sends the full history whenever it fits the budget, would on these results be cheap only where full history is cheap, that is, when the cache survives between calls.`),
  p("The extension from four to seven strategies yields two further observations. First, periodic summarisation shows that the choice is not all or nothing. Rewriting the summary less often keeps part of the prompt stable and recovers about half of the cache benefit while the prompt stays small, so the rewrite interval becomes a setting that trades cache reuse against freshness. Second, dense retrieval is a much stronger cost competitor than BM25, and it is the cheapest strategy for one call per session at every lifetime tested up to seven days. That advantage has a price. With ten turns it holds all the evidence for about three quarters of the questions, and retrieving enough turns to come close to full history costs clearly more than a cached full history (Section 4.9)."),
  p("The simulation also identifies the source of the cost of summarisation. Incremental summarisation is the most expensive alternative in the main design, not because its prompts are long but because it pays for a summary call after every session and gets no cache hits. This matches what agent studies found: LLM-based condensation adds tokens of its own [@condense,@lindenbauer], and rewriting a context destroys the cached prefix that would otherwise have made it cheap [@satish,@lumer]. When calls are made on every turn, the same stable summary becomes an advantage."),
  p("The lifetime analysis adds the most important qualification. The main design, with a cache that never expires, is the most favourable case for full history and not a typical one. One call per session is also far fewer than these dialogues would need, since answering every user turn takes about 246 calls. The only pattern in which full history comes first is therefore not how a chat assistant would normally serve them, but closer to an assistant that acts once per visit. An assistant used in long sittings with few pauses keeps its cache warm, whereas an assistant that is revisited every few days pays for the whole history again at each visit. Real traces suggest that both cases are common. Coding agents reach cache-hit rates above 95% during active work, but almost every request misses after an hour of inactivity [@tracelab]. For RQ3, call frequency and cache lifetime matter as much as the strategy itself."),
  p("For practitioners the results suggest a short checklist before choosing a memory strategy to save money:"),
  ...numbered([
    "Find out whether the provider reuses partial prefixes inside a message, and how long cached entries live.",
    "Compute the provider's hit-to-miss price ratio and compare it with the break-even values in Table 8.",
    `Compare the time between visits with the cache lifetime. Full history pays off only if nearly all visits fall inside it, because every visit outside it bills the whole history again. With a lifetime of three days ${pct(GP["share_within_72h_%"], 0)} of the gaps here fall inside, and full history still costs ${x(LS.ttl_72h.full_history.cost / LS.ttl_72h.dense.cost, 1)} times as much as dense retrieval. Measure the unit size of the cache too, because with units of about 2,000 tokens full history did not pay off at any lifetime. Otherwise choose dense retrieval for one call per visit or periodic summaries for a call at every turn.`,
    "Keep the start of the prompt stable where possible. With a long-lived cache, a sliding window that moves in steps of several sessions costs about half as much as one that moves every session (Section 4.7). With one call per session and a lifetime of one hour or less it costs more. Check first that the window still holds the information users ask about (Section 4.9).",
    "Measure the cache-hit rate and the unit size on a few real conversations before committing, since a small drop in hits can triple the cost of a cache-dependent strategy.",
    "Decide how much evidence the prompt must hold before comparing costs, since retrieval becomes cheaper by finding the answer less often (Section 4.9).",
  ]),
  p("These results do not identify the best strategy overall, which also depends on accuracy. A strategy that costs half as much but answers half as many questions correctly is no cheaper per correct answer. The thresholds in Section 4.11 state the accuracy each strategy must reach to win on cost per correct answer and thus provide explicit targets for a measured study. The pilots in Appendix C are too small to decide whether any strategy meets them."));

// 6 limitations
add(h1("6. Limitations and Threats to Validity"),
  p(`Cost figures come from a simulation, not from billing, and cache-hit rates come from assumed cache rules. DeepSeek's own cache was never measured. Its models had been retired on the free endpoint (Section 3.10), its documentation publishes neither the spacing of its cached units nor a fixed lifetime, and the main result depends on both. The one real cache that was tested belongs to another provider and serves another model. It caches in units of ${int(NV.meta.cache_block_tokens)} tokens and forgets a prompt within ${NVE.expired_min_min} minutes, and under either condition full history is not the cheapest strategy. The 10% lookup-failure rate in the conservative scenario is a placeholder and not a measured value.`),
  p(`The gaps between sessions come from the benchmark's timestamps, which were assigned by its authors and are not a record of real users (Section 3.2). A different distribution of gaps would move the lifetime at which full history becomes the cheapest strategy. In the per-turn simulation the calls within a session are taken to follow each other without long pauses, which favours every strategy that uses the cache. The benchmark gives one timestamp per session, so gaps run from one start to the next and the length of a session is ignored. This matters only for the shortest lifetimes.`),
  p("The model's replies are placeholders, so the main study measures no accuracy, and no strategy is recommended overall. The evidence check in Section 4.9 gives only an approximate ceiling. The accuracy pilots in Appendix C cover 10 questions and use free models (Gemini and Nemotron), not the DeepSeek model whose prices are applied."),
  p("Several inputs were held fixed. The strategies give the model very different amounts of text when the question is asked, from about 2% to 100% of the history (Table 14). Simulated replies have set lengths (100 tokens for a continuation, 30 for an answer and 1,450 for a summary). Summary length, rewrite interval, window size and the number of retrieved turns were each varied alone (Sections 4.9 and 4.12), not in combination. The embedding model reads at most 512 tokens of a turn. About one fifth of turns are longer and are ranked on their first part only, although the full turn is still shown to the model when retrieved."),
  p("Token counts come from the DeepSeek-V3 tokenizer, which stands in for the priced V4.1-Flash model (Section 3.3), whereas real billing would use the provider's own counts. The main prices are DeepSeek's list prices of November 2026. They replaced a launch price under which the main result is reversed (Table 9), and they will change again, which is why every ranking claim is also stated as a function of the price ratio."),
  p(`Finally, other providers enter only through their prices, write premiums and documented lifetimes (Table ${TN.providers}), not through their own matching rules or minimum cacheable lengths. The results come from LongMemEval's synthetic dialogues and may not carry over to agents that use tools. With ${nq} questions the bootstrap intervals in Table 5 are narrow, but they capture only the variation between questions. The larger uncertainty lies in the cache model, which is why every result is reported under several assumptions.`));

// 7 conclusion
add(h1("7. Conclusion"),
  p("Retaining the full conversation history is commonly regarded as the most expensive memory strategy for conversational assistants based on large language models. This study asked when prompt-cache billing makes it the cheapest one. The answer is that this happens only in a narrow case, which can be recognised in advance. The four research questions are answered in turn below."),
  p(`With respect to the first research question, caching reduces the cost of full history in the main design by ${pct(100 * (1 - fh.cost / fh.nocache), 0)} and moves it from the most expensive strategy to the least expensive, at ${usd(fh.cost)} per conversation against ${usd(B.dense.cost)} for dense retrieval, even though it transmits ${x(mn(tokRatio), 0)} to ${x(mx(tokRatio), 0)} times more tokens than any other strategy. This holds for one call per session and a cache that never expires. With respect to the second research question, the advantage is easily lost. Against dense retrieval with ten turns it disappears if more than ${pct(100 * pStar.dense)} of cache lookups fail, if cached tokens cost more than ${pct(100 * rStar.dense)} of the uncached price, or if cached units are 2,112 tokens or more apart. It does not depend on the reuse of partial messages when every turn is sent as its own chat message. At the prices tested for Anthropic, OpenAI and Google, and at DeepSeek's own launch price for V4-Flash, full history is never the least expensive strategy.`),
  p(`With respect to the third research question, call frequency and cache lifetime decide the ranking. On the benchmark's own timestamps, where half of the sessions begin within ${x(GP.median_h, 1)} hours of the previous one, full history has the lowest mean cost for one call per session only if the cache lasts about eight days or longer. This holds for the seven strategies at their main settings and for 64-token units. With 1,024-token units the lifetime rises to about ${U1K.mean} days, and with the 2,112-token units of the one real cache measured, full history is not the cheapest at any lifetime. With five retrieved turns full history never becomes the cheaper of the two, and with twenty it does so at about ${XC.dense_k20.mean} days. With lifetimes of one to three days dense retrieval is the cheapest and full history costs ${x(LS.ttl_72h.full_history.cost / LS.ttl_72h.dense.cost, 1)} to ${x(LS.ttl_24h.full_history.cost / LS.ttl_24h.dense.cost, 1)} times as much. When the assistant responds at every turn, periodic summarisation is the cheapest for lifetimes of one hour or more with 64-token units and of twelve hours or more with 2,112-token units, and full history is not the cheapest at any lifetime.`),
  p(`With respect to the fourth research question, in the main design another strategy would achieve a lower cost per correct answer than full history only if it were ${x(mn(others.map((s) => accRatio[s])), 2)} to ${x(mx(others.map((s) => accRatio[s])), 2)} times as accurate. Accuracy itself was not measured at scale. The evidence check shows, however, that the low cost of retrieval is partly the result of retrieving little. Ten turns hold all the evidence for ${pct(EV.all.dense, 0)} of questions with dense retrieval, and fifty turns hold it for ${pct(TK_(50, "dense").all, 0)} at ${x(TK_(50, "dense").cost / TK_(10, "dense").cost, 1)} times the cost. Counted per question whose evidence is still in the prompt, full history has a lower mean cost than dense retrieval once the cache lasts three days, and a clearly lower one from about five days.`),
  p("The principal contribution of this study is to demonstrate, using token-level accounting on full-length conversation histories, that the cost of a memory strategy is not a fixed property of the strategy itself. It depends on the price of cached tokens, the lifetime and unit size of the cache, the frequency of calls and the amount of evidence the prompt is required to hold. This addresses the cost question that the base papers left open, since Wang et al. named the cost of model calls as a limitation and Liang et al. reported efficiency only in tokens and latency. The results come from simulation with a proxy tokenizer on synthetic dialogues, DeepSeek's own cache was not measured, and no actual provider billing was incurred. The break-even points reported here are therefore targets for the measured study outlined in the following section. The choice of a memory strategy should be based on the provider's cache rules, the expected pattern of use and the evidence required, rather than on token counts alone."));

// 8 future work
add(h1("8. Future Work"),
  p(`The most important direction for future work is a measured study that runs the same pipeline against the provider's API, which requires dedicated funding. The design of this study is complete, and its first steps have already been tried on a free endpoint with another model, which confirmed partial-prefix cache hits in practice (Section 4.10). On the provider's own API, a probe with waits of one hour to three days would first measure how long DeepSeek keeps a prompt and how its cached units are spaced, the two unknowns on which the main result depends most. A ten-question pilot would then calibrate the cache scenarios and verify the grading procedure, followed by a full run of ${nq} questions, seven strategies and three repetitions. Answers would be graded with the official LongMemEval judge [@lme], with a manual check of 10% of the judgements. Accuracy differences would be tested for statistical significance, and cost per correct answer would be reported with bootstrap confidence intervals [@efron]. Based on the simulation, the generation cost of the full run is projected at approximately US$${Math.round(budgetBase / 5) * 5} to US$${Math.round(budgetCons / 5) * 5} at the configured prices, or approximately US$${Math.round(2 * budgetBase / 5) * 5} to US$${Math.round(2 * budgetCons / 5) * 5} at V4.1-Flash peak prices. Accuracy alone could be measured at considerably lower cost, because the continuation calls serve only to measure cost and their outputs never enter the conversation history.`),
  p(`Several extensions would strengthen the comparison. The accuracy pilots and the real-cache check should be extended to the full sample. The cache check should also be repeated on a paid endpoint, since a shared free server may drop cached prompts more often. Future studies should also assign every strategy an equal context budget at answer time, so that differences in accuracy reflect the strategy rather than the amount of text available to the model. ${TQ < nq ? `The per-turn simulation should be repeated on all ${nq} questions, and the` : "The"} lifetimes applied to benchmark timestamps should be repeated on the visit times of real users. Section 4.7 evaluated two cache-friendly layouts, and further layouts, such as a retrieved set that is refreshed only every few turns or a summary rewritten at fixed intervals of time rather than sessions, should be evaluated in the same way.`),
  p("The generality of the findings should also be examined. Further work should measure the trade-off between cost and accuracy as the number of retrieved turns, the window size, the summary length and the rewrite interval change together. The comparison should be measured, not only priced, with providers that apply different cache policies and price ratios, on LoCoMo and the longer LongMemEval_M histories, and on tool-using agents. Structured, fact-based memory systems such as Mem0 [@mem0], self-managed memory such as M4 [@liang], query-time context selection such as LiveCtx [@livectx], larger embedding models and a re-ranking stage should be included, together with the cost of computing embeddings through a paid API. Finally, response latency should be reported alongside cost, since cached prompts are generally also processed more quickly."));

// Neurocomputing end matter: declarations before the reference list. Statements that name people or tools
// come from the local, git-ignored submission.json (acknowledgement, genai), so they never enter the repository.
if (NEUCOM) {
  add(h1("CRediT authorship contribution statement"),
    p("**Bilal Abdul Ghafoor:** Conceptualization, Methodology, Software, Data curation, Formal analysis, Investigation, Validation, Visualization, Writing – original draft, Writing – review and editing."),
    h1("Declaration of competing interest"),
    p("The author has no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper."),
    h1("Funding"),
    p("This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors."),
    h1("Data availability"),
    p("All code, configuration files, simulated outputs and measured results are openly available at https://github.com/bilalghafoor1009dev/ms_rm_thesis. The LongMemEval benchmark data are publicly available from their original authors [@lme]. Appendix A lists the commands that reproduce the simulated tables and figures. The raw call logs of the two measured pilots are available from the author on request."));
  if (SUBD.acknowledgement) add(h1("Acknowledgements"), p(SUBD.acknowledgement));
  if (SUBD.genai) add(h1("Declaration of generative AI and AI-assisted technologies in the manuscript preparation process"), p(SUBD.genai));
}

// references (in order of first citation)
{ const unused = Object.keys(REFS).filter((k) => !CITED.includes(k));
  if (unused.length) { console.error("UNCITED REFERENCES: " + unused.join(", ")); process.exitCode = 2; } }
if (REF_ORDER && (REF_ORDER.length !== CITED.length || !CITED.every((k) => REF_ORDER.includes(k)))) {
  console.error("REF_ORDER does not match the cited keys"); process.exitCode = 2; }
if (process.env.REF_DUMP) fs.writeFileSync(process.env.REF_DUMP, JSON.stringify(CITED));
add(h1("References"), ...(REF_ORDER || CITED).map((k, i) => new Paragraph({ children: [new TextRun({ text: `[${i + 1}] ${REFS[k]}`, size: IEEE ? 16 : 21 })],
  alignment: IEEE ? AlignmentType.LEFT : undefined,
  indent: IEEE ? { left: 400, hanging: 400 } : { left: 540, hanging: 540 }, spacing: { after: IEEE ? 30 : 80, line: IEEE ? 200 : undefined } })));

// appendix A
add(h1("Appendix A. Reproducibility"),
  p("All simulated results can be reproduced without an API key. The measurements on free endpoints (Section 4.10 and Appendix C) need free keys, and their summarised results are in the repository. The code, configuration files and all simulated results are available at https://github.com/bilalghafoor1009dev/ms_rm_thesis (MIT licence). The LongMemEval_S data is not redistributed there; the repository explains how to download it from Hugging Face."),
  tcap("Reproducibility details", "repro"),
  table(["Item", "Value"], [
    ["Code repository", "https://github.com/bilalghafoor1009dev/ms_rm_thesis"],
    ["Sample file SHA-256", aud.sample_file_sha256],
    ["Dataset SHA-256", aud.dataset_sha256],
    ["Sampling seed", "2026"],
    ["Tokenizer", "deepseek-ai/DeepSeek-V3 (local copy, exact chat template)"],
    ["Embedding model", "BAAI/bge-small-en-v1.5, run locally with ONNX"],
    ["Simulated outputs", "reports/v14/ (main, audit, turnlevel_main, lifetime, chat_layout, interval, block2112, sensitivity, evidence, evidence_topk_5, evidence_topk_20, evidence_topk_50, variants, paired)"],
    ["Free models used for measurement", "Answers: gemini-3.5-flash-lite (Google AI Studio) and nvidia/nemotron-3.5-lightning-30b-a3b (build.nvidia.com). Judge: gemini-3.1-flash-lite. Temperature 0, one run."],
    ["Measured outputs (free models)", "reports/v14/accuracy_pilot_free/, reports/v14/nvidia_validation/"],
    ["Automated tests", `${TESTS} passed`],
  ], [2600, 6426], { leftAll: true }),
  p("Commands, run from the repository root:", { keepNext: true }),
  ...["python scripts/embed_turns.py --sample main",
    "python scripts/audit_inputs.py --samples main pilot --report-dir reports/v14/audit",
    "python scripts/simulate_scenarios.py --sample main --out experiments/v14/main --report-dir reports/v14/main",
    "python scripts/cost_sensitivity.py --sample main --report-dir reports/v14/main",
    "# likewise with config/sim_scenarios_interval.yaml (interval), _block2112.yaml (block2112, with --sample pilot pilot2112, with --layout chat chat_layout_block2112) and _lifetime.yaml (lifetime)",
    "python scripts/simulate_scenarios.py --sample main --scenarios config/sim_scenarios_interval.yaml --out experiments/v14/interval --report-dir reports/v14/interval",
    "python scripts/simulate_scenarios.py --sample main --layout chat --scenarios config/sim_scenarios_layout.yaml --out experiments/v14/chat_layout --report-dir reports/v14/chat_layout",
    "python scripts/simulate_turn_level.py --sample main --out experiments/v14/turnlevel --report-dir reports/v14/turnlevel_main --session-level reports/v14/main/scenario_summary_SIMULATED.csv --session-calls experiments/v14/main/calls_SIMULATED.csv",
    "python scripts/lifetime_turn_level.py --session-calls experiments/v14/main/calls_SIMULATED.csv --turn-calls experiments/v14/turnlevel/calls_SIMULATED.csv --check-calls experiments/v14/lifetime/calls_SIMULATED.csv --report-dir reports/v14/lifetime",
    "# sensitivity (Sections 4.9 and 4.12), one run per file in config/sensitivity/, for example",
    "python scripts/simulate_scenarios.py --sample main --config config/sensitivity/topk_5.yaml --scenarios config/sim_scenarios_lifetime.yaml --strategies bm25 dense hybrid --out experiments/sens_topk_5 --report-dir reports/v14/sensitivity/topk_5",
    "python scripts/evidence_check.py --sample main --config config/sensitivity/topk_5.yaml --strategies bm25 dense hybrid --report-dir reports/v14/evidence_topk_5",
    "python scripts/evidence_check.py --sample main --report-dir reports/v14/evidence",
    "# cache-friendly layouts (Section 4.7), also with simulate_turn_level.py",
    "python scripts/simulate_scenarios.py --sample main --strategies rolling_window_periodic bm25_tail dense_tail hybrid_tail --out experiments/offline_main7_variants --report-dir reports/v14/variants/main",
    "python scripts/lifetime_alternatives.py",
    "python scripts/lifetime_units.py",
    "python scripts/paired_tests.py --reports reports/v14",
    "# accuracy pilot (Appendix C), free Google AI Studio key in .env",
    "python scripts/run.py --mode real --accuracy-only --sample pilot --config config/free_tier.yaml --out experiments/pilot_acc_free",
    "python scripts/judge.py --out experiments/pilot_acc_free --config config/free_tier.yaml",
    "# real-cache check (Section 4.10), free NVIDIA key in .env as NVIDIA_API_KEY",
    "python scripts/run.py --mode real --sample pilot --config config/nvidia_free.yaml --out experiments/nvidia_pilot",
    "python scripts/judge.py --out experiments/nvidia_pilot --config config/nvidia_free.yaml",
    "python scripts/cache_expiry.py --config config/nvidia_free.yaml --out experiments/nvidia_expiry --tag run1",
    "python scripts/real_vs_sim.py --run experiments/nvidia_pilot --repeat experiments/nvidia_smoke --expiry experiments/nvidia_expiry --sim reports/v14/pilot2112/unit_tokens_SIMULATED.csv --scenario block_2112 --out reports/v14/nvidia_validation",
    "python -m pytest"].map((c) => new Paragraph({ children: [new TextRun({ text: IEEE ? ieeeRefs(c) : c, font: "Courier New", size: IEEE ? 13 : 18 })], spacing: { after: IEEE ? 20 : 40 } })));

// appendix B
const types = Object.keys(N.per_type);
assert(types.every((t) => N.per_type_cheapest[t] === "full_history"), "Appendix B: full history cheapest for every question type");
add(h1("Appendix B. Cost by Question Type"),
  tcap("Cost per conversation (US$) by question type, baseline cache scenario (cheapest in each row in bold)", "types"),
  table(["Question type", ...order.map((s) => NAME[s].replace(" summarisation", " summ.").replace(" retrieval", ""))],
    types.map((t) => { const c = N.per_type[t]; const best = N.per_type_cheapest[t];
      return [QT[t] || t, ...order.map((s) => (s === best ? `**${x(c[s], 4)}**` : x(c[s], 4)))]; }),
    [1920, 1016, 1016, 1016, 1016, 1016, 1016, 1010]),
  note("Source: reports/v14/main/unit_tokens_SIMULATED.csv, 20 questions per type."));

// appendix C: the two accuracy pilots
add(h1("Appendix C. Accuracy Pilots"),
  p(`Accuracy was measured only on the ${AP.meta.n_questions} pilot questions, and the results are reported here for transparency and not as evidence for a ranking. In the first pilot ${AP.meta.answer_model} answered every question once with each strategy, and in the second Nemotron 3.5 Lightning answered during the run of Section 4.10. Both were graded by ${AP.meta.judge_model} with the official LongMemEval judge prompts. Table ${TN.acc} gives the counts.`),
  tcap(`Correct answers in the two accuracy pilots, and simulated cost on the ${AP.meta.n_questions} pilot questions`, "acc"),
  table(["Strategy", `Pilot 1 (Gemini), correct of ${AP.meta.n_questions}`, `Pilot 1, correct of the ${AP.n_nonabs} questions with an answer`, `Pilot 2 (Nemotron), correct of ${NV.meta.n_questions}`, `Pilot 2, correct of the ${AP.n_nonabs} questions with an answer`, "Simulated cost per conversation (US$)"],
    APS.map((k) => [NAME[k], String(AP.correct[k]), String(AP.correct_nonabs[k] ?? 0), String(NVA[k].correct), String(NVA[k].correct - NVA[k].correct_abs), x(AP.cost[k], 3)]),
    [2300, 1300, 1500, 1400, 1300, 1300]),
  note("Source: reports/v14/accuracy_pilot_free/ and reports/v14/nvidia_validation/. One run at temperature 0. Two of the ten questions are abstention questions, whose correct answer is that the information was never given. Costs are simulated for DeepSeek V4.1-Flash, baseline cache scenario (reports/v14/pilot/)."),
  p(`In the first pilot full history and the three retrieval strategies each answered ${AP.correct.full_history} of ${AP.meta.n_questions} questions, the two summaries ${AP.correct.periodic_summary} and ${AP.correct.running_summary}, and the sliding window ${AP.correct.rolling_window}. With ten questions, the 95% Wilson interval for 8 of 10 runs from 49% to 94%. Between full history and the sliding window the difference is significant (Fisher's exact test, p = 0.005), but between full history and periodic summarisation it is not (p = 0.07). The pilot therefore cannot establish that summaries answer fewer questions, although it is consistent with it. A hand check of ${AP.meta.hand_check.n} randomly drawn judgements agreed with the judge in every case.`),
  p(`In the second pilot dense retrieval answered ${NVA.dense.correct} of ${NV.meta.n_questions}, BM25 and hybrid retrieval ${NVA.bm25.correct} each, full history ${NVA.full_history.correct}, incremental summarisation ${NVA.running_summary.correct}, periodic summarisation ${NVA.periodic_summary.correct} and the sliding window ${NVA.rolling_window.correct}. Full history did not answer significantly more questions than the sliding window here (p = 0.18), and its difference from dense retrieval is not significant either (p = 0.58). In neither pilot did full history answer more questions than any retrieval strategy, so the pilots give no sign that its complete context brings higher accuracy, although ten questions could not rule out a moderate advantage. In four cases, all in the second pilot, a retrieval strategy or the sliding window was marked correct although its prompt did not hold all the evidence, which is why Section 4.9 treats the evidence share as an approximate ceiling.`));

// ------------------------------------------------------------------ document
const LI = IEEE ? { left: 300, hanging: 200 } : { left: 540, hanging: 300 }, NI = IEEE ? { left: 320, hanging: 260 } : { left: 540, hanging: 360 };
const numberingConfig = [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
  style: { paragraph: { indent: LI } } }] }];
for (let i = 0; i < numRef; i++) numberingConfig.push({ reference: "num" + i, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.",
  alignment: AlignmentType.LEFT, style: { paragraph: { indent: NI } } }] });

// IEEE: split the body into one-column (title, wide tables) and two-column continuous sections
function ieeeSections() {
  // Full-width blocks: a wide table with its caption and source note. A figure that directly follows a
  // wide table with no note in between joins the block, because LibreOffice can split such a figure
  // from its caption where the two columns resume (it did so for Fig. 4).
  // Space below a full-width block is the first line of the two-column text that follows, because
  // LibreOffice drops spacing at the end of a one-column section.
  const spacer = (after) => new Paragraph({ spacing: { before: 0, after, line: 160 }, children: [new TextRun({ text: "", size: 12 })] });
  for (let i = body.length - 1; i >= 0; i--) {
    const e = body[i];
    if (!(e instanceof Table)) continue;
    let end = i + (body[i + 1] && body[i + 1].__note ? 1 : 0);
    if (!e.__wide) { if (end === i) body.splice(i + 1, 0, spacer(120)); continue; }
    if (end === i) while (body[end + 1] && body[end + 1].__figImg) end += 2; // image + caption
    body.splice(end + 1, 0, spacer(60));
  }
  for (let i = body.length - 1; i >= 0; i--)   // full-width figure: image + caption, then a spacer
    if (body[i].__wideFig && !body[i].__figImg) body.splice(i + 1, 0, spacer(60));
  const span = new Set();
  body.forEach((e, i) => { if (e.__wideFig) span.add(i); });
  body.forEach((e, i) => { if (!e.__wide) return;
    for (let j = i - 1; j >= 0 && body[j].__cap; j--) span.add(j);
    let k = i; span.add(k);
    if (body[k + 1] && body[k + 1].__note) span.add(++k);
    else while (body[k + 1] && body[k + 1].__figImg) { span.add(++k); span.add(++k); }
  });
  const PAGE = { size: { width: 12240, height: 15840 }, margin: { top: 1080, right: 900, bottom: 1440, left: 900 } };
  const segs = [{ cols: 1, children: [...TITLE] }];
  body.forEach((e, i) => { const cols = span.has(i) ? 1 : 2;
    if (segs[segs.length - 1].cols !== cols) segs.push({ cols, children: [] });
    segs[segs.length - 1].children.push(e); });
  const footer = { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
    children: [new TextRun({ children: [PageNumber.CURRENT], size: 16 })] })] }) };
  return segs.map((sg, k) => ({ properties: { ...(k ? { type: SectionType.CONTINUOUS } : {}), page: PAGE,
    column: { count: sg.cols, space: 360, equalWidth: true } }, footers: footer, children: sg.children }));
}

const doc = new Document({
  ...(IEEE && SUBNOTE ? { footnotes: { 1: { children: [new Paragraph({ children: [new TextRun({ text: SUBNOTE, size: 16 })] })] } } } : {}),
  creator: "Bilal Abdul Ghafoor", title: "The Cost of Remembering: When Does Full History Become the Cheapest Memory Strategy for LLM Agents?",
  styles: {
    default: { document: { run: { font: FONT, size: IEEE ? 20 : 24 } } },
    paragraphStyles: IEEE ? [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 20, smallCaps: true }, paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 20, italics: true }, paragraph: { spacing: { before: 120, after: 60 }, keepNext: true, outlineLevel: 1 } },
    ] : [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 30, bold: true, color: "1F3864" }, paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: "1F3864" }, paragraph: { spacing: { before: 240, after: 100 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: numberingConfig },
  sections: IEEE ? ieeeSections() : [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } },
      ...(NEUCOM ? { lineNumbers: { countBy: 1, restart: LineNumberRestartFormat.CONTINUOUS } } : {}) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], size: 20 })] })] }) },
    children: body,
  }],
});
if (process.env.FIG_DUMP) fs.writeFileSync(process.env.FIG_DUMP, JSON.stringify(FIGFILES));
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(outFile, b); console.log("wrote", outFile, "tables", tabN, "figures", figN, "equations", eqn); });
