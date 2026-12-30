(function () {
  "use strict";
  const E = window.expdiff;
  const EXAMPLES = window.EXPDIFF_EXAMPLES || [];
  const $ = (id) => document.getElementById(id);
  const SYMBOL = { IMPROVED: "\u25b2", REGRESSED: "\u25bc", NOISE: "\u2248", CHANGED: "\u0394", UNCHANGED: "=", ANOMALY: "!" };

  let activeTab = "matrix";
  let lastOut = { svg: "", latex: "", markdown: "", json: "" };
  let activeTitle = "expdiff";

  function csvList(s) {
    return (s || "").split(",").map((x) => x.trim()).filter(Boolean);
  }

  function renderPresets() {
    const bar = $("preset-bar");
    bar.innerHTML = "";
    EXAMPLES.forEach((ex, i) => {
      const btn = document.createElement("button");
      btn.className = "preset-btn" + (ex.kind === "healthy" ? " healthy" : "");
      btn.dataset.id = ex.id;
      btn.innerHTML = `<span class="preset-name">${ex.title}</span><span class="preset-tag">${ex.tag}</span>`;
      btn.addEventListener("click", () => loadExample(ex, btn));
      bar.appendChild(btn);
      if (i === 0) loadExample(ex, btn);
    });
  }

  function loadExample(ex, btn) {
    document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
    if (btn) btn.classList.add("active");
    $("input-a").value = ex.a;
    $("input-b").value = ex.b;
    $("story-banner").textContent = ex.story;
    activeTitle = `${ex.title}: ${ex.fileA} → ${ex.fileB}`;
    $("opt-key").value = "";
    $("opt-higher").value = "";
    $("opt-lower").value = "";
    $("opt-k").value = "2.0";
    $("k-label").textContent = "2.0";
    $("opt-min").value = "0";
    $("opt-only").value = "all";
    recompute();
  }

  function recompute() {
    const textA = $("input-a").value, textB = $("input-b").value;
    $("fmt-a").textContent = textA.trim() ? E.sniff(textA) : "—";
    $("fmt-b").textContent = textB.trim() ? E.sniff(textB) : "—";
    const errBox = $("error-box"), resSec = $("results-section");
    try {
      const ta = E.readText(textA, "auto", "Table A");
      const tb = E.readText(textB, "auto", "Table B");
      const opts = {
        key: csvList($("opt-key").value),
        higher: csvList($("opt-higher").value),
        lower: csvList($("opt-lower").value),
        noise_k: parseFloat($("opt-k").value) || 0,
        min_delta: $("opt-min").valueAsNumber,
      };
      if (!(opts.min_delta >= 0)) throw new Error("Minimum delta must be a nonnegative number.");
      const rep = E.diffTables(ta, tb, opts);
      if ($("opt-baseline").checked && (rep.rows_removed.length || rep.cols_removed.length)) {
        const { rows, columns } = JSON.parse(E.renderJson(rep));
        const preview = (items) => JSON.stringify(items.slice(0, 3));
        throw new Error("incomplete baseline: " + rows.removed.length + " row(s) " + preview(rows.removed) +
          ", " + columns.removed.length + " column(s) " + preview(columns.removed) + " (exit 2)");
      }
      errBox.classList.add("hidden");
      resSec.classList.remove("hidden");
      paintReport(rep);
    } catch (e) {
      lastOut = { svg: "", latex: "", markdown: "", json: "" };
      errBox.textContent = "Input error: " + e.message;
      errBox.classList.remove("hidden");
      resSec.classList.add("hidden");
    }
  }

  function paintReport(rep) {
    const failing = rep.failing();
    const gate = $("gate-badge");
    gate.textContent = failing ? "CI GATE: FAIL (--fail-on-regression → exit 1)" : "CI GATE: PASS (exit 0)";
    gate.className = "gate-badge " + (failing ? "gate-fail" : "gate-pass");

    const s = rep.summary();
    const kpi = $("kpi-counts");
    kpi.innerHTML = E.VERDICTS.filter((v) => s[v] > 0).map((v) =>
      `<span class="kpi-chip v-${v}">${SYMBOL[v]} ${v.toLowerCase()} ${s[v]}</span>`
    ).join("") || `<span class="kpi-chip v-UNCHANGED">0 cells</span>`;

    const pairedCount = rep.order.length - rep.rows_added.length;
    $("kpi-meta").textContent = `key: [${rep.key.join(", ") || "pos"}] · ${pairedCount} paired · +${rep.rows_added.length} added · -${rep.rows_removed.length} removed`;

    const aud = $("audits-box");
    aud.innerHTML = rep.audits.length
      ? rep.audits.map((a) => `<div class="audit-item"><span class="audit-code">! ${a.code}</span><span>${esc(a.detail)}</span></div>`).join("")
      : "";

    paintMatrix(rep);
    lastOut.svg = E.renderSvg(rep, activeTitle);
    lastOut.latex = E.renderLatex(rep);
    lastOut.markdown = E.renderMarkdown(rep);
    lastOut.json = E.renderJson(rep);
    $("svg-preview").innerHTML = lastOut.svg;
    $("out-latex").textContent = lastOut.latex;
    $("out-markdown").textContent = lastOut.markdown;
    $("out-json").textContent = lastOut.json;
  }

  function esc(s) {
    return String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  }

  function paintMatrix(rep) {
    const only = $("opt-only").value;
    const by = new Map(rep.cells.map((c) => [JSON.stringify(c.key) + "::" + c.metric, c]));
    let rows = rep.order.slice(), metrics = rep.metrics.slice();
    if (only !== "all") {
      const keep = new Set(only === "changed" ? ["IMPROVED", "REGRESSED", "CHANGED", "ANOMALY", "NOISE"] : ["REGRESSED", "ANOMALY"]);
      rows = rows.filter((k) => metrics.some((m) => { const c = by.get(JSON.stringify(k) + "::" + m); return c && keep.has(c.verdict); }));
      metrics = metrics.filter((m) => rows.some((k) => { const c = by.get(JSON.stringify(k) + "::" + m); return c && keep.has(c.verdict); }));
    }
    const addedSet = new Set(rep.rows_added.map((k) => JSON.stringify(k)));
    const polOf = (m) => { const c = rep.cells.find((x) => x.metric === m); return c ? c.polarity : 0; };
    const ths = rep.key.map((k) => `<th>${esc(k)}</th>`).concat(
      metrics.map((m) => `<th>${esc(m)}${polOf(m) > 0 ? " ↑" : polOf(m) < 0 ? " ↓" : ""}</th>`)
    ).join("");
    const trs = rows.map((k) => {
      const isAdd = addedSet.has(JSON.stringify(k));
      const ktds = k.map((x, idx) => `<td class="key-cell">${idx === 0 && isAdd ? "+ " : ""}${esc(x)}</td>`).join("");
      const mtds = metrics.map((m) => {
        const c = by.get(JSON.stringify(k) + "::" + m);
        if (!c) return "<td></td>";
        const sc = c.code === "SCALE_MISMATCH";
        const va = E.fmtVal(c.a, c.a_std, c.dec, "±", "—", sc);
        const vb = E.fmtVal(c.b, c.b_std, c.dec, "±", "—", sc);
        const tip = `${c.verdict}${c.code ? " (" + c.code + ")" : ""} | A=${va}, B=${vb}, Δ=${E.fmtDelta(c)}`;
        return `<td title="${esc(tip)}"><span class="cell-pill v-${c.verdict}"><span class="cell-vals">${esc(va)} → ${esc(vb)}</span><span class="cell-delta">${SYMBOL[c.verdict]} ${esc(E.fmtDelta(c))}</span></span></td>`;
      }).join("");
      return `<tr>${ktds}${mtds}</tr>`;
    }).join("");
    $("diff-table").innerHTML = `<thead><tr>${ths}</tr></thead><tbody>${trs || '<tr><td colspan="99">No matching cells under current filter.</td></tr>'}</tbody>`;
    const notes = [];
    if (rep.rows_removed.length) notes.push("Removed rows: " + rep.rows_removed.map((k) => k.join(" / ")).join("; "));
    if (rep.cols_added.length) notes.push("Columns added: " + rep.cols_added.join(", "));
    if (rep.cols_removed.length) notes.push("Columns removed: " + rep.cols_removed.join(", "));
    $("row-col-notes").textContent = notes.join("   |   ");
  }

  function downloadFile(name, content, mime) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([content], { type: mime }));
    a.download = name;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  function wireFile(inputId, targetId) {
    $(inputId).addEventListener("change", (ev) => {
      const f = ev.target.files && ev.target.files[0];
      if (!f) return;
      f.text().then((txt) => { $(targetId).value = txt; activeTitle = "Custom tables"; recompute(); });
    });
  }

  document.querySelectorAll(".tab").forEach((t) => {
    t.addEventListener("click", () => {
      activeTab = t.dataset.tab;
      document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === "pane-" + activeTab));
    });
  });

  ["input-a", "input-b", "opt-key", "opt-higher", "opt-lower", "opt-min", "opt-only", "opt-baseline"].forEach((id) => {
    $(id).addEventListener("input", () => {
      if (id === "input-a" || id === "input-b") {
        activeTitle = "Custom tables";
        $("story-banner").textContent = "Editing live tables. Results update locally.";
      }
      recompute();
    });
  });
  $("opt-k").addEventListener("input", () => { $("k-label").textContent = parseFloat($("opt-k").value).toFixed(2).replace(/0$/, ""); recompute(); });
  $("btn-swap").addEventListener("click", () => {
    const tmp = $("input-a").value; $("input-a").value = $("input-b").value; $("input-b").value = tmp; recompute();
  });
  $("btn-copy").addEventListener("click", () => {
    const txt = activeTab === "matrix" ? lastOut.markdown : lastOut[activeTab];
    navigator.clipboard && navigator.clipboard.writeText(txt);
    $("btn-copy").textContent = "Copied!";
    setTimeout(() => { $("btn-copy").textContent = "Copy active output"; }, 1200);
  });
  $("btn-download-svg").addEventListener("click", () => downloadFile("expdiff.svg", lastOut.svg, "image/svg+xml"));
  $("btn-download-json").addEventListener("click", () => downloadFile("expdiff.json", lastOut.json, "application/json"));
  wireFile("file-a", "input-a");
  wireFile("file-b", "input-b");
  renderPresets();
})();
