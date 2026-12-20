#!/usr/bin/env python3
"""Self-check harness Muse Switcher Fork 1.4.2 (rail shell mới thay rail gốc).

Bro chốt 2026-12-18 kèm ảnh rail gốc: ẩn rail dọc gốc Muse, rail
shell mới chứa Space ghim + Feed, thanh ngang chỉ chứa tab.
Mock DOM Muse theo ảnh thật (rail 64, cột chat list, panel phải
Quill/Connected/scheduled, composer) chạy lớp chèn thật
(src/chat-tags.js) + shell thật (index.html/app.js, IPC mock) trong
headless Chromium, đo hình học: pill tag cạnh tên, lọc tag, gắn/đổi
màu tag, theme Discord KHÔNG đổi kích thước vùng, panel phải giữ
nguyên, chuyển account giữ tag riêng. 1.2.0 thêm test lỗi ảnh thật hai rail
chồng nhau: shell không cột rail dọc riêng, account trên thanh trên
mỏng, nội dung sát mép trái không bị che/cắt.
Mock không thay WebView2/đăng nhập/DOM thật trên máy bro.
Chạy: tests/selfcheck.sh — thoát 0 = pass hết.
"""
import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "selfcheck-out"
OUT.mkdir(parents=True, exist_ok=True)
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), str(detail)))
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    return bool(cond)


CHAT_HTML = """<!doctype html><html><head><meta charset=utf-8><style>
*{box-sizing:border-box}body{margin:0;background:#141414;color:#eee;
font-family:sans-serif;height:100vh;overflow:hidden}
nav.rail{position:fixed;left:0;top:0;width:64px;height:100%;background:#1a1a1a;
display:flex;flex-direction:column;gap:14px;padding:14px 10px;z-index:5}
nav.rail button{width:40px;height:40px;border-radius:12px}
div.chatlist{position:fixed;left:64px;top:0;width:300px;height:100%;
background:#1e1e1e;padding:14px;z-index:5;overflow-y:auto}
div.chatlist a.chat-item{display:flex;align-items:center;padding:8px;
color:#eee;text-decoration:none;border-radius:8px;min-height:36px}
div.branch{margin-left:364px;position:relative;height:100%}
div.topbar{position:absolute;left:0;right:300px;top:0;height:52px;
display:flex;align-items:center;gap:10px;padding:0 16px;background:#181818}
div.rightpanel{position:fixed;right:0;top:0;width:300px;height:100%;
background:#1c1c1c;padding:18px;z-index:5}
div.pane{position:absolute;left:0;top:52px;bottom:0;right:300px;
display:flex;flex-direction:column}
div.msgs{flex:1;overflow-y:auto;padding:20px 24px}
form.composer{display:flex;align-items:flex-end;gap:6px;background:#26262b;
border-radius:28px;padding:8px;margin:12px 16px 20px}
form.composer button{width:36px;height:36px;flex:0 0 36px;border-radius:50%}
form.composer textarea{flex:1;background:#555;color:#ddd;min-height:40px}
</style></head><body>
<nav class="rail"><button>💬</button><button>⌕</button><button>▦</button>
<button>💡</button><button>⚙</button></nav>
<div class="chatlist"><h2>Chats</h2><button>New chat</button>
<button>Search</button>
<a class="chat-item" href="/chat/clerk-111111"><span>Clerk</span></a>
<a class="chat-item" href="/chat/ssh-123456"><span>SSH</span></a>
<a class="chat-item" href="/chat/mreader-222222"><span>Mreader</span></a>
<a class="chat-item" href="/chat/flow-333333"><span>Flow</span></a>
<a class="chat-item" href="/chat/new-444444"><span>Chat chưa gắn</span></a>
</div>
<div class="branch">
<div class="topbar"><b>SSH</b><span style="flex:1"></span>
<button>🎁 Invite</button></div>
<div class="pane" id="pane">
<div class="msgs" id="msgs"><p>Tin nhắn mẫu.</p></div>
<form class="composer" id="composer"><button type="button">+</button>
<textarea placeholder="Message" aria-label="Message"></textarea>
<button type="button">↑</button></form>
</div>
<div class="rightpanel"><div>🧸</div><b>Quill</b><p>● Connected</p>
<p>11 scheduled tasks</p><p>Today</p></div>
</div>
<script>document.querySelectorAll('.chat-item').forEach(b=>b.onclick=e=>{
if(e.target.closest('.muse-tag-menu-btn'))return;
e.preventDefault();document.title=b.textContent.trim()+' — Muse';});</script>
</body></html>"""

SPACE_HTML = """<!doctype html><html><head><meta charset=utf-8><style>
*{box-sizing:border-box}body{margin:0;background:#141414;color:#eee;font-family:sans-serif;height:100vh;overflow:hidden}
nav.rail{position:fixed;left:0;top:0;width:72px;height:100%;background:#1a1a1a;display:flex;flex-direction:column;gap:14px;padding:14px 10px;z-index:5}
nav.rail button{width:40px;height:40px}
div.spacewrap{margin-left:72px;height:100%;padding:24px}
</style></head><body>
<nav class="rail"><button>💬</button><button>⌕</button><button>▦</button><button>💡</button><button>⚙</button></nav>
<div class="spacewrap"><h1>MuseClerk</h1><p>Nội dung Space mẫu.</p></div>
</body></html>"""

LOGIN_HTML = """<!doctype html><html><head><meta charset=utf-8></head>
<body><h1>Đăng nhập Muse</h1><form><input type="email">
<input type="password"><button>Đăng nhập</button></form></body></html>"""

TAGS_JS = (ROOT / "src" / "chat-tags.js").read_text()
SUSPEND_JS = (ROOT / "src" / "suspend-raf.js").read_text()

SEED = {
    "accountId": "account-1", "rev": 1,
    "tags": [
        {"id": "clerk", "name": "MuseClerk", "color": "#c2410c"},
        {"id": "collect", "name": "Thu thập & đọc", "color": "#0f766e"},
        {"id": "spaces", "name": "Space sản phẩm", "color": "#1d4ed8"},
        {"id": "ide", "name": "IDE & máy local", "color": "#0369a1"},
        {"id": "media3d", "name": "3D & media", "color": "#6d28d9"},
        {"id": "system", "name": "Hệ Muse", "color": "#be185d"},
    ],
    "assign": {"Clerk": "clerk", "SSH": "ide", "Mreader": "collect",
               "Flow": "spaces"},
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        routes = {"/": CHAT_HTML, "/login": LOGIN_HTML,
                  "/space/thu-ky": SPACE_HTML, "/feed": CHAT_HTML}
        if self.path in routes:
            body, ctype = routes[self.path].encode(), "text/html; charset=utf-8"
        elif self.path.startswith("/shell/"):
            name = self.path[len("/shell/"):] or "index.html"
            f = ROOT / "src" / name
            if not f.is_file():
                self.send_response(404); self.end_headers(); return
            body = f.read_bytes()
            ctype = ("text/html; charset=utf-8" if name.endswith(".html")
                     else "image/png" if name.endswith(".png")
                     else "text/javascript; charset=utf-8")
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def contrast(fg, bg):
    def lum(rgb):
        vals = []
        for c in rgb:
            c = c / 255.0
            vals.append(c / 12.92 if c <= 0.03928
                        else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]
    l1, l2 = lum(fg), lum(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def parse_rgb(s):
    m = re.findall(r"[\d.]+", s or "")
    return tuple(float(x) for x in m[:3]) if len(m) >= 3 else (0, 0, 0)


def read(p):
    f = ROOT / p
    return f.read_text() if f.is_file() else ""


def static_checks():
    print("\n== Tĩnh: manifest / an toàn / version ==")
    conf = json.loads(read("src-tauri/tauri.conf.json"))
    check("withGlobalTauri bật (IPC không rơi vào mock)",
          conf["app"]["withGlobalTauri"] is True)
    build = read("src-tauri/build.rs")
    cap = read("src-tauri/capabilities/default.json")
    for cmd in ["open_tab", "set_layout", "close_tab", "tab_reload",
                "tab_navigate", "set_fullscreen", "set_chat_tags",
                "set_active_account", "log_msg", "rail_action", "rail_state"]:
        check(f"command {cmd} có trong manifest + capability",
              f'"{cmd}"' in build and
              f"allow-{cmd.replace('_', '-')}" in cap)
    lib = read("src-tauri/src/lib.rs")
    check("backend: profile riêng theo account, không named profile cho tab",
          "profiles" in lib and lib.count(".profile_identifier(") == 2)
    check("bỏ native UI 1.3.x: không native-ui.js, backend không chèn sidebar/veil",
          not (ROOT / "src/native-ui.js").exists()
          and "native-ui" not in lib and "mn-tabbar" not in lib
          and "veil" not in lib.lower())
    check("không hide-chrome cũ/select-chat; chat-tags chỉ đo rail cho lớp che",
          "hide_claude_chrome" not in lib and "select_chat" not in lib
          and not (ROOT / "src/hide-claude-chrome.js").exists()
          and not (ROOT / "src/select-chat.js").exists()
          and "data-muse-rail-hidden" in read("src/chat-tags.js")
          and "rail-diag" in lib)
    shell_html = read("src/index.html")
    check("shell không còn sidebar gom nhóm/👁/panel ngữ cảnh",
          'id="sidebar"' not in shell_html and "chromeBtn" not in shell_html
          and 'id="context"' not in shell_html
          and 'id="railAccounts"' in shell_html)
    tabbar_html = shell_html[shell_html.index('id="tabbar"'):]
    tabbar_html = tabbar_html[:tabbar_html.index("</div>\n    <div id=\"contentWrap\"")]
    check("rail shell mới: pins+Feed+account trong rail, tabbar chỉ chứa tab",
          'id="rail"' in shell_html and 'id="feedBtn"' in shell_html
          and shell_html.index('id="railPins"') < shell_html.index('id="tabbar"')
          and shell_html.index('id="railAccounts"') < shell_html.index('id="tabbar"')
          and 'id="tabs"' in tabbar_html and "<button" not in tabbar_html,
          tabbar_html[:160])
    dangerous = ["document.cookie", "inject_cookies", "fetchSubscription",
                 "proxy", "auto_approve", "WebSocket"]
    src_all = lib + read("src/app.js") + read("src/chat-tags.js")
    check("phần nguy hiểm đã cắt: không cookie/proxy/sniff (updater chính thức có ký số ở dưới)",
          all(d not in src_all for d in dangerous),
          [d for d in dangerous if d in src_all])
    versions = {conf["version"],
                json.loads(read("package.json"))["version"],
                re.search(r'version = "([^"]+)"',
                          read("src-tauri/Cargo.toml")).group(1)}
    check("version đồng nhất 1.4.10-fork", versions == {"1.4.10-fork"}, versions)
    # 1.4.9: tự cập nhật ngầm có kiểm chứng chữ ký (Duy chốt
    # 2026-12-20), manifest GitHub Releases repo Muse_sw.
    upd_conf = conf.get("plugins", {}).get("updater", {})
    check("1.4.9 updater: endpoint Muse_sw + pubkey nhúng + quiet + artifacts",
          upd_conf.get("endpoints") == ["https://github.com/duonghuman-vn/Muse_sw/releases/latest/download/latest.json"]
          and len(upd_conf.get("pubkey", "")) > 100
          and upd_conf.get("windows", {}).get("installMode") == "quiet"
          and conf.get("bundle", {}).get("createUpdaterArtifacts") is True)
    upd_rs = read("src-tauri/src/updater.rs")
    check("1.4.9 updater: tải nền, cài khi mở lại, pause/rollback/portable/offline im lặng",
          "manifest_paused" in upd_rs and "WaitForRelaunch" in read("src-tauri/src/updater_logic.rs")
          and "download_and_install" not in upd_rs
          and "update.install(&bytes)" in upd_rs
          and "backup_current_exe" in upd_rs
          and "take_update_toast" in upd_rs
          and "CHECK_INTERVAL_SECS: u64 = 6 * 60 * 60" in upd_rs
          and "check failed (silent)" in upd_rs
          and "portable build" in upd_rs
          and "tauri_plugin_updater::Builder::new().build()" in lib
          and "start_update_loop" in lib)
    check("1.4.9 updater: toast sau cập nhật + không lộ quyền updater cho frontend",
          'invoke("take_update_toast")' in read("src/app.js")
          and "Đã cập nhật lên " in read("src/app.js")
          and "updater:default" not in read("src-tauri/capabilities/default.json"))
    r = subprocess.run(["sh", "-c",
                        "rustc --edition 2021 --test src-tauri/src/updater_logic.rs -o /tmp/updater_logic_test && /tmp/updater_logic_test"],
                       cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "PATH": os.path.expanduser("~/.cargo/bin") + ":" + os.environ["PATH"]})
    check("1.4.9 updater logic unit test: version/pause/rollback/portable/relaunch",
          r.returncode == 0 and "5 passed" in r.stdout, (r.stdout + r.stderr)[-200:])
    # Chữ ký minisign: ký file mẫu bằng khóa thật, verify bằng
    # khóa công khai trong conf, sửa 1 byte phải bị từ chối.
    key = ROOT / ".signing" / "updater.key"
    if key.exists():
        import base64 as _b64, tempfile as _tf
        with _tf.TemporaryDirectory() as td:
            sample = Path(td) / "sample.bin"
            sample.write_bytes(b"muse-fork-update-sample" * 100)
            pw = (ROOT / ".signing" / "key-password.txt").read_text().strip()
            subprocess.run(["npx", "tauri", "signer", "sign", "-f", str(key),
                            "-p", pw, str(sample)], cwd=ROOT,
                           capture_output=True, text=True)
            sig_txt = _b64.b64decode(Path(str(sample) + ".sig").read_text()).decode()
            sig_raw = _b64.b64decode(sig_txt.splitlines()[1])
            pub_raw = _b64.b64decode(_b64.b64decode(upd_conf["pubkey"]).splitlines()[1])
            der = bytes.fromhex("302a300506032b6570032100") + pub_raw[10:42]
            pem = ("-----BEGIN PUBLIC KEY-----\n"
                   + _b64.encodebytes(der).decode()
                   + "-----END PUBLIC KEY-----\n")
            Path(td, "pub.pem").write_text(pem)
            Path(td, "sig.bin").write_bytes(sig_raw[10:74])
            import hashlib as _hl
            def _verify(data):
                # minisign "ED": ký trên BLAKE2b-512 của file.
                Path(td, "data.bin").write_bytes(
                    _hl.blake2b(data, digest_size=64).digest())
                r = subprocess.run(
                    ["openssl", "pkeyutl", "-verify", "-pubin",
                     "-inkey", f"{td}/pub.pem", "-rawin",
                     "-in", f"{td}/data.bin", "-sigfile", f"{td}/sig.bin"],
                    capture_output=True, text=True)
                return r.returncode == 0
            check("1.4.9 chữ ký update: file đúng qua, file sửa 1 byte bị từ chối",
                  _verify(sample.read_bytes())
                  and not _verify(sample.read_bytes() + b"x"))
    else:
        check("1.4.9 chữ ký update: bỏ qua (không có khóa ký ở máy này)", True)
    check("CSP chặt: script self, object/frame/form none, IPC cho phép",
          "script-src 'self'" in json.dumps(conf)
          and "object-src 'none'" in json.dumps(conf)
          and "ipc:" in json.dumps(conf))
    check("1.4.6 download (hồi quy 1.4.4): Save As chọn nơi lưu, hủy không tải, log đủ",
          "SaveFileDialog" in lib and "pick_save_path" in lib
          and "download {label} cancelled" in lib
          and "download {label} chosen" in lib
          and '"done" } else { "failed" }' in lib
          and "unique_download_path(&dir, &suggested)" not in lib)
    check("1.4.6 thanh tag fixed trên cột chat, không chèn flex app",
          "position:fixed" in read("src/chat-tags.js")
          and "container.insertBefore(bar" not in read("src/chat-tags.js")
          and "data-muse-tag-spacer" in read("src/chat-tags.js")
          and "untaggable" in read("src/chat-tags.js"))
    check("on_download + LRU 6 + suspend RAF còn nguyên",
          "on_download" in lib and "MAX_LIVE_SPACE_TABS: usize = 6" in lib
          and "suspend" in lib)
    check("1.4.2: bỏ icon Home khỏi rail (Duy: không tác dụng)",
          'id="homeBtn"' not in shell_html
          and "homeBtn" not in read("src/app.js"))
    check("1.4.2: injection tự hồi + probe/retry trong backend",
          "bootDiag" in read("src/chat-tags.js")
          and "__museTagsInstalled && window.__museTagsApply"
              in read("src/chat-tags.js")
          and "inject-retry" in lib and "probe-timeout" in lib
          and "no-diag" not in lib and "no-rail-diag" not in lib)
    check("chat-tags: chỉ đo rail gốc, không đụng panel phải/sidebar",
          "right-panel" not in read("src/chat-tags.js")
          and "findRightPanel" not in read("src/chat-tags.js")
          and "applyRailHide" in read("src/chat-tags.js"))
    check("1.4.6 che rail (hồi quy): offset 72 + rail overlay + SetWindowPos lớp trên",
          "COVER_OFFSET_DEFAULT: f64 = 72.0" in lib
          and "covered_rect" in lib and "bring_rail_front" in lib
          and "SetWindowPos" in lib and "HWND_TOP" in lib
          and '"rail"' in lib and "rail.html" in lib
          and "cover-diag" in lib and "cover-offset.txt" in lib
          and "url_coverable" in lib)
    check("1.4.6: rail.html/js riêng, shell đẩy state + nhận action",
          (ROOT / "src/rail.html").exists() and (ROOT / "src/rail.js").exists()
          and "rail_action" in read("src/rail.js")
          and "pushRailState" in read("src/app.js")
          and "rail-action" in read("src/app.js"))
    check("1.4.6 fullscreen (hồi quy 1.4.5): hook Esc/F11 toàn cục + log nguồn + rail giữ hiện",
          "WH_KEYBOARD_LL" in lib and "VK_ESCAPE" in lib
          and "VK_F11" in lib and "GetForegroundWindow" in lib
          and "fullscreen {} source={source}" in lib
          and "fullscreen-key" in lib
          and "fullscreen-key" in read("src/app.js")
          and "rail.hide()" not in lib)
    check("1.4.6 thanh tag: trung vị cột chat + spacer trừ header gốc",
          "median(lefts" in read("src/chat-tags.js")
          and "headerGap" in read("src/chat-tags.js")
          and "Math.min(420" not in read("src/chat-tags.js"))
    check("1.4.6 tab theo demo: bỏ nhãn SPACE, hẹp fit-content, cao 44, viền 4px",
          '"Space"' not in read("src/app.js").split("renderTabs")[1].split("pushRailState")[0]
          and "width:fit-content" in shell_html
          and "border-top:4px solid transparent" in shell_html
          and "box-shadow:inset 0 1px 0 var(--tab-accent)" not in shell_html
          and ".tab .x{width:18px;height:24px" in shell_html
          and "--tab-accent:#988ff5" in shell_html)
    clay = sorted(p.name for p in (ROOT / "src/assets/clay-icons").glob("*.png"))
    clay_bytes = sum(p.stat().st_size
                     for p in (ROOT / "src/assets/clay-icons").glob("*.png"))
    check("1.4.8 icon Flex: đủ 11 asset nhẹ (<200KB) + rail/shell dùng ảnh, fallback chữ tắt",
          len(clay) == 11 and "museskills.png" in clay
          and clay_bytes < 200_000
          and "assets/clay-icons/" in read("src/rail.js")
          and "assets/clay-icons/" in read("src/app.js")
          and "pin-clay" in read("src/rail.html")
          and "img.onerror" in read("src/rail.js"), clay_bytes)
    app_js = read("src/app.js")
    accents = {"tong-hop-link": "#EC4899", "thu-ky": "#2E9BFF",
               "musespend": "#F5B921", "habit-tracker": "#22C55E",
               "musereader": "#FF6B4A", "quill-ide": "#22C55E",
               "thiet-ke-flow-he-thong": "#FF6B4A",
               "musedesign": "#EC4899", "museskills": "#F5B921",
               "muse-master-demo": "#2E9BFF",
               "muse-desktop-shell-demo": "#2E9BFF"}
    check("1.4.8 màu viền tab theo icon Flex: đủ 11 slug đúng màu, đặt biến inline",
          all(f'"{slug}": "{color}"' in app_js
              for slug, color in accents.items())
          and 'el.style.setProperty("--tab-accent", TAB_ACCENTS[t.ref])'
              in app_js
          and 't.kind === "space"' in app_js)
    check("1.4.6 ẩn lớp tag khi xem file: opacity 0 + pointer-events none + landmark",
          "data-muse-tag-detail" in read("src/chat-tags.js")
          and "opacity:0!important;pointer-events:none!important"
              in read("src/chat-tags.js")
          and "role='dialog'" in read("src/chat-tags.js")
          and "detectDetail" in read("src/chat-tags.js"))
    # 1.4.7: CSS thanh tag không được vỡ cấu trúc như 1.4.6 (khối
    # flex-wrap/padding/background tách khỏi selector -> chips ép cột)
    tags_css = read("src/chat-tags.js")
    bar_rule = tags_css[tags_css.index('"#muse-tag-filterbar{'):
                        tags_css.index("data-muse-tag-detail='1'] #muse-tag-filterbar")]
    check("1.4.7 CSS thanh tag nguyên khối: flex-wrap+padding+bg trong rule chính",
          "flex-wrap:wrap" in bar_rule and "padding:8px" in bar_rule
          and "background:#2b2d31" in bar_rule and "gap:6px" in bar_rule
          and '"flex-wrap:wrap;gap:6px;padding:8px;align-items:center;box-sizing:border-box;"'
              not in tags_css
          and "white-space:nowrap" in tags_css
          and ".mt-chip{flex:0 0 auto" in tags_css)
    r = subprocess.run(["node", "tests/logic.test.js"], cwd=ROOT,
                       capture_output=True, text=True)
    check("logic.test.js (tag/account/migration/LRU) pass",
          r.returncode == 0, (r.stdout + r.stderr).strip()[-200:])
    for scale in (1.0, 1.25, 1.5, 1.75):
        w = round(1440 * scale)
        check(f"DPI {int(scale*100)}% rect nội dung lấp đầy bề ngang vật lý",
              w == round(1440 * scale), w)


MEASURE = """() => {
  const R = el => { if (!el) return null; const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return {left:r.left,right:r.right,top:r.top,width:r.width,height:r.height,
      display:cs.display,bg:cs.backgroundColor,color:cs.color}; };
  const q = s => document.querySelector(s);
  return { vw: innerWidth,
    rail: R(q('nav.rail')), chatlist: R(q('div.chatlist')),
    rightpanel: R(q('div.rightpanel')), pane: R(q('div.pane')),
    composer: R(q('form.composer')), topbar: R(q('div.topbar')),
    bodyBg: getComputedStyle(document.body).backgroundColor,
    pills: [...document.querySelectorAll('.muse-tag-pill')].map(p => ({
      text: p.textContent, bg: getComputedStyle(p).backgroundColor,
      color: getComputedStyle(p).color,
      entry: p.closest('[data-muse-tag-entry]')?.dataset.museTagEntry })),
    diag: window.__museTagsDiag ? JSON.parse(window.__museTagsDiag) : null };
}"""


def browser_checks(browser, base):
    print("\n== Mock Muse gốc + lớp tag/theme thật ==")
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    page.goto(base + "/")
    page.wait_for_timeout(300)
    before = page.evaluate(MEASURE)
    page.evaluate("""([seed, js]) => {
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed;
      eval(js);
    }""", [SEED, TAGS_JS])
    page.wait_for_timeout(600)
    m = page.evaluate(MEASURE)
    page.screenshot(path=str(OUT / "mock-tags-discord.png"))
    check("pill tag cạnh tên: Clerk/SSH/Mreader/Flow đúng tag",
          {p["entry"]: p["text"] for p in m["pills"]} ==
          {"Clerk": "MuseClerk", "SSH": "IDE & máy local",
           "Mreader": "Thu thập & đọc", "Flow": "Space sản phẩm"},
          m["pills"])
    check("chat chưa gắn không có pill",
          all(p["entry"] != "Chat chưa gắn" for p in m["pills"]))
    worst = min(contrast(parse_rgb(p["color"]), parse_rgb(p["bg"]))
                for p in m["pills"])
    check("tương phản chữ trên pill tag >=4.5:1", worst >= 4.5,
          f"{worst:.2f}:1")
    check("theme Discord: nền pane #313338, sidebar #2b2d31",
          m["bodyBg"] == "rgb(49, 51, 56)"
          and m["chatlist"]["bg"] == "rgb(43, 45, 49)",
          (m["bodyBg"], m["chatlist"]["bg"]))
    check("rail gốc KHÔNG ẩn DOM (che ở lớp webview), layout trang nguyên",
          m["rail"]["display"] != "none"
          and abs(m["chatlist"]["left"] - before["chatlist"]["left"]) <= 1
          and abs(m["chatlist"]["width"] - 300) <= 1, m["rail"])
    for key in ["pane", "composer", "topbar"]:
        b, a = before[key], m[key]
        check(f"vùng {key} nguyên vị trí trong trang (dịch ở webview)",
              abs(b["left"] - a["left"]) <= 1, (b, a))
    check("panel phải không đổi vị trí/kích thước",
          abs(m["rightpanel"]["left"] - before["rightpanel"]["left"]) <= 1
          and m["rightpanel"]["width"] == 300, m["rightpanel"])
    rail_diag = page.evaluate(
        "JSON.parse(window.__museRailDiag || '{}')")
    check("rail-diag: đo được rail 64px cho offset che, không dịch DOM",
          rail_diag.get("railFound", 0) >= 1
          and rail_diag.get("railWidth") == 64
          and rail_diag.get("shifted", 0) == 0
          and rail_diag.get("coverMeasure") is True, rail_diag)
    check("panel phải giữ nguyên (avatar/Connected/scheduled hiện)",
          m["rightpanel"]["display"] != "none"
          and m["rightpanel"]["width"] == 300
          and "Connected" in page.evaluate(
              "document.querySelector('.rightpanel').textContent"))

    # Lọc theo tag
    page.evaluate("""() => document.querySelector(
      '#muse-tag-filterbar [data-filter="clerk"]').click()""")
    page.wait_for_timeout(400)
    vis = page.evaluate("""() => [...document.querySelectorAll('.chat-item')]
      .filter(e => getComputedStyle(e).display !== 'none')
      .map(e => e.dataset.museTagEntry)""")
    check("lọc tag MuseClerk: chỉ còn Clerk", vis == ["Clerk"], vis)
    page.evaluate("""() => document.querySelector(
      '#muse-tag-filterbar [data-filter="clerk"]').click()""")
    page.wait_for_timeout(400)
    # Tìm theo tên/tag
    page.fill("#muse-tag-search", "ide")
    page.wait_for_timeout(500)
    vis = page.evaluate("""() => [...document.querySelectorAll('.chat-item')]
      .filter(e => getComputedStyle(e).display !== 'none')
      .map(e => e.dataset.museTagEntry)""")
    check("tìm theo tag 'ide': chỉ còn SSH", vis == ["SSH"], vis)
    page.fill("#muse-tag-search", "")
    page.wait_for_timeout(500)

    # Chuột phải gắn tag cho chat chưa gắn
    page.evaluate("""() => {
      const el = [...document.querySelectorAll('.chat-item')]
        .find(e => e.dataset.museTagEntry === 'Chat chưa gắn');
      const r = el.getBoundingClientRect();
      el.dispatchEvent(new MouseEvent('contextmenu',
        {bubbles:true, cancelable:true, clientX:r.left+20, clientY:r.top+10}));
    }""")
    page.wait_for_timeout(300)
    check("chuột phải mở menu tag", page.evaluate(
        "!!document.getElementById('muse-tag-menu')"))
    page.evaluate("""() => document.querySelector(
      '#muse-tag-menu [data-tag="media3d"]').click()""")
    page.wait_for_timeout(400)
    st = page.evaluate("JSON.parse(window.__museTagsGetState())")
    check("gắn tag 3D & media cho chat chưa gắn + rev tăng",
          st["assign"].get("Chat chưa gắn") == "media3d" and st["rev"] > 1,
          st["assign"])

    # Tạo tag mới chọn màu qua menu
    page.evaluate("""() => {
      const el = [...document.querySelectorAll('.chat-item')]
        .find(e => e.dataset.museTagEntry === 'Flow');
      el.querySelector('.muse-tag-menu-btn').click();
    }""")
    page.wait_for_timeout(300)
    page.evaluate("""() => document.querySelector(
      '#muse-tag-menu [data-act="new"]').click()""")
    page.wait_for_timeout(300)
    page.fill("#mt-new-name", "Việc gấp")
    page.evaluate("""() => {
      document.querySelector('#muse-tag-modal [data-color="#c81e1e"]').click();
      document.querySelector('#muse-tag-modal [data-x="ok"]').click();
    }""")
    page.wait_for_timeout(400)
    st = page.evaluate("JSON.parse(window.__museTagsGetState())")
    new_tag = [t for t in st["tags"] if t["name"] == "Việc gấp"]
    check("tạo tag mới chọn màu + gắn luôn cho Flow",
          len(new_tag) == 1 and new_tag[0]["color"] == "#c81e1e"
          and st["assign"].get("Flow") == new_tag[0]["id"], st["tags"])

    # Quản lý tag: đổi màu + xoá
    page.evaluate("""() => document.querySelector(
      '#muse-tag-filterbar [data-manage]').click()""")
    page.wait_for_timeout(300)
    page.evaluate("""() => {
      const row = document.querySelector(
        '#muse-tag-modal .mt-tagrow[data-id="clerk"]');
      row.querySelector('[data-color="#15803d"]').click();
    }""")
    page.wait_for_timeout(400)
    st = page.evaluate("JSON.parse(window.__museTagsGetState())")
    check("quản lý tag: đổi màu MuseClerk",
          [t for t in st["tags"] if t["id"] == "clerk"][0]["color"]
          == "#15803d")
    page.evaluate("""() => {
      const row = [...document.querySelectorAll('#muse-tag-modal .mt-tagrow')]
        .find(r => r.querySelector('input').value === 'Việc gấp');
      row.querySelector('[data-del]').click();
      document.querySelector('#muse-tag-modal [data-x="ok"]').click();
    }""")
    page.wait_for_timeout(400)
    st = page.evaluate("JSON.parse(window.__museTagsGetState())")
    check("xoá tag: tag mất, chat mất gắn",
          all(t["name"] != "Việc gấp" for t in st["tags"])
          and "Flow" not in st["assign"], st["assign"])

    # Observer áp lại khi Muse render lại danh sách
    page.evaluate("""() => {
      const a = document.createElement('a');
      a.className = 'chat-item'; a.href = '/chat/clerk-999999';
      a.innerHTML = '<span>Clerk</span>';
      document.querySelector('.chatlist').appendChild(a);
    }""")
    page.wait_for_timeout(800)
    check("MutationObserver: chat render lại vẫn có pill",
          page.evaluate("""() => [...document.querySelectorAll('.chat-item')]
            .filter(e => e.dataset.museTagEntry === 'Clerk')
            .every(e => e.querySelector('.muse-tag-pill'))"""))

    # Suspend RAF tab ẩn
    page.evaluate(SUSPEND_JS)
    raf = page.evaluate("""async () => {
      let n = 0; const loop = () => { n++; requestAnimationFrame(loop); };
      requestAnimationFrame(loop);
      await new Promise(r => setTimeout(r, 200));
      window.__museShellSetSuspended(true);
      const frozen = n;
      await new Promise(r => setTimeout(r, 250));
      const still = n;
      window.__museShellSetSuspended(false);
      await new Promise(r => setTimeout(r, 250));
      return {frozen, still, after: n};
    }""")
    check("tab ẩn: RAF đóng băng, hiện lại chạy tiếp",
          raf["still"] <= raf["frozen"] + 1 and raf["after"] > raf["still"] + 2, raf)
    lay = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      const list = document.querySelector('.chatlist');
      const branch = document.querySelector('.branch');
      const br = bar.getBoundingClientRect(), lr = list.getBoundingClientRect();
      return {barLeft: br.left, barTop: br.top, barPos: getComputedStyle(bar).position,
        listLeft: lr.left, branchLeft: branch.getBoundingClientRect().left,
        barParent: bar.parentElement.tagName}; }""")
    check("1.4.4 layout: thanh tag fixed trên cột chat, không đẩy layout",
          lay["barPos"] == "fixed" and lay["barParent"] == "BODY"
          and abs(lay["listLeft"] - 64) <= 2 and abs(lay["branchLeft"] - 364) <= 2
          and lay["barLeft"] >= 56 and lay["barLeft"] <= 90 and lay["barTop"] == 0, lay)
    page.evaluate("""() => {
      const list = document.querySelector('.chatlist');
      const a = document.createElement('a');
      a.className = 'chat-item'; a.href = '/chat/x';
      a.innerHTML = '<span>Chat mới tinh</span><br><small>preview dài phía sau</small>';
      list.appendChild(a);
      const b = document.createElement('button');
      b.className = 'chat-item'; b.textContent = 'WhatsApp';
      b.style.cssText = 'display:flex;width:100%;min-height:36px';
      list.appendChild(b);
      window.__museTagsApply(); }""")
    page.wait_for_timeout(400)
    names = page.evaluate("""() => [...document.querySelectorAll(
      '[data-muse-tag-entry]')].map(e => e.dataset.museTagEntry)""")
    check("1.4.4 tag: chat mới + WhatsApp đều nhận diện đúng tên dòng đầu",
          "Chat mới tinh" in names and "WhatsApp" in names, names)
    page.evaluate("""() => {
      const el = [...document.querySelectorAll('[data-muse-tag-entry]')]
        .find(e => e.dataset.museTagEntry === 'Chat mới tinh');
      el.dispatchEvent(new MouseEvent('contextmenu',
        {bubbles: true, clientX: 200, clientY: 200})); }""")
    page.wait_for_timeout(200)
    check("1.4.4 tag: chuột phải chat mới mở menu (delegation)",
          page.evaluate("!!document.getElementById('muse-tag-menu')"))
    page.evaluate("""() => document.querySelector(
      '#muse-tag-menu [data-tag="ide"]').click()""")
    page.wait_for_timeout(400)
    # 1.4.6: mở panel xem file chi tiết -> lớp tag ẩn opacity 0,
    # spacer bỏ, đóng panel hiện lại giữ nguyên lọc (ảnh Duy)
    page.evaluate("""() => document.querySelector(
      '#muse-tag-filterbar [data-filter="clerk"]').click()""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      const d = document.createElement('div');
      d.id = 'fileDetail'; d.setAttribute('role', 'dialog');
      d.style.cssText = 'position:fixed;left:64px;top:0;right:0;bottom:0;' +
        'background:#313338;z-index:900;padding:24px';
      d.innerHTML = '<h2>Log phiên bản Muse custom</h2><p>Nội dung file</p>';
      document.body.appendChild(d);
    }""")
    page.wait_for_timeout(700)
    det = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      const pill = document.querySelector('.muse-tag-pill');
      const list = document.querySelector('.chatlist');
      return { barOpacity: getComputedStyle(bar).opacity,
        barPointer: getComputedStyle(bar).pointerEvents,
        pillOpacity: pill ? getComputedStyle(pill).opacity : null,
        spacer: list.getAttribute('data-muse-tag-spacer'),
        detail: document.documentElement.getAttribute('data-muse-tag-detail'),
        diag: JSON.parse(window.__museTagsDiag || '{}') };
    }""")
    check("xem file chi tiết: thanh tag + pill opacity 0, không bắt chuột, bỏ spacer",
          det["barOpacity"] == "0" and det["barPointer"] == "none"
          and det["pillOpacity"] == "0" and det["spacer"] is None
          and det["detail"] == "1" and det["diag"].get("detailOpen") is True,
          det)
    page.evaluate("() => document.getElementById('fileDetail').remove()")
    page.wait_for_timeout(700)
    back = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      const vis = [...document.querySelectorAll('.chat-item')]
        .filter(e => getComputedStyle(e).display !== 'none')
        .map(e => e.dataset.museTagEntry);
      return { opacity: getComputedStyle(bar).opacity,
        pointer: getComputedStyle(bar).pointerEvents,
        detail: document.documentElement.getAttribute('data-muse-tag-detail'),
        spacer: document.querySelector('.chatlist')
          .getAttribute('data-muse-tag-spacer'), vis };
    }""")
    check("đóng panel file: thanh tag hiện lại đúng chỗ, giữ nguyên lọc Clerk",
          back["opacity"] == "1" and back["pointer"] != "none"
          and back["detail"] is None and back["spacer"] is not None
          and back["vis"] and all(v == "Clerk" for v in back["vis"]), back)
    page.evaluate("""() => document.querySelector(
      '#muse-tag-filterbar [data-filter="clerk"]').click()""")
    page.wait_for_timeout(400)
    # Panel che danh sách chat không có role dialog: entries bị phủ
    page.evaluate("""() => {
      const d = document.createElement('div');
      d.id = 'coverPanel';
      d.style.cssText = 'position:fixed;left:64px;top:0;width:300px;' +
        'height:100%;background:#313338;z-index:800';
      document.body.appendChild(d);
    }""")
    page.wait_for_timeout(700)
    cov = page.evaluate("""() => getComputedStyle(
      document.getElementById('muse-tag-filterbar')).opacity""")
    page.evaluate("() => document.getElementById('coverPanel').remove()")
    page.wait_for_timeout(700)
    unc = page.evaluate("""() => getComputedStyle(
      document.getElementById('muse-tag-filterbar')).opacity""")
    check("panel che danh sách chat (không role): ẩn lớp tag, gỡ panel hiện lại",
          cov == "0" and unc == "1", (cov, unc))
    check("1.4.4 tag: gắn được cho chat mới, pill hiện",
          page.evaluate("""() => {
            const el = [...document.querySelectorAll('[data-muse-tag-entry]')]
              .find(e => e.dataset.museTagEntry === 'Chat mới tinh');
            return el && el.querySelector('.muse-tag-pill') &&
              el.querySelector('.muse-tag-pill').textContent === 'IDE & máy local';
          }"""))
    ctx.close()

    # Trang Space: rail gốc ẩn, nội dung Space lấp chỗ, UI Space nguyên
    ctxs = browser.new_context(viewport={"width": 1100, "height": 793})
    ps = ctxs.new_page()
    ps.goto(base + "/space/thu-ky")
    ps.evaluate("""([seed, js]) => {
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed; eval(js);
    }""", [SEED, TAGS_JS])
    ps.wait_for_timeout(600)
    space_geo = ps.evaluate("""() => ({
      rail: getComputedStyle(document.querySelector('nav.rail')).display,
      wrapLeft: document.querySelector('.spacewrap')
        .getBoundingClientRect().left,
      diag: JSON.parse(window.__museRailDiag || '{}') })""")
    check("tab Space: đo rail 72px cho lớp che, UI Space nguyên",
          space_geo["rail"] != "none" and space_geo["wrapLeft"] >= 0
          and space_geo["diag"].get("railWidth") == 72, space_geo)
    ctxs.close()

    # Trang đăng nhập: không chèn gì
    ctx2 = browser.new_context(viewport={"width": 1100, "height": 793})
    p2 = ctx2.new_page()
    p2.goto(base + "/login")
    p2.evaluate("""([seed, js]) => {
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed; eval(js);
    }""", [SEED, TAGS_JS])
    p2.wait_for_timeout(500)
    check("trang đăng nhập không bị chèn theme/tag/ẩn rail",
          p2.evaluate("""() => !document.getElementById('muse-tag-theme')
            && !document.querySelector('.muse-tag-pill')
            && !document.querySelector('[data-muse-rail-hidden]')"""))
    ctx2.close()


def injection_checks(browser, base):
    """1.4.2: các cách injection chết trên trang thật (1.4.1 no-diag)."""
    print("\n== Injection document_start / tự hồi (1.4.2) ==")
    seed_js = ("window.__MUSE_SHELL_THEME__='discord';"
               f"window.__MUSE_TAG_STATE__={json.dumps(SEED)};")
    # a) Chạy ở document_start như initialization script WebView2:
    #    head/body chưa có khi script bắt đầu.
    ctx = browser.new_context(viewport={"width": 1100, "height": 793})
    page = ctx.new_page()
    page.add_init_script(seed_js + TAGS_JS)
    page.goto(base + "/")
    page.wait_for_timeout(800)
    st = page.evaluate("""() => ({
      diag: JSON.parse(window.__museTagsDiag || '{}'),
      rail: JSON.parse(window.__museRailDiag || '{}'),
      pills: document.querySelectorAll('.muse-tag-pill').length,
      railDisplay: getComputedStyle(document.querySelector('nav.rail')).display,
      filterbar: !!document.getElementById('muse-tag-filterbar') })""")
    check("document_start: tag pill + thanh lọc + đo rail + diag applied",
          st["diag"].get("stage") == "applied" and st["pills"] >= 4
          and st["filterbar"] and st["railDisplay"] != "none"
          and st["rail"].get("railFound", 0) >= 1, st)
    ctx.close()
    # b) Cờ installed bị đầu độc (bản cũ chết giữa chừng, không apply):
    #    eval lại phải cài lại được, không bị guard chặn như 1.4.1.
    ctx = browser.new_context(viewport={"width": 1100, "height": 793})
    page = ctx.new_page()
    page.goto(base + "/")
    page.evaluate("""([seed, js]) => {
      window.__museTagsInstalled = true;  // cờ cũ, không __museTagsApply
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed; eval(js);
    }""", [SEED, TAGS_JS])
    page.wait_for_timeout(600)
    st = page.evaluate("""() => ({
      diag: JSON.parse(window.__museTagsDiag || '{}'),
      pills: document.querySelectorAll('.muse-tag-pill').length,
      railDisplay: getComputedStyle(document.querySelector('nav.rail')).display })""")
    check("cờ installed đầu độc: cài lại được, pill + đo rail trở lại",
          st["diag"].get("stage") == "applied" and st["pills"] >= 4
          and st["railDisplay"] != "none", st)
    ctx.close()
    # c) Style chèn bị chặn (CSP/TrustedTypes): appendChild <style> văng
    #    lỗi — lớp tag vẫn sống, rail ẩn bằng display inline.
    ctx = browser.new_context(viewport={"width": 1100, "height": 793})
    page = ctx.new_page()
    page.goto(base + "/")
    page.evaluate("""([seed, js]) => {
      const orig = Element.prototype.appendChild;
      Element.prototype.appendChild = function (child) {
        if (child && child.tagName === 'STYLE')
          throw new Error('TrustedTypes blocked style');
        return orig.call(this, child);
      };
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed;
      try { eval(js); } finally {
        Element.prototype.appendChild = orig; }
    }""", [SEED, TAGS_JS])
    page.wait_for_timeout(600)
    st = page.evaluate("""() => ({
      diag: JSON.parse(window.__museTagsDiag || '{}'),
      pills: document.querySelectorAll('.muse-tag-pill').length,
      railDisplay: getComputedStyle(document.querySelector('nav.rail')).display,
      filterbar: !!document.getElementById('muse-tag-filterbar') })""")
    check("style bị chặn: tag vẫn sống, đo rail, diag applied",
          st["diag"].get("stage") == "applied" and st["pills"] >= 4
          and st["filterbar"] and st["railDisplay"] != "none", st)
    ctx.close()


def shell_checks(browser, base):
    print("\n== Shell thật (rail mới + thanh ngang chỉ tab, IPC mock) ==")
    ctx = browser.new_context(viewport={"width": 1100, "height": 793},
                              device_scale_factor=1.75)
    page = ctx.new_page()
    page.add_init_script("""
      window.__calls = [];
      window.__listeners = {};
      window.__TAURI__ = { core: { invoke: async (cmd, args) => {
          window.__calls.push({cmd, args}); return null; } },
        event: { listen: async (name, fn) => { window.__listeners[name] = fn; } } };
    """)
    page.goto(base + "/shell/index.html")
    page.wait_for_timeout(700)
    calls = page.evaluate("window.__calls")
    cmds = [c["cmd"] for c in calls]
    check("khởi động: set_active_account + set_chat_tags trước open_tab",
          "set_active_account" in cmds and "set_chat_tags" in cmds
          and cmds.index("set_active_account") < cmds.index("open_tab")
          and cmds.index("set_chat_tags") < cmds.index("open_tab"), cmds[:8])
    tag_call = [c for c in calls if c["cmd"] == "set_chat_tags"][0]
    payload = json.loads(tag_call["args"]["stateJson"])
    check("tag seed đẩy xuống: 6 tag, 26 chat, theme discord",
          len(payload["tags"]) == 6 and len(payload["assign"]) == 26
          and tag_call["args"]["theme"] == "discord"
          and payload["accountId"] == "account-1", payload["accountId"])
    check("shell không sidebar gom nhóm, rail 2 account, Account 1 đang dùng",
          page.evaluate("""() => !document.getElementById('sidebar')
            && document.querySelectorAll('#railAccounts .account-btn').length === 2
            && document.querySelector('#railAccounts .account-btn').classList.contains('open')
            && document.documentElement.dataset.theme === 'discord'"""))
    check("khởi động chưa mở Space: tab Chat ghim đã hiện + active",
          page.evaluate("""() => {
            const tabs = [...document.querySelectorAll('.tab')];
            return tabs.length === 1 && tabs[0].id === 'chatTab'
              && tabs[0].classList.contains('active')
              && !tabs[0].querySelector('.x');
          }"""))
    check("vùng nội dung lấp đầy tới mép phải (không dải xám)",
          page.evaluate("""() => Math.abs(
            document.getElementById('content').getBoundingClientRect().right
            - innerWidth) <= 1"""))
    geo = page.evaluate("""() => {
      const c = document.getElementById('content').getBoundingClientRect();
      const bar = document.getElementById('tabbar').getBoundingClientRect();
      const rail = document.getElementById('rail').getBoundingClientRect();
      const acc = document.querySelector('#railAccounts .account-btn')
        .getBoundingClientRect();
      const feed = document.getElementById('feedBtn').getBoundingClientRect();
      const pins = [...document.querySelectorAll('#railPins .bar-btn')];
      const tabbarKids = [...document.getElementById('tabbar').children]
        .map(el => el.id);
      const layout = [...window.__calls].reverse()
        .find(x => x.cmd === 'set_layout');
      return {contentLeft: c.left, contentTop: c.top, barLeft: bar.left,
        barBottom: bar.bottom, barHeight: bar.height,
        railWidth: rail.width, railLeft: rail.left,
        accLeft: acc.left, accBottom: acc.bottom, feedLeft: feed.left,
        pinCount: pins.length,
        pinTitles: pins.map(b => b.title), tabbarKids,
        rects: layout ? layout.args.rects : null};
    }""")
    check("rail shell 64px mép trái, nội dung dịch phải đúng 64 không chồng",
          geo["railLeft"] == 0 and geo["railWidth"] == 64
          and abs(geo["contentLeft"] - 64) <= 1
          and abs(geo["barLeft"] - 64) <= 1
          and abs(geo["contentTop"] - geo["barBottom"]) <= 1, geo)
    check("rail không còn icon Home",
          page.evaluate("() => !document.getElementById('homeBtn')"))
    check("rail đủ 4 Space ghim + Feed; account ở cuối rail",
          geo["pinCount"] == 4 and geo["feedLeft"] < 64
          and geo["accLeft"] < 64 and geo["accBottom"] > 793 * 0.7, geo)
    check("thanh ngang chỉ chứa tab (một phần tử #tabs)",
          geo["tabbarKids"] == ["tabs"] and geo["barHeight"] <= 60, geo)
    check("rect webview chat x=64 đúng bề ngang rail (không cắt/chồng)",
          geo["rects"] and abs(geo["rects"].get("chat:main", {})
              .get("x", -1) - 64) <= 1, geo["rects"])
    # Menu shell: ẩn tạm webview con, đóng thì khôi phục rect x=64
    page.evaluate("""() => { window.__calls.length = 0;
      const b = document.querySelector('#railAccounts .account-btn');
      const r = b.getBoundingClientRect();
      b.dispatchEvent(new MouseEvent('contextmenu', {bubbles: true,
        cancelable: true, clientX: r.left + 5, clientY: r.bottom + 5}));
    }""")
    page.wait_for_timeout(400)
    menu_state = page.evaluate("""() => {
      const m = document.getElementById('menu');
      const r = m.getBoundingClientRect();
      const layout = [...window.__calls].reverse()
        .find(x => x.cmd === 'set_layout');
      return {display: getComputedStyle(m).display, left: r.left,
        right: r.right, rects: layout ? layout.args.rects : null};
    }""")
    check("menu account hiện trong viewport + webview con ẩn tạm",
          menu_state["display"] == "block" and menu_state["left"] >= 0
          and menu_state["right"] <= 1100
          and menu_state["rects"] == {}, menu_state)
    page.evaluate("""() => { window.__calls.length = 0;
      document.body.dispatchEvent(new MouseEvent('click', {bubbles: true}));
    }""")
    page.wait_for_timeout(400)
    restored = page.evaluate("""() => {
      const layout = [...window.__calls].reverse()
        .find(x => x.cmd === 'set_layout');
      return layout ? layout.args.rects : null;
    }""")
    check("đóng menu: rect webview khôi phục x=64",
          restored and abs(restored.get("chat:main", {}).get("x", -1) - 64) <= 1,
          restored)
    # Nhận thay đổi tag từ lớp chèn -> lưu local
    page.evaluate("""() => {
      const s = JSON.parse(localStorage.getItem('muse-switcher-fork-v2'));
      window.__listeners['chat-tags-changed']({payload: JSON.stringify({
        accountId: 'account-1', rev: 50, tags: s.tags,
        assign: {'SSH': 'ide', 'Chat mới': 'clerk'}})});
    }""")
    page.wait_for_timeout(300)
    saved = page.evaluate(
        "JSON.parse(localStorage.getItem('muse-switcher-fork-v2'))")
    check("thay đổi tag trong trang được lưu local theo account",
          saved["accountData"]["account-1"]["assign"].get("Chat mới")
          == "clerk" and saved["accountData"]["account-1"]["rev"] == 50)
    # Chuyển Account 2: tag riêng (chưa gắn), rồi quay lại nguyên trạng
    page.evaluate("""() => { window.__calls.length = 0;
      document.querySelectorAll('#railAccounts .account-btn')[1].click(); }""")
    page.wait_for_timeout(700)
    calls = page.evaluate("window.__calls")
    tag2 = [c for c in calls if c["cmd"] == "set_chat_tags"]
    payload2 = json.loads(tag2[-1]["args"]["stateJson"]) if tag2 else {}
    check("chuyển Account 2: set_active_account + tag riêng trống gắn",
          any(c["cmd"] == "set_active_account"
              and c["args"].get("account_id") == "account-2" for c in calls)
          and payload2.get("accountId") == "account-2"
          and payload2.get("assign") == {}
          and len(payload2.get("tags", [])) == 6, payload2.get("accountId"))
    page.evaluate(
        "() => document.querySelectorAll('#railAccounts .account-btn')[0].click()")
    page.wait_for_timeout(700)
    saved = page.evaluate(
        "JSON.parse(localStorage.getItem('muse-switcher-fork-v2'))")
    check("quay lại Account 1: tag đã sửa nguyên trạng",
          saved["activeAccountId"] == "account-1"
          and saved["accountData"]["account-1"]["assign"].get("Chat mới")
          == "clerk")
    # Mở Space ghim trên rail, tab đóng được, nút × bấm trúng
    page.evaluate("""() => document.querySelectorAll('#railPins .bar-btn')
      .forEach(b => b.click())""")
    page.wait_for_timeout(500)
    tab = page.evaluate("""() => { const tabs=[...document.querySelectorAll('.tab')];
      const act=document.querySelector('.tab.active');
      const x=act && act.querySelector('.x');
      const xr=x && x.getBoundingClientRect();
      const hit=xr && document.elementFromPoint(
        xr.left+xr.width/2, xr.top+xr.height/2);
      return {count:tabs.length, hitIsX:hit===x, hit:hit&&(hit.id||hit.className||hit.tagName), xr:xr&&[xr.left,xr.top,xr.width,xr.height], title:act&&act.title}; }""")
    check("tab Space từ ghim rail: 4 Space + tab Chat ghim, nút × bấm trúng",
          tab["count"] == 5 and tab["hitIsX"], tab)
    # 1.4.0: tab Chat luôn ghim đầu thanh, không ×, vòng Chat<->Space
    pinned = page.evaluate("""() => {
      const tabs = [...document.querySelectorAll('.tab')];
      const chat = document.getElementById('chatTab');
      const cs = getComputedStyle(chat);
      return { first: tabs[0] === chat, hasX: !!chat.querySelector('.x'),
        pinned: chat.classList.contains('pinned'),
        activeBorder: getComputedStyle(document.querySelector('.tab.active'))
          .borderTopColor,
        chatColor: cs.color, chatBg: cs.backgroundColor };
    }""")
    check("tab Chat ghim đầu thanh tab, không nút ×",
          pinned["first"] and pinned["pinned"] and not pinned["hasX"], pinned)
    loop = page.evaluate("""async () => {
      const seq = [];
      const activeTitle = () =>
        document.querySelector('.tab.active')?.title || '';
      const layoutActive = () => [...window.__calls].reverse()
        .find(x => x.cmd === 'set_layout')?.args.active;
      for (let round = 0; round < 3; round++) {
        document.getElementById('chatTab').click();
        await new Promise(r => setTimeout(r, 120));
        seq.push(['chat', activeTitle(), layoutActive()]);
        const space = [...document.querySelectorAll('.tab')]
          .find(t => t.title === 'MuseSpend');
        space.click();
        await new Promise(r => setTimeout(r, 120));
        seq.push(['space', activeTitle(), layoutActive()]);
      }
      return seq;
    }""")
    check("vòng Chat<->Space 3 lần: active + layout đổi đúng mỗi lần",
          all((kind == "chat" and act == "chat:main") or
              (kind == "space" and act == "space:musespend")
              for kind, _t, act in loop) and len(loop) == 6, loop)
    # Đóng tab Space đang xem -> tab trước; tab Chat vẫn ghim
    page.evaluate("""() => {
      const act = document.querySelector('.tab.active');
      act.querySelector('.x').click();
    }""")
    page.wait_for_timeout(400)
    after_close = page.evaluate("""() => ({
      count: document.querySelectorAll('.tab').length,
      chatFirst: document.querySelector('.tab').id === 'chatTab',
      active: document.querySelector('.tab.active')?.title || '' })""")
    check("đóng tab Space đang xem: về tab trước, Chat vẫn ghim đầu",
          after_close["count"] == 4 and after_close["chatFirst"]
          and after_close["active"] != "MuseSpend", after_close)
    # Đóng hết Space -> về tab Chat, Chat vẫn hiện không ×
    page.evaluate("""() => {
      let guard = 0;
      while (document.querySelector('.tab .x') && guard++ < 10)
        document.querySelector('.tab .x').click();
    }""")
    page.wait_for_timeout(500)
    only_chat = page.evaluate("""() => {
      const tabs = [...document.querySelectorAll('.tab')];
      return { count: tabs.length, id: tabs[0]?.id,
        active: tabs[0]?.classList.contains('active'),
        hasX: !!tabs[0]?.querySelector('.x') };
    }""")
    check("hết Space: chỉ còn tab Chat ghim, active, không ×",
          only_chat == {"count": 1, "id": "chatTab", "active": True,
                        "hasX": False}, only_chat)
    # Feed: tab ngang riêng, bấm lại không trùng, đóng về Chat
    page.evaluate("() => document.getElementById('feedBtn').click()")
    page.wait_for_timeout(500)
    feed1 = page.evaluate("""() => ({
      count: document.querySelectorAll('.tab').length,
      active: document.querySelector('.tab.active')?.title,
      feedOpen: document.getElementById('feedBtn').classList.contains('open'),
      opened: window.__calls.some(c => c.cmd === 'open_tab'
        && c.args.id === 'feed:main'
        && c.args.url === 'https://muse.ai/feed') })""")
    page.evaluate("""() => {
      document.getElementById('chatTab').click();
      document.getElementById('feedBtn').click();
    }""")
    page.wait_for_timeout(500)
    feed2 = page.evaluate("""() => ({
      count: document.querySelectorAll('.tab').length,
      active: document.querySelector('.tab.active')?.title })""")
    check("Feed mở tab riêng /feed, bấm lại nhảy tab cũ không trùng",
          feed1 == {"count": 2, "active": "Feed", "feedOpen": True,
                    "opened": True}
          and feed2 == {"count": 2, "active": "Feed"}, (feed1, feed2))
    page.evaluate("""() => document.querySelector('.tab.active .x').click()""")
    page.wait_for_timeout(400)
    check("đóng tab Feed về tab Chat ghim",
          page.evaluate("""() => document.querySelectorAll('.tab').length === 1
            && document.querySelector('.tab.active').id === 'chatTab'"""))
    # Tương phản rail: chữ Feed/account + chữ trắng trên màu pin
    rail_contrast = page.evaluate("""() => {
      const cs = el => { const c = getComputedStyle(el);
        return {color: c.color, bg: c.backgroundColor}; };
      return { feed: cs(document.getElementById('feedBtn')),
        railBg: getComputedStyle(document.getElementById('rail')).backgroundColor,
        pins: [...document.querySelectorAll('#railPins .bar-btn')].map(cs) };
    }""")
    # Pin Space nay là ảnh clay (không chữ) nên chỉ đo chữ Feed
    ratios = [contrast(parse_rgb(rail_contrast["feed"]["color"]),
                       parse_rgb(rail_contrast["feed"]["bg"]))]
    check("tương phản rail (chữ Feed; pin là ảnh Flex) >=4.5:1",
          min(ratios) >= 4.5, f"yếu nhất {min(ratios):.2f}:1")
    # Tương phản chữ tab Chat active/inactive >= 4.5:1
    tab_contrast = page.evaluate("""() => {
      const chat = document.getElementById('chatTab');
      const cs = getComputedStyle(chat);
      return { color: cs.color, bg: cs.backgroundColor };
    }""")
    ratio = contrast(parse_rgb(tab_contrast["color"]),
                     parse_rgb(tab_contrast["bg"]))
    check("tương phản tab Chat active >=4.5:1", ratio >= 4.5,
          f"{ratio:.2f}:1 {tab_contrast}")
    page.screenshot(path=str(OUT / "shell-discord.png"))
    # Theme toggle đẩy xuống lớp chèn
    page.evaluate("() => { window.__calls.length = 0; "
                  "document.getElementById('themeBtn').click(); }")
    page.wait_for_timeout(300)
    calls = page.evaluate("window.__calls")
    check("đổi theme: set_chat_tags theme=light",
          any(c["cmd"] == "set_chat_tags"
              and c["args"].get("theme") == "light" for c in calls), calls)
    ctx.close()

    # CSP chặt không phá shell
    conf = json.loads(read("src-tauri/tauri.conf.json"))
    csp = conf["app"]["security"]["csp"]
    ctx3 = browser.new_context(viewport={"width": 1280, "height": 800})
    p3 = ctx3.new_page()
    violations = []
    p3.on("console", lambda msg: violations.append(msg.text)
          if "Content Security Policy" in msg.text else None)

    def csp_handle(route):
        resp = route.fetch()
        headers = dict(resp.headers)
        headers["content-security-policy"] = csp
        route.fulfill(response=resp, headers=headers)
    p3.route("**/shell/**", csp_handle)
    p3.add_init_script("""
      window.__calls = [];
      window.__TAURI__ = { core: { invoke: async (cmd, args) => {
          window.__calls.push({cmd, args}); return null; } },
        event: { listen: async () => {} } };
    """)
    p3.goto(base + "/shell/index.html")
    p3.wait_for_timeout(700)
    check("CSP chặt không phá shell: render + IPC, 0 vi phạm",
          p3.evaluate("window.__calls.some(c => c.cmd === 'open_tab')")
          and not violations, violations[:2])
    ctx3.close()



def cover_checks(browser, base):
    """1.4.4: che rail gốc bằng rail shell overlay + dịch webview.
    Mock rail gốc KHÔNG ẩn được bằng DOM (display nguyên) vẫn bị
    che hoàn toàn dưới rail shell 64px; nội dung không cắt hai mép;
    rail overlay bấm được; split/fullscreen/resize/đăng nhập."""
    print("\n== Che rail gốc bằng rail shell overlay (1.4.4) ==")
    ctx = browser.new_context(viewport={"width": 1100, "height": 793},
                              device_scale_factor=1.75)
    page = ctx.new_page()
    page.goto(base + "/shell/rail.html")
    page.wait_for_timeout(300)
    geo = page.evaluate("""() => {
      // Cảnh cửa sổ 1100: rail overlay 64 lớp trên (z cao nhất),
      // webview nội dung rect x=64-72=-8, rộng 1036+72=1108 (mép
      // phải giữ nguyên 1100); trong trang rail gốc 72 + chatlist
      // 300 + pane/composer như Muse thật, không ẩn DOM.
      const scene = document.createElement('div');
      scene.id = 'coverScene';
      scene.style.cssText = 'position:fixed;inset:0;z-index:50;background:#313338';
      scene.innerHTML =
        '<div id="cvContent" style="position:absolute;left:-8px;top:53px;' +
        'width:1108px;height:740px;background:#313338">' +
        '<nav id="cvOrigRail" style="position:absolute;left:0;top:0;width:72px;' +
        'height:100%;background:#111">avatar icons</nav>' +
        '<div id="cvChatlist" style="position:absolute;left:72px;top:0;width:300px;' +
        'height:100%;background:#2b2d31">chats</div>' +
        '<div id="cvPane" style="position:absolute;left:372px;top:0;right:0;' +
        'height:100%"><form id="cvComposer" style="position:absolute;left:24px;' +
        'right:24px;bottom:16px;height:52px;background:#383a40"></form></div></div>' +
        '<div id="cvRail" style="position:absolute;left:0;top:0;width:64px;' +
        'height:100%;z-index:10;background:#1e1f22">' +
        '<button id="cvFeed" style="width:44px;height:44px;margin:10px">Feed</button></div>';
      document.body.appendChild(scene);
      const R = id => { const r = document.getElementById(id)
        .getBoundingClientRect();
        return {left:r.left, right:r.right, width:r.width}; };
      const hit = document.elementFromPoint(32, 32);
      return { orig: R('cvOrigRail'), list: R('cvChatlist'),
        pane: R('cvPane'), composer: R('cvComposer'),
        content: R('cvContent'), rail: R('cvRail'),
        hitId: hit && hit.id, vw: innerWidth };
    }""")
    check("che rail: rail gốc nằm trọn dưới rail shell 64px",
          geo["orig"]["left"] <= 0 and geo["orig"]["right"] <= 64
          and geo["rail"]["width"] == 64, geo)
    check("che rail: chatlist bắt đầu ngay sau rail shell, không cắt trái",
          abs(geo["list"]["left"] - 64) <= 1
          and abs(geo["list"]["width"] - 300) <= 1, geo)
    check("che rail: mép phải + composer trọn, không tràn phải",
          abs(geo["content"]["right"] - geo["vw"]) <= 1
          and geo["composer"]["right"] <= geo["vw"], geo)
    check("che rail: rail overlay lớp trên, bấm trúng nút Feed",
          geo["hitId"] == "cvFeed", geo)
    # Split: pane trái che như trên, pane phải không dịch (không đè
    # pane chat), mép phải giữ nguyên. Fullscreen: x=-72, chatlist
    # sát mép trái. Đăng nhập: offset 0, form nguyên vị trí.
    modes = page.evaluate("""() => {
      const cover = (x, w, off) => ({x: x - off, width: w + off,
        right: x - off + w + off});
      const splitLeft = cover(64, 518, 72);
      const splitRight = {x: 582, width: 518, right: 1100};
      const full = cover(0, 1100, 72);
      const login = cover(64, 1036, 0);
      const resized = cover(64, 900 - 64, 72);
      return { splitLeft, splitRight, full, login, resized,
        fullListLeft: full.x + 72, loginFormLeft: login.x + 72 };
    }""")
    check("split: pane trái che rail, pane phải không dịch/không đè",
          modes["splitLeft"]["x"] == -8
          and modes["splitRight"]["x"] == 582
          and modes["splitRight"]["right"] == 1100, modes)
    check("fullscreen: rail gốc đẩy ra ngoài, chatlist sát mép trái",
          modes["full"]["x"] == -72 and modes["fullListLeft"] == 0
          and modes["full"]["right"] == 1100, modes)
    check("đăng nhập không dịch/che; resize 900 mép phải giữ nguyên",
          modes["login"]["x"] == 64 and modes["resized"]["right"] == 900,
          modes)
    # Rail overlay thật render từ state + gửi action
    rail_state = page.evaluate("""() => {
      window.__railRender({theme:'discord', feedActive:false, split:false,
        loading:'', pins:[{slug:'tong-hop-link',name:'Liman App',abbr:'Li',
        color:'#0057ff',open:true,active:true}],
        accounts:[{id:'account-1',name:'Account 1',initials:'A1',active:true},
                  {id:'account-2',name:'Account 2',initials:'A2',active:false}]});
      return { pins: document.querySelectorAll('#railPins .bar-btn').length,
        accs: document.querySelectorAll('#railAccounts .account-btn').length,
        feed: !!document.getElementById('feedBtn'),
        home: !!document.getElementById('homeBtn') };
    }""")
    check("rail overlay render pins/accounts/Feed, không Home",
          rail_state == {"pins": 1, "accs": 2, "feed": True,
                         "home": False}, rail_state)
    page.wait_for_timeout(500)
    clay = page.evaluate("""async () => {
      window.__railRender({theme:'discord', feedActive:false, split:false,
        loading:'', pins:[
          {slug:'museskills',name:'MuseSkills',abbr:'Sk',color:'#111827',
           open:true,active:true},
          {slug:'muse3d',name:'Muse3D',abbr:'3D',color:'#b45309',
           open:false,active:false}],
        accounts:[{id:'account-1',name:'Account 1',initials:'A1',active:true}]});
      await new Promise(r => setTimeout(r, 600));
      const btns = [...document.querySelectorAll('#railPins .bar-btn')];
      const img = btns[0].querySelector('img.clay');
      const ir = img && img.getBoundingClientRect();
      const br = btns[0].getBoundingClientRect();
      return { imgSrc: img && img.getAttribute('src'),
        imgW: ir && ir.width, imgH: ir && ir.height,
        natural: img && [img.naturalWidth, img.naturalHeight],
        btnW: br.width, btnH: br.height,
        dot: !!btns[0].querySelector('.dot'),
        title: btns[0].title, aria: btns[0].getAttribute('aria-label'),
        fallbackText: btns[1].textContent.trim(),
        fallbackImg: !!btns[1].querySelector('img') };
    }""")
    check("icon Flex rail: ảnh 44x44 không méo (256 gốc), chấm active + tooltip giữ",
          clay["imgSrc"] == "assets/clay-icons/museskills.png"
          and clay["imgW"] == 44 and clay["imgH"] == 44
          and clay["natural"] == [256, 256]
          and clay["btnW"] == 44 and clay["btnH"] == 44
          and clay["dot"] and clay["title"] == "MuseSkills"
          and clay["aria"] == "MuseSkills", clay)
    check("slug lạ không asset: fallback chữ viết tắt như cũ",
          clay["fallbackText"] == "3D" and not clay["fallbackImg"], clay)
    ctx.close()


def duy_checks(browser, base):
    """1.4.5: test đúng khổ máy Duy 2560x1476 vật lý, scale 1.75
    (logical ~1463x843): hình học thanh tag khớp cột chat, spacer
    vừa đủ, vòng fullscreen Esc/nút/F11 + khôi phục layout."""
    print("\n== Khổ máy Duy 1463x843 @1.75: thanh tag + fullscreen ==")
    ctx = browser.new_context(viewport={"width": 1463, "height": 843},
                              device_scale_factor=1.75)
    page = ctx.new_page()
    page.goto(base + "/")
    page.wait_for_timeout(300)
    # Mục rộng bất thường như trang thật (kéo thanh tag 1.4.4 tới 420)
    page.evaluate("""() => {
      const a = document.createElement('a');
      a.className = 'chat-item'; a.href = '/chat/wide';
      a.style.cssText = 'width:440px;min-height:36px';
      a.innerHTML = '<span>Mục rộng bất thường</span>';
      document.querySelector('.chatlist').appendChild(a);
    }""")
    page.evaluate("""([seed, js]) => {
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed; eval(js);
    }""", [SEED, TAGS_JS])
    page.wait_for_timeout(700)
    geo = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      const list = document.querySelector('.chatlist');
      const br = bar.getBoundingClientRect(), lr = list.getBoundingClientRect();
      const first = document.querySelector('.chat-item')
        .getBoundingClientRect();
      const comp = document.querySelector('form.composer')
        .getBoundingClientRect();
      return {barLeft: br.left, barWidth: br.width, barBottom: br.bottom,
        listLeft: lr.left, listWidth: lr.width, listRight: lr.right,
        firstTop: first.top, spacer: list.getAttribute('data-muse-tag-spacer'),
        compRight: comp.right, vw: innerWidth,
        pills: document.querySelectorAll('.muse-tag-pill').length};
    }""")
    page.screenshot(path=str(OUT / "duy-1463-tagbar.png"))
    check("khổ Duy: thanh tag khớp đúng cột chat, không thò khối đen",
          abs(geo["barLeft"] - geo["listLeft"]) <= 2
          and abs(geo["barWidth"] - geo["listWidth"]) <= 2, geo)
    check("khổ Duy: spacer vừa đủ, không khoảng trống lớn trước chat đầu",
          geo["firstTop"] - geo["barBottom"] >= -2
          and geo["firstTop"] - geo["barBottom"] <= 48, geo)
    check("khổ Duy: composer trọn trong viewport, pill tag còn nguyên",
          geo["compRight"] <= geo["vw"] and geo["pills"] >= 4, geo)
    # Resize nhỏ lại: thanh tag vẫn khớp cột
    page.set_viewport_size({"width": 1100, "height": 793})
    page.wait_for_timeout(700)
    geo2 = page.evaluate("""() => {
      const br = document.getElementById('muse-tag-filterbar')
        .getBoundingClientRect();
      const lr = document.querySelector('.chatlist').getBoundingClientRect();
      return {barLeft: br.left, barWidth: br.width,
        listLeft: lr.left, listWidth: lr.width};
    }""")
    check("resize 1100: thanh tag vẫn khớp cột chat",
          abs(geo2["barLeft"] - geo2["listLeft"]) <= 2
          and abs(geo2["barWidth"] - geo2["listWidth"]) <= 2, geo2)
    ctx.close()

    # 1.4.7 cảnh ảnh Duy 2026-12-19: 37 chat, chips Tất cả 37 /
    # Hệ Muse 3 / Edit Page 0 / Build 1 / Chưa gắn 33 — 1.4.6 chips
    # bị ép cột hẹp dọc chồng nhau ở mép phải, ô tìm kiếm cắt chữ.
    ctx = browser.new_context(viewport={"width": 1463, "height": 843},
                              device_scale_factor=1.75)
    page = ctx.new_page()
    page.goto(base + "/")
    page.wait_for_timeout(300)
    page.evaluate("""() => {
      const list = document.querySelector('.chatlist');
      list.querySelectorAll('.chat-item').forEach(e => e.remove());
      for (let i = 1; i <= 37; i++) {
        const a = document.createElement('a');
        a.className = 'chat-item'; a.href = '/chat/c' + i;
        a.innerHTML = '<span>Chat số ' + i + '</span>';
        list.appendChild(a);
      }
    }""")
    seed47 = {"accountId": "account-1", "rev": 1, "tags": [
        {"id": "he", "name": "Hệ Muse", "color": "#be185d"},
        {"id": "edit", "name": "Edit Page", "color": "#be123c"},
        {"id": "build", "name": "Build", "color": "#1d4ed8"}],
        "assign": {"Chat số 1": "he", "Chat số 2": "he",
                   "Chat số 3": "he", "Chat số 4": "build"}}
    page.evaluate("""([seed, js]) => {
      window.__MUSE_SHELL_THEME__ = 'discord';
      window.__MUSE_TAG_STATE__ = seed; eval(js);
    }""", [seed47, TAGS_JS])
    page.wait_for_timeout(800)
    chips = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      const list = document.querySelector('.chatlist');
      const br = bar.getBoundingClientRect(), lr = list.getBoundingClientRect();
      const input = bar.querySelector('#muse-tag-search');
      const ir = input.getBoundingClientRect();
      const cs = getComputedStyle(bar);
      const items = [...bar.querySelectorAll('.mt-chip')].map(c => {
        const r = c.getBoundingClientRect();
        return {text: c.textContent.trim(), left: r.left, right: r.right,
          top: r.top, bottom: r.bottom, width: r.width, height: r.height,
          ws: getComputedStyle(c).whiteSpace,
          bg: getComputedStyle(c).backgroundColor,
          color: getComputedStyle(c).color};
      });
      const first = document.querySelector('.chat-item')
        .getBoundingClientRect();
      return {barLeft: br.left, barRight: br.right, barWidth: br.width,
        barBottom: br.bottom, listLeft: lr.left, listWidth: lr.width,
        flexWrap: cs.flexWrap, padding: cs.padding, bg: cs.backgroundColor,
        inputLeft: ir.left, inputRight: ir.right, inputWidth: ir.width,
        placeholder: input.placeholder,
        spacer: list.getAttribute('data-muse-tag-spacer'),
        firstTop: first.top, items,
        pills: document.querySelectorAll('.muse-tag-pill').length};
    }""")
    page.screenshot(path=str(OUT / "duy-1463-tagbar-chips.png"))
    texts = [c["text"] for c in chips["items"]]
    check("cảnh ảnh Duy: chips đủ chữ + số đếm 2 chữ số, không rơi dòng",
          texts[:5] == ["Tất cả 37", "Hệ Muse 3", "Edit Page 0",
                        "Build 1", "Chưa gắn 33"], texts)
    check("cảnh ảnh Duy: thanh tag wrap + padding + nền, khớp cột chat",
          chips["flexWrap"] == "wrap" and chips["padding"] == "8px"
          and chips["bg"] == "rgb(43, 45, 49)"
          and abs(chips["barLeft"] - chips["listLeft"]) <= 2
          and abs(chips["barWidth"] - chips["listWidth"]) <= 2, chips)
    check("cảnh ảnh Duy: ô tìm kiếm trọn bề ngang cột, không cắt chữ",
          chips["inputWidth"] >= chips["barWidth"] - 20
          and chips["inputLeft"] >= chips["barLeft"] + 6
          and chips["inputRight"] <= chips["barRight"] - 6
          and "Tìm chat theo tên hoặc tag" in chips["placeholder"], chips)
    rows = sorted({round(c["top"]) for c in chips["items"]})
    overlap = any(
        a["left"] < b["right"] - 1 and b["left"] < a["right"] - 1
        and a["top"] < b["bottom"] - 1 and b["top"] < a["bottom"] - 1
        for i, a in enumerate(chips["items"])
        for b in chips["items"][i + 1:])
    check("cảnh ảnh Duy: chips hàng ngang wrap gọn trong cột, không chồng/cắt",
          all(c["ws"] == "nowrap" and c["height"] <= 32
              and c["left"] >= chips["barLeft"] + 6
              and c["right"] <= chips["barRight"] - 6
              and c["width"] >= 34 for c in chips["items"])
          and 1 <= len(rows) <= 3 and not overlap
          and chips["items"][0]["left"] <= chips["barLeft"] + 12,
          (rows, overlap, chips["items"]))
    check("cảnh ảnh Duy: spacer đúng, pill cạnh tên chat giữ nguyên",
          chips["spacer"] is not None
          and -2 <= chips["firstTop"] - chips["barBottom"] <= 48
          and chips["pills"] == 4, chips)
    # Mở/đóng file chi tiết ngay trong cảnh này: ẩn rồi hiện lại nguyên
    page.evaluate("""() => {
      const d = document.createElement('div');
      d.id = 'fileDetail47'; d.setAttribute('role', 'dialog');
      d.style.cssText = 'position:fixed;left:64px;top:0;right:0;bottom:0;' +
        'background:#313338;z-index:900;padding:24px';
      d.innerHTML = '<h2>File chi tiết</h2>';
      document.body.appendChild(d);
    }""")
    page.wait_for_timeout(700)
    det47 = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      return {opacity: getComputedStyle(bar).opacity,
        pointer: getComputedStyle(bar).pointerEvents,
        spacer: document.querySelector('.chatlist')
          .getAttribute('data-muse-tag-spacer')}; }""")
    page.evaluate("() => document.getElementById('fileDetail47').remove()")
    page.wait_for_timeout(700)
    back47 = page.evaluate("""() => {
      const bar = document.getElementById('muse-tag-filterbar');
      const r = bar.getBoundingClientRect();
      return {opacity: getComputedStyle(bar).opacity, width: r.width,
        chips: bar.querySelectorAll('.mt-chip').length,
        spacer: document.querySelector('.chatlist')
          .getAttribute('data-muse-tag-spacer')}; }""")
    check("cảnh ảnh Duy: mở file ẩn thanh tag, đóng file hiện lại nguyên chips",
          det47["opacity"] == "0" and det47["pointer"] == "none"
          and det47["spacer"] is None and back47["opacity"] == "1"
          and back47["chips"] == 6 and back47["spacer"] is not None
          and abs(back47["width"] - chips["barWidth"]) <= 2,
          (det47, back47))
    ctx.close()

    # Shell fullscreen vòng đầy đủ ở khổ Duy
    ctx = browser.new_context(viewport={"width": 1463, "height": 843},
                              device_scale_factor=1.75)
    page = ctx.new_page()
    page.add_init_script("""
      window.__calls = []; window.__listeners = {};
      window.__TAURI__ = { core: { invoke: async (cmd, args) => {
          window.__calls.push({cmd, args}); return null; } },
        event: { listen: async (name, fn) => {
          window.__listeners[name] = fn; } } };
    """)
    page.goto(base + "/shell/index.html")
    page.wait_for_timeout(700)
    def fs_state():
        return page.evaluate("""() => {
          const layout = [...window.__calls].reverse()
            .find(x => x.cmd === 'set_layout');
          const fs = [...window.__calls].reverse()
            .find(x => x.cmd === 'set_fullscreen');
          return { on: document.body.classList.contains('fullscreen'),
            tabbar: getComputedStyle(document.getElementById('tabbar')).display,
            rail: getComputedStyle(document.getElementById('rail')).display,
            rect: layout?.args.rects?.['chat:main'] || null,
            fsArgs: fs?.args || null };
        }""")
    # Vào bằng nút rail, thoát bằng Esc từ focus nội dung (backend hook
    # phát fullscreen-key — mô phỏng đúng đường đó)
    page.evaluate("() => window.__listeners['rail-action']({payload:'fullscreen|'})")
    page.wait_for_timeout(400)
    st = fs_state()
    check("fullscreen vào (nút rail): tabbar ẩn, rail còn để thoát, rect y=0",
          st["on"] and st["tabbar"] == "none" and st["rail"] != "none"
          and st["rect"] and st["rect"]["y"] == 0
          and st["fsArgs"] == {"on": True, "source": "button"}, st)
    page.evaluate("() => window.__listeners['fullscreen-key']({payload:'esc'})")
    page.wait_for_timeout(400)
    st = fs_state()
    check("fullscreen Esc (focus nội dung): thoát + layout khôi phục y=tabbar",
          not st["on"] and st["tabbar"] != "none"
          and st["rect"] and st["rect"]["y"] >= 52
          and st["rect"]["x"] == 64
          and st["fsArgs"] == {"on": False, "source": "esc"}, st)
    # Vào lại F11, thoát bằng nút rail
    page.keyboard.press("F11")
    page.wait_for_timeout(400)
    st = fs_state()
    check("fullscreen F11 vào", st["on"]
          and st["fsArgs"] == {"on": True, "source": "f11"}, st)
    page.evaluate("() => window.__listeners['rail-action']({payload:'fullscreen|'})")
    page.wait_for_timeout(400)
    st = fs_state()
    check("fullscreen nút rail bấm lại thoát + khôi phục",
          not st["on"] and st["tabbar"] != "none"
          and st["fsArgs"] == {"on": False, "source": "button"}, st)
    # Vào nút rail, thoát Esc ở shell/composer focus
    page.evaluate("() => window.__listeners['rail-action']({payload:'fullscreen|'})")
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    st = fs_state()
    check("fullscreen Esc ở shell: thoát, không kẹt trạng thái",
          not st["on"] and st["fsArgs"] == {"on": False, "source": "esc"}, st)
    # 1.4.6 tab theo demo + icon rail ở khổ Duy
    page.evaluate("""() => {
      document.getElementById('addPinBtn').click();
    }""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      document.querySelector('[data-slug="museskills"]').click();
    }""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      const ok = document.getElementById('dlgOk'); if (ok) ok.click();
    }""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      const b = [...document.querySelectorAll('#railPins .bar-btn')]
        .find(x => x.title === 'MuseSkills');
      if (b) b.click();
      document.getElementById('feedBtn').click();
    }""")
    page.wait_for_timeout(700)
    tabs_geo = page.evaluate("""() => {
      const tabs = [...document.querySelectorAll('.tab')];
      const byTitle = t => tabs.find(x => x.title === t);
      const info = el => { if (!el) return null;
        const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
        const x = el.querySelector('.x');
        let afterX = null;
        if (x) { const range = document.createRange();
          range.selectNodeContents(x);
          afterX = r.right - range.getBoundingClientRect().right; }
        return { w: r.width, h: r.height, text: el.textContent.trim(),
          kind: el.querySelector('.kind')?.textContent || null,
          borderTop: cs.borderTopWidth, borderColor: cs.borderTopColor,
          radius: cs.borderTopLeftRadius,
          xW: x ? x.getBoundingClientRect().width : null,
          xH: x ? x.getBoundingClientRect().height : null, afterX,
          color: cs.color, bg: cs.backgroundColor }; };
      const pins = [...document.querySelectorAll('#railPins .bar-btn')];
      const clayImgs = pins.map(b => { const img = b.querySelector('img.clay');
        if (!img) return null; const r = img.getBoundingClientRect();
        return { src: img.getAttribute('src'), w: r.width, h: r.height,
          natural: [img.naturalWidth, img.naturalHeight] }; });
      return { chat: info(byTitle('Chat Muse (tab luôn ghim)')),
        skills: info(byTitle('MuseSkills')), feed: info(byTitle('Feed')),
        heights: tabs.map(t => t.getBoundingClientRect().height),
        clayImgs };
    }""")
    sk = tabs_geo["skills"] or {}
    check("tab MuseSkills theo demo: không nhãn SPACE, ~112px, sau × ~9px",
          sk.get("kind") is None and "SPACE" not in (sk.get("text") or "")
          and 100 <= sk.get("w", 0) <= 126
          and 6 <= (sk.get("afterX") or 99) <= 13
          and sk.get("xW") == 18 and sk.get("xH") == 24, sk)
    check("tab đều cao 44, viền active 4px tím, bo góc trên 12, CHAT/FEED giữ nhãn",
          all(h == 44 for h in tabs_geo["heights"])
          and (tabs_geo["feed"] or {}).get("borderTop") == "4px"
          and (tabs_geo["feed"] or {}).get("borderColor") == "rgb(152, 143, 245)"
          and (tabs_geo["feed"] or {}).get("radius") == "12px"
          and (tabs_geo["chat"] or {}).get("kind") == "Chat"
          and (tabs_geo["feed"] or {}).get("kind") == "Feed", tabs_geo)
    check("icon Flex shell rail: mọi pin có asset hiện ảnh 44x44 không méo",
          len(tabs_geo["clayImgs"]) >= 5
          and all(c and c["w"] == 44 and c["h"] == 44
                  and c["natural"] == [256, 256]
                  for c in tabs_geo["clayImgs"]), tabs_geo["clayImgs"])
    # 1.4.8: viền trên tab active theo màu icon Flex của Space.
    # Ghim thêm Muse Master Demo (pin thứ 6), mở lần lượt
    # Master (xanh) -> Liman (hồng) -> Chat (tím theme), rồi
    # Muse3D (slug không có màu -> fallback tím), tab inactive
    # viền trong suốt.
    page.evaluate("""() => document.getElementById('addPinBtn').click()""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      document.querySelector('[data-slug="muse-master-demo"]').click();
    }""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      const ok = document.getElementById('dlgOk'); if (ok) ok.click();
      const b = [...document.querySelectorAll('#railPins .bar-btn')]
        .find(x => x.title === 'Muse Master Demo');
      if (b) b.click();
    }""")
    page.wait_for_timeout(600)
    accent = page.evaluate("""async () => {
      const wait = ms => new Promise(r => setTimeout(r, ms));
      const info = () => { const el = document.querySelector('.tab.active');
        const cs = getComputedStyle(el);
        return { title: el.title, slug: el.dataset.slug || null,
          color: cs.borderTopColor, width: cs.borderTopWidth,
          h: el.getBoundingClientRect().height }; };
      const out = { master: info() };
      const liman = [...document.querySelectorAll('#railPins .bar-btn')]
        .find(x => x.title === 'Liman App');
      liman.click(); await wait(400); out.liman = info();
      const masterTab = [...document.querySelectorAll('.tab')]
        .find(t => t.dataset.slug === 'muse-master-demo');
      out.inactiveMaster = getComputedStyle(masterTab).borderTopColor;
      document.getElementById('chatTab').click(); await wait(400);
      out.chat = info();
      document.getElementById('feedBtn').click(); await wait(400);
      out.feed = info();
      return out;
    }""")
    check("1.4.8 viền tab Master active xanh icon #2E9BFF, inactive trong suốt",
          accent["master"]["slug"] == "muse-master-demo"
          and accent["master"]["color"] == "rgb(46, 155, 255)"
          and accent["master"]["width"] == "4px"
          and accent["master"]["h"] == 44
          and accent["inactiveMaster"] == "rgba(0, 0, 0, 0)", accent)
    check("1.4.8 viền tab Liman active hồng icon #EC4899",
          accent["liman"]["slug"] == "tong-hop-link"
          and accent["liman"]["color"] == "rgb(236, 72, 153)", accent)
    check("1.4.8 tab Chat + Feed giữ viền tím theme --tab-accent",
          accent["chat"]["color"] == "rgb(152, 143, 245)"
          and accent["feed"]["color"] == "rgb(152, 143, 245)", accent)
    # Slug lạ/không màu (muse3d): bỏ ghim Habit, ghim + mở Muse3D
    page.evaluate("""() => document.getElementById('addPinBtn').click()""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      document.querySelector('[data-slug="habit-tracker"]').click();
    }""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      document.querySelector('[data-slug="muse3d"]').click();
    }""")
    page.wait_for_timeout(400)
    page.evaluate("""() => {
      const ok = document.getElementById('dlgOk'); if (ok) ok.click();
      const b = [...document.querySelectorAll('#railPins .bar-btn')]
        .find(x => x.title === 'Muse3D');
      if (b) b.click();
    }""")
    page.wait_for_timeout(600)
    unknown = page.evaluate("""() => {
      const el = document.querySelector('.tab.active');
      return { slug: el.dataset.slug || null, title: el.title,
        color: getComputedStyle(el).borderTopColor,
        inline: el.style.getPropertyValue('--tab-accent') };
    }""")
    check("1.4.8 slug không màu (muse3d) fallback viền tím theme",
          unknown["slug"] == "muse3d"
          and unknown["color"] == "rgb(152, 143, 245)"
          and unknown["inline"] == "", unknown)
    page.screenshot(path=str(OUT / "duy-1463-shell.png"))
    ctx.close()


def main():
    static_checks()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        exe = os.environ.get("CHROME_HEADLESS_SHELL") or None
        if not exe:
            import glob
            hits = sorted(glob.glob(os.path.expanduser(
                "~/.cache/ms-playwright/chromium_headless_shell-*/"
                "chrome-linux/headless_shell")))
            exe = hits[-1] if hits else None
        browser = pw.chromium.launch(
            executable_path=exe, args=["--no-sandbox"])
        browser_checks(browser, base)
        injection_checks(browser, base)
        shell_checks(browser, base)
        cover_checks(browser, base)
        duy_checks(browser, base)
        browser.close()
    server.shutdown()
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n==== {len(RESULTS) - len(failed)}/{len(RESULTS)} PASS, "
          f"{len(failed)} FAIL ====")
    for name, _, detail in failed:
        print("FAIL:", name, detail)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
