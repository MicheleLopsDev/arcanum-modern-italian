package main

import (
	"archive/zip"
	"bytes"
	"compress/gzip"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"time"
)

// Clan DLAN / L@Zar0 V3 for UAP 091225. Retrieve the original distribution
// only after consent. Neither the old installer nor its scripts are executed.
const v3Page = "https://www.mediafire.com/file/u1tj13ftm347o04/Traduccion_ArcanumV3_UAPv91225.rar/file"

var v3RAR = backupEntry{41526922, "c0235c46bca961920da0937ed464eb566641001dc2d000de46068cb7179059ad"}
var v3EXE = backupEntry{44097394, "0bfae4def08503d411b196b8e936e5f94e2c18335862355e788a96e34bfa743a"}
var v3Link = regexp.MustCompile("https://download[0-9]+\\.mediafire\\.com/[^\"<> ]+/Traduccion_ArcanumV3_UAPv91225\\.rar")
var v3Host = regexp.MustCompile("^(www|download[0-9]+)\\.mediafire\\.com$")

func fetchV3(path string) error {
	client := http.Client{Timeout: 2 * time.Minute, CheckRedirect: func(req *http.Request, via []*http.Request) error {
		if len(via) > 3 || req.URL.Scheme != "https" || !v3Host.MatchString(req.URL.Host) || req.URL.User != nil {
			return fmt.Errorf("untrusted V3 redirect")
		}
		return nil
	}}
	var err error
	for attempt := 0; attempt < 2; attempt++ {
		if err = downloadV3(&client, path); err == nil {
			return nil
		}
		os.Remove(path)
	}
	return err
}

func downloadV3(client *http.Client, path string) error {
	page, err := client.Get(v3Page)
	if err != nil {
		return err
	}
	defer page.Body.Close()
	html, err := io.ReadAll(io.LimitReader(page.Body, 2<<20))
	link := v3Link.Find(html)
	if err != nil || page.StatusCode != 200 || link == nil {
		return fmt.Errorf("Clan DLAN V3 link unavailable (%d)", page.StatusCode)
	}
	resp, err := client.Get(string(link))
	if err != nil {
		return fmt.Errorf("Clan DLAN V3 connection failed")
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("Clan DLAN V3 download: HTTP %d", resp.StatusCode)
	}
	file, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	_, err = io.Copy(file, io.LimitReader(resp.Body, v3RAR.Size+1))
	if closeErr := file.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	return verify(path, v3RAR)
}

func spanishSources(dir, seven, rar string) ([]*datArchive, error) {
	progress("clandlan", 0)
	if rar == "" {
		rar = filepath.Join(dir, "v3.rar")
		if err := fetchV3(rar); err != nil {
			return nil, err
		}
	} else if err := verify(rar, v3RAR); err != nil {
		return nil, err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	exe := filepath.Join(dir, "v3.bin")
	out, err := os.Create(exe)
	if err != nil {
		return nil, err
	}
	cmd := exec.CommandContext(ctx, seven, "e", "-so", rar, "*.exe")
	cmd.Stdout = out
	cmd.Stderr = os.Stderr
	err = cmd.Run()
	if e := out.Close(); err == nil {
		err = e
	}
	if err != nil {
		return nil, err
	}
	if err = verify(exe, v3EXE); err != nil {
		return nil, err
	}
	f, err := os.Open(exe)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	const offset = 982847
	size := v3EXE.Size - offset - 4
	z, err := zip.NewReader(io.NewSectionReader(f, offset, size), size)
	if err != nil {
		return nil, err
	}
	var archives []*datArchive
	for _, name := range []string{"Arcanum5.dat", "Arcanum6.dat", "Arcanum7.dat", "modules/Arcanum.PATCH1", "modules/Arcanum.PATCH5"} {
		src, e := z.Open(name)
		if e != nil {
			return nil, e
		}
		raw, e := io.ReadAll(io.LimitReader(src, 16<<20))
		src.Close()
		if e != nil {
			return nil, e
		}
		path := filepath.Join(dir, filepath.Base(name))
		if e = os.WriteFile(path, raw, 0600); e != nil {
			return nil, e
		}
		archive, e := openDAT(path)
		if e != nil {
			return nil, e
		}
		archives = append(archives, archive)
	}
	progress("clandlan", 100)
	return archives, nil
}

func buildSpanish(base *hotfixBase, stage, seven, rar string) error {
	for _, name := range []string{"Arcanum8.dat", "Arcanum.PATCH8"} {
		if err := base.archive(filepath.Join(base.destination, name)); err != nil {
			return err
		}
	}
	sources, err := spanishSources(stage, seven, rar)
	if err != nil {
		return err
	}
	packed, err := assets.ReadFile("data/spanish-plan.json.gz")
	if err != nil {
		return err
	}
	reader, err := gzip.NewReader(bytes.NewReader(packed))
	if err != nil {
		return err
	}
	defer reader.Close()
	var plan translationPlan
	if err = json.NewDecoder(reader).Decode(&plan); err != nil {
		return err
	}
	read := func(name string) ([]byte, error) { return readResource(sources, name) }
	files := map[string]map[string][]byte{"global": {}, "module": {}}
	for i, item := range plan.Files {
		if i%10 == 0 {
			progress("spanish", i*100/len(plan.Files))
		}
		raw, e := base.read(item.Path)
		if e != nil {
			return fmt.Errorf("%s: %w", item.Path, e)
		}
		translated, e := localize(raw, item, read)
		if e != nil {
			return e
		}
		files[item.Scope][item.Path] = translated
		// Prototype rules still use the original English identifiers.
		if item.Path == "mes/stat.mes" || item.Path == "mes/spell.mes" {
			files["global"]["rules/"+filepath.Base(item.Path)] = raw
		}
	}
	dest := filepath.Join(stage, "spanish")
	if err = os.Mkdir(dest, 0700); err != nil {
		return err
	}
	for scope, resources := range files {
		if err = writeDAT(filepath.Join(dest, scope+".dat"), resources); err != nil {
			return err
		}
	}
	progress("spanish", 100)
	return os.WriteFile(filepath.Join(dest, "ready"), []byte("v3-1.2.0-es-1\n"), 0600)
}

func addSpanish(game, seven, rar string, c catalog) error {
	base, err := inspectHotfixBase(game, "", "", c)
	if err != nil {
		return err
	}
	h, err := loadHotfixCatalog()
	if err != nil {
		return err
	}
	dest := filepath.Join(base.destination, "spanish")
	if base.overlay == "" || base.language != "en" || !hotfixReady(base, h) {
		return fmt.Errorf("requires English Renaissance UAP with Hotfixes 1.2.0")
	}
	if _, err = os.Lstat(dest); !os.IsNotExist(err) {
		return fmt.Errorf("Spanish folder already exists")
	}
	stage, err := os.MkdirTemp(work, "stage-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)
	if err = buildSpanish(base, stage, seven, rar); err != nil {
		return err
	}
	progress("backup", 0)
	backup, err := backupSavesWithInstructions(game, "Cierra Arcanum y conserva las partidas recientes aparte. Cambia el nombre de modern-ui/uap-en/active/hotfix/spanish y restaura los archivos en sus rutas originales.\n")
	if err != nil {
		return err
	}
	fmt.Println("Verified save backup:", backup)
	if err = os.Rename(filepath.Join(stage, "spanish"), dest); err != nil {
		return err
	}
	progress("ready", 100)
	return nil
}
