# Muse Switcher Fork

Fork của **[lucaisgrowing/muse-switcher](https://github.com/lucaisgrowing/muse-switcher)**
(giấy phép MIT, bản gốc tại commit `79a20d7`; xem `LICENSE` giữ nguyên văn),
kết hợp shell của bro Duy: **rail dọc mới của shell** ở mép trái
(Space ghim + nút Feed, Home/theme/account ở cuối rail) thay rail
dọc gốc của Muse (bị ẩn trong tab), **thanh ngang chỉ chứa tab**,
và lớp chèn vào Muse gốc — **theme Discord tối + tag màu cạnh tên
chat** (bản 1.4.5-fork, bro chốt 2026-12-18 kèm ảnh rail gốc; nền
1.4.0: chat là tab ngang luôn ghim đầu thanh tab, không nút ×,
ngang hàng tab Space/Feed đóng được; mỗi tab webview riêng sống
song song nên chuyển qua lại nhiều vòng giữ draft/trạng thái).
Feed mở thành tab ngang riêng route `/feed`, bấm lại nhảy tab cũ.

Ý tưởng duy nhất giữ lại từ backend Windows của bản gốc: **mỗi tài khoản một
container WebView2 riêng** — `data_directory = <app-data>/profiles/<account_id>`,
profile mặc định bên trong thư mục đó (không dùng named profile cho tab Muse,
để tab + popup đăng nhập của cùng tài khoản chung một phiên, còn tài khoản
khác không nhìn thấy phiên này). Shell local giữ thư mục + named profile riêng
(`shell-profile/`) nên cấu hình shell (nhóm, ghim, theme, danh sách tài khoản)
không trộn với phiên Muse nào. Đăng nhập chỉ trên trang chính thức của Muse
trong tab; app không có form mật khẩu riêng.

## Đã cắt triệt để khỏi fork

Không mang sang bất kỳ module nào sau đây của bản gốc (chúng không tồn tại
trong cây thư mục này, kể cả dưới dạng file rỗng):

- Proxy / anti-detect theo tài khoản (`proxy_relay.rs`, `proxy_url`, timezone override)
- Group chat tự gửi tin giữa các tài khoản (`group_engine.rs`)
- Auto-approve thao tác của agent
- Import/export/inject cookie (`crypto_backup.rs` phần cookie, `.musebackup`, WebDAV sync)
- Mobile relay / PWA companion (`relay.rs`, `relay-worker/`)
- Sniff fetch/WebSocket + gọi private API lấy quota (`muse_scripts.rs` phần
  network hook, `usage.rs`)
- Updater tự tải/chạy installer (`updater.rs`)
- Muse Code provider switcher + local proxy (`muse_code.rs`, `muse_code_proxy.rs`)
- Toàn bộ bản macOS (Swift), tray icon, dispatch bridge `muse_dispatch`
  (`manager.rs`, `models.rs` không mang sang; logic tab/layout lấy từ
  Muse Desktop Shell của Duy)

Hệ quả: dependencies Rust chỉ còn `tauri` (ghim `=2.13.0`, feature
`unstable` cho multi-webview), `tauri-plugin-opener`,
`tauri-plugin-window-state`, `serde` — như app shell gốc. Không còn
tokio/reqwest/crypto/websocket client nào trong `Cargo.toml`.

Script backend chèn vào tab Muse là của shell Duy:
`src/chat-tags.js` (ẩn chỉ rail dọc gốc từ document_start + dịch
nội dung lấp chỗ rail, theme Discord, pill tag màu cạnh tên chat
trong danh sách gốc, thanh lọc + tìm theo tên/tag, chuột phải/⋯
gắn/đổi/bỏ tag, tạo tag chọn màu trong bảng 20 màu, quản lý tag;
danh sách chat/panel phải giữ nguyên, không đọc nội dung tin nhắn —
chỉ tên chat ở cột trái; chẩn đoán `rail-diag` trong log) và `src/suspend-raf.js` (đóng băng requestAnimationFrame ở tab
ẩn). Dữ liệu tag lưu local theo account trong config shell
(`localStorage` của shell profile), không gửi đi đâu; thay đổi trong trang
được Rust poll 2 giây/lần và báo shell lưu qua event `chat-tags-changed`.
Mặc định 6 tag dự án đa sắc gắn sẵn 26 chat theo tên (Account 1; account
khác cùng seed tag, chưa gắn). Không đọc cookie, không hook mạng, không
gọi API private.

## Multi-account + tab

- Một tài khoản active tại một thời điểm. Mọi webview Muse (tab chat/Space,
  popup đăng nhập, cửa sổ dự phòng) tạo ra đều dùng
  `profiles/<account_id>` của tài khoản active.
- `set_active_account(account_id)` đóng **mọi** webview Muse hiện tại (tab,
  popup, fallback — không đụng shell), đổi thư mục dữ liệu sang tài khoản
  mới; frontend mở lại tab chat sau khi lệnh xong. Gọi với chính id đang
  active vẫn đóng hết tab (frontend luôn phải mở lại chat). `account_id`
  chỉ nhận `[A-Za-z0-9_-]{1,64}` — id lạ bị từ chối, không tự sửa, để không
  bao giờ trỏ nhầm sang phiên của tài khoản khác. Chưa gọi lệnh này thì
  dùng tài khoản `default` (`profiles/default`); frontend nên gọi với tài
  khoản đã lưu trước khi mở tab chat đầu tiên.
- Warm pool: tối đa **6 tab Space sống** (LRU). Frontend giữ trần này kèm
  toast như app 2.1.0; backend là lưới an toàn — mở Space thứ 7 mà frontend
  chưa đóng tab cũ thì backend tự đóng tab Space lâu không dùng nhất và
  phát event `tab-evicted` (payload: tab id) để frontend đồng bộ thanh tab.
  Tab chat không bao giờ bị tính/đóng bởi trần này. Tab ẩn vẫn sống (chữ
  đang gõ không mất) nhưng bị đóng băng RAF.
- File tải từ tab về thư mục Downloads, tên trùng tự thêm hậu tố số, toast
  qua event `download-finished`.

## IPC contract (frontend ↔ backend)

Chỉ webview shell local gọi được (capabilities `default`, webview `shell`);
tab Muse remote không có IPC. Giữ nguyên mọi command của Muse Desktop
Shell 2.1.0, thêm đúng một command mới:

| Command | Tham số | Ghi chú |
| :--- | :--- | :--- |
| `open_tab` | `id, url` | Mở/hiện tab (`chat:main`, `space:<slug>`) |
| `set_layout` | `rects, active, split` | Vị trí tab; `active`/`split` nuôi thứ tự LRU |
| `close_tab` | `id` | |
| `tab_navigate` | `id, url` | |
| `tab_reload` | `id` | |
| `set_chat_tags` | `stateJson, theme` | Đẩy tag của account active + theme xuống tab; thay đổi trong trang về qua event `chat-tags-changed` |
| `set_fullscreen` | `on` | |
| `log_msg` | `msg` | Ghi `MuseSwitcherFork.log` cạnh exe |
| **`set_active_account`** | **`account_id: String`** | **Mới: đóng mọi webview Muse, đổi `profiles/<account_id>`; frontend mở lại tab chat** |

Event backend → frontend: `tab-page-load`, `shell-resized`,
`chat-tags-changed`, `download-finished`, `tab-evicted` (xem warm pool).

CSP của shell giữ chặt như app 2.1.0 (`default-src 'self'`, không frame,
không form, connect chỉ IPC). Version `1.4.5-fork`, product name
"Muse Switcher Fork", identifier `com.duy.muse.switcher-fork`.

## Build

Cần Rust + target `x86_64-pc-windows-msvc` + `cargo-xwin` (cross từ Linux)
hoặc build thẳng trên Windows:

```sh
npm install
npm run build:windows-cross   # Linux -> exe + NSIS
npm run build:windows         # trên Windows
```

Exe chưa ký số Authenticode; cần WebView2 Runtime (bản NSIS tự tải
bootstrapper nếu thiếu, portable thì không).

## Tự cập nhật ngầm (từ 1.4.9-fork)

Bản cài NSIS tự kiểm tra manifest
`https://github.com/duonghuman-vn/Muse_sw/releases/latest/download/latest.json`
sau khi mở app + mỗi 6 giờ, tải bộ cài mới về nền, kiểm chứng chữ ký
minisign bằng khóa công khai nhúng trong `tauri.conf.json` (plugin
chính thức tauri-plugin-updater), rồi cài lặng (quiet) ở lần mở app
kế tiếp và hiện toast "Đã cập nhật lên x.y.z". Manifest đặt
`"paused": true` hoặc rollback version là dừng/không cài. Mất mạng =
im lặng, ghi log. Bản portable không tự cài. Khóa ký riêng nằm ngoài
repo (`.signing/`, đã gitignore) — mất khóa là không phát hành update
ký số được nữa.

Phát hành bản mới: bump version, build với
`TAURI_SIGNING_PRIVATE_KEY` + `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`,
tạo GitHub Release `v<version>` đính kèm bộ cài NSIS + `latest.json`
(signature = nội dung file `.sig` cạnh bộ cài).
