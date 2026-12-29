/* Behavior tests with a deliberately small DOM and the official Bridge contract.
   Uses no browser, external packages, credentials, or network. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");

const source = fs.readFileSync(path.join(__dirname, "../views/leo-custom/app.js"), "utf8");
class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.listeners = {}; this.dataset = {}; this.style = {}; this.attributes = {}; this.value = ""; this.className = ""; this._text = ""; this.open = false; this.classList = { toggle: (name, active) => { const set = new Set(this.className.split(" ")); active ? set.add(name) : set.delete(name); this.className = [...set].join(" "); } }; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = []; this._text = ""; this.append(...nodes); }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map((child) => child.textContent).join(""); }
  addEventListener(event, handler) { (this.listeners[event] ||= []).push(handler); }
  async fire(event) { for (const handler of this.listeners[event] || []) await handler({ preventDefault() {} }); }
  setAttribute(name, value) { this.attributes[name] = value; }
  removeAttribute(name) { delete this.attributes[name]; }
  reportValidity() { return true; }
  showModal() { this.open = true; }
  close() { this.open = false; }
}
function group(key) { return { key, flags: { AI: true }, takeover: { active: false }, maintenance: 0,
  maintenance_page: { type: "系统维护", title: "系统维护中", message: "正在升级，请稍后再试。", footer: "感谢耐心等待" },
  workbench: { counts: { keywords: 0, products: 1 }, keywords: {}, activities: [], products: [{ id: "product", title: "徽章", cost: 10, stock: 2 }], orders: [{ id: "order", title: "徽章", cost: 10, user: "fixture-member", status: "待核销" }], proposals: [], commands: [{ name: "关键词添加", description: "添加精确匹配回复", usage: "触发词|回复" }, { name: "活动创建", description: "创建活动", usage: "标题|人数" }] },
  settings: { spam_window: 10, spam_limit: 6, ad_daily_limit: 3, ad_cooldown: 3600, mute_seconds: 600, violation_action: "mute", blocked_words: [], allowed_domains: [], welcome_text: "Welcome {user}" },
  activity: [], announcements: [], rules: "", pending: [], ads: [], violations: [], feedback: [], leaderboard: [], reminders: [], poll: null, game_active: false }; }
async function setup({ native = true, denied = false, realCatalog = false, lateBridge = false, catalogBroken = false, stateBroken = false } = {}) {
  const ids = {};
  const root = new Element("html");
  const html = fs.readFileSync(path.join(__dirname, "../views/leo-custom/index.html"), "utf8");
  for (const match of html.matchAll(/<([a-z][a-z0-9]*)[^>]*\bid="([^"]+)"/gi)) { const node = new Element(match[1]); node.id = match[2]; ids[node.id] = node; root.append(node); }
  for (const name of ["overview", "catalog", "moderation", "members", "events", "community", "maintenance-editor", "workbench"]) { ids[name].className = "panel"; const tab = new Element("button"); tab.dataset.tab = name; root.append(tab); }
  const walk = (node) => [node, ...node.children.flatMap(walk)];
  const document = { documentElement: root, createElement: (tag) => new Element(tag), getElementById: (id) => ids[id], querySelectorAll: (query) => walk(root).filter((node) => query === ".panel" ? node.className.split(" ").includes("panel") : query === "[data-tab]" ? node.dataset.tab : query === "[data-mutates]" ? node.dataset.mutates : query === "[data-countdown]" ? node.dataset.countdown : false) };
  const snapshot = { groups: [group("aiocqhttp:fixture-bot:fixture-a"), group("aiocqhttp:fixture-bot:fixture-b")], sync: "local", uptime: 60, services: {}, audit: [], timezone_offset: 8 };
  const faults = { catalogBroken, stateBroken };
  const posts = [];
  const features = realCatalog ? JSON.parse(fs.readFileSync(path.join(__dirname, '../feature_manifest.json'), 'utf8')) : Array.from({ length: 100 }, (_, i) => ({ id: i + 1, category: i < 50 ? "管理" : "互动", name: `功能 ${i + 1}`, command: `/test${i + 1}`, permission: "成员", condition: "本机" }));
  const bridge = { ready: async () => ({}), t: (_, fallback) => fallback, onContext: () => () => {}, apiGet: async (endpoint) => {
    if (endpoint === "catalog") return faults.catalogBroken ? {} : { features: structuredClone(features), count: 100 };
    if (denied) throw new Error("dashboard_users 尚未授权");
    return faults.stateBroken ? {} : structuredClone(snapshot);
  }, apiPost: async (endpoint, data) => {
    assert.equal(endpoint, "operate"); posts.push(structuredClone(data));
    const selected = snapshot.groups.find((entry) => entry.key === data.group);
    if (data.op === "feature") selected.flags[data.name] = data.enabled;
    if (data.op === "maintenance_publish") { selected.maintenance_page = { ...data.draft }; selected.maintenance = Date.now() / 1000 + Number(data.draft.seconds || 300); }
    return { message: "saved" };
  } };
  const window = native && !lateBridge ? { AstrBotPluginView: bridge } : {};
  const intervals = [];
  const timers = lateBridge ? { setInterval: (callback) => { intervals.push(callback); return intervals.length; }, clearInterval: () => {} } : {};
  const context = vm.createContext({ document, window, console, FormData: class { constructor(form) { this.values = new Map(walk(form).filter((node) => node.name).map((node) => [node.name, node.value])); } get(name) { return this.values.get(name); } }, Date, Promise, Set, Map, ...timers });
  const hooks = await vm.runInContext(`(async () => {${source}\nreturn { operate, refresh, renderCatalog, current }; })()`, context);
  return { ids, document, hooks, posts, snapshot, walk, window, bridge, intervals, faults };
}
const flush = () => new Promise((resolve) => setImmediate(resolve));

test("maintenance draft updates preview without writing; publish uses selected group and confirmation", async () => {
  const app = await setup();
  const nodes = app.walk(app.ids["maintenance-editor"]);
  const input = (name) => nodes.find((node) => node.name === name);
  input("title").value = "测试维护标题";
  await input("title").fire("input");
  assert.match(app.ids["maintenance-editor"].textContent, /测试维护标题/);
  assert.equal(app.posts.length, 0);
  const form = nodes.find((node) => node.tagName === "FORM");
  await form.fire("submit");
  assert.equal(app.ids["confirm-dialog"].open, true);
  assert.equal(app.posts.length, 0);
  await app.ids["confirm-accept"].fire("click"); await flush();
  assert.equal(app.posts[0].op, "maintenance_publish");
  assert.equal(app.posts[0].draft.title, "测试维护标题");
  assert.equal(app.posts[0].draft.mode, "relative");
  assert.equal(app.posts[0].group, app.snapshot.groups[0].key);
  assert.equal(app.snapshot.groups[0].maintenance_page.title, "测试维护标题");
});

test("maintenance absolute mode validates the chosen input and mobile preview toggles", async () => {
  const app = await setup();
  const nodes = app.walk(app.ids["maintenance-editor"]);
  const input = (name) => nodes.find((node) => node.name === name);
  input("mode").value = "absolute";
  await input("mode").fire("input");
  assert.equal(input("seconds").required, false);
  assert.equal(input("until").required, true);
  assert.equal(input("until").disabled, false);
  const mobile = nodes.find((node) => node.tagName === "BUTTON" && node.textContent === "手机");
  await mobile.fire("click");
  assert.match(nodes.find((node) => node.className.includes("preview-stage")).className, /mobile/);
  assert.equal(app.posts.length, 0);
});

test("workbench command posts actual parameters after confirmation", async () => {
  const app = await setup();
  const nodes = app.walk(app.ids.workbench);
  const argument = nodes.find((node) => node.name === "argument");
  argument.value = "hello|world";
  await nodes.find((node) => node.tagName === "FORM").fire("submit");
  assert.equal(app.posts.length, 0);
  await app.ids["confirm-accept"].fire("click"); await flush();
  assert.equal(app.posts[0].op, "workbench");
  assert.equal(app.posts[0].command, "关键词添加");
  assert.equal(app.posts[0].argument, "hello|world");
});

test("reward fulfillment and refunds target the real order and require confirmation", async () => {
  const app = await setup();
  const refund = app.walk(app.ids.workbench).find((node) => node.tagName === "BUTTON" && node.textContent === "退款");
  const pending = refund.fire("click");
  assert.equal(app.posts.length, 0);
  await app.ids["confirm-accept"].fire("click"); await pending;
  assert.equal(app.posts[0].command, "兑换退款");
  assert.equal(app.posts[0].argument, "order");
});

test("loads 100 real catalogue entries through the Bridge and filters them", async () => {
  const app = await setup();
  assert.equal(app.ids["catalog-grid"].children.length, 100);
  app.ids.search.value = "/test100";
  await app.ids.search.fire("input");
  assert.equal(app.ids["catalog-grid"].children.length, 1);
  assert.match(app.ids["catalog-grid"].textContent, /功能 100/);
  app.ids.search.value = "does-not-exist";
  await app.ids.search.fire("input");
  assert.match(app.ids["catalog-grid"].textContent, /找不到/);
});
test("a real feature switch posts the selected group and reloads server state", async () => {
  const app = await setup();
  const checkbox = app.document.querySelectorAll("[data-mutates]").find((node) => node.type === "checkbox");
  checkbox.checked = false; await checkbox.fire("change"); await flush();
  assert.equal(app.posts.length, 1);
  assert.equal(app.posts[0].op, "feature");
  assert.equal(app.posts[0].group, "aiocqhttp:fixture-bot:fixture-a");
  assert.equal(app.hooks.current().flags.AI, false);
  app.ids.group.value = "aiocqhttp:fixture-bot:fixture-b";
  await app.ids.group.fire("change");
  assert.equal(app.hooks.current().flags.AI, true);
});
test("QQ 官方群组选单归一化并去重，操作保留原始会话键", async () => {
  const app = await setup();
  const first = "qq_official:qq_official:9DF7A2530B";
  const second = "qq_official:33E4B813B0E:9DF7A2530B";
  const other = "qq_official:85F6AE28F0AE";
  const differentTail = "qq_official:qq_official:9DF7A2530C";
  const unknownFormat = "qq_official:bot:extra:9DF7A2530B";
  const onebot = "aiocqhttp:fixture-bot:fixture-a";
  app.snapshot.groups = [group(second), group(first), group(other), group(differentTail), group(unknownFormat), group(onebot)];
  await app.hooks.refresh();
  assert.deepEqual(app.ids.group.children.map((option) => option.textContent), [
    "qq_official:9DF7A2530B", "qq_official:85F6AE28F0AE", "qq_official:9DF7A2530C", unknownFormat, onebot,
  ]);
  assert.deepEqual(app.ids.group.children.map((option) => option.value), [second, other, differentTail, unknownFormat, onebot]);
  assert.match(app.ids.metrics.textContent, /已识别群组5/);
  app.ids.group.value = second;
  await app.ids.group.fire("change");
  app.snapshot.groups = [app.snapshot.groups[1], app.snapshot.groups[0], ...app.snapshot.groups.slice(2)];
  await app.hooks.refresh();
  assert.equal(app.ids.group.children[0].value, second);
  assert.equal(app.hooks.current().key, second);
  await app.hooks.operate("feature", { name: "AI", enabled: false });
  assert.equal(app.posts[0].group, second);
  assert.equal(app.snapshot.groups.length, 6);
});
test("destructive actions require the in-page dialog and cancel sends nothing", async () => {
  const app = await setup();
  const canceled = app.hooks.operate("poll_close", {}, "Confirm?");
  assert.equal(app.ids["confirm-dialog"].open, true);
  await app.ids["confirm-cancel"].fire("click"); await canceled;
  assert.equal(app.posts.length, 0);
  const accepted = app.hooks.operate("poll_close", {}, "Confirm?");
  await app.ids["confirm-accept"].fire("click"); await accepted;
  assert.equal(app.posts.length, 1);
});
test("no host Bridge means no API calls or fake success", async () => {
  const app = await setup({ native: false });
  assert.match(app.ids.notice.textContent, /AstrBot v4.30.5/);
  assert.equal(app.ids.refresh.disabled, true);
  assert.equal(app.posts.length, 0);
});
test("延迟注入的 Bridge 可以加载真实群组资料", async () => {
  const app = await setup({ lateBridge: true });
  assert.match(app.ids.notice.textContent, /请从 AstrBot/);
  app.window.AstrBotPluginView = app.bridge;
  app.intervals[0]();
  await flush();
  assert.equal(app.ids.connection.textContent, "已连接至 AstrBot");
  assert.equal(app.ids.group.children.length, 2);
  assert.equal(app.hooks.current().key, app.snapshot.groups[0].key);
});
test("目录或群组回应异常时可单独恢复加载", async () => {
  const app = await setup({ catalogBroken: true });
  assert.equal(app.ids.group.children.length, 2);
  assert.match(app.ids.notice.textContent, /功能目录暂时无法加载/);
  app.faults.catalogBroken = false;
  app.faults.stateBroken = true;
  await app.hooks.refresh();
  assert.match(app.ids.notice.textContent, /群组资料格式不正确/);
  assert.equal(app.hooks.current(), undefined);
  app.faults.stateBroken = false;
  await app.hooks.refresh();
  assert.equal(app.ids.group.children.length, 2);
  assert.equal(app.ids["catalog-grid"].children.length, 100);
});
test("unprivileged accounts can browse the catalogue but see no group data", async () => {
  const app = await setup({ denied: true });
  assert.equal(app.ids["catalog-grid"].children.length, 100);
  assert.match(app.ids.notice.textContent, /尚未授权/);
  assert.equal(app.hooks.current(), undefined);
  assert.equal(app.posts.length, 0);
});
test("untrusted announcement content remains text", async () => {
  const app = await setup();
  app.snapshot.groups[0].announcements.push('<img src=x onerror="alert(1)">');
  await app.hooks.refresh();
  assert.match(app.ids.members.textContent, /<img src=x/);
  const scriptElements = (node) => [node, ...node.children.flatMap(scriptElements)].filter((item) => item.tagName === "IMG");
  assert.equal(scriptElements(app.ids.members).length, 0);
});

test("real 700-entry manifest filters into 350 management and 350 interaction operations", async () => {
  const app = await setup({ realCatalog: true });
  assert.equal(app.ids['catalog-grid'].children.length, 700);
  assert.match(app.ids.edition.textContent, /管理 350 · 互动 350/);
  for (const audience of ['management', 'interaction']) {
    app.ids.audience.value = audience;
    await app.ids.audience.fire('change');
    assert.equal(app.ids['catalog-grid'].children.length, 350);
  }
  app.ids.category.value = '设备借用';
  await app.ids.category.fire('change');
  assert.equal(app.ids['catalog-grid'].children.length, 12);
  assert.match(app.ids['catalog-grid'].textContent, /遵守库存及预约次序/);
});

test("workbench command search filters options and resets stale arguments", async () => {
  const app = await setup();
  const nodes = app.walk(app.ids.workbench);
  const search = nodes.find((node) => node.name === 'command-search');
  const command = nodes.find((node) => node.name === 'command');
  const argument = nodes.find((node) => node.name === 'argument');
  argument.value = 'stale';
  search.value = '活动';
  await search.fire('input');
  assert.equal(command.children.length, 1);
  assert.equal(command.value, '活动创建');
  assert.equal(argument.value, '');
  search.value = '没有这个命令';
  await search.fire('input');
  assert.equal(command.children.length, 0);
  assert.equal(command.value, '');
  assert.equal(app.posts.length, 0);
});
