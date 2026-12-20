"use strict";
/* Muse Switcher Fork 1.4.4 — lớp chèn vào muse.ai.
 *
 * Bro Duy chốt 2026-12-18 (kèm ảnh rail gốc): ẩn thanh rail dọc gốc
 * của Muse, thay bằng rail dọc mới của shell (Space ghim + Feed);
 * thanh ngang chỉ chứa tab. Lớp này:
 *   1. Ẩn CHỈ rail dọc gốc (cột icon hẹp mép trái) trong mọi tab
 *      chat/Space/Feed, từ document_start (style nạp đồng bộ +
 *      observer ẩn trước paint + dấu ẩn dính không flip-flop),
 *      đồng thời dịch nội dung lấp chỗ rail (chatlist/content
 *      branch bỏ inset bằng bề ngang rail) — không cột trống đen.
 *      Danh sách chat/sidebar, panel phải, composer giữ nguyên.
 *   2. Nhuộm theme Discord tối bằng CSS (màu/bo góc/font).
 *   3. Gắn pill tag màu cạnh tên chat + lọc/tìm + gắn/đổi/bỏ tag.
 * Không ẩn trên trang đăng nhập, không chèn vào iframe Space
 * (/library/). Không đọc nội dung tin nhắn: chỉ tên chat cột trái.
 * Chẩn đoán rail qua __museRailDiag (Rust ghi rail-diag vào log).
 */
(function () {
  // 1.4.2: diag boot ghi NGAY, trước mọi thao tác DOM. Bản 1.4.1
  // chết im lặng trên trang thật (log no-diag/no-rail-diag, tag +
  // ẩn rail biến mất) trong khi mock pass: lỗi sớm ở document_start
  // (documentElement/head chưa có, style bị CSP/TrustedTypes chặn)
  // làm cả IIFE văng sau khi đã set __museTagsInstalled=true, nên
  // mọi lần eval sau (load-finished, set_chat_tags) đều bị guard
  // chặn và không bao giờ tự hồi. Nay: guard chỉ chặn khi bản cũ
  // còn sống thật (có __museTagsApply); cờ installed chỉ set khi
  // start đã lên lịch; mọi lỗi sớm ghi vào diag thay vì nuốt mất.
  function bootDiag(stage, err) {
    try {
      window.__museTagsDiag = JSON.stringify({
        version: "1.4.10-fork", stage: stage, entries: 0, pills: 0,
        rightPanelHidden: false, filter: "all",
        path: location.pathname, readyState: document.readyState,
        error: err ? String(err && err.message || err).slice(0, 200) : null
      });
      if (!window.__museRailDiag) window.__museRailDiag = JSON.stringify({
        version: "1.4.10-fork", stage: stage, path: location.pathname,
        railFound: 0, railWidth: 0, shifted: 0, hidden: 0,
        error: err ? String(err && err.message || err).slice(0, 200) : null
      });
    } catch (e) {}
  }
  bootDiag("boot", null);
  if (window.__museTagsInstalled && window.__museTagsApply) {
    try { window.__museTagsApply(); } catch (e) { bootDiag("reapply-error", e); }
    return;
  }
  // Cờ cũ còn mà apply mất = bản trước chết giữa chừng: cài lại.
  window.__museTagsInstalled = false;
  try {

  var PALETTE = ["#c81e1e", "#c2410c", "#b45309", "#a16207", "#4d7c0f",
    "#15803d", "#047857", "#0f766e", "#0e7490", "#0369a1", "#1d4ed8",
    "#4338ca", "#6d28d9", "#9333ea", "#a21caf", "#be185d", "#be123c",
    "#92400e", "#334155", "#0f172a"];
  var UI_LABELS = { "chats": 1, "new chat": 1, "search": 1, "spaces": 1,
    "library": 1, "feed": 1, "settings": 1, "invite": 1, "home": 1,
    "ideas": 1, "goals": 1, "scheduled tasks": 1, "connected": 1,
    "tất cả": 1, "chưa gắn": 1 };

  var state = window.__MUSE_TAG_STATE__ || { tags: [], assign: {}, rev: 0 };
  var filter = "all";       // all | none | tagId
  var query = "";
  var applying = false;
  var observer = null;

  function norm(s) { return (s || "").replace(/\s+/g, " ").trim(); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function tagById(id) {
    for (var i = 0; i < state.tags.length; i++)
      if (state.tags[i].id === id) return state.tags[i];
    return null;
  }
  function eligible() {
    if (location.hostname !== "muse.ai" &&
        location.hostname !== "localhost" &&
        location.hostname !== "127.0.0.1") return false;
    if (/^\/space\//.test(location.pathname)) return false; // Space giữ UI riêng
    if (document.querySelector('input[type="password"]')) return false;
    return true;
  }
  /* ---------- ẩn rail dọc gốc (1.4.1, chống chết injection 1.4.2) ---------- */
  var RAIL_MARK = "data-muse-rail-hidden";
  var RAIL_SHIFT = "data-muse-rail-shift";
  var railFound = [], railShifted = 0, railWidth = 0;
  function railEligible() {
    if (location.hostname !== "muse.ai" &&
        location.hostname !== "localhost" &&
        location.hostname !== "127.0.0.1") return false;
    if (/^\/library\//.test(location.pathname)) return false;
    if (/(^|\/)(login|signin|sign-in|auth|oauth|register|signup)(\/|$)/i
        .test(location.pathname)) return false;
    if (document.querySelector('input[type="password"]')) return false;
    return true;
  }
  // Style nạp ĐỒNG BỘ lúc script chạy (initialization script,
  // document_start) nên dấu ẩn có hiệu lực trước paint đầu tiên;
  // webview còn bị Rust gate ẩn tới load-finished nên không flash.
  function ensureRailStyle() {
    // document_start trên WebView2: head/documentElement có thể chưa
    // tồn tại, hoặc CSP/TrustedTypes của trang chặn style chèn.
    // Không bao giờ để việc này giết cả lớp tag: ẩn rail còn có
    // display:none inline trên từng phần tử (applyRailHide).
    try {
      var host = document.head || document.documentElement;
      if (!host) return false;
      var el = document.getElementById("muse-rail-hide");
      if (!el) {
        el = document.createElement("style");
        el.id = "muse-rail-hide";
        el.textContent = "[" + RAIL_MARK + "]{display:none!important}";
        host.appendChild(el);
      }
      return true;
    } catch (e) { return false; }
  }
  ensureRailStyle();
  function isRailCandidate(el, vw, vh) {
    if (el.hasAttribute(RAIL_MARK)) return true; // dấu dính
    var r = el.getBoundingClientRect();
    if (r.left > 16 || r.width < 40 || r.width > 110 ||
        r.height < vh * 0.5) return false;
    if (el.querySelector("textarea,input,form")) return false;
    var buttons = el.querySelectorAll("button,a[href]").length;
    var text = norm(el.textContent);
    // Rail icon: nhiều nút, ít chữ. Cột trống/gap: không nút/chữ/media.
    if (buttons >= 3 && text.length <= 240) return true;
    if (buttons === 0 && !text &&
        !el.querySelector("img,canvas,video,svg")) return true;
    return false;
  }
  function clearRailMarks() {
    document.querySelectorAll("[" + RAIL_MARK + "],[" + RAIL_SHIFT + "]")
      .forEach(function (el) {
        el.removeAttribute(RAIL_MARK);
        try { el.style.removeProperty("display"); } catch (e) {}
        if (el.hasAttribute(RAIL_SHIFT)) {
          el.removeAttribute(RAIL_SHIFT);
          el.style.removeProperty("left");
          el.style.removeProperty("margin-left");
          el.style.removeProperty("padding-left");
          el.style.removeProperty("grid-template-columns");
        }
      });
    railFound = []; railShifted = 0; railWidth = 0;
  }
  function applyRailHide() {
    // 1.4.4: KHÔNG ẩn/dịch rail trong DOM nữa (ẩn DOM thất bại trên
    // máy Duy 1.4.1/1.4.2). Rail gốc được CHE bằng rail shell lớp
    // phủ + dịch webview nội dung sang trái ở backend. Lớp này chỉ
    // ĐO bề ngang rail gốc để backend tinh chỉnh offset che; layout
    // trang giữ nguyên nên không cắt nội dung hai mép.
    if (!document.body) return;
    if (!railEligible()) { railFound = []; publishRailDiag(); return; }
    var vw = window.innerWidth || 0, vh = window.innerHeight || 0;
    var found = [], measured = 0;
    document.querySelectorAll(
      "aside,nav,section,div,[role='navigation']").forEach(function (el) {
        if (el.closest("#muse-tag-filterbar,#muse-tag-menu,#muse-tag-modal"))
          return;
        if (!isRailCandidate(el, vw, vh)) return;
        var r0 = el.getBoundingClientRect();
        if (r0.width > 110) return;
        measured = Math.max(measured, Math.round(r0.width));
        found.push(el.tagName);
      });
    railFound = found;
    if (measured >= 40 && measured <= 110) railWidth = measured;
    railShifted = 0;
    publishRailDiag();
  }
  function publishRailDiag() {
    window.__museRailDiag = JSON.stringify({
      version: "1.4.10-fork", path: location.pathname,
      railFound: railFound.length, railWidth: railWidth,
      shifted: railShifted,
      hidden: 0, coverMeasure: true
    });
  }
  function publish() {
    state.rev = (state.rev || 0) + 1;
    window.__MUSE_TAG_STATE__ = state;
  }
  window.__museTagsGetState = function () {
    return JSON.stringify(state);
  };
  window.__museTagsSetState = function (next) {
    if (!next || !Array.isArray(next.tags)) return;
    // Không ghi đè thay đổi mới hơn vừa làm trong trang.
    if ((next.rev || 0) < (state.rev || 0) &&
        next.accountId === state.accountId) return;
    state = next;
    window.__MUSE_TAG_STATE__ = state;
    apply();
  };

  /* ---------- CSS theme Discord (chỉ màu/bo góc/font) ---------- */
  var THEME_CSS = [
    "html,body{background:#313338!important;color:#f2f3f5!important;",
    "font-family:'Segoe UI',system-ui,-apple-system,sans-serif!important}",
    "nav,aside,[data-sidebar],[class*=sidebar],[class*=chatlist],[class*=chat-list]{background:#2b2d31!important;color:#f2f3f5!important}",
    "main,[role=main]{background:#313338!important;color:#f2f3f5!important}",
    "a{color:#dbdee1}",
    "textarea,input[type=text],input[type=search]{background:#383a40!important;",
    "color:#f2f3f5!important;border-radius:12px!important}",
    "textarea::placeholder,input::placeholder{color:#b5bac1!important}",
    "::-webkit-scrollbar{width:8px;height:8px}",
    "::-webkit-scrollbar-thumb{background:#1a1b1e;border-radius:999px}",
    "::-webkit-scrollbar-track{background:transparent}",
    /* phần tử của lớp tag */
    ".muse-tag-pill{display:inline-flex;align-items:center;flex:0 0 auto;",
    "margin-left:6px;padding:2px 7px;border-radius:999px;color:#fff;",
    "font-size:10px;font-weight:700;line-height:1.5;white-space:nowrap}",
    ".muse-tag-menu-btn{flex:0 0 auto;width:24px;height:24px;border-radius:7px;",
    "background:transparent;border:none;color:#c4c9ce;cursor:pointer;",
    "opacity:0;font-size:14px;line-height:1}",
    "[data-muse-tag-entry]:hover .muse-tag-menu-btn{opacity:1}",
    ".muse-tag-menu-btn:hover{background:#404249;color:#fff}",
    /* 1.4.7: sửa CSS thanh tag vỡ ở 1.4.6 — khối flex-wrap/padding/
       background bị tách thành đoạn CSS không selector khi chèn rule
       ẩn lớp tag, trình duyệt bỏ cả khối: thanh tag thành flex nowrap
       không padding, ô tìm kiếm bị cắt, chips bị ép cột hẹp dọc chồng
       nhau ở mép phải (ảnh Duy 2026-12-19). Gộp trọn vào rule chính. */
    "#muse-tag-filterbar{position:fixed;z-index:2147482000;display:flex;",
    "flex-wrap:wrap;gap:6px;padding:8px;align-items:center;",
    "box-sizing:border-box;background:#2b2d31;",
    "border-bottom:1px solid #1e1f22;transition:opacity .12s ease}",
    /* 1.4.6: panel xem file chi tiết mở -> ẩn lớp tag (Duy gợi ý
       opacity=0) + không bắt chuột, đóng panel hiện lại nguyên trạng */
    "html[data-muse-tag-detail='1'] #muse-tag-filterbar,",
    "html[data-muse-tag-detail='1'] .muse-tag-pill,",
    "html[data-muse-tag-detail='1'] .muse-tag-menu-btn{",
    "opacity:0!important;pointer-events:none!important}",
    "#muse-tag-filterbar .mt-chip{flex:0 0 auto;white-space:nowrap;",
    "box-sizing:border-box;border:1px solid #1e1f22;background:#1e1f22;",
    "color:#f2f3f5;border-radius:999px;padding:4px 10px;font-size:11px;",
    "font-weight:700;cursor:pointer;min-height:28px}",
    "#muse-tag-filterbar .mt-chip.on{outline:2px solid #5865f2;outline-offset:1px}",
    "#muse-tag-filterbar input{flex:1 1 100%;min-width:0;box-sizing:border-box;",
    "min-height:34px;padding:0 10px;",
    "border:1px solid #1e1f22;background:#1e1f22!important}",
    "#muse-tag-menu,#muse-tag-modal{position:fixed;z-index:2147483000;",
    "background:#2b2d31;color:#f2f3f5;border:1px solid #1e1f22;border-radius:12px;",
    "box-shadow:0 12px 36px rgba(0,0,0,.5);font-family:'Segoe UI',system-ui,sans-serif}",
    "#muse-tag-menu{width:240px;padding:6px}",
    "#muse-tag-menu button{display:flex;align-items:center;gap:8px;width:100%;",
    "text-align:left;background:none;border:none;color:#f2f3f5;padding:8px 9px;",
    "border-radius:8px;cursor:pointer;font-size:13px;min-height:36px}",
    "#muse-tag-menu button:hover{background:#404249}",
    "#muse-tag-menu .mt-dot{width:12px;height:12px;border-radius:50%;flex:0 0 12px}",
    "#muse-tag-menu .mt-head{padding:7px 9px;font-size:11px;font-weight:800;",
    "text-transform:uppercase;letter-spacing:.06em;color:#c4c9ce}",
    "#muse-tag-menu .mt-sep{border-top:1px solid #1e1f22;margin:5px 0}",
    "#muse-tag-modal{left:50%;top:50%;transform:translate(-50%,-50%);",
    "width:min(440px,92vw);max-height:86vh;overflow-y:auto;padding:18px}",
    "#muse-tag-modal h3{margin:0 0 10px;font-size:16px}",
    "#muse-tag-modal input[type=text]{width:100%;min-height:40px;padding:0 10px;",
    "border:1px solid #1e1f22;box-sizing:border-box}",
    "#muse-tag-modal .mt-swatches{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}",
    "#muse-tag-modal .mt-swatch{width:30px;height:30px;border-radius:50%;",
    "border:2px solid transparent;cursor:pointer;padding:0}",
    "#muse-tag-modal .mt-swatch.on{border-color:#fff;outline:2px solid #5865f2}",
    "#muse-tag-modal .mt-row{display:flex;gap:8px;justify-content:flex-end;margin-top:14px}",
    "#muse-tag-modal .mt-btn{min-height:40px;padding:0 16px;border-radius:999px;",
    "border:1px solid #1e1f22;background:#1e1f22;color:#f2f3f5;cursor:pointer;font-weight:700}",
    "#muse-tag-modal .mt-btn.primary{background:#5865f2;border-color:#5865f2;color:#fff}",
    "#muse-tag-modal .mt-tagrow{display:flex;align-items:center;gap:8px;padding:8px 0;",
    "border-top:1px solid #1e1f22;flex-wrap:wrap}",
    "#muse-tag-modal .mt-tagrow input{flex:1;min-width:110px}",
    "#muse-tag-modal .mt-del{background:none;border:none;color:#f2f3f5;cursor:pointer;",
    "min-height:36px;padding:0 8px}"
  ].join("\n");

  function applyTheme() {
    try { applyThemeInner(); } catch (e) { /* theme lỗi không giết tag */ }
  }
  function applyThemeInner() {
    var on = window.__MUSE_SHELL_THEME__ !== "light";
    var el = document.getElementById("muse-tag-theme");
    if (!on) { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement("style");
      el.id = "muse-tag-theme";
      (document.head || document.documentElement).appendChild(el);
    }
    if (el.textContent !== THEME_CSS) el.textContent = THEME_CSS;
  }

  /* ---------- danh sách chat gốc ---------- */
  function entryName(el) {
    var clone = el.cloneNode(true);
    var junk = clone.querySelectorAll(
      ".muse-tag-pill,.muse-tag-menu-btn,button[aria-label]");
    for (var i = 0; i < junk.length; i++) junk[i].remove();
    // innerText của clone tách khỏi DOM mất dấu dòng; đọc từ phần tử
    // thật rồi bỏ dòng pill/menu của chính lớp tag.
    var tagNames = {};
    state.tags.forEach(function (t) { tagNames[t.name] = 1; });
    var rawLines = (el.innerText || clone.textContent || "")
      .split(/\n+/).map(function (l) {
        l = norm(l).replace(/⋯$/, "").trim();
        Object.keys(tagNames).forEach(function (t) {
          if (l.length > t.length && l.slice(-t.length) === t)
            l = l.slice(0, -t.length).trim();
        });
        return l;
      }).filter(function (l) { return l && !tagNames[l]; });
    var text = norm(clone.textContent);
    // Tên đã biết (đã gắn tag / seed) khớp tiền tố thì lấy đúng tên đó,
    // tránh lẫn giờ xem trước phía sau tên.
    var known = Object.keys(state.assign || {});
    for (var k = 0; k < known.length; k++)
      if (text === known[k] || text.indexOf(known[k] + " ") === 0)
        return known[k];
    // Dòng đầu là tên chat; các dòng sau là preview/giờ — lấy cả
    // chuỗi làm khoá tag khiến chat mới không gắn bền được.
    if (rawLines.length && rawLines[0].length <= 80 &&
        !UI_LABELS[rawLines[0].toLowerCase()]) return rawLines[0];
    var label = el.getAttribute("aria-label") || el.getAttribute("title");
    if (label && norm(label).length <= 80) return norm(label);
    return text.split(" · ")[0].slice(0, 80);
  }

  var untaggable = 0, untaggableReasons = {};
  function findEntries() {
    var out = [];
    untaggable = 0; untaggableReasons = {};
    function reject(reason) {
      untaggable++;
      untaggableReasons[reason] = (untaggableReasons[reason] || 0) + 1;
    }
    var els = document.querySelectorAll(
      "a,button,[role=button],[role=listitem],[role=option],li");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.closest("#muse-tag-filterbar,#muse-tag-menu,#muse-tag-modal"))
        continue;
      var inNav = el.closest("nav,aside,[data-sidebar],[role=navigation]");
      var r = el.getBoundingClientRect();
      var wasHidden = el.hasAttribute("data-muse-tag-filtered");
      // 1.4.4: bỏ ngưỡng left<=480 cứng — thanh tag cũ chèn vào flex
      // hàng ngang đẩy danh sách qua 480 làm entries dao động 0<->30.
      // Nhận diện theo vùng điều hướng + kích thước mục chat.
      if (!inNav && !wasHidden && r.left >= 560) continue;
      if (!wasHidden && (r.width < 100 || r.width > 460 ||
          r.height < 22 || r.height > 100)) {
        if (inNav && r.width >= 100) reject("size");
        continue;
      }
      if (el.querySelector("textarea,input,form")) continue;
      var name = entryName(el);
      if (!name || name.length > 80) { if (inNav) reject("name"); continue; }
      if (UI_LABELS[name.toLowerCase()]) continue;
      out.push({ el: el, name: name });
    }
    return out.filter(function (a) {
      return !out.some(function (b) {
        return b !== a && a.el.contains(b.el) && b.name === a.name;
      });
    });
  }

  function listContainer(entries) {
    if (!entries.length) return null;
    var el = entries[0].el;
    var node = el.parentElement;
    for (var i = 0; node && i < 6; i++, node = node.parentElement) {
      var count = 0;
      for (var j = 0; j < entries.length; j++)
        if (node.contains(entries[j].el)) count++;
      var w = node.getBoundingClientRect().width;
      if (count >= Math.min(3, entries.length) && w >= 180 && w <= 480)
        return node;
    }
    return el.parentElement;
  }

  function counts(entries) {
    var c = { all: entries.length, none: 0 };
    entries.forEach(function (e) {
      var id = (state.assign || {})[e.name];
      if (id && tagById(id)) c[id] = (c[id] || 0) + 1;
      else c.none++;
    });
    return c;
  }

  var barSpacerEl = null, barSpacerOrig = null, barSpacerPx = 0;
  function clearBarSpacer() {
    if (barSpacerEl) {
      if (barSpacerOrig) barSpacerEl.style.paddingTop = barSpacerOrig;
      else barSpacerEl.style.removeProperty("padding-top");
      barSpacerEl.removeAttribute("data-muse-tag-spacer");
      barSpacerEl = null; barSpacerOrig = null; barSpacerPx = 0;
    }
  }
  function renderFilterBar(container, entries) {
    // 1.4.4: thanh tag là lớp fixed phủ trên đầu cột danh sách chat,
    // KHÔNG chèn vào container (container thật là flex hàng ngang của
    // cả app: chèn vào đẩy rail+danh sách+nội dung sang phải ~430px,
    // vùng đen lớn, rail gốc hiện giữa màn hình — ảnh Duy 1.4.3).
    var bar = document.getElementById("muse-tag-filterbar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "muse-tag-filterbar";
    }
    if (bar.parentElement !== document.body) document.body.appendChild(bar);
    // 1.4.5: khớp ĐÚNG cột danh sách chat. 1.4.4 đo min/max theo
    // entries: một mục rộng bất thường kéo thanh tag tới trần 420px,
    // thò sang phải thành khối đen lệch khỏi cột ~280px (ảnh Duy
    // 1.4.4, scale 1.75). Lấy trung vị left/right của các mục (mục
    // chat cùng cột có cùng mép) và kẹp trong rect container.
    var lefts = [], rights = [], firstTop = Infinity;
    entries.forEach(function (e) {
      var r = e.el.getBoundingClientRect();
      if (r.width && r.height) { lefts.push(r.left); rights.push(r.right);
        firstTop = Math.min(firstTop, r.top); }
    });
    function median(a, dflt) {
      if (!a.length) return dflt;
      a = a.slice().sort(function (x, y) { return x - y; });
      return a[Math.floor(a.length / 2)];
    }
    var colLeft = median(lefts, 80), colRight = median(rights, 360);
    var cr = container && container.getBoundingClientRect
      ? container.getBoundingClientRect() : null;
    if (cr && cr.width >= 180 && cr.width <= 480) {
      colLeft = Math.max(colLeft, cr.left);
      colRight = Math.min(colRight, cr.right);
      if (colRight - colLeft < 180) { colLeft = cr.left; colRight = cr.right; }
    }
    // Cột danh sách có padding ngang riêng: thanh tag phủ trọn bề
    // ngang cột (mép trái cột = mép mục đầu - padding ~8-14px).
    var barLeft = Math.max(0, colLeft - 12);
    var barWidth = Math.max(200, colRight - colLeft + 24);
    if (cr && cr.width >= 180 && cr.width <= 480) {
      barLeft = Math.max(0, cr.left);
      barWidth = cr.width;
    }
    bar.style.left = barLeft + "px";
    bar.style.top = (cr ? Math.max(0, cr.top) : 0) + "px";
    bar.style.width = barWidth + "px";
    bar.setAttribute("data-muse-tag-geo",
      Math.round(barLeft) + "," + Math.round(barWidth));
    var c = counts(entries);
    var html = '<input type="search" id="muse-tag-search" ' +
      'placeholder="Tìm chat theo tên hoặc tag…" value="' + esc(query) + '">';
    html += '<button class="mt-chip' + (filter === "all" ? " on" : "") +
      '" data-filter="all">Tất cả ' + c.all + "</button>";
    state.tags.forEach(function (t) {
      html += '<button class="mt-chip' + (filter === t.id ? " on" : "") +
        '" data-filter="' + esc(t.id) + '" style="background:' + esc(t.color) +
        ';color:#fff">' + esc(t.name) + " " + (c[t.id] || 0) + "</button>";
    });
    html += '<button class="mt-chip' + (filter === "none" ? " on" : "") +
      '" data-filter="none">Chưa gắn ' + c.none + "</button>";
    html += '<button class="mt-chip" data-manage="1" title="Quản lý tag">🏷</button>';
    if (bar._html !== html) {
      var focused = document.activeElement &&
        document.activeElement.id === "muse-tag-search";
      bar.innerHTML = html;
      bar._html = html;
      var input = bar.querySelector("#muse-tag-search");
      input.addEventListener("input", function () {
        query = input.value; apply();
        var again = document.getElementById("muse-tag-search");
        if (again) { again.focus(); again.setSelectionRange(
          again.value.length, again.value.length); }
      });
      if (focused) input.focus();
      bar.querySelectorAll("[data-filter]").forEach(function (b) {
        b.addEventListener("click", function () {
          filter = filter === b.dataset.filter && filter !== "all"
            ? "all" : b.dataset.filter;
          apply();
        });
      });
      bar.querySelector("[data-manage]").addEventListener("click", manageTags);
    }
    // Đẩy danh sách xuống dưới thanh tag bằng padding-top trên cột
    // chứa danh sách (không đổi bề ngang, không đẩy nội dung phải).
    if (container && container !== document.body) {
      if (barSpacerEl !== container) {
        clearBarSpacer();
        barSpacerEl = container;
        // Padding gốc lấy từ computed style: cột chat thường có
        // padding sẵn trong CSS, chỉ đọc inline sẽ làm mất phần đó
        // và spacer hụt đúng bấy nhiêu (chat đầu chui dưới thanh tag).
        barSpacerOrig = container.style.paddingTop ||
          getComputedStyle(container).paddingTop || null;
      }
      var h = bar.offsetHeight || 84;
      // 1.4.5: spacer vừa đủ. Header gốc (search/New chat) đã chiếm
      // sẵn phần đầu cột và bị thanh tag phủ lên; cộng nguyên chiều
      // cao thanh tag (1.4.4) để lại khoảng trống lớn trước Main
      // chat. Chỉ đẩy phần thanh tag vượt quá header gốc.
      var headerGap = isFinite(firstTop) && cr
        ? Math.max(0, firstTop - cr.top - barSpacerPx) : 0;
      barSpacerPx = Math.max(0, Math.round(h - headerGap));
      container.setAttribute("data-muse-tag-spacer", String(barSpacerPx));
      container.style.paddingTop =
        "calc(" + (barSpacerOrig || "0px") + " + " + barSpacerPx + "px)";
      // Chiều cao thanh tag có thể đổi sau layout (chip xuống dòng
      // khi bề ngang cột hẹp): đo lại sau paint, lệch thì áp lại.
      if (!bar._spacerRaf) {
        bar._spacerRaf = true;
        var expectH = h;
        requestAnimationFrame(function () {
          bar._spacerRaf = false;
          if (document.getElementById("muse-tag-filterbar") === bar &&
              Math.abs((bar.offsetHeight || 0) - expectH) > 2) apply();
        });
      }
    }
  }

  function decorate(entries) {
    entries.forEach(function (e) {
      var el = e.el;
      el.setAttribute("data-muse-tag-entry", e.name);
      var tagId = (state.assign || {})[e.name];
      var tag = tagId ? tagById(tagId) : null;
      var pill = el.querySelector(":scope > .muse-tag-pill");
      if (tag) {
        if (!pill) {
          pill = document.createElement("span");
          pill.className = "muse-tag-pill";
          el.appendChild(pill);
        }
        if (pill.textContent !== tag.name) pill.textContent = tag.name;
        if (pill.style.background !== tag.color)
          pill.style.background = tag.color;
      } else if (pill) pill.remove();
      if (!el.querySelector(":scope > .muse-tag-menu-btn")) {
        // span thay button: nút lồng trong <a>/<button> của mục chat
        // bị React/trình duyệt gỡ mất -> một số chat không tag được.
        var btn = document.createElement("span");
        btn.setAttribute("role", "button");
        btn.className = "muse-tag-menu-btn";
        btn.textContent = "⋯";
        btn.title = "Gắn tag cho chat này";
        btn.setAttribute("aria-label", "Gắn tag cho " + e.name);
        el.appendChild(btn);
      }
      // Lọc theo tag + tìm kiếm.
      var show = true;
      if (filter === "none" && tag) show = false;
      if (filter !== "all" && filter !== "none" && tagId !== filter)
        show = false;
      if (query) {
        var q = query.toLowerCase();
        var hay = (e.name + " " + (tag ? tag.name : "")).toLowerCase();
        if (hay.indexOf(q) < 0) show = false;
      }
      if (show) {
        if (el.hasAttribute("data-muse-tag-filtered")) {
          el.removeAttribute("data-muse-tag-filtered");
          el.style.removeProperty("display");
        }
      } else {
        el.setAttribute("data-muse-tag-filtered", "1");
        el.style.setProperty("display", "none", "important");
      }
    });
  }

  /* ---------- menu / modal ---------- */
  function closeMenu() {
    var m = document.getElementById("muse-tag-menu");
    if (m) m.remove();
  }
  function closeModal() {
    var m = document.getElementById("muse-tag-modal");
    if (m) m.remove();
  }
  document.addEventListener("click", function (ev) {
    if (!ev.target.closest("#muse-tag-menu")) closeMenu();
  }, true);

  function openMenu(x, y, chatName) {
    closeMenu();
    var m = document.createElement("div");
    m.id = "muse-tag-menu";
    var current = (state.assign || {})[chatName];
    var html = '<div class="mt-head">Tag cho chat</div>';
    state.tags.forEach(function (t) {
      html += '<button data-tag="' + esc(t.id) + '"><span class="mt-dot" ' +
        'style="background:' + esc(t.color) + '"></span>' + esc(t.name) +
        (current === t.id ? " ✓" : "") + "</button>";
    });
    html += '<div class="mt-sep"></div>' +
      '<button data-act="new">＋ Tạo tag mới…</button>' +
      (current ? '<button data-act="clear">Bỏ tag</button>' : "") +
      '<button data-act="manage">🏷 Quản lý tag…</button>';
    m.innerHTML = html;
    document.body.appendChild(m);
    m.style.left = Math.max(8, Math.min(x, innerWidth - 248)) + "px";
    m.style.top = Math.max(8, Math.min(y, innerHeight - m.offsetHeight - 8)) + "px";
    m.querySelectorAll("[data-tag]").forEach(function (b) {
      b.addEventListener("click", function () {
        state.assign = state.assign || {};
        state.assign[chatName] = b.dataset.tag;
        publish(); closeMenu(); apply();
      });
    });
    m.querySelectorAll("[data-act]").forEach(function (b) {
      b.addEventListener("click", function () {
        closeMenu();
        if (b.dataset.act === "clear") {
          delete state.assign[chatName];
          publish(); apply();
        } else if (b.dataset.act === "new") createTag(chatName);
        else manageTags();
      });
    });
  }

  function swatchesHtml(selected) {
    return PALETTE.map(function (c) {
      return '<button type="button" class="mt-swatch' +
        (c === selected ? " on" : "") + '" data-color="' + c +
        '" style="background:' + c + '" title="' + c + '"></button>';
    }).join("");
  }

  function createTag(chatName) {
    closeModal();
    var color = PALETTE[state.tags.length % PALETTE.length];
    var m = document.createElement("div");
    m.id = "muse-tag-modal";
    m.innerHTML = "<h3>Tạo tag mới</h3>" +
      '<input type="text" id="mt-new-name" placeholder="Tên tag">' +
      '<div class="mt-swatches">' + swatchesHtml(color) + "</div>" +
      '<div class="mt-row"><button class="mt-btn" data-x="cancel">Huỷ</button>' +
      '<button class="mt-btn primary" data-x="ok">Tạo tag</button></div>';
    document.body.appendChild(m);
    var input = m.querySelector("#mt-new-name");
    input.focus();
    m.querySelectorAll(".mt-swatch").forEach(function (b) {
      b.addEventListener("click", function () {
        color = b.dataset.color;
        m.querySelectorAll(".mt-swatch").forEach(function (x) {
          x.classList.toggle("on", x === b);
        });
      });
    });
    m.querySelector('[data-x="cancel"]').addEventListener("click", closeModal);
    m.querySelector('[data-x="ok"]').addEventListener("click", function () {
      var name = norm(input.value);
      if (!name) { input.focus(); return; }
      var id = "tag-" + Date.now().toString(36);
      state.tags.push({ id: id, name: name, color: color });
      if (chatName) {
        state.assign = state.assign || {};
        state.assign[chatName] = id;
      }
      publish(); closeModal(); apply();
    });
  }

  function manageTags() {
    closeModal();
    var m = document.createElement("div");
    m.id = "muse-tag-modal";
    var html = "<h3>Quản lý tag</h3>";
    state.tags.forEach(function (t) {
      html += '<div class="mt-tagrow" data-id="' + esc(t.id) + '">' +
        '<span class="muse-tag-pill" style="background:' + esc(t.color) +
        ';margin:0">' + esc(t.name) + "</span>" +
        '<input type="text" value="' + esc(t.name) + '" aria-label="Tên tag">' +
        '<button class="mt-del" data-del="' + esc(t.id) +
        '" title="Xoá tag">Xoá</button>' +
        '<div class="mt-swatches" style="margin:4px 0">' +
        swatchesHtml(t.color) + "</div></div>";
    });
    html += '<div class="mt-row"><button class="mt-btn" data-x="new">' +
      "＋ Tag mới</button>" +
      '<button class="mt-btn primary" data-x="ok">Xong</button></div>';
    m.innerHTML = html;
    document.body.appendChild(m);
    m.querySelectorAll(".mt-tagrow").forEach(function (row) {
      var id = row.dataset.id;
      var input = row.querySelector("input");
      input.addEventListener("change", function () {
        var t = tagById(id), v = norm(input.value);
        if (t && v) { t.name = v; publish(); apply(); }
      });
      row.querySelectorAll(".mt-swatch").forEach(function (b) {
        b.addEventListener("click", function () {
          var t = tagById(id);
          if (t) { t.color = b.dataset.color; publish(); apply(); manageTags(); }
        });
      });
      row.querySelector("[data-del]").addEventListener("click", function () {
        state.tags = state.tags.filter(function (t) { return t.id !== id; });
        Object.keys(state.assign || {}).forEach(function (name) {
          if (state.assign[name] === id) delete state.assign[name];
        });
        if (filter === id) filter = "all";
        publish(); apply(); manageTags();
      });
    });
    m.querySelector('[data-x="new"]').addEventListener("click", function () {
      createTag(null);
    });
    m.querySelector('[data-x="ok"]').addEventListener("click", closeModal);
  }

  // Delegation toàn cục: sống qua re-render/virtual hoá danh sách.
  document.addEventListener("contextmenu", function (ev) {
    var host = ev.target.closest && ev.target.closest("[data-muse-tag-entry]");
    if (!host) return;
    ev.preventDefault(); ev.stopPropagation();
    openMenu(ev.clientX, ev.clientY, host.getAttribute("data-muse-tag-entry"));
  }, true);
  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest && ev.target.closest(".muse-tag-menu-btn");
    if (!btn) return;
    var host = btn.closest("[data-muse-tag-entry]");
    if (!host) return;
    ev.preventDefault(); ev.stopPropagation();
    openMenu(ev.clientX, ev.clientY, host.getAttribute("data-muse-tag-entry"));
  }, true);

  /* ---------- ẩn lớp tag khi xem file chi tiết (1.4.6) ----------
   * Lỗi ảnh Duy 2026-12-19: bấm xem file chi tiết trong đoạn chat,
   * thanh tag fixed z-index cực cao vẫn phủ lên nội dung file vì
   * lớp tag không kiểm tra panel/modal nào đang mở. Nhận diện bằng
   * landmark (role=dialog/aria-modal/dialog[open]/sheet) hoặc danh
   * sách chat bị panel che/không còn hiển thị; không đọc nội dung
   * file/chat. Ẩn bằng opacity 0 + pointer-events none, bỏ spacer
   * để không đẩy layout file; đóng panel hiện lại, giữ nguyên lọc. */
  var detailOpen = false, lastEntries = [];
  function isOurs(el) {
    return !!(el && el.closest && el.closest(
      "#muse-tag-filterbar,#muse-tag-menu,#muse-tag-modal"));
  }
  function visibleRect(el) {
    var r = el.getBoundingClientRect();
    if (r.width < 8 || r.height < 8) return null;
    var cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden" ||
        parseFloat(cs.opacity) === 0) return null;
    return r;
  }
  function detectDetail(entries) {
    // 1) Landmark modal/dialog/sheet lớn đang mở (không phải của lớp tag)
    var nodes = document.querySelectorAll(
      "[role='dialog'],[aria-modal='true'],dialog[open]," +
      "[data-radix-dialog-content],[data-radix-sheet-content]");
    for (var i = 0; i < nodes.length; i++) {
      if (isOurs(nodes[i])) continue;
      var r = visibleRect(nodes[i]);
      if (r && r.width >= 320 && r.height >= 240) return true;
    }
    // 2) Danh sách chat bị che/không hiển thị: đa số mục chat trong
    //    viewport bị phần tử khác (panel file) phủ lên, hoặc rect 0.
    var list = entries && entries.length ? entries : lastEntries;
    if (!list || list.length < 3) return false;
    var checked = 0, covered = 0;
    for (var j = 0; j < list.length && checked < 12; j++) {
      var el = list[j].el;
      if (!el || !el.isConnected) continue;
      if (el.hasAttribute("data-muse-tag-filtered")) continue;
      var er = el.getBoundingClientRect();
      if (er.width < 40 || er.height < 10) { checked++; covered++; continue; }
      var cx = er.left + er.width / 2, cy = er.top + er.height / 2;
      if (cx < 0 || cy < 0 || cx > innerWidth || cy > innerHeight)
        continue;
      checked++;
      var top = document.elementFromPoint(cx, cy);
      if (!top || top === el || el.contains(top) || isOurs(top) ||
          (top.closest && top.closest("[data-muse-tag-entry]") === el))
        continue;
      covered++;
    }
    return checked >= 3 && covered >= Math.ceil(checked * 0.6);
  }
  function setDetail(open) {
    if (detailOpen === open) return;
    detailOpen = open;
    if (open) {
      document.documentElement.setAttribute("data-muse-tag-detail", "1");
      closeMenu(); closeModal();
      clearBarSpacer(); // spacer không đẩy layout file
    } else {
      document.documentElement.removeAttribute("data-muse-tag-detail");
    }
  }

  /* ---------- áp dụng + observer ---------- */
  function apply() {
    if (applying) return;
    if (!document.body) { bootDiag("waiting-body", null); return; }
    applying = true;
    var entries = [];
    try {
      applyRailHide();
      if (!eligible()) {
        window.__museTagsDiag = JSON.stringify({
          version: "1.4.10-fork", stage: "ineligible", entries: 0,
          pills: 0, rightPanelHidden: false, filter: filter,
          path: location.pathname, error: null
        });
        return;
      }
      applyTheme();
      entries = findEntries();
      if (entries.length) lastEntries = entries;
      if (!entries.length || detectDetail(entries)) {
        // Panel file chi tiết mở / danh sách chat không còn hiển
        // thị: ẩn lớp tag, không spacer, giữ nguyên lọc + query.
        setDetail(true);
      } else {
        setDetail(false);
        var container = listContainer(entries);
        if (container) renderFilterBar(container, entries);
        decorate(entries);
      }
      window.__museTagsDiag = JSON.stringify({
        version: "1.4.10-fork", stage: "applied",
        entries: entries.length,
        pills: document.querySelectorAll(".muse-tag-pill").length,
        rightPanelHidden: false,
        untaggable: untaggable, untaggableReasons: untaggableReasons,
        filter: filter, detailOpen: detailOpen,
          path: location.pathname, error: null
      });
    } catch (err) {
      try {
        window.__museTagsDiag = JSON.stringify({
          version: "1.4.10-fork", stage: "apply-error",
          entries: entries.length,
          pills: document.querySelectorAll(".muse-tag-pill").length,
          rightPanelHidden: false, filter: filter,
          path: location.pathname,
          error: String(err && err.message || err).slice(0, 200)
        });
      } catch (e) {}
    } finally {
      applying = false;
    }
  }
  window.__museTagsApply = apply;

  var debounce = null;
  function schedule() {
    // Rail gốc SPA render lại: ẩn đồng bộ trong callback observer
    // (microtask, trước paint) để không hiện-rồi-mới-ẩn.
    if (!applying) {
      try { applyRailHide(); } catch (e) {}
      try { if (detectDetail(null)) setDetail(true); } catch (e) {}
    }
    clearTimeout(debounce);
    debounce = setTimeout(apply, 250);
  }
  function start() {
    apply();
    if (observer) observer.disconnect();
    observer = new MutationObserver(function (muts) {
      // Bỏ qua mutation do chính lớp tag tạo ra.
      var external = muts.some(function (mu) {
        var t = mu.target;
        return !(t.closest && t.closest(
          "#muse-tag-filterbar,#muse-tag-menu,#muse-tag-modal,.muse-tag-pill"));
      });
      if (external && !applying) schedule();
    });
    observer.observe(document.documentElement,
      { childList: true, subtree: true });
  }
  var started = false;
  function startOnce() { if (!started) { started = true; start(); } }
  if (document.body) startOnce();
  else {
    var bodyWatch = new MutationObserver(function () {
      if (document.body) { bodyWatch.disconnect(); startOnce(); }
    });
    if (document.documentElement)
      bodyWatch.observe(document.documentElement, { childList: true });
    document.addEventListener("DOMContentLoaded", startOnce);
  }
  // SPA chuyển trang: áp lại định kỳ nhẹ trong lúc đầu + khi đổi URL.
  window.addEventListener("resize", schedule);
  var lastPath = location.pathname;
  setInterval(function () {
    if (location.pathname !== lastPath) { lastPath = location.pathname; schedule(); }
  }, 1000);
  window.__museTagsInstalled = true;
  } catch (err) {
    window.__museTagsInstalled = false;
    bootDiag("install-error", err);
  }
})();
