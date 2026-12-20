//! Logic thuần của tự cập nhật ngầm: so version, nhận diện bản
//! cài/portable, quyết định tải/cài/xóa pending. Không phụ thuộc
//! Tauri để harness biên dịch + chạy unit test thẳng bằng rustc.

use std::path::Path;

#[derive(Debug, PartialEq)]
pub enum Action {
    Nothing,
    Download,
    InstallPending,
    WaitForRelaunch,
    ClearPending,
    PortableLogOnly,
}

/// "1.4.9-fork" / "v1.4.9" -> (1,4,9). Phần hậu tố -fork bỏ qua.
pub fn parse_version(s: &str) -> Option<(u64, u64, u64)> {
    let core = s.trim().trim_start_matches('v').split('-').next()?;
    let mut it = core.split('.');
    let a = it.next()?.parse().ok()?;
    let b = it.next()?.parse().ok()?;
    let c = it.next()?.parse().ok()?;
    Some((a, b, c))
}

pub fn version_newer(candidate: &str, current: &str) -> bool {
    match (parse_version(candidate), parse_version(current)) {
        (Some(c), Some(cur)) => c > cur,
        _ => false,
    }
}

/// Bản cài NSIS (currentUser) nằm trong %LOCALAPPDATA%\Muse
/// Switcher Fork và có uninstall.exe cạnh exe. Portable nằm chỗ
/// khác, không có uninstall.exe.
pub fn is_installed_build(exe: &Path, local_app_data: Option<&Path>, has_uninstaller: bool) -> bool {
    if has_uninstaller {
        return true;
    }
    // So chuỗi đã chuẩn hóa dấu gạch để test được cả trên Linux.
    let norm = |p: &Path| p.to_string_lossy().replace(char::from(92u8), "/").to_lowercase();
    match local_app_data {
        Some(base) => norm(exe).starts_with(&format!("{}/muse switcher fork/", norm(base))),
        None => false,
    }
}

/// Quyết định thuần túy (test được không cần mạng/Windows).
/// `manifest_version`: None = manifest không có bản mới hơn
/// (đã mới nhất hoặc đã rollback). `pending_version`: bản đã tải
/// chờ cài, nếu có.
pub fn decide(
    current: &str,
    manifest_version: Option<&str>,
    paused: bool,
    pending_version: Option<&str>,
    portable: bool,
    allow_install_now: bool,
) -> Action {
    let newer = manifest_version.filter(|v| version_newer(v, current));
    if paused {
        return if pending_version.is_some() {
            Action::ClearPending
        } else {
            Action::Nothing
        };
    }
    match newer {
        None => {
            if pending_version.is_some() {
                Action::ClearPending
            } else {
                Action::Nothing
            }
        }
        Some(v) => {
            if portable {
                return Action::PortableLogOnly;
            }
            if pending_version == Some(v) {
                if allow_install_now {
                    Action::InstallPending
                } else {
                    Action::WaitForRelaunch
                }
            } else {
                Action::Download
            }
        }
    }
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_compare() {
        assert!(version_newer("1.4.10-fork", "1.4.9-fork"));
        assert!(version_newer("v1.5.0", "1.4.9-fork"));
        assert!(!version_newer("1.4.9-fork", "1.4.9-fork"));
        assert!(!version_newer("1.4.8-fork", "1.4.9-fork"));
        assert!(!version_newer("garbage", "1.4.9-fork"));
    }

    #[test]
    fn paused_manifest_blocks_and_clears() {
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.10-fork"), true, Some("1.4.10-fork"), false, true),
            Action::ClearPending
        );
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.10-fork"), true, None, false, true),
            Action::Nothing
        );
    }

    #[test]
    fn rollback_clears_pending_never_downgrades() {
        assert_eq!(
            decide("1.4.10-fork", None, false, Some("1.4.9-fork"), false, true),
            Action::ClearPending
        );
        assert_eq!(
            decide("1.4.10-fork", Some("1.4.9-fork"), false, None, false, true),
            Action::Nothing
        );
    }

    #[test]
    fn download_then_install_on_relaunch_only() {
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.10-fork"), false, None, false, true),
            Action::Download
        );
        // Đang dùng (check định kỳ): đã tải xong cũng không cài.
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.10-fork"), false, Some("1.4.10-fork"), false, false),
            Action::WaitForRelaunch
        );
        // Mở app lại: cài pending.
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.10-fork"), false, Some("1.4.10-fork"), false, true),
            Action::InstallPending
        );
        // Pending cũ, manifest mới hơn: tải bản mới.
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.11-fork"), false, Some("1.4.10-fork"), false, true),
            Action::Download
        );
    }

    #[test]
    fn portable_never_installs() {
        assert_eq!(
            decide("1.4.9-fork", Some("1.4.10-fork"), false, None, true, true),
            Action::PortableLogOnly
        );
        let local = Path::new("C:\\Users\\duy\\AppData\\Local");
        assert!(is_installed_build(
            Path::new("C:\\Users\\duy\\AppData\\Local\\Muse Switcher Fork\\MuseSwitcherFork.exe"),
            Some(local),
            false
        ));
        assert!(is_installed_build(
            Path::new("D:\\Apps\\MuseSwitcherFork.exe"),
            Some(local),
            true
        ));
        assert!(!is_installed_build(
            Path::new("C:\\Users\\duy\\Downloads\\MuseSwitcherFork-1.4.9-fork-portable.exe"),
            Some(local),
            false
        ));
    }
}
