/* PipFable — Login / signup page (login.html).
   ?mode=signup preselects signup · ?mode=admin shows owner login ·
   ?next=<page> returns there after login. */
"use strict";

const _q = new URLSearchParams(location.search);
let AUTH_MODE = _q.get("mode") === "signup" ? "signup" : "login";
const NEXT = (() => {
  const n = _q.get("next") || "";
  return /^[a-z]+\.html$/.test(n) && n !== "login.html" ? n : "dashboard.html";
})();
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function setAuthMode(mode) {
  AUTH_MODE = mode;
  $("auth-admin").classList.add("hidden");
  $("auth-player").classList.remove("hidden");
  document.querySelectorAll("[data-authtab]").forEach((b) =>
    b.classList.toggle("active", b.dataset.authtab === mode));
  $("auth-sub").textContent = mode === "signup"
    ? "Forge a new hero. XP, trades & badges save to your account."
    : "Welcome back, hero. Your quest awaits.";
  $("auth-name").placeholder = mode === "signup" ? "Your real name" : "Username or email";
  $("auth-name-lab").textContent = mode === "signup" ? "Your real name" : "Username or email";
  $("auth-name").maxLength = mode === "signup" ? 40 : 254;
  $("auth-name").setAttribute("autocomplete", mode === "signup" ? "nickname" : "username");
  $("auth-email").classList.toggle("hidden", mode !== "signup");
  $("auth-email-lab").classList.toggle("hidden", mode !== "signup");
  $("auth-pass").setAttribute("autocomplete", mode === "signup" ? "new-password" : "current-password");
  $("auth-pass2-wrap").classList.toggle("hidden", mode !== "signup");
  $("auth-pass2-lab").classList.toggle("hidden", mode !== "signup");
  $("auth-pw-rules").classList.toggle("hidden", mode !== "signup");
  $("auth-go").textContent = mode === "signup" ? "Create Hero" : "Login";
  $("auth-rules").textContent = mode === "signup"
    ? "Your real name (2–40 chars) · you'll pick a username + avatar next"
    : "Log in with your username or email.";
  $("auth-err").textContent = "";
  $("auth-forgot").classList.toggle("hidden", mode !== "login");
}

function showAdminForm() {
  $("auth-player").classList.add("hidden");
  $("auth-admin").classList.remove("hidden");
  $("auth-admin-err").textContent = "";
}

function togglePwd(btn) {
  const input = $(btn.dataset.for);
  if (!input) return;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  btn.closest(".pwd-wrap").classList.toggle("showing", show);
  btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
  btn.setAttribute("title", show ? "Hide password" : "Show password");
  input.focus({ preventScroll: true });
}

async function doAuth() {
  const name = $("auth-name").value.trim();
  const pw = $("auth-pass").value;
  let payload = { username: name, password: pw };
  if (AUTH_MODE === "signup") {
    const email = $("auth-email").value.trim();
    if (!EMAIL_RE.test(email) || email.length > 254) {
      $("auth-err").textContent = "Enter a valid email address.";
      return;
    }
    const miss = passwordIssues(pw);
    if (miss.length) {
      $("auth-err").textContent = "Password needs: " + miss.join(", ") + ".";
      return;
    }
    if (pw !== $("auth-pass2").value) {
      $("auth-err").textContent = "Passwords do not match.";
      return;
    }
    payload = { trader_name: name, email, password: pw };
  }
  try {
    const r = await post(AUTH_MODE === "signup" ? "/api/auth/signup" : "/api/auth/login", payload);
    S.user = r.username; S.session = r.token;
    localStorage.setItem("pf_user", S.user);
    localStorage.setItem("pf_session", S.session);
    if (r.need_onboarding) localStorage.setItem("pf_onboard", "1");
    window.location.href = NEXT;
  } catch (e) { $("auth-err").textContent = e.message; }
}

async function doAdminAuth() {
  try {
    const r = await post("/api/admin/login", { password: $("auth-admin-pass").value });
    sessionStorage.setItem("pf_admin", r.token);
    if (S.admin) S.admin.token = r.token;
    updateAdminNav();
    window.location.href = "admin.html";
  } catch (e) { $("auth-admin-err").textContent = e.message; }
}

$("auth-go").addEventListener("click", doAuth);
$("auth-name").addEventListener("keydown", (e) => { if (e.key === "Enter") doAuth(); });
$("auth-email").addEventListener("keydown", (e) => { if (e.key === "Enter") doAuth(); });
$("auth-pass").addEventListener("keydown", (e) => { if (e.key === "Enter") doAuth(); });
$("auth-pass2").addEventListener("keydown", (e) => { if (e.key === "Enter") doAuth(); });
document.querySelectorAll("[data-authtab]").forEach((b) =>
  b.addEventListener("click", () => { sfx.click(); setAuthMode(b.dataset.authtab); }));
document.querySelectorAll(".pwd-eye").forEach((b) =>
  b.addEventListener("click", () => { sfx.click(); togglePwd(b); }));
$("auth-admin-link").addEventListener("click", () => showAdminForm());
$("auth-back-link").addEventListener("click", () => setAuthMode("login"));
$("auth-admin-go").addEventListener("click", doAdminAuth);
$("auth-admin-pass").addEventListener("keydown", (e) => { if (e.key === "Enter") doAdminAuth(); });
$("auth-pw-rules").innerHTML = passwordRulesHTML();
wirePasswordChecklist($("auth-pass"), $("auth-pw-rules"));

window.initPage = function () {
  if (S.user) { window.location.href = NEXT; return; } // already in? go play
  if (_q.get("mode") === "admin") showAdminForm();
  else setAuthMode(AUTH_MODE);
};
