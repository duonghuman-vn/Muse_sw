#!/bin/sh
# Chạy bộ tự kiểm tra Muse Switcher (fork) trên Linux VM.
# Tự tìm python có playwright (venv pocket-city của Quill hoặc python hệ thống).
set -e
cd "$(dirname "$0")/.."
for py in "$HOME/workspace/tools/pocket-city-venv/bin/python" python3; do
  if "$py" -c "import playwright" 2>/dev/null; then
    exec "$py" tests/selfcheck.py "$@"
  fi
done
echo "Không tìm thấy python có playwright." >&2
echo "Cài: pip install playwright (dùng chromium headless shell sẵn trong ~/.cache/ms-playwright)" >&2
exit 2
