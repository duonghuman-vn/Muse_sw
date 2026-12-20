fn main() {
    let attributes = tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "open_tab",
            "set_layout",
            "close_tab",
            "tab_reload",
            "tab_navigate",
            "set_fullscreen",
            "set_chat_tags",
            "set_active_account",
            "log_msg",
            "rail_action",
            "rail_state",
            "take_update_toast",
        ]),
    );
    tauri_build::try_build(attributes).expect("failed to run tauri-build");
}
