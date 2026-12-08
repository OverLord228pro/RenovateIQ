const byId = (id) => document.getElementById(id);
const money = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });
const presets = {
  standard: "Спальня 4 × 3 × 2,7 м, бюджет 22 000 ₽, ламинат, двери 2 м², окна 1 м², плотность краски 1,4 кг/л",
  saving: "Спальня 4 × 3 × 2,7 м, бюджет 15 000 ₽, ламинат, можно заменить покрытие, двери 2 м², окна 1 м², плотность краски 1,4 кг/л",
  expanded: "Спальня 4 × 3 × 2,7 м, бюджет 26 000 ₽, ламинат с подложкой, двери 2 м², окна 1 м², плотность краски 1,4 кг/л, плинтус: 4/4/3/2",
};
let draft = {};
let pending;

function node(tag, text, className) {
  const item = document.createElement(tag);
  if (text) item.textContent = text;
  if (className) item.className = className;
  return item;
}

function bottom() {
  const area = byId("workspace");
  area.scrollTop = area.scrollHeight;
}

function appendMessage(role, text, style = "") {
  const article = node("article", "", "message " + role + " " + style);
  if (role === "assistant") article.append(node("div", "RenovateIQ", "speaker"));
  article.append(node("p", text));
  byId("messages").append(article);
  bottom();
  return article;
}

function section(title, rows) {
  const details = node("details");
  const list = node("ul");
  for (const row of rows) list.append(node("li", row));
  details.append(node("summary", title), list);
  return details;
}

function saveReport(report) {
  const file = new Blob([JSON.stringify(report, null, 2) + "\n"], { type: "application/json" });
  const href = URL.createObjectURL(file);
  const link = node("a");
  link.href = href;
  link.download = "renovateiq-report.json";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

function showReport(article, report) {
  const card = node("section", "", "report");
  const head = node("header", "", "report-top");
  const totals = node("div");
  totals.append(node("small", "Учтённые материалы"), node("strong", money.format(report.estimate.total)));
  const save = node("button", "Скачать JSON");
  save.type = "button";
  save.addEventListener("click", () => saveReport(report));
  head.append(totals, save);
  card.append(head);
  if (report.attempts.length > 1) {
    card.append(node("p", "Подбор покрытия снизил смету на " + money.format(report.decision.material_savings) + "."));
  }
  if (report.estimate.overrun > 0) card.append(node("p", "Перерасход " + money.format(report.estimate.overrun) + "."));
  const lines = Object.entries(report.estimate.rooms).flatMap(([name, room]) =>
    (room.estimate?.materials || []).map((item) =>
      name + " · " + item.name + " · " + item.quantity + " " + item.unit + " · " + money.format(item.total_cost)
    )
  );
  card.append(
    section("Смета", [...lines, "Вне сметы · " + report.estimate.excluded_costs.join(", ")]),
    section("Концепция", [report.concept.style, ...report.concept.rooms.map((room) =>
      room.room_name + " · стены: " + room.wall_finish.join(", ") + " · пол: " + room.floor_finish.join(", ")
    )]),
    section("График", report.schedule.tasks.map((task) =>
      task.title + " · " + task.start + " · " + task.work_dates.length + " раб. дн."
    )),
    section("Аудит", report.unresolved_risks.map((risk) =>
      risk.severity + " · " + risk.message + (risk.source ? " · " + risk.source : "")
    )),
  );
  article.append(card);
}

function setBusy(isBusy) {
  byId("send").disabled = isBusy;
  document.querySelectorAll("[data-preset]").forEach((button) => { button.disabled = isBusy; });
}

async function submit(text) {
  text = text.trim();
  if (!text || pending) return;
  const controller = new AbortController();
  pending = controller;
  setBusy(true);
  byId("intro").hidden = true;
  byId("message").value = "";
  appendMessage("user", text);
  const loading = appendMessage("assistant", "");
  const dots = node("div", "", "typing");
  dots.append(node("span", "Рассчитываю"), node("i"), node("i"), node("i"));
  loading.append(dots);
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, draft }),
      signal: controller.signal,
    });
    const data = await response.json();
    if (pending !== controller) return;
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.message || "Проверьте параметры.");
    draft = data.draft;
    loading.remove();
    const article = appendMessage("assistant", data.message);
    if (data.report) showReport(article, data.report);
    bottom();
  } catch (error) {
    if (pending === controller) {
      loading.remove();
      appendMessage("assistant", error.message || "Сервис сейчас недоступен.", "error");
    }
  } finally {
    if (pending === controller) {
      pending = undefined;
      setBusy(false);
    }
  }
}

function reset() {
  pending?.abort();
  pending = undefined;
  draft = {};
  byId("messages").replaceChildren();
  byId("intro").hidden = false;
  byId("message").value = "";
  setBusy(false);
  byId("message").focus();
}

byId("chat-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submit(byId("message").value);
});
byId("message").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    byId("chat-form").requestSubmit();
  }
});
for (const button of document.querySelectorAll("[data-preset]")) {
  button.addEventListener("click", () => submit(presets[button.dataset.preset]));
}
byId("new").addEventListener("click", reset);
byId("mobile-new").addEventListener("click", reset);
