/**
 * expdiff browser & Node.js engine — line-for-line deterministic port of src/expdiff/core.py
 * plus Markdown / LaTeX / SVG / JSON renderers. Zero external dependencies.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.expdiff = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const LEX_RAW = {
    higher: ["oa", "aa", "kappa", "psnr", "ssim", "uiqi", "qnr", "cc", "miou", "iou", "f1", "auc", "acc", "accuracy", "oacc", "aacc", "macc", "precision", "recall", "map", "ap", "ap50", "ap75", "dice", "top1", "top5", "bleu", "rouge", "meteor", "cider", "r2", "ndcg", "mrr", "em", "pearson", "spearman", "fps", "throughput", "score"],
    lower: ["rmse", "mae", "mse", "sad", "sam", "ergas", "fid", "kid", "lpips", "loss", "nll", "params", "flops", "macs", "gflops", "latency", "time", "runtime", "memory", "mem", "vram", "eer", "wer", "cer", "ppl", "perplexity", "hd95", "assd", "error", "err", "ece", "mape", "epe", "absrel"],
    overhead: ["params", "flops", "macs", "gflops", "latency", "time", "runtime", "memory", "mem", "vram", "fps", "throughput"],
    runtime: ["latency", "time", "runtime", "memory", "mem", "vram", "fps", "throughput"],
    hardware: ["gpu", "hardware", "device", "platform", "protocol", "precision_mode", "batch_size", "bs"],
    seed: ["seed", "seeds", "random_seed", "run", "trial", "rep"],
    key_hint: ["dataset", "data", "split", "subset", "task", "domain", "scene", "method", "model", "backbone", "encoder", "variant", "setting", "config", "ablation", "name", "exp", "experiment"],
    aggregate: ["overall", "avg", "average", "mean", "all", "total", "global"],
    ignore: ["note", "notes", "comment", "comments", "remark", "remarks", "url", "link", "citation", "commit"]
  };
  const LEX = Object.fromEntries(Object.entries(LEX_RAW).map(([k, v]) => [k, new Set(v)]));
  const VERDICTS = ["IMPROVED", "REGRESSED", "NOISE", "CHANGED", "UNCHANGED", "ANOMALY"];
  const OK = new Set(["IMPROVED", "NOISE", "UNCHANGED"]);
  const FAILING_AUDITS = new Set(["DUPLICATE_KEY", "HIDDEN_REGRESSION", "SCALE_MISMATCH"]);
  const KEY_PRIORITY = ["dataset", "data", "task", "domain", "scene", "split", "subset", "method", "model", "backbone", "encoder", "variant", "setting", "config", "ablation", "name", "exp", "experiment"];
  const MISSING = new Set(["", "-", "--", "---", "\u2014", "\u2013", "n/a", "na", "nan", "none", "null", "?", "\\", "/", "oom", "timeout", "fail", "failed", "\u2717", "\u00d7"]);
  const PALETTE = { IMPROVED: "#009E73", REGRESSED: "#D55E00", NOISE: "#8C8C8C", CHANGED: "#0072B2", UNCHANGED: "#BDBDBD", ANOMALY: "#CC79A7" };

  const _WS_TRIM = /^[ \t\n\r\f\v\u00a0\u2009\u202f]+|[ \t\n\r\f\v\u00a0\u2009\u202f]+$/g;
  const _NUM = "[-+]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][-+]?\\d+)?";
  const _U = "(?:%|ms|s|m|g|k|b|gb|mb|kb|x)?";
  const _CELL = new RegExp(`^(${_NUM})\\s*${_U}\\s*(?:(?:\u00b1|\\+-|\\+/-)\\s*(${_NUM})\\s*${_U}|\\(\\s*\u00b1?\\s*(${_NUM})\\s*${_U}\\s*\\))?$`, "i");
  const _ASCII_FLOAT = /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$/;
  const _HTML = /<\/?(?:b|strong|u|i|em|sub|sup)>/gi;
  const _SUBPM = /_\{\s*(?:\\pm|\u00b1)\s*([^{}]*)\}/g;
  const _CMD = /\\(?:textbf|mathbf|boldsymbol|bm|underline|uline|textit|emph|mathrm|text|textrm|textsf|mathit|textcolor\{[^{}]*\}|cellcolor\{[^{}]*\}|colorbox\{[^{}]*\})\s*\{([^{}]*)\}/g;
  const _SUP = /\^\{[^{}]*\}|\^\\?[A-Za-z*]+/g;
  const _MARK = /(?:\\dagger|\\ddagger|\\star|\\ast|\u2020|\u2021|\u00a7|\*)+$/;
  const _THOUS = /(?<=\d),(?=\d{3}(?:\D|$))/g;
  const _EMPTY_PAREN = /\(\s*\)/g;
  const _BRACK = /\(.*?\)|\[.*?\]/g;
  const _NONALNUM = /[^0-9a-z]+/;
  const _MD_SEP = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
  const _TABULAR = /\\begin\{tabular\*?\}(?:\{[^{}]*\})?\s*\{(?:[^{}]|\{[^{}]*\})*\}(.*?)\\end\{tabular\*?\}/s;
  const _RULE = /\\(?:toprule|midrule|bottomrule|hline|specialrule\{[^{}]*\}\{[^{}]*\}\{[^{}]*\})(?:\[[^\]]*\])?|\\(?:cmidrule|cline)(?:\([^)]*\))?\{[^{}]*\}/g;
  const _MULTICOL = /\\multicolumn\{(\d+)\}\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}/;
  const _MULTIROW = /\\multirow\{[^{}]*\}\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}/g;
  const _TEX_CMT = /(?<!\\)%[^\n]*/g;
  const _TEX_ROW = /\\\\(?:\[[^\]]*\])?/;
  const _TEX_AMP = /(?<!\\)&/;

  const stripWS = (s) => s.replace(_WS_TRIM, "");
  const squash = (s) => s.trim().replace(/\s+/g, " ");
  const canon = (s) => squash(s).toLowerCase();
  const cmpStr = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const cmpArr = (a, b) => {
    const n = Math.min(a.length, b.length);
    for (let i = 0; i < n; i++) {
      const c = cmpStr(a[i], b[i]);
      if (c !== 0) return c;
    }
    return a.length - b.length;
  };
  const keyStr = (k) => JSON.stringify(k);

  function stripCmds(s) {
    s = stripWS(s);
    if (s.includes("<")) s = s.replace(_HTML, "");
    if (s.includes("\\")) {
      for (let i = 0; i < 3; i++) {
        const next = s.replace(_CMD, "$1");
        if (next === s) break;
        s = next;
      }
    }
    return s;
  }

  function cleanCell(raw) {
    let s = squash(raw);
    if (s.includes("<")) s = s.replace(_HTML, "");
    if (s.includes("_")) s = s.replace(_SUBPM, " \u00b1 $1");
    if (s.includes("\\")) s = stripCmds(s).replaceAll("\\pm", "\u00b1").replaceAll("\\%", "%").replaceAll("\\,", " ");
    s = s.replaceAll("~", " ").replaceAll("$", "").replaceAll("{", "").replaceAll("}", "").replaceAll("**", "").replaceAll("__", "");
    if (s.includes("^")) s = s.replace(_SUP, "");
    return s.trim().replace(_MARK, "").replace(_THOUS, "").trim();
  }

  function decCount(s) {
    const i = s.indexOf(".");
    if (i < 0) return 0;
    let e = s.indexOf("e", i);
    if (e < 0) e = s.indexOf("E", i);
    return (e < 0 ? s.length : e) - i - 1;
  }

  function parseValue(raw) {
    if (Array.isArray(raw)) return raw;
    const s = stripWS(String(raw));
    if (!s) return null;
    const sep = s.includes("\u00b1") ? "\u00b1" : s.includes("+-") ? "+-" : "";
    if (sep) {
      const idx = s.indexOf(sep);
      const a = stripWS(s.slice(0, idx));
      const b = stripWS(s.slice(idx + sep.length));
      if (_ASCII_FLOAT.test(a) && _ASCII_FLOAT.test(b)) {
        const x = Number(a), y = Number(b);
        if (Number.isFinite(x) && Number.isFinite(y)) return [x, Math.abs(y), decCount(a)];
      }
    } else if (_ASCII_FLOAT.test(s)) {
      const x = Number(s);
      if (Number.isFinite(x)) return [x, null, decCount(s)];
    }
    const m = _CELL.exec(cleanCell(s));
    if (!m) return null;
    const x = Number(m[1]);
    const sd = m[2] !== undefined ? m[2] : m[3];
    const y = sd === undefined ? null : Math.abs(Number(sd));
    if (!Number.isFinite(x) || (y !== null && !Number.isFinite(y))) return null;
    return [x, y, decCount(m[1])];
  }

  function isMissing(raw) {
    if (Array.isArray(raw)) return false;
    const s = stripWS(String(raw));
    return !s || MISSING.has(s.toLowerCase()) || MISSING.has(cleanCell(s).toLowerCase());
  }

  function cleanHeader(name) {
    if (!name.includes("\\") && !name.includes("<") && !name.includes("**") && !name.includes("__")) return stripWS(name);
    return stripWS(stripCmds(name).replaceAll("**", "").replaceAll("__", "").replaceAll("\\%", "%").replaceAll("\\_", "_"));
  }

  function splitHeader(name) {
    let s = cleanHeader(name), mark = 0;
    for (const [toks, sign] of [[["\u2191", "\\uparrow", "(+)", "\u25b2"], 1], [["\u2193", "\\downarrow", "(-)", "\u25bc"], -1]]) {
      for (const tok of toks) {
        if (s.includes(tok)) {
          mark = mark === 0 || mark === sign ? sign : 0;
          s = s.replaceAll(tok, "");
        }
      }
    }
    s = s.replaceAll("$", "").replaceAll("{", "").replaceAll("}", "");
    return [squash(s.replace(_EMPTY_PAREN, "")), mark];
  }

  const tokens = (name) => canon(name).replace(_BRACK, " ").split(_NONALNUM).filter(Boolean);
  const lexMatch = (name, group) => {
    const words = LEX[group], toks = tokens(name);
    return words.has(canon(name)) || words.has(toks.join("")) || toks.some((t) => words.has(t));
  };

  function makeTable(header, rows, source) {
    const names = [], marks = {}, seen = Object.create(null);
    for (const h of header) {
      let [disp, mark] = splitHeader(String(h));
      const base = disp || `col${names.length + 1}`;
      const cb = canon(base);
      disp = base;
      let c = cb;
      while (c in seen) {
        seen[cb] += 1;
        disp = `${base}.${seen[cb]}`;
        c = canon(disp);
      }
      if (!(c in seen)) seen[c] = 0;
      names.push(disp);
      if (mark) marks[c] = mark;
    }
    const w = names.length, body = [];
    for (const r of rows) {
      if (!r || !r.length) continue;
      const srow = r.map((x) => (Array.isArray(x) ? x : String(x)));
      if (srow.some((x) => Array.isArray(x) || stripWS(x))) {
        while (srow.length < w) srow.push("");
        body.push(srow.slice(0, w));
      }
    }
    return { header: names, rows: body, marks, source, names: names.map(canon) };
  }

  function parseDelimited(text, delim) {
    const rows = [];
    let row = [], field = "", inQ = false, i = 0;
    const n = text.length;
    while (i < n) {
      const ch = text[i];
      if (inQ) {
        if (ch === '"') {
          if (i + 1 < n && text[i + 1] === '"') { field += '"'; i += 2; continue; }
          inQ = false; i++; continue;
        }
        field += ch; i++; continue;
      }
      if (ch === '"' && field === "") { inQ = true; i++; continue; }
      if (ch === delim) { row.push(field); field = ""; i++; continue; }
      if (ch === "\r" || ch === "\n") {
        row.push(field); field = "";
        if (row.some((c) => stripWS(c))) rows.push(row);
        row = [];
        if (ch === "\r" && i + 1 < n && text[i + 1] === "\n") i += 2; else i++;
        continue;
      }
      field += ch; i++;
    }
    if (field !== "" || row.length > 0) {
      row.push(field);
      if (row.some((c) => stripWS(c))) rows.push(row);
    }
    return rows;
  }

  function readJsonl(text, source) {
    const header = [], seen = new Set(), recs = [];
    const lines = text.split("\n");
    for (let i = 0; i < lines.length; i++) {
      if (!stripWS(lines[i])) continue;
      let obj;
      try { obj = JSON.parse(lines[i]); } catch (e) { throw new Error(`${source}:${i + 1}: invalid JSON (${e.message})`); }
      if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw new Error(`${source}:${i + 1}: expected an object per line`);
      for (const k of Object.keys(obj)) { if (!seen.has(k)) { seen.add(k); header.push(k); } }
      recs.push(obj);
    }
    if (!recs.length) throw new Error(`${source}: empty table`);
    const rows = recs.map((r) => header.map((k) => {
      const v = r[k];
      if (v === undefined || v === null) return "";
      if (typeof v === "boolean") return v ? "true" : "false";
      return String(v);
    }));
    return makeTable(header, rows, source);
  }

  function mdCells(line) {
    let s = stripWS(line);
    if (s.startsWith("|")) s = s.slice(1);
    if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);
    return s.replaceAll("\\|", "\x00").split("|").map((c) => stripWS(c.replaceAll("\x00", "|")));
  }

  function readMarkdown(text, source) {
    const lines = text.split("\n").filter((ln) => stripWS(ln).startsWith("|"));
    if (lines.length < 2) throw new Error(`${source}: no pipe table found`);
    return makeTable(mdCells(lines[0]), lines.slice(1).filter((ln) => !_MD_SEP.test(ln)).map(mdCells), source);
  }

  function readLatex(text, source) {
    text = text.replace(_TEX_CMT, "");
    const m = _TABULAR.exec(text);
    const body = (m ? m[1] : text).replace(_RULE, "").replace(_MULTIROW, "$1");
    const rows = [];
    for (const rr of body.split(_TEX_ROW)) {
      if (!stripWS(rr)) continue;
      const row = [];
      for (const part of rr.split(_TEX_AMP)) {
        const mc = _MULTICOL.exec(part);
        if (mc) { for (let k = 0; k < Number(mc[1]); k++) row.push(stripWS(mc[2])); }
        else row.push(stripWS(part.replaceAll("\\&", "&")));
      }
      rows.push(row);
    }
    if (!rows.length) throw new Error(`${source}: no tabular rows found`);
    return makeTable(rows[0], rows.slice(1), source);
  }

  function sniff(text) {
    if (text.includes("\\begin{tabular") || (text.includes("&") && text.includes("\\\\"))) return "latex";
    const first = stripWS(text.split("\n").find((ln) => stripWS(ln)) || "");
    if (first.startsWith("|")) return "markdown";
    if (first.startsWith("{")) return "jsonl";
    if (first.includes("\t")) return "tsv";
    return "csv";
  }

  function readText(text, fmt = "auto", source = "") {
    if (text.startsWith("\ufeff")) text = text.slice(1);
    const actualFmt = fmt === "auto" ? sniff(text) : fmt;
    const src = source || actualFmt;
    if (actualFmt === "csv" || actualFmt === "tsv") {
      const data = parseDelimited(text, actualFmt === "csv" ? "," : "\t");
      if (!data.length) throw new Error(`${src}: empty table`);
      return makeTable(data[0], data.slice(1), src);
    }
    if (actualFmt === "jsonl") return readJsonl(text, src);
    if (actualFmt === "markdown") return readMarkdown(text, src);
    if (actualFmt === "latex") return readLatex(text, src);
    throw new Error(`unknown format: ${actualFmt}`);
  }

  function parseCol(t, j) {
    const out = [];
    let seen = false;
    for (const r of t.rows) {
      const p = Array.isArray(r[j]) ? r[j] : parseValue(r[j]);
      if (p !== null) seen = true;
      else if (!isMissing(r[j])) return null;
      out.push(p);
    }
    return seen ? out : null;
  }

  function dropIgnored(t) {
    const keep = [];
    for (let j = 0; j < t.names.length; j++) if (!LEX.ignore.has(t.names[j])) keep.push(j);
    if (keep.length === t.header.length) return t;
    const header = keep.map((j) => t.header[j]);
    return { header, rows: t.rows.map((r) => keep.map((j) => r[j])), marks: t.marks, source: t.source, names: header.map(canon) };
  }

  function aggregateSeeds(t) {
    const names = t.names;
    const seed = new Set();
    for (let j = 0; j < names.length; j++) if (LEX.seed.has(names[j])) seed.add(j);
    if (!seed.size) return t;
    const parsed = new Map();
    const mets = [];
    for (let j = 0; j < names.length; j++) {
      if (!seed.has(j) && !LEX.key_hint.has(names[j]) && !LEX.hardware.has(names[j])) {
        const col = parseCol(t, j);
        if (col !== null) { parsed.set(j, col); mets.push(j); }
      }
    }
    const metSet = new Set(mets);
    const grp = [];
    for (let j = 0; j < names.length; j++) if (!seed.has(j) && !metSet.has(j)) grp.push(j);
    const groups = new Map();
    for (let i = 0; i < t.rows.length; i++) {
      const g = grp.map((j) => stripWS(String(t.rows[i][j])));
      const gk = keyStr(g);
      if (!groups.has(gk)) groups.set(gk, { g, idxs: [] });
      groups.get(gk).idxs.push(i);
    }
    const rows = [];
    for (const { g, idxs } of groups.values()) {
      const row = g.slice();
      for (const j of mets) {
        const col = parsed.get(j);
        const vals = [];
        for (const i of idxs) if (col[i] !== null) vals.push(col[i]);
        if (!vals.length) { row.push(""); continue; }
        const xs = vals.map((v) => v[0]).sort((a, b) => a - b);
        let total = 0.0;
        for (const x of xs) total += x;
        const mean = total / xs.length;
        let ss = 0.0;
        for (const x of xs) ss += (x - mean) * (x - mean);
        const std = xs.length > 1 ? Math.sqrt(ss / (xs.length - 1)) : null;
        let maxDec = 0;
        for (const v of vals) if (v[2] > maxDec) maxDec = v[2];
        row.push([mean, std, maxDec]);
      }
      rows.push(row);
    }
    const header = grp.concat(mets).map((j) => t.header[j]);
    return { header, rows, marks: t.marks, source: t.source, names: header.map(canon) };
  }

  function indexRows(t, kj) {
    const idx = new Map(), dups = new Map(), prev = new Map(), keys = [];
    for (let i = 0; i < t.rows.length; i++) {
      const r = t.rows[i], parts = [];
      for (const j of kj) {
        let cell = typeof r[j] === "string" ? r[j] : String(r[j][0]);
        if (stripWS(cell) || !prev.has(j)) prev.set(j, cell);
        else cell = prev.get(j);
        parts.push(squash(cleanHeader(cell)));
      }
      const ks = keyStr(parts);
      keys.push(parts);
      if (idx.has(ks)) dups.set(ks, parts);
      idx.set(ks, i);
    }
    for (const ks of dups.keys()) idx.delete(ks);
    return { idx, dups: Array.from(dups.values()), order: keys.filter((k) => !dups.has(keyStr(k))), keys };
  }

  function polarityOf(name, marks, opts) {
    const c = canon(name), bare = canon(name.replace(_BRACK, " "));
    if (opts.higher.has(c) || opts.higher.has(bare)) return 1;
    if (opts.lower.has(c) || opts.lower.has(bare)) return -1;
    if (c in marks) return marks[c];
    const toks = tokens(name);
    for (const cand of [[c, toks.join("")], toks]) {
      const hi = cand.some((t) => LEX.higher.has(t));
      const lo = cand.some((t) => LEX.lower.has(t));
      if (hi || lo) return hi && lo ? 0 : hi ? 1 : -1;
    }
    return 0;
  }

  function judge(x, y, pol, opts) {
    const d = y[0] - x[0];
    if (d === 0) return "UNCHANGED";
    if (Math.abs(d) <= opts.minDelta) return "NOISE";
    if (x[1] !== null || y[1] !== null) {
      const sa = x[1] || 0.0, sb = y[1] || 0.0;
      if (Math.abs(d) <= opts.noiseK * Math.sqrt((sa * sa + sb * sb) / 2.0)) return "NOISE";
    }
    return pol === 0 ? "CHANGED" : pol * d > 0 ? "IMPROVED" : "REGRESSED";
  }

  function scaleConflict(x, y) {
    const ax = Math.abs(x), ay = Math.abs(y);
    const lo = ax <= ay ? ax : ay, hi = ax <= ay ? ay : ax;
    return lo > 0.0 && lo <= 1.0 && hi > 1.0 && hi <= 100.0 && hi / lo >= 50.0 && hi / lo <= 200.0;
  }

  function subgroupAudit(cells, key, metrics, paired) {
    const keep = new Set(metrics.filter((m) => !lexMatch(m, "overhead")));
    const aggCols = new Set([...keep].filter((m) => tokens(m).some((t) => LEX.aggregate.has(t))));
    const aggPos = [];
    for (let pos = 0; pos < key.length; pos++) {
      if (paired.some((k) => LEX.aggregate.has(canon(k[pos])))) aggPos.push(pos);
    }
    if (!aggCols.size && !aggPos.length) return [];
    const out = [], byRow = new Map();
    for (const c of cells) {
      if (!keep.has(c.metric)) continue;
      const ks = keyStr(c.key);
      if (!byRow.has(ks)) byRow.set(ks, { k: c.key, cs: [] });
      byRow.get(ks).cs.push(c);
    }
    if (aggCols.size) {
      for (const { k, cs } of byRow.values()) {
        const agg = cs.filter((c) => aggCols.has(c.metric));
        const sub = cs.filter((c) => !aggCols.has(c.metric) && c.verdict === "REGRESSED").map((c) => c.metric).sort(cmpStr);
        if (agg.length && sub.length && agg.every((c) => OK.has(c.verdict))) {
          const names = agg.map((c) => c.metric).sort(cmpStr);
          out.push({ code: "HIDDEN_REGRESSION", key: k.slice(), aggregate: names, regressed: sub,
                     detail: `${k.join("/")}: aggregate ${names.join(", ")} holds while ${sub.join(", ")} regress` });
        }
      }
    }
    for (const pos of aggPos) {
      const groups = new Map();
      for (const { k, cs } of byRow.values()) {
        const rest = keyStr(k.slice(0, pos).concat(k.slice(pos + 1)));
        if (!groups.has(rest)) groups.set(rest, new Map());
        groups.get(rest).set(k[pos], cs);
      }
      for (const members of groups.values()) {
        const aggLabs = [...members.keys()].filter((x) => LEX.aggregate.has(canon(x))).sort(cmpStr);
        for (const lab of aggLabs) {
          const agg = new Map(members.get(lab).map((c) => [c.metric, c]));
          for (const [other, cs] of members.entries()) {
            if (other === lab || LEX.aggregate.has(canon(other))) continue;
            for (const c of cs) {
              const g = agg.get(c.metric);
              if (c.verdict === "REGRESSED" && g && OK.has(g.verdict)) {
                out.push({ code: "HIDDEN_REGRESSION", key: c.key.slice(), aggregate: [g.metric], regressed: [c.metric],
                           detail: `${g.key.join("/")} ${g.metric} ${g.verdict.toLowerCase()} while ${c.key.join("/")} regresses` });
              }
            }
          }
        }
      }
    }
    return out;
  }

  function pyJsonSort(val) {
    if (val === null || typeof val !== "object") return JSON.stringify(val);
    if (Array.isArray(val)) return "[" + val.map(pyJsonSort).join(", ") + "]";
    return "{" + Object.keys(val).sort(cmpStr).map((k) => `${JSON.stringify(k)}: ${pyJsonSort(val[k])}`).join(", ") + "}";
  }

  function diffTables(tableA, tableB, rawOpts = {}) {
    const opts = {
      key: rawOpts.key && rawOpts.key.length ? rawOpts.key : null,
      higher: new Set((rawOpts.higher || []).map(canon)),
      lower: new Set((rawOpts.lower || []).map(canon)),
      noiseK: rawOpts.noise_k !== undefined ? rawOpts.noise_k : (rawOpts.noiseK !== undefined ? rawOpts.noiseK : 2.0),
      minDelta: rawOpts.min_delta !== undefined ? rawOpts.min_delta : (rawOpts.minDelta !== undefined ? rawOpts.minDelta : 0.0),
    };
    const a = aggregateSeeds(dropIgnored(tableA));
    const b = aggregateSeeds(dropIgnored(tableB));
    const na = a.names, nb = b.names;
    const iaCol = Object.fromEntries(na.map((c, j) => [c, j]));
    const ibCol = Object.fromEntries(nb.map((c, j) => [c, j]));
    const common = na.filter((c) => c in ibCol);
    const paCache = new Map(), pbCache = new Map();
    const colA = (c) => { const j = iaCol[c]; if (!paCache.has(j)) paCache.set(j, parseCol(a, j)); return paCache.get(j); };
    const colB = (c) => { const j = ibCol[c]; if (!pbCache.has(j)) pbCache.set(j, parseCol(b, j)); return pbCache.get(j); };
    const rank = (c) => { const i = KEY_PRIORITY.indexOf(c); return i >= 0 ? i : 99; };
    const cmpRank = (x, y) => (rank(x) - rank(y)) || cmpStr(x, y);

    let key;
    if (opts.key) {
      key = opts.key.map(canon);
      for (const [t, cmap] of [[a, iaCol], [b, ibCol]]) {
        const miss = key.filter((k) => !(k in cmap));
        if (miss.length) throw new Error(`key column(s) ${JSON.stringify(miss)} not found in ${t.source || "table"}`);
      }
    } else {
      const keys = common.filter((c) => LEX.key_hint.has(c) || !(
        LEX.hardware.has(c) || lexMatch(c, "overhead") || lexMatch(c, "higher") || lexMatch(c, "lower") ||
        (colA(c) !== null && colB(c) !== null)));
      key = (keys.length ? keys : common.length ? [common.slice().sort(cmpRank)[0]] : []).slice().sort(cmpRank);
    }
    const keySet = new Set(key);
    const labels = common.filter((c) => LEX.hardware.has(c));
    const labelSet = new Set(labels);
    const metrics = common.filter((c) => !keySet.has(c) && !labelSet.has(c) && (colA(c) !== null || colB(c) !== null));
    const marks = {};
    for (const c of new Set([...Object.keys(a.marks), ...Object.keys(b.marks)])) {
      const ma = a.marks[c] || 0, mb = b.marks[c] || 0;
      marks[c] = mb === 0 || mb === ma ? ma : ma === 0 ? mb : 0;
    }
    const A = indexRows(a, key.map((k) => iaCol[k]));
    const B = indexRows(b, key.map((k) => ibCol[k]));
    const paired = A.order.filter((k) => B.idx.has(keyStr(k)));
    const runtime = new Set(metrics.filter((m) => lexMatch(m, "runtime")));
    const hwChanged = new Map();
    const moved = new Set();
    for (const lc of labels) {
      const s = new Set();
      for (const k of paired) {
        const ks = keyStr(k);
        if (stripWS(String(a.rows[A.idx.get(ks)][iaCol[lc]])) !== stripWS(String(b.rows[B.idx.get(ks)][ibCol[lc]]))) {
          s.add(ks); moved.add(ks);
        }
      }
      hwChanged.set(lc, s);
    }
    const cells = [], audits = [];
    for (const m of metrics) {
      const ja = iaCol[m], jb = ibCol[m], va = colA(m), vb = colB(m);
      const pol = polarityOf(m, marks, opts), isRt = runtime.has(m), scaleRows = [];
      for (const k of paired) {
        const ks = keyStr(k), ri = A.idx.get(ks), rj = B.idx.get(ks);
        const x = va !== null ? va[ri] : parseValue(a.rows[ri][ja]);
        const y = vb !== null ? vb[rj] : parseValue(b.rows[rj][jb]);
        if (x === null && y === null) continue;
        if (x === null || y === null) {
          cells.push({ key: k, metric: m, a: x ? x[0] : null, b: y ? y[0] : null, a_std: x ? x[1] : null, b_std: y ? y[1] : null,
                       delta: null, polarity: pol, verdict: "ANOMALY", code: "MISSING_VALUE", hint: null, dec: (x || y)[2] });
        } else if (scaleConflict(x[0], y[0])) {
          const hint = Math.abs(x[0]) <= 1.0 ? y[0] - x[0] * 100.0 : y[0] * 100.0 - x[0];
          const dec = Math.abs(x[0]) <= 1.0 ? y[2] : x[2];
          cells.push({ key: k, metric: m, a: x[0], b: y[0], a_std: x[1], b_std: y[1], delta: null, polarity: pol,
                       verdict: "ANOMALY", code: "SCALE_MISMATCH", hint, dec });
          scaleRows.push(k.slice());
        } else if (isRt && moved.has(ks)) {
          cells.push({ key: k, metric: m, a: x[0], b: y[0], a_std: x[1], b_std: y[1], delta: null, polarity: pol,
                       verdict: "ANOMALY", code: "HARDWARE_CHANGED", hint: null, dec: Math.max(x[2], y[2]) });
        } else {
          cells.push({ key: k, metric: m, a: x[0], b: y[0], a_std: x[1], b_std: y[1], delta: y[0] - x[0], polarity: pol,
                       verdict: judge(x, y, pol, opts), code: null, hint: null, dec: Math.max(x[2], y[2]) });
        }
      }
      if (scaleRows.length) {
        audits.push({ code: "SCALE_MISMATCH", metric: m, rows: scaleRows.sort(cmpArr),
                      detail: `${m}: ${scaleRows.length} cell(s) mix a [0,1] ratio with a [0,100] percentage` });
      }
    }
    for (const [side, t, names, rkeys, cache] of [["A", a, na, A.keys, paCache], ["B", b, nb, B.keys, pbCache]]) {
      for (let j = 0; j < names.length; j++) {
        const c = names[j];
        if (lexMatch(c, "overhead") && !keySet.has(c)) {
          const vc = cache.get(j);
          const miss = [];
          for (let i = 0; i < t.rows.length; i++) {
            if (vc !== undefined && vc !== null ? vc[i] === null : isMissing(t.rows[i][j])) miss.push(rkeys[i].slice());
          }
          if (miss.length && miss.length < rkeys.length) {
            audits.push({ code: "OVERHEAD_MISSING", side, metric: c, rows: miss.sort(cmpArr),
                          detail: `${c}: ${miss.length} row(s) without a value in ${side}` });
          }
        }
        if (LEX.hardware.has(c)) {
          const vals = [...new Set(t.rows.map((r) => stripWS(String(r[j]))).filter(Boolean))].sort(cmpStr);
          if (vals.length > 1) {
            audits.push({ code: "HARDWARE_INCONSISTENT", side, column: c, values: vals,
                          detail: `${c} differs across rows in ${side}: ${vals.join(", ")}` });
          }
        }
      }
    }
    for (const [lc, rows] of hwChanged.entries()) {
      if (rows.size) {
        const rlist = [...rows].map((ks) => JSON.parse(ks)).sort(cmpArr);
        audits.push({ code: "HARDWARE_CHANGED", column: lc, rows: rlist,
                      detail: `${lc} changed between versions for ${rlist.length} row(s)` });
      }
    }
    audits.push(...subgroupAudit(cells, key, metrics, paired));
    for (const [s, ds] of [["A", A.dups], ["B", B.dups]]) {
      for (const k of ds) audits.push({ code: "DUPLICATE_KEY", side: s, key: k.slice(), detail: `duplicate key ${k.join("/")} in ${s}` });
    }
    const rowsAdded = B.order.filter((k) => !A.idx.has(keyStr(k)));
    const rowsRemoved = A.order.filter((k) => !B.idx.has(keyStr(k)));
    const colsAdded = nb.filter((c) => !(c in iaCol));
    const colsRemoved = na.filter((c) => !(c in ibCol));
    const order = paired.concat(rowsAdded);

    const summary = Object.fromEntries(VERDICTS.map((v) => [v, 0]));
    for (const c of cells) summary[c.verdict] += 1;
    const failing = cells.some((c) => c.verdict === "REGRESSED" || c.verdict === "ANOMALY") || audits.some((x) => FAILING_AUDITS.has(x.code));
    const toDict = () => ({
      schema: "expdiff/1",
      key: key.slice(),
      metrics: metrics.slice().sort(cmpStr),
      columns: { added: colsAdded.slice().sort(cmpStr), removed: colsRemoved.slice().sort(cmpStr) },
      rows: {
        added: rowsAdded.map((k) => k.slice()).sort(cmpArr),
        removed: rowsRemoved.map((k) => k.slice()).sort(cmpArr),
        duplicate_a: A.dups.map((k) => k.slice()).sort(cmpArr),
        duplicate_b: B.dups.map((k) => k.slice()).sort(cmpArr),
      },
      cells: cells.slice().sort((x, y) => cmpArr(x.key, y.key) || cmpStr(x.metric, y.metric)).map((c) => ({
        key: c.key.slice(), metric: c.metric, a: c.a, b: c.b, a_std: c.a_std, b_std: c.b_std,
        delta: c.delta, polarity: c.polarity, verdict: c.verdict, code: c.code, hint: c.hint,
      })),
      audits: audits.slice().sort((x, y) => cmpStr(x.code, y.code) || cmpStr(pyJsonSort(x), pyJsonSort(y))),
      summary,
      failing,
    });
    return { key, metrics, cols_added: colsAdded, cols_removed: colsRemoved, rows_added: rowsAdded, rows_removed: rowsRemoved,
             dup_a: A.dups, dup_b: B.dups, cells, audits, order, summary: () => ({ ...summary }), failing: () => failing, toDict };
  }

  // --------------------------------------------------------------------------- renderers (Markdown, LaTeX, SVG)
  const fmtSigned = (v, d) => (v >= 0 ? "+" : "") + v.toFixed(d);
  const fmtVal = (mean, std, dec, pm = " \u00b1 ", dash = "\u2014", scale = false) => {
    if (mean === null) return dash;
    const d = scale && Math.abs(mean) <= 1.0 ? dec + 2 : dec;
    return mean.toFixed(d) + (std !== null ? pm + std.toFixed(d) : "");
  };
  const fmtDelta = (c) => {
    if (c.code === "SCALE_MISMATCH") return c.hint !== null ? `x100? ${fmtSigned(c.hint, c.dec)}` : "x100?";
    if (c.code) return c.code.toLowerCase().replaceAll("_", " ");
    return c.delta === null ? "" : fmtSigned(c.delta, c.dec);
  };
  const polOf = (rep, m) => { const c = rep.cells.find((x) => x.metric === m); return c ? c.polarity : 0; };
  const escHtml = (s) => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
  const escTex = (s) => String(s).replaceAll("\\", "\\textbackslash{}").replaceAll("&", "\\&").replaceAll("%", "\\%").replaceAll("_", "\\_").replaceAll("#", "\\#").replaceAll("$", "\\$");
  const mixHex = (hex, t) => {
    t = Math.max(0, Math.min(1, t));
    const parts = [1, 3, 5].map((i) => Math.round(255 + (parseInt(hex.slice(i, i + 2), 16) - 255) * t).toString(16).padStart(2, "0").toUpperCase());
    return "#" + parts.join("");
  };

  function renderMarkdown(rep) {
    const s = rep.summary();
    const lines = ["## expdiff summary", "", "| verdict | cells |", "|---|---:|", ...VERDICTS.map((v) => `| ${v} | ${s[v]} |`),
      "", `Key: \`${rep.key.join(", ") || "row position"}\` · rows added ${rep.rows_added.length} · removed ${rep.rows_removed.length}`, ""];
    const changed = rep.cells.filter((c) => c.verdict !== "UNCHANGED").sort((x, y) =>
      (VERDICTS.indexOf(x.verdict) - VERDICTS.indexOf(y.verdict)) || cmpArr(x.key, y.key) || cmpStr(x.metric, y.metric));
    if (changed.length) {
      lines.push("| key | metric | A | B | Δ | verdict |", "|---|---|---:|---:|---:|---|");
      for (const c of changed) {
        const sc = c.code === "SCALE_MISMATCH";
        lines.push(`| ${c.key.join(" / ")} | ${c.metric} | ${fmtVal(c.a, c.a_std, c.dec, " ± ", "—", sc)} | ${fmtVal(c.b, c.b_std, c.dec, " ± ", "—", sc)} | ${fmtDelta(c)} | ${c.verdict} |`);
      }
    }
    if (rep.audits.length) lines.push("", "### Audits", "", ...rep.audits.map((a) => `- **${a.code}** — ${a.detail}`));
    return lines.join("\n") + "\n";
  }

  function renderLatex(rep) {
    const by = new Map(rep.cells.map((c) => [keyStr(c.key) + "::" + c.metric, c]));
    const marks = new Map();
    for (const m of rep.metrics) {
      const pol = polOf(rep, m);
      if (!pol) continue;
      const groups = new Map();
      for (const k of rep.order) {
        const c = by.get(keyStr(k) + "::" + m);
        if (!c || c.b === null || c.code === "SCALE_MISMATCH") continue;
        const gk = k.length > 1 ? k[0] : "";
        if (!groups.has(gk)) groups.set(gk, []);
        groups.get(gk).push([c.b, k]);
      }
      for (const vals of groups.values()) {
        const d = [...new Set(vals.map((v) => v[0]))].sort((a, b) => (pol > 0 ? b - a : a - b));
        for (const [v, k] of vals) {
          marks.set(keyStr(k) + "::" + m, v === d[0] ? "best" : d.length > 1 && v === d[1] ? "second" : "");
        }
      }
    }
    const head = (rep.key.length ? rep.key.map(escTex) : ["\\#"]).concat(rep.metrics.map((m) => escTex(m) + ({ 1: " $\\uparrow$", "-1": " $\\downarrow$" }[polOf(rep, m)] || "")));
    const tcol = { IMPROVED: "xdup", REGRESSED: "xddown", NOISE: "xdnoise" };
    const out = ["% expdiff booktabs table -- requires \\usepackage{booktabs,xcolor}",
      "\\definecolor{xdup}{HTML}{009E73}\\definecolor{xddown}{HTML}{D55E00}\\definecolor{xdnoise}{HTML}{8C8C8C}",
      `\\begin{tabular}{${"l".repeat(Math.max(1, rep.key.length)) + "c".repeat(rep.metrics.length)}}`, "\\toprule", head.join(" & ") + " \\\\", "\\midrule"];
    for (const k of rep.order) {
      const row = k.length ? k.map(escTex) : ["-"];
      for (const m of rep.metrics) {
        const c = by.get(keyStr(k) + "::" + m);
        if (!c || c.b === null) { row.push("--"); continue; }
        const v = c.b.toFixed(c.dec) + (c.b_std !== null ? `_{\\pm ${c.b_std.toFixed(c.dec)}}` : "");
        const mk = marks.get(keyStr(k) + "::" + m) || "";
        let body = mk === "best" ? `$\\mathbf{${v}}$` : mk === "second" ? `\\underline{$${v}$}` : `$${v}$`;
        if (c.verdict in tcol && c.delta !== null) body += `\\textsuperscript{\\textcolor{${tcol[c.verdict]}}{${fmtSigned(c.delta, c.dec)}}}`;
        else if (c.verdict === "ANOMALY") body += "\\textsuperscript{\\textcolor{xddown}{!}}";
        row.push(body);
      }
      out.push(row.join(" & ") + " \\\\");
    }
    return out.concat(["\\bottomrule", "\\end{tabular}"]).join("\n") + "\n";
  }

  function renderSvg(rep, title = "expdiff metric diff") {
    const by = new Map(rep.cells.map((c) => [keyStr(c.key) + "::" + c.metric, c]));
    const rows = rep.order, metrics = rep.metrics;
    const scale = Object.fromEntries(metrics.map((m) => {
      const ds = rep.cells.filter((c) => c.metric === m && c.delta !== null && c.verdict !== "NOISE").map((c) => Math.abs(c.delta));
      return [m, ds.length ? Math.max(...ds) : 1.0];
    }));
    const cw = 96, ch = 28, top = 64;
    const lw = Math.max(120, ...rows.map((k) => 7 * k.join(" / ").length + 20));
    const w = lw + cw * metrics.length + 24, h = top + ch * rows.length + 64;
    const o = [`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" font-family="system-ui, -apple-system, Helvetica, Arial, sans-serif">`,
      '<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#F2F2F2"/><line x1="0" y1="0" x2="0" y2="5" stroke="#C8C8C8" stroke-width="1.6"/></pattern></defs>',
      `<rect width="${w}" height="${h}" fill="#FFFFFF"/><text x="12" y="22" font-size="13" font-weight="bold" fill="#222">${escHtml(title)}</text>`];
    metrics.forEach((m, j) => {
      const lab = m + ({ 1: " \u2191", "-1": " \u2193" }[polOf(rep, m)] || "");
      o.push(`<text x="${lw + j * cw + cw / 2}" y="${top - 10}" font-size="11" text-anchor="middle" fill="#222">${escHtml(lab)}</text>`);
    });
    rows.forEach((k, i) => {
      const y = top + i * ch;
      o.push(`<text x="${lw - 8}" y="${y + ch / 2 + 4}" font-size="11" text-anchor="end" fill="#333">${escHtml(k.join(" / "))}</text>`);
      metrics.forEach((m, j) => {
        const x = lw + j * cw, c = by.get(keyStr(k) + "::" + m);
        let fill = "#FFFFFF", txt = "", stroke = "#FFFFFF";
        if (c) {
          if (c.verdict === "IMPROVED" || c.verdict === "REGRESSED") fill = mixHex(PALETTE[c.verdict], 0.25 + 0.75 * Math.min(1, Math.abs(c.delta) / (scale[m] || 1)));
          else if (c.verdict === "NOISE") fill = "url(#hatch)";
          else if (c.verdict === "CHANGED") fill = mixHex(PALETTE.CHANGED, 0.18);
          else if (c.verdict === "UNCHANGED") fill = "#F7F7F7";
          else stroke = PALETTE.ANOMALY;
          txt = c.verdict === "ANOMALY" ? "! " + (c.code || "").split("_")[0].toLowerCase() : fmtDelta(c);
        }
        const sumRgb = fill.startsWith("#") ? [1, 3, 5].reduce((a, q) => a + parseInt(fill.slice(q, q + 2), 16), 0) : 765;
        const col = c && (c.verdict === "IMPROVED" || c.verdict === "REGRESSED") && sumRgb < 420 ? "#FFFFFF" : c && c.verdict === "ANOMALY" ? "#7A2E62" : "#222";
        o.push(`<rect x="${x + 1}" y="${y + 1}" width="${cw - 2}" height="${ch - 2}" rx="3" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>` +
          (txt ? `<text x="${x + cw / 2}" y="${y + ch / 2 + 4}" font-size="10.5" text-anchor="middle" fill="${col}">${escHtml(txt)}</text>` : ""));
      });
    });
    let lx = 12; const ly = top + ch * rows.length + 28;
    for (const v of ["IMPROVED", "REGRESSED", "NOISE", "CHANGED", "ANOMALY"]) {
      const fill = v === "NOISE" ? "url(#hatch)" : v === "ANOMALY" ? "#FFFFFF" : PALETTE[v];
      o.push(`<rect x="${lx}" y="${ly - 10}" width="14" height="12" rx="2" fill="${fill}" stroke="${v === "ANOMALY" ? PALETTE.ANOMALY : "none"}"/><text x="${lx + 19}" y="${ly}" font-size="10.5" fill="#333">${v.toLowerCase()}</text>`);
      lx += 24 + 7 * v.length;
    }
    return o.join("\n") + "\n</svg>\n";
  }

  return { LEX_RAW, PALETTE, VERDICTS, sniff, parseValue, readText, diffTables, renderMarkdown, renderLatex, renderSvg, fmtVal, fmtDelta, renderJson: (r) => JSON.stringify(r.toDict(), null, 2) + "\n" };
});
