"use strict";
/* Muse Switcher Fork 1.4.3 — nền 1.4.0 (shell 1.2.0 + tab Chat
 * luôn ghim), bro chốt thêm 2026-12-18: ẩn rail dọc gốc của Muse,
 * thay bằng rail dọc mới của shell (Space ghim chuyển từ thanh
 * ngang qua + nút Feed; theme/account ở cuối rail, Home bỏ 1.4.2), thanh
 * ngang trên cùng CHỈ chứa tab. Lớp chat-tags.js ẩn rail gốc trong
 * tab + theme Discord + pill tag màu cạnh tên chat; danh sách
 * chat/panel phải giữ nguyên. Feed mở thành tab ngang riêng
 * (route /feed), bấm lại nhảy tab cũ không trùng. Mỗi tab webview
 * riêng sống song song. Dữ liệu tag/ghim lưu local theo account. */

const HOME_URL = "https://muse.ai/";
const FEED_URL = HOME_URL + "feed";
const FEED_ID = "feed:main";
const MAX_PINS = 6;
const MAX_LIVE_SPACE_TABS = 6;
/* 1.4.6: icon trên rail (asset 256px bo góc trong suốt); 1.4.8
   đổi bộ asset sang Streamline Flex (cùng tên file/slug).
   Slug không có asset (vd muse3d) fallback chữ viết tắt như cũ. */
const CLAY_SLUGS = ["tong-hop-link", "thu-ky", "quill-ide",
  "thiet-ke-flow-he-thong", "habit-tracker", "musereader", "musespend",
  "musedesign", "museskills", "muse-master-demo",
  "muse-desktop-shell-demo"];
/* 1.4.8: viền trên tab Space đang active theo màu chủ đạo của
   glyph icon Flex của Space đó. Chat/Feed và slug lạ giữ
   --tab-accent tím của theme. */
const TAB_ACCENTS = {
  "tong-hop-link": "#EC4899", "thu-ky": "#2E9BFF",
  "musespend": "#F5B921", "habit-tracker": "#22C55E",
  "musereader": "#FF6B4A", "quill-ide": "#22C55E",
  "thiet-ke-flow-he-thong": "#FF6B4A", "musedesign": "#EC4899",
  "museskills": "#F5B921", "muse-master-demo": "#2E9BFF",
  "muse-desktop-shell-demo": "#2E9BFF",
};

const SPACES = [
  { slug: "tong-hop-link", name: "Liman App", abbr: "Li", color: "#0057ff" },
  { slug: "thu-ky", name: "MuseClerk", abbr: "Cl", color: "#9a3412" },
  { slug: "quill-ide", name: "Muse IDE", abbr: "Id", color: "#1d4ed8" },
  { slug: "thiet-ke-flow-he-thong", name: "Thiết kế Flow", abbr: "Fl", color: "#0e7490" },
  { slug: "habit-tracker", name: "Habit Tracker", abbr: "Ha", color: "#15803d" },
  { slug: "musereader", name: "MuseReader", abbr: "Re", color: "#7c2d12" },
  { slug: "musespend", name: "MuseSpend", abbr: "Sp", color: "#be185d" },
  { slug: "musedesign", name: "MuseDesign", abbr: "De", color: "#6d28d9" },
  { slug: "museskills", name: "MuseSkills", abbr: "Sk", color: "#111827" },
  { slug: "muse-master-demo", name: "Muse Master Demo", abbr: "Ma", color: "#334155" },
  { slug: "muse3d", name: "Muse3D", abbr: "3D", color: "#b45309" },
];

/* 6 tag dự án đa sắc + 26 chat gắn sẵn như demo bro duyệt.
   Nhận diện chat theo TÊN trong danh sách gốc của Muse. */
const SEED_TAGS = [
  { id: "clerk", name: "MuseClerk", color: "#c2410c" },
  { id: "collect", name: "Thu thập & đọc", color: "#0f766e" },
  { id: "spaces", name: "Space sản phẩm", color: "#1d4ed8" },
  { id: "ide", name: "IDE & máy local", color: "#0369a1" },
  { id: "media3d", name: "3D & media", color: "#6d28d9" },
  { id: "system", name: "Hệ Muse", color: "#be185d" },
];
const SEED_ASSIGN = {
  "WhatsApp": "clerk", "Clerk": "clerk", "Clerk data": "clerk",
  "Liman pre filter for Clerk data": "clerk",
  "Move Sculta repo to Clerk": "clerk",
  "LimanAI": "collect", "Mreader": "collect",
  "Create a master space": "spaces",
  "Find expense tracking app": "spaces",
  "Create a space habit tracker": "spaces",
  "Revise MuseSkill interface buttons": "spaces",
  "Flow": "spaces", "Design system flow workspace": "spaces",
  "👍 UIUX Promax": "spaces", "Share and duplicate a space": "spaces",
  "Build MuseIDE clone desktop app": "ide",
  "Clone Erpnext repo in MuseIDE": "ide", "SSH": "ide",
  "Muse memory and project coding": "ide",
  "Vẽ 3D": "media3d", "3D Pocket City": "media3d",
  "Extract character frame from video": "media3d",
  "Feasibility of custom Muse desktop app": "system",
  "Check Muse on Microsoft Store": "system",
  "Sync data between two Muse accounts": "system",
  "Muse account memory limit": "system",
};
const DEFAULT_ACCOUNTS = [
  { id: "account-1", name: "Account 1" },
  { id: "account-2", name: "Account 2" },
];

function cloneJson(v) { return JSON.parse(JSON.stringify(v)); }
function seedAccountData(withAssign) {
  return {
    pins: ["tong-hop-link", "thu-ky", "musespend", "habit-tracker"],
    tags: cloneJson(SEED_TAGS),
    assign: withAssign ? cloneJson(SEED_ASSIGN) : {},
    rev: 1,
  };
}
function seedState() {
  const state = {
    version: 2, theme: "discord",
    accounts: cloneJson(DEFAULT_ACCOUNTS),
    activeAccountId: "account-1",
    accountData: {},
  };
  state.accountData["account-1"] = seedAccountData(true);
  state.accountData["account-2"] = seedAccountData(false);
  return syncTopLevel(state);
}
/* state.pins/tags/assign/rev ở tầng trên luôn là của account active. */
function syncTopLevel(state) {
  const data = state.accountData[state.activeAccountId] ||
    seedAccountData(false);
  state.accountData[state.activeAccountId] = data;
  state.pins = data.pins; state.tags = data.tags;
  state.assign = data.assign; state.rev = data.rev || 1;
  return state;
}
function snapshotTopLevel(state) {
  state.accountData[state.activeAccountId] = {
    pins: state.pins || [], tags: state.tags || [],
    assign: state.assign || {}, rev: state.rev || 1,
  };
}
/* Chuyển config cũ (1.0.0-fork / shell 2.1.0: groups gom nhóm) thành
   tag: mỗi nhóm cũ thành một tag, chat trong nhóm gắn tag đó theo tên.
   Nhóm trùng id seed thì dùng màu/tên seed. Không mất ghim/account. */
function migrateState(old) {
  if (!old || typeof old !== "object") return seedState();
  if (old.version === 2 && old.accountData) {
    if (!Array.isArray(old.accounts) || !old.accounts.length)
      old.accounts = cloneJson(DEFAULT_ACCOUNTS);
    if (!old.accounts.find(a => a.id === old.activeAccountId))
      old.activeAccountId = old.accounts[0].id;
    for (const a of old.accounts)
      if (!old.accountData[a.id])
        old.accountData[a.id] = seedAccountData(false);
    if (!old.theme) old.theme = "discord";
    return syncTopLevel(old);
  }
  const state = seedState();
  if (Array.isArray(old.accounts) && old.accounts.length) {
    state.accounts = old.accounts;
    state.activeAccountId =
      old.accounts.find(a => a.id === old.activeAccountId)
        ? old.activeAccountId : old.accounts[0].id;
    state.accountData = {};
    for (const a of state.accounts)
      state.accountData[a.id] = seedAccountData(false);
  }
  const convert = (data, groups, pins) => {
    if (Array.isArray(pins) && pins.length) data.pins = pins;
    if (!Array.isArray(groups) || !groups.length) return;
    const tags = [], assign = {};
    for (const g of groups) {
      const seed = SEED_TAGS.find(t => t.id === g.id);
      const tag = seed ? cloneJson(seed)
        : { id: g.id || ("tag-" + tags.length),
            name: (g.tag && g.tag !== g.name) ? g.name : (g.name || "Tag"),
            color: "#334155" };
      if (!tags.find(t => t.id === tag.id)) tags.push(tag);
      for (const c of g.chats || [])
        if (c && c.name) assign[c.name] = tag.id;
    }
    if (tags.length) { data.tags = tags; data.assign = assign; }
  };
  // Dữ liệu tầng trên của config cũ thuộc account active lúc đó.
  convert(state.accountData[state.activeAccountId], old.groups, old.pins);
  if (old.accountData) {
    for (const a of state.accounts) {
      const d = old.accountData[a.id];
      if (d && a.id !== state.activeAccountId)
        convert(state.accountData[a.id], d.groups, d.pins);
    }
  }
  state.theme = "discord"; // hướng mới bro duyệt: Discord tối mặc định
  return syncTopLevel(state);
}
function ensureAccounts(state) { return migrateState(state); }
function activeAccount(state) {
  return state.accounts.find(a => a.id === state.activeAccountId) ||
    state.accounts[0];
}
function switchAccountState(state, accountId) {
  if (accountId === state.activeAccountId) return false;
  if (!state.accounts.find(a => a.id === accountId)) return false;
  snapshotTopLevel(state);
  if (!state.accountData[accountId])
    state.accountData[accountId] = seedAccountData(false);
  state.activeAccountId = accountId;
  syncTopLevel(state);
  return true;
}
function addAccount(state, name) {
  let n = state.accounts.length + 1;
  while (state.accounts.find(a => a.id === "account-" + n)) n++;
  const acc = { id: "account-" + n,
    name: (name || "").trim() || ("Account " + n) };
  state.accounts.push(acc);
  state.accountData[acc.id] = seedAccountData(false);
  return acc;
}
function renameAccount(state, accountId, name) {
  const acc = state.accounts.find(a => a.id === accountId);
  const v = (name || "").trim();
  if (!acc || !v) return false;
  acc.name = v; return true;
}
function accountInitials(name) {
  const parts = String(name || "?").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
/* Nhận trạng thái tag từ lớp chèn (Rust poll). Chỉ nhận khi đúng
   account đang active và rev mới hơn — tránh ghi đè khi đổi account. */
function applyTagState(state, payload) {
  let next = payload;
  if (typeof payload === "string") {
    try { next = JSON.parse(payload); } catch (e) { return false; }
  }
  if (!next || !Array.isArray(next.tags) ||
      typeof next.assign !== "object" || !next.assign) return false;
  if (next.accountId && next.accountId !== state.activeAccountId)
    return false;
  if ((next.rev || 0) <= (state.rev || 0)) return false;
  state.tags = next.tags; state.assign = next.assign;
  state.rev = next.rev;
  snapshotTopLevel(state);
  return true;
}
function tagPayload(state) {
  return JSON.stringify({
    accountId: state.activeAccountId, rev: state.rev || 1,
    tags: state.tags, assign: state.assign,
  });
}

function spaceUrl(slug) { return HOME_URL + "space/" + slug; }
function togglePin(state, slug) {
  const i = state.pins.indexOf(slug);
  if (i >= 0) { state.pins.splice(i, 1); return { ok: true, pinned: false }; }
  if (state.pins.length >= MAX_PINS) return { ok: false, reason: "max" };
  state.pins.push(slug); return { ok: true, pinned: true };
}
function nextTheme(theme) { return theme === "discord" ? "light" : "discord"; }
function physicalRect(r, scale) {
  const k = scale > 0 ? scale : 1;
  return { x: Math.round(r.x * k), y: Math.round(r.y * k),
    width: Math.round(r.width * k), height: Math.round(r.height * k) };
}
function evictLruSpaceTabs(tabs, activeId, splitId, max) {
  const cap = max || MAX_LIVE_SPACE_TABS;
  const kept = [...tabs];
  const evicted = [];
  while (kept.length > cap) {
    let victim = -1, oldest = Infinity;
    kept.forEach((t, i) => {
      if (t.id === activeId || t.id === splitId) return;
      const used = t.lastUsed || 0;
      if (used < oldest) { oldest = used; victim = i; }
    });
    if (victim < 0) break;
    evicted.push(kept.splice(victim, 1)[0]);
  }
  return { tabs: kept, evicted };
}
function closeSpaceTabState(spaceTabs, activeSpaceId, view, closingId) {
  const idx = spaceTabs.findIndex(t => t.id === closingId);
  if (idx < 0) return { spaceTabs, activeSpaceId, view };
  const rest = spaceTabs.filter(t => t.id !== closingId);
  let nextActive = activeSpaceId, nextView = view;
  if (activeSpaceId === closingId) {
    const cand = rest[idx - 1] || rest[0];
    nextActive = cand ? cand.id : null;
    if (view === "space" && !cand) nextView = "chat";
  }
  return { spaceTabs: rest, activeSpaceId: nextActive, view: nextView };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { SPACES, SEED_TAGS, SEED_ASSIGN, seedState,
    seedAccountData, migrateState, ensureAccounts, activeAccount,
    switchAccountState, addAccount, renameAccount, accountInitials,
    applyTagState, tagPayload, spaceUrl, togglePin, nextTheme,
    physicalRect, evictLruSpaceTabs, closeSpaceTabState,
    MAX_PINS, MAX_LIVE_SPACE_TABS, HOME_URL, FEED_URL, FEED_ID,
    TAB_ACCENTS, CLAY_SLUGS };
}

/* ---- UI (shell webview) ---- */
if (typeof document !== "undefined") {
  const ipcInvoke = (window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke)
    || (window.__TAURI_INTERNALS__ && window.__TAURI_INTERNALS__.invoke) || null;
  const invoke = (cmd, args) => {
    if (ipcInvoke) return ipcInvoke(cmd, args || {});
    console.log("[mock invoke]", cmd, args);
    return Promise.resolve(null);
  };
  const logFrontend = msg => { if (ipcInvoke) ipcInvoke("log_msg", { msg: String(msg) }).catch(() => {}); };
  window.addEventListener("error", e => logFrontend("frontend error: " + e.message));
  const LS_KEY = "muse-switcher-fork-v2";
  let state;
  try {
    state = JSON.parse(localStorage.getItem(LS_KEY)) ||
      JSON.parse(localStorage.getItem("muse-switcher-fork-v1")) ||
      JSON.parse(localStorage.getItem("muse-desktop-shell-v1"));
  } catch (e) { state = null; }
  state = migrateState(state);
  const save = () => {
    snapshotTopLevel(state);
    try { localStorage.setItem(LS_KEY, JSON.stringify(state)); } catch (e) {}
  };
  save();

  let tabs = [];
  let activeSpaceId = null;
  let view = "chat";
  let chatOpened = false;
  let splitId = null;
  const CHAT_ID = "chat:main";
  const activeId = () => (view === "space" && activeSpaceId) ? activeSpaceId : CHAT_ID;
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  let loadTimer = null, loadingText = "";
  function showLoading(title) {
    loadingText = "Đang tải " + title + "…"; pushRailState();
    const el = $("loadState"); if (!el) return;
    el.textContent = "Đang tải " + title + "…";
    el.style.display = "inline";
    clearTimeout(loadTimer);
    loadTimer = setTimeout(() => {
      el.textContent = "Tải lâu — bấm ⟳ ở rail";
    }, 15000);
  }
  function hideLoading() {
    loadingText = ""; pushRailState();
    const el = $("loadState"); if (el) el.style.display = "none";
    clearTimeout(loadTimer);
  }
  function toast(msg) {
    const t = $("toast"); t.textContent = msg; t.style.display = "block";
    clearTimeout(t._h); t._h = setTimeout(() => t.style.display = "none", 3200);
  }
  function pushTags() {
    invoke("set_chat_tags", {
      stateJson: tagPayload(state), theme: state.theme,
    }).catch(e => logFrontend("set_chat_tags failed: " + e));
  }

  if (window.__TAURI__ && window.__TAURI__.event) {
    window.__TAURI__.event.listen("tab-page-load", e => {
      if (/Finished/.test(String(e.payload || ""))) hideLoading();
    }).catch(() => {});
    window.__TAURI__.event.listen("chat-tags-changed", e => {
      if (applyTagState(state, String(e.payload || ""))) {
        save();
        logFrontend("chat tags updated rev=" + state.rev);
      }
    }).catch(() => {});
    window.__TAURI__.event.listen("download-finished", e => {
      const parts = String(e.payload || "").split("|");
      if (parts[0] === "ok") toast("Đã tải về Downloads: " + (parts[1] || "file"));
      else toast("Tải file không thành công" + (parts[1] ? ": " + parts[1] : "") + ".");
    }).catch(() => {});
    window.__TAURI__.event.listen("tab-evicted", e => {
      const id = String(e.payload || "");
      const tab = tabs.find(t => t.id === id);
      if (!tab) return;
      closeTab(id);
      toast("Đã đóng tab " + tab.title + " lâu không dùng để nhẹ máy.");
    }).catch(() => {});
    window.__TAURI__.event.listen("shell-resized", () => queueLayout()).catch(() => {});
  }

  let lastLayoutKey = "";
  let shellOverlayOpen = false;
  function setShellOverlay(open) {
    if (shellOverlayOpen === open) return;
    shellOverlayOpen = open;
    pushLayout(true);
  }
  function pushLayout(force) {
    const contentEl = $("content"); if (!contentEl) return;
    const c = contentEl.getBoundingClientRect();
    const rects = {};
    if (shellOverlayOpen) {
      // Menu/dialog của shell phải hiện trên cùng: ẩn tạm webview con
      // (rect rỗng = backend hide), đóng menu/dialog thì khôi phục.
    } else if (splitId) {
      rects[CHAT_ID] = { x: c.x, y: c.y, width: c.width / 2, height: c.height };
      rects[splitId] = { x: c.x + c.width / 2, y: c.y, width: c.width / 2, height: c.height };
    } else if (view === "space" && activeSpaceId) {
      rects[activeSpaceId] = { x: c.x, y: c.y, width: c.width, height: c.height };
    } else if (chatOpened) {
      rects[CHAT_ID] = { x: c.x, y: c.y, width: c.width, height: c.height };
    }
    $("placeholder").style.display = chatOpened ? "none" : "flex";
    const key = JSON.stringify([rects, view, activeSpaceId, splitId]);
    if (!force && key === lastLayoutKey) return;
    lastLayoutKey = key;
    invoke("set_layout", { rects, active: activeId(), split: splitId }).catch(e => console.error(e));
  }
  let layoutQueued = false, layoutTrail = null;
  function queueLayout() {
    if (!layoutQueued) {
      layoutQueued = true;
      requestAnimationFrame(() => { layoutQueued = false; pushLayout(); });
    }
    clearTimeout(layoutTrail);
    layoutTrail = setTimeout(pushLayout, 280);
  }
  window.addEventListener("resize", queueLayout);
  if (window.ResizeObserver) new ResizeObserver(queueLayout).observe($("content"));

  let tabUseCounter = 0;
  function openSpace(slug) {
    const s = SPACES.find(x => x.slug === slug); if (!s) return;
    const id = "space:" + slug;
    const existing = tabs.find(t => t.id === id);
    if (existing) existing.lastUsed = ++tabUseCounter;
    else {
      tabs.push({ id, kind: "space", ref: slug, title: s.name,
        url: spaceUrl(slug), lastUsed: ++tabUseCounter });
      activeSpaceId = id; view = "space";
      if (splitId) splitId = id;
      const r = evictLruSpaceTabs(tabs, activeSpaceId, splitId);
      tabs = r.tabs;
      for (const ev of r.evicted) {
        invoke("close_tab", { id: ev.id }).catch(() => {});
        toast("Đã đóng tab " + ev.title + " lâu không dùng để nhẹ máy.");
      }
      renderAll(); pushLayout(true);
      invoke("open_tab", { id, url: spaceUrl(slug) })
        .then(() => { pushLayout(true); queueLayout(); })
        .catch(e => toast("Không mở được tab: " + e));
    }
    activeSpaceId = id; view = "space";
    if (splitId && splitId !== id) splitId = id;
    showLoading(s.name);
    renderAll();
  }
  function openFeed() {
    const existing = tabs.find(t => t.id === FEED_ID);
    if (existing) existing.lastUsed = ++tabUseCounter;
    else {
      tabs.push({ id: FEED_ID, kind: "feed", ref: "feed", title: "Feed",
        url: FEED_URL, lastUsed: ++tabUseCounter });
      activeSpaceId = FEED_ID; view = "space";
      renderAll(); pushLayout(true);
      invoke("open_tab", { id: FEED_ID, url: FEED_URL })
        .then(() => { pushLayout(true); queueLayout(); })
        .catch(e => toast("Không mở được Feed: " + e));
    }
    activeSpaceId = FEED_ID; view = "space";
    if (splitId && splitId !== FEED_ID) splitId = FEED_ID;
    showLoading("Feed");
    logFrontend("feed action open-tab " + FEED_URL +
      (existing ? " (tab cũ)" : " (tab mới)"));
    renderAll();
  }
  function openChat() {
    view = "chat";
    if (!chatOpened) {
      chatOpened = true;
      renderAll(); pushLayout(true);
      invoke("open_tab", { id: CHAT_ID, url: HOME_URL })
        .then(() => { pushLayout(true); queueLayout(); pushTags(); })
        .catch(e => toast("Không mở được chat: " + e));
    }
    renderAll();
  }
  function closeTab(id) {
    if (id === CHAT_ID) return; // tab Chat luôn ghim, không đóng được
    const r = closeSpaceTabState(tabs, activeSpaceId, view, id);
    tabs = r.spaceTabs; activeSpaceId = r.activeSpaceId; view = r.view;
    if (splitId === id) splitId = null;
    invoke("close_tab", { id }).catch(() => {});
    renderAll();
  }

  /* ---------- accounts ---------- */
  let switchingAccount = false;
  async function switchAccount(accountId) {
    if (switchingAccount) return;
    const target = state.accounts.find(a => a.id === accountId);
    if (!target) return;
    if (accountId === state.activeAccountId) {
      toast("Đang dùng " + target.name + " rồi bro.");
      return;
    }
    switchingAccount = true;
    showLoading(target.name);
    try {
      await invoke("set_active_account",
        { account_id: accountId, accountId: accountId });
    } catch (e) {
      switchingAccount = false; hideLoading();
      toast("Không chuyển được sang " + target.name + ": " + e +
        " — vẫn đang ở " + activeAccount(state).name + ".");
      return;
    }
    const oldTabIds = tabs.map(t => t.id);
    if (chatOpened) oldTabIds.push(CHAT_ID);
    switchAccountState(state, accountId);
    tabs = []; activeSpaceId = null; splitId = null; view = "chat";
    chatOpened = false;
    save(); renderAll();
    for (const id of oldTabIds) invoke("close_tab", { id }).catch(() => {});
    logFrontend("switched account -> " + accountId);
    toast("Đã chuyển sang " + target.name +
      " — đăng nhập Muse của account này nếu được hỏi.");
    pushTags();
    openChat();
    switchingAccount = false;
  }
  function accountMenu(e, acc) {
    showMenu(e.clientX, e.clientY, [
      { head: acc.name + (acc.id === state.activeAccountId ? " · đang dùng" : "") },
      { label: "Chuyển sang account này", fn: () => switchAccount(acc.id) },
      { label: "Đổi tên account", fn: () =>
          promptDialog("Đổi tên account", "Tên account", acc.name, v => {
            renameAccount(state, acc.id, v); save(); renderAll();
          }) },
      { sep: true },
      { label: "Thêm account", fn: addAccountDialog },
    ]);
  }
  function addAccountDialog() {
    promptDialog("Thêm account", "Tên account",
      "Account " + (state.accounts.length + 1), v => {
        const acc = addAccount(state, v);
        save(); renderAll();
        switchAccount(acc.id);
      });
  }
  function renderAccounts() {
    const acc = activeAccount(state);
    const bar = $("railAccounts"); bar.innerHTML = "";
    for (const a of state.accounts) {
      const b = document.createElement("button");
      b.className = "bar-btn account-btn" + (a.id === acc.id ? " open" : "");
      b.dataset.accountId = a.id;
      b.title = a.name + (a.id === acc.id ? " (đang dùng)" : " — bấm để chuyển");
      b.setAttribute("aria-label", b.title);
      b.innerHTML = esc(accountInitials(a.name)) +
        (a.id === acc.id ? '<span class="dot"></span>' : "");
      b.onclick = () => switchAccount(a.id);
      b.oncontextmenu = e => { e.preventDefault(); accountMenu(e, a); };
      bar.appendChild(b);
    }
  }

  function renderPins() {
    const wrap = $("railPins"); wrap.innerHTML = "";
    for (const slug of state.pins) {
      const s = SPACES.find(x => x.slug === slug); if (!s) continue;
      const b = document.createElement("button");
      const isActive = view === "space" && activeSpaceId === "space:" + slug;
      b.className = "bar-btn" + (tabs.find(t => t.id === "space:" + slug) ? " open" : "");
      b.title = s.name; b.setAttribute("aria-label", s.name);
      if (CLAY_SLUGS.includes(slug)) {
        b.classList.add("pin-clay");
        const img = document.createElement("img");
        img.className = "clay"; img.alt = ""; img.draggable = false;
        img.src = "assets/clay-icons/" + slug + ".png";
        img.onerror = () => { b.classList.remove("pin-clay");
          b.style.background = s.color; b.style.color = "#fff";
          b.style.borderColor = s.color;
          b.innerHTML = esc(s.abbr) + (isActive ? '<span class="dot"></span>' : ""); };
        b.appendChild(img);
        if (isActive) b.insertAdjacentHTML("beforeend", '<span class="dot"></span>');
      } else {
        b.textContent = s.abbr;
        b.style.background = s.color; b.style.color = "#fff"; b.style.borderColor = s.color;
        if (isActive) b.innerHTML = esc(s.abbr) + '<span class="dot"></span>';
      }
      b.onclick = () => openSpace(slug);
      b.oncontextmenu = e => { e.preventDefault(); showMenu(e.clientX, e.clientY, [
        { label: "Mở " + s.name, fn: () => openSpace(slug) },
        { label: "Bỏ ghim khỏi rail", fn: () => { togglePin(state, slug); save(); renderAll(); } },
      ]); };
      wrap.appendChild(b);
    }
  }

  function renderTabs() {
    const wrap = $("tabs"); wrap.innerHTML = "";
    // Tab Chat LUÔN GHIM đầu thanh tab: cố định vị trí, không nút ×,
    // luôn hiện kể cả chưa mở Space nào (bro chốt 2026-12-18).
    const chatEl = document.createElement("div");
    chatEl.className = "tab pinned" + (view === "chat" ? " active" : "");
    chatEl.id = "chatTab";
    chatEl.title = "Chat Muse (tab luôn ghim)";
    chatEl.innerHTML = '<span class="kind">Chat</span>' +
      '<span class="title">Chat</span><span class="pin" aria-hidden="true">📌</span>';
    chatEl.onclick = () => openChat();
    wrap.appendChild(chatEl);
    for (const t of tabs) {
      const el = document.createElement("div");
      el.className = "tab" + (view === "space" && t.id === activeSpaceId ? " active" : "");
      el.title = t.title;
      el.dataset.slug = t.ref || "";
      // 1.4.8: tab Space active viền trên màu icon; biến inline
      // --tab-accent chỉ đặt cho slug có màu, còn lại theme tím.
      if (t.kind === "space" && TAB_ACCENTS[t.ref])
        el.style.setProperty("--tab-accent", TAB_ACCENTS[t.ref]);
      // 1.4.6: bỏ nhãn SPACE (tab Space chỉ tên+×); CHAT/FEED giữ.
      el.innerHTML = (t.kind === "feed" ? '<span class="kind">Feed</span>' : "") +
        '<span class="title">' +
        esc(t.title) + '</span><button class="x" title="Đóng tab" aria-label="Đóng tab ' +
        esc(t.title) + '">×</button>';
      el.onclick = e => { if (e.target.closest(".x")) return;
        t.lastUsed = ++tabUseCounter;
        activeSpaceId = t.id; view = "space"; if (splitId) splitId = t.id; renderAll(); };
      el.querySelector(".x").onclick = e => { e.stopPropagation(); closeTab(t.id); };
      wrap.appendChild(el);
    }
    const activeEl = wrap.querySelector(".tab.active");
    if (activeEl) requestAnimationFrame(() =>
      activeEl.scrollIntoView({ block: "nearest", inline: "end" }));
    $("feedBtn").classList.toggle("open",
      view === "space" && activeSpaceId === FEED_ID);
    $("splitBtn").classList.toggle("on", !!splitId);
    $("splitDivider").style.display = splitId ? "block" : "none";
  }

  /* 1.4.3: rail là child webview overlay riêng (che rail gốc);
     shell đẩy state sang, nhận hành động bấm từ rail. */
  function pushRailState() {
    const payload = {
      theme: state.theme,
      feedActive: view === "space" && activeSpaceId === FEED_ID,
      split: !!splitId,
      loading: loadingText,
      pins: state.pins.map(slug => {
        const sp = SPACES.find(x => x.slug === slug);
        return sp && { slug, name: sp.name, abbr: sp.abbr, color: sp.color,
          open: !!tabs.find(t => t.id === "space:" + slug),
          active: view === "space" && activeSpaceId === "space:" + slug };
      }).filter(Boolean),
      accounts: state.accounts.map(a => ({
        id: a.id, name: a.name, initials: accountInitials(a.name),
        active: a.id === state.activeAccountId })),
    };
    invoke("rail_state", { stateJson: JSON.stringify(payload) }).catch(() => {});
  }
  if (window.__TAURI__ && window.__TAURI__.event) {
    window.__TAURI__.event.listen("rail-action", e => {
      const raw = String(e.payload || "");
      const i = raw.indexOf("|");
      const action = i < 0 ? raw : raw.slice(0, i);
      const arg = i < 0 ? "" : raw.slice(i + 1);
      if (action === "ready") pushRailState();
      else if (action === "feed") openFeed();
      else if (action === "open-space") openSpace(arg);
      else if (action === "add-pin") $("addPinBtn").click();
      else if (action === "reload") $("reloadBtn").click();
      else if (action === "split") $("splitBtn").click();
      else if (action === "fullscreen") toggleFull(undefined, "button");
      else if (action === "fullscreen-esc") {
        if (document.body.classList.contains("fullscreen"))
          toggleFull(false, "esc");
      }
      else if (action === "fullscreen-f11") toggleFull(undefined, "f11");
      else if (action === "theme") $("themeBtn").click();
      else if (action === "add-account") addAccountDialog();
      else if (action === "account") switchAccount(arg);
      else if (action === "pin-menu") {
        const [slug, x, y] = arg.split("|");
        const sp = SPACES.find(v => v.slug === slug);
        if (sp) showMenu(Number(x) || 70, Number(y) || 70, [
          { label: "Mở " + sp.name, fn: () => openSpace(slug) },
          { label: "Bỏ ghim khỏi rail",
            fn: () => { togglePin(state, slug); save(); renderAll(); } },
        ]);
      } else if (action === "account-menu") {
        const [id, x, y] = arg.split("|");
        const acc = state.accounts.find(a => a.id === id);
        if (acc) accountMenu({ clientX: Number(x) || 70,
          clientY: Number(y) || 70 }, acc);
      }
    }).catch(() => {});
  }

  function renderAll() {
    document.documentElement.dataset.theme = state.theme;
    renderAccounts(); renderPins(); renderTabs();
    pushRailState();
    queueLayout();
  }

  /* ---------- menus & dialogs (ẩn tạm webview con để không bị che) ---------- */
  function showMenu(x, y, items) {
    const m = $("menu"); m.innerHTML = "";
    for (const it of items) {
      if (it.sep) { const d = document.createElement("div"); d.className = "sep"; m.appendChild(d); continue; }
      if (it.head) { const d = document.createElement("div"); d.className = "head"; d.textContent = it.head; m.appendChild(d); continue; }
      const b = document.createElement("button"); b.textContent = it.label;
      b.onclick = () => { hideMenu(); it.fn && it.fn(); };
      m.appendChild(b);
    }
    m.style.display = "block";
    setShellOverlay(true);
    m.style.left = Math.max(8, Math.min(x, innerWidth - m.offsetWidth - 8)) + "px";
    m.style.top = Math.max(8, Math.min(y, innerHeight - m.offsetHeight - 10)) + "px";
  }
  function hideMenu() { const was = $("menu").style.display !== "none"; $("menu").style.display = "none"; if (was && $("overlay").style.display !== "flex") setShellOverlay(false); }
  document.addEventListener("click", e => { if (!e.target.closest("#menu")) hideMenu(); });
  function dialog(html) { $("dialog").innerHTML = html; $("overlay").style.display = "flex"; setShellOverlay(true); }
  function closeDialog() { const was = $("overlay").style.display === "flex"; $("overlay").style.display = "none"; if (was) setShellOverlay(false); }
  $("overlay").addEventListener("click", e => { if (e.target === $("overlay")) closeDialog(); });
  function promptDialog(title, label, value, onOk) {
    dialog("<h2>" + esc(title) + '</h2><label>' + esc(label) + '</label><input type="text" id="dlgInput" value="' + esc(value || "") + '">' +
      '<div class="row"><button class="btn" id="dlgCancel">Huỷ</button><button class="btn primary" id="dlgOk">Lưu</button></div>');
    const input = $("dlgInput"); input.focus(); input.select();
    $("dlgCancel").onclick = closeDialog;
    $("dlgOk").onclick = () => { const v = input.value.trim(); closeDialog(); if (v) onOk(v); };
    input.onkeydown = e => { if (e.key === "Enter") $("dlgOk").click(); };
  }

  /* ---------- wiring ---------- */
  $("themeBtn").onclick = () => {
    state.theme = nextTheme(state.theme); save(); renderAll(); pushTags();
    toast(state.theme === "discord" ? "Theme Discord tối" : "Theme gốc Muse");
  };
  $("feedBtn").onclick = () => openFeed();
  $("addAccountBtn").onclick = () => addAccountDialog();
  $("addPinBtn").onclick = () => {
    dialog("<h2>Ghim Space lên rail trái</h2><p>Tối đa " + MAX_PINS + " Space. Bấm để ghim/bỏ ghim.</p>" +
      '<div class="pin-grid">' + SPACES.map(s =>
        '<button data-slug="' + s.slug + '"><span class="space-ico" style="background:' + s.color + '">' + esc(s.abbr) +
        "</span><span>" + esc(s.name) + (state.pins.includes(s.slug) ? " ★" : "") + "</span></button>").join("") +
      '</div><div class="row"><button class="btn primary" id="dlgOk">Xong</button></div>');
    $("dialog").querySelectorAll("[data-slug]").forEach(b => b.onclick = () => {
      const r = togglePin(state, b.dataset.slug);
      if (!r.ok) { toast("Rail tối đa " + MAX_PINS + " Space — bỏ ghim bớt đã bro."); return; }
      save(); renderAll(); $("addPinBtn").click();
    });
    $("dlgOk").onclick = closeDialog;
  };
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") {
      hideMenu(); closeDialog();
      if (document.body.classList.contains("fullscreen"))
        toggleFull(false, "esc");
    } else if (e.key === "F11") {
      e.preventDefault(); toggleFull(undefined, "f11");
    }
  });
  // 1.4.5: Esc/F11 khi focus ở tab nội dung/composer/iframe Space
  // không tới shell webview (log Duy: rail-action fullscreen rồi
  // không thoát được). Backend bắt phím toàn cục (chỉ khi cửa sổ
  // app đang foreground) và phát sự kiện này về shell.
  if (window.__TAURI__ && window.__TAURI__.event) {
    window.__TAURI__.event.listen("fullscreen-key", e => {
      const src = String(e.payload || "esc");
      if (src === "f11") toggleFull(undefined, "f11");
      else if (document.body.classList.contains("fullscreen"))
        toggleFull(false, src);
    }).catch(() => {});
  }
  $("reloadBtn").onclick = () => invoke("tab_reload", { id: activeId() }).catch(() => {});
  $("splitBtn").onclick = () => {
    if (splitId) { splitId = null; renderAll(); return; }
    const space = tabs.find(t => t.id === activeSpaceId) || tabs[0];
    if (!space) { toast("Mở một Space trước, rồi bấm split để xem cạnh chat."); return; }
    splitId = space.id; activeSpaceId = space.id; view = "space"; renderAll();
  };
  function toggleFull(force, source) {
    document.body.classList.toggle("fullscreen", force);
    invoke("set_fullscreen", {
      on: document.body.classList.contains("fullscreen"),
      source: source || "button",
    }).catch(() => {});
    queueLayout();
    // Layout đổi xong (tabbar ẩn/hiện) đo lại lần nữa cho chắc.
    requestAnimationFrame(() => queueLayout());
  }
  $("fullBtn").onclick = () => toggleFull(undefined, "button");

  invoke("set_active_account", { account_id: state.activeAccountId,
    accountId: state.activeAccountId }).catch(e =>
    logFrontend("startup set_active_account failed: " + e));
  pushTags();
  renderAll();
  // 1.4.9: vừa tự cập nhật ngầm xong thì báo một lần.
  invoke("take_update_toast").then(v => {
    if (v) toast("Đã cập nhật lên " + v);
  }).catch(() => {});
  if (!ipcInvoke) {
    const ph = $("placeholder");
    if (ph) ph.innerHTML = "<b>Không kết nối được lõi app (IPC)</b><span>Tab Muse không mở được. Hãy gửi file log cạnh file exe cho Quill.</span>";
    toast("Lỗi IPC: không gọi được lõi app");
  } else {
    logFrontend("shell frontend ready, ipc ok");
  }
  openChat();
}
