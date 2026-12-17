package main

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

type packPage struct {
	Open, Working, Confirm bool
	Index                  int
	ID, Command            string
	Text, Action, Language string
}

type packOption struct {
	id, title, detail, action, command string
}

func (s *packStore) language() string {
	active := s.active()
	if active == "legacy" || active == "es" {
		return "es"
	}
	if active != "" {
		return active
	}
	if s.edition != "" {
		return s.edition
	}
	return "en"
}

func (s *packStore) options() []packOption {
	lang := s.language()
	tr := func(fr, en string) string { return localized(lang, fr, en) }
	apply := tr("Choisir", "Select")
	opts := []packOption{
		{"auto", tr("Automatique", "Automatic"), tr("Suit la langue du jeu installé.", "Follow the installed game language."), apply, "select"},
		{"off", tr("Désactivé", "Disabled"), tr("Conserver les packs sur le disque.", "Keep the packs on disk."), apply, "select"},
	}
	ids := []string{}
	for _, p := range s.catalogue.Packs {
		ids = append(ids, p.Locale)
	}
	for _, name := range directoryNames(s.dir) {
		if validLocale(name) && s.release(name) == nil {
			ids = append(ids, name)
		}
	}
	for _, id := range ids {
		o := packOption{id: id, title: id}
		local, err := s.local(id)
		if err == nil {
			o.title = local.Name
			o.detail = tr("Installé", "Installed") + " " + local.Version
			if e := s.compatible(local.packMeta); e == nil {
				o.action = apply
				o.command = "select"
			} else {
				o.detail += " · " + e.Error()
			}
		} else if !os.IsNotExist(err) && exists(filepath.Join(s.dir, id)) {
			o.detail = tr("Pack invalide", "Invalid pack")
		}
		if p := s.release(id); p != nil {
			o.title = p.Name
			if o.detail != "" {
				o.detail += " · "
			}
			o.detail += tr("Disponible", "Available") + " " + p.Version
			if e := s.compatible(p.packMeta); e != nil {
				o.detail += " · " + e.Error()
			} else if err != nil {
				o.action = tr("Installer", "Install")
				o.command = "download"
			} else if newer(local.Version, p.Version) {
				// Keep the installed version selectable even when GitHub is offline.
				if o.command == "select" {
					opts = append(opts, o)
				}
				o.action = tr("Mettre à jour", "Update")
				o.command = "download"
			}
		}
		opts = append(opts, o)
	}
	for _, name := range directoryNames(s.dir) {
		if strings.EqualFold(filepath.Ext(name), ".zip") && !strings.ContainsAny(name, "\r\n") {
			opts = append(opts, packOption{name, name, tr("Archive locale", "Local archive"), tr("Importer", "Import"), "import"})
		}
	}
	return opts
}

func (a *application) packCommand(command string) {
	v := a.snapshot()
	if v.Pack.Working {
		return
	}
	if command == "close" {
		a.set(func(v *view) { v.Pack.Open = false; v.Pack.Confirm = false })
		return
	}
	if v.Offer != 0 || v.Fatal {
		return
	}
	page := v.Pack
	page.Open = true
	if command == "open" {
		page.Index = 0
	}
	if !v.Ready && !a.preview {
		a.set(func(v *view) {
			if v.Offer == 0 {
				v.Pack.Open = true
			}
		})
		return
	}
	page.Working = true
	page.Action = ""
	lang := page.Language
	if lang == "" {
		lang = a.language
	}
	page.Text = localized(lang, "Vérification des langues…", "Checking languages…")
	a.set(func(v *view) { v.Pack = page })
	go func() {
		status := ""
		defer func() {
			page.Working = false
			a.set(func(v *view) { v.Pack = page })
		}()
		s, e := openPacks(a.root, v.Installed)
		if e != nil {
			page.Text = e.Error()
			return
		}
		// Only reuse file checks within this single rendering pass.
		s.checked = make(map[string]packManifest)
		lang := s.loadLabels()
		tr := func(fr, en string) string { return localized(lang, fr, en) }
		opts := s.options()
		if command == "next" {
			page.Index++
		}
		if command == "previous" {
			page.Index--
		}
		page.Index = (page.Index + len(opts)) % len(opts)
		o := opts[page.Index]
		if command != "open" && command != "next" && command != "previous" && (page.ID != o.id || page.Command != o.command) {
			page.Confirm = false
			status = tr("Liste modifiée, choisissez à nouveau.", "List changed. Please select again.")
			command = "rescan"
		}
		confirm := page.Confirm
		page.Confirm = false
		if command == "apply" || command == "remove" || command == "refresh" {
			s.checked = nil
			if a.preview || gameRunning(a.root) {
				status = tr("Modification indisponible", "Changes unavailable")
			} else {
				switch command {
				case "refresh":
					e = s.refresh(context.Background())
				case "remove":
					if _, err := s.local(o.id); err != nil {
						status = tr("Aucun pack à retirer", "No installed pack")
					} else if !confirm {
						page.Confirm = true
						status = tr("Cliquez à nouveau sur Retirer pour confirmer.", "Click Remove again to confirm.")
					} else {
						e = s.remove(o.id)
					}
				case "apply":
					switch o.command {
					case "select":
						e = s.selectPack(o.id)
					case "download":
						e = s.download(context.Background(), o.id)
						if e == nil {
							e = s.selectPack(o.id)
						}
					case "import":
						var data []byte
						data, e = regularPackFile(filepath.Join(s.dir, o.id), packLimit)
						if e == nil {
							e = s.install(data, nil)
						}
						if e == nil {
							status = tr("Importé. Choisissez la langue pour l’activer.", "Imported. Select the language to activate it.")
						}
					default:
						status = tr("Indisponible", "Unavailable")
					}
					if e == nil && o.id == "es" && s.legacyDir != "" {
						if err := s.migrateSpanish(context.Background(), a.root); err != nil {
							a.record(fmt.Errorf("Spanish cleanup: %w", err))
						}
					}
				}
				if e != nil {
					a.record(fmt.Errorf("language pack: %w", e))
					status = tr("Échec", "Failed") + ": " + e.Error()
				} else if status == "" {
					status = tr("Terminé", "Done")
				}
			}
			s.checked = make(map[string]packManifest)
			lang = s.loadLabels()
			opts = s.options()
			page.Index = 0
			for i, opt := range opts {
				if opt.id == o.id {
					page.Index = i
					break
				}
			}
			o = opts[page.Index]
		}
		page.ID, page.Command = o.id, o.command
		page.Language = s.language()
		lang = page.Language
		page.Action = o.action
		if page.Action == "" {
			page.Action = "—"
		}
		mode := s.choice()
		if _, ok := os.LookupEnv("ARCANUM_UI_LANGUAGE"); ok {
			mode = "ARCANUM_UI_LANGUAGE"
		}
		page.Text = fmt.Sprintf("%d / %d    %s    ·    %s: %s (%s)\r\n%s\r\n%s\r\n%s", page.Index+1, len(opts), o.title, tr("Actif", "Active"), s.activeLabel(), mode, o.detail,
			tr("Import ZIP : déposez le fichier dans modern-ui/language-packs/", "ZIP import: place the file in modern-ui/language-packs/"), status)
	}()
}

func (s *packStore) activeLabel() string {
	if l := s.active(); l != "" && l != "legacy" {
		return l
	}
	return s.language()
}

func (a *application) migrateSpanish(ctx context.Context) {
	s, e := openPacks(a.root, a.snapshot().Installed)
	if e != nil {
		return
	}
	if e = s.migrateSpanish(ctx, a.root); e != nil {
		a.record(fmt.Errorf("Spanish migration: %w", e))
	}
}
