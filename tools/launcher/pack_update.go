package main

import (
	"context"
	"os"
	"time"
)

// Run in the installed launcher, after UAP preparation and before loading
// translations or enabling Play. A new engine can outgrow the old pack's
// compatibility range, so consult the saved choice rather than active().
func (a *application) updateSelectedPack(ctx context.Context, s *packStore) {
	phase := a.snapshot().Phase
	if ctx.Err() != nil || (phase != "current" && phase != "updated") {
		return
	}
	if _, override := os.LookupEnv("ARCANUM_UI_LANGUAGE"); override {
		return
	}
	choice := s.choice()
	locale := choice
	if choice == "auto" && s.legacy {
		locale = "es"
	}
	if s.release(locale) == nil || gameRunning(a.root) {
		return
	}
	current, err := s.local(locale)
	if err != nil {
		return
	}

	a.phase("pack-check")
	defer a.phase(phase)
	started := time.Now()
	// A release ships with a pinned catalogue. If the remote catalogue is
	// unavailable, that version (or a newer cached revision) is still usable.
	check, cancel := context.WithTimeout(ctx, 5*time.Second)
	err = s.refresh(check)
	cancel()
	if ctx.Err() != nil {
		return
	}
	if err != nil {
		a.logf("language catalogue check locale=%s revision=%d: %v", locale, s.catalogue.Revision, err)
	}
	next := s.release(locale)
	if next == nil || !newer(current.Version, next.Version) ||
		s.compatible(next.packMeta) != nil || s.choice() != choice || gameRunning(a.root) {
		return
	}

	// Revalidate the installed files at replacement time and discard any
	// cached manifest before loading the new interface strings.
	s.checked = nil
	err = s.download(ctx, locale)
	s.checked = make(map[string]packManifest)
	if err != nil {
		a.logf("language update failed locale=%s from=%s to=%s elapsed_ms=%d: %v",
			locale, current.Version, next.Version, time.Since(started).Milliseconds(), err)
		return
	}
	a.logf("language updated locale=%s from=%s to=%s elapsed_ms=%d",
		locale, current.Version, next.Version, time.Since(started).Milliseconds())
}
