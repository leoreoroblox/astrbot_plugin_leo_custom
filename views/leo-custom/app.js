/* Native AstrBot view. Bridge is injected by the host; no credential storage. */
const $ = (id) => document.getElementById(id);
let bridge = window.AstrBotPluginView || window.AstrBotPluginPage;
let snapshot = null;
let catalog = [];
let selected = "";
let menuGroups = [];
let busy = false;
let refreshing = false;
let confirming = false;
let confirmationResolve = null;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}
function note(message, error = false) {
  $("notice").textContent = message;
  $("notice").classList.toggle("error", error);
}
function current() { return snapshot?.groups.find((group) => group.key === selected); }
function groupLabel(key) {
  const parts = key.split(":");
  const tail = parts.at(-1);
  return parts[0] === "qq_official" && parts.length >= 2 && parts.length <= 3 && /^[0-9a-f]{8,}$/i.test(tail) ? `qq_official:${tail.toUpperCase()}` : key;
}
function empty(host, message = "尚无资料。") { host.append(el("p", message, "empty")); }
function button(label, callback, className = "", mutation = true) {
  const node = el("button", label, className);
  node.type = "button";
  if (mutation) node.dataset.mutates = "true";
  node.addEventListener("click", callback);
  return node;
}
function card(title) { const node = el("article", undefined, "card"); node.append(el("h2", title)); return node; }
function row(title, description, actions = []) {
  const node = el("div", undefined, "row");
  const content = el("div"); content.append(el("strong", title));
  if (description) content.append(el("p", description));
  node.append(content);
  if (actions.length) { const group = el("div", undefined, "actions"); group.append(...actions); node.append(group); }
  return node;
}
function grid(host, ...nodes) { const wrap = el("div", undefined, "grid-two"); wrap.append(...nodes); host.replaceChildren(wrap); }
function stamp(value) { return new Date(value * 1000).toLocaleString("zh-CN"); }
function disabledState() {
  document.querySelectorAll("[data-mutates]").forEach((node) => {
    node.disabled = busy || confirming || !current() || Boolean(snapshot?.takeover_only && !node.dataset.takeover);
  });
  $("refresh").disabled = busy || confirming || refreshing || !bridge;
  $("group").disabled = busy || confirming;
}
function settleConfirmation(accepted) {
  const resolve = confirmationResolve;
  confirmationResolve = null;
  if ($("confirm-dialog").open) $("confirm-dialog").close();
  if (resolve) resolve(accepted);
}
function askConfirmation(message) {
  $("confirm-text").textContent = message;
  return new Promise((resolve) => { confirmationResolve = resolve; $("confirm-dialog").showModal(); });
}
async function operate(op, data = {}, confirmText = "") {
  if (busy || confirming || !current()) return;
  if (confirmText) {
    confirming = true; disabledState();
    let accepted;
    try { accepted = await askConfirmation(confirmText); }
    finally { confirming = false; disabledState(); }
    if (!accepted) return;
  }
  busy = true; disabledState();
  try {
    const result = await bridge.apiPost("operate", { group: selected, op, ...data });
    await refresh();
    note(result.message || "已保存。");
  } catch (error) { note(error?.message || "操作失败，请稍后再试。", true); }
  finally { busy = false; disabledState(); }
}
function field(form, label, name, type = "text", value = "", options = {}) {
  const wrap = el("label", label, options.wide ? "wide" : "");
  const input = el(type === "textarea" ? "textarea" : type === "select" ? "select" : "input");
  if (input.tagName === "INPUT") input.type = type;
  input.name = name;
  if (options.choices) for (const choice of options.choices) {
    const option = el("option", choice); option.value = choice; input.append(option);
  }
  input.value = String(value);
  if (options.maxLength) input.maxLength = options.maxLength;
  if (options.min !== undefined) input.min = String(options.min);
  if (options.max !== undefined) input.max = String(options.max);
  input.required = options.required !== false;
  wrap.append(input); form.append(wrap);
  return input;
}
function form(host, label, handler) {
  const node = el("form", undefined, "form-grid");
  const submit = el("button", label, "primary wide"); submit.type = "submit"; submit.dataset.mutates = "true";
  node.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!busy && node.reportValidity()) handler(new FormData(node));
  });
  host.append(node);
  return { node, finish: () => node.append(submit) };
}
function renderMetrics() {
  const group = current();
  const today = group?.activity.at(-1);
  const records = [
    ["功能目录条目", catalog.length || "—", "按实际路由及自动处理统计"],
    ["已识别群组", snapshot ? menuGroups.length : "—", "先在群内执行 /leo"],
    ["本群今日消息", !group ? "—" : today?.date === new Date(Date.now() + (snapshot?.timezone_offset ?? 8) * 3600000).toISOString().slice(0, 10) ? today.messages : "0", "由本插件收到的消息计算"],
    ["同步模式", snapshot?.sync || "—", snapshot ? `本次已运行 ${Math.floor(snapshot.uptime / 60)} 分钟` : "尚未加载实例资料"],
  ];
  $("metrics").replaceChildren(...records.map(([label, value, hint]) => {
    const node = el("div", undefined, "metric"); node.append(el("p", label, "muted"), el("strong", value), el("small", hint)); return node;
  }));
}
function renderOverview(group) {
  const host = $("overview");
  if (!group) { host.replaceChildren(); empty(host, "在群内执行 /leo 后刷新。若已识别群组，请确认 dashboard_users 包含你的后台登录账号。"); return; }
  const switches = card("功能开关"); const controls = el("div", undefined, "switches");
  for (const [name, enabled] of Object.entries(group.flags)) {
    const label = el("label", undefined, "switch"); const check = el("input");
    check.type = "checkbox"; check.checked = enabled; check.dataset.mutates = "true";
    check.addEventListener("change", () => { void operate("feature", { name, enabled: check.checked }); });
    label.append(el("span", name), check); controls.append(label);
  }
  switches.append(controls);
  const side = el("div", undefined, "stack"); const takeover = card("接管与维护");
  takeover.append(row("接管状态", group.takeover.active ? "接管旗标已启用" : "目前未接管"));
  const actions = el("div", undefined, "actions");
  const toggle = button(group.takeover.active ? "解除接管" : "紧急接管", () => operate("takeover", { active: !group.takeover.active }), "primary"); toggle.dataset.takeover = "true";
  const sync = button("立即同步", () => operate("sync")); sync.dataset.takeover = "true";
  actions.append(toggle, sync); takeover.append(actions);
  takeover.append(row("维护状态", group.maintenance > Date.now() / 1000 ? `预计 ${stamp(group.maintenance)} 结束` : "服务正常"));
  const maintenanceForm = form(takeover, "设置维护", (data) => operate("maintenance", { seconds: Number(data.get("seconds")) }));
  field(maintenanceForm.node, "剩余秒数（0 为解除）", "seconds", "number", 1800, { min: 0, max: 2592000 }); maintenanceForm.finish();
  const activity = card("近七日消息量"); const days = group.activity.slice(-7); const chart = el("div", undefined, "chart");
  const max = Math.max(1, ...days.map((day) => day.messages));
  for (const day of days) {
    const col = el("div", undefined, "chart-col"); const bar = el("div", undefined, "chart-bar"); bar.style.height = `${Math.max(3, day.messages / max * 88)}px`;
    col.append(el("span", day.messages), bar, el("span", day.date.slice(5))); chart.append(col);
  }
  if (days.length) activity.append(chart); else empty(activity, "收到群消息后开始统计。");
  side.append(takeover, activity); grid(host, switches, side);
}
function renderCatalog() {
  const conditions = { spam: "防刷屏开启", words: "违禁词开启", ads: "广告拦截开启", welcome: "入群欢迎开启", verify: "人机验证开启", points: "积分开启", community: "社群查询开启", game: "海龟汤开启", tools: "笔记提醒开启", poll: "投票开启", AI: "已设置可用模型", integration_url: "已设置桥接服务", delta_url: "已设置下载链接", leif_script: "已设置脚本文字", owner_password: "已设置主人密码", AstrBotConfig: "AstrBot 后台设置" };
  const query = $("search").value.trim().toLowerCase(); const category = $("category").value;
  const audience = $("audience").value;
  const filtered = catalog.filter((item) => (!audience || item.audience === audience) && (!category || item.category === category) && Object.values(item).join(" ").toLowerCase().includes(query));
  $("catalog-count").textContent = `${filtered.length} / ${catalog.length}`;
  const management = catalog.filter((item) => item.audience === "management").length;
  const interaction = catalog.filter((item) => item.audience === "interaction").length;
  $("edition").textContent = management || interaction ? `管理 ${management} · 互动 ${interaction}` : `${catalog.length} 个功能条目`;
  const nodes = filtered.map((item) => {
    const node = el("article", undefined, "feature-card"); const meta = el("div", undefined, "feature-meta");
    meta.append(el("span", item.category), el("span", `#${String(item.id).padStart(3, "0")}`, "feature-number"));
    node.append(meta, el("h3", item.name), el("code", item.command), el("p", `${item.permission} · 条件：${conditions[item.condition] || (item.condition === "workbench" ? "扩展工作台开启" : item.condition)}`, "muted"));
    if (item.description) node.append(el("p", item.description, "muted"));
    return node;
  });
  $("catalog-grid").replaceChildren(...nodes);
  if (!nodes.length) empty($("catalog-grid"), catalog.length ? "找不到符合条件的功能。" : "尚未从 AstrBot 加载功能目录。");
}
function renderModeration(group) {
  const host = $("moderation"); host.replaceChildren(); if (!group) { empty(host, "请先选择已授权的群组。"); return; }
  const settings = card("风控阈值");
  const editor = form(settings, "保存规则", (data) => operate("settings", { patch: {
    spam_window: Number(data.get("spam_window")), spam_limit: Number(data.get("spam_limit")),
    ad_daily_limit: Number(data.get("ad_daily_limit")), ad_cooldown: Number(data.get("ad_cooldown")),
    mute_seconds: Number(data.get("mute_seconds")), violation_action: data.get("violation_action"),
  } }));
  for (const [name, label, min, max] of [["spam_window", "刷屏视窗（秒）", 1, 3600], ["spam_limit", "最多消息数", 1, 1000], ["ad_daily_limit", "每日宣传额度", 0, 10000], ["ad_cooldown", "宣传冷却（秒）", 0, 2592000], ["mute_seconds", "违规禁言（秒）", 1, 2592000]]) field(editor.node, label, name, "number", group.settings[name], { min, max });
  field(editor.node, "违规处置", "violation_action", "select", group.settings.violation_action, { choices: ["none", "mute", "kick", "blacklist"] }); editor.finish();
  const words = card("违禁词与允许域名");
  const lists = form(words, "保存清单", (data) => operate("settings", { patch: {
    blocked_words: String(data.get("words")).split("\n").map((line) => line.trim()).filter(Boolean),
    allowed_domains: String(data.get("domains")).split("\n").map((line) => line.trim().toLowerCase()).filter(Boolean),
  } }));
  field(lists.node, "违禁词（每行一项）", "words", "textarea", group.settings.blocked_words.join("\n"), { wide: true, required: false });
  field(lists.node, "允许域名（精确匹配，每行一项）", "domains", "textarea", group.settings.allowed_domains.join("\n"), { wide: true, required: false }); lists.finish();
  words.append(el("p", "允许域名只豁免广告判断，仍会检查刷屏及违禁词。", "muted")); grid(host, settings, words);
}
function renderMembers(group) {
  const host = $("members"); host.replaceChildren(); if (!group) { empty(host, "请先选择群组。"); return; }
  const announcements = card("群公告");
  group.announcements.forEach((text, index) => announcements.append(row(`#${index + 1}`, text, [button("删除", () => operate("announcement_delete", { index }, "删除这则公告？"), "danger")])));
  if (!group.announcements.length) empty(announcements, "目前没有公告。");
  const add = form(announcements, "新增公告", (data) => operate("announcement_add", { text: data.get("text") }));
  field(add.node, "公告内容", "text", "textarea", "", { wide: true, maxLength: 2000 }); add.finish();
  const right = el("div", undefined, "stack"); const welcome = card("欢迎词与群规");
  const welcomeForm = form(welcome, "保存欢迎词", (data) => operate("settings", { patch: { welcome_text: data.get("text") } }));
  field(welcomeForm.node, "欢迎词（{user} 代表成员）", "text", "textarea", group.settings.welcome_text, { wide: true, maxLength: 2000 }); welcomeForm.finish();
  const rulesForm = form(welcome, "保存群规", (data) => operate("rules", { text: data.get("text") }));
  field(rulesForm.node, "本群群规", "text", "textarea", group.rules, { wide: true, maxLength: 4000 }); rulesForm.finish();
  const verify = card("待验证成员");
  for (const member of group.pending) verify.append(row(member.user, `期限 ${stamp(member.expires)}`, [button("跳过验证", () => operate("verify_skip", { user: member.user }, `跳过 ${member.user} 的验证？`))]));
  if (!group.pending.length) empty(verify, "没有待验证成员。");
  right.append(welcome, verify); grid(host, announcements, right);
  const whitelist = card("宣传白名单"); whitelist.style.marginTop = "20px";
  for (const member of group.ads) whitelist.append(row(member.user, `今日已用 ${member.used} 次 · 冷却 ${member.cooldown} 秒`, [button("移除", () => operate("whitelist", { user: member.user, allowed: false }, "移除此成员的宣传资格？"), "danger")]));
  if (!group.ads.length) empty(whitelist, "白名单为空。");
  const whitelistForm = form(whitelist, "加入白名单", (data) => operate("whitelist", { user: data.get("user"), allowed: true }));
  field(whitelistForm.node, "使用者 ID", "user", "text", "", { maxLength: 100 }); whitelistForm.finish(); host.append(whitelist);
}
function renderEvents(group) {
  const host = $("events"); host.replaceChildren(); if (!group) { empty(host, "请先选择群组。"); return; }
  const violations = card("最近风控事件");
  for (const record of [...group.violations].reverse()) violations.append(row(record.user, `${record.reason} · ${stamp(record.time)}`));
  if (!group.violations.length) empty(violations, "没有风控事件。");
  const feedback = card("反馈与投诉");
  for (const record of [...group.feedback].reverse()) feedback.append(row(`${record.type} · ${record.id || "旧资料"} · ${record.resolved ? "已结案" : "待处理"}`, `${record.text}\n${record.user} · ${stamp(record.time)}`,
    record.resolved || !record.id ? [] : [button("结案", () => operate("feedback_resolve", { id: record.id }))]));
  if (!group.feedback.length) empty(feedback, "目前没有案件。"); grid(host, violations, feedback);
  const audit = card("可视化操作记录"); audit.style.marginTop = "20px";
  for (const record of [...(snapshot?.audit || [])].filter((entry) => entry.group === selected).reverse()) audit.append(row(`${record.actor} · ${record.op}`, stamp(record.time)));
  if (audit.children.length === 1) empty(audit, "尚无可视化操作。"); host.append(audit);
}
function renderCommunity(group) {
  const host = $("community"); host.replaceChildren(); if (!group) { empty(host, "请先选择群组。"); return; }
  const leaderboard = card("积分排行榜");
  group.leaderboard.forEach((member, index) => leaderboard.append(row(`${index + 1}. ${member.user}`, `${member.points} 积分`)));
  if (!group.leaderboard.length) empty(leaderboard, "尚无积分记录。");
  const points = form(leaderboard, "调整积分", (data) => operate("points", { user: data.get("user"), delta: Number(data.get("delta")) }, "确认调整这位成员的积分？"));
  field(points.node, "成员 ID", "user", "text", "", { maxLength: 100 }); field(points.node, "增减数量（负数为扣除）", "delta", "number", 10, { min: -1000000, max: 1000000 }); points.finish();
  const side = el("div", undefined, "stack"); const poll = card("群投票");
  if (group.poll) {
    poll.append(el("h3", group.poll.question), el("p", `${group.poll.closed ? "已结束" : "进行中"} · ${group.poll.count} 人投票`, "muted"));
    for (const option of group.poll.options) {
      poll.append(row(option.label, `${option.votes} 票`)); const progress = el("div", undefined, "progress"); const fill = el("div"); fill.style.width = `${group.poll.count ? option.votes / group.poll.count * 100 : 0}%`; progress.append(fill); poll.append(progress);
    }
    if (!group.poll.closed) poll.append(button("结束投票", () => operate("poll_close", {}, "结束目前投票？")));
  } else empty(poll, "在群内使用 /投票建立 题目|选项一|选项二。");
  const game = card("海龟汤"); game.append(el("p", group.game_active ? "本群有进行中的游戏。" : "目前没有进行中的游戏。", "muted"));
  if (group.game_active) game.append(button("结束游戏", () => operate("game_stop", {}, "结束海龟汤且不公布答案？"), "danger"));
  const services = card("外部服务");
  for (const [name, enabled] of Object.entries(snapshot.services)) services.append(row({ custom_ai: "自定义 AI（未设置则用 AstrBot）", integration: "官网／Junkie 桥接", delta: "Delta 链接", leif: "Leif Ye 脚本" }[name], enabled ? "已设置" : "尚未设置"));
  side.append(poll, game, services); grid(host, leaderboard, side);
  const reminders = card("待发群提醒"); reminders.style.marginTop = "20px";
  for (const reminder of group.reminders) reminders.append(row(`${reminder.user} · ${stamp(reminder.due)}`, reminder.text, [button("取消", () => operate("reminder_cancel", { id: reminder.id }, "取消这则提醒？"), "danger")]));
  if (!group.reminders.length) empty(reminders, "没有待发提醒。"); host.append(reminders);
}
const maintenancePresets = [
  ["系统维护", "系统维护中", "正在升级服务，请稍后再来看看。"],
  ["问题修复", "问题修复中", "正在处理影响使用的问题，感谢耐心等待。"],
  ["内容更新", "新内容准备中", "正在发布新的社区内容，很快就能与你见面。"],
  ["临时调整", "服务暂时调整", "服务正在临时调整，请留意群公告。"],
];
function renderMaintenance(group) {
  const host = $("maintenance-editor"); host.replaceChildren();
  if (!group) { empty(host, "请先选择群组。"); return; }
  const layout = el("div", undefined, "maintenance-layout");
  const editor = card("维护内容"); const right = el("div", undefined, "preview-column");
  const saved = group.maintenance_page || { type: "系统维护", title: "系统维护中", message: "正在进行系统维护，请稍后再来看看。", footer: "感谢耐心等待，我们很快回来。" };
  const controls = form(editor, "发布并启用维护", (data) => operate("maintenance_publish", { draft: {
    type: data.get("type"), title: data.get("title"), message: data.get("message"), footer: data.get("footer"),
    mode: data.get("mode"), seconds: Number(data.get("seconds")), until: data.get("until"),
  } }, "发布此维护内容？群内普通功能将暂停至倒计时结束。"));
  const type = field(controls.node, "维护类型", "type", "text", saved.type, { wide: true, maxLength: 30 });
  const title = field(controls.node, "维护标题", "title", "text", saved.title, { wide: true, maxLength: 80 });
  const message = field(controls.node, "当前文案", "message", "textarea", saved.message, { wide: true, maxLength: 1000 });
  const presets = el("div", undefined, "preset-list wide");
  for (const [label, heading, text] of maintenancePresets) presets.append(button(label, () => { type.value = label; title.value = heading; message.value = text; update(); }, "", false));
  controls.node.append(presets);
  const mode = field(controls.node, "倒计时方式", "mode", "select", "相对时间", { wide: true, choices: ["relative", "absolute"] });
  mode.children[0].textContent = "还有多久"; mode.children[1].textContent = "指定时间结束"; mode.value = "relative";
  const seconds = field(controls.node, "剩余秒数", "seconds", "number", Math.max(60, Math.floor(group.maintenance - Date.now() / 1000) || 1800), { min: 1, max: 2592000, wide: true });
  const offset = snapshot?.timezone_offset ?? 8;
  const initialUntil = new Date(Date.now() + (offset * 3600 + 1800) * 1000).toISOString().slice(0, 16);
  const until = field(controls.node, `结束时间（UTC${offset >= 0 ? "+" : ""}${offset}）`, "until", "datetime-local", initialUntil, { wide: true, required: false });
  const footer = field(controls.node, "页脚文案", "footer", "text", saved.footer, { wide: true, maxLength: 200 });
  controls.finish();
  editor.append(button("立即解除维护", () => operate("maintenance", { seconds: 0 }, "立即恢复本群普通功能？"), "danger"));
  editor.append(el("p", "仅授权后台账号可以发布；群内提示使用已发布内容。", "muted"));
  right.append(el("p", "实时效果 · 草稿预览", "eyebrow"), el("h2", "实时预览"));
  const tools = el("div", undefined, "actions preview-tools");
  const stage = el("div", undefined, "preview-stage"); const panel = el("article", undefined, "maintenance-preview");
  tools.append(button("桌面", () => stage.classList.toggle("mobile", false), "", false), button("手机", () => stage.classList.toggle("mobile", true), "", false));
  const previewType = el("span", undefined, "badge"); const heading = el("h1"); const content = el("p", undefined, "preview-message");
  const end = el("p", undefined, "muted"); const clock = el("div", undefined, "countdown"); clock.dataset.countdown = String(group.maintenance || 0);
  const previewFooter = el("p", undefined, "muted");
  panel.append(el("div", "L", "preview-symbol"), previewType, heading, content, end, clock, previewFooter);
  stage.append(panel); right.append(tools, stage, el("p", "预览仅显示当前草稿。点击发布后，维护标题、文案和倒计时才会用于本群提示。", "muted"));
  const status = card("已发布状态"); status.append(el("p", group.maintenance > Date.now() / 1000 ? `维护中 · ${saved.title} · ${stamp(group.maintenance)} 自动恢复` : "服务正常，当前没有生效的维护倒计时。")); right.append(status);
  function update() {
    const absolute = mode.value === "absolute";
    until.disabled = !absolute; until.required = absolute;
    seconds.disabled = absolute; seconds.required = !absolute;
    previewType.textContent = type.value; heading.textContent = title.value; content.textContent = message.value; previewFooter.textContent = footer.value;
    const timezone = `${offset >= 0 ? "+" : "-"}${String(Math.abs(offset)).padStart(2, "0")}:00`;
    const deadline = absolute ? new Date(until.value + timezone).getTime() / 1000 : Date.now() / 1000 + Number(seconds.value);
    clock.dataset.countdown = String(Number.isFinite(deadline) ? deadline : 0);
    end.textContent = Number.isFinite(deadline) ? `预计结束：${stamp(deadline)}` : "请选择有效结束时间";
    updateCountdowns();
  }
  for (const input of [type, title, message, mode, seconds, until, footer]) input.addEventListener("input", update);
  layout.append(editor, right); host.append(layout); update();
}
function updateCountdowns() {
  document.querySelectorAll("[data-countdown]").forEach((node) => {
    const remaining = Math.max(0, Math.ceil(Number(node.dataset.countdown) - Date.now() / 1000));
    node.textContent = `${Math.floor(remaining / 3600).toString().padStart(2, "0")} 时  ${Math.floor(remaining % 3600 / 60).toString().padStart(2, "0")} 分  ${(remaining % 60).toString().padStart(2, "0")} 秒`;
  });
}
function renderWorkbench(group) {
  const host = $("workbench"); host.replaceChildren();
  if (!group) { empty(host, "请先选择群组。"); return; }
  const workbench = group.workbench;
  if (!workbench) { empty(host, "请更新插件后重新加载工作台。"); return; }
  const execute = card("管理员操作");
  execute.append(el("p", "操作直接作用于当前选择的群。批量积分、恢复快照和退款等操作会先要求确认。", "muted"));
  const commandForm = form(execute, "执行操作", (data) => operate("workbench", { command: data.get("command"), argument: data.get("argument") || "" }, `在当前群执行「${data.get("command")}」？`));
  const command = field(commandForm.node, "管理命令", "command", "select", workbench.commands[0]?.name || "", { wide: true, choices: workbench.commands.map((item) => item.name) });
  const commandSearch = field(commandForm.node, "筛选管理命令", "command-search", "search", "", { wide: true, required: false, maxLength: 80 });
  const help = el("p", "", "muted wide"); commandForm.node.append(help);
  const argument = field(commandForm.node, "参数", "argument", "textarea", "", { wide: true, required: false, maxLength: 6000 });
  const updateHelp = () => { const spec = workbench.commands.find((item) => item.name === command.value); help.textContent = spec ? `${spec.description}；用法：/${spec.name} ${spec.usage}` : "请选择操作"; argument.value = ""; };
  command.addEventListener("change", updateHelp); updateHelp(); commandForm.finish();
  commandSearch.addEventListener("input", () => {
    const query = commandSearch.value.trim().toLowerCase();
    const matches = workbench.commands.filter((item) => `${item.name} ${item.description}`.toLowerCase().includes(query));
    command.replaceChildren(...matches.map((item) => { const option = el("option", item.name); option.value = item.name; return option; }));
    command.value = matches[0]?.name || "";
    updateHelp();
  });
  const inventory = card("工作台数据");
  const labels = { keywords: "自动回复", snapshots: "规则快照", tags: "成员标签", todos: "待办", habits: "习惯", bookmarks: "书签", proposals: "提案", activities: "活动", products: "虚拟奖励", orders: "兑换单", profiles: "公开简介" };
  for (const [name, count] of Object.entries(workbench.counts)) inventory.append(row(labels[name] || name, `${count} 条`));
  for (const [name, count] of Object.entries(workbench.community || {})) inventory.append(row(name, `${count} 个项目；使用该模块的报告命令查询编号及状态`));
  grid(host, execute, inventory);
  const activities = card("群活动报名"); activities.style.marginTop = "20px";
  for (const item of workbench.activities) activities.append(row(`${item.title} · ${item.id}`, `${item.joined}/${item.capacity} 人 · ${item.closed ? "已截止" : "报名中"}`,
    [button(item.closed ? "重新开放" : "截止报名", () => operate("workbench", { command: item.closed ? "活动重开" : "活动截止", argument: item.id }))]));
  if (!workbench.activities.length) empty(activities, "使用上方活动创建命令新增活动，成员在群内发送 /活动报名 活动ID。"); host.append(activities);
  const products = card("积分兑换奖励"); products.style.marginTop = "20px";
  for (const item of workbench.products) products.append(row(`${item.title} · ${item.id}`, `${item.cost} 积分 · 库存 ${item.stock}`));
  if (!workbench.products.length) empty(products, "使用商品上架创建虚拟奖励；成员使用 /积分商城 和 /兑换。"); host.append(products);
  const orders = card("待核销兑换单"); orders.style.marginTop = "20px";
  for (const item of workbench.orders || []) orders.append(row(`${item.title} · ${item.id}`, `${item.user} · ${item.cost} 积分`, [
    button("核销", () => operate("workbench", { command: "兑换核销", argument: item.id }, "确认已经发放此虚拟奖励？")),
    button("退款", () => operate("workbench", { command: "兑换退款", argument: item.id }, "退回积分并恢复库存？"), "danger"),
  ]));
  if (!(workbench.orders || []).length) empty(orders, "没有待核销订单。"); host.append(orders);
  const proposals = card("社区提案"); proposals.style.marginTop = "20px";
  for (const item of workbench.proposals || []) proposals.append(row(`${item.id} · ${item.status} · ${item.votes} 人支持`, item.text, [
    button("采纳", () => operate("workbench", { command: "提案处理", argument: item.id + " 采纳" })),
    button("拒绝", () => operate("workbench", { command: "提案处理", argument: item.id + " 拒绝" })),
  ]));
  if (!(workbench.proposals || []).length) empty(proposals, "暂无提案。"); host.append(proposals);
}
function render() {
  renderMetrics(); const group = current(); renderOverview(group); renderModeration(group); renderMembers(group); renderEvents(group); renderCommunity(group); renderMaintenance(group); renderWorkbench(group); renderCatalog(); disabledState();
}
async function refresh() {
  if (!bridge || refreshing) return;
  refreshing = true; disabledState();
  try {
    const results = await Promise.allSettled([bridge.apiGet("catalog"), bridge.apiGet("state")]);
    const catalogLoaded = results[0].status === "fulfilled" && Array.isArray(results[0].value?.features);
    if (catalogLoaded) {
      catalog = results[0].value.features;
      const filter = $("category"); const existing = filter.value;
      const all = el("option", "全部分类"); all.value = "";
      filter.replaceChildren(all, ...[...new Set(catalog.map((item) => item.category))].map((name) => { const option = el("option", name); option.value = name; return option; })); filter.value = existing;
    } else {
      catalog = [];
      const all = el("option", "全部分类"); all.value = ""; $("category").replaceChildren(all);
    }
    if (results[1].status === "fulfilled" && Array.isArray(results[1].value?.groups)) {
      snapshot = results[1].value;
      const unique = new Map();
      for (const group of snapshot.groups) {
        const label = groupLabel(group.key);
        if (!unique.has(label) || group.key === selected) unique.set(label, group.key);
      }
      menuGroups = [...unique].map(([label, key]) => ({ label, key }));
      if (!menuGroups.some((group) => group.key === selected)) selected = menuGroups[0]?.key || "";
      $("group").replaceChildren(...menuGroups.map((group) => { const option = el("option", group.label); option.value = group.key; return option; })); $("group").value = selected;
      $("connection").textContent = "已连接至 AstrBot";
      note(catalogLoaded ? (snapshot.takeover_only ? "目前为仅接管模式，其余管理操作已停用。" : "资料已更新。管理操作会直接保存到目前实例。") : "群组资料已更新；功能目录暂时无法加载，请点击更新资料重试。", !catalogLoaded);
    } else {
      snapshot = null; selected = ""; menuGroups = [];
      const option = el("option", "无可用群组资料"); option.value = ""; $("group").replaceChildren(option);
      $("connection").textContent = "群组资料未加载";
      note(results[1].status === "fulfilled" ? "群组资料格式不正确，请更新资料重试。" : results[1].reason?.message || "无法加载群组，请确认后台账号授权及插件状态。", true);
    }
    $("updated").textContent = `上次查询 ${new Date().toLocaleTimeString("zh-CN")}`;
    render();
  } finally { refreshing = false; disabledState(); }
}
document.querySelectorAll("[data-tab]").forEach((tab) => tab.addEventListener("click", () => {
  document.querySelectorAll("[data-tab]").forEach((item) => item.removeAttribute("aria-current")); tab.setAttribute("aria-current", "page");
  document.querySelectorAll(".panel").forEach((panel) => { panel.hidden = panel.id !== tab.dataset.tab; });
}));
$("search").addEventListener("input", renderCatalog);
$("confirm-cancel").addEventListener("click", () => settleConfirmation(false));
$("confirm-accept").addEventListener("click", () => settleConfirmation(true));
$("confirm-dialog").addEventListener("cancel", (event) => { event.preventDefault(); settleConfirmation(false); });
$("category").addEventListener("change", renderCatalog);
$("audience").addEventListener("change", renderCatalog);
$("group").addEventListener("change", () => { selected = $("group").value; render(); });
$("refresh").addEventListener("click", () => { void refresh().catch((error) => note(error?.message || "更新失败。", true)); });
async function connect() {
  try {
    await bridge.ready();
    const setTitle = () => { document.title = bridge.t("views.leo-custom.title", "Leo 社群管理台"); };
    setTitle(); bridge.onContext(setTitle);
    await refresh();
  } catch (error) { note(error?.message || "无法建立 AstrBot Bridge 连接。", true); render(); }
}
if (!bridge) {
  $("connection").textContent = "请由 AstrBot 开启";
  note("请从 AstrBot v4.30.5 后台的「插件可视化视图」开启本页。直接开启 HTML 不会加载群资料，也不会模拟操作成功。", true); render();
  if (typeof globalThis.setInterval === "function") {
    let attempts = 0;
    const timer = globalThis.setInterval(() => {
      bridge = window.AstrBotPluginView || window.AstrBotPluginPage;
      if (bridge || ++attempts >= 50) {
        globalThis.clearInterval(timer);
        if (bridge) void connect();
      }
    }, 100);
  }
} else {
  await connect();
}
if (typeof globalThis.setInterval === "function") globalThis.setInterval(updateCountdowns, 1000);
