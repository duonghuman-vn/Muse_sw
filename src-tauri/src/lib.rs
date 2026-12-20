//! Muse Switcher Fork — backend 1.4.3-fork.
//!
//! 1.4.3 (Duy chốt phương án che): rail gốc KHÔNG ẩn bằng DOM nữa
//! (thất bại 1.4.1/1.4.2 trên máy thật). Tab nội dung dịch trái
//! đúng bề ngang rail gốc (offset mặc định 72px, diag đo được thì
//! tinh chỉnh, cover-offset.txt cạnh exe / env ghi đè), rail shell
//! là child webview riêng "rail" 64px ở mép trái, đưa lên lớp trên
//! cùng bằng Win32 SetWindowPos sau mỗi lần mở/hiện tab — rail gốc
//! nằm dưới rail shell, nội dung thật bắt đầu ngay sau rail shell,
//! mép phải giữ nguyên. Trang đăng nhập không dịch/che.
//!
//! Nền 1.4.0 (shell 1.2.0 + tab Chat luôn ghim đầu thanh tab, mỗi
//! tab webview riêng sống song song). Duy chốt thêm 2026-12-18 kèm
//! ảnh rail gốc: ẩn rail dọc gốc của Muse trong tab (lớp
//! chat-tags.js, document_start + dấu dính + dịch nội dung lấp
//! chỗ), thay bằng rail dọc mới của shell ở mép trái chứa Space
//! ghim (chuyển từ thanh ngang) + nút Feed (tab ngang riêng
//! /feed), theme/account cuối rail (Home bỏ 1.4.2 theo Duy);
//! thanh ngang CHỈ chứa
//! tab. Danh sách chat/panel phải/tag/theme giữ nguyên.
//!
//! Account: mỗi account một container WebView2 riêng
//! `profiles/<account_id>` (account-1/account-2 đúng thư mục cũ,
//! phiên đăng nhập giữ nguyên), profile mặc định bên trong thư mục
//! đó cho mọi tab/popup của account — không named profile cho tab
//! Muse. Shell local giữ `shell-profile/` + named profile riêng
//! nên config shell (tag theo account, ghim, theme) không trộn
//! phiên Muse. Đăng nhập chỉ trang Muse/Meta chính thức; không
//! form mật khẩu riêng, không đọc cookie/nội dung tin nhắn, không
//! private API; tab remote không có IPC, chỉ shell gọi command.

use std::collections::HashMap;
use std::io::Write;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Mutex;
use std::time::Instant;

use serde::Deserialize;
use tauri::{
    webview::{DownloadEvent, NewWindowResponse, WebviewBuilder},
    window::WindowBuilder,
    AppHandle, Emitter, LogicalPosition, LogicalSize, Manager, PhysicalPosition, PhysicalSize,
    Position, Size, Url, WebviewUrl, WebviewWindowBuilder,
};
use tauri_plugin_opener::OpenerExt;

mod updater;
mod updater_logic;

const START_URL: &str = "https://muse.ai/";
/// Trần tab Space sống (LRU) — lưới an toàn backend, frontend giữ
/// trần kèm toast. Tab chat không bao giờ bị tính/đóng bởi trần này.
const MAX_LIVE_SPACE_TABS: usize = 6;
/// Named profile riêng của shell (đúng id 1.2.0 đã dùng, giữ
/// localStorage tag/ghim/theme cũ).
const SHELL_PROFILE_ID: [u8; 16] = *b"muse-shell-duy01";
const CHAT_TAGS_JS: &str = include_str!("../../src/chat-tags.js");
/// Bề ngang rail shell (px CSS) và offset che rail gốc mặc định.
/// Ảnh Space Liman của Duy: rail gốc ~67-72px CSS; lấy 72 để che
/// hết, diag railWidth đo được sẽ tinh chỉnh xuống đúng số đo.
const RAIL_WIDTH: f64 = 64.0;
const COVER_OFFSET_DEFAULT: f64 = 72.0;

fn cover_offset_config() -> Option<f64> {
    if let Ok(v) = std::env::var("MUSE_COVER_OFFSET") {
        if let Ok(n) = v.trim().parse::<f64>() {
            if (0.0..=140.0).contains(&n) { return Some(n); }
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            if let Ok(txt) = std::fs::read_to_string(dir.join("cover-offset.txt")) {
                if let Ok(n) = txt.trim().parse::<f64>() {
                    if (0.0..=140.0).contains(&n) { return Some(n); }
                }
            }
        }
    }
    None
}

fn cover_offset(app: &AppHandle) -> f64 {
    app.try_state::<ShellState>()
        .map(|st| *st.cover_offset.lock().unwrap())
        .unwrap_or(COVER_OFFSET_DEFAULT)
}

/// Trang được che: muse.ai app (chat/Space/Feed). Đăng nhập/auth
/// và host ngoài không dịch để form đăng nhập không bị cắt.
fn url_coverable(url: &Url) -> bool {
    if url.host_str() != Some("muse.ai") { return false; }
    let p = url.path().to_ascii_lowercase();
    !["/login", "/signin", "/sign-in", "/auth", "/oauth", "/register", "/signup"]
        .iter().any(|x| p.starts_with(x))
}

/// Rect hiển thị thật của tab: dịch trái offset + rộng thêm offset
/// (mép phải không đổi). Chỉ pane trái nhất (x <= rail+8 hoặc
/// fullscreen x=0); pane split bên phải không dịch để không đè
/// pane chat. Tab đăng nhập không dịch.
fn covered_rect(app: &AppHandle, label: &str, r: &Rect) -> (Rect, f64) {
    let coverable = app.try_state::<ShellState>()
        .map(|st| st.tab_cover.lock().unwrap().get(label).copied().unwrap_or(true))
        .unwrap_or(true);
    if !coverable || r.x > RAIL_WIDTH + 8.0 {
        return (r.clone(), 0.0);
    }
    let off = cover_offset(app);
    (Rect { x: r.x - off, y: r.y, width: r.width + off, height: r.height }, off)
}

/// Đưa rail shell lên lớp trên cùng (Windows): child webview tạo sau
/// (tab nội dung) nằm trên rail tạo trước, nên sau mỗi lần mở/hiện
/// tab phải SetWindowPos(HWND_TOP) cho HWND của rail. Nhận diện
/// HWND rail theo hình học: rộng ~64px CSS, cao ~cửa sổ, mép trái.
#[cfg(windows)]
fn bring_rail_front(app: &AppHandle) {
    use windows_sys::Win32::Foundation::{HWND, LPARAM, RECT};
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        EnumChildWindows, GetWindowRect, SetWindowPos, HWND_TOP,
        SWP_NOACTIVATE, SWP_NOMOVE, SWP_NOSIZE,
    };
    let Some(window) = app.get_window("main") else { return };
    let Ok(main_hwnd) = window.hwnd() else { return };
    let scale = window.scale_factor().unwrap_or(1.0);
    let inner = window.inner_size().unwrap_or(PhysicalSize::new(1440, 900));
    unsafe extern "system" fn collect(hwnd: HWND, lparam: LPARAM) -> i32 {
        let vec = &mut *(lparam as *mut Vec<isize>);
        vec.push(hwnd as isize);
        1
    }
    let mut children: Vec<isize> = Vec::new();
    unsafe {
        EnumChildWindows(
            main_hwnd.0 as HWND,
            Some(collect),
            &mut children as *mut Vec<isize> as LPARAM,
        );
    }
    let want_w = (RAIL_WIDTH * scale).round() as i32;
    let mut best: Option<(isize, i32)> = None;
    for child in children {
        let mut rect = RECT { left: 0, top: 0, right: 0, bottom: 0 };
        let ok = unsafe { GetWindowRect(child as HWND, &mut rect) };
        if ok == 0 { continue; }
        let w = rect.right - rect.left;
        let h = rect.bottom - rect.top;
        if (w - want_w).abs() <= 3 && (h - inner.height as i32).abs() <= 4 {
            if best.map(|(_, l)| rect.left < l).unwrap_or(true) {
                best = Some((child, rect.left));
            }
        }
    }
    match best {
        Some((hwnd, _)) => {
            let ok = unsafe {
                SetWindowPos(hwnd as HWND, HWND_TOP, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            };
            log_line(&format!("cover-diag rail-front ok={} offset={:.0} scale={scale}", ok != 0, cover_offset(app)));
        }
        None => log_line("cover-diag rail-front not-found (rail HWND chưa thấy)"),
    }
}
#[cfg(not(windows))]
fn bring_rail_front(_app: &AppHandle) {}

fn reapply_all_rects(app: &AppHandle) {
    let scale = window_scale(app);
    if let Some(state) = app.try_state::<ShellState>() {
        // Xoá cache rect đã áp để offset mới có hiệu lực ngay.
        state.applied_rects.lock().unwrap().clear();
        let rects = state.last_rects.lock().unwrap().clone();
        let tabs = state.tabs.lock().unwrap().clone();
        for (id, label) in &tabs {
            if let Some(r) = rects.get(id) {
                if r.width > 10.0 && r.height > 10.0 {
                    apply_rect(app, label, r, scale);
                }
            }
        }
    }
    bring_rail_front(app);
}
const SUSPEND_JS: &str = include_str!("../../src/suspend-raf.js");
static POPUP_COUNTER: AtomicUsize = AtomicUsize::new(1);

pub(crate) fn log_line(msg: &str) {
    let secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let line = format!("[{secs}] {msg}\n");
    let mut targets: Vec<PathBuf> = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            targets.push(dir.join("MuseSwitcherFork.log"));
        }
    }
    if let Ok(appdata) = std::env::var("APPDATA") {
        targets.push(
            PathBuf::from(appdata)
                .join("com.duy.muse.switcher-fork")
                .join("logs")
                .join("shell.log"),
        );
    }
    for path in targets {
        if let Some(dir) = path.parent() {
            let _ = std::fs::create_dir_all(dir);
        }
        if let Ok(mut f) = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(&path)
        {
            let _ = f.write_all(line.as_bytes());
        }
    }
}

#[tauri::command]
fn log_msg(msg: String) {
    log_line(&format!("frontend: {msg}"));
}

#[derive(Default)]
struct ShellState {
    /// tab id (frontend) -> webview label
    tabs: Mutex<HashMap<String, String>>,
    /// Thứ tự dùng tab Space (cũ -> mới) cho LRU backend.
    space_order: Mutex<Vec<String>>,
    active_account: Mutex<String>,
    /// JSON tag của account active + theme, đẩy xuống tab.
    tag_state_json: Mutex<String>,
    theme: Mutex<String>,
    last_rects: Mutex<HashMap<String, Rect>>,
    applied_rects: Mutex<HashMap<String, (i32, i32, u32, u32, bool)>>,
    gated: Mutex<HashMap<String, (u64, Instant)>>,
    gate_counter: AtomicUsize,
    suspended: Mutex<HashMap<String, bool>>,
    poll_started: AtomicBool,
    /// Offset che rail gốc (px CSS), mặc định 72, diag/config chỉnh.
    cover_offset: Mutex<f64>,
    cover_locked: AtomicBool,
    /// label -> có che không (false ở trang đăng nhập/auth).
    tab_cover: Mutex<HashMap<String, bool>>,
    fullscreen: AtomicBool,
}

pub(crate) fn app_data_base(app: &AppHandle) -> PathBuf {
    app.path()
        .app_data_dir()
        .unwrap_or_else(|_| std::env::temp_dir())
}

fn sanitize_account_id(raw: &str) -> Result<String, String> {
    let id = raw.trim();
    if id.is_empty() || id.len() > 64 {
        return Err("account_id không hợp lệ".into());
    }
    if !id
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    {
        return Err("account_id không hợp lệ".into());
    }
    Ok(id.to_string())
}

fn account_profile_dir(app: &AppHandle, account_id: &str) -> PathBuf {
    let dir = app_data_base(app).join("profiles").join(account_id);
    let _ = std::fs::create_dir_all(&dir);
    dir
}

fn shell_profile_dir(app: &AppHandle) -> PathBuf {
    let dir = app_data_base(app).join("shell-profile");
    let _ = std::fs::create_dir_all(&dir);
    dir
}

fn active_account_id(app: &AppHandle) -> String {
    app.try_state::<ShellState>()
        .map(|st| st.active_account.lock().unwrap().clone())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "default".to_string())
}

fn is_web_url(url: &Url) -> bool {
    matches!(url.scheme(), "http" | "https" | "about" | "blob" | "data")
}

fn open_with_system(app: &AppHandle, url: &Url) {
    if matches!(url.scheme(), "mailto" | "tel") {
        let _ = app.opener().open_url(url.as_str(), None::<&str>);
    }
}

fn tab_label(id: &str) -> String {
    let mut label = String::from("tab-");
    for c in id.chars() {
        label.push(if c.is_ascii_alphanumeric() || c == '-' {
            c
        } else {
            '-'
        });
    }
    label
}

fn sanitize_file_name(raw: &str) -> String {
    let base = raw.rsplit(['/', '\\']).next().unwrap_or("").trim();
    let cleaned: String = base
        .chars()
        .map(|c| {
            if c.is_control() || "<>:\"|?*".contains(c) {
                '_'
            } else {
                c
            }
        })
        .collect();
    let cleaned = cleaned.trim().trim_end_matches('.').to_string();
    if cleaned.is_empty() {
        "download".to_string()
    } else {
        cleaned
    }
}

fn unique_download_path(dir: &std::path::Path, file_name: &str) -> PathBuf {
    let name = sanitize_file_name(file_name);
    let candidate = dir.join(&name);
    if !candidate.exists() {
        return candidate;
    }
    let path = std::path::Path::new(&name);
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("download");
    let ext = path.extension().and_then(|s| s.to_str());
    for n in 1..1000 {
        let next = match ext {
            Some(e) => format!("{stem} ({n}).{e}"),
            None => format!("{stem} ({n})"),
        };
        let candidate = dir.join(next);
        if !candidate.exists() {
            return candidate;
        }
    }
    dir.join(format!("{stem} ({}).bin", std::process::id()))
}

/// Hộp thoại Save As của Windows (1.4.4, Duy yêu cầu): bấm download
/// mở hộp chọn nơi lưu với tên file gợi ý; hủy = không tải. Trước
/// đây tự ghi vào Downloads (bản (1)(2)(3)…) mà Duy nói không được.
/// Dùng System.Windows.Forms.SaveFileDialog qua PowerShell STA,
/// cửa sổ console ẩn; trả đường dẫn đã chọn hoặc None khi hủy/lỗi.
#[cfg(windows)]
fn pick_save_path(suggested: &str, initial_dir: &std::path::Path) -> Option<PathBuf> {
    use std::os::windows::process::CommandExt;
    let esc = |v: &str| v.replace("'", "''");
    let script = format!(
        "Add-Type -AssemblyName System.Windows.Forms; \
         $d = New-Object System.Windows.Forms.SaveFileDialog; \
         $d.FileName = '{}'; $d.InitialDirectory = '{}'; \
         $d.Filter = 'Tất cả file (*.*)|*.*'; $d.OverwritePrompt = $true; \
         if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) \
         {{ [Console]::Out.Write($d.FileName) }}",
        esc(&sanitize_file_name(suggested)),
        esc(&initial_dir.display().to_string())
    );
    let out = std::process::Command::new("powershell.exe")
        .args(["-NoProfile", "-STA", "-Command", &script])
        .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
        .output()
        .ok()?;
    let chosen = String::from_utf8_lossy(&out.stdout).trim().to_string();
    if chosen.is_empty() {
        None
    } else {
        Some(PathBuf::from(chosen))
    }
}
#[cfg(not(windows))]
fn pick_save_path(suggested: &str, initial_dir: &std::path::Path) -> Option<PathBuf> {
    Some(unique_download_path(initial_dir, suggested))
}

fn handle_download(app: &AppHandle, label: &str, event: DownloadEvent<'_>) -> bool {
    match event {
        DownloadEvent::Requested { url, destination } => {
            let suggested = destination
                .file_name()
                .and_then(|n| n.to_str())
                .map(|s| s.to_string())
                .filter(|s| !s.is_empty())
                .or_else(|| {
                    url.path_segments()
                        .and_then(|mut seg| seg.next_back())
                        .map(|s| s.to_string())
                        .filter(|s| !s.is_empty())
                })
                .unwrap_or_else(|| "download".to_string());
            let dir = app
                .path()
                .download_dir()
                .unwrap_or_else(|_| std::env::temp_dir());
            let _ = std::fs::create_dir_all(&dir);
            log_line(&format!(
                "download {label} requested host={} file={}",
                url.host_str().unwrap_or("-"),
                sanitize_file_name(&suggested)
            ));
            match pick_save_path(&suggested, &dir) {
                Some(path) => {
                    log_line(&format!(
                        "download {label} chosen -> {}",
                        path.display()
                    ));
                    *destination = path;
                    true
                }
                None => {
                    log_line(&format!("download {label} cancelled"));
                    false
                }
            }
        }
        DownloadEvent::Finished { path, success, .. } => {
            let name = path
                .as_ref()
                .and_then(|p| p.file_name())
                .and_then(|n| n.to_str())
                .unwrap_or("")
                .to_string();
            log_line(&format!(
                "download {label} {} file={name}",
                if success { "done" } else { "failed" }
            ));
            let _ = app.emit(
                "download-finished",
                if success {
                    format!("ok|{name}")
                } else {
                    format!("fail|{name}")
                },
            );
            true
        }
        _ => true,
    }
}

/// Script lớp tag/theme + suspend đẩy vào tab Muse.
fn tags_script(app: &AppHandle) -> String {
    let (json, theme) = app
        .try_state::<ShellState>()
        .map(|st| {
            (
                st.tag_state_json.lock().unwrap().clone(),
                st.theme.lock().unwrap().clone(),
            )
        })
        .unwrap_or_default();
    let theme = if theme == "light" { "light" } else { "discord" };
    let json = if json.trim_start().starts_with('{') {
        json
    } else {
        "{\"tags\":[],\"assign\":{},\"rev\":0}".to_string()
    };
    format!(
        "window.__MUSE_SHELL_THEME__='{theme}';window.__MUSE_TAG_STATE__={json};\n\
         if (window.__museTagsSetState) {{ window.__museTagsSetState({json}); }}\n\
         {CHAT_TAGS_JS}\n{SUSPEND_JS}"
    )
}

fn build_popup(app: &AppHandle, url: Url) -> tauri::Result<tauri::WebviewWindow> {
    let navigation_app = app.clone();
    let new_window_app = app.clone();
    let download_app = app.clone();
    let account_id = active_account_id(app);
    let id = POPUP_COUNTER.fetch_add(1, Ordering::Relaxed);
    log_line(&format!(
        "popup-{id} account={account_id} data_dir={} profile=default",
        account_profile_dir(app, &account_id).display()
    ));
    WebviewWindowBuilder::new(app, format!("popup-{id}"), WebviewUrl::External(url))
        .title("Muse")
        .inner_size(1200.0, 850.0)
        .center()
        .data_directory(account_profile_dir(app, &account_id))
        .zoom_hotkeys_enabled(true)
        .on_download(move |_webview, event| {
            handle_download(&download_app, &format!("popup-{id}"), event)
        })
        .on_navigation(move |url| {
            if is_web_url(url) {
                true
            } else {
                open_with_system(&navigation_app, url);
                false
            }
        })
        .on_new_window(move |url, _features| {
            if !is_web_url(&url) {
                open_with_system(&new_window_app, &url);
                return NewWindowResponse::Deny;
            }
            match build_popup(&new_window_app, url) {
                Ok(window) => NewWindowResponse::Create { window },
                Err(_) => NewWindowResponse::Deny,
            }
        })
        .build()
}

fn gate_tab(app: &AppHandle, label: &str, reason: &str) {
    let gen = app
        .try_state::<ShellState>()
        .map(|st| {
            let g = st.gate_counter.fetch_add(1, Ordering::Relaxed) as u64 + 1;
            st.gated
                .lock()
                .unwrap()
                .insert(label.to_string(), (g, Instant::now()));
            if let Some(entry) = st.applied_rects.lock().unwrap().get_mut(label) {
                entry.4 = false;
            }
            g
        })
        .unwrap_or(0);
    if let Some(wv) = app.get_webview(label) {
        let _ = wv.hide();
    }
    log_line(&format!("gate {label} hidden reason={reason} gen={gen}"));
    let timeout_app = app.clone();
    let timeout_label = label.to_string();
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_secs(5));
        let still = timeout_app
            .try_state::<ShellState>()
            .map(|st| {
                st.gated
                    .lock()
                    .unwrap()
                    .get(&timeout_label)
                    .map(|(g, _)| *g)
                    == Some(gen)
            })
            .unwrap_or(false);
        if still {
            ungate_tab(&timeout_app, &timeout_label, "timeout-5s");
        }
    });
}

fn ungate_tab(app: &AppHandle, label: &str, reason: &str) {
    let gated_ms = app.try_state::<ShellState>().and_then(|st| {
        st.gated
            .lock()
            .unwrap()
            .remove(label)
            .map(|(_, at)| at.elapsed().as_millis())
    });
    let Some(ms) = gated_ms else { return };
    log_line(&format!("gate {label} shown reason={reason} gated_ms={ms}"));
    let scale = window_scale(app);
    let rect = app.try_state::<ShellState>().and_then(|st| {
        let tabs = st.tabs.lock().unwrap();
        let id = tabs
            .iter()
            .find(|(_, l)| l.as_str() == label)
            .map(|(i, _)| i.clone());
        drop(tabs);
        id.and_then(|id| st.last_rects.lock().unwrap().get(&id).cloned())
    });
    match rect {
        Some(r) if r.width > 10.0 && r.height > 10.0 => apply_rect(app, label, &r, scale),
        _ => {
            if let Some(wv) = app.get_webview(label) {
                let _ = wv.hide();
            }
        }
    }
}

fn is_gated(app: &AppHandle, label: &str) -> bool {
    app.try_state::<ShellState>()
        .map(|st| st.gated.lock().unwrap().contains_key(label))
        .unwrap_or(false)
}

fn content_builder(app: &AppHandle, label: &str, url: Url) -> WebviewBuilder<tauri::Wry> {
    let account_id = active_account_id(app);
    let theme = app
        .try_state::<ShellState>()
        .map(|st| st.theme.lock().unwrap().clone())
        .unwrap_or_else(|| "discord".to_string());
    log_line(&format!(
        "content_builder {label} account={account_id} data_dir={} profile=default theme={theme}",
        account_profile_dir(app, &account_id).display()
    ));
    let navigation_app = app.clone();
    let new_window_app = app.clone();
    let download_app = app.clone();
    let download_label = label.to_string();
    let load_app = app.clone();
    let load_label = label.to_string();
    let nav_label = label.to_string();
    WebviewBuilder::new(label, WebviewUrl::External(url))
        .data_directory(account_profile_dir(app, &account_id))
        .initialization_script(tags_script(app))
        .zoom_hotkeys_enabled(true)
        .on_download(move |_webview, event| {
            handle_download(&download_app, &download_label, event)
        })
        .on_page_load(move |webview, payload| {
            let u = payload.url();
            log_line(&format!(
                "page_load {load_label} {:?} {}://{}{}",
                payload.event(),
                u.scheme(),
                u.host_str().unwrap_or("-"),
                u.path()
            ));
            let _ = load_app.emit(
                "tab-page-load",
                format!("{}|{:?}", load_label, payload.event()),
            );
            if matches!(payload.event(), tauri::webview::PageLoadEvent::Started) {
                gate_tab(&load_app, &load_label, "page-load-started");
            }
            if matches!(payload.event(), tauri::webview::PageLoadEvent::Finished) {
                let ungate_app = load_app.clone();
                let ungate_label = load_label.clone();
                let _ = webview.eval_with_callback(tags_script(&load_app), move |_| {
                    ungate_tab(&ungate_app, &ungate_label, "load-finished+tags-applied")
                });
                for delay_secs in [2u64, 10] {
                    let diag_app = load_app.clone();
                    let diag_label = load_label.clone();
                    std::thread::spawn(move || {
                        std::thread::sleep(std::time::Duration::from_secs(delay_secs));
                        let Some(wv) = diag_app.get_webview(&diag_label) else {
                            return;
                        };
                        // 1.4.2: probe chi tiết thay diag vắng chung
                        // chung của 1.4.1 (injection chết im lặng trên
                        // máy Duy, log không nói được vì sao). Nếu lớp
                        // chèn vắng/lỗi ở mốc 2s: nạp lại MỘT lần có
                        // kiểm soát (reset cờ installed) rồi probe lại.
                        let probe = "JSON.stringify({href:location.href,\
                            readyState:document.readyState,\
                            installed:!!window.__museTagsInstalled,\
                            hasApply:typeof window.__museTagsApply,\
                            tagsDiag:window.__museTagsDiag||null,\
                            railDiag:window.__museRailDiag||null})";
                        let (tx, rx) = std::sync::mpsc::channel::<String>();
                        let _ = wv.eval_with_callback(probe, move |r| {
                            let _ = tx.send(r);
                        });
                        let raw = rx
                            .recv_timeout(std::time::Duration::from_millis(1500))
                            .unwrap_or_else(|_| "probe-timeout".to_string());
                        log_line(&format!(
                            "tags-diag {diag_label} after={delay_secs}s {raw}"
                        ));
                        log_line(&format!(
                            "rail-diag {diag_label} after={delay_secs}s {raw}"
                        ));
                        // 1.4.3: railWidth đo được -> tinh chỉnh
                        // offset che (trừ khi config ghi đè khoá).
                        if let Some(pos) = raw.find("railWidth") {
                            let num: String = raw[pos..].chars()
                                .skip_while(|c| !c.is_ascii_digit())
                                .take_while(|c| c.is_ascii_digit())
                                .collect();
                            if let Ok(measured) = num.parse::<f64>() {
                                let locked = diag_app.try_state::<ShellState>()
                                    .map(|st| st.cover_locked.load(Ordering::Relaxed))
                                    .unwrap_or(false);
                                if !locked && (40.0..=110.0).contains(&measured)
                                    && (measured - cover_offset(&diag_app)).abs() > 1.0 {
                                    if let Some(st) = diag_app.try_state::<ShellState>() {
                                        *st.cover_offset.lock().unwrap() = measured;
                                    }
                                    log_line(&format!(
                                        "cover-diag offset measured railWidth={measured:.0} applied"
                                    ));
                                    reapply_all_rects(&diag_app);
                                }
                            }
                        }
                        let dead = raw.contains("probe-timeout")
                            || raw.contains("\\\"tagsDiag\\\":null")
                            || raw.contains("install-error")
                            || raw.contains("apply-error");
                        if delay_secs == 2 && dead {
                            log_line(&format!(
                                "inject-retry {diag_label} reason=diag-absent-or-error"
                            ));
                            let script = format!(
                                "window.__museTagsInstalled=false;\
                                 window.__museTagsApply=undefined;\n{}",
                                tags_script(&diag_app)
                            );
                            let (tx2, rx2) =
                                std::sync::mpsc::channel::<String>();
                            let _ = wv.eval_with_callback(script, move |r| {
                                let _ = tx2.send(r);
                            });
                            let _ = rx2.recv_timeout(
                                std::time::Duration::from_millis(1500),
                            );
                            std::thread::sleep(
                                std::time::Duration::from_millis(600),
                            );
                            if let Some(wv2) = diag_app.get_webview(&diag_label) {
                                let (tx3, rx3) =
                                    std::sync::mpsc::channel::<String>();
                                let _ = wv2.eval_with_callback(probe, move |r| {
                                    let _ = tx3.send(r);
                                });
                                let raw2 = rx3
                                    .recv_timeout(
                                        std::time::Duration::from_millis(1500),
                                    )
                                    .unwrap_or_else(|_| {
                                        "probe-timeout".to_string()
                                    });
                                log_line(&format!(
                                    "inject-retry-result {diag_label} {raw2}"
                                ));
                            }
                        }
                    });
                }
            }
        })
        .on_navigation(move |url| {
            log_line(&format!(
                "navigate {nav_label} {}://{}{}",
                url.scheme(),
                url.host_str().unwrap_or("-"),
                url.path()
            ));
            // 1.4.3: trang đăng nhập/auth không che/dịch; vào app
            // muse.ai thì che lại. Đổi trạng thái -> áp rect ngay.
            let coverable = url_coverable(url);
            let changed = navigation_app.try_state::<ShellState>().map(|st| {
                let mut map = st.tab_cover.lock().unwrap();
                let old = map.insert(nav_label.clone(), coverable);
                old != Some(coverable)
            }).unwrap_or(false);
            if changed {
                log_line(&format!("cover-diag {nav_label} coverable={coverable}"));
                reapply_all_rects(&navigation_app);
            }
            if is_web_url(url) {
                true
            } else {
                open_with_system(&navigation_app, url);
                false
            }
        })
        .on_new_window(move |url, _features| {
            if !is_web_url(&url) {
                open_with_system(&new_window_app, &url);
                return NewWindowResponse::Deny;
            }
            match build_popup(&new_window_app, url) {
                Ok(window) => NewWindowResponse::Create { window },
                Err(_) => NewWindowResponse::Deny,
            }
        })
}

fn touch_space_order(app: &AppHandle, id: &str) {
    if !id.starts_with("space:") {
        return;
    }
    if let Some(state) = app.try_state::<ShellState>() {
        let mut order = state.space_order.lock().unwrap();
        order.retain(|x| x != id);
        order.push(id.to_string());
    }
}

/// Lưới an toàn LRU: mở Space mới vượt trần thì đóng Space cũ nhất
/// (không phải tab đang mở) + event tab-evicted cho frontend.
fn enforce_space_cap(app: &AppHandle, opening_id: &str) {
    loop {
        let victim = app.try_state::<ShellState>().and_then(|st| {
            let order = st.space_order.lock().unwrap();
            let live: Vec<&String> = order
                .iter()
                .filter(|id| st.tabs.lock().unwrap().contains_key(*id))
                .collect();
            if live.len() < MAX_LIVE_SPACE_TABS {
                return None;
            }
            live.iter()
                .find(|id| id.as_str() != opening_id)
                .map(|id| (*id).clone())
        });
        let Some(victim) = victim else { return };
        log_line(&format!("tab-evicted {victim} (LRU cap {MAX_LIVE_SPACE_TABS})"));
        let _ = close_tab(app.clone(), victim.clone());
        let _ = app.emit("tab-evicted", victim);
    }
}

#[tauri::command]
async fn open_tab(app: AppHandle, id: String, url: String) -> Result<(), String> {
    let label = tab_label(&id);
    if app.get_webview(&label).is_some() {
        log_line(&format!("open_tab {id} reveal existing webview"));
        touch_space_order(&app, &id);
        return Ok(());
    }
    let parsed = Url::parse(&url).map_err(|e| e.to_string())?;
    if !is_web_url(&parsed) {
        return Err("URL không hợp lệ".into());
    }
    enforce_space_cap(&app, &id);
    let window = app
        .get_window("main")
        .ok_or_else(|| "Không tìm thấy cửa sổ chính".to_string())?;
    let scale = window.scale_factor().unwrap_or(1.0);
    let stored = app
        .try_state::<ShellState>()
        .and_then(|st| st.last_rects.lock().unwrap().get(&id).cloned());
    let (init_pos, init_size) = match &stored {
        Some(r) => {
            let (covered, _off) = covered_rect(&app, &label, r);
            let (p, z) = physical_rect(&covered, scale);
            (Position::Physical(p), Size::Physical(z))
        }
        None => {
            let inner = window.inner_size().unwrap_or(PhysicalSize::new(1440, 900));
            // Rail shell 64px trái + thanh tab 53px trên.
            let off = cover_offset(&app);
            let w = (inner.width as f64 / scale - RAIL_WIDTH + off).max(320.0);
            let h = (inner.height as f64 / scale - 53.0).max(240.0);
            (
                Position::Logical(LogicalPosition::new(RAIL_WIDTH - off, 53.0)),
                Size::Logical(LogicalSize::new(w, h)),
            )
        }
    };
    log_line(&format!(
        "open_tab {id} account={} scale={scale} stored_rect={}",
        active_account_id(&app),
        stored.is_some()
    ));
    gate_tab(&app, &label, "open-tab");
    if let Err(e) = window.add_child(
        content_builder(&app, &label, parsed.clone()),
        init_pos,
        init_size,
    ) {
        log_line(&format!("open_tab {id} add_child failed: {e}"));
        match build_popup(&app, parsed) {
            Ok(_) => {
                log_line(&format!("open_tab {id}: fallback window opened"));
                return Err("Tab nhúng lỗi, đã mở Muse ở cửa sổ dự phòng".into());
            }
            Err(e2) => {
                log_line(&format!("open_tab {id} fallback also failed: {e2}"));
                return Err(format!("Không tạo được webview: {e} / dự phòng: {e2}"));
            }
        }
    }
    if let Some(wv) = app.get_webview(&label) {
        let _ = wv.hide();
    }
    if let Some(r) = &stored {
        apply_rect(&app, &label, r, scale);
    }
    log_line(&format!("open_tab {id} ok"));
    if let Some(state) = app.try_state::<ShellState>() {
        state.tabs.lock().unwrap().insert(id.clone(), label);
    }
    touch_space_order(&app, &id);
    bring_rail_front(&app);
    Ok(())
}

#[derive(Deserialize, Clone)]
struct Rect {
    x: f64,
    y: f64,
    width: f64,
    height: f64,
}

fn physical_rect(r: &Rect, scale: f64) -> (PhysicalPosition<i32>, PhysicalSize<u32>) {
    let k = if scale > 0.0 { scale } else { 1.0 };
    (
        PhysicalPosition::new((r.x * k).round() as i32, (r.y * k).round() as i32),
        PhysicalSize::new(
            (r.width * k).round().max(1.0) as u32,
            (r.height * k).round().max(1.0) as u32,
        ),
    )
}

fn apply_rect(app: &AppHandle, label: &str, r: &Rect, scale: f64) {
    let (covered, off) = covered_rect(app, label, r);
    let (pos, size) = physical_rect(&covered, scale);
    let visible = !is_gated(app, label);
    let key = (pos.x, pos.y, size.width, size.height, visible);
    if let Some(state) = app.try_state::<ShellState>() {
        let mut applied = state.applied_rects.lock().unwrap();
        if applied.get(label) == Some(&key) {
            return;
        }
        applied.insert(label.to_string(), key);
    }
    if let Some(webview) = app.get_webview(label) {
        if let Err(e) = webview.set_position(Position::Physical(pos)) {
            log_line(&format!("set_position {label} failed: {e}"));
        }
        if let Err(e) = webview.set_size(Size::Physical(size)) {
            log_line(&format!("set_size {label} failed: {e}"));
        }
        if visible {
            let _ = webview.show();
            log_line(&format!(
                "cover-diag {label} offset={off:.0} rect={:.0},{:.0} {:.0}x{:.0} scale={scale}",
                covered.x, covered.y, covered.width, covered.height
            ));
            bring_rail_front(app);
        } else {
            let _ = webview.hide();
        }
    }
}

fn hide_webview(app: &AppHandle, label: &str) {
    if let Some(state) = app.try_state::<ShellState>() {
        let mut applied = state.applied_rects.lock().unwrap();
        match applied.get_mut(label) {
            Some(entry) if entry.4 => entry.4 = false,
            Some(_) => return,
            None => {
                applied.insert(label.to_string(), (0, 0, 0, 0, false));
            }
        }
    }
    if let Some(webview) = app.get_webview(label) {
        let _ = webview.hide();
    }
}

fn window_scale(app: &AppHandle) -> f64 {
    app.get_window("main")
        .and_then(|w| w.scale_factor().ok())
        .unwrap_or(1.0)
}

#[tauri::command]
fn set_layout(
    app: AppHandle,
    rects: HashMap<String, Rect>,
    active: Option<String>,
    split: Option<String>,
) -> Result<(), String> {
    if let Some(id) = active.as_deref() {
        touch_space_order(&app, id);
    }
    if let Some(id) = split.as_deref() {
        touch_space_order(&app, id);
    }
    let state = app.state::<ShellState>();
    {
        let mut last = state.last_rects.lock().unwrap();
        let changed = last.len() != rects.len()
            || rects.iter().any(|(k, r)| {
                last.get(k)
                    .map(|o| {
                        (o.x - r.x).abs() > 0.5
                            || (o.y - r.y).abs() > 0.5
                            || (o.width - r.width).abs() > 0.5
                            || (o.height - r.height).abs() > 0.5
                    })
                    .unwrap_or(true)
            });
        if changed {
            let summary: Vec<String> = rects
                .iter()
                .map(|(k, r)| format!("{k}={:.0},{:.0} {:.0}x{:.0}", r.x, r.y, r.width, r.height))
                .collect();
            log_line(&format!("set_layout {}", summary.join(" ")));
        }
        *last = rects.clone();
    }
    let scale = window_scale(&app);
    let tabs = state.tabs.lock().unwrap().clone();
    for (id, label) in &tabs {
        let visible = matches!(rects.get(id), Some(r) if r.width > 10.0 && r.height > 10.0);
        match rects.get(id) {
            Some(r) if visible => apply_rect(&app, label, r, scale),
            _ => hide_webview(&app, label),
        }
        let want_suspended = !visible;
        let flip = {
            let mut map = state.suspended.lock().unwrap();
            if map.get(label) == Some(&want_suspended) {
                false
            } else {
                map.insert(label.clone(), want_suspended);
                true
            }
        };
        if flip {
            if let Some(wv) = app.get_webview(label) {
                let _ = wv.eval(format!(
                    "{SUSPEND_JS}\nwindow.__museShellSetSuspended({want_suspended});"
                ));
            }
            log_line(&format!("suspend {label} raf={want_suspended}"));
        }
    }
    Ok(())
}

#[tauri::command]
fn close_tab(app: AppHandle, id: String) -> Result<(), String> {
    log_line(&format!("close_tab {id}"));
    let label = tab_label(&id);
    if let Some(webview) = app.get_webview(&label) {
        let _ = webview.close();
    }
    if let Some(state) = app.try_state::<ShellState>() {
        state.tabs.lock().unwrap().remove(&id);
        state.space_order.lock().unwrap().retain(|x| x != &id);
        state.applied_rects.lock().unwrap().remove(&label);
        state.gated.lock().unwrap().remove(&label);
        state.suspended.lock().unwrap().remove(&label);
        state.last_rects.lock().unwrap().remove(&id);
    }
    Ok(())
}

#[tauri::command]
fn tab_navigate(app: AppHandle, id: String, url: String) -> Result<(), String> {
    let parsed = Url::parse(&url).map_err(|e| e.to_string())?;
    if !is_web_url(&parsed) {
        return Err("URL không hợp lệ".into());
    }
    log_line(&format!(
        "tab_navigate {id} {}://{}{}",
        parsed.scheme(),
        parsed.host_str().unwrap_or(""),
        parsed.path()
    ));
    gate_tab(&app, &tab_label(&id), "tab-navigate");
    if let Some(webview) = app.get_webview(&tab_label(&id)) {
        webview.navigate(parsed).map_err(|e| e.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn tab_reload(app: AppHandle, id: String) -> Result<(), String> {
    gate_tab(&app, &tab_label(&id), "tab-reload");
    if let Some(webview) = app.get_webview(&tab_label(&id)) {
        let _ = webview.reload();
    }
    Ok(())
}

/// Đẩy tag của account active + theme xuống mọi tab đang mở.
#[tauri::command]
fn set_chat_tags(
    app: AppHandle,
    state_json: String,
    theme: Option<String>,
) -> Result<(), String> {
    let theme = match theme.as_deref() {
        Some("light") => "light",
        _ => "discord",
    };
    if let Some(state) = app.try_state::<ShellState>() {
        *state.tag_state_json.lock().unwrap() = state_json;
        *state.theme.lock().unwrap() = theme.to_string();
        let labels: Vec<String> = state.tabs.lock().unwrap().values().cloned().collect();
        let script = tags_script(&app);
        for label in labels {
            if let Some(wv) = app.get_webview(&label) {
                let _ = wv.eval(script.clone());
            }
        }
    }
    log_line(&format!("set_chat_tags theme={theme}"));
    Ok(())
}

/// Chuyển account: đóng mọi webview Muse (tab/popup/fallback,
/// không đụng shell), đổi container; frontend mở lại tab chat.
#[tauri::command]
fn set_active_account(app: AppHandle, account_id: String) -> Result<(), String> {
    let target = sanitize_account_id(&account_id)?;
    let current = active_account_id(&app);
    let mut closed = 0usize;
    if let Some(state) = app.try_state::<ShellState>() {
        let ids: Vec<String> = state.tabs.lock().unwrap().keys().cloned().collect();
        closed = ids.len();
        for id in ids {
            let _ = close_tab(app.clone(), id);
        }
        state.last_rects.lock().unwrap().clear();
    }
    for (label, window) in app.webview_windows() {
        if label.starts_with("popup-") || label == "fallback" {
            log_line(&format!("set_active_account closing {label}"));
            let _ = window.close();
            closed += 1;
        }
    }
    if let Some(state) = app.try_state::<ShellState>() {
        *state.active_account.lock().unwrap() = target.clone();
    }
    log_line(&format!(
        "set_active_account {current} -> {target} data_dir={} closed_tabs={closed}",
        account_profile_dir(&app, &target).display()
    ));
    Ok(())
}

/// Rail overlay (child webview riêng lớp trên cùng) bấm nút ->
/// chuyển hành động sang shell xử lý state/tab như cũ.
#[tauri::command]
fn rail_action(app: AppHandle, action: String, arg: Option<String>) -> Result<(), String> {
    log_line(&format!("rail-action {action} {}", arg.as_deref().unwrap_or("")));
    let payload = format!("{}|{}", action, arg.unwrap_or_default());
    app.emit_to("shell", "rail-action", payload).map_err(|e| e.to_string())
}

/// Shell đẩy trạng thái rail (pins/accounts/theme/active) sang rail.
#[tauri::command]
fn rail_state(app: AppHandle, state_json: String) -> Result<(), String> {
    app.emit_to("rail", "rail-state", state_json).map_err(|e| e.to_string())
}

/// Trạng thái fullscreen cho hook phím toàn cục (1.4.5): Esc khi
/// focus ở tab nội dung/composer/iframe Space không tới shell
/// webview, rail+tabbar lại ẩn nên Duy kẹt fullscreen (log
/// 1.4.4: "rail-action fullscreen" rồi không dòng exit nào).
static FS_ON: AtomicBool = AtomicBool::new(false);
static FS_APP: std::sync::OnceLock<AppHandle> = std::sync::OnceLock::new();

fn apply_fullscreen(app: &AppHandle, on: bool, source: &str) {
    let prev = FS_ON.swap(on, Ordering::Relaxed);
    if let Some(state) = app.try_state::<ShellState>() {
        state.fullscreen.store(on, Ordering::Relaxed);
    }
    if let Some(window) = app.get_window("main") {
        let _ = window.set_fullscreen(on);
    }
    // 1.4.5: rail overlay GIỮ HIỆN trong fullscreen (nút fullscreen
    // trên rail bấm lại để thoát được); chỉ tabbar ẩn ở shell.
    if let Some(rail) = app.get_webview("rail") {
        let _ = rail.show();
    }
    bring_rail_front(app);
    if prev != on {
        log_line(&format!(
            "fullscreen {} source={source}",
            if on { "enter" } else { "exit" }
        ));
    }
}

#[tauri::command]
fn set_fullscreen(app: AppHandle, on: bool, source: Option<String>) -> Result<(), String> {
    apply_fullscreen(&app, on, source.as_deref().unwrap_or("button"));
    Ok(())
}

/// Hook phím thấp Windows: bắt Esc (thoát fullscreen) + F11 (bật/
/// tắt) kể cả khi focus nằm trong tab nội dung, composer hay
/// iframe Space — những nơi keydown không tới shell/rail webview.
/// Chỉ xử lý khi cửa sổ foreground thuộc tiến trình app này,
/// không cướp phím của app khác; Esc ngoài fullscreen không đụng.
#[cfg(windows)]
fn install_fullscreen_key_hook(app: AppHandle) {
    let _ = FS_APP.set(app);
    std::thread::spawn(|| unsafe {
        use windows_sys::Win32::Foundation::{LPARAM, LRESULT, WPARAM};
        use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
        use windows_sys::Win32::System::Threading::GetCurrentProcessId;
        use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
            VK_ESCAPE, VK_F11,
        };
        use windows_sys::Win32::UI::WindowsAndMessaging::{
            CallNextHookEx, GetForegroundWindow, GetMessageW,
            GetWindowThreadProcessId, SetWindowsHookExW,
            KBDLLHOOKSTRUCT, MSG, WH_KEYBOARD_LL, WM_KEYDOWN,
            WM_SYSKEYDOWN,
        };
        unsafe extern "system" fn proc(
            code: i32,
            wparam: WPARAM,
            lparam: LPARAM,
        ) -> LRESULT {
            if code >= 0
                && (wparam == WM_KEYDOWN as WPARAM
                    || wparam == WM_SYSKEYDOWN as WPARAM)
            {
                let kb = &*(lparam as *const KBDLLHOOKSTRUCT);
                let vk = kb.vkCode as u16;
                if vk == VK_ESCAPE || vk == VK_F11 {
                    // Chỉ khi app này đang foreground.
                    let fg = GetForegroundWindow();
                    let mut pid: u32 = 0;
                    if !fg.is_null() {
                        GetWindowThreadProcessId(fg, &mut pid);
                    }
                    if pid == GetCurrentProcessId() {
                        if let Some(app) = FS_APP.get() {
                            if vk == VK_ESCAPE && FS_ON.load(Ordering::Relaxed) {
                                apply_fullscreen(app, false, "esc");
                                let _ = app.emit_to(
                                    "shell", "fullscreen-key", "esc");
                                return 1;
                            }
                            if vk == VK_F11 {
                                let _ = app.emit_to(
                                    "shell", "fullscreen-key", "f11");
                                return 1;
                            }
                        }
                    }
                }
            }
            CallNextHookEx(std::ptr::null_mut(), code, wparam, lparam)
        }
        let hmod = GetModuleHandleW(std::ptr::null());
        let hook = SetWindowsHookExW(
            WH_KEYBOARD_LL,
            Some(proc),
            hmod,
            0,
        );
        if hook.is_null() {
            log_line("fullscreen key hook install failed");
            return;
        }
        log_line("fullscreen key hook installed (esc/f11)");
        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {}
    });
}
#[cfg(not(windows))]
fn install_fullscreen_key_hook(_app: AppHandle) {}

fn parse_rev(json: &str) -> i64 {
    json.split("\"rev\"")
        .nth(1)
        .and_then(|rest| {
            rest.trim_start_matches([':', ' '])
                .chars()
                .take_while(|c| c.is_ascii_digit() || *c == '-')
                .collect::<String>()
                .parse::<i64>()
                .ok()
        })
        .unwrap_or(0)
}

/// Poll thay đổi tag trong trang chat (2 giây/lần), báo shell lưu.
fn start_tag_poll(app: AppHandle) {
    let started = app
        .try_state::<ShellState>()
        .map(|st| st.poll_started.swap(true, Ordering::Relaxed))
        .unwrap_or(true);
    if started {
        return;
    }
    std::thread::spawn(move || {
        let mut last_emitted = String::new();
        loop {
            std::thread::sleep(std::time::Duration::from_secs(2));
            let label = tab_label("chat:main");
            let Some(wv) = app.get_webview(&label) else {
                continue;
            };
            let (tx, rx) = std::sync::mpsc::channel::<String>();
            let _ = wv.eval_with_callback(
                "window.__museTagsGetState ? window.__museTagsGetState() : ''",
                move |r| {
                    let _ = tx.send(r);
                },
            );
            let Ok(raw) = rx.recv_timeout(std::time::Duration::from_millis(800)) else {
                continue;
            };
            // eval_with_callback trả JSON-encoded string: gỡ ngoặc +
            // unescape cơ bản (JSON tag không chứa ký tự điều khiển).
            let inner = {
                let t = raw.trim();
                let body = t.strip_prefix('"').and_then(|b| b.strip_suffix('"'))
                    .unwrap_or(t);
                let mut out = String::with_capacity(body.len());
                let mut chars = body.chars();
                while let Some(c) = chars.next() {
                    if c == '\\' {
                        match chars.next() {
                            Some('n') => out.push('\n'),
                            Some('t') => out.push('\t'),
                            Some('r') => out.push('\r'),
                            Some(other) => out.push(other),
                            None => {}
                        }
                    } else {
                        out.push(c);
                    }
                }
                out
            };
            if inner.is_empty() || inner == last_emitted {
                continue;
            }
            let stored_rev = app
                .try_state::<ShellState>()
                .map(|st| parse_rev(&st.tag_state_json.lock().unwrap()))
                .unwrap_or(0);
            if parse_rev(&inner) > stored_rev {
                last_emitted = inner.clone();
                log_line("chat tags changed in page, emitting to shell");
                if let Some(state) = app.try_state::<ShellState>() {
                    *state.tag_state_json.lock().unwrap() = inner.clone();
                }
                let _ = app.emit("chat-tags-changed", inner);
            }
        }
    });
}

pub fn run() {
    log_line(&format!(
        "starting Muse Switcher Fork {} (rail overlay cover + tab-only bar + pinned Chat tab, multi-webview)",
        env!("CARGO_PKG_VERSION")
    ));
    std::panic::set_hook(Box::new(|info| {
        log_line(&format!("panic: {info}"));
    }));
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage({
            let cfg = cover_offset_config();
            if let Some(n) = cfg {
                log_line(&format!("cover-diag offset config override={n:.0} (locked)"));
            }
            ShellState {
                theme: Mutex::new("discord".to_string()),
                cover_offset: Mutex::new(cfg.unwrap_or(COVER_OFFSET_DEFAULT)),
                cover_locked: AtomicBool::new(cfg.is_some()),
                ..Default::default()
            }
        })
        .invoke_handler(tauri::generate_handler![
            open_tab,
            set_layout,
            close_tab,
            tab_reload,
            tab_navigate,
            set_fullscreen,
            set_chat_tags,
            set_active_account,
            log_msg,
            rail_action,
            rail_state,
            updater::take_update_toast
        ])
        .setup(|app| {
            let window = WindowBuilder::new(app, "main")
                .title("Muse")
                .inner_size(1440.0, 900.0)
                .min_inner_size(960.0, 640.0)
                .center()
                .resizable(true)
                .maximizable(true)
                .minimizable(true)
                .closable(true)
                .focused(true)
                .build()?;
            let size = window.inner_size()?;
            let scale = window.scale_factor().unwrap_or(1.0);
            log_line(&format!(
                "main window inner={}x{} scale={scale}",
                size.width, size.height
            ));
            let shell = WebviewBuilder::new("shell", WebviewUrl::App("index.html".into()))
                .data_directory(shell_profile_dir(app.handle()))
                .profile_identifier(SHELL_PROFILE_ID);
            match window.add_child(shell, PhysicalPosition::new(0, 0), size) {
                Ok(_) => log_line("shell webview created"),
                Err(e) => {
                    log_line(&format!(
                        "shell add_child failed: {e}; opening fallback Muse window"
                    ));
                    let url = Url::parse(START_URL).expect("start url");
                    WebviewWindowBuilder::new(app, "fallback", WebviewUrl::External(url))
                        .title("Muse (dự phòng)")
                        .inner_size(1280.0, 860.0)
                        .center()
                        .data_directory(account_profile_dir(app.handle(), "default"))
                        .build()?;
                }
            }
            // 1.4.3: rail shell là child webview RIÊNG 64px mép
            // trái, lớp phủ che rail gốc (nội dung dịch trái dưới
            // nó). Tạo sau shell; bring_rail_front đưa lên trên
            // cùng sau mỗi lần tab nội dung mở/hiện.
            let rail_w = (RAIL_WIDTH * scale).round() as u32;
            let rail = WebviewBuilder::new("rail", WebviewUrl::App("rail.html".into()))
                .data_directory(shell_profile_dir(app.handle()))
                .profile_identifier(SHELL_PROFILE_ID);
            match window.add_child(
                rail,
                PhysicalPosition::new(0, 0),
                PhysicalSize::new(rail_w, size.height),
            ) {
                Ok(_) => log_line(&format!(
                    "rail overlay webview created width={rail_w} offset={:.0}",
                    cover_offset(app.handle())
                )),
                Err(e) => log_line(&format!("rail overlay add_child failed: {e}")),
            }
            install_fullscreen_key_hook(app.handle().clone());
            updater::start_update_loop(app.handle().clone());
            start_tag_poll(app.handle().clone());
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() != "main" {
                return;
            }
            let app = window.app_handle();
            match event {
                tauri::WindowEvent::Resized(size) => {
                    if let Some(rail) = app.get_webview("rail") {
                        let sc = window.scale_factor().unwrap_or(1.0);
                        let _ = rail.set_size(Size::Physical(PhysicalSize::new(
                            (RAIL_WIDTH * sc).round() as u32, size.height)));
                        let _ = rail.set_position(Position::Physical(PhysicalPosition::new(0, 0)));
                    }
                    if let Some(shell) = app.get_webview("shell") {
                        let _ = shell.set_size(Size::Physical(*size));
                        let _ =
                            shell.set_position(Position::Physical(PhysicalPosition::new(0, 0)));
                    }
                    if let Some(state) = app.try_state::<ShellState>() {
                        let scale = window.scale_factor().unwrap_or(1.0);
                        let rects = state.last_rects.lock().unwrap().clone();
                        let tabs = state.tabs.lock().unwrap().clone();
                        for (id, label) in &tabs {
                            if let Some(r) = rects.get(id) {
                                apply_rect(app, label, r, scale);
                            }
                        }
                    }
                    bring_rail_front(app);
                    let _ = app.emit("shell-resized", ());
                }
                tauri::WindowEvent::ScaleFactorChanged { .. } => {
                    if let Ok(size) = window.inner_size() {
                        if let Some(shell) = app.get_webview("shell") {
                            let _ = shell.set_size(Size::Physical(size));
                            let _ = shell.set_position(Position::Physical(
                                PhysicalPosition::new(0, 0),
                            ));
                        }
                    }
                    let _ = app.emit("shell-resized", ());
                }
                _ => {}
            }
        })
        .run(tauri::generate_context!())
        .unwrap_or_else(|e| log_line(&format!("run failed: {e}")));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitize_account_id_accepts_plain_ids_only() {
        assert_eq!(sanitize_account_id("account-1").unwrap(), "account-1");
        for bad in ["", "..", "../x", "a/b", "a.b", "a b"] {
            assert!(sanitize_account_id(bad).is_err(), "must reject {bad:?}");
        }
    }

    #[test]
    fn tab_label_and_parse_rev() {
        assert_eq!(tab_label("chat:main"), "tab-chat-main");
        assert_eq!(tab_label("space:thu-ky"), "tab-space-thu-ky");
        assert_eq!(parse_rev("{\"rev\":42,\"tags\":[]}"), 42);
        assert_eq!(parse_rev("{}"), 0);
    }

    #[test]
    fn sanitize_file_name_strips_paths() {
        assert_eq!(sanitize_file_name("../../etc/passwd"), "passwd");
        assert_eq!(sanitize_file_name(""), "download");
    }
}
