fn node_check(home: &std::path::Path) -> std::process::Output {
    let module: toml::Value = toml::from_str(include_str!(
        "../environments/host/modules/node/module.toml"
    ))
    .unwrap();
    let check = module["operations"].as_array().unwrap().last().unwrap()["check"]
        .as_str()
        .unwrap();
    let module_dir = tempfile::tempdir().unwrap();
    let files_dir = module_dir.path().join("files");
    std::fs::create_dir(&files_dir).unwrap();
    let loader = include_str!("../environments/host/modules/node/files/load-nvm.sh")
        .replace("/usr/share/nvm/nvm.sh", "files/system-nvm.sh");
    std::fs::write(files_dir.join("load-nvm.sh"), loader).unwrap();
    std::process::Command::new("bash")
        .args(["--noprofile", "--norc", "-c", check])
        .current_dir(module_dir.path())
        .env("HOME", home)
        .env_remove("BASH_ENV")
        .output()
        .unwrap()
}

#[test]
fn node_check_distinguishes_missing_default_from_nvm_errors() {
    let home = tempfile::tempdir().unwrap();
    let nvm_dir = home.path().join(".nvm");
    std::fs::create_dir(&nvm_dir).unwrap();

    // nvm which returns 1 for a missing alias or an uninstalled Node;
    // other failures (for example, an alias loop) must remain errors.
    for (nvm_status, expected) in [(1, 1), (3, 2), (8, 2), (127, 2)] {
        std::fs::write(
            nvm_dir.join("nvm.sh"),
            format!("nvm() {{ return {nvm_status}; }}\n"),
        )
        .unwrap();
        assert_eq!(node_check(home.path()).status.code(), Some(expected));
    }

    // Resolving Node is insufficient if npm is missing.
    std::fs::write(
        nvm_dir.join("nvm.sh"),
        "nvm() { printf '%s/bin/node\\n' \"$NVM_DIR\"; }\n",
    )
    .unwrap();
    assert_eq!(node_check(home.path()).status.code(), Some(1));
    std::fs::create_dir(nvm_dir.join("bin")).unwrap();
    std::fs::copy("/bin/true", nvm_dir.join("bin/npm")).unwrap();
    assert_eq!(node_check(home.path()).status.code(), Some(0));

    std::fs::write(nvm_dir.join("nvm.sh"), "return 9\n").unwrap();
    assert_eq!(node_check(home.path()).status.code(), Some(2));
}
