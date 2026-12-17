#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{
    net::{TcpListener, TcpStream, SocketAddr},
    process::{Child, Command, Stdio},
    sync::Mutex,
    thread,
    time::{Duration, Instant},
};
use tauri::{Manager, RunEvent, State, WebviewWindowBuilder};

struct Backend { child: Mutex<Child>, base: String }

#[tauri::command]
fn api_base(state: State<'_, Backend>) -> String { state.base.clone() }

fn free_port() -> std::io::Result<u16> {
    let listener = TcpListener::bind(("127.0.0.1", 0))?;
    Ok(listener.local_addr()?.port())
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let port = free_port()?;
            let addr = SocketAddr::from(([127, 0, 0, 1], port));
            let resource_dir = app.path().resource_dir()?;
            let executable = resource_dir.join("binaries/nq-replay-server");
            let storage = app.path().app_data_dir()?;
            std::fs::create_dir_all(&storage)?;
            let child = Command::new(executable)
                .env("NQ_HOST", "127.0.0.1")
                .env("PORT", port.to_string())
                .env("NQ_WEB_DIR", resource_dir.join("dist"))
                .env("NQ_STORAGE_DIR", storage)
                .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
                .spawn()?;
            let started = Instant::now();
            while started.elapsed() < Duration::from_secs(15) {
                if TcpStream::connect_timeout(&addr, Duration::from_millis(150)).is_ok() { break; }
                thread::sleep(Duration::from_millis(100));
            }
            if TcpStream::connect_timeout(&addr, Duration::from_millis(500)).is_err() {
                return Err("NQ Replay local backend did not start".into());
            }
            app.manage(Backend { child: Mutex::new(child), base: format!("http://127.0.0.1:{port}") });
            WebviewWindowBuilder::from_config(app.handle(), &app.config().app.windows[0])?.build()?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![api_base])
        .build(tauri::generate_context!())
        .expect("error while building NQ Replay");
    app.run(|app, event| {
            if matches!(event, RunEvent::Exit) {
                if let Some(backend) = app.try_state::<Backend>() {
                    if let Ok(mut child) = backend.child.lock() {
                        let _ = child.kill();
                        let _ = child.wait();
                    }
                }
            }
        });
}
