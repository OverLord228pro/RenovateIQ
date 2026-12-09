const byId = (id) => document.getElementById(id);
const money = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });
const presets = {
  standard: "Спальня 4 × 3 × 2,7 м, бюджет 22 000 ₽, стиль скандинавский, ламинат без подложки и плинтусов, двери 2 м², окна 1 м², плотность краски 1,4 кг/л",
  saving: "Спальня 4 × 3 × 2,7 м, бюджет 15 000 ₽, стиль скандинавский, паркетная доска, можно заменить покрытие, без плинтусов, двери 2 м², окна 1 м², плотность краски 1,4 кг/л",
  expanded: "Спальня 4 × 3 × 2,7 м, бюджет 26 000 ₽, стиль лофт, ламинат с подложкой, двери 2 м², окна 1 м², плотность краски 1,4 кг/л, плинтус по участкам 4, 4, 3 и 2 метра",
  spoken: "Хочу спальную семь на семь высотой три метра, дверные проёмы 4 штуки по 2 метра в высоту 1 метр в длину.",
};
let draft = {};
let pending;
let conversationClosed = false;
let retryUntil = 0;
let retryTimer;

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
  if (text) article.append(copyButton("Копировать", () => text, "Копировать " + (role === "user" ? "своё сообщение" : "ответ")));
  byId("messages").append(article);
  bottom();
  return article;
}

function copyButton(label, content, accessibleLabel = label) {
  const button = node("button", label, "secondary copy");
  button.type = "button";
  button.setAttribute("aria-label", accessibleLabel);
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(content());
      button.textContent = "Скопировано";
    } catch {
      button.textContent = "Копирование недоступно";
    }
    const feedback = button.textContent;
    button.setAttribute("aria-label", feedback);
    setTimeout(() => {
      if (button.textContent === feedback) {
        button.textContent = label;
        button.setAttribute("aria-label", accessibleLabel);
      }
    }, 1900);
  });
  return button;
}

function sourceLink(url, label) {
  try {
    const target = new URL(url);
    if (target.protocol !== "https:" && target.protocol !== "http:") return "";
    const link = node("a", label);
    link.href = target.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  } catch {
    return "";
  }
}

function section(title, rows) {
  const details = node("details");
  const list = node("ul");
  for (const row of rows) {
    const item = node("li");
    item.append(row);
    list.append(item);
  }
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
  const actions = node("div", "", "report-actions");
  actions.append(save);
  head.append(totals, actions);
  card.append(head);
  if (report.decision.material_savings > 0) {
    card.append(node("p", "Подбор покрытия снизил смету на " + money.format(report.decision.material_savings) + "."));
  }
  if (report.estimate.overrun > 0) card.append(node("p", "Перерасход " + money.format(report.estimate.overrun) + "."));
  const lines = Object.entries(report.estimate.rooms).flatMap(([name, room]) =>
    (room.estimate?.materials || []).map((item) => {
      const line = node("span", name + " · " + item.name + " · " + item.quantity + " " + item.unit + " · " + money.format(item.total_cost));
      if (item.price_source) {
        line.append(" · ", sourceLink(item.price_source, "Источник цены") || item.price_source);
      }
      if (item.price_date) line.append(" · " + item.price_date);
      return line;
    })
  );
  card.append(
    section("Смета", [...lines, "Вне сметы · " + report.estimate.excluded_costs.join(", ")]),
    section("Концепция", [
      report.concept.style,
      report.concept.style_description,
      "Палитра · " + report.concept.color_palette.join(", "),
      ...report.concept.rooms.flatMap((room) => [
        room.room_name + " · стены: " + room.wall_finish.join(", ") + " · пол: " + room.floor_finish.join(", "),
        ...room.design_notes,
      ]),
    ].filter(Boolean)),
    section("График", report.schedule.tasks.map((task) =>
      task.title + " · " + task.start + " · " + task.work_dates.length + " раб. дн."
    )),
    section("Аудит", report.unresolved_risks.map((risk) =>
      risk.severity + " · " + risk.message + (risk.source ? " · " + risk.source : "")
    )),
  );
  if (report.references?.length) {
    card.append(section("Нормативные источники", report.references.map((reference) =>
      sourceLink(reference.url, reference.name),
    )));
  }
  actions.prepend(copyButton("Копировать отчёт", () => [
    "Смета · " + money.format(report.estimate.total),
    ...Array.from(card.querySelectorAll("details"), (item) => [
      item.querySelector("summary").textContent,
      ...Array.from(item.querySelectorAll("li"), (row) => row.textContent),
    ].join("\n")),
  ].join("\n\n")));
  article.append(card);
}

function addChatReminder(article) {
  article.append(node("p", "Для каждого нового запроса начните новый чат. Уточнения можно отправить здесь.", "chat-reminder"));
}

function showProvider(provider) {
  byId("provider").textContent = provider === "pollinations" ? "ИИ-разбор" : "ИИ недоступен";
}

function setBusy(isBusy) {
  byId("message").disabled = conversationClosed;
  for (const button of document.querySelectorAll("#send, [data-preset]")) {
    button.disabled = isBusy || conversationClosed || retryUntil > Date.now();
  }
}

function showRetry(seconds) {
  clearInterval(retryTimer);
  retryUntil = Date.now() + seconds * 1000;
  const notice = byId("retry-notice");
  function tick() {
    const remaining = Math.ceil((retryUntil - Date.now()) / 1000);
    notice.hidden = remaining <= 0;
    if (remaining > 0) notice.textContent = "Повторить отправку можно через " + remaining + " с.";
    else clearInterval(retryTimer);
    setBusy(Boolean(pending));
  }
  retryTimer = setInterval(tick, 1000);
  tick();
}

function closeConversation(article) {
  conversationClosed = true;
  setBusy(false);
  const action = node("button", "Начать новый чат", "secondary restart-chat");
  action.type = "button";
  action.addEventListener("click", reset);
  const panel = node("div", "", "chat-finished");
  panel.append(node("p", "Этот чат завершён. Начните новый чат, чтобы продолжить расчёты."), action);
  article.append(panel);
  action.focus({ preventScroll: true });
}

async function submit(text) {
  text = text.trim();
  if (!text || pending || conversationClosed || retryUntil > Date.now()) return;
  const controller = new AbortController();
  pending = controller;
  setBusy(true);
  byId("intro").hidden = true;
  byId("message").value = "";
  const userMessage = appendMessage("user", text);
  const loading = appendMessage("assistant", "");
  const dots = node("div", "", "typing");
  dots.append(node("span", "ИИ читает сообщение"), node("i"), node("i"), node("i"));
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
    if (!response.ok) {
      if (response.status === 429 && data.retry_after > 0) showRetry(data.retry_after);
      throw new Error(typeof data.detail === "string" ? data.detail : data.message || "Проверьте параметры.");
    }
    draft = data.draft;
    showProvider(data.provider);
    loading.remove();
    const article = appendMessage("assistant", data.message, data.status === "clarify" ? "questions" : "");
    if (data.report) showReport(article, data.report);
    if (data.materials?.length) {
      article.append(section("Карточки материалов", data.materials.map((item) => {
        const row = node("span", item.name + " · " + materialPrice(item.price));
        row.append(" · ", sourceLink(item.technical_url, "Характеристики"));
        if (item.price?.source_url) row.append(" · ", sourceLink(item.price.source_url, "Источник цены"));
        return row;
      })));
      article.lastElementChild.open = true;
    }
    if (data.conversation_closed) closeConversation(article);
    else addChatReminder(article);
    bottom();
  } catch (error) {
    if (pending === controller) {
      loading.remove();
      userMessage.remove();
      if (!byId("message").value) byId("message").value = text;
      addChatReminder(appendMessage("assistant", error.message || "Сервис сейчас недоступен.", "error"));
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
  conversationClosed = false;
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

fetch("/api/chat/config").then((response) => {
  if (!response.ok) return null;
  return response.json();
}).then((data) => {
  if (!data) return;
  if (data.provider === "pollinations") byId("cloud-note").hidden = false;
  if (pending || byId("messages").children.length) return;
  const configured = { pollinations: "ИИ-разбор", invalid: "Проверьте настройку модели" };
  if (configured[data.provider]) byId("provider").textContent = configured[data.provider];
}).catch(() => {});

let catalogData;
function materialPrice(price) {
  if (!price) return "Цена не указана";
  return money.format(price.value) + " / " + price.sale_unit +
    (price.region && price.as_of ? ` · ${price.region} · ${price.as_of}` : " · историческая цена");
}
async function showCatalog() {
  const status = byId("catalog-status");
  const results = byId("catalog-results");
  try {
    if (!catalogData) {
      status.textContent = "Загружаю каталог…";
      const response = await fetch("/api/catalog");
      if (!response.ok) throw new Error();
      catalogData = await response.json();
    }
    const terms = byId("catalog-query").value.toLocaleLowerCase("ru").trim().split(/\s+/);
    const verifiedOnly = byId("catalog-verified").checked;
    const matches = catalogData.materials.filter((item) =>
      (!verifiedOnly || item.technical_url) && terms.every((term) =>
        (item.name + " " + item.consumption.description).toLocaleLowerCase("ru").includes(term),
      ),
    );
    const sourced = catalogData.materials.filter((item) => item.technical_url).length;
    byId("catalog-source-count").textContent = `(${sourced})`;
    const available = verifiedOnly ? sourced : catalogData.catalog_size;
    status.textContent = !matches.length ? "Материалов по этому запросу нет" :
      matches.length === available ? (verifiedOnly ? `С внешними ссылками · ${available}` : `Все позиции · ${available}`) :
      `Найдено ${matches.length} из ${available}`;
    results.replaceChildren(...matches.map((item) => {
      const card = node("li", "", "material");
      const description = node("p", item.consumption.description);
      const price = item.price;
      const priceText = materialPrice(price);
      const source = sourceLink(item.technical_url, "Характеристики");
      const priceSite = sourceLink(price?.source_url, "Источник цены");
      const links = node("div", "", "material-links");
      links.append(source || (item.source ? "Исходный каталог · строка " + item.source.line + " · без внешней ссылки" : "Источник не указан"));
      if (priceSite) links.append(priceSite);
      card.append(node("h3", item.name), description, node("strong", priceText), links);
      return card;
    }));
  } catch {
    status.textContent = "Каталог сейчас недоступен. Откройте его снова, чтобы повторить.";
  }
}

byId("catalog-open").addEventListener("click", () => {
  byId("catalog").showModal();
  showCatalog();
});
byId("catalog-query").addEventListener("input", showCatalog);
byId("catalog-verified").addEventListener("change", showCatalog);
