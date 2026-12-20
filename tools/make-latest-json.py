#!/usr/bin/env python3
"""Tạo latest.json cho updater từ bộ cài NSIS + file .sig cạnh nó.

Dùng: tools/make-latest-json.py <version> <setup.exe> <notes> [paused]
Ví dụ: tools/make-latest-json.py 1.4.10-fork dist/MuseSwitcherFork-1.4.10-fork-x64-setup.exe "Bản thử tự cập nhật"
In JSON ra stdout; URL trỏ tới GitHub Release tag v<version> của
repo duonghuman-vn/Muse_sw. Đặt paused=true để dừng phát hành
(kill-switch) mà không cần xóa release.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

version, setup, notes = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
paused = len(sys.argv) > 4 and sys.argv[4] == "paused"
sig = Path(str(setup) + ".sig").read_text().strip()
manifest = {
    "version": version,
    "notes": notes,
    "pub_date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "paused": paused,
    "platforms": {
        "windows-x86_64": {
            "signature": sig,
            "url": (
                "https://github.com/duonghuman-vn/Muse_sw/releases/"
                f"download/v{version}/{setup.name}"
            ),
        }
    },
}
print(json.dumps(manifest, ensure_ascii=False, indent=2))
