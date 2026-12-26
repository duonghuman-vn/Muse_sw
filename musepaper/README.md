# MusePaper — kênh cập nhật app Boox

`latest.json` là manifest app MusePaper (Boox Leaf 3) tự kiểm tra khi mở app.
File `*.apk.b64` là APK mã hoá base64 (repo chỉ nhận text qua công cụ push);
app tải về, giải mã, verify sha256 trong manifest + package + versionCode
trước khi mở trình cài đặt hệ thống.

Đặt `"paused": true` trong latest.json để dừng phát hành ngay.
Không đưa dữ liệu cá nhân, keystore hay mật khẩu vào thư mục này.
