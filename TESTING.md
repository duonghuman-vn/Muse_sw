# Tự kiểm tra Muse Switcher Fork

Chạy trước mỗi bản gửi bro:

```sh
tests/selfcheck.sh
```

Harness dựng mock DOM Muse gốc (rail, cột chat list, panel phải
Quill/Connected/scheduled, composer; thêm trang Space) chạy lớp
chèn thật `src/chat-tags.js` + shell thật trong headless Chromium ở
khổ 1100 (175%), đo hình học: rail gốc ẩn + nội dung dịch lấp chỗ
không cột trống, pill tag/tương phản, lọc/tìm tag, gắn/đổi/xoá tag,
panel phải giữ nguyên, chuyển account giữ tag riêng, tab
Space/LRU/CSP/DPI. Từ 1.4.4-fork: rail shell 64px đủ Space ghim +
Feed + account cuối rail, thanh ngang chỉ chứa tab, rect webview
x=64, Feed mở tab /feed không trùng, tab Chat luôn ghim đầu, vòng
Chat↔Space 3 lần, tương phản rail/tab.

Tiêu chí: pass 100% mới build/gửi. Harness mock không thay được
WebView2/đăng nhập/DOM danh sách chat thật trên máy bro — phần đó bro
test: rail gốc còn hiện/cột trống đen không, rail mới đủ Space
ghim + Feed bấm mở đúng tab không, thanh ngang chỉ tab, chuyển
Chat↔Space↔Feed nhiều vòng, pill tag đúng tên, chuyển account tag
tách riêng. Lệch thì gửi ảnh + `MuseSwitcherFork.log` cạnh exe
(có dòng `rail-diag` + `feed action`).

1.4.4-fork: che rail gốc bằng rail shell overlay (child webview
riêng lớp trên cùng SetWindowPos) + dịch webview nội dung trái
offset mặc định 72px (diag railWidth tinh chỉnh, cover-offset.txt
cạnh exe ghi đè); chat-tags chỉ đo rail, không ẩn/dịch DOM; trang
đăng nhập không dịch; split pane phải không dịch; fullscreen đẩy
rail gốc ra ngoài mép trái. Log cover-diag (offset/rect/rail-front).

1.4.5-fork: thanh tag khớp đúng cột chat (trung vị + kẹp rect
container, spacer trừ header gốc + padding computed), test đúng
khổ máy Duy 1463x843 logical @1.75 (2560x1476 vật lý) + resize;
fullscreen Esc/F11 bắt bằng hook phím Windows toàn cục (chỉ khi app
foreground) nên thoát được cả khi focus ở tab nội dung/composer/
iframe Space, rail giữ hiện để bấm nút thoát, log
`fullscreen enter/exit source=esc|button|f11`. Harness 107/107.
Phím thật/WebView2/exe vẫn cần test trên Windows của bro.
