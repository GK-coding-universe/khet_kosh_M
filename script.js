const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];

const API_BASE =
  window.location.protocol === "file:" ||
  ["5500", "5173", "3000"].includes(window.location.port)
    ? "http://127.0.0.1:8000/api"
    : "/api";

const state = {
  token: localStorage.getItem("kk_token") || "",
  user: null,
  residueTypes: [],
  listings: [],
  openDemand: [],
  orders: [],
  pickups: [],
  payments: [],
  notifications: [],
  compareSet: new Set(),
  mode: "browse",
  activeWsTab: "",
  voiceLang: "en",
  voiceCallId: null,
  lastAiUpload: null,
  providerStatus: null,
};

const LOCATION_PRESETS = [
  "Karnal, Haryana",
  "Ludhiana, Punjab",
  "Jalgaon, Maharashtra",
  "Kolhapur, Maharashtra",
  "Nashik, Maharashtra",
  "Junagadh, Gujarat",
  "Pune, Maharashtra",
];

let toastTimer;
function toast(msg) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3600);
}

const inr = n => "₹ " + Math.round(Number(n || 0)).toLocaleString("en-IN");
const esc = s =>
  String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

function modal(html, wide = false) {
  const box = $(".md");
  if (box) box.classList.toggle("md-wide", !!wide);
  $("#mb").innerHTML = html;
  $("#mo").classList.add("open");
}

function closeModal() {
  $("#mo").classList.remove("open");
}

$("#mx").onclick = closeModal;
$("#mo").onclick = e => {
  if (e.target.id === "mo") closeModal();
};
document.onkeydown = e => {
  if (e.key === "Escape") closeModal();
};

async function api(path, opts = {}) {
  const headers = new Headers(opts.headers || {});
  if (state.token) {
    headers.set("Authorization", `Bearer ${state.token}`);
  }
  if (opts.body && !(opts.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let resp;
  try {
    resp = await fetch(`${API_BASE}${path}`, { ...opts, headers });
  } catch {
    throw new Error(
      `Cannot connect to KhetKosh backend API (${API_BASE}). Make sure the FastAPI server is running on port 8000.`
    );
  }
  const text = await resp.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!resp.ok) {
    if (resp.status === 401 && state.token && !path.startsWith("/auth/login") && !path.startsWith("/auth/register")) {
      setSession("", null);
    }
    let msg = `Request failed (${resp.status})`;
    if (data) {
      if (typeof data.detail === "string") {
        msg = data.detail;
      } else if (Array.isArray(data.detail)) {
        msg = data.detail
          .map(e => `${(e.loc || []).slice(-1)[0] || "Field"}: ${e.msg}`)
          .join("; ");
      } else if (data.message) {
        msg = data.message;
      }
    }
    const err = new Error(msg);
    err.status = resp.status;
    throw err;
  }
  return data;
}

function setSession(token, user) {
  state.token = token || "";
  state.user = user || null;
  if (state.token) {
    localStorage.setItem("kk_token", state.token);
  } else {
    localStorage.removeItem("kk_token");
  }
  updateAuthUi();
}

function updateAuthUi() {
  const loggedIn = !!state.user;
  const navBtn = $("#authNavBtn");
  const mobBtn = $("#authMobBtn");
  const dashLink = $("#navDashLink");
  const ws = $("#workspace");

  if (loggedIn) {
    const label = `${state.user.full_name.split(" ")[0]} (${state.user.role})`;
    if (navBtn) navBtn.textContent = label;
    if (mobBtn) mobBtn.textContent = `Workspace · ${label}`;
    if (dashLink) dashLink.hidden = false;
    if (ws) ws.hidden = false;
    renderWorkspaceShell();
  } else {
    if (navBtn) navBtn.textContent = "Login / Register";
    if (mobBtn) mobBtn.textContent = "Login / Register";
    if (dashLink) dashLink.hidden = true;
    if (ws) ws.hidden = true;
    resetFarmerPassCard();
    resetPaymentPreview();
  }
}

/* ==================== NAVIGATION ==================== */
$("#hb").onclick = () => {
  const o = $("#menu").classList.toggle("open");
  $("#hb").setAttribute("aria-expanded", o);
};
$$("#menu a").forEach(a => (a.onclick = () => $("#menu").classList.remove("open")));

document.addEventListener("click", e => {
  const a = e.target.closest("[data-auth]");
  if (a) {
    e.preventDefault();
    if (state.user) {
      $("#workspace").scrollIntoView({ behavior: "smooth" });
      return;
    }
    const roleHint = a.dataset.auth === "login" ? "farmer" : a.dataset.auth.toLowerCase();
    openAuthModal(a.dataset.auth === "login" ? "login" : "register", roleHint);
    return;
  }
  const t = e.target.closest("[data-toast]");
  if (t) {
    e.preventDefault();
    toast(t.dataset.toast);
  }
});

/* ==================== AUTHENTICATION MODAL ==================== */
function openAuthModal(initialTab = "login", defaultRole = "farmer") {
  modal(`
    <h3>KhetKosh Account</h3>
    <div class="tabs" role="tablist">
      <button type="button" class="btn out ${initialTab === "login" ? "on" : ""}" id="tabLogin">Sign In</button>
      <button type="button" class="btn out ${initialTab === "register" ? "on" : ""}" id="tabReg">Register</button>
      <button type="button" class="btn out ${initialTab === "reset" ? "on" : ""}" id="tabReset">Reset</button>
    </div>
    <div id="authFormHost"></div>
  `);

  const showLogin = (prefillIdent = "", successBanner = "") => {
    $("#tabLogin").classList.add("on");
    $("#tabReg").classList.remove("on");
    $("#tabReset").classList.remove("on");
    $("#authFormHost").innerHTML = `
      ${successBanner ? `<div class="ok-banner" role="status" aria-live="polite">✅ ${esc(successBanner)}</div>` : ""}
      <form id="loginForm" novalidate>
        <div class="f"><label for="liIdent">Mobile number or email</label><input id="liIdent" name="identifier" autocomplete="username" value="${esc(prefillIdent)}" required placeholder="e.g. 9810000001"></div>
        <div class="f"><label for="liPass">Password</label><input id="liPass" name="password" type="password" autocomplete="current-password" required></div>
        <p class="err" id="authErr" role="alert" aria-live="polite"></p>
        <button type="submit" class="btn dark" style="width:100%">Sign In</button>
      </form>
      <p style="font:.82rem system-ui;color:var(--muted);margin-top:12px">
        Seeded test logins (password <code>Farmer@123</code> / <code>Buyer@123</code> / <code>Agent@123</code> / <code>Admin@123</code>):
        <br>Farmer: <code>9810000001</code> · Buyer: <code>9000000003</code> · Agent: <code>9000000002</code> · Admin: <code>9000000001</code>
      </p>
    `;
    if (prefillIdent && $("#liPass")) $("#liPass").focus();
    $("#loginForm").onsubmit = async ev => {
      ev.preventDefault();
      const ident = $("#liIdent").value.trim();
      const pass = $("#liPass").value;
      if (!ident || !pass) {
        $("#authErr").textContent = "Enter your mobile/email and password.";
        return;
      }
      const btn = ev.target.querySelector("button[type=submit]");
      btn.disabled = true;
      btn.textContent = "Signing in...";
      try {
        const res = await api("/auth/login", {
          method: "POST",
          body: JSON.stringify({ identifier: ident, password: pass }),
        });
        setSession(res.access_token, res.user);
        closeModal();
        toast(`Welcome back, ${res.user.full_name}!`);
        await refreshUserContext();
        $("#workspace").scrollIntoView({ behavior: "smooth" });
      } catch (err) {
        $("#authErr").textContent = err.message;
      } finally {
        btn.disabled = false;
        btn.textContent = "Sign In";
      }
    };
  };

  const showRegister = () => {
    $("#tabReg").classList.add("on");
    $("#tabLogin").classList.remove("on");
    $("#tabReset").classList.remove("on");
    const roleVal = ["farmer", "industry", "agent", "admin"].includes(defaultRole)
      ? defaultRole
      : "farmer";
    $("#authFormHost").innerHTML = `
      <form id="regForm" novalidate>
        <div class="f"><label for="rgRole">I am registering as</label>
          <select id="rgRole">
            <option value="farmer" ${roleVal === "farmer" ? "selected" : ""}>Farmer</option>
            <option value="industry" ${roleVal === "industry" ? "selected" : ""}>Industry / Buyer</option>
            <option value="agent" ${roleVal === "agent" ? "selected" : ""}>Village Agent</option>
          </select>
        </div>
        <div class="f"><label for="rgName">Full Name</label><input id="rgName" autocomplete="name" required></div>
        <div class="f"><label for="rgPhone">10-digit Mobile Number</label><input id="rgPhone" inputmode="tel" autocomplete="tel" required placeholder="98XXXXXXXX"></div>
        <div class="f"><label for="rgEmail">Email (optional)</label><input id="rgEmail" type="email" autocomplete="email"></div>
        <div class="f"><label for="rgPass">Password (min 6 chars)</label><input id="rgPass" type="password" autocomplete="new-password" minlength="6" required></div>
        <div id="rgRoleFields"></div>
        <p class="err" id="authErr" role="alert" aria-live="polite"></p>
        <button type="submit" class="btn dark" style="width:100%">Create Account</button>
      </form>
    `;

    const drawRoleFields = () => {
      const r = $("#rgRole").value;
      if (r === "farmer") {
        $("#rgRoleFields").innerHTML = `
          <div class="f"><label for="rgVillage">Village</label><input id="rgVillage" required></div>
          <div class="f"><label for="rgDistrict">District</label><input id="rgDistrict" required></div>
          <div class="f"><label for="rgState">State</label><input id="rgState" value="Maharashtra" required></div>
          <div class="f"><label for="rgFpo">FPO / Cooperative (optional)</label><input id="rgFpo"></div>
          <div class="f"><label for="rgLang">Preferred Language</label><select id="rgLang"><option value="hi">हिन्दी (Hindi)</option><option value="mr">मराठी (Marathi)</option><option value="en">English</option></select></div>
        `;
      } else if (r === "industry") {
        $("#rgRoleFields").innerHTML = `
          <div class="f"><label for="rgIndName">Industry / Company Name</label><input id="rgIndName" required></div>
          <div class="f"><label for="rgIndType">Industry Type</label><input id="rgIndType" value="Biomass / Bioenergy"></div>
          <div class="f"><label for="rgIndLoc">Plant Location (City, State)</label><input id="rgIndLoc" required></div>
        `;
      } else {
        $("#rgRoleFields").innerHTML = `
          <div class="f"><label for="rgDistrict">Assigned District</label><input id="rgDistrict" required></div>
          <div class="f"><label for="rgState">State</label><input id="rgState" value="Maharashtra" required></div>
          <div class="f"><label for="rgVillages">Assigned Villages (comma-separated)</label><input id="rgVillages" required></div>
        `;
      }
    };
    drawRoleFields();
    $("#rgRole").onchange = drawRoleFields;

    $("#regForm").onsubmit = async ev => {
      ev.preventDefault();
      $("#authErr").textContent = "";
      const r = $("#rgRole").value;
      const fullName = $("#rgName").value.trim();
      const phone = $("#rgPhone").value.trim();
      const email = $("#rgEmail").value.trim() || null;
      const password = $("#rgPass").value;

      if (fullName.length < 2) {
        $("#authErr").textContent = "Please enter your full name (at least 2 characters).";
        return;
      }
      if (!/^(\+?91)?[6-9]\d{9}$/.test(phone.replace(/[\s-]/g, ""))) {
        $("#authErr").textContent = "Enter a valid 10-digit Indian mobile number starting with 6-9.";
        return;
      }
      if (password.length < 6) {
        $("#authErr").textContent = "Password must be at least 6 characters.";
        return;
      }

      const body = {
        role: r,
        full_name: fullName,
        phone,
        email,
        password,
        preferred_language: $("#rgLang") ? $("#rgLang").value : "en",
      };
      if (r === "farmer") {
        body.village = $("#rgVillage").value.trim();
        body.district = $("#rgDistrict").value.trim();
        body.state = $("#rgState").value.trim();
        body.fpo_or_cooperative = $("#rgFpo").value.trim() || null;
        if (!body.village || !body.district) {
          $("#authErr").textContent = "Please enter both village and district.";
          return;
        }
      } else if (r === "industry") {
        body.industry_name = $("#rgIndName").value.trim();
        body.industry_type = $("#rgIndType").value.trim();
        body.industry_location = $("#rgIndLoc").value.trim();
        body.district = body.industry_location.split(",")[0].trim();
        if (!body.industry_name || !body.industry_location) {
          $("#authErr").textContent = "Please enter your industry name and plant location.";
          return;
        }
      } else {
        body.district = $("#rgDistrict").value.trim();
        body.state = $("#rgState").value.trim();
        body.assigned_villages = $("#rgVillages").value.trim();
        if (!body.district) {
          $("#authErr").textContent = "Please enter your assigned district.";
          return;
        }
      }
      const btn = ev.target.querySelector("button[type=submit]");
      btn.disabled = true;
      btn.textContent = "Creating account...";
      try {
        const res = await api("/auth/register", { method: "POST", body: JSON.stringify(body) });
        const passPart = res.user.farmer_pass_id
          ? ` Your Farmer Pass ID is ${res.user.farmer_pass_id}.`
          : "";
        const msg = `Registration successful!${passPart} Please sign in with your mobile number and password.`;
        toast("Registration successful! Redirecting to sign in…");
        await loadPublicImpact();
        showLogin(res.user.phone, msg);
      } catch (err) {
        $("#authErr").textContent = err.message;
      } finally {
        if (document.body.contains(btn)) {
          btn.disabled = false;
          btn.textContent = "Create Account";
        }
      }
    };
  };

  const showReset = () => {
    $("#tabReset").classList.add("on");
    $("#tabLogin").classList.remove("on");
    $("#tabReg").classList.remove("on");
    $("#authFormHost").innerHTML = `
      <form id="resetReqForm">
        <div class="f"><label for="rsIdent">Registered phone or email</label><input id="rsIdent" required></div>
        <p class="err" id="authErr" role="alert"></p>
        <button type="submit" class="btn dark" style="width:100%">Request Reset Code</button>
      </form>
      <div id="resetConfirmArea" style="margin-top:12px"></div>
    `;
    $("#resetReqForm").onsubmit = async ev => {
      ev.preventDefault();
      try {
        const ident = $("#rsIdent").value.trim();
        const r = await api("/auth/request-password-reset", {
          method: "POST",
          body: JSON.stringify({ identifier: ident }),
        });
        const hint = r.dev_reset_token ? `<p class="badge-info">Dev reset code: <b>${esc(r.dev_reset_token)}</b></p>` : "";
        $("#resetConfirmArea").innerHTML = `
          ${hint}
          <form id="resetConfForm">
            <div class="f"><label for="rsCode">Reset Code</label><input id="rsCode" required value="${esc(r.dev_reset_token || "")}"></div>
            <div class="f"><label for="rsNewPass">New Password</label><input id="rsNewPass" type="password" minlength="6" required></div>
            <button type="submit" class="btn gold" style="width:100%">Confirm New Password</button>
          </form>
        `;
        $("#resetConfForm").onsubmit = async ev2 => {
          ev2.preventDefault();
          try {
            await api("/auth/reset-password", {
              method: "POST",
              body: JSON.stringify({
                identifier: ident,
                reset_token: $("#rsCode").value.trim(),
                new_password: $("#rsNewPass").value,
              }),
            });
            toast("Password reset! Please sign in.");
            showLogin();
          } catch (err2) {
            $("#authErr").textContent = err2.message;
          }
        };
      } catch (err) {
        $("#authErr").textContent = err.message;
      }
    };
  };

  $("#tabLogin").onclick = showLogin;
  $("#tabReg").onclick = showRegister;
  $("#tabReset").onclick = showReset;
  if (initialTab === "register") showRegister();
  else if (initialTab === "reset") showReset();
  else showLogin();
}

/* ==================== PROFILE & PHONE OTP MODAL ==================== */
async function openProfileModal() {
  if (!state.user) return openAuthModal("login");
  const u = state.user;
  modal(`
    <h3>Profile &amp; Phone Verification</h3>
    <p><span class="badge-info">${esc(u.role.toUpperCase())}</span> · Phone: <b>${esc(u.phone)}</b> · ${u.phone_verified ? '<span class="chip c3">Phone Verified</span>' : '<span class="chip c1">Unverified</span>'}</p>
    <form id="profForm">
      <div class="f"><label for="pfName">Full Name</label><input id="pfName" value="${esc(u.full_name)}" required></div>
      <div class="f"><label for="pfEmail">Email</label><input id="pfEmail" type="email" value="${esc(u.email || "")}"></div>
      <div class="f"><label for="pfLang">Language</label><select id="pfLang"><option value="en" ${u.preferred_language === "en" ? "selected" : ""}>English</option><option value="hi" ${u.preferred_language === "hi" ? "selected" : ""}>हिन्दी</option><option value="mr" ${u.preferred_language === "mr" ? "selected" : ""}>मराठी</option></select></div>
      <p class="err" id="pfErr"></p>
      <button type="submit" class="btn dark">Save Profile</button>
    </form>
    ${!u.phone_verified ? `
      <hr style="border:0;border-top:1px solid var(--line);margin:16px 0">
      <h4>Verify Phone Number</h4>
      <button type="button" class="btn gold btn-sm" id="reqOtpBtn">Send Verification OTP</button>
      <div id="otpBox" style="margin-top:10px"></div>
    ` : ""}
  `);
  $("#profForm").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const updated = await api("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: $("#pfName").value.trim(),
          email: $("#pfEmail").value.trim() || null,
          preferred_language: $("#pfLang").value,
        }),
      });
      state.user = updated;
      updateAuthUi();
      closeModal();
      toast("Profile updated.");
    } catch (err) {
      $("#pfErr").textContent = err.message;
    }
  };
  if ($("#reqOtpBtn")) {
    $("#reqOtpBtn").onclick = async () => {
      try {
        const res = await api("/auth/request-phone-otp", { method: "POST", body: "{}" });
        const devHint = res.dev_otp_preview ? `<p class="badge-info">Dev OTP: <b>${esc(res.dev_otp_preview)}</b></p>` : "";
        $("#otpBox").innerHTML = `
          ${devHint}
          <div style="display:flex;gap:8px"><input id="otpInput" inputmode="numeric" maxlength="6" placeholder="6-digit OTP" value="${esc(res.dev_otp_preview || "")}"><button type="button" class="btn dark btn-sm" id="verOtpBtn">Verify</button></div>
        `;
        $("#verOtpBtn").onclick = async () => {
          try {
            await api("/auth/verify-phone-otp", {
              method: "POST",
              body: JSON.stringify({ otp: $("#otpInput").value.trim() }),
            });
            state.user.phone_verified = true;
            toast("Phone verified!");
            openProfileModal();
          } catch (err) {
            $("#pfErr").textContent = err.message;
          }
        };
      } catch (err) {
        $("#pfErr").textContent = err.message;
      }
    };
  }
}

/* ==================== PUBLIC MARKETPLACE & FILTERING ==================== */
async function loadMarketplaceData() {
  try {
    const [types, listings, demand] = await Promise.all([
      api("/residues/types"),
      api("/residues"),
      api("/marketplace/open-demand"),
    ]);
    state.residueTypes = types;
    state.listings = listings;
    state.openDemand = demand;
    populateCatalogSelectors();
    renderMarketplace();
    await estimatePrice();
  } catch (err) {
    $("#list").innerHTML = `<div class="empty" style="grid-column:1/-1">Unable to reach backend API (${esc(err.message)}). Start FastAPI at port 8000 and refresh.</div>`;
  }
}

function populateCatalogSelectors() {
  const er = $("#er");
  const fl = $("#fl");
  const el = $("#el");
  if (er && er.options.length === 0) {
    state.residueTypes.forEach(rt => er.add(new Option(rt.name, rt.id)));
  }
  const locations = [...new Set([
    ...state.listings.map(l => `${l.district}${l.state ? ", " + l.state : ""}`),
    ...LOCATION_PRESETS,
  ])];
  if (fl) {
    const prev = fl.value;
    fl.innerHTML = `<option value="">All locations</option>`;
    locations.forEach(loc => fl.add(new Option(loc, loc.split(",")[0].trim())));
    fl.value = prev;
  }
  if (el && el.options.length === 0) {
    locations.forEach(loc => el.add(new Option(loc, loc.split(",")[0].trim())));
  }
}

function renderMarketplace() {
  const q = ($("#q").value || "").trim().toLowerCase();
  const l = ($("#fl").value || "").trim().toLowerCase();
  const t = ($("#ft").value || "").trim().toLowerCase();
  const maxP = +($("#fp").value || 0);
  const minQ = +($("#fq").value || 0);

  const filtered = state.listings.filter(d => {
    const matchQ =
      !q ||
      d.residue_type_name.toLowerCase().includes(q) ||
      d.village.toLowerCase().includes(q) ||
      d.district.toLowerCase().includes(q);
    const matchL = !l || d.district.toLowerCase().includes(l) || d.village.toLowerCase().includes(l);
    const matchT = !t || d.residue_category.toLowerCase() === t;
    const matchP = !maxP || d.estimated_price_per_tonne <= maxP;
    const matchQty = d.available_quantity >= minQ;
    return matchQ && matchL && matchT && matchP && matchQty;
  });

  if (!filtered.length) {
    $("#list").innerHTML = `<div class="empty" style="grid-column:1/-1">No matching listings found.<br><br><button class="btn dark" id="clrFiltersBtn">Clear filters</button></div>`;
    $("#clrFiltersBtn").onclick = resetFilters;
    return;
  }

  $("#list").innerHTML = filtered
    .map(d => {
      const imgHtml =
        d.image_urls && d.image_urls.length
          ? `<img src="${esc(d.image_urls[0])}" alt="${esc(d.residue_type_name)}">`
          : esc(d.residue_emoji || "🌾");
      const stClass =
        d.availability_status === "limited"
          ? "low"
          : d.availability_status === "reserved"
          ? "res"
          : "";
      const verBadge =
        d.verification_status === "verified"
          ? `<span class="chip c3">✓ Verified</span>`
          : `<span class="chip c1">${esc(d.verification_status.replace(/_/g, " "))}</span>`;
      const isCompared = state.compareSet.has(d.id);
      return `
        <article class="card">
          <div class="ph" style="background:${esc(d.accent_color)}">${imgHtml}</div>
          <div class="cb">
            <h3>${esc(d.residue_type_name)}</h3>
            <div class="meta">
              <span>📦 ${d.available_quantity} ${esc(d.quantity_unit)} · ${esc(d.quality_grade)}</span>
              <span>📍 ${esc(d.village)}, ${esc(d.district)}</span>
              <span>💧 ${d.moisture_percent}% moisture</span>
            </div>
            <div class="price">${inr(d.estimated_price_per_tonne)}/tonne <small style="font-weight:400;color:var(--muted)">est.</small></div>
            <p style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
              <span class="st ${stClass}">${esc(d.availability_status)}</span>
              ${verBadge}
            </p>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn dark" data-detail-id="${d.id}">View &amp; Order</button>
              ${state.mode === "compare" ? `<button type="button" class="btn out" data-cmp-id="${d.id}">${isCompared ? "Remove" : "Compare"}</button>` : ""}
            </div>
          </div>
        </article>
      `;
    })
    .join("");
}

function resetFilters() {
  ["#q", "#fl", "#ft"].forEach(s => ($(s).value = ""));
  ["#fp", "#fq"].forEach(s => ($(s).value = "0"));
  renderMarketplace();
}

["#q", "#fl", "#ft", "#fp", "#fq"].forEach(s => ($(s).oninput = renderMarketplace));

$("#tSell").onclick = () => {
  state.mode = "browse";
  $("#tSell").classList.add("on");
  $("#tBuy").classList.remove("on");
  renderMarketplace();
};
$("#tBuy").onclick = () => {
  state.mode = "compare";
  $("#tBuy").classList.add("on");
  $("#tSell").classList.remove("on");
  renderMarketplace();
  if (state.compareSet.size >= 2) openCompareModal();
};

$("#list").addEventListener("click", e => {
  const detBtn = e.target.closest("[data-detail-id]");
  if (detBtn) {
    openListingDetailModal(+detBtn.dataset.detailId);
    return;
  }
  const cmpBtn = e.target.closest("[data-cmp-id]");
  if (cmpBtn) {
    const id = +cmpBtn.dataset.cmpId;
    if (state.compareSet.has(id)) state.compareSet.delete(id);
    else state.compareSet.add(id);
    $("#cmpN").textContent = state.compareSet.size;
    renderMarketplace();
    if (state.compareSet.size >= 2) openCompareModal();
    else toast("Select one more listing to compare.");
  }
});

function openCompareModal() {
  const chosen = state.listings.filter(l => state.compareSet.has(l.id));
  if (!chosen.length) return;
  modal(
    `
    <h3>Compare Residue Listings (${chosen.length})</h3>
    <div class="table-wrap"><table class="tbl">
      <thead><tr><th>Residue</th><th>Location</th><th>Qty (t)</th><th>Moisture</th><th>Quality</th><th>Rate/t</th><th>Verified</th></tr></thead>
      <tbody>${chosen
        .map(
          c => `<tr><td><b>${esc(c.residue_type_name)}</b><br><small>${esc(c.listing_code)}</small></td><td>${esc(c.village)}, ${esc(c.district)}</td><td>${c.available_quantity}</td><td>${c.moisture_percent}%</td><td>${esc(c.quality_grade)}</td><td>${inr(c.estimated_price_per_tonne)}</td><td>${esc(c.verification_status)}</td></tr>`
        )
        .join("")}</tbody>
    </table></div>
    `,
    true
  );
}

function openListingDetailModal(id) {
  const d = state.listings.find(x => x.id === id);
  if (!d) return;
  const canOrder = state.user && ["industry", "admin"].includes(state.user.role);
  modal(`
    <h3>${esc(d.residue_emoji)} ${esc(d.residue_type_name)} <small style="font-size:.8rem;color:var(--muted)">(${esc(d.listing_code)})</small></h3>
    <div class="meta">
      <span>👨‍🌾 Farmer: <b>${esc(d.farmer_name || "Registered Farmer")}</b> ${d.farmer_pass_id ? `(${esc(d.farmer_pass_id)})` : ""}</span>
      <span>📦 Available: <b>${d.available_quantity} ${esc(d.quantity_unit)}</b> · Status: ${esc(d.availability_status)}</span>
      <span>📍 Location: ${esc(d.pickup_location)} (${esc(d.village)}, ${esc(d.district)})</span>
      <span>💧 Moisture: ${d.moisture_percent}% · Quality: ${esc(d.quality_grade)} · Storage: ${esc(d.storage_condition)}</span>
      <span>💰 Estimated Rate: <b>${inr(d.estimated_price_per_tonne)}/tonne</b> · Verification: <b>${esc(d.verification_status)}</b></span>
    </div>
    ${
      canOrder
        ? `<form id="placeOrderForm">
            <div class="f"><label for="ordQty">Quantity to request (tonnes, max ${d.available_quantity})</label><input id="ordQty" type="number" step="0.1" min="0.1" max="${d.available_quantity}" value="${Math.min(10, d.available_quantity)}" required></div>
            <div class="f"><label for="ordDeliv">Delivery Location</label><input id="ordDeliv" placeholder="Plant / hub address"></div>
            <p class="err" id="ordErr"></p>
            <button type="submit" class="btn dark" style="width:100%">Submit Purchase Request</button>
          </form>`
        : `<button type="button" class="btn dark" id="loginToOrderBtn" style="width:100%">${state.user ? "Switch to Industry Buyer account to order" : "Sign in as Industry Buyer to Order"}</button>`
    }
  `);

  if ($("#loginToOrderBtn")) {
    $("#loginToOrderBtn").onclick = () => openAuthModal("login", "industry");
  }
  if ($("#placeOrderForm")) {
    $("#placeOrderForm").onsubmit = async ev => {
      ev.preventDefault();
      try {
        const qty = parseFloat($("#ordQty").value);
        const order = await api("/orders", {
          method: "POST",
          body: JSON.stringify({
            items: [{ listing_id: d.id, quantity_tonnes: qty }],
            delivery_location: $("#ordDeliv").value.trim() || null,
          }),
        });
        closeModal();
        toast(`Order ${order.order_code} submitted (${order.status})!`);
        await Promise.all([loadMarketplaceData(), refreshUserContext()]);
      } catch (err) {
        $("#ordErr").textContent = err.message;
      }
    };
  }
}

/* ==================== AI RESIDUE IMAGE IDENTIFICATION ==================== */
$("#file").onchange = async e => {
  const f = e.target.files[0];
  if (!f) return;
  if (!f.type.startsWith("image/")) {
    $("#aiOut").innerHTML = '<p class="err">Please choose a valid image file (JPG, PNG, WebP).</p>';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    $("#dt").innerHTML = `<img src="${reader.result}" alt="Uploaded residue photo">`;
  };
  reader.readAsDataURL(f);

  $("#aiOut").innerHTML = `<div class="res">Analysing residue image…</div>`;
  try {
    const fd = new FormData();
    fd.append("file", f);
    const res = await api("/residues/identify-image?save_upload=true", {
      method: "POST",
      body: fd,
    });
    state.lastAiUpload = res;
    $("#aiOut").innerHTML = `
      <div class="res">
        <span class="demo">${esc(res.analysis_mode)} · Confidence ${Math.round((res.confidence || 0) * 100)}%</span>
        <b>Identified: ${esc(res.identified_residue_type)}</b>
        <span>Estimated quality: ${esc(res.estimated_quality_grade)} (${res.estimated_moisture_percent}% moisture)</span>
        <span>Uses: ${esc(res.suggested_uses)}</span>
        <small style="color:var(--muted)">${esc(res.disclaimer)}</small>
        <button type="button" class="btn dark btn-sm" id="useAiToListBtn" style="margin-top:6px">List This Residue</button>
      </div>
    `;
    $("#useAiToListBtn").onclick = () => {
      if (!state.user) {
        openAuthModal("register", "farmer");
        return;
      }
      openCreateListingModal(res);
    };
    toast(`AI identified: ${res.identified_residue_type}`);
  } catch (err) {
    $("#aiOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
};

/* ==================== LIVE BACKEND PRICE ESTIMATOR ==================== */
async function estimatePrice() {
  const n = +($("#eq").value || 0);
  if (!(n > 0)) {
    $("#eo").innerHTML = '<p class="err">Enter a quantity above zero.</p>';
    return;
  }
  const rtId = +($("#er").value || 0);
  if (!rtId) return;
  const unit = +$("#eu").value === 0.001 ? "kg" : "tonnes";
  const mult = +$("#ek").value;
  const grade = mult > 1.0 ? "premium" : mult < 1.0 ? "basic" : "standard";
  const district = $("#el").value || "Nashik";
  try {
    const res = await api("/residues/estimate-price", {
      method: "POST",
      body: JSON.stringify({
        residue_type_id: rtId,
        quantity: n,
        unit,
        quality_grade: grade,
        district,
      }),
    });
    const html = `
      <div class="row"><span>Gross value (${res.quantity_tonnes} t @ ${inr(res.effective_rate_per_tonne)}/t)</span><b>${inr(res.gross_value)}</b></div>
      <div class="row"><span>Transport (~${res.distance_km} km)</span><span>− ${inr(res.transport_cost)}</span></div>
      <div class="row"><span>Service commission (${Math.round(res.rules_applied.commission_rate * 100)}%)</span><span>− ${inr(res.service_commission)}</span></div>
      <div class="row"><span>Handling charges (${Math.round(res.rules_applied.handling_rate * 100)}%)</span><span>− ${inr(res.handling_charges)}</span></div>
      <div class="row t"><span>Estimated farmer earnings</span><span>${inr(res.net_farmer_payout)}</span></div>
    `;
    $("#eo").innerHTML = html;
    if ($("#livePricingRows")) $("#livePricingRows").innerHTML = html;
  } catch (err) {
    $("#eo").innerHTML = `<p class="err">${esc(err.message)}</p>`;
  }
}
["#er", "#eq", "#eu", "#el", "#ek"].forEach(s => ($(s).oninput = estimatePrice));

/* ==================== TRACKER & PICKUP SCHEDULING ==================== */
const TRACKER_STAGES = [
  { key: "requested", label: "Requested" },
  { key: "accepted", label: "Accepted" },
  { key: "pickup_scheduled", label: "Pickup" },
  { key: "in_transit", label: "In Transit" },
  { key: "completed", label: "Paid & Done" },
];

function renderOrderTracker() {
  const latest = state.orders[0];
  let idx = 0;
  let msg = "Sign in or place a purchase request to track live orders.";
  if (latest) {
    const map = {
      requested: 0,
      pending_verification: 0,
      accepted: 1,
      pickup_scheduled: 2,
      in_transit: 3,
      delivered: 4,
      completed: 4,
    };
    idx = map[latest.status] ?? 0;
    msg = `Order ${latest.order_code}: ${latest.status.replace(/_/g, " ")} · Payment: ${latest.payment_status}`;
  }
  $("#trk").innerHTML = TRACKER_STAGES.map(
    (s, i) => `<div class="${i < idx ? "done" : i === idx && latest ? "cur" : ""}">${i < idx ? "✓ " : ""}${s.label}</div>`
  ).join("");
  $("#trkMsg").textContent = msg;
}

$("#adv").onclick = () => {
  if (!state.user) return openAuthModal("login");
  state.activeWsTab = "orders";
  renderWorkspaceShell();
  $("#workspace").scrollIntoView({ behavior: "smooth" });
};

$("#sched").onclick = () => {
  if (!state.user) return openAuthModal("login");
  const eligible = state.orders.filter(o =>
    ["accepted", "requested", "pending_verification"].includes(o.status)
  );
  if (!eligible.length) {
    toast("No eligible orders awaiting pickup scheduling.");
    return;
  }
  modal(`
    <h3>Schedule Pickup</h3>
    <form id="schedForm">
      <div class="f"><label for="pkOrder">Order</label><select id="pkOrder">${eligible.map(o => `<option value="${o.id}">${esc(o.order_code)} (${o.total_quantity_tonnes} t)</option>`).join("")}</select></div>
      <div class="f"><label for="pd">Pickup Date</label><input type="date" id="pd" required></div>
      <div class="f"><label for="ps">Slot</label><select id="ps"><option>Morning</option><option>Afternoon</option><option>Evening</option></select></div>
      <div class="f"><label for="ploc">Collection Location (optional)</label><input id="ploc" placeholder="Village collection point"></div>
      <p class="err" id="pe"></p>
      <button type="submit" class="btn dark" style="width:100%">Confirm Pickup Schedule</button>
    </form>
  `);
  $("#schedForm").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const pk = await api("/pickups", {
        method: "POST",
        body: JSON.stringify({
          order_id: +$("#pkOrder").value,
          scheduled_date: $("#pd").value,
          scheduled_slot: $("#ps").value,
          collection_location: $("#ploc").value.trim() || null,
        }),
      });
      closeModal();
      toast(`Pickup ${pk.pickup_code} scheduled!`);
      await refreshUserContext();
    } catch (err) {
      $("#pe").textContent = err.message;
    }
  };
};

/* ==================== FARMER PASS CARD & LOOKUP ==================== */
function resetFarmerPassCard() {
  $("#passBadge").textContent = "FARMER PASS";
  $("#passName").textContent = "Sign in to load";
  $("#passReg").textContent = "KK-PASS";
  $("#passVillage").textContent = "—";
  $("#passStatus").textContent = "Register or lookup";
  $("#passQrBox").innerHTML = "<i></i>".repeat(36);
}

async function loadFarmerPassCard() {
  if (!state.user || state.user.role !== "farmer") return;
  try {
    const p = await api("/farmer-pass/me");
    $("#passBadge").textContent = p.verification_status.toUpperCase();
    $("#passName").textContent = p.farmer_name;
    $("#passReg").textContent = p.pass_id;
    $("#passVillage").textContent = `${p.village}, ${p.district}`;
    $("#passStatus").textContent = p.registration_status;
    $("#passQrBox").innerHTML = `<img src="${p.qr_image_data_url}" alt="QR for ${esc(p.pass_id)}">`;
    return p;
  } catch {
    resetFarmerPassCard();
  }
}

$("#viewPass").onclick = async () => {
  if (!state.user) return openAuthModal("login", "farmer");
  if (state.user.role === "farmer") {
    const p = await loadFarmerPassCard();
    if (!p) return;
    renderFarmerPassModal(p);
    return;
  }
  if (["agent", "admin"].includes(state.user.role)) {
    modal(`
      <h3>Lookup Farmer Pass</h3>
      <form id="passLookupForm" style="display:flex;gap:8px;margin-bottom:14px">
        <input id="passQuery" placeholder="Enter Pass ID (e.g. KK-2026-0001) or phone" required>
        <button type="submit" class="btn dark">Search</button>
      </form>
      <div id="passLookupOut"></div>
    `);
    $("#passLookupForm").onsubmit = async ev => {
      ev.preventDefault();
      try {
        const q = encodeURIComponent($("#passQuery").value.trim());
        const hits = await api(`/farmer-pass/search?q=${q}`);
        if (!hits.length) {
          $("#passLookupOut").innerHTML = "<p>No matching Farmer Pass found.</p>";
          return;
        }
        $("#passLookupOut").innerHTML = hits
          .map(
            h => `<div class="row"><span><b>${esc(h.pass_id)}</b> · ${esc(h.farmer_name)} (${esc(h.village)})</span><button type="button" class="btn dark btn-sm" data-open-pass="${esc(h.pass_id)}">Open Pass</button></div>`
          )
          .join("");
        $$("#passLookupOut [data-open-pass]").forEach(btn => {
          btn.onclick = async () => {
            const p = await api(`/farmer-pass/${encodeURIComponent(btn.dataset.openPass)}`);
            renderFarmerPassModal(p);
          };
        });
      } catch (err) {
        $("#passLookupOut").innerHTML = `<p class="err">${esc(err.message)}</p>`;
      }
    };
  } else {
    toast("Farmer Pass is available for Farmers, Village Agents, and Admins.");
  }
};

function renderFarmerPassModal(p) {
  modal(
    `
    <div class="pass" style="margin:0 auto 16px">
      <div class="demo">${esc(p.verification_status.toUpperCase())}</div>
      <h3>KhetKosh Farmer Pass</h3>
      <dl>
        <dt>Name</dt><dd>${esc(p.farmer_name)}</dd>
        <dt>Pass ID</dt><dd>${esc(p.pass_id)}</dd>
        <dt>Village</dt><dd>${esc(p.village)}, ${esc(p.district)}, ${esc(p.state)}</dd>
        <dt>Phone</dt><dd>${esc(p.phone)}</dd>
        <dt>FPO</dt><dd>${esc(p.fpo_or_cooperative || "Independent")}</dd>
      </dl>
      <div class="qr"><img src="${p.qr_image_data_url}" alt="Farmer Pass QR"></div>
    </div>
    <div class="two">
      <div><h4>Residue Listings (${p.residue_listings.length})</h4>${p.residue_listings.slice(0, 5).map(l => `<div class="row"><span>${esc(l.listing_code)} · ${esc(l.residue_type)} (${l.available_quantity} t)</span><span class="chip c2">${esc(l.verification_status)}</span></div>`).join("") || "<p>No listings yet.</p>"}</div>
      <div><h4>Orders &amp; Transactions</h4>${p.transaction_history.slice(0, 5).map(t => `<div class="row"><span>${esc(t.transaction_code)} · ${inr(t.total_amount)}</span><span class="chip c3">${esc(t.payment_status)}</span></div>`).join("") || "<p>No transactions yet.</p>"}</div>
    </div>
    `,
    true
  );
}

/* ==================== VOICE AI & IVR CONSOLE ==================== */
async function loadProviderStatus() {
  try {
    const s = await api("/calls/provider-status");
    state.providerStatus = s;
    const badge = $("#telStatusBadge");
    if (badge) {
      badge.textContent = s.telephony.configured
        ? `TELEPHONY LIVE (${s.telephony.provider.toUpperCase()})`
        : "VOICE AI PIPELINE · TELEPHONY KEYS NOT SET";
    }
    if ($("#helplineBtn") && s.telephony.helpline_number) {
      $("#helplineBtn").href = `tel:${s.telephony.helpline_number}`;
    }
    if ($("#footerHelpline") && s.telephony.helpline_number) {
      $("#footerHelpline").innerHTML = `Helpline: ${esc(s.telephony.helpline_number)}<br>Email: support@khetkosh.in`;
    }
  } catch {
    // ignore if backend down
  }
}

async function ensureVoiceSession() {
  if (state.voiceCallId) return state.voiceCallId;
  const phone = (state.user && state.user.phone) || "9810000001";
  const call = await api("/calls/inbound/session", {
    method: "POST",
    body: JSON.stringify({
      phone_number: phone,
      language: state.voiceLang,
      consent_obtained: true,
    }),
  });
  state.voiceCallId = call.id;
  const lastMsg = call.transcripts[call.transcripts.length - 1];
  $("#scr").textContent = "🤖 " + (lastMsg ? lastMsg.utterance_text : "Connected to KhetKosh AI.");
  return call.id;
}

async function sendVoiceTurn({ speech_text = null, dtmf_digit = null }) {
  try {
    $("#scr").textContent = "🤖 Processing…";
    const callId = await ensureVoiceSession();
    const res = await api(`/calls/${callId}/turn`, {
      method: "POST",
      body: JSON.stringify({ speech_text, dtmf_digit, language: state.voiceLang }),
    });
    let txt = `🤖 ${res.ai_reply}`;
    if (res.draft_listing_id) {
      txt += `\n\n✅ Draft Listing #${res.draft_listing_id} saved (pending verification).`;
      loadMarketplaceData();
    }
    $("#scr").textContent = txt;
  } catch (err) {
    $("#scr").textContent = `⚠️ ${err.message}`;
  }
}

$("#lang").onclick = e => {
  const b = e.target.closest("button");
  if (!b) return;
  state.voiceLang = b.dataset.l;
  state.voiceCallId = null;
  $$("#lang button").forEach(x => x.classList.toggle("on", x === b));
  ensureVoiceSession().catch(() => {});
};

$("#keys").innerHTML = [1, 2, 3, 4, 5, 6, 7, 8, 9, "*", 0, "#"]
  .map(k => `<button type="button">${k}</button>`)
  .join("");
$("#keys").onclick = e => {
  const b = e.target.closest("button");
  if (!b) return;
  sendVoiceTurn({ dtmf_digit: b.textContent });
};
$("#voiceSendBtn").onclick = () => {
  const val = $("#voiceUtterance").value.trim();
  if (!val) return;
  $("#voiceUtterance").value = "";
  sendVoiceTurn({ speech_text: val });
};

/* ==================== INDUSTRY REQUIREMENT & PUBLIC IMPACT ==================== */
$("#req").onclick = () => {
  if (!state.user || !["industry", "admin"].includes(state.user.role)) {
    openAuthModal("register", "industry");
    toast("Sign in or register as an Industry Buyer to post a requirement.");
    return;
  }
  openPostRequirementModal();
};

function openPostRequirementModal() {
  modal(`
    <h3>Post Purchase Requirement</h3>
    <form id="reqForm">
      <div class="f"><label for="rr">Residue Type</label><select id="rr">${state.residueTypes.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join("")}</select></div>
      <div class="f"><label for="rq">Tonnes Needed</label><input id="rq" type="number" min="1" step="0.5" required></div>
      <div class="f"><label for="rm">Max Moisture %</label><input id="rm" type="number" min="1" max="80" value="20"></div>
      <div class="f"><label for="rloc">Delivery Location</label><input id="rloc" placeholder="Factory / MIDC address"></div>
      <p class="err" id="re"></p>
      <button type="submit" class="btn dark" style="width:100%">Submit Requirement</button>
    </form>
  `);
  $("#reqForm").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const created = await api("/industries/requirements", {
        method: "POST",
        body: JSON.stringify({
          residue_type_id: +$("#rr").value,
          required_quantity_tonnes: +$("#rq").value,
          max_moisture_percent: +$("#rm").value || null,
          delivery_location: $("#rloc").value.trim() || null,
        }),
      });
      closeModal();
      toast(`Requirement #${created.id} posted! Check Smart Collective Match.`);
      await Promise.all([loadPublicImpact(), refreshUserContext()]);
    } catch (err) {
      $("#re").textContent = err.message;
    }
  };
}

async function loadPublicImpact() {
  try {
    const d = await api("/admin/public-impact");
    $("#prevOpenReq").textContent = d.open_requirements;
    $("#prevInTransit").textContent = d.orders_in_transit;
    $("#prevRecentOrders").innerHTML = (d.recent_orders || [])
      .map(
        o => `<div class="row"><span>Order ${esc(o.order_code)} (${o.total_quantity_tonnes} t)</span><span class="chip ${o.payment_status === "successful" ? "c3" : "c2"}">${esc(o.status)}</span></div>`
      )
      .join("");

    const map = [
      ["#statTonnes", d.tonnes_listed],
      ["#statFarmers", d.farmers_connected],
      ["#statBuyers", d.industrial_buyers],
      ["#statOrders", d.orders_completed],
    ];
    map.forEach(([sel, val]) => {
      const el = $(sel);
      if (el) {
        el.dataset.n = String(val);
        el.textContent = Math.round(val).toLocaleString("en-IN");
      }
    });
  } catch {
    // ignore
  }
}

function resetPaymentPreview() {
  $("#livePaymentRows").innerHTML = `<div class="row"><span>Sign in to view live order transactions</span><span class="chip c1">Escrow</span></div>`;
}

/* ==================== ROLE-BASED WORKSPACE ==================== */
$("#wsLogoutBtn").onclick = async () => {
  try {
    await api("/auth/logout", { method: "POST" });
  } catch {
    // ignore
  }
  setSession("", null);
  toast("Logged out.");
};
$("#wsProfileBtn").onclick = openProfileModal;
$("#wsRefresh").onclick = () => refreshUserContext();

function getTabsForRole(role) {
  if (role === "farmer") {
    return [
      { id: "listings", label: "My Listings" },
      { id: "pass", label: "Farmer Pass" },
      { id: "orders", label: "Orders & Pickups" },
      { id: "payments", label: "Payments" },
      { id: "notifications", label: "Notifications" },
    ];
  }
  if (role === "agent") {
    return [
      { id: "agent_farmers", label: "Register & Lookup Farmers" },
      { id: "verify_listings", label: "Verify Listings" },
      { id: "orders", label: "Orders" },
      { id: "pickups", label: "Pickups & Collection" },
      { id: "calls", label: "AI Voice Calls" },
    ];
  }
  if (role === "industry") {
    return [
      { id: "match", label: "Smart Collective Match" },
      { id: "requirements", label: "My Requirements" },
      { id: "orders", label: "My Orders" },
      { id: "payments", label: "Payments" },
      { id: "notifications", label: "Notifications" },
    ];
  }
  return [
    { id: "admin_analytics", label: "Live Analytics" },
    { id: "orders", label: "Orders & Approvals" },
    { id: "pickups", label: "Pickups & Vehicles" },
    { id: "payments", label: "Payments" },
    { id: "calls", label: "AI Calling Agent" },
    { id: "verify_listings", label: "Farmers & Listings" },
    { id: "notifications", label: "Notifications" },
  ];
}

function renderWorkspaceShell() {
  if (!state.user) return;
  const tabs = getTabsForRole(state.user.role);
  if (!tabs.some(t => t.id === state.activeWsTab)) {
    state.activeWsTab = tabs[0].id;
  }
  $("#wsTitle").textContent = `${state.user.full_name} · ${state.user.role.toUpperCase()} Workspace`;
  $("#wsSub").textContent =
    state.user.farmer_pass_id
      ? `Farmer Pass ID: ${state.user.farmer_pass_id} · Live database workspace`
      : `Connected to KhetKosh live backend`;

  $("#wsTabs").innerHTML = tabs
    .map(
      t => `<button type="button" class="btn out ${t.id === state.activeWsTab ? "on" : ""}" data-ws-tab="${t.id}">${esc(t.label)}</button>`
    )
    .join("");
  $$("#wsTabs button").forEach(b => {
    b.onclick = () => {
      state.activeWsTab = b.dataset.wsTab;
      renderWorkspaceShell();
    };
  });
  loadWorkspaceTab(state.activeWsTab);
}

async function refreshUserContext() {
  if (!state.token) return;
  try {
    state.user = await api("/auth/me");
    const [orders, pickups, payments, notifs] = await Promise.all([
      api("/orders").catch(() => []),
      api("/pickups").catch(() => []),
      api("/payments").catch(() => []),
      api("/notifications").catch(() => []),
    ]);
    state.orders = orders;
    state.pickups = pickups;
    state.payments = payments;
    state.notifications = notifs;

    renderOrderTracker();
    renderLivePaymentsPanel();
    if (state.user.role === "farmer") loadFarmerPassCard();
    updateAuthUi();
  } catch (err) {
    if (err && err.status === 401) {
      setSession("", null);
    } else if (err) {
      toast(err.message);
    }
  }
}

function renderLivePaymentsPanel() {
  if (!state.payments.length) {
    resetPaymentPreview();
    return;
  }
  $("#livePaymentRows").innerHTML = state.payments
    .slice(0, 4)
    .map(p => {
      const cls = p.payment_status === "successful" ? "c3" : p.payment_status === "processing" ? "c2" : "c1";
      return `<div class="row"><span>${esc(p.transaction_code)} · ${inr(p.total_amount)}</span><span class="chip ${cls}">${esc(p.payment_status)}</span></div>`;
    })
    .join("");
}

async function loadWorkspaceTab(tab) {
  const host = $("#wsBody");
  host.innerHTML = `<div class="panel">Loading ${esc(tab)}…</div>`;
  try {
    if (tab === "listings") await renderFarmerListingsTab(host);
    else if (tab === "pass") await renderFarmerPassTab(host);
    else if (tab === "orders") await renderOrdersTab(host);
    else if (tab === "pickups") await renderPickupsTab(host);
    else if (tab === "payments") await renderPaymentsTab(host);
    else if (tab === "notifications") await renderNotificationsTab(host);
    else if (tab === "agent_farmers") await renderAgentFarmersTab(host);
    else if (tab === "verify_listings") await renderVerifyListingsTab(host);
    else if (tab === "match") await renderIndustryMatchTab(host);
    else if (tab === "requirements") await renderIndustryRequirementsTab(host);
    else if (tab === "calls") await renderCallsTab(host);
    else if (tab === "admin_analytics") await renderAdminAnalyticsTab(host);
  } catch (err) {
    host.innerHTML = `<div class="panel"><p class="err">${esc(err.message)}</p></div>`;
  }
}

/* --- Farmer: Create/Edit/Delete Listings --- */
async function renderFarmerListingsTab(host) {
  const fid = state.user.farmer_id;
  const mine = await api(`/residues?farmer_id=${fid}&include_unavailable=true`);
  host.innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:14px">
        <h3 style="margin:0">My Residue Listings (${mine.length})</h3>
        <button type="button" class="btn dark btn-sm" id="btnNewListing">+ New Residue Listing</button>
      </div>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Code</th><th>Residue</th><th>Available / Total</th><th>Price/t</th><th>Verification</th><th>Status</th><th>Actions</th></tr></thead>
        <tbody>${mine
          .map(
            l => `<tr>
              <td><b>${esc(l.listing_code)}</b></td>
              <td>${esc(l.residue_emoji)} ${esc(l.residue_type_name)}<br><small>${l.moisture_percent}% · ${esc(l.quality_grade)}</small></td>
              <td>${l.available_quantity} / ${l.total_quantity} t</td>
              <td>${inr(l.estimated_price_per_tonne)}</td>
              <td><span class="chip ${l.verification_status === "verified" ? "c3" : "c1"}">${esc(l.verification_status)}</span></td>
              <td>${esc(l.availability_status)}</td>
              <td>
                <button type="button" class="btn out btn-sm" data-del-lst="${l.id}">Delete</button>
              </td>
            </tr>`
          )
          .join("") || `<tr><td colspan="7">No listings yet. Click "+ New Residue Listing" above.</td></tr>`}</tbody>
      </table></div>
    </div>
  `;
  $("#btnNewListing").onclick = () => openCreateListingModal(state.lastAiUpload);
  $$("[data-del-lst]").forEach(btn => {
    btn.onclick = async () => {
      await api(`/residues/${btn.dataset.delLst}`, { method: "DELETE" });
      toast("Listing deleted.");
      await Promise.all([loadMarketplaceData(), renderFarmerListingsTab(host)]);
    };
  });
}

function openCreateListingModal(aiPrefill = null) {
  const matchedRt = aiPrefill
    ? state.residueTypes.find(t => t.name.toLowerCase() === String(aiPrefill.identified_residue_type || "").toLowerCase())
    : null;
  modal(`
    <h3>Create Residue Listing</h3>
    <form id="newLstForm">
      ${["agent", "admin"].includes(state.user.role) ? `<div class="f"><label for="nlFarmer">Farmer ID</label><input id="nlFarmer" type="number" required placeholder="Farmer ID"></div>` : ""}
      <div class="f"><label for="nlType">Residue Type</label><select id="nlType">${state.residueTypes.map(r => `<option value="${r.id}" ${matchedRt && matchedRt.id === r.id ? "selected" : ""}>${esc(r.name)} (${inr(r.base_price_per_tonne)}/t)</option>`).join("")}</select></div>
      <div class="f"><label for="nlQty">Quantity</label><div style="display:flex;gap:8px"><input id="nlQty" type="number" step="0.1" min="0.1" required><select id="nlUnit" style="max-width:120px"><option value="tonnes">tonnes</option><option value="kg">kg</option></select></div></div>
      <div class="f"><label for="nlMoist">Moisture %</label><input id="nlMoist" type="number" step="0.5" value="${aiPrefill ? aiPrefill.estimated_moisture_percent : 14}"></div>
      <div class="f"><label for="nlGrade">Quality Grade</label><select id="nlGrade"><option value="premium">Premium</option><option value="standard" selected>Standard</option><option value="basic">Basic</option></select></div>
      <div class="f"><label for="nlStorage">Storage Condition</label><input id="nlStorage" value="Covered field stack"></div>
      <div class="f"><label for="nlImg">Upload Photo (optional)</label><input id="nlImg" type="file" accept="image/*"></div>
      <p class="err" id="nlErr"></p>
      <button type="submit" class="btn dark" style="width:100%">Submit Listing</button>
    </form>
  `);
  $("#newLstForm").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const imageUrls = aiPrefill && aiPrefill.uploaded_url ? [aiPrefill.uploaded_url] : [];
      const fileEl = $("#nlImg");
      if (fileEl && fileEl.files && fileEl.files[0]) {
        const fd = new FormData();
        fd.append("file", fileEl.files[0]);
        const up = await api("/residues/upload-image", { method: "POST", body: fd });
        imageUrls.push(up.url);
      }
      const body = {
        residue_type_id: +$("#nlType").value,
        total_quantity: +$("#nlQty").value,
        quantity_unit: $("#nlUnit").value,
        moisture_percent: +$("#nlMoist").value,
        quality_grade: $("#nlGrade").value,
        storage_condition: $("#nlStorage").value.trim(),
        image_urls: imageUrls,
        ai_identified_type: aiPrefill ? aiPrefill.identified_residue_type : null,
        ai_confidence: aiPrefill ? aiPrefill.confidence : null,
      };
      if ($("#nlFarmer")) body.farmer_id = +$("#nlFarmer").value;
      const created = await api("/residues", { method: "POST", body: JSON.stringify(body) });
      closeModal();
      toast(`Listing ${created.listing_code} created!`);
      await Promise.all([loadMarketplaceData(), refreshUserContext()]);
    } catch (err) {
      $("#nlErr").textContent = err.message;
    }
  };
}

async function renderFarmerPassTab(host) {
  const p = await api("/farmer-pass/me");
  host.innerHTML = `
    <div class="two">
      <div class="pass">
        <div class="demo">${esc(p.verification_status.toUpperCase())}</div>
        <h3>KhetKosh Farmer Pass</h3>
        <dl><dt>Name</dt><dd>${esc(p.farmer_name)}</dd><dt>Pass ID</dt><dd>${esc(p.pass_id)}</dd><dt>Village</dt><dd>${esc(p.village)}, ${esc(p.district)}</dd><dt>Status</dt><dd>${esc(p.registration_status)}</dd></dl>
        <div class="qr"><img src="${p.qr_image_data_url}" alt="QR"></div>
      </div>
      <div class="panel">
        <h3>Pass Activity Summary</h3>
        <div class="row"><span>Residue Listings</span><b>${p.residue_listings.length}</b></div>
        <div class="row"><span>Orders</span><b>${p.order_history.length}</b></div>
        <div class="row"><span>Transactions</span><b>${p.transaction_history.length}</b></div>
        <div class="row"><span>Pickups</span><b>${p.collection_status_summary.length}</b></div>
      </div>
    </div>
  `;
}

/* --- Agent: Register Offline Farmers + Search --- */
async function renderAgentFarmersTab(host) {
  const farmers = await api("/farmers");
  host.innerHTML = `
    <div class="two">
      <div class="panel">
        <h3>Register Offline Farmer (No Smartphone Needed)</h3>
        <form id="agFarmerForm">
          <div class="f"><label for="afName">Farmer Full Name</label><input id="afName" required></div>
          <div class="f"><label for="afPhone">10-digit Mobile</label><input id="afPhone" inputmode="tel" required></div>
          <div class="f"><label for="afVillage">Village</label><input id="afVillage" required></div>
          <div class="f"><label for="afDist">District</label><input id="afDist" required></div>
          <div class="f"><label for="afState">State</label><input id="afState" value="Maharashtra" required></div>
          <div class="f"><label for="afLand">Approx. Land Area (acres)</label><input id="afLand" type="number" step="0.5" value="4"></div>
          <div class="f"><label for="afFpo">FPO / Cooperative</label><input id="afFpo" placeholder="Optional"></div>
          <p class="err" id="afErr"></p>
          <button type="submit" class="btn dark" style="width:100%">Register &amp; Issue Farmer Pass</button>
        </form>
      </div>
      <div class="panel">
        <h3>Registered Farmers (${farmers.length})</h3>
        <div class="table-wrap"><table class="tbl">
          <thead><tr><th>Pass ID</th><th>Name</th><th>Village</th><th>Phone</th><th>Status</th></tr></thead>
          <tbody>${farmers
            .slice(0, 20)
            .map(
              f => `<tr><td><b>${esc(f.farmer_pass_id || "—")}</b><br><small>ID #${f.id}</small></td><td>${esc(f.full_name)}</td><td>${esc(f.village)}, ${esc(f.district)}</td><td>${esc(f.phone)}</td><td><span class="chip ${f.verification_status === "verified" ? "c3" : "c1"}">${esc(f.verification_status)}</span></td></tr>`
            )
            .join("")}</tbody>
        </table></div>
      </div>
    </div>
  `;
  $("#agFarmerForm").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const f = await api("/farmers/agent-register", {
        method: "POST",
        body: JSON.stringify({
          full_name: $("#afName").value.trim(),
          phone: $("#afPhone").value.trim(),
          village: $("#afVillage").value.trim(),
          district: $("#afDist").value.trim(),
          state: $("#afState").value.trim(),
          approximate_land_area_acres: +$("#afLand").value || null,
          fpo_or_cooperative: $("#afFpo").value.trim() || null,
          has_smartphone: false,
        }),
      });
      toast(`Registered ${f.full_name} · Pass ${f.farmer_pass_id}`);
      await renderAgentFarmersTab(host);
    } catch (err) {
      $("#afErr").textContent = err.message;
    }
  };
}

/* --- Agent & Admin: Verify Listings --- */
async function renderVerifyListingsTab(host) {
  const all = await api("/residues?include_unavailable=true");
  host.innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px">
        <h3 style="margin:0">Residue Listings Verification Queue (${all.length})</h3>
        <button type="button" class="btn dark btn-sm" id="agCreateLst">+ Create Listing for Farmer</button>
      </div>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Code</th><th>Farmer</th><th>Residue &amp; Qty</th><th>Source</th><th>Verification</th><th>Action</th></tr></thead>
        <tbody>${all
          .map(
            l => `<tr>
              <td><b>${esc(l.listing_code)}</b></td>
              <td>${esc(l.farmer_name || "")} (${esc(l.village)})</td>
              <td>${esc(l.residue_type_name)} · ${l.available_quantity} t<br><small>${l.moisture_percent}% · ${esc(l.quality_grade)}</small></td>
              <td><span class="badge-info">${esc(l.source_channel)}</span></td>
              <td><span class="chip ${l.verification_status === "verified" ? "c3" : "c1"}">${esc(l.verification_status)}</span></td>
              <td>${l.verification_status !== "verified" ? `<button type="button" class="btn dark btn-sm" data-ver-id="${l.id}">Verify &amp; Publish</button>` : "✓ Verified"}</td>
            </tr>`
          )
          .join("")}</tbody>
      </table></div>
    </div>
  `;
  $("#agCreateLst").onclick = () => openCreateListingModal();
  $$("[data-ver-id]").forEach(btn => {
    btn.onclick = async () => {
      await api(`/residues/${btn.dataset.verId}/verify`, {
        method: "POST",
        body: JSON.stringify({ verification_status: "verified" }),
      });
      toast("Listing verified!");
      await Promise.all([loadMarketplaceData(), renderVerifyListingsTab(host)]);
    };
  });
}

/* --- Industry: Smart Collective Match & Requirements --- */
async function renderIndustryMatchTab(host) {
  host.innerHTML = `
    <div class="panel">
      <h3>Smart Residue &amp; Collective Farmer Matching</h3>
      <form id="matchForm" class="filters" style="margin-bottom:14px">
        <div><label for="mType">Residue Type</label><select id="mType">${state.residueTypes.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join("")}</select></div>
        <div><label for="mQty">Required Tonnes</label><input id="mQty" type="number" min="1" value="100"></div>
        <div><label for="mMoist">Max Moisture %</label><input id="mMoist" type="number" value="20"></div>
        <div><label for="mDist">Buyer District</label><input id="mDist" value="Pune"></div>
        <div style="align-self:end"><button type="submit" class="btn dark" style="width:100%">Find Matches</button></div>
      </form>
      <div id="matchOut">Run a search above to see ranked individual and collective farmer clusters.</div>
    </div>
  `;
  const runMatch = async () => {
    const res = await api("/marketplace/match", {
      method: "POST",
      body: JSON.stringify({
        residue_type_id: +$("#mType").value,
        required_quantity_tonnes: +$("#mQty").value,
        max_moisture_percent: +$("#mMoist").value || null,
        buyer_district: $("#mDist").value.trim() || null,
      }),
    });
    const colHtml = res.collective_matches
      .map(
        (c, idx) => `
          <div class="panel" style="margin-bottom:12px;border-color:var(--gold)">
            <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px">
              <div><b>🤝 ${esc(c.cluster_label)}</b> · ${c.total_allocated_tonnes} t (${c.transport_savings_percent}% transport savings)<br><small>Est. Gross: ${inr(c.estimated_gross_value)} · Collective Transport: ${inr(c.collective_transport_cost)}</small></div>
              <button type="button" class="btn dark btn-sm" data-col-idx="${idx}">Request Collective Order</button>
            </div>
            <div style="margin-top:8px;font:.85rem system-ui">${c.participants.map(p => `${esc(p.farmer_name)} (${esc(p.village)}: ${p.allocated_quantity_tonnes} t)`).join(" + ")}</div>
          </div>
        `
      )
      .join("");
    const singleHtml = res.single_matches
      .map(
        s => `<div class="row"><span><b>${esc(s.listing_code)}</b> · ${esc(s.farmer_name)} (${esc(s.village)}, ${s.distance_km} km) · ${s.available_quantity_tonnes} t @ ${inr(s.price_per_tonne)}/t</span><span class="chip c2">Score ${s.match_score}</span></div>`
      )
      .join("");
    $("#matchOut").innerHTML = `
      <p class="badge-info">Matches require verification &amp; approval before confirmation.</p>
      <h4>Collective Clusters (${res.collective_matches.length})</h4>
      ${colHtml || "<p>No multi-farmer clusters for these filters.</p>"}
      <h4 style="margin-top:14px">Individual Matches (${res.single_matches.length})</h4>
      ${singleHtml || "<p>No single listings matched.</p>"}
    `;
    $$("[data-col-idx]").forEach(btn => {
      btn.onclick = async () => {
        const cluster = res.collective_matches[+btn.dataset.colIdx];
        const ord = await api("/orders", {
          method: "POST",
          body: JSON.stringify({
            items: cluster.participants.map(p => ({
              listing_id: p.listing_id,
              quantity_tonnes: p.allocated_quantity_tonnes,
            })),
          }),
        });
        toast(`Collective order ${ord.order_code} submitted!`);
        await Promise.all([loadMarketplaceData(), refreshUserContext()]);
      };
    });
  };
  $("#matchForm").onsubmit = async ev => {
    ev.preventDefault();
    await runMatch();
  };
  await runMatch();
}

async function renderIndustryRequirementsTab(host) {
  const reqs = await api("/industries/requirements");
  host.innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h3 style="margin:0">My Purchase Requirements (${reqs.length})</h3>
        <button type="button" class="btn dark btn-sm" id="wsNewReq">+ Post Requirement</button>
      </div>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>ID</th><th>Residue</th><th>Required / Fulfilled</th><th>Location</th><th>Status</th></tr></thead>
        <tbody>${reqs
          .map(
            r => `<tr><td>#${r.id}</td><td>${esc(r.residue_type_name)}</td><td>${r.fulfilled_quantity_tonnes} / ${r.required_quantity_tonnes} t</td><td>${esc(r.delivery_location)}</td><td><span class="chip c2">${esc(r.status)}</span></td></tr>`
          )
          .join("") || `<tr><td colspan="5">No requirements posted yet.</td></tr>`}</tbody>
      </table></div>
    </div>
  `;
  $("#wsNewReq").onclick = openPostRequirementModal;
}

/* --- Orders Tab (All Roles) --- */
async function renderOrdersTab(host) {
  const orders = await api("/orders");
  state.orders = orders;
  renderOrderTracker();
  const isStaff = ["agent", "admin"].includes(state.user.role);
  host.innerHTML = `
    <div class="panel">
      <h3>Orders (${orders.length})</h3>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Order</th><th>Buyer / Farmers</th><th>Qty &amp; Pricing</th><th>Status</th><th>Payment</th><th>Actions</th></tr></thead>
        <tbody>${orders
          .map(o => {
            const farmers = o.items.map(i => `${esc(i.farmer_name)} (${i.quantity_tonnes}t)`).join(", ");
            const canAccept =
              ["requested", "pending_verification"].includes(o.status) &&
              (isStaff || (state.user.role === "farmer" && !o.is_collective));
            const canCancel = !["completed", "cancelled", "delivered"].includes(o.status);
            return `<tr>
              <td><b>${esc(o.order_code)}</b>${o.is_collective ? '<br><span class="badge-info">Collective</span>' : ""}</td>
              <td>${esc(o.buyer_name || "")}<br><small>${farmers}</small></td>
              <td>${o.total_quantity_tonnes} t ${esc(o.residue_type_name)}<br><small>Gross ${inr(o.subtotal_amount)} · Net Farmer ${inr(o.net_farmer_payout)}</small></td>
              <td><span class="chip c2">${esc(o.status)}</span></td>
              <td><span class="chip ${o.payment_status === "successful" ? "c3" : "c1"}">${esc(o.payment_status)}</span></td>
              <td style="display:flex;gap:6px;flex-wrap:wrap">
                ${canAccept ? `<button type="button" class="btn dark btn-sm" data-ord-act="accepted" data-ord-id="${o.id}">Accept</button>` : ""}
                ${canCancel ? `<button type="button" class="btn out btn-sm" data-ord-act="cancelled" data-ord-id="${o.id}">Cancel</button>` : ""}
              </td>
            </tr>`;
          })
          .join("") || `<tr><td colspan="6">No orders found.</td></tr>`}</tbody>
      </table></div>
    </div>
  `;
  $$("[data-ord-act]").forEach(btn => {
    btn.onclick = async () => {
      await api(`/orders/${btn.dataset.ordId}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: btn.dataset.ordAct }),
      });
      toast(`Order ${btn.dataset.ordAct}!`);
      await Promise.all([loadMarketplaceData(), refreshUserContext()]);
    };
  });
}

/* --- Pickups & Vehicles Tab --- */
async function renderPickupsTab(host) {
  const pickups = await api("/pickups");
  const isStaff = ["agent", "admin"].includes(state.user.role);
  let vehicles = [];
  if (isStaff) vehicles = await api("/pickups/vehicles");

  host.innerHTML = `
    <div class="panel" style="margin-bottom:16px">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px">
        <h3 style="margin:0">Scheduled Pickups (${pickups.length})</h3>
        <button type="button" class="btn dark btn-sm" id="wsSchedBtn">+ Schedule Pickup</button>
      </div>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Code</th><th>Order &amp; Route</th><th>Date / Slot</th><th>Vehicle</th><th>Status</th>${isStaff ? "<th>Update</th>" : ""}</tr></thead>
        <tbody>${pickups
          .map(
            p => `<tr>
              <td><b>${esc(p.pickup_code)}</b>${p.is_collective_pickup ? '<br><span class="badge-info">Collective Route</span>' : ""}</td>
              <td>${esc(p.order_code)} · ${esc(p.collection_location)}<br><small>${p.farmer_stops.length} stop(s)</small></td>
              <td>${esc(p.scheduled_date)} (${esc(p.scheduled_slot)})</td>
              <td>${esc(p.vehicle_registration || "Unassigned")}<br><small>${esc(p.driver_name || "")}</small></td>
              <td><span class="chip ${p.collection_status === "delivered" ? "c3" : "c2"}">${esc(p.collection_status)}</span></td>
              ${isStaff ? `<td>
                <select data-pkp-sel="${p.id}" style="min-height:36px;padding:0 8px">
                  ${["scheduled", "en_route", "partially_collected", "collected", "delivered", "cancelled"].map(st => `<option value="${st}" ${st === p.collection_status ? "selected" : ""}>${st}</option>`).join("")}
                </select>
              </td>` : ""}
            </tr>`
          )
          .join("") || `<tr><td colspan="6">No pickups scheduled yet.</td></tr>`}</tbody>
      </table></div>
    </div>
    ${isStaff ? `
      <div class="panel">
        <h3>Fleet Vehicles (${vehicles.length})</h3>
        <form id="vehForm" class="filters" style="margin-bottom:12px">
          <div><label for="vReg">Registration</label><input id="vReg" required placeholder="MH15TR1234"></div>
          <div><label for="vType">Type</label><input id="vType" value="10-Wheeler Truck" required></div>
          <div><label for="vCap">Capacity (t)</label><input id="vCap" type="number" value="20" required></div>
          <div><label for="vDrv">Driver Name</label><input id="vDrv" required></div>
          <div><label for="vPh">Driver Phone</label><input id="vPh" required></div>
          <div style="align-self:end"><button type="submit" class="btn dark" style="width:100%">Add Vehicle</button></div>
        </form>
        <div>${vehicles.map(v => `<span class="badge-info" style="margin:4px">${esc(v.registration_number)} · ${esc(v.vehicle_type)} (${v.capacity_tonnes}t) · ${esc(v.driver_name)}</span>`).join("")}</div>
      </div>
    ` : ""}
  `;
  $("#wsSchedBtn").onclick = () => $("#sched").click();
  $$("[data-pkp-sel]").forEach(sel => {
    sel.onchange = async () => {
      await api(`/pickups/${sel.dataset.pkpSel}/status`, {
        method: "PATCH",
        body: JSON.stringify({ collection_status: sel.value }),
      });
      toast(`Pickup status -> ${sel.value}`);
      await refreshUserContext();
    };
  });
  if ($("#vehForm")) {
    $("#vehForm").onsubmit = async ev => {
      ev.preventDefault();
      await api("/pickups/vehicles", {
        method: "POST",
        body: JSON.stringify({
          registration_number: $("#vReg").value.trim(),
          vehicle_type: $("#vType").value.trim(),
          capacity_tonnes: +$("#vCap").value,
          driver_name: $("#vDrv").value.trim(),
          driver_phone: $("#vPh").value.trim(),
        }),
      });
      toast("Vehicle added.");
      await renderPickupsTab(host);
    };
  }
}

/* --- Payments Tab --- */
async function renderPaymentsTab(host) {
  const payments = await api("/payments");
  const isAdmin = state.user.role === "admin";
  host.innerHTML = `
    <div class="panel">
      <h3>Transactions &amp; Payouts (${payments.length})</h3>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Transaction</th><th>Order</th><th>Farmer</th><th>Amount</th><th>Method / Ref</th><th>Status</th>${isAdmin ? "<th>Confirm</th>" : ""}</tr></thead>
        <tbody>${payments
          .map(
            p => `<tr>
              <td><b>${esc(p.transaction_code)}</b></td>
              <td>${esc(p.order_code)}</td>
              <td>${esc(p.farmer_name)}</td>
              <td><b>${inr(p.total_amount)}</b><br><small>${inr(p.agreed_rate)}/t</small></td>
              <td>${esc(p.payment_method)}<br><small>${esc(p.payment_reference || "No ref yet")}</small></td>
              <td><span class="chip ${p.payment_status === "successful" ? "c3" : p.payment_status === "processing" ? "c2" : "c1"}">${esc(p.payment_status)}</span></td>
              ${isAdmin ? `<td>${p.payment_status !== "successful" ? `<button type="button" class="btn dark btn-sm" data-pay-confirm="${p.id}">Verify &amp; Mark Paid</button>` : "✓ Verified"}</td>` : ""}
            </tr>`
          )
          .join("") || `<tr><td colspan="7">No payment records yet.</td></tr>`}</tbody>
      </table></div>
    </div>
  `;
  $$("[data-pay-confirm]").forEach(btn => {
    btn.onclick = () => {
      modal(`
        <h3>Confirm Verified Payment</h3>
        <p style="font:.9rem system-ui;color:var(--muted)">A verified UTR / gateway reference is required before marking successful.</p>
        <form id="payConfForm">
          <div class="f"><label for="pMethod">Method</label><select id="pMethod"><option value="upi">UPI</option><option value="bank_transfer">Bank Transfer (NEFT/IMPS)</option><option value="razorpay">Razorpay</option></select></div>
          <div class="f"><label for="pRef">Payment Reference / UTR</label><input id="pRef" required placeholder="e.g. UTR202612150091"></div>
          <p class="err" id="payErr"></p>
          <button type="submit" class="btn dark" style="width:100%">Confirm Successful Payment</button>
        </form>
      `);
      $("#payConfForm").onsubmit = async ev => {
        ev.preventDefault();
        try {
          await api(`/payments/${btn.dataset.payConfirm}/status`, {
            method: "PATCH",
            body: JSON.stringify({
              payment_status: "successful",
              payment_method: $("#pMethod").value,
              payment_reference: $("#pRef").value.trim(),
              verified_confirmation: true,
            }),
          });
          closeModal();
          toast("Payment verified and confirmed!");
          await refreshUserContext();
        } catch (err) {
          $("#payErr").textContent = err.message;
        }
      };
    };
  });
}

/* --- AI Calling Agent Console (Admin / Agent) --- */
async function renderCallsTab(host) {
  const [calls, farmers, statusInfo] = await Promise.all([
    api("/calls"),
    api("/farmers"),
    api("/calls/provider-status"),
  ]);
  const telOk = statusInfo.telephony.configured;
  host.innerHTML = `
    <div class="two">
      <div class="panel">
        <h3>Initiate Outbound AI Voice Call</h3>
        <p class="badge-info">${telOk ? `Telephony Live: ${esc(statusInfo.telephony.provider)}` : "Telephony provider not configured in .env (calls log status honestly & support interactive voice turns)."}</p>
        <form id="outCallForm">
          <div class="f"><label for="ocFarmer">Select Farmer</label><select id="ocFarmer">${farmers.map(f => `<option value="${f.id}">${esc(f.full_name)} (${esc(f.phone)} · ${esc(f.village)})</option>`).join("")}</select></div>
          <div class="f"><label for="ocLang">Language</label><select id="ocLang"><option value="hi">हिन्दी (Hindi)</option><option value="en">English</option><option value="mr">मराठी (Marathi)</option></select></div>
          <div class="f"><label><input type="checkbox" id="ocConsent" checked style="width:auto;min-height:auto;margin-right:6px"> Automated call consent obtained</label></div>
          <div class="f"><label><input type="checkbox" id="ocRec" style="width:auto;min-height:auto;margin-right:6px"> Recording consent obtained</label></div>
          <p class="err" id="ocErr"></p>
          <button type="submit" class="btn dark" style="width:100%">Start AI Call</button>
        </form>
      </div>
      <div class="panel">
        <h3>AI Call Logs (${calls.length})</h3>
        <div class="table-wrap"><table class="tbl">
          <thead><tr><th>Call</th><th>Farmer</th><th>Status &amp; Extracted</th><th>Actions</th></tr></thead>
          <tbody>${calls
            .slice(0, 20)
            .map(
              c => `<tr>
                <td><b>${esc(c.call_code)}</b><br><small>${esc(c.direction)} · ${esc(c.language)}</small></td>
                <td>${esc(c.farmer_name || c.phone_number)}</td>
                <td><span class="chip ${c.call_status === "completed" ? "c3" : "c1"}">${esc(c.call_status)}</span><br><small>${esc(JSON.stringify(c.extracted_info))}</small></td>
                <td style="display:flex;gap:6px;flex-wrap:wrap">
                  <button type="button" class="btn out btn-sm" data-call-view="${c.id}">Transcript</button>
                  ${c.draft_listing_id ? `<button type="button" class="btn dark btn-sm" data-call-approve="${c.id}">Approve Draft</button>` : ""}
                  ${c.human_escalation_status === "none" ? `<button type="button" class="btn out btn-sm" data-call-esc="${c.id}">Escalate</button>` : ""}
                </td>
              </tr>`
            )
            .join("") || `<tr><td colspan="4">No calls recorded yet.</td></tr>`}</tbody>
        </table></div>
      </div>
    </div>
  `;
  $("#outCallForm").onsubmit = async ev => {
    ev.preventDefault();
    try {
      const c = await api("/calls/outbound", {
        method: "POST",
        body: JSON.stringify({
          farmer_id: +$("#ocFarmer").value,
          language: $("#ocLang").value,
          consent_obtained: $("#ocConsent").checked,
          recording_consent: $("#ocRec").checked,
        }),
      });
      toast(`Call ${c.call_code}: ${c.call_status}`);
      await renderCallsTab(host);
    } catch (err) {
      $("#ocErr").textContent = err.message;
    }
  };
  $$("[data-call-view]").forEach(btn => {
    btn.onclick = async () => {
      const c = await api(`/calls/${btn.dataset.callView}`);
      modal(
        `
        <h3>Call ${esc(c.call_code)} (${esc(c.call_status)})</h3>
        <p><small>Provider detail: ${esc(c.provider_detail || c.call_outcome || "—")}</small></p>
        <div>${c.transcripts.map(t => `<div class="row"><span><b>${esc(t.speaker.toUpperCase())}:</b> ${esc(t.utterance_text)}</span></div>`).join("")}</div>
        <form id="simTurnForm" style="margin-top:12px;display:flex;gap:8px">
          <input id="simTurnInput" placeholder="Simulate farmer reply (e.g. '2 tonnes paddy straw')" required>
          <button type="submit" class="btn dark">Send Turn</button>
        </form>
        `,
        true
      );
      $("#simTurnForm").onsubmit = async ev => {
        ev.preventDefault();
        await api(`/calls/${c.id}/turn`, {
          method: "POST",
          body: JSON.stringify({ speech_text: $("#simTurnInput").value.trim() }),
        });
        btn.click();
        await loadMarketplaceData();
      };
    };
  });
  $$("[data-call-approve]").forEach(btn => {
    btn.onclick = async () => {
      await api(`/calls/${btn.dataset.callApprove}/review-listing`, {
        method: "POST",
        body: JSON.stringify({ decision: "approve" }),
      });
      toast("AI draft listing approved and published!");
      await Promise.all([loadMarketplaceData(), renderCallsTab(host)]);
    };
  });
  $$("[data-call-esc]").forEach(btn => {
    btn.onclick = async () => {
      await api(`/calls/${btn.dataset.callEsc}/escalate`, {
        method: "POST",
        body: JSON.stringify({ note: "Escalated from console" }),
      });
      toast("Call escalated to human village agent.");
      await renderCallsTab(host);
    };
  });
}

/* --- Admin Live Analytics Tab --- */
async function renderAdminAnalyticsTab(host) {
  const a = await api("/admin/analytics");
  host.innerHTML = `
    <div class="kpi-grid">
      <div class="kpi"><small>Registered Farmers</small><b>${a.total_registered_farmers}</b></div>
      <div class="kpi"><small>Registered Industries</small><b>${a.total_registered_industries}</b></div>
      <div class="kpi"><small>Residue Listings</small><b>${a.total_residue_listings}</b></div>
      <div class="kpi"><small>Available Tonnes</small><b>${a.total_available_residue_tonnes} t</b></div>
      <div class="kpi"><small>Active / Completed Orders</small><b>${a.total_active_orders} / ${a.completed_orders}</b></div>
      <div class="kpi"><small>Pending / Done Pickups</small><b>${a.pending_pickups} / ${a.completed_pickups}</b></div>
      <div class="kpi"><small>Pending Payments</small><b>${a.pending_payments} (${inr(a.pending_payments_amount)})</b></div>
      <div class="kpi"><small>Completed Txns</small><b>${a.completed_transactions} (${inr(a.completed_transactions_amount)})</b></div>
      <div class="kpi"><small>AI Calls (Total / OK / Fail)</small><b>${a.total_ai_calls} (${a.successful_calls}/${a.failed_calls})</b></div>
    </div>
    <div class="panel">
      <h3>Village-wise Residue Availability</h3>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Village</th><th>District</th><th>State</th><th>Listings</th><th>Available Tonnes</th></tr></thead>
        <tbody>${a.village_wise_residue_availability
          .map(
            v => `<tr><td><b>${esc(v.village)}</b></td><td>${esc(v.district)}</td><td>${esc(v.state)}</td><td>${v.listing_count}</td><td>${v.available_tonnes} t</td></tr>`
          )
          .join("") || `<tr><td colspan="5">No village availability data yet.</td></tr>`}</tbody>
      </table></div>
    </div>
  `;
}

/* --- Notifications Tab --- */
async function renderNotificationsTab(host) {
  const items = await api("/notifications");
  host.innerHTML = `
    <div class="panel">
      <h3>Notifications (${items.length})</h3>
      ${items
        .map(
          n => `<div class="row"><span><b>${esc(n.title)}</b> (${esc(n.channel)})<br><small>${esc(n.message)}</small></span><button type="button" class="btn out btn-sm" data-read-notif="${n.id}">${n.is_read ? "Read ✓" : "Mark Read"}</button></div>`
        )
        .join("") || "<p>No notifications yet.</p>"}
    </div>
  `;
  $$("[data-read-notif]").forEach(btn => {
    btn.onclick = async () => {
      await api(`/notifications/${btn.dataset.readNotif}/read`, { method: "PATCH" });
      await renderNotificationsTab(host);
    };
  });
}

/* ==================== INITIALIZATION ==================== */
(async function init() {
  resetFarmerPassCard();
  await Promise.all([loadMarketplaceData(), loadPublicImpact(), loadProviderStatus()]);
  if (state.token) {
    await refreshUserContext();
  } else {
    renderOrderTracker();
    ensureVoiceSession().catch(() => {
      $("#scr").textContent = "🤖 Welcome to KhetKosh Voice AI. Choose a language or tap 1–4.";
    });
  }
})();

/* Scroll reveal (preserved from original UI) */
(function () {
  var els = [].slice.call(
    document.querySelectorAll(
      "section h2,section .sub,.tabs,.filters,.step,.panel,.pass,.phone,.stats>div,details,.trk,.row,footer .fg>div"
    )
  );
  if (!("IntersectionObserver" in window)) return;
  var io = new IntersectionObserver(
    function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting) {
          e.target.classList.add("in");
          io.unobserve(e.target);
        }
      });
    },
    { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
  );
  els.forEach(function (el, i) {
    el.classList.add("reveal");
    el.style.setProperty("--d", (i % 4) * 0.08 + "s");
    io.observe(el);
  });
})();
