fn main() {
    let path = "../../source/src/ui/modern_version.h";
    println!("cargo:rerun-if-changed={path}");
    let header = std::fs::read_to_string(path).unwrap();
    let version = header
        .lines()
        .find(|line| line.starts_with("#define ARCANUM_RENAISSANCE_VERSION "))
        .unwrap()
        .split('"')
        .nth(1)
        .unwrap();
    println!("cargo:rustc-env=RENAISSANCE_VERSION={version}");
}
