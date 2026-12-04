/* PipFable — Quizzes page (quizzes.html). One question at a time, instant feedback. */
"use strict";

async function renderQuizMenu() {
  if (!S.data) return;
  if (!S.quizzes.length) S.quizzes = (await api("/api/quizzes")).quizzes;
  $("quiz-runner").classList.add("hidden");
  const menu = $("quiz-menu"); menu.classList.remove("hidden");
  const best = S.data.quiz_best || {};
  menu.innerHTML = S.quizzes.map((q) => `
    <div class="card quiz-card">
      <div class="qicon">${q.icon}</div>
      <h3>${esc(q.title)}</h3><p class="muted">${esc(q.desc)}</p>
      <p>${best[q.id] != null ? `Best: <b>${best[q.id]}/${q.count}</b> ${best[q.id] === q.count ? "👑" : ""}` : `<span class="muted">Not attempted</span>`}</p>
      <button class="btn primary" data-quiz="${q.id}">Start Trial</button>
    </div>`).join("");
  document.querySelectorAll("[data-quiz]").forEach((el) =>
    el.addEventListener("click", () => startQuiz(el.dataset.quiz)));
}

function startQuiz(id) {
  const def = S.quizzes.find((q) => q.id === id); if (!def) return;
  S.quiz = {id, idx: 0, answers: new Array(def.questions.length).fill(null), def, locked: false, results: null};
  $("quiz-menu").classList.add("hidden");
  $("quiz-runner").classList.remove("hidden");
  $("quiz-title").textContent = `${def.icon} ${def.title}`;
  renderQuizQ();
}

async function renderQuizQ() {
  const Q = S.quiz, q = Q.def.questions[Q.idx];
  $("quiz-progress").style.width = (Q.idx / Q.def.questions.length * 100) + "%";
  const box = $("quiz-qbox");
  box.innerHTML = `<p class="muted">Question ${Q.idx + 1} / ${Q.def.questions.length}</p>
    <h3>${esc(q.q)}</h3>
    <div>${q.options.map((o, i) => `<button class="q-opt" data-opt="${i}"><b>${"ABCD"[i]}.</b> ${esc(o)}</button>`).join("")}</div>
    <div id="quiz-why"></div>
    <button id="quiz-next" class="btn primary hidden" style="margin-top:12px">${Q.idx + 1 === Q.def.questions.length ? "Finish Trial" : "Next ➜"}</button>`;
  Q.locked = false;
  box.querySelectorAll("[data-opt]").forEach((b) =>
    b.addEventListener("click", () => answerQuiz(parseInt(b.dataset.opt))));
  $("quiz-next").addEventListener("click", async () => {
    if (Q.idx + 1 === Q.def.questions.length) await finishQuiz();
    else { Q.idx++; renderQuizQ(); }
  });
}

async function answerQuiz(pick) {
  const Q = S.quiz; if (Q.locked) return; Q.locked = true;
  Q.answers[Q.idx] = pick;
  // Instant feedback: the server grades this sheet as a dry-run preview
  // (no DB writes, no XP), so answers stay verified honestly server-side.
  try {
    const sheet = Q.answers.map((a) => (a == null ? -1 : a));
    const r = await post("/api/quiz/submit", {quiz_id: Q.id, answers: sheet, preview: true});
    const d = r.detail[Q.idx];
    document.querySelectorAll("#quiz-qbox [data-opt]").forEach((b) => {
      b.disabled = true;
      const i = parseInt(b.dataset.opt);
      if (i === d.correct) b.classList.add("right");
      else if (i === pick) b.classList.add("wrong");
    });
    $("quiz-why").innerHTML = `<div class="q-why">${d.is_correct ? "✅ <b>Correct!</b>" : "❌ <b>Not quite.</b>"} ${esc(d.why)}</div>`;
    d.is_correct ? sfx.win() : sfx.lose();
    $("quiz-next").classList.remove("hidden");
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); Q.locked = false; }
}

async function finishQuiz() {
  const Q = S.quiz;
  try {
    const r = await post("/api/quiz/submit", {quiz_id: Q.id, answers: Q.answers});
    $("quiz-progress").style.width = "100%";
    const perfect = r.score === r.total;
    $("quiz-qbox").innerHTML = `<div style="text-align:center;padding:20px">
      <div style="font-size:3.5em">${perfect ? "👑" : r.score >= 3 ? "🎉" : "💪"}</div>
      <h3>Score: ${r.score} / ${r.total}</h3>
      <p class="muted">${perfect ? "FLAWLESS VICTORY! Mastery badge progress updated." : r.score >= 3 ? "Strong run, hero. Review the lore and retry for 5/5!" : "Every legend starts somewhere — hit the Academy and retry!"}</p>
      <p>✨ +${r.xp_earned} XP</p>
      <button class="btn primary" id="quiz-retry">↻ Retry Trial</button>
      <button class="btn ghost" id="quiz-done">All Quizzes ←</button></div>`;
    perfect ? sfx.level() : sfx.win();
    handleRewards(r);
    await refreshCommon();
    $("quiz-retry").addEventListener("click", () => startQuiz(Q.id));
    $("quiz-done").addEventListener("click", renderQuizMenu);
  } catch (e) { toast("⚠️ " + esc(e.message), "red"); }
}

$("quiz-back").addEventListener("click", renderQuizMenu);

window.initPage = function () { renderQuizMenu(); };
