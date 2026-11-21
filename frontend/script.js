// Fill the Gap: frontend (Steps 3, 9, 14-19)
// The browser never receives the correct answer before the learner answers:
// the server checks the answer and only then returns it with the explanation.

const API = "http://127.0.0.1:8000";

const TOPICS = {
  verbs: { label: "Verbs", color: "var(--verbs)" },
  articles: { label: "Articles", color: "var(--articles)" },
  prepositions: { label: "Prepositions", color: "var(--prepositions)" },
  vocabulary: { label: "Vocabulary", color: "var(--vocabulary)" },
};

const card = document.getElementById("card");
const topicSetting = document.getElementById("topic-setting");
let current = null;      // the exercise on screen
let answered = false;
let busy = false;

// ---------------------------------------------------------------------------
// Anonymous learner ID (Step 18): no registration, just a random ID
// ---------------------------------------------------------------------------

function newSessionId() {
  return "session_" + Math.random().toString(36).slice(2, 8);
}

let sessionId = null;
try { sessionId = localStorage.getItem("sessionId"); } catch (e) { /* storage not available */ }
setSession(sessionId || newSessionId());

function setSession(id) {
  sessionId = id;
  try { localStorage.setItem("sessionId", id); } catch (e) { /* ignore */ }
  document.getElementById("session-id").textContent = id;
}

document.getElementById("new-session").addEventListener("click", () => {
  setSession(newSessionId());
  showStart();
  loadLearner();
});

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

function selected(name) {
  return document.querySelector(`input[name="${name}"]:checked`).value;
}

function updateSettingsUI() {
  topicSetting.hidden = selected("mode") !== "manual";
}
document.querySelectorAll('input[name="mode"]').forEach((r) => r.addEventListener("change", updateSettingsUI));
updateSettingsUI();

document.getElementById("exercise-form").addEventListener("submit", (e) => e.preventDefault());

// ---------------------------------------------------------------------------
// Server calls
// ---------------------------------------------------------------------------

async function postJSON(path, body) {
  const response = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail));
  }
  return data;
}

function friendlyError(err) {
  if (err.message === "Failed to fetch") {
    return "The app cannot reach the backend. Start it in Terminal with: uvicorn main:app --reload";
  }
  if (err.message.includes("503") || err.message.includes("high demand")) {
    return "The AI model is busy right now. Wait a moment and try again.";
  }
  return err.message;
}

// ---------------------------------------------------------------------------
// Screens
// ---------------------------------------------------------------------------

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function showStart() {
  current = null;
  card.innerHTML = `
    <div class="start">
      <p class="start-sentence">Every exercise has one <span class="gap gap-demo">gap</span>.</p>
      <p class="start-text">Fill it in, and the app learns which areas need more practice.</p>
      <button type="button" class="primary" id="start-btn">Start practising</button>
    </div>`;
  document.getElementById("start-btn").addEventListener("click", loadExercise);
}

function showLoading() {
  card.innerHTML = "";
  const box = el("div", "loading");
  const s = el("p", "sentence");
  const gap = el("span", "gap", "....");
  s.append("Writing your next exercise ", gap);
  box.append(s, el("p", "start-text", "This takes a few seconds."));
  card.appendChild(box);
}

function showError(err) {
  card.innerHTML = "";
  const box = el("div", "error-box");
  box.appendChild(el("p", null, friendlyError(err)));
  const retry = el("button", "primary", "Try again");
  retry.type = "button";
  retry.addEventListener("click", loadExercise);
  box.appendChild(retry);
  card.appendChild(box);
}

async function loadExercise() {
  if (busy) return;
  busy = true;
  showLoading();
  try {
    let exercise, reason = null;
    if (selected("mode") === "adaptive") {
      const data = await postJSON("/next-exercise", {
        session_id: sessionId, level: selected("level"), exercise_type: selected("type"),
      });
      exercise = data.exercise;
      const score = Math.round(data.scores[data.chosen_category]);
      reason = `Chosen because ${TOPICS[data.chosen_category].label.toLowerCase()} is your weakest area right now (score ${score}).`;
    } else {
      exercise = await postJSON("/generate-exercise", {
        session_id: sessionId, level: selected("level"),
        weak_area: selected("topic"), exercise_type: selected("type"),
      });
    }
    showExercise(exercise, reason);
  } catch (err) {
    showError(err);
  } finally {
    busy = false;
  }
}

// ---------------------------------------------------------------------------
// Exercise
// ---------------------------------------------------------------------------

function showExercise(ex, reason) {
  current = ex;
  answered = false;
  card.innerHTML = "";
  const topic = TOPICS[ex.category] || { label: ex.category, color: "var(--muted)" };

  const body = el("div", "card-body");

  if (reason) {
    const why = el("p", "why");
    const dot = el("span", "why-dot");
    dot.style.background = topic.color;
    why.append(dot, el("span", null, reason));
    body.appendChild(why);
  }

  const tags = el("div", "tags");
  const t = el("span", "tag topic", topic.label);
  t.style.background = topic.color;
  tags.append(t, el("span", "tag", ex.level),
    el("span", "tag", ex.exercise_type === "multiple_choice" ? "Pick the word" : "Type the word"));
  body.appendChild(tags);

  // The sentence, with the gap drawn as a highlighter stroke
  const sentence = el("p", "sentence");
  const parts = ex.question.split("___");
  const gap = el("span", "gap", "....");
  gap.setAttribute("aria-label", "gap");
  sentence.append(parts[0], gap, parts.slice(1).join("___"));
  body.appendChild(sentence);

  const bar = el("div", "feedback");
  const text = el("p", "feedback-text");
  bar.appendChild(text);

  if (ex.exercise_type === "multiple_choice" && ex.options.length > 0) {
    const options = el("div", "options");
    ex.options.forEach((option, i) => {
      const btn = el("button", "option");
      btn.type = "button";
      btn.dataset.value = option;
      btn.append(el("span", "key", String(i + 1)), el("span", null, option));
      btn.addEventListener("click", () => answerWith(option));
      options.appendChild(btn);
    });
    body.appendChild(options);
    text.textContent = "Choose the word that fills the gap. You can also press 1 to 4.";
    const skip = el("button", "secondary", "Skip");
    skip.type = "button";
    skip.addEventListener("click", loadExercise);
    bar.appendChild(skip);
  } else {
    const row = el("div", "type-row");
    const input = el("input");
    input.type = "text";
    input.id = "answer-input";
    input.placeholder = "Type the missing word";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "Your answer");
    input.addEventListener("input", () => { gap.textContent = input.value || "...."; gap.classList.toggle("filled", !!input.value); });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") answerWith(input.value.trim()); });
    row.appendChild(input);
    body.appendChild(row);
    text.textContent = "Type the missing word, then check your answer.";
    const check = el("button", "primary", "Check");
    check.type = "button";
    check.addEventListener("click", () => answerWith(input.value.trim()));
    bar.appendChild(check);
    setTimeout(() => input.focus(), 0);
  }

  card.append(body, bar);
}

async function answerWith(given) {
  if (!current || answered || busy || !given) return;
  busy = true;
  card.querySelectorAll(".option, .type-row input, .feedback button").forEach((b) => (b.disabled = true));

  let result;
  try {
    result = await postJSON("/answer", {
      session_id: sessionId, exercise_id: current.exercise_id, given_answer: given,
    });
  } catch (err) {
    busy = false;
    card.querySelectorAll(".option, .type-row input, .feedback button").forEach((b) => (b.disabled = false));
    card.querySelector(".feedback-text").textContent = "Your answer could not be checked: " + friendlyError(err);
    return;
  }
  answered = true;
  busy = false;
  showResult(given, result);
  renderLearner(result.learner);
}

function showResult(given, result) {
  // Fill the gap
  const gap = card.querySelector(".sentence .gap");
  gap.textContent = given;
  gap.classList.add("filled", result.correct ? "correct" : "wrong");
  if (!result.correct) {
    const fix = el("span", "gap filled correct", result.correct_answer);
    gap.after(" ", fix);
  }

  // Mark the options
  card.querySelectorAll(".option").forEach((b) => {
    const v = b.dataset.value;
    if (v === result.correct_answer) b.classList.add("correct");
    else if (v === given) b.classList.add("wrong");
    else b.classList.add("faded");
  });

  // Feedback bar with Continue
  const bar = card.querySelector(".feedback");
  bar.className = "feedback " + (result.correct ? "ok" : "no");
  bar.innerHTML = "";
  const text = el("p", "feedback-text");
  const title = el("span", "feedback-title",
    result.correct ? "Correct" : `Not quite: the answer is “${result.correct_answer}”`);
  text.append(title, result.explanation);
  const next = el("button", "primary", "Continue");
  next.type = "button";
  next.addEventListener("click", loadExercise);
  bar.append(text, next);
  next.focus();
}

// Keyboard: 1-4 choose an option
document.addEventListener("keydown", (e) => {
  if (!current || answered || e.target.tagName === "INPUT") return;
  const n = Number(e.key);
  const options = card.querySelectorAll(".option");
  if (n >= 1 && n <= options.length) options[n - 1].click();
});

document.getElementById("start-btn").addEventListener("click", loadExercise);

// ---------------------------------------------------------------------------
// Progress panel (learner model, Steps 14-16)
// ---------------------------------------------------------------------------

async function loadLearner() {
  try {
    const response = await fetch(`${API}/learner/${sessionId}`);
    if (response.ok) renderLearner(await response.json());
  } catch (err) {
    document.getElementById("progress-intro").textContent =
      "Your progress appears here once the backend is running.";
  }
}

function renderLearner(summary) {
  if (summary.alpha !== undefined) document.getElementById("alpha").textContent = summary.alpha;

  const total = Object.values(summary.attempts).reduce((a, b) => a + b, 0);
  document.getElementById("progress-intro").textContent = total === 0
    ? "Scores show your recent accuracy in each area. Everyone starts at 50."
    : `${total} ${total === 1 ? "answer" : "answers"} so far. Scores show your recent accuracy in each area.`;

  const list = document.getElementById("skills");
  list.innerHTML = "";
  Object.entries(summary.scores).forEach(([category, score]) => {
    const topic = TOPICS[category];
    const li = el("li");
    const head = el("div", "skill-head");
    const name = el("span", "skill-name");
    const dot = el("span", "skill-dot");
    dot.style.background = topic.color;
    name.append(dot, topic.label);
    if (category === summary.weakest && total > 0) name.appendChild(el("span", "focus-badge", "Focus"));
    head.append(name, el("span", "skill-score", String(Math.round(score))));
    const meter = el("div", "meter");
    meter.setAttribute("role", "meter");
    meter.setAttribute("aria-valuemin", "0");
    meter.setAttribute("aria-valuemax", "100");
    meter.setAttribute("aria-valuenow", String(Math.round(score)));
    meter.setAttribute("aria-label", topic.label);
    const fill = el("span");
    fill.style.width = score + "%";
    fill.style.background = topic.color;
    meter.appendChild(fill);
    li.append(head, meter);
    list.appendChild(li);
  });

  const history = document.getElementById("history");
  history.innerHTML = "";
  if (summary.history.length === 0) {
    history.appendChild(el("li", "empty", "No answers yet."));
    return;
  }
  summary.history.slice().reverse().slice(0, 8).forEach((h) => {
    const li = el("li");
    li.append(
      el("span", "mark " + (h.correct ? "ok" : "no"), h.correct ? "✓" : "✗"),
      el("span", null, `${TOPICS[h.category].label}: “${h.given_answer}”`),
      el("span", "delta", `${Math.round(h.score_before)} → ${Math.round(h.score_after)}`),
    );
    history.appendChild(li);
  });
}

loadLearner();
