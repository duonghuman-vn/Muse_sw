const assert = require("assert");
const L = require("../src/app.js");

// Seed: 6 tag đa sắc, 26 chat gắn sẵn, theme Discord, 2 account
const s = L.seedState();
assert.strictEqual(s.theme, "discord");
assert.strictEqual(s.tags.length, 6, "6 seed tags");
assert.strictEqual(Object.keys(s.assign).length, 26, "26 chats assigned");
assert.strictEqual(new Set(s.tags.map(t => t.color)).size, 6, "tag colours distinct");
assert.strictEqual(s.accounts.length, 2);
assert.deepStrictEqual(s.pins, ["tong-hop-link", "thu-ky", "musespend", "habit-tracker"]);
assert.strictEqual(L.SPACES.length, 11, "11 spaces");
assert.strictEqual(L.spaceUrl("museskills"), "https://muse.ai/space/museskills");

// Account 2: cùng seed tag, chưa gắn chat nào; tag riêng theo account
assert.strictEqual(L.switchAccountState(s, "account-2"), true);
assert.strictEqual(Object.keys(s.assign).length, 0, "account 2 empty assign");
s.assign["Chat riêng"] = "clerk"; s.rev = 5;
assert.strictEqual(L.switchAccountState(s, "account-1"), true);
assert.strictEqual(Object.keys(s.assign).length, 26, "account 1 assign intact");
assert.strictEqual(L.switchAccountState(s, "account-2"), true);
assert.strictEqual(s.assign["Chat riêng"], "clerk", "account 2 tag kept");
L.switchAccountState(s, "account-1");

// applyTagState: đúng account + rev mới hơn mới nhận
const payload = JSON.stringify({ accountId: "account-1", rev: 99,
  tags: s.tags, assign: { SSH: "ide" } });
assert.strictEqual(L.applyTagState(s, payload), true);
assert.deepStrictEqual(s.assign, { SSH: "ide" });
assert.strictEqual(L.applyTagState(s, payload), false, "same rev rejected");
assert.strictEqual(L.applyTagState(s, JSON.stringify(
  { accountId: "account-2", rev: 100, tags: [], assign: {} })), false,
  "other account rejected");
assert.strictEqual(L.applyTagState(s, "not json"), false);

// Migration config cũ gom nhóm -> tag theo tên, giữ account/ghim
const old = {
  theme: "light", hideClaudeChrome: false,
  pins: ["musespend"],
  accounts: [{ id: "account-1", name: "Account 1" },
             { id: "account-2", name: "Account 2" }],
  activeAccountId: "account-1",
  groups: [
    { id: "clerk", name: "MuseClerk / thư ký", tag: "Thư ký",
      chats: [{ id: "a", name: "Clerk" }, { id: "b", name: "SSH" }] },
    { id: "custom", name: "Việc riêng", tag: "Riêng",
      chats: [{ id: "c", name: "Chat X" }] },
  ],
  accountData: { "account-2": { pins: ["thu-ky"], groups: [
    { id: "ide", name: "IDE", chats: [{ id: "d", name: "SSH" }] }] } },
};
const m = L.migrateState(JSON.parse(JSON.stringify(old)));
assert.strictEqual(m.theme, "discord", "migration defaults Discord");
assert.strictEqual(m.assign["Clerk"], "clerk");
assert.strictEqual(m.assign["Chat X"], "custom");
assert.deepStrictEqual(m.pins, ["musespend"]);
assert.strictEqual(m.tags.find(t => t.id === "clerk").color, "#c2410c");
L.switchAccountState(m, "account-2");
assert.strictEqual(m.assign["SSH"], "ide", "account 2 migrated separately");
assert.deepStrictEqual(m.pins, ["thu-ky"]);

// pins max 6, theme toggle, rect DPI, LRU, close tab
const p = L.seedState();
assert.strictEqual(L.togglePin(p, "museskills").ok, true);
assert.strictEqual(L.togglePin(p, "quill-ide").ok, true);
assert.strictEqual(L.togglePin(p, "musedesign").ok, false, "7th pin blocked");
assert.strictEqual(L.nextTheme("discord"), "light");
assert.strictEqual(L.nextTheme("light"), "discord");
assert.deepStrictEqual(L.physicalRect({ x: 64, y: 52, width: 100, height: 50 }, 1.75),
  { x: 112, y: 91, width: 175, height: 88 });
let tabs = Array.from({ length: 8 }, (_, i) =>
  ({ id: "space:s" + i, lastUsed: i }));
let r = L.evictLruSpaceTabs(tabs, "space:s7", null, 6);
assert.strictEqual(r.tabs.length, 6);
assert.deepStrictEqual(r.evicted.map(t => t.id), ["space:s0", "space:s1"]);
let c = L.closeSpaceTabState(
  [{ id: "space:a" }, { id: "space:b" }], "space:b", "space", "space:b");
assert.strictEqual(c.activeSpaceId, "space:a");
c = L.closeSpaceTabState([{ id: "space:a" }], "space:a", "space", "space:a");
assert.strictEqual(c.view, "chat");
// 1.4.0: đóng tab Space đang xem -> tab Space TRƯỚC; đóng tab không
// xem không đổi view/active (tab Chat ghim là đích cuối khi hết Space)
c = L.closeSpaceTabState(
  [{ id: "space:a" }, { id: "space:b" }, { id: "space:c" }],
  "space:b", "space", "space:b");
assert.strictEqual(c.activeSpaceId, "space:a");
assert.strictEqual(c.view, "space");
c = L.closeSpaceTabState(
  [{ id: "space:a" }, { id: "space:b" }], "space:b", "space", "space:a");
assert.strictEqual(c.activeSpaceId, "space:b");
assert.strictEqual(c.view, "space");
c = L.closeSpaceTabState(
  [{ id: "space:a" }], "space:a", "chat", "space:a");
assert.strictEqual(c.view, "chat");

// add/rename account
const acc = L.addAccount(p, "Account phụ");
assert.strictEqual(acc.id, "account-3");
assert.strictEqual(L.renameAccount(p, acc.id, "Phụ 2"), true);
assert.strictEqual(L.accountInitials("Account 1"), "A1");

console.log("ALL LOGIC TESTS PASS");
