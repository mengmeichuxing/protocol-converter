use serde::Serialize;
use serde_json::Value;
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{SystemTime, UNIX_EPOCH};
use tauri::{path::BaseDirectory, AppHandle, Manager};

const SIDECAR_RESOURCE_PATH: &str = "sidecar/protocol-bridge.exe";

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct WorkspacePreviewPaths {
    protocol_dir: String,
    output_dir: String,
}

fn frontend_root() -> Option<PathBuf> {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(env!("CARGO_MANIFEST_DIR")));

    root.exists().then_some(root)
}

fn project_root() -> Option<PathBuf> {
    let root = frontend_root()?
        .parent()
        .map(PathBuf::from)
        .unwrap_or_else(|| frontend_root().unwrap_or_else(|| PathBuf::from(".")));

    root.exists().then_some(root)
}

fn bridge_script_path() -> Option<PathBuf> {
    let path = project_root()?.join("desktop_bridge.py");
    path.is_file().then_some(path)
}

fn python_candidates(project_root: &Path) -> Vec<PathBuf> {
    let mut candidates = Vec::new();

    #[cfg(target_os = "windows")]
    {
        candidates.push(
            project_root
                .join(".venv")
                .join("Scripts")
                .join("python.exe"),
        );
        candidates.push(PathBuf::from("python"));
    }

    #[cfg(not(target_os = "windows"))]
    {
        candidates.push(project_root.join(".venv").join("bin").join("python"));
        candidates.push(PathBuf::from("python3"));
        candidates.push(PathBuf::from("python"));
    }

    candidates
}

fn run_python_bridge(command_name: &str, payload: Value) -> Result<Value, String> {
    let root = project_root().ok_or_else(|| "当前环境不存在源码项目目录。".to_string())?;
    let bridge_script =
        bridge_script_path().ok_or_else(|| "找不到 Python 桥接脚本。".to_string())?;

    let payload_text =
        serde_json::to_string(&payload).map_err(|error| format!("序列化请求失败: {error}"))?;
    let mut launch_errors = Vec::new();

    for python_path in python_candidates(&root) {
        let mut child = match Command::new(&python_path)
            .current_dir(&root)
            .arg(&bridge_script)
            .arg(command_name)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
        {
            Ok(child) => child,
            Err(error) => {
                launch_errors.push(format!("{}: {}", python_path.display(), error));
                continue;
            }
        };

        if let Some(stdin) = child.stdin.as_mut() {
            stdin
                .write_all(payload_text.as_bytes())
                .map_err(|error| format!("写入 Python 请求失败: {error}"))?;
        }

        let output = child
            .wait_with_output()
            .map_err(|error| format!("等待 Python 结果失败: {error}"))?;

        if !output.status.success() {
            let stderr_text = String::from_utf8_lossy(&output.stderr).trim().to_string();
            let stdout_text = String::from_utf8_lossy(&output.stdout).trim().to_string();
            let message = if !stderr_text.is_empty() {
                stderr_text
            } else if !stdout_text.is_empty() {
                stdout_text
            } else {
                format!("Python 进程退出码: {:?}", output.status.code())
            };
            return Err(message);
        }

        let stdout_text = String::from_utf8_lossy(&output.stdout).trim().to_string();
        if stdout_text.is_empty() {
            return Ok(Value::Null);
        }

        return serde_json::from_str(&stdout_text)
            .map_err(|error| format!("解析 Python 返回失败: {error}\n原始输出: {stdout_text}"));
    }

    Err(format!(
        "未找到可用的 Python 解释器。尝试过: {}",
        launch_errors.join(" | ")
    ))
}

fn bundled_sidecar_path(app: &AppHandle) -> Option<PathBuf> {
    let path = app
        .path()
        .resolve(SIDECAR_RESOURCE_PATH, BaseDirectory::Resource)
        .ok()?;

    path.is_file().then_some(path)
}

fn default_workspace_dir(app: &AppHandle) -> PathBuf {
    if let Some(root) = project_root().filter(|root| root.join("desktop_bridge.py").is_file()) {
        return root;
    }

    if let Ok(path) = app.path().desktop_dir() {
        return path;
    }

    if let Ok(path) = app.path().document_dir() {
        return path;
    }

    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn temp_json_path(prefix: &str) -> PathBuf {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();

    std::env::temp_dir().join(format!("{prefix}-{}-{nanos}.json", std::process::id()))
}

fn cleanup_temp_files(paths: &[&Path]) {
    for path in paths {
        let _ = fs::remove_file(path);
    }
}

fn run_packaged_sidecar(app: &AppHandle, command_name: &str, payload: Value) -> Result<Value, String> {
    let sidecar_path = bundled_sidecar_path(app)
        .ok_or_else(|| format!("找不到内置转换引擎: {SIDECAR_RESOURCE_PATH}"))?;
    let payload_path = temp_json_path("protocol-bridge-payload");
    let result_path = temp_json_path("protocol-bridge-result");
    let payload_text =
        serde_json::to_string(&payload).map_err(|error| format!("序列化请求失败: {error}"))?;

    fs::write(&payload_path, payload_text)
        .map_err(|error| format!("写入 sidecar 请求失败: {error}"))?;

    let mut command = Command::new(&sidecar_path);
    command
        .arg(command_name)
        .arg("--payload-file")
        .arg(&payload_path)
        .arg("--result-file")
        .arg(&result_path)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;

        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    let output = command
        .output()
        .map_err(|error| format!("启动内置转换引擎失败: {error}"))?;

    let stdout_text = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let stderr_text = String::from_utf8_lossy(&output.stderr).trim().to_string();

    if !output.status.success() {
        cleanup_temp_files(&[payload_path.as_path(), result_path.as_path()]);
        return Err(if !stderr_text.is_empty() {
            stderr_text
        } else if !stdout_text.is_empty() {
            stdout_text
        } else {
            format!("内置转换引擎退出码: {:?}", output.status.code())
        });
    }

    let result_text = match fs::read_to_string(&result_path) {
        Ok(text) => text,
        Err(_error) if !stdout_text.is_empty() => stdout_text.clone(),
        Err(error) => {
            cleanup_temp_files(&[payload_path.as_path(), result_path.as_path()]);
            return Err(format!("读取内置转换结果失败: {error}"));
        }
    };

    cleanup_temp_files(&[payload_path.as_path(), result_path.as_path()]);

    let trimmed = result_text.trim();
    if trimmed.is_empty() {
        return Ok(Value::Null);
    }

    serde_json::from_str(trimmed)
        .map_err(|error| format!("解析内置转换结果失败: {error}\n原始输出: {trimmed}"))
}

#[tauri::command]
fn workspace_preview_paths(app: AppHandle) -> WorkspacePreviewPaths {
    let root = default_workspace_dir(&app);

    WorkspacePreviewPaths {
        protocol_dir: root.to_string_lossy().into_owned(),
        output_dir: root.to_string_lossy().into_owned(),
    }
}

#[tauri::command]
fn run_bridge_command(app: AppHandle, command_name: String, payload: Value) -> Result<Value, String> {
    if bundled_sidecar_path(&app).is_some() {
        return run_packaged_sidecar(&app, &command_name, payload);
    }

    run_python_bridge(&command_name, payload)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            workspace_preview_paths,
            run_bridge_command
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
