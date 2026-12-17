//! Only substitute verified text fields. Work in bytes throughout so that
//! whitespace, dialogue logic and untouched CP1252 characters survive intact.
use crate::archive::{archive_set, find_case, optional_case, read_resource, write_dat, Archive};
use anyhow::{bail, ensure, Context, Result};
use encoding_rs::WINDOWS_1252;
use flate2::read::GzDecoder;
use regex::bytes::Regex;
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap};
use std::ops::Range;
use std::path::Path;
use std::sync::LazyLock;

#[derive(Deserialize)]
struct Action {
    id: i64,
    column: usize,
    #[serde(default)]
    source: String,
    #[serde(default)]
    source_id: i64,
    #[serde(default)]
    source_column: usize,
    text: Option<String>,
    #[serde(default)]
    replace: Vec<[String; 2]>,
}

#[derive(Deserialize)]
pub struct Translation {
    scope: String,
    pub path: String,
    sha256: String,
    columns: usize,
    actions: Vec<Action>,
}

#[derive(Deserialize)]
struct Plan {
    version: usize,
    files: Vec<Translation>,
}

pub fn load_plan(bytes: &[u8]) -> Result<Vec<Translation>> {
    let plan: Plan = serde_json::from_reader(GzDecoder::new(bytes))?;
    ensure!(plan.version == 1, "unsupported translation plan");
    Ok(plan.files)
}

struct Row {
    id: i64,
    fields: Vec<Range<usize>>,
}

fn pattern(columns: usize) -> Regex {
    let cell = r"\{([^}]*)\}";
    Regex::new(&format!(r"(?m-u)^\s*{}", vec![cell; columns].join(r"\s*"))).unwrap()
}

fn rows(data: &[u8], columns: usize) -> impl Iterator<Item = Row> + '_ {
    static MES: LazyLock<Regex> = LazyLock::new(|| pattern(2));
    static DLG: LazyLock<Regex> = LazyLock::new(|| pattern(7));
    let regex = if columns == 7 { &DLG } else { &MES };
    regex.captures_iter(data).filter_map(|m| {
        let id = std::str::from_utf8(&m[1]).ok()?.trim().parse().ok()?;
        let fields = m
            .iter()
            .skip(1)
            .map(|field| field.unwrap().range())
            .collect();
        Some(Row { id, fields })
    })
}

pub fn english_interface(data: &[u8]) -> bool {
    rows(data, 2).any(|r| r.id == 0 && data[r.fields[1].clone()].trim_ascii() == b"Level")
}

fn encode_game(text: &str) -> Result<Vec<u8>> {
    let (encoded, _, errors) = WINDOWS_1252.encode(text);
    ensure!(!errors, "unsupported game character");
    Ok(encoded.into_owned())
}

fn replace(value: &[u8], from: &[u8], to: &[u8]) -> Result<Vec<u8>> {
    ensure!(!from.is_empty(), "empty replacement target");
    let mut result = Vec::new();
    let mut remaining = value;
    while let Some(i) = remaining.windows(from.len()).position(|v| v == from) {
        result.extend(&remaining[..i]);
        result.extend(to);
        remaining = &remaining[i + from.len()..];
    }
    ensure!(remaining.len() != value.len(), "missing French replacement");
    result.extend(remaining);
    Ok(result)
}

struct Reference {
    data: Vec<u8>,
    records: HashMap<i64, Vec<Range<usize>>>,
}

pub fn localize(
    data: &[u8],
    plan: &Translation,
    read: impl Fn(&str) -> Result<Vec<u8>>,
) -> Result<Vec<u8>> {
    let path = &plan.path;
    ensure!(
        hex::encode(Sha256::digest(data)) == plan.sha256,
        "unexpected UAP resource: {path}"
    );
    ensure!(
        matches!(plan.columns, 2 | 7),
        "unsupported translation format"
    );
    let mut actions = HashMap::new();
    for a in &plan.actions {
        ensure!(
            actions.insert((a.id, a.column), a).is_none(),
            "duplicate translation action"
        );
    }
    let mut cache = HashMap::new();
    let mut result = Vec::new();
    let mut at = 0;
    let mut applied = 0;
    for row in rows(data, plan.columns) {
        let id = row.id;
        for (col, span) in row.fields.iter().enumerate().skip(1) {
            let Some(a) = actions.get(&(id, col)) else {
                continue;
            };
            if plan.columns == 7 {
                let condition = data[row.fields[3].clone()].trim_ascii();
                ensure!(
                    col == 1 || (col == 2 && (condition.is_empty() || condition == b"0")),
                    "translation touches dialog logic: {path}:{id}"
                );
            }
            let mut value = if let Some(text) = &a.text {
                encode_game(text)?
            } else {
                let source = a.source.as_str();
                if let std::collections::hash_map::Entry::Vacant(slot) = cache.entry(source) {
                    let data = read(source)?;
                    let cols = if source.ends_with(".dlg") { 7 } else { 2 };
                    let records = rows(&data, cols).map(|row| (row.id, row.fields)).collect();
                    slot.insert(Reference { data, records });
                }
                let cached = &cache[source];
                let field = cached
                    .records
                    .get(&a.source_id)
                    .and_then(|row| row.get(a.source_column))
                    .filter(|_| a.source_column != 0)
                    .with_context(|| {
                        format!("missing translation reference: {source}:{}", a.source_id)
                    })?;
                cached.data[field.clone()].to_owned()
            };
            ensure!(
                !value.trim_ascii().is_empty(),
                "empty translation: {path}:{id}"
            );
            if path == "mes/gamearea.mes" {
                let original = &data[span.clone()];
                let slash = |s: &[u8]| {
                    s.iter()
                        .position(|&b| b == b'/')
                        .with_context(|| format!("invalid area record: {id}"))
                };
                value = [&original[..slash(original)?], &value[slash(&value)?..]].concat();
            }
            for [from, to] in &a.replace {
                value = replace(&value, &encode_game(from)?, &encode_game(to)?)
                    .with_context(|| format!("{path}:{id}"))?;
            }
            ensure!(
                !value.contains(&b'{') && !value.contains(&b'}'),
                "invalid translation braces"
            );
            result.extend(&data[at..span.start]);
            result.extend(value);
            at = span.end;
            applied += 1;
        }
    }
    ensure!(
        applied == actions.len(),
        "unapplied translation actions: {path}"
    );
    result.extend(&data[at..]);
    Ok(result)
}

pub fn build_french(game: &Path, extracted: &Path, output: &Path) -> Result<()> {
    let plan = load_plan(include_bytes!("../data/plan.json.gz"))?;
    let mut originals = archive_set(game)?;
    let modules = find_case(game, "modules")?;
    for name in ["Arcanum.dat", "Arcanum.patch0"] {
        if let Some(path) = optional_case(&modules, name)? {
            originals.push(Archive::open(path)?);
        }
    }
    let base = [
        Archive::open(find_case(extracted, "Arcanum5.dat")?)?,
        Archive::open(find_case(extracted, "ArcanumXRaces.dat")?)?,
    ];
    let module = [Archive::open(find_case(
        extracted,
        "modules/Arcanum.patch1",
    )?)?];
    let mut global_files = BTreeMap::new();
    let mut module_files = BTreeMap::new();
    for file in plan {
        let (source, files) = match file.scope.as_str() {
            "module" => (module.as_slice(), &mut module_files),
            "global" => (base.as_slice(), &mut global_files),
            _ => bail!("unknown translation scope"),
        };
        let raw = read_resource(source, &file.path)?;
        let translated = localize(&raw, &file, |name| read_resource(&originals, name))?;
        files.insert(file.path, translated);
    }
    write_dat(&output.join("french-global.dat"), &global_files)?;
    write_dat(&output.join("french-module.dat"), &module_files)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn embedded_plans_are_complete() -> Result<()> {
        assert_eq!(
            load_plan(include_bytes!("../data/plan.json.gz"))?.len(),
            339
        );
        assert_eq!(
            load_plan(include_bytes!("../data/hotfix-plan.json.gz"))?.len(),
            28
        );
        Ok(())
    }

    #[test]
    fn preserves_dialogue_logic() -> Result<()> {
        let raw=b"{10}{English}{Female}{}{ra9, gf13 0}{22}{gf13 1}\r\n{11}{Response}{1}{5}{ra10}{0}{}\r\n";
        let fr = b"{10}{Fran\xe7ais}{F\xe9minin}{}{old}{0}{old}\n";
        let mut plan: Translation = serde_json::from_value(json!({
            "scope":"module","path":"dlg/test.dlg","sha256":hex::encode(Sha256::digest(raw)),
            "columns":7,"actions":[
                {"id":10,"column":1,"source":"test.dlg","source_id":10,"source_column":1},
                {"id":10,"column":2,"source":"test.dlg","source_id":10,"source_column":2},
                {"id":11,"column":1,"text":"Réponse"}
            ]
        }))?;
        let out = localize(raw, &plan, |_| Ok(fr.to_vec()))?;
        assert_eq!(out,b"{10}{Fran\xe7ais}{F\xe9minin}{}{ra9, gf13 0}{22}{gf13 1}\r\n{11}{R\xe9ponse}{1}{5}{ra10}{0}{}\r\n");
        plan.actions.push(serde_json::from_value(
            json!({"id":11,"column":2,"text":"Réponse"}),
        )?);
        assert!(localize(raw, &plan, |_| Ok(fr.to_vec())).is_err());
        Ok(())
    }

    #[test]
    fn indented_dialogue_rows() {
        let data = b"{1}{Hello}{}{0}{}{0}{}\r\n  {2}{Next}{}{0}{}{0}{}\r\n\t{3}{Last}{}{0}{}{0}{}";
        assert_eq!(rows(data, 7).map(|r| r.id).collect::<Vec<_>>(), [1, 2, 3]);
    }

    #[test]
    fn area_coordinates_remain_uap() -> Result<()> {
        let raw = b"{21}{62182,65662, 0, 0 /Tarant/City}";
        let french = b"{21}{62243,65664, 0, 0 /Tarante/Ville}";
        let plan: Translation = serde_json::from_value(json!({
            "scope":"module","path":"mes/gamearea.mes","sha256":hex::encode(Sha256::digest(raw)),
            "columns":2,"actions":[{"id":21,"column":1,"source":"mes/gamearea.mes","source_id":21,"source_column":1}]
        }))?;
        assert_eq!(
            localize(raw, &plan, |_| Ok(french.to_vec()))?,
            b"{21}{62182,65662, 0, 0 /Tarante/Ville}"
        );
        Ok(())
    }

    #[test]
    fn encoding_and_substitution_are_strict() -> Result<()> {
        assert_eq!(encode_game("œuvre • 10 €")?, b"\x9cuvre \x95 10 \x80");
        assert!(encode_game("猫").is_err());
        assert_eq!(replace(b"aabbba", b"a", b"aa")?, b"aaaabbbaa");
        assert!(replace(b"a", b"x", b"y").is_err());
        Ok(())
    }
}
