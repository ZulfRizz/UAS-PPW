/* Page 2: crawl job polling + result rendering. */
(() => {
  const form = document.getElementById("crawl-form");
  const startBtn = document.getElementById("start-btn");
  const jobBox = document.getElementById("job-box");
  const jobStatus = document.getElementById("job-status");
  const jobBar = document.getElementById("job-bar");
  const jobUrl = document.getElementById("job-url");
  const jobError = document.getElementById("job-error");
  const results = document.getElementById("results");

  let timer = null;
  let currentJob = null;

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  const shortUrl = (url, n = 78) => {
    const text = String(url || "").replace(/^https?:\/\//, "");
    return text.length > n ? text.slice(0, n - 1) + "…" : text;
  };

  const num = (value) => Number(value || 0).toLocaleString("id-ID");

  function showError(message, details) {
    jobError.innerHTML = `<div class="notice error"><strong>${esc(message)}</strong>${
      details && details.length ? "<br>" + details.map(esc).join("<br>") : ""
    }</div>`;
  }

  async function poll(jobId) {
    try {
      const resp = await fetch(`/pagerank/api/status/${jobId}`);
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "status gagal");

      const job = data;
      jobBox.style.display = "block";
      jobBar.style.width = `${job.percent || 0}%`;
      jobUrl.textContent = job.current_url
        ? `[${job.count}/${job.total}] depth ${job.current_depth} — ${job.current_url}`
        : "";

      if (job.status === "running" || job.status === "pending") {
        jobStatus.textContent = job.status === "pending"
          ? "Job dibuat, menunggu worker…"
          : `Crawling berjalan… ${job.percent}%`;
        timer = setTimeout(() => poll(jobId), 1000);
        return;
      }

      if (job.status === "error") {
        jobStatus.textContent = "Crawl gagal.";
        showError(job.error || "Terjadi kesalahan saat crawling.");
        startBtn.disabled = false;
        return;
      }

      jobStatus.textContent = `Selesai dalam ${job.elapsed}s — ${num(job.count)} halaman diproses.`;
      jobBar.style.width = "100%";
      await loadResult(jobId);
      startBtn.disabled = false;
    } catch (err) {
      showError(err.message);
      startBtn.disabled = false;
    }
  }

  function renderMetrics(metrics, metadata) {
    const cards = [
      ["Halaman dicoba", num(metadata.total_visited), `fetched ${num(metadata.fetched_pages)}`],
      ["Gagal", num(metadata.failed_pages), "fetch error"],
      ["Node graf", num(metadata.graph_nodes), "URL unik"],
      ["Sisi graf", num(metadata.graph_edges), "hyperlink berarah"],
      ["Density", Number(metrics.density || 0).toFixed(5), `avg degree ${metrics.avg_degree ?? 0}`],
    ];
    document.getElementById("metrics").innerHTML = cards.map(([label, value, hint]) => `
      <div class="stat">
        <div class="label">${esc(label)}</div>
        <div class="value">${esc(value)}</div>
        <div class="hint">${esc(hint)}</div>
      </div>`).join("");
  }

  function renderRanking(rows) {
    const body = document.getElementById("ranking-body");
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="7" class="muted">Tidak ada data ranking.</td></tr>';
      return;
    }
    body.innerHTML = rows.map((row, i) => `
      <tr>
        <td class="num rank">${i + 1}</td>
        <td><span class="mono">${esc(shortUrl(row.url, 95))}</span></td>
        <td class="num">${Number(row.pagerank).toFixed(6)}</td>
        <td class="num">${esc(row.depth)}</td>
        <td><span class="pill ${row.status === "fetched" ? "green" : "gray"}">${esc(row.status)}</span></td>
        <td class="num">${esc(row.in_degree)}</td>
        <td class="num">${esc(row.out_degree)}</td>
      </tr>`).join("");
  }

  function renderPages(rows) {
    const body = document.getElementById("pages-body");
    body.innerHTML = rows.slice(0, 300).map((row) => `
      <tr>
        <td><span class="mono">${esc(shortUrl(row.url, 60))}</span>
            ${row.title ? `<br><span class="small muted">${esc(row.title)}</span>` : ""}
            ${row.error ? `<br><span class="small" style="color:#dc2626">${esc(row.error)}</span>` : ""}</td>
        <td class="num">${esc(row.depth)}</td>
        <td class="num">${esc(row.status_code ?? "—")}</td>
        <td class="num">${esc(row.out_links)}</td>
      </tr>`).join("") || '<tr><td colspan="4" class="muted">Tidak ada halaman.</td></tr>';
  }

  function renderEdges(rows) {
    const body = document.getElementById("edges-body");
    body.innerHTML = rows.slice(0, 400).map((row) => `
      <tr>
        <td><span class="mono">${esc(shortUrl(row.source, 48))}</span></td>
        <td><span class="mono">${esc(shortUrl(row.target, 48))}</span></td>
      </tr>`).join("") || '<tr><td colspan="2" class="muted">Tidak ada sisi.</td></tr>';
    document.getElementById("edges-caption").textContent =
      `Total sisi unik: ${num(rows.length)} (menampilkan maksimum 400).`;
  }

  function renderExport(jobId, metadata) {
    const files = [["pages", "pages.csv"], ["edges", "edges.csv"], ["ranking", "pagerank.csv"], ["metadata", "crawl_metadata.json"]];
    document.getElementById("export-links").innerHTML = files.map(([key, name]) =>
      `<a class="btn btn-ghost" style="margin:4px 6px 4px 0" href="/pagerank/download/${jobId}/${key}">⬇ ${name}</a>`
    ).join("");
    document.getElementById("metadata-box").textContent = JSON.stringify(metadata, null, 2);
  }

  function updateCharts(jobId) {
    const topN = document.getElementById("top_n").value;
    document.getElementById("chart-rank").src = `/pagerank/chart/${jobId}/pagerank-bar.png?t=${Date.now()}`;
    document.getElementById("chart-network").src = `/pagerank/chart/${jobId}/network.png?top_n=${topN}&t=${Date.now()}`;
  }

  async function loadResult(jobId) {
    const resp = await fetch(`/pagerank/api/result/${jobId}`);
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "hasil tidak tersedia");
    if (!data.metrics) {
      showError("Hasil belum siap.");
      return;
    }
    results.style.display = "block";
    renderMetrics(data.metrics, data.metadata || {});
    renderRanking(data.ranking || []);
    renderPages(data.pages || []);
    renderEdges(data.edges || []);
    renderExport(jobId, data.metadata || {});
    updateCharts(jobId);
    document.getElementById("top_n").onchange = () => updateCharts(jobId);
    results.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    jobError.innerHTML = "";
    results.style.display = "none";
    startBtn.disabled = true;
    jobBox.style.display = "block";
    jobStatus.textContent = "Mengirim permintaan…";
    jobBar.style.width = "0%";
    jobUrl.textContent = "";

    const payload = {
      seeds: document.getElementById("seeds").value,
      max_pages: Number(document.getElementById("max_pages").value),
      max_depth: Number(document.getElementById("max_depth").value),
    };

    try {
      const resp = await fetch("/pagerank/api/crawl", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showError(data.error || "Gagal memulai crawl.", data.details);
        startBtn.disabled = false;
        jobBox.style.display = "none";
        return;
      }
      currentJob = data.job.job_id;
      if (data.rejected && data.rejected.length) {
        jobError.innerHTML = `<div class="notice warn">Seed ditolak: ${data.rejected.map(esc).join("; ")}</div>`;
      }
      poll(currentJob);
    } catch (err) {
      showError(err.message);
      startBtn.disabled = false;
    }
  });

  document.querySelectorAll("#result-tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#result-tabs button").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });
})();
