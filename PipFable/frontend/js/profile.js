/* PipFable — Hero profile (profile.html). View + edit identity. */
"use strict";

let P = null;
const avChoice = { value: "bull" };

function renderAvPicker() {
  const box = $("prof-avs");
  box.innerHTML = avatarPickerHTML(avChoice.value);
  wireAvatarPicker(box, avChoice, renderAvPicker, (m) => { $("prof-err").textContent = m; });
  $("prof-avatar").src = avatarSrc(avChoice.value);
}

async function loadProfile() {
  try {
    P = (await api("/api/profile")).profile;
  } catch (e) { $("prof-err").textContent = e.message; return; }
  $("prof-avatar").src = avatarSrc(P.avatar);
  $("prof-username").textContent = "@" + P.username;
  $("prof-trader").textContent = P.trader_name;
  $("prof-tier").textContent = `${P.tier.icon} ${P.tier.name}`;
  $("prof-tier").style.color = P.tier.color;
  $("prof-level").textContent = `Level ${P.level.level}`;
  $("prof-xp").textContent = `${P.xp} XP`;
  $("prof-since").textContent = "In the realm since " + (P.created_at || "").slice(0, 10);
  $("prof-name").value = P.trader_name;
  $("prof-uname").value = P.username;
  $("prof-email").value = P.email;
  avChoice.value = P.avatar;
  renderAvPicker();
}

async function saveProfile() {
  $("prof-err").textContent = ""; $("prof-ok").textContent = "";
  try {
    const r = await post("/api/profile/update", {
      trader_name: $("prof-name").value.trim(),
      username: $("prof-uname").value.trim(),
      email: $("prof-email").value.trim(),
      avatar: avChoice.value,
    });
    if (r.username !== S.user) {
      S.user = r.username;
      localStorage.setItem("pf_user", S.user);
    }
    await refreshCommon();
    await loadProfile();
    $("prof-ok").textContent = "✔ Profile saved.";
  } catch (e) { $("prof-err").textContent = e.message; }
}

async function savePassword() {
  $("prof-pw-err").textContent = ""; $("prof-pw-ok").textContent = "";
  const miss = passwordIssues($("pp-new").value);
  if (miss.length) {
    $("prof-pw-err").textContent = "Password needs: " + miss.join(", ") + ".";
    return;
  }
  if ($("pp-new").value !== $("pp-new2").value) {
    $("prof-pw-err").textContent = "New passwords do not match.";
    return;
  }
  try {
    await post("/api/profile/password", { current: $("pp-cur").value, new: $("pp-new").value });
    ["pp-cur", "pp-new", "pp-new2"].forEach((id) => {
      const i = $(id);
      i.value = ""; i.type = "password";
      i.closest(".pwd-wrap").classList.remove("showing");
    });
    $("prof-pw-ok").textContent = "✔ Password updated.";
  } catch (e) { $("prof-pw-err").textContent = e.message; }
}

window.initPage = async function () {
  wirePwdEyes();
  $("pp-rules").innerHTML = passwordRulesHTML();
  wirePasswordChecklist($("pp-new"), $("pp-rules"));
  await loadProfile();
  let timer = null;
  $("prof-uname").addEventListener("input", () => {
    clearTimeout(timer);
    const v = $("prof-uname").value.trim();
    $("prof-uname-msg").textContent = "";
    if (v.length < 2 || (P && v === P.username)) return;
    timer = setTimeout(async () => {
      try {
        const r = await api("/api/profile/check-username?username=" + encodeURIComponent(v));
        $("prof-uname-msg").textContent = r.available ? "✔ Available" : ("✖ " + (r.reason || "Taken"));
        $("prof-uname-msg").className = "small " + (r.available ? "up" : "down");
      } catch (_) { /* offline — server validates on save */ }
    }, 350);
  });
  $("prof-save").addEventListener("click", saveProfile);
  $("prof-pw-go").addEventListener("click", savePassword);
};
