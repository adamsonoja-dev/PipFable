/* PipFable — Password reset (reset.html).
   No ?token= → request-link mode · ?token=xxx → set-new-password mode. */
"use strict";

const _rtoken = new URLSearchParams(location.search).get("token") || "";
const _remailRe = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

window.initPage = function () {
  const has = !!_rtoken;
  $("reset-request").classList.toggle("hidden", has);
  $("reset-set").classList.toggle("hidden", !has);
  $("reset-note").textContent = has
    ? "Choose a new password for your hero."
    : "Enter your account email — we'll send a one-time reset link (expires in 30 minutes).";
};

async function doRequestReset() {
  const email = $("rs-email").value.trim();
  if (!_remailRe.test(email) || email.length > 254) {
    $("rs-err").textContent = "Enter a valid email address.";
    return;
  }
  $("rs-go").disabled = true;
  try {
    await post("/api/auth/forgot", { email });
    $("reset-request").innerHTML =
      `<p><b>📬 If that email is registered, a reset link is on its way.</b></p>` +
      `<p class="muted small">Check your inbox (and spam folder). Links expire in 30 minutes.</p>`;
    sfx.gold();
  } catch (e) {
    $("rs-err").textContent = e.message;
    $("rs-go").disabled = false;
  }
}

async function doSetPassword() {
  const pw = $("rs-pass").value;
  const miss = passwordIssues(pw);
  if (miss.length) {
    $("rs-err2").textContent = "Password needs: " + miss.join(", ") + ".";
    return;
  }
  if (pw !== $("rs-pass2").value) {
    $("rs-err2").textContent = "Passwords do not match.";
    return;
  }
  try {
    await post("/api/auth/reset", { token: _rtoken, new_password: pw });
    $("reset-set").classList.add("hidden");
    $("reset-done").classList.remove("hidden");
    sfx.win();
  } catch (e) { $("rs-err2").textContent = e.message; }
}

$("rs-go").addEventListener("click", doRequestReset);
$("rs-email").addEventListener("keydown", (e) => { if (e.key === "Enter") doRequestReset(); });
$("rs-setgo").addEventListener("click", doSetPassword);
$("rs-pass2").addEventListener("keydown", (e) => { if (e.key === "Enter") doSetPassword(); });
document.querySelectorAll(".pwd-eye").forEach((b) =>
  b.addEventListener("click", () => {
    sfx.click();
    const input = $(b.dataset.for);
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    b.closest(".pwd-wrap").classList.toggle("showing", show);
    b.setAttribute("aria-label", show ? "Hide password" : "Show password");
    input.focus({ preventScroll: true });
  }));
$("auth-pw-rules").innerHTML = passwordRulesHTML();
wirePasswordChecklist($("rs-pass"), $("auth-pw-rules"));
