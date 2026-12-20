"use strict";
/* Rail overlay 1.4.3 — child webview riêng lớp trên cùng che rail
 * gốc. Chỉ hiển thị + gửi hành động sang shell qua backend
 * (rail_action); state nhận từ shell (rail-state). Không giữ state
 * riêng, không đụng tab/phiên. */
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const invoke = (window.__TAURI__ && window.__TAURI__.core &&
    window.__TAURI__.core.invoke) || (() => Promise.resolve());
  const act = (action, arg) =>
    invoke("rail_action", { action, arg: arg == null ? null : String(arg) })
      .catch(() => {});

  $("feedBtn").onclick = () => act("feed");
  $("addPinBtn").onclick = () => act("add-pin");
  $("reloadBtn").onclick = () => act("reload");
  $("splitBtn").onclick = () => act("split");
  $("fullBtn").onclick = () => act("fullscreen");
  $("themeBtn").onclick = () => act("theme");
  $("addAccountBtn").onclick = () => act("add-account");

  function render(st) {
    if (!st) return;
    document.documentElement.dataset.theme = st.theme || "discord";
    $("feedBtn").classList.toggle("open", !!st.feedActive);
    $("splitBtn").classList.toggle("on", !!st.split);
    const ls = $("loadState");
    ls.style.display = st.loading ? "inline" : "none";
    ls.textContent = st.loading || "";
    const pins = $("railPins"); pins.innerHTML = "";
    for (const p of st.pins || []) {
      const b = document.createElement("button");
      b.className = "bar-btn" + (p.open ? " open" : "");
      b.title = p.name; b.setAttribute("aria-label", p.name);
      // 1.4.6 icon clay candy 44px; slug lạ/thiếu asset fallback chữ tắt
      const CLAY = ["tong-hop-link","thu-ky","quill-ide",
        "thiet-ke-flow-he-thong","habit-tracker","musereader","musespend",
        "musedesign","museskills","muse-master-demo",
        "muse-desktop-shell-demo"];
      if (CLAY.includes(p.slug)) {
        b.classList.add("pin-clay");
        const img = document.createElement("img");
        img.className = "clay"; img.alt = ""; img.draggable = false;
        img.src = "assets/clay-icons/" + p.slug + ".png";
        img.onerror = () => { b.classList.remove("pin-clay");
          b.style.background = p.color; b.style.color = "#fff";
          b.style.borderColor = p.color;
          b.innerHTML = esc(p.abbr) + (p.active ? '<span class="dot"></span>' : ""); };
        b.appendChild(img);
        if (p.active) b.insertAdjacentHTML("beforeend", '<span class="dot"></span>');
      } else {
        b.style.background = p.color; b.style.color = "#fff";
        b.style.borderColor = p.color;
        b.innerHTML = esc(p.abbr) + (p.active ? '<span class="dot"></span>' : "");
      }
      b.onclick = () => act("open-space", p.slug);
      b.oncontextmenu = e => {
        e.preventDefault();
        act("pin-menu", p.slug + "|" + e.clientX + "|" + e.clientY);
      };
      pins.appendChild(b);
    }
    const accs = $("railAccounts"); accs.innerHTML = "";
    for (const a of st.accounts || []) {
      const b = document.createElement("button");
      b.className = "bar-btn account-btn" + (a.active ? " open" : "");
      b.title = a.name + (a.active ? " (đang dùng)" : " — bấm để chuyển");
      b.setAttribute("aria-label", b.title);
      b.innerHTML = esc(a.initials) +
        (a.active ? '<span class="dot"></span>' : "");
      b.onclick = () => act("account", a.id);
      b.oncontextmenu = e => {
        e.preventDefault();
        act("account-menu", a.id + "|" + e.clientX + "|" + e.clientY);
      };
      accs.appendChild(b);
    }
  }
  window.__railRender = render; // harness
  if (window.__TAURI__ && window.__TAURI__.event) {
    window.__TAURI__.event.listen("rail-state", e => {
      try { render(JSON.parse(String(e.payload || "{}"))); } catch (err) {}
    }).catch(() => {});
  }
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") act("fullscreen-esc");
    else if (e.key === "F11") { e.preventDefault(); act("fullscreen-f11"); }
  });
  act("ready");
})();
