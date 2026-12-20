//! Tự cập nhật ngầm (Duy chốt 2026-12-20: "tự động cập nhật ngầm luôn").
//!
//! Luồng: kiểm tra manifest lặng lẽ sau khi mở app + mỗi 6 giờ ->
//! có bản mới thì tải bộ cài NSIS về nền, plugin chính thức
//! tauri-plugin-updater kiểm chứng chữ ký minisign bằng khóa công
//! khai nhúng trong tauri.conf.json ngay lúc tải -> lưu "pending"
//! -> lần mở app kế tiếp mới cài (không đóng app giữa lúc đang
//! dùng), cài passive, app tự mở lại bản mới + toast. Trước khi
//! cài pending luôn hỏi lại manifest: manifest bị pause/rollback
//! thì xóa pending, không cài. Mất mạng = im lặng, chỉ ghi log.
//! Bản portable không tự cài, chỉ ghi log. Không bao giờ cài file
//! chưa qua kiểm chứng chữ ký (updater gốc không kiểm chứng của
//! muse-switcher đã bị cắt từ đầu, không dùng lại).

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use tauri::AppHandle;
use tauri_plugin_updater::UpdaterExt;

use crate::updater_logic::{decide, is_installed_build, Action};
use crate::{app_data_base, log_line};

/// Manifest tĩnh trên GitHub Releases của repo Muse_sw (public).
pub const UPDATE_ENDPOINT: &str =
    "https://github.com/duonghuman-vn/Muse_sw/releases/latest/download/latest.json";
const CHECK_INTERVAL_SECS: u64 = 6 * 60 * 60;
const STARTUP_DELAY_SECS: u64 = 30;
const PENDING_INSTALL_DELAY_SECS: u64 = 2;

#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
struct PendingMeta {
    version: String,
    signature: String,
    #[serde(default)]
    notes: String,
}

/// Kill-switch trong manifest: `"paused": true` = dừng phát hành.
fn manifest_paused(raw: &serde_json::Value) -> bool {
    raw.get("paused").and_then(|v| v.as_bool()).unwrap_or(false)
}

fn updates_dir(app: &AppHandle) -> PathBuf {
    app_data_base(app).join("updates")
}
fn pending_exe(app: &AppHandle) -> PathBuf {
    updates_dir(app).join("pending-setup.exe")
}
fn pending_meta_path(app: &AppHandle) -> PathBuf {
    updates_dir(app).join("pending.json")
}
fn toast_marker_path(app: &AppHandle) -> PathBuf {
    updates_dir(app).join("toast.json")
}

fn read_pending(app: &AppHandle) -> Option<PendingMeta> {
    let txt = std::fs::read_to_string(pending_meta_path(app)).ok()?;
    let meta: PendingMeta = serde_json::from_str(&txt).ok()?;
    if pending_exe(app).exists() {
        Some(meta)
    } else {
        None
    }
}

fn clear_pending(app: &AppHandle, why: &str) {
    let _ = std::fs::remove_file(pending_exe(app));
    let _ = std::fs::remove_file(pending_meta_path(app));
    log_line(&format!("update: cleared pending ({why})"));
}

fn portable_build() -> bool {
    let exe = match std::env::current_exe() {
        Ok(e) => e,
        Err(_) => return true,
    };
    let has_uninstaller = exe
        .parent()
        .map(|d| d.join("uninstall.exe").exists())
        .unwrap_or(false);
    let local = std::env::var("LOCALAPPDATA").ok().map(PathBuf::from);
    !is_installed_build(&exe, local.as_deref(), has_uninstaller)
}

/// Sao lưu exe hiện tại trước khi cài đè để rollback tay được.
fn backup_current_exe(app: &AppHandle) {
    if let Ok(exe) = std::env::current_exe() {
        let dir = updates_dir(app).join("backup");
        let _ = std::fs::create_dir_all(&dir);
        let dest = dir.join(format!(
            "MuseSwitcherFork-{}-backup.exe",
            env!("CARGO_PKG_VERSION")
        ));
        if !dest.exists() {
            match std::fs::copy(&exe, &dest) {
                Ok(_) => log_line(&format!("update: backed up current exe to {}", dest.display())),
                Err(e) => log_line(&format!("update: backup current exe failed: {e}")),
            }
        }
    }
}

async fn check_once(app: &AppHandle, allow_install_now: bool) {
    let current = env!("CARGO_PKG_VERSION");
    let portable = portable_build();
    let pending = read_pending(app);
    let updater = match app
        .updater_builder()
        .timeout(std::time::Duration::from_secs(20))
        .build()
    {
        Ok(u) => u,
        Err(e) => {
            log_line(&format!("update: updater build failed (silent): {e}"));
            return;
        }
    };
    let found = match updater.check().await {
        Ok(f) => f,
        Err(e) => {
            // Mất mạng / repo chưa public / manifest lỗi: im lặng.
            log_line(&format!("update: check failed (silent): {e}"));
            return;
        }
    };
    let (manifest_version, paused) = match &found {
        Some(u) => (Some(u.version.clone()), manifest_paused(&u.raw_json)),
        None => (None, false),
    };
    let action = decide(
        current,
        manifest_version.as_deref(),
        paused,
        pending.as_ref().map(|p| p.version.as_str()),
        portable,
        allow_install_now,
    );
    log_line(&format!(
        "update: check current={current} manifest={manifest_version:?} paused={paused} portable={portable} action={action:?}"
    ));
    match action {
        Action::Nothing | Action::WaitForRelaunch => {}
        Action::ClearPending => clear_pending(
            app,
            if paused { "manifest paused" } else { "manifest rolled back / no newer" },
        ),
        Action::PortableLogOnly => {
            log_line(&format!(
                "update: portable build, new version {} available, not self-installing",
                manifest_version.as_deref().unwrap_or("?")
            ));
        }
        Action::Download => {
            let update = found.expect("download implies update");
            match update.download(|_, _| {}, || {}).await {
                Ok(bytes) => {
                    // download() đã kiểm chứng chữ ký; lỗi chữ ký
                    // rơi vào nhánh Err, không bao giờ tới đây.
                    let dir = updates_dir(app);
                    let _ = std::fs::create_dir_all(&dir);
                    let tmp = dir.join("pending-setup.exe.tmp");
                    let meta = PendingMeta {
                        version: update.version.clone(),
                        signature: update.signature.clone(),
                        notes: update.body.clone().unwrap_or_default(),
                    };
                    let saved = std::fs::write(&tmp, &bytes)
                        .and_then(|_| std::fs::rename(&tmp, pending_exe(app)))
                        .and_then(|_| {
                            std::fs::write(
                                pending_meta_path(app),
                                serde_json::to_string(&meta).unwrap_or_default(),
                            )
                        });
                    match saved {
                        Ok(_) => log_line(&format!(
                            "update: downloaded+verified {} ({} bytes), installs on next launch",
                            meta.version,
                            bytes.len()
                        )),
                        Err(e) => log_line(&format!("update: save pending failed: {e}")),
                    }
                }
                Err(e) => {
                    log_line(&format!(
                        "update: download/verify failed, keeping {current}: {e}"
                    ));
                }
            }
        }
        Action::InstallPending => {
            let update = found.expect("install implies update");
            let meta = pending.expect("install implies pending");
            if meta.signature != update.signature {
                clear_pending(app, "pending signature != manifest signature");
                return;
            }
            let bytes = match std::fs::read(pending_exe(app)) {
                Ok(b) => b,
                Err(e) => {
                    log_line(&format!("update: read pending failed: {e}"));
                    clear_pending(app, "pending unreadable");
                    return;
                }
            };
            backup_current_exe(app);
            let _ = std::fs::create_dir_all(updates_dir(app));
            let _ = std::fs::write(
                toast_marker_path(app),
                serde_json::json!({ "version": meta.version }).to_string(),
            );
            log_line(&format!(
                "update: installing {} silently (passive), app will relaunch",
                meta.version
            ));
            // install() kiểm chứng lại chữ ký trên bytes trước khi
            // chạy bộ cài; trên Windows thành công = app tự thoát,
            // NSIS cài đè + mở lại bản mới.
            if let Err(e) = update.install(&bytes) {
                log_line(&format!(
                    "update: install failed, keeping {current}: {e}"
                ));
                let _ = std::fs::remove_file(toast_marker_path(app));
                clear_pending(app, "install failed");
            }
        }
    }
}

/// Vòng kiểm tra nền: lần đầu sau khi mở app (có pending thì sớm
/// để cài ngay đầu phiên, chưa có thì chờ 30s), sau đó mỗi 6 giờ
/// chỉ tải, không cài giữa lúc đang dùng.
pub fn start_update_loop(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        let has_pending = read_pending(&app).is_some();
        let delay = if has_pending {
            PENDING_INSTALL_DELAY_SECS
        } else {
            STARTUP_DELAY_SECS
        };
        tokio_sleep(delay).await;
        check_once(&app, true).await;
        loop {
            tokio_sleep(CHECK_INTERVAL_SECS).await;
            check_once(&app, false).await;
        }
    });
}

async fn tokio_sleep(secs: u64) {
    // Tránh thêm dependency tokio trực tiếp: dùng std thread ngủ
    // trong spawn_blocking của async runtime có sẵn của Tauri.
    let _ = tauri::async_runtime::spawn_blocking(move || {
        std::thread::sleep(std::time::Duration::from_secs(secs));
    })
    .await;
}

/// Frontend gọi lúc mở shell: trả version vừa cập nhật xong để
/// hiện toast một lần. Marker version khác bản đang chạy = cài
/// thất bại/bản cũ mở lại, chỉ ghi log rồi xóa.
#[tauri::command]
pub fn take_update_toast(app: AppHandle) -> Option<String> {
    let path = toast_marker_path(&app);
    let txt = std::fs::read_to_string(&path).ok()?;
    let _ = std::fs::remove_file(&path);
    let v: serde_json::Value = serde_json::from_str(&txt).ok()?;
    let version = v.get("version")?.as_str()?.to_string();
    if version == env!("CARGO_PKG_VERSION") {
        // Cài xong: dọn pending đã dùng.
        clear_pending(&app, "installed");
        Some(version)
    } else {
        log_line(&format!(
            "update: toast marker {version} != running {}, install did not land",
            env!("CARGO_PKG_VERSION")
        ));
        None
    }
}

