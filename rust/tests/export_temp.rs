#![cfg(unix)]

use std::{
    fs,
    os::unix::fs::{PermissionsExt, symlink},
    path::{Path, PathBuf},
    process::Command,
};

struct Scratch(PathBuf);

impl Scratch {
    fn new(name: &str) -> Self {
        let dir = std::env::temp_dir().join(format!("atlas-test-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir(&dir).unwrap();
        Self(dir)
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::set_permissions(&self.0, fs::Permissions::from_mode(0o700));
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Runs `atlas serve` against an unreachable database: every run fails, the question is where.
fn serve(scratch: &Path, temp_dir: &Path) -> String {
    let config = scratch.join("atlas.toml");
    fs::write(
        &config,
        format!(
            "listen='127.0.0.1:0'\n[export]\ntemp_dir='{}'",
            temp_dir.display()
        ),
    )
    .unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_atlas"))
        .args(["serve", "--config"])
        .arg(&config)
        .env("ATLAS_DATABASE_URL", "postgresql://atlas@127.0.0.1:1/none")
        .output()
        .unwrap();
    assert!(!output.status.success());
    String::from_utf8(output.stderr).unwrap()
}

const INVALID: &str = r#"{"event":"export_temp_dir_invalid"}"#;

#[test]
fn missing_temp_dir_is_created_private() {
    let scratch = Scratch::new("create");
    let dir = scratch.0.join("export");
    let log = serve(&scratch.0, &dir);
    assert!(!log.contains(INVALID), "{log}");
    assert!(log.contains("database unavailable"), "{log}");
    let meta = fs::symlink_metadata(&dir).unwrap();
    assert!(meta.is_dir());
    assert_eq!(meta.permissions().mode() & 0o777, 0o700);
    assert!(!serve(&scratch.0, &dir).contains(INVALID));
}

#[test]
fn unsafe_temp_dirs_stop_startup() {
    let scratch = Scratch::new("unsafe");
    let file = scratch.0.join("file");
    fs::write(&file, "").unwrap();
    let private = scratch.0.join("private");
    fs::create_dir(&private).unwrap();
    fs::set_permissions(&private, fs::Permissions::from_mode(0o700)).unwrap();
    let link = scratch.0.join("link");
    symlink(&private, &link).unwrap();
    let shared = scratch.0.join("shared");
    fs::create_dir(&shared).unwrap();
    fs::set_permissions(&shared, fs::Permissions::from_mode(0o750)).unwrap();
    let orphan = scratch.0.join("missing").join("export");
    for dir in [&file, &link, &shared, &orphan] {
        let log = serve(&scratch.0, dir);
        assert!(log.contains(INVALID), "{}: {log}", dir.display());
        assert!(log.contains("startup_failed"), "{log}");
    }
    assert!(!orphan.parent().unwrap().exists());
}

#[test]
fn temp_dir_owned_by_another_user_stops_startup() {
    let scratch = Scratch::new("owner");
    let dir = scratch.0.join("foreign");
    fs::create_dir(&dir).unwrap();
    fs::set_permissions(&dir, fs::Permissions::from_mode(0o700)).unwrap();
    // Changing the owner needs root: the `rust` service runs as ATLAS_UID, so run this file
    // once with `docker compose run --user 0` to exercise it.
    if std::os::unix::fs::chown(&dir, Some(65534), None).is_err() {
        eprintln!("skipped: chown needs root");
        return;
    }
    assert!(serve(&scratch.0, &dir).contains(INVALID));
}

#[test]
fn concurrent_starts_share_a_new_temp_dir() {
    let scratch = Scratch::new("race");
    let dir = scratch.0.join("export");
    let runs: Vec<_> = (0..4)
        .map(|_| {
            let (root, dir) = (scratch.0.clone(), dir.clone());
            std::thread::spawn(move || serve(&root, &dir))
        })
        .collect();
    for run in runs {
        let log = run.join().unwrap();
        assert!(!log.contains(INVALID), "{log}");
    }
}

#[test]
fn relative_default_temp_dir_is_invalid_configuration() {
    let output = Command::new(env!("CARGO_BIN_EXE_atlas"))
        .arg("serve")
        .env("TMPDIR", "relative")
        .env("ATLAS_DATABASE_URL", "postgresql://atlas@127.0.0.1:1/none")
        .output()
        .unwrap();
    assert!(!output.status.success());
    let log = String::from_utf8(output.stderr).unwrap();
    assert!(log.contains("invalid configuration"), "{log}");
}
