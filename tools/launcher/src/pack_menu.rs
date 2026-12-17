use super::*;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct PackPage {
    pub open: bool,
    pub working: bool,
    pub confirm: bool,
    pub index: usize,
    pub id: String,
    pub command: String,
    pub text: String,
    pub action: String,
    pub language: String,
}

#[derive(Clone, Default)]
pub(super) struct Entry {
    id: String,
    title: String,
    detail: String,
    action: String,
    pub command: &'static str,
}

impl Store {
    pub(super) fn options(&self) -> Vec<Entry> {
        let lang = self.language();
        let tr = |fr: &str, en: &str| localized(&lang, fr, en);
        let select = tr("Choisir", "Select");
        let mut options = vec![
            Entry {
                id: "auto".into(),
                title: tr("Automatique", "Automatic"),
                detail: tr(
                    "Suit la langue du jeu installé.",
                    "Follow the installed game language.",
                ),
                action: select.clone(),
                command: "select",
            },
            Entry {
                id: "off".into(),
                title: tr("Désactivé", "Disabled"),
                detail: tr(
                    "Conserver les packs sur le disque.",
                    "Keep the packs on disk.",
                ),
                action: select.clone(),
                command: "select",
            },
        ];
        let files = names(&self.dir);
        let published = self.catalogue.packs.iter().map(|p| &p.meta.locale);
        let local = files
            .iter()
            .filter(|id| valid_locale(id) && self.release(id).is_none());
        for id in published.chain(local) {
            let mut item = Entry {
                id: id.clone(),
                title: id.clone(),
                ..Entry::default()
            };
            let installed = self.local(id);
            if let Ok(pack) = &installed {
                item.title = pack.meta.name.clone();
                item.detail = format!("{} {}", tr("Installé", "Installed"), pack.meta.version);
                if let Err(e) = self.compatible(&pack.meta) {
                    item.detail += &format!(" · {e}");
                } else {
                    item.action = select.clone();
                    item.command = "select";
                }
            } else if !installed.as_ref().is_err_and(|e| {
                e.downcast_ref::<io::Error>()
                    .is_some_and(|e| e.kind() == io::ErrorKind::NotFound)
            }) && self.dir.join(id).exists()
            {
                item.detail = tr("Pack invalide", "Invalid pack");
            }
            if let Some(p) = self.release(id) {
                item.title = p.meta.name.clone();
                if !item.detail.is_empty() {
                    item.detail += " · ";
                }
                item.detail += &format!("{} {}", tr("Disponible", "Available"), p.meta.version);
                if let Err(e) = self.compatible(&p.meta) {
                    item.detail += &format!(" · {e}");
                } else if let Ok(pack) = installed {
                    if newer(&pack.meta.version, &p.meta.version) {
                        // Keep the installed version selectable offline.
                        if item.command == "select" {
                            options.push(item.clone());
                        }
                        item.action = tr("Mettre à jour", "Update");
                        item.command = "download";
                    }
                } else {
                    item.action = tr("Installer", "Install");
                    item.command = "download";
                }
            }
            options.push(item);
        }
        for file in files {
            if file.to_ascii_lowercase().ends_with(".zip") && !file.contains(['\r', '\n']) {
                options.push(Entry {
                    id: file.clone(),
                    title: file,
                    detail: tr("Archive locale", "Local archive"),
                    action: tr("Importer", "Import"),
                    command: "import",
                });
            }
        }
        options
    }
}

impl App {
    pub fn pack_command(self: &Arc<Self>, cmd: &str) {
        // The UI can open Languages just as startup finishes. Claim the
        // worker in the same critical section that checks readiness.
        let mut start = None;
        self.set(|view| {
            let page = &mut view.pack;
            if page.working {
                return;
            }
            if cmd == "close" {
                page.open = false;
                page.confirm = false;
                return;
            }
            if view.phase.offer().is_some() || view.phase.fatal() {
                return;
            }
            page.open = true;
            if !view.ready && !self.preview {
                return;
            }
            page.working = true;
            page.action.clear();
            if cmd == "open" {
                page.index = 0;
            }
            let lang = if page.language.is_empty() {
                &self.language
            } else {
                &page.language
            };
            page.text = localized(lang, "Vérification des langues…", "Checking languages…");
            start = Some((page.clone(), view.installed.clone()));
        });
        let Some((mut page, engine)) = start else {
            return;
        };
        let app = self.clone();
        let command = cmd.to_owned();
        std::thread::spawn(move || {
            match Store::open(&app.root, &engine) {
                Ok(mut store) => page.render(&app, &mut store, &command),
                Err(err) => page.text = err.to_string(),
            }
            page.working = false;
            app.set(|v| v.pack = page);
        });
    }
}

impl PackPage {
    fn render(&mut self, app: &App, s: &mut Store, cmd: &str) {
        s.cache();
        let lang = s.load_labels();
        let mut options = s.options();
        let len = options.len();
        self.index = match cmd {
            "next" => self.index + 1,
            "previous" => self.index + len - 1,
            _ => self.index,
        } % len;
        let item = &options[self.index];
        let mut status = String::new();
        let confirmed = std::mem::take(&mut self.confirm);
        if !matches!(cmd, "open" | "next" | "previous")
            && (self.id != item.id || self.command != item.command)
        {
            status = localized(
                &lang,
                "Liste modifiée, choisissez à nouveau.",
                "List changed. Please select again.",
            );
        } else if matches!(cmd, "apply" | "remove" | "refresh") {
            s.checked = None;
            status = if app.preview || game_running(&s.root) {
                localized(&lang, "Modification indisponible", "Changes unavailable")
            } else {
                self.language = lang.clone();
                self.change(app, s, item, cmd, confirmed)
                    .unwrap_or_else(|e| {
                        app.record(format!("language pack: {e:#}"));
                        format!("{}: {e:#}", localized(&lang, "Échec", "Failed"))
                    })
            };
            s.cache();
            s.load_labels();
            let updated = s.options();
            self.index = updated
                .iter()
                .position(|o| o.id == item.id)
                .unwrap_or_default();
            options = updated;
        }
        let item = &options[self.index];
        self.id = item.id.clone();
        self.command = item.command.to_owned();
        self.language = s.language();
        self.action = if item.action.is_empty() {
            "—".into()
        } else {
            item.action.clone()
        };
        let mode = if s.language_override.is_some() {
            LANGUAGE.into()
        } else {
            s.choice()
        };
        let active = localized(&self.language, "Actif", "Active");
        let hint = localized(
            &self.language,
            "Import ZIP : déposez le fichier dans modern-ui/language-packs/",
            "ZIP import: place the file in modern-ui/language-packs/",
        );
        self.text = format!(
            "{} / {}    {}    ·    {active}: {} ({mode})\r\n{}\r\n{hint}\r\n{status}",
            self.index + 1,
            options.len(),
            item.title,
            self.language,
            item.detail
        );
    }

    fn change(
        &mut self,
        app: &App,
        s: &mut Store,
        item: &Entry,
        cmd: &str,
        confirmed: bool,
    ) -> Result<String> {
        let tr = |fr: &str, en: &str| localized(&self.language, fr, en);
        let id = &item.id;
        match cmd {
            "refresh" => s.refresh(10, &|| false)?,
            "remove" => {
                if s.local(id).is_err() {
                    return Ok(tr("Aucun pack à retirer", "No installed pack"));
                }
                if !confirmed {
                    self.confirm = true;
                    return Ok(tr(
                        "Cliquez à nouveau sur Retirer pour confirmer.",
                        "Click Remove again to confirm.",
                    ));
                }
                s.remove(id)?;
            }
            _ => {
                match item.command {
                    "select" => s.select(id)?,
                    "download" => {
                        s.download(id, &|| false)?;
                        s.select(id)?;
                    }
                    "import" => {
                        let data = regular(&s.dir.join(id), PACK_LIMIT)?;
                        s.install(&data, None)?;
                        return Ok(tr(
                            "Importé. Choisissez la langue pour l’activer.",
                            "Imported. Select the language to activate it.",
                        ));
                    }
                    _ => return Ok(tr("Indisponible", "Unavailable")),
                }
                if id == "es" && s.legacy_marker {
                    if let Err(e) = s.migrate_spanish(&|| false) {
                        app.record(format!("Spanish cleanup: {e:#}"));
                    }
                }
            }
        }
        Ok(tr("Terminé", "Done"))
    }
}
