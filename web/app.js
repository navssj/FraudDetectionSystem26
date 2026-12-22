// FinTrust fraud-investigation UI — talks to /api with X-API-Key auth.
const $ = (s) => document.querySelector(s);

// Default demo keys (match .env dev defaults); stored locally for convenience
const KEYS = { analyst: "analyst-demo-key", customer: "customer-demo-key" };
const apiKeyInput = $("#apiKey");
apiKeyInput.value = localStorage.getItem("ft_api_key") || KEYS.analyst;
$("#role").onchange = (e) => { apiKeyInput.value = KEYS[e.target.value]; refreshQueue(); };
apiKeyInput.oninput = () => localStorage.setItem("ft_api_key", apiKeyInput.value);

const headers = () => ({ "Content-Type": "application/json", "X-API-Key": apiKeyInput.value });

async function api(path, opts = {}) {
  const res = await fetch(path, { ...opts, headers: headers() });
  if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
  return res.json();
}

// ── Case list / queue ────────────────────────────────────────────────
async function refreshQueue() {
  try {
    const cases = await api("/api/cases");
    $("#caseList").innerHTML = cases.map(c => `
      <li data-id="${c.case_id}">
        <span>${c.case_id}</span><span class="status ${c.status}">${c.status.replaceAll("_", " ")}</span>
      </li>`).join("") || `<li class="muted">No cases yet</li>`;
    document.querySelectorAll("#caseList li[data-id]").forEach(li =>
      li.onclick = () => showCase(li.dataset.id));
  } catch { $("#caseList").innerHTML = `<li class="muted">Analyst key needed</li>`; }
}

// ── Case detail ──────────────────────────────────────────────────────
async function showCase(id) {
  const c = await api(`/api/cases/${id}`);
  $("#emptyState").hidden = true; $("#caseView").hidden = false;
  $("#cId").textContent = c.case_id;
  $("#cMeta").textContent = `${c.customer_id} · ${c.transaction_id} · ${c.status}` +
    (c.runtime ? ` · via ${c.runtime}` : "");
  $("#runBtn").disabled = !["intake", "investigating"].includes(c.status);

  $("#extraction").textContent = c.extraction ? JSON.stringify(c.extraction, null, 2) : "— run investigation —";
  $("#evidence").textContent   = c.evidence   ? JSON.stringify(c.evidence, null, 2)   : "—";
  $("#risk").textContent       = c.risk        ? JSON.stringify(c.risk, null, 2)       : "—";

  const rec = c.recommendation;
  const b = $("#recBanner");
  if (rec) {
    b.hidden = false; b.className = `banner ${rec.priority}`;
    b.innerHTML = `<b>${rec.priority.toUpperCase()}</b> → <b>${rec.recommended_route}</b>` +
      `<div class="muted">${rec.reasons.join("<br>")}</div>` +
      (rec.policy_abstained ? `<div class="muted">⚠ policy retrieval abstained</div>` : "");
  } else b.hidden = true;

  $("#policy").innerHTML = c.policy?.citations?.length
    ? c.policy.citations.map(p =>
        `<div class="cite"><div class="ref">${p.doc_id} v${p.version} §${p.section} · ${p.score}</div>${p.passage}</div>`).join("")
    : `<span class="muted">No citations (abstained or not run)</span>`;

  $("#reviewCard").hidden = c.status !== "awaiting_review";
  try {
    const trail = await api(`/api/cases/${id}/audit`);
    $("#audit").innerHTML = trail.map(e =>
      `<li><span class="t">${e.created_at.slice(11, 19)}</span>${e.actor} · ${e.action}</li>`).join("");
  } catch { $("#audit").innerHTML = `<li class="muted">Analyst key needed for audit</li>`; }
}

// ── Actions ──────────────────────────────────────────────────────────
$("#complaintForm").onsubmit = async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  const c = await api("/api/cases", { method: "POST", body: JSON.stringify(f) });
  await refreshQueue(); showCase(c.case_id);
};

$("#refCase").onclick = () => { /* capstone reference fixture */
  const f = $("#complaintForm");
  f.customer_id.value = "CUST-1024"; f.transaction_id.value = "TXN-98765";
  f.customer_location.value = "Bengaluru";
};

$("#runBtn").onclick = async () => {
  const id = $("#cId").textContent;
  const rt = $("#runtimePick").value;
  await api(`/api/cases/${id}/investigate?runtime=${rt}`, { method: "POST" });
  await refreshQueue(); showCase(id);
};

$("#reviewForm").onsubmit = async (e) => {
  e.preventDefault();
  const decision = e.submitter.value;
  const f = Object.fromEntries(new FormData(e.target));
  await api(`/api/cases/${$("#cId").textContent}/review`, {
    method: "POST", body: JSON.stringify({ ...f, decision, final_route: f.final_route || null }),
  });
  await refreshQueue(); showCase($("#cId").textContent);
};

$("#refresh").onclick = refreshQueue;

// boot
fetch("/api/health").then(r => r.json()).then(h => {
  const b = $("#llmBadge");
  b.textContent = h.llm.enabled ? `LLM · ${h.llm.model}` : "offline mode";
  b.classList.toggle("on", h.llm.enabled);
});
refreshQueue();
