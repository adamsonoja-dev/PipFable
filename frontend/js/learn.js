/* PipFable — Academy / lessons page (learn.html) */
"use strict";

async function renderLessons() {
  const u = S.data; if (!u) return;
  if (!S.lessons.length) S.lessons = (await api("/api/lessons")).lessons;
  const done = new Set(u.lessons_done);
  $("lesson-reader").classList.add("hidden");
  $("lesson-list").classList.remove("hidden");
  $("lesson-list").innerHTML = S.lessons.map((l) => `
    <div class="card lesson-card ${done.has(l.id) ? "done" : ""}" data-lesson="${l.id}">
      <div class="lesson-top"><span class="pill">${esc(l.tier)}</span>
        <span class="pill ${done.has(l.id) ? "green" : "gold"}">${done.has(l.id) ? "✓ Completed" : `+${l.xp} XP`}</span></div>
      <h3>${esc(l.title)}</h3><p class="muted">${esc(l.tagline)}</p>
      <p class="muted small">⏱ ${l.minutes} min read</p>
    </div>`).join("");
  document.querySelectorAll("[data-lesson]").forEach((el) =>
    el.addEventListener("click", () => openLesson(el.dataset.lesson)));
}

function openLesson(id) {
  const l = S.lessons.find((x) => x.id === id); if (!l) return;
  S.lesson.id = id;
  $("lesson-list").classList.add("hidden");
  const r = $("lesson-reader"); r.classList.remove("hidden");
  $("lesson-title").textContent = l.title;
  $("lesson-meta").textContent = `${l.tier} · ⏱ ${l.minutes} min · +${l.xp} XP`;
  $("lesson-body").innerHTML = l.body.map((p) => `<p>${esc(p)}</p>`).join("");
  $("lesson-keys").innerHTML = `<b>🗝️ Key takeaways</b>` + l.keys.map((k) => `<div>${esc(k)}</div>`).join("");
  const done = S.data.lessons_done.includes(id);
  $("lesson-complete").disabled = done;
  $("lesson-complete").textContent = done ? "✓ Already Completed" : `✅ Complete Lesson (+${l.xp} XP)`;
  window.scrollTo({top: 0, behavior: "smooth"});
}

// Static bindings (page DOM above is already parsed).
$("lesson-back").addEventListener("click", renderLessons);
$("lesson-complete").addEventListener("click", async () => {
  try {
    const r = await post("/api/lesson/complete", {lesson_id: S.lesson.id});
    if (!r.already) { sfx.win(); handleRewards(r); }
    await refreshCommon(); renderLessons();
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
});

window.initPage = function () { renderLessons(); };
