const API = ""; // same origin
let TOKEN = localStorage.getItem("bidradar_token") || null;
let ME = null;
let OPPS = [];       // cache of opportunities+pipeline
let ACCOUNTS = [];
let PROJECTS = [];
let USERS = [];
let ORG = null;

// ---------------------------------------------------------------- API helper
async function api(path, opts = {}) {
  const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
  if (TOKEN) headers["Authorization"] = "Bearer " + TOKEN;
  const res = await fetch(API + path, Object.assign({}, opts, { headers }));
  if (res.status === 401) { logout(); throw new Error("Session expired"); }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || ("Request failed: " + res.status));
  }
  if (res.status === 204) return null;
  return res.json();
}

function money(n) {
  n = Number(n) || 0;
  if (n >= 1e9) return "R" + (n / 1e9).toFixed(2) + "bn";
  if (n >= 1e6) return "R" + (n / 1e6).toFixed(1) + "m";
  if (n >= 1e3) return "R" + (n / 1e3).toFixed(0) + "k";
  return "R" + n;
}
function cls(rec) {
  return { Pursue: "pursue", Investigate: "invest", Monitor: "monitor", Ignore: "ignore" }[rec] || "signal";
}
function toast(m) {
  const x = document.getElementById("toast");
  x.textContent = m; x.style.display = "block";
  setTimeout(() => x.style.display = "none", 2200);
}
function daysAway(dateStr) {
  if (!dateStr) return 999;
  const today = new Date(); today.setHours(0,0,0,0);
  const d = new Date(dateStr + "T00:00:00");
  return Math.round((d - today) / 86400000);
}
function actionClass(days) {
  return days < 0 ? "ignore" : days === 0 ? "invest" : days <= 2 ? "monitor" : "signal";
}
function userName(id) {
  const u = USERS.find(u => u.id === id);
  return u ? u.name : "Unassigned";
}
function esc(s) {
  return (s == null ? "" : String(s)).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
const LIFECYCLE_STAGES = ["CAPEX Approved","Project Announced","Feasibility","EPCM Appointed","Engineering",
  "Procurement Strategy","EOI / Prequalification","BOQ / MTO","RFQ","Tender","Award","Construction"];

// ---------------------------------------------------------------- AUTH
document.getElementById("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = document.getElementById("loginEmail").value.trim();
  const password = document.getElementById("loginPassword").value;
  const errEl = document.getElementById("loginError");
  errEl.style.display = "none";
  try {
    const data = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    TOKEN = data.access_token;
    localStorage.setItem("bidradar_token", TOKEN);
    await boot();
  } catch (err) {
    errEl.textContent = "Login failed: " + err.message;
    errEl.style.display = "block";
  }
});

document.getElementById("logoutBtn").addEventListener("click", logout);
function logout() {
  TOKEN = null;
  localStorage.removeItem("bidradar_token");
  document.getElementById("app").style.display = "none";
  document.getElementById("loginScreen").style.display = "flex";
}

// ---------------------------------------------------------------- SIGNUP (new tenant company)
document.getElementById("showSignup").addEventListener("click", (e) => {
  e.preventDefault();
  document.getElementById("loginScreen").style.display = "none";
  document.getElementById("signupScreen").style.display = "flex";
});
document.getElementById("backToLogin").addEventListener("click", (e) => {
  e.preventDefault();
  document.getElementById("signupScreen").style.display = "none";
  document.getElementById("loginScreen").style.display = "flex";
});
document.getElementById("signupForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("signupError");
  errEl.style.display = "none";
  try {
    const data = await api("/api/onboarding/signup", {
      method: "POST",
      body: JSON.stringify({
        company_name: document.getElementById("suCompany").value.trim(),
        admin_name: document.getElementById("suAdminName").value.trim(),
        admin_email: document.getElementById("suEmail").value.trim(),
        admin_password: document.getElementById("suPassword").value,
        core_offering: document.getElementById("suOffering").value.trim(),
      }),
    });
    TOKEN = data.access_token;
    localStorage.setItem("bidradar_token", TOKEN);
    document.getElementById("signupScreen").style.display = "none";
    await boot();
    toast("Welcome to BidRadar, " + data.org_name + ".");
  } catch (err) {
    errEl.textContent = "Could not create workspace: " + err.message;
    errEl.style.display = "block";
  }
});

// ---------------------------------------------------------------- NAV
document.querySelectorAll(".nav button").forEach(btn => {
  btn.addEventListener("click", () => show(btn.dataset.page, btn));
});
function show(pageId, btn) {
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  document.getElementById(pageId).classList.add("active");
  document.querySelectorAll(".nav button").forEach(b => b.classList.remove("active"));
  if (btn) btn.classList.add("active");
  if (pageId === "opps") renderOpps();
  if (pageId === "projects") renderProjects();
  if (pageId === "accounts") renderAccounts();
  if (pageId === "pipe") renderPipeline();
  if (pageId === "companies") renderCompanies();
  if (pageId === "admin") renderAdmin();
  if (pageId === "home") renderHome();
}

// ---------------------------------------------------------------- BOOT
async function boot() {
  ME = await api("/api/auth/me");
  ORG = await api("/api/org");
  USERS = await api("/api/users");
  ACCOUNTS = await api("/api/accounts");
  PROJECTS = await api("/api/projects");
  await refreshOpps();

  document.getElementById("loginScreen").style.display = "none";
  document.getElementById("app").style.display = "block";
  document.getElementById("whoami").textContent = ME.name + " · " + ORG.name;
  document.getElementById("initials").textContent = ME.name.split(" ").map(w => w[0]).join("").slice(0,2).toUpperCase();
  document.getElementById("topDate").textContent = new Date().toLocaleDateString("en-ZA", { weekday: "long", year: "numeric", month: "long", day: "numeric" }) + " · BidRadar";
  document.getElementById("title").textContent = "Good morning, " + ME.name.split(" ")[0] + ".";

  show("home", document.querySelector('.nav button[data-page="home"]'));
}

async function refreshOpps() {
  OPPS = await api("/api/opportunities");
}

// ---------------------------------------------------------------- HOME / COMMAND CENTRE
async function renderHome() {
  const d = await api("/api/dashboard");
  const el = document.getElementById("home");
  el.innerHTML = `
  <div class="cards">
    <div class="card"><span class="muted">High-fit opportunities</span><div class="metric">${d.counts.high_fit_opportunities}</div><span class="badge pursue">PURSUE</span></div>
    <div class="card"><span class="muted">Project signals</span><div class="metric">${PROJECTS.length}</div><span class="badge monitor">MONITOR</span></div>
    <div class="card"><span class="muted">Qualified pipeline</span><div class="metric">${money(d.pipeline_summary.qualified)}</div><span class="muted">estimated</span></div>
    <div class="card"><span class="muted">Tracked accounts</span><div class="metric">${d.counts.tracked_accounts}</div></div>
    <div class="card"><span class="muted">Overdue actions</span><div class="metric">${d.counts.overdue_actions}</div><span class="badge ${d.counts.overdue_actions ? 'ignore' : 'pursue'}">${d.counts.overdue_actions ? 'ACTION NEEDED' : 'ON TRACK'}</span></div>
  </div>
  <div class="grid">
    <div class="panel">
      <h2>🔥 What matters now</h2>
      ${d.today_actions.length ? d.today_actions.map(a => `
        <div class="opp"><div class="opphead"><div><h3>${a.title}</h3><div class="muted">${a.type} · ${a.buyer} · ${money(a.value)}</div></div>
        <span class="badge ${actionClass(a.days_away)}">${a.days_away < 0 ? Math.abs(a.days_away) + 'D OVERDUE' : a.days_away === 0 ? 'DUE TODAY' : 'UP NEXT'}</span></div>
        <p class="small"><b>Do this:</b> ${a.action}</p>
        <button class="btn primary" onclick="openOpportunity(${a.opportunity_id})">Open action</button></div>
      `).join("") : "<div class='next'><b>All clear.</b><br>No immediate sales actions due in the next 48 hours.</div>"}
    </div>
    <div class="panel">
      <h2>Sales intelligence</h2>
      <div class="reason">RFQs / tenders <b>${OPPS.filter(o => ["RFQ","Tender"].includes(o.type)).length}</b></div>
      <div class="reason">BOQ / MTO signals <b>${OPPS.filter(o => o.type === "BOQ / MTO").length}</b></div>
      <div class="reason">Major projects <b>${OPPS.filter(o => o.type === "Project").length}</b></div>
      <div class="reason">Known relationships <b>${ACCOUNTS.filter(a => (a.relationship_status||"").toLowerCase().includes("existing")).length}</b></div>
      <h3>Today's instruction</h3>
      <div class="next"><b>Don't chase everything.</b><br>Prioritise fit + timing + commercial route + relationship.</div>
    </div>
  </div>
  <div class="panel" style="margin-top:16px">
    <h2>🎯 Highest-fit opportunities</h2>
    ${d.high_fit_opportunities.map(o => `
      <div class="opp"><div class="opphead"><div><h3>${o.title}</h3><div class="muted">${o.buyer}</div></div>
      <div class="score">${o.fit_score}</div></div>
      <button class="btn" onclick="openOpportunity(${o.id})">Open</button></div>
    `).join("") || "<p class='muted'>None yet — add opportunities to build the picture.</p>"}
  </div>`;
}

function openOpportunity(id) {
  show("detail");
  opportunityDetail(id);
}

// ---------------------------------------------------------------- OPPORTUNITIES LIST
function renderOpps() {
  const el = document.getElementById("opps");
  el.innerHTML = `
  <div class="panel">
    <div class="filters">
      <input id="q" placeholder="Search opportunities...">
      <select id="ty"><option>All types</option>${["RFQ","BOQ / MTO","Tender","Project","Signal","Account Signal"].map(t => `<option>${t}</option>`).join("")}</select>
      <select id="rr"><option>All recommendations</option>${["Pursue","Investigate","Monitor","Ignore"].map(r => `<option>${r}</option>`).join("")}</select>
    </div>
    <div id="opplist"></div>
  </div>`;
  document.getElementById("q").addEventListener("input", renderOppList);
  document.getElementById("ty").addEventListener("change", renderOppList);
  document.getElementById("rr").addEventListener("change", renderOppList);
  renderOppList();
}
function renderOppList() {
  const q = (document.getElementById("q").value || "").toLowerCase();
  const ty = document.getElementById("ty").value;
  const rr = document.getElementById("rr").value;
  const rows = OPPS.filter(o =>
    (!q || (o.title + o.buyer).toLowerCase().includes(q)) &&
    (ty === "All types" || o.type === ty) &&
    (rr === "All recommendations" || o.recommendation === rr)
  ).sort((a,b) => b.fit_score - a.fit_score);

  document.getElementById("opplist").innerHTML = rows.map(o => `
    <div class="opp">
      <div class="opphead">
        <div><h3>${o.title}</h3><div class="muted">${o.buyer} · ${o.location} · ${o.value_estimate}</div>
        <span class="badge ${cls(o.recommendation)}">${o.recommendation.toUpperCase()}</span>
        <span class="badge signal">${o.type.toUpperCase()}</span></div>
        <div class="score">${o.fit_score}</div>
      </div>
      <p class="small">${o.why_it_matters}</p>
      <button class="btn primary" onclick="openOpportunity(${o.id})">Open</button>
    </div>
  `).join("") || "<p class='muted'>No opportunities match those filters.</p>";
}

// ---------------------------------------------------------------- OPPORTUNITY DETAIL
async function opportunityDetail(id) {
  const o = await api("/api/opportunities/" + id);
  const activity = await api("/api/opportunities/" + id + "/activity");
  const stages = ["New Signal","Qualified","Pursuing","Opportunity / RFQ","Won","Lost"];
  const p = o.pipeline || {};
  const d = daysAway(p.due_date);

  document.getElementById("detail").innerHTML = `
  <button class="btn" onclick="show('opps', document.querySelector('.nav button[data-page=opps]'))">← Back</button>
  <div class="panel" style="margin-top:15px">
    <div class="opphead">
      <div><div class="muted">${o.type} · ${o.buyer} · ${o.location}</div><h2>${o.title}</h2><p>${o.why_it_matters}</p></div>
      <div class="scorebox"><div class="muted">Fit score</div><div class="big">${o.fit_score}</div><span class="badge ${cls(o.recommendation)}">${o.recommendation.toUpperCase()}</span></div>
    </div>
    <div class="twocol">
      <div class="panel">
        <h3>🎯 Next Action</h3>
        <div class="next"><b>${p.action_text || "—"}</b><br><span class="small">Owner: ${userName(p.owner_id)} · Due: ${p.due_date || "—"} · ${d < 0 ? Math.abs(d) + " days overdue" : d === 0 ? "Due today" : d === 999 ? "No date set" : "Due in " + d + " days"}</span></div>
        <h3>Update stage</h3>
        <div class="filters">
          <select id="editStage">${stages.map(s => `<option ${s === p.stage ? "selected" : ""}>${s}</option>`).join("")}</select>
          <select id="editOwner">${USERS.map(u => `<option value="${u.id}" ${u.id === p.owner_id ? "selected" : ""}>${u.name}</option>`).join("")}</select>
          <input id="editValue" type="number" placeholder="Value" value="${p.value || ""}">
          <input id="editProb" type="number" min="0" max="100" placeholder="Probability %" value="${p.probability || 10}">
          <input id="editDue" type="date" value="${p.due_date || ""}">
        </div>
        <textarea id="editAction" style="width:100%;min-height:80px;padding:9px;border:1px solid #d7dfe4;border-radius:8px">${p.action_text || ""}</textarea><br>
        <button class="btn gold" style="margin-top:8px" onclick="savePipeline(${id})">Save pipeline update</button>
      </div>
      <div class="panel">
        <h3>📇 Sales Context</h3>
        <div class="req"><b>Buyer:</b> ${o.buyer}</div>
        <div class="req"><b>Commercial route:</b> ${o.commercial_route}</div>
        <div class="req"><b>The gap:</b> ${o.the_gap || "—"}</div>
        <div class="req"><b>Source:</b> ${o.source || "—"}</div>
        <h3>Activity</h3>
        <div class="timeline">
          ${activity.length ? activity.map(a => `<div class="event"><span class="badge signal">${new Date(a.created_at).toLocaleDateString("en-ZA")}</span><b>${a.result_text}</b>${a.next_action ? `<span class="small">Next: ${a.next_action}</span>` : ""}</div>`).join("") : "<div class='event'><span class='badge monitor'>NO ACTIVITY YET</span></div>"}
        </div>
        <button class="btn primary" onclick="logActivity(${id})">✓ Log activity</button>
      </div>
    </div>
  </div>`;
}

async function savePipeline(id) {
  const payload = {
    stage: document.getElementById("editStage").value,
    owner_id: Number(document.getElementById("editOwner").value),
    value: Number(document.getElementById("editValue").value) || 0,
    probability: Math.max(0, Math.min(100, Number(document.getElementById("editProb").value) || 0)),
    due_date: document.getElementById("editDue").value || null,
    action_text: document.getElementById("editAction").value.trim() || "Review opportunity.",
  };
  await api("/api/opportunities/" + id + "/pipeline", { method: "PATCH", body: JSON.stringify(payload) });
  await refreshOpps();
  toast("Pipeline updated.");
  opportunityDetail(id);
}

async function logActivity(id) {
  const result = prompt("What happened? e.g. Spoke to contact / Sent intro / Received RFQ / No response");
  if (!result) return;
  const nextAction = prompt("What is the next action?", "");
  const nextDue = prompt("Next action date (YYYY-MM-DD)", "");
  await api("/api/opportunities/" + id + "/activity", {
    method: "POST",
    body: JSON.stringify({ result_text: result, next_action: nextAction || "", next_due_date: nextDue || null }),
  });
  await refreshOpps();
  toast("Activity logged.");
  opportunityDetail(id);
}

// ---------------------------------------------------------------- PROJECT RADAR
async function renderProjects() {
  const el = document.getElementById("projects");
  el.innerHTML = `<div class="panel">
    <div class="opphead">
      <div><h2>🏗 Project Radar</h2><p class="muted">Early indicators of future procurement, tracked before the tender exists.</p></div>
      <div><button class="btn gold" id="newProjectBtn">＋ New project</button></div>
    </div>
    <div id="newProjectForm" style="display:none;margin-top:10px"></div>
    <div id="projectList" style="margin-top:10px"></div>
  </div>`;

  document.getElementById("newProjectBtn").addEventListener("click", () => {
    const f = document.getElementById("newProjectForm");
    f.style.display = f.style.display === "none" ? "block" : "none";
    f.innerHTML = `<div class="panel">
      <div class="form">
        <input id="pAccount" placeholder="Account / buyer name">
        <input id="pName" placeholder="Project name">
        <input id="pValue" placeholder="Estimated value (e.g. R2.5bn)">
        <select id="pStage">${LIFECYCLE_STAGES.map(s => `<option>${s}</option>`).join("")}</select>
        <textarea id="pDesc" class="form-full" placeholder="Description"></textarea>
        <button class="btn gold form-full" id="pSaveBtn">Add to Project Radar</button>
      </div>
    </div>`;
    document.getElementById("pSaveBtn").addEventListener("click", async () => {
      const account_name = document.getElementById("pAccount").value.trim();
      const name = document.getElementById("pName").value.trim();
      if (!account_name || !name) { toast("Account and project name are required."); return; }
      await api("/api/projects", { method: "POST", body: JSON.stringify({
        account_name, name, estimated_value: document.getElementById("pValue").value.trim() || "TBC",
        stage: document.getElementById("pStage").value, description: document.getElementById("pDesc").value.trim(),
      })});
      PROJECTS = await api("/api/projects");
      toast("Project added to Radar.");
      renderProjects();
    });
  });

  renderProjectList();
}

async function renderProjectList() {
  const listEl = document.getElementById("projectList");
  if (!PROJECTS.length) { listEl.innerHTML = "<p class='muted'>No projects tracked yet.</p>"; return; }

  const rows = await Promise.all(PROJECTS.map(async p => {
    const signals = await api("/api/projects/" + p.id + "/signals");
    const readiness = p.commercial_readiness || 0;
    const bucket = readiness >= 80 ? {label:"BUILD RELATIONSHIP NOW", cls:"pursue"} : readiness >= 50 ? {label:"MONITOR CLOSELY", cls:"monitor"} :
      readiness >= 20 ? {label:"WATCH", cls:"invest"} : {label:"EARLY", cls:"ignore"};
    const stageIdx = LIFECYCLE_STAGES.indexOf(p.stage);
    const layers = ["strategic","financial","development","procurement","commercial"];
    const layerLabels = {strategic:"Strategic",financial:"Financial",development:"Development",procurement:"Procurement",commercial:"Commercial"};

    return `<div class="opp" style="margin:14px 0">
      <div class="opphead">
        <div><h3>${esc(p.name)}</h3><div class="muted">${esc(p.account_name)} · ${esc(p.estimated_value)}</div>
          ${p.watched ? `<span class="badge monitor">WATCHING</span>` : ""}</div>
        <div class="scorebox" style="padding:10px 16px;min-width:120px">
          <div class="muted small">Commercial readiness</div>
          <div class="big" style="font-size:28px">${readiness}%</div>
          <span class="badge ${bucket.cls}">${bucket.label}</span>
        </div>
      </div>
      <p class="small">${esc(p.description)}</p>
      <div style="margin:12px 0;overflow-x:auto">
        <div style="display:flex;gap:2px;min-width:640px">
          ${LIFECYCLE_STAGES.map((s,i) => `<div style="flex:1;text-align:center">
            <div style="height:6px;border-radius:3px;background:${i<=stageIdx?'#f2b84b':'#e7ebee'}"></div>
            <div class="small" style="margin-top:4px;color:${i===stageIdx?'#101820':'#aab4bc'};font-weight:${i===stageIdx?'800':'400'};font-size:9px">${s}</div>
          </div>`).join("")}
        </div>
      </div>
      <div class="twocol" style="margin-top:0">
        <div class="panel">
          <b class="small">Signals detected (${signals.length})</b>
          ${layers.map(layer => {
            const inLayer = signals.filter(s => s.layer === layer);
            if (!inLayer.length) return "";
            return `<div style="margin-top:8px"><span class="badge signal">${layerLabels[layer].toUpperCase()}</span>
              ${inLayer.map(s => `<div class="reason"><span>${esc(s.description)}</span><span class="badge ${s.impact==='high'?'pursue':s.impact==='medium'?'monitor':'ignore'}">${s.impact.toUpperCase()}</span></div>`).join("")}
            </div>`;
          }).join("") || "<p class='muted small' style='margin-top:8px'>No signals logged yet.</p>"}
          <div class="actlog">
            <b class="small">Log a new signal</b>
            <div class="filters" style="margin-top:6px">
              <select id="sigLayer-${p.id}">${layers.map(l => `<option value="${l}">${layerLabels[l]}</option>`).join("")}</select>
              <select id="sigImpact-${p.id}"><option value="high">High impact</option><option value="medium" selected>Medium impact</option><option value="low">Low impact</option></select>
            </div>
            <input id="sigDesc-${p.id}" placeholder="What did you see/hear?">
            <button class="btn primary wide" data-log-signal="${p.id}" style="margin-top:6px">✓ Log signal</button>
          </div>
        </div>
        <div class="panel">
          <b class="small">Recent alerts</b>
          <div class="timeline" style="margin-top:8px">
            ${(p.alerts||[]).slice().reverse().slice(0,5).map(a => `<div class="event"><span class="badge signal">${new Date(a.ts).toLocaleDateString("en-ZA")}</span><b>${esc(a.message)}</b></div>`).join("") || "<div class='event'><span class='badge monitor'>NO ALERTS YET</span></div>"}
          </div>
          <div class="filters" style="margin-top:10px">
            <select data-stage-select="${p.id}">${LIFECYCLE_STAGES.map(s => `<option ${s===p.stage?"selected":""}>${s}</option>`).join("")}</select>
            <button class="btn" data-save-stage="${p.id}">Update stage</button>
          </div>
          <button class="btn" data-toggle-watch="${p.id}" style="margin-top:8px">${p.watched ? "☆ Stop watching" : "★ Watch project"}</button>
        </div>
      </div>
    </div>`;
  }));
  listEl.innerHTML = rows.join("");

  listEl.querySelectorAll("[data-log-signal]").forEach(btn => btn.addEventListener("click", async () => {
    const pid = btn.dataset.logSignal;
    const desc = document.getElementById(`sigDesc-${pid}`).value.trim();
    if (!desc) { toast("Describe the signal first."); return; }
    const layer = document.getElementById(`sigLayer-${pid}`).value;
    const impact = document.getElementById(`sigImpact-${pid}`).value;
    const updated = await api(`/api/projects/${pid}/signals`, { method: "POST", body: JSON.stringify({ layer, description: desc, impact }) });
    PROJECTS = PROJECTS.map(p => p.id == pid ? updated : p);
    toast("Signal logged.");
    renderProjectList();
  }));
  listEl.querySelectorAll("[data-save-stage]").forEach(btn => btn.addEventListener("click", async () => {
    const pid = btn.dataset.saveStage;
    const newStage = document.querySelector(`[data-stage-select="${pid}"]`).value;
    const updated = await api(`/api/projects/${pid}`, { method: "PATCH", body: JSON.stringify({ stage: newStage }) });
    PROJECTS = PROJECTS.map(p => p.id == pid ? updated : p);
    toast("Project stage updated.");
    renderProjectList();
  }));
  listEl.querySelectorAll("[data-toggle-watch]").forEach(btn => btn.addEventListener("click", async () => {
    const pid = btn.dataset.toggleWatch;
    const p = PROJECTS.find(x => x.id == pid);
    const updated = await api(`/api/projects/${pid}`, { method: "PATCH", body: JSON.stringify({ watched: !p.watched }) });
    PROJECTS = PROJECTS.map(x => x.id == pid ? updated : x);
    renderProjectList();
  }));
}

// ---------------------------------------------------------------- ACCOUNTS
function renderAccounts() {
  const el = document.getElementById("accounts");
  const scored = ACCOUNTS.filter(a => a.fit_score !== null && a.fit_score !== undefined);
  const counts = {Pursue:0, Investigate:0, Monitor:0, Ignore:0};
  scored.forEach(a => { if (counts[a.recommendation] !== undefined) counts[a.recommendation]++; });
  const countries = [...new Set(ACCOUNTS.map(a => a.country || "South Africa"))].sort();

  el.innerHTML = `<div class="panel">
    <div class="opphead">
      <div><h2>♙ Account Intelligence</h2><p class="muted">Relationships, project stages and next actions.</p></div>
      <div><button class="btn gold" id="newAccountBtn">＋ New account</button></div>
    </div>
    ${scored.length ? `<div class="next" style="margin:10px 0"><b>Account scoring:</b> ${scored.length} accounts scored. <span class="badge pursue">${counts.Pursue} PURSUE</span><span class="badge invest">${counts.Investigate} INVESTIGATE</span><span class="badge monitor">${counts.Monitor} MONITOR</span><span class="badge ignore">${counts.Ignore} IGNORE</span></div>` : ""}
    <div id="newAccountForm" style="display:none;margin-top:10px"></div>
    <div class="filters" style="margin-top:10px">
      <input id="acctQ" placeholder="Search accounts...">
      <select id="acctCountry"><option>All countries</option>${countries.map(c => `<option>${esc(c)}</option>`).join("")}</select>
      <select id="acctRec"><option>All recommendations</option><option>Pursue</option><option>Investigate</option><option>Monitor</option><option>Ignore</option></select>
      <select id="acctSort"><option value="fit">Fit score</option><option value="name">Name</option><option value="country">Country</option></select>
    </div>
    <div id="accountList" style="margin-top:10px"></div>
  </div>`;

  document.getElementById("newAccountBtn").addEventListener("click", () => {
    const f = document.getElementById("newAccountForm");
    f.style.display = f.style.display === "none" ? "block" : "none";
    f.innerHTML = `<div class="panel">
      <div class="form">
        <input id="aName" placeholder="Account name">
        <input id="aIndustry" placeholder="Industry">
        <input id="aGeo" placeholder="Geography (region/province)">
        <input id="aCountry" placeholder="Country" value="South Africa">
        <select id="aRel"><option>None</option><option>Historical</option><option>Active</option><option>Existing relationship</option></select>
        <input id="aFit" type="number" min="0" max="100" placeholder="Fit score (optional)">
        <select id="aRec"><option value="">No recommendation yet</option><option>Pursue</option><option>Investigate</option><option>Monitor</option><option>Ignore</option></select>
        <textarea id="aNotes" class="form-full" placeholder="Notes"></textarea>
        <button class="btn gold form-full" id="aSaveBtn">Add account</button>
      </div>
    </div>`;
    document.getElementById("aSaveBtn").addEventListener("click", async () => {
      const name = document.getElementById("aName").value.trim();
      if (!name) { toast("Account name is required."); return; }
      const fitVal = document.getElementById("aFit").value;
      await api("/api/accounts", { method: "POST", body: JSON.stringify({
        name, industry: document.getElementById("aIndustry").value.trim(),
        geography: document.getElementById("aGeo").value.trim(), country: document.getElementById("aCountry").value.trim() || "South Africa",
        relationship_status: document.getElementById("aRel").value, notes: document.getElementById("aNotes").value.trim(),
        fit_score: fitVal ? Number(fitVal) : null, recommendation: document.getElementById("aRec").value,
      })});
      ACCOUNTS = await api("/api/accounts");
      toast("Account added.");
      renderAccounts();
    });
  });

  ["acctQ","acctCountry","acctRec","acctSort"].forEach(id => document.getElementById(id).addEventListener("input", renderAccountList));
  renderAccountList();
}

function renderAccountList() {
  const listEl = document.getElementById("accountList");
  if (!ACCOUNTS.length) { listEl.innerHTML = "<p class='muted'>No accounts yet.</p>"; return; }

  const q = (document.getElementById("acctQ").value || "").toLowerCase();
  const country = document.getElementById("acctCountry").value;
  const rec = document.getElementById("acctRec").value;
  const sort = document.getElementById("acctSort").value;

  let rows = ACCOUNTS.filter(a => {
    if (q && !(a.name + (a.industry||"")).toLowerCase().includes(q)) return false;
    if (country !== "All countries" && (a.country || "South Africa") !== country) return false;
    if (rec !== "All recommendations" && rec !== "" && a.recommendation !== rec) return false;
    return true;
  });
  const byCountry = (a,b) => (a.country||"South Africa").localeCompare(b.country||"South Africa");
  if (sort === "name") rows.sort((a,b) => byCountry(a,b) || a.name.localeCompare(b.name));
  else rows.sort((a,b) => byCountry(a,b) || (b.fit_score||0) - (a.fit_score||0));

  let html = "";
  let lastCountry = null;
  rows.forEach(a => {
    const acctCountry = a.country || "South Africa";
    if (acctCountry !== lastCountry) {
      const countInGroup = rows.filter(r => (r.country||"South Africa") === acctCountry).length;
      html += `<div style="margin:${lastCountry===null?'0':'20px'} 0 8px;padding-bottom:6px;border-bottom:2px solid #101820"><b style="font-size:15px">${esc(acctCountry).toUpperCase()}</b> <span class="muted">(${countInGroup} account${countInGroup===1?'':'s'})</span></div>`;
      lastCountry = acctCountry;
    }
    const relatedOpps = OPPS.filter(o => o.account_id === a.id || o.buyer === a.name);
    const hasScore = a.fit_score !== null && a.fit_score !== undefined;
    html += `<div class="account"><div class="opphead">
      <div><b>${esc(a.name.toUpperCase())}</b><p class="small">${esc(a.industry)||""} ${a.geography ? "· " + esc(a.geography) : ""} ${a.operator ? "· Operator: " + esc(a.operator) : ""}</p></div>
      <div style="text-align:right">
        ${hasScore ? `<div class="score" style="font-size:20px">${a.fit_score}</div><span class="badge ${cls(a.recommendation)}">${a.recommendation.toUpperCase()}</span>` : ""}
        <div style="margin-top:4px"><span class="badge ${(a.relationship_status||"").toLowerCase().includes("existing")?"pursue":"monitor"}">${(a.relationship_status||"None").toUpperCase()}</span></div>
      </div></div>
      ${a.notes ? `<p class="small">${esc(a.notes)}</p>` : ""}
      ${a.epmc ? `<p class="small"><b>EPMC / contractors:</b> ${esc(a.epmc)}</p>` : ""}
      ${(a.contacts && a.contacts.length) ? `<div class="req"><b>Contacts:</b><br>${a.contacts.map(c => `${esc(c.name)}${c.role ? " — " + esc(c.role) : ""}${c.email ? ` · <a href="mailto:${esc(c.email)}">${esc(c.email)}</a>` : ""}`).join("<br>")}</div>` : ""}
      ${a.source ? `<p class="small" style="color:#aab4bc">${esc(a.source)}</p>` : ""}
      <p class="small">${relatedOpps.length} tracked opportunit${relatedOpps.length===1?"y":"ies"}</p>
      ${relatedOpps.slice(0,3).map(o => `<div class="reason"><span>${esc(o.title)}</span><span class="badge ${cls(o.recommendation)}">${o.recommendation.toUpperCase()}</span></div>`).join("")}
      <button class="btn" data-delacct="${a.id}" style="margin-top:8px;color:#b3261e;border-color:#f0d0cc">🗑 Delete account</button>
    </div>`;
  });
  listEl.innerHTML = html || "<p class='muted'>No accounts match those filters.</p>";

  listEl.querySelectorAll("[data-delacct]").forEach(btn => btn.addEventListener("click", async () => {
    const acc = ACCOUNTS.find(a => a.id == btn.dataset.delacct);
    if (!acc) return;
    if (!confirm(`Delete "${acc.name}"? Use this when a project is lost or you've decided not to pursue it.`)) return;
    await api(`/api/accounts/${acc.id}`, { method: "DELETE" });
    ACCOUNTS = ACCOUNTS.filter(a => a.id !== acc.id);
    toast("Account deleted.");
    renderAccountList();
  }));
}

// ---------------------------------------------------------------- PIPELINE BOARD
const STAGES = ["New Signal","Qualified","Pursuing","Opportunity / RFQ","Won","Lost"];
function stageProb(stage) {
  return ({ "New Signal": 10, "Qualified": 25, "Pursuing": 45, "Opportunity / RFQ": 65, "Won": 100, "Lost": 0 })[stage] ?? 10;
}
function renderPipeline() {
  const el = document.getElementById("pipe");
  el.innerHTML = `
  <div class="panel">
    <div class="opphead">
      <div><h2>Sales Pipeline</h2><p class="muted">Your team's daily sales operating system — focus on actions, not CRM admin.</p></div>
      <div><button class="btn gold" onclick="show('admin', document.querySelector('.nav button[data-page=admin]'))">＋ Add opportunity</button></div>
    </div>
    <div class="cards" style="grid-template-columns:repeat(5,1fr)">
      <div class="card"><span class="muted">Potential</span><div class="metric" id="pipePotential">R0</div><span class="muted">all active opportunities</span></div>
      <div class="card"><span class="muted">Qualified</span><div class="metric" id="pipeQualified">R0</div><span class="muted">validated</span></div>
      <div class="card"><span class="muted">Active</span><div class="metric" id="pipeActive">R0</div><span class="muted">pursuing</span></div>
      <div class="card"><span class="muted">Weighted forecast</span><div class="metric" id="pipeWeighted">R0</div><span class="muted">probability weighted</span></div>
      <div class="card"><span class="muted">Overdue actions</span><div class="metric" id="pipeOverdue">0</div><span class="badge ignore">ACTION REQUIRED</span></div>
    </div>
    <div class="panel" style="margin-top:16px">
      <div class="filters">
        <select id="pipeOwner"><option>All owners</option>${USERS.map(u => `<option>${u.name}</option>`).join("")}</select>
        <select id="pipeStage"><option>All stages</option>${STAGES.map(s => `<option>${s}</option>`).join("")}</select>
        <select id="pipeSort"><option value="action">Next action</option><option value="value">Value</option><option value="score">Fit score</option></select>
      </div>
      <div class="pipeline" id="board"></div>
    </div>
  </div>`;
  ["pipeOwner","pipeStage","pipeSort"].forEach(id => document.getElementById(id).addEventListener("change", renderBoard));
  renderBoard();
}
function renderBoard() {
  const owner = document.getElementById("pipeOwner").value;
  const stage = document.getElementById("pipeStage").value;
  const sort = document.getElementById("pipeSort").value;

  const active = OPPS.filter(o => o.pipeline && !["Won","Lost"].includes(o.pipeline.stage));
  const potential = active.reduce((s,o) => s + (o.pipeline.value || 0), 0);
  const qualified = active.filter(o => ["Qualified","Pursuing","Opportunity / RFQ"].includes(o.pipeline.stage)).reduce((s,o) => s + (o.pipeline.value||0), 0);
  const pursuing = active.filter(o => ["Pursuing","Opportunity / RFQ"].includes(o.pipeline.stage)).reduce((s,o) => s + (o.pipeline.value||0), 0);
  const weighted = active.reduce((s,o) => s + (o.pipeline.value||0) * (o.pipeline.probability||0)/100, 0);
  const overdue = active.filter(o => daysAway(o.pipeline.due_date) < 0).length;

  document.getElementById("pipePotential").textContent = money(potential);
  document.getElementById("pipeQualified").textContent = money(qualified);
  document.getElementById("pipeActive").textContent = money(pursuing);
  document.getElementById("pipeWeighted").textContent = money(weighted);
  document.getElementById("pipeOverdue").textContent = overdue;

  let rows = OPPS.filter(o => {
    if (!o.pipeline) return false;
    if (owner !== "All owners" && userName(o.pipeline.owner_id) !== owner) return false;
    if (stage !== "All stages" && o.pipeline.stage !== stage) return false;
    return true;
  });
  rows.sort((a,b) => {
    if (sort === "value") return (b.pipeline.value||0) - (a.pipeline.value||0);
    if (sort === "score") return b.fit_score - a.fit_score;
    return daysAway(a.pipeline.due_date) - daysAway(b.pipeline.due_date);
  });

  document.getElementById("board").innerHTML = STAGES.map(s => {
    const inStage = rows.filter(o => o.pipeline.stage === s);
    return `<div class="stage"><div style="display:flex;justify-content:space-between"><h4>${s.toUpperCase()}</h4><span class="muted">${inStage.length}</span></div>
    ${inStage.map(o => {
      const d = daysAway(o.pipeline.due_date);
      const label = d < 0 ? `${Math.abs(d)}d overdue` : d === 0 ? "Due today" : d === 999 ? "No date" : `Due in ${d}d`;
      return `<div class="mini" onclick="openOpportunity(${o.id})">
        <div style="display:flex;justify-content:space-between;gap:8px"><b>${o.title}</b><b>${o.fit_score}</b></div>
        <div class="muted">${o.buyer} · ${money(o.pipeline.value)}</div>
        <span class="badge ${actionClass(d)}">${label.toUpperCase()}</span>
        <div style="margin-top:7px;font-size:11px"><b>Next:</b> ${o.pipeline.action_text}</div>
        <div style="margin-top:5px" class="muted">Owner: ${userName(o.pipeline.owner_id)} · ${o.pipeline.probability}%</div>
      </div>`;
    }).join("") || "<div class='muted small'>No opportunities</div>"}
    </div>`;
  }).join("");
}

// ---------------------------------------------------------------- COMPANY DNA
function renderCompanies() {
  const el = document.getElementById("companies");
  const w = ORG.scoring_weights;
  el.innerHTML = `
  <div class="panel">
    <h2>${ORG.name} — Customer DNA</h2>
    <div class="form">
      <textarea id="dnaCore" placeholder="Core offering">${ORG.core_offering}</textarea>
      <textarea id="dnaCustomers" placeholder="Target customers">${ORG.target_customers}</textarea>
      <input id="dnaGeo" placeholder="Geography" value="${ORG.geography}">
      <input id="dnaRoutes" placeholder="Commercial routes" value="${ORG.commercial_routes}">
      <input id="dnaTypical" placeholder="Typical deal size" value="${ORG.commercial_typical}">
      <input id="dnaMin" placeholder="Minimum deal size" value="${ORG.commercial_minimum}">
      <textarea id="dnaExclude" class="form-full" placeholder="Exclusions">${ORG.exclusions}</textarea>
      <button class="btn gold form-full" onclick="saveDNA()">Save Company DNA</button>
    </div>
  </div>
  <div class="panel" style="margin-top:16px">
    <h2>Scoring philosophy</h2>
    ${Object.entries(w).map(([k,v]) => `<div class="reason"><span>${k.replace(/_/g," ")}</span><b>${v}%</b></div>`).join("")}
    <p class="small">Recommendation is not score alone. BidRadar separates <b>Fit</b>, <b>Timing</b> and <b>Commercial Route</b> — each opportunity is assessed by a human, then tracked here.</p>
  </div>
  <div class="panel" style="margin-top:16px">
    <h2>Subscription</h2>
    <div class="reason"><span>Current tier</span><b>${ORG.subscription_tier}</b></div>
    <div class="reason"><span>Status</span><b>${ORG.subscription_status}</b></div>
  </div>`;
}
async function saveDNA() {
  const payload = {
    core_offering: document.getElementById("dnaCore").value,
    target_customers: document.getElementById("dnaCustomers").value,
    geography: document.getElementById("dnaGeo").value,
    commercial_routes: document.getElementById("dnaRoutes").value,
    commercial_typical: document.getElementById("dnaTypical").value,
    commercial_minimum: document.getElementById("dnaMin").value,
    exclusions: document.getElementById("dnaExclude").value,
  };
  ORG = await api("/api/org", { method: "PATCH", body: JSON.stringify(payload) });
  toast("Company DNA updated.");
}

// ---------------------------------------------------------------- ADD OPPORTUNITY
function renderAdmin() {
  const el = document.getElementById("admin");
  el.innerHTML = `
  <div class="panel">
    <h2>Add a real opportunity</h2>
    <p class="muted">Manual input lets us validate before automating all data sources.</p>
    <div class="form">
      <input id="nt" placeholder="Opportunity title">
      <select id="nty">${["RFQ","BOQ / MTO","Tender","Project","Signal","Account Signal"].map(t => `<option>${t}</option>`).join("")}</select>
      <input id="nb" placeholder="Buyer / company">
      <input id="nl" placeholder="Location">
      <input id="nv" placeholder="Estimated value (text, e.g. R5m or TBC)">
      <select id="nr">${["Pursue","Investigate","Monitor","Ignore"].map(r => `<option>${r}</option>`).join("")}</select>
      <input id="nfit" type="number" min="0" max="100" placeholder="Fit score (0-100)" value="50">
      <input id="nurg" type="number" min="0" max="100" placeholder="Urgency score (0-100)" value="50">
      <input id="nroute" placeholder="Commercial route (e.g. Direct, EPCM)">
      <input id="ntiming" placeholder="Timing (e.g. Historical, Active, Upcoming)">
      <textarea id="nw" placeholder="Why does this matter?"></textarea>
      <textarea id="ngap" placeholder="What's the gap / what's unconfirmed?"></textarea>
      <textarea id="nnext" placeholder="Recommended next step"></textarea>
      <input id="ns" class="form-full" placeholder="Source / reference">
      <button class="btn gold form-full" onclick="addOpp()">Add to BidRadar</button>
    </div>
  </div>`;
}
async function addOpp() {
  const title = document.getElementById("nt").value.trim();
  if (!title) { toast("Title is required."); return; }
  const payload = {
    title, type: document.getElementById("nty").value,
    buyer: document.getElementById("nb").value.trim(),
    location: document.getElementById("nl").value.trim(),
    value_estimate: document.getElementById("nv").value.trim(),
    recommendation: document.getElementById("nr").value,
    fit_score: Number(document.getElementById("nfit").value) || 50,
    urgency_score: Number(document.getElementById("nurg").value) || 50,
    commercial_route: document.getElementById("nroute").value.trim(),
    timing: document.getElementById("ntiming").value.trim(),
    why_it_matters: document.getElementById("nw").value.trim(),
    the_gap: document.getElementById("ngap").value.trim(),
    next_step: document.getElementById("nnext").value.trim(),
    source: document.getElementById("ns").value.trim(),
  };
  const created = await api("/api/opportunities", { method: "POST", body: JSON.stringify(payload) });
  await refreshOpps();
  toast("Opportunity added.");
  openOpportunity(created.id);
}

// ---------------------------------------------------------------- INIT
if (TOKEN) {
  boot().catch(() => logout());
} else {
  document.getElementById("loginScreen").style.display = "flex";
}
