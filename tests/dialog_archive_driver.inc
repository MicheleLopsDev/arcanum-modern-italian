/* Included only by the synthetic DLG integration fixture. */
static bool declares_utf8(const char *root) {
  char path[260];
  snprintf(path, sizeof(path), "%s/pack.json", root);
  FILE *f = fopen(path, "rb");
  if (f == NULL)
    return false;
  uint8_t bytes[128];
  size_t n = fread(bytes, 1, sizeof(bytes), f);
  bool ok = feof(f) && !ferror(f) && dialog_pack_declares_utf8(bytes, n);
  assert(!fclose(f));
  return ok;
}

static uint64_t check_line(const char *path, TigFileSourceKind kind,
                           bool marked, bool full) {
  TigFile *opened = tig_file_fopen(path, "rt");
  assert(opened != NULL);
  TigFileSource source = tig_file_source(opened);
  assert(source.kind == kind);
  assert(!tig_file_fclose(opened));

  memset(&file, 0, sizeof(file));
  SDL_strlcpy(file.path, path, sizeof(file.path));
  dialog_load_internal(&file);
  assert(file.entries_length == 1);
  if (file.confirmed_utf8 != full) {
    fprintf(
        stderr,
        "%s: source kind %d, utf8 mark %d; stock %zu bytes, full buffer %s\n",
        path, (int)source.kind, (int)source.utf8_text,
        strlen(file.entries[0].str),
        file.entries[0].full_text == NULL ? "absent" : "present");
  }
  assert(file.confirmed_utf8 == full && source.utf8_text == marked);
  DialogFileEntry *e = &file.entries[0];
  DialogState *live = &stru_66DAB8[0].state;
  dialog_ui_clear_text();
  if (full) {
    assert(dialog_publish_prose(live, 0, e->full_text, e->str, ""));
    const char *modern = dialog_ui_full_text(live, 0);
    assert(modern != NULL && strlen(modern) == 1204 &&
           !strcmp(modern + 1200, "TAIL"));
    assert(strlen(live->reply) == 998 && !memcmp(live->reply, modern, 998));
    for (size_t i = 0; i < 1200; i += 2)
      assert((uint8_t)modern[i] == 0xd0 && (uint8_t)modern[i + 1] == 0x96);
  } else {
    assert(e->full_text == NULL &&
           !dialog_publish_prose(live, 0, e->full_text, e->str, ""));
    sub_416B00(REPLY_W(live), e->str, live);
    assert(!dialog_ui_full_text(live, 0));
    if (kind == TIG_FILE_SOURCE_DATABASE)
      assert(!strcmp(live->reply, "stock"));
    else
      assert(strlen(live->reply) == 999 && (uint8_t)live->reply[998] == 0xd0);
  }
  dialog_entry_free(e);
  free(file.entries);
  return source.repository_id;
}

int main(void) {
  const char *path = "dlg/override.dlg";
  assert(tig_file_repository_add("stock.dat"));
  assert(tig_file_repository_add_pack("pack", declares_utf8));
  uint64_t pack =
      check_line("dlg/new.dlg", TIG_FILE_SOURCE_DIRECTORY, true, true);
  assert(pack &&
         check_line(path, TIG_FILE_SOURCE_CHANGED_ENTRY, true, true) == pack);
  /* Case-fold resolution selects an unverified spelling after mount. */
  assert(rename("pack", "PACK") == 0);
  assert(check_line(path, TIG_FILE_SOURCE_CHANGED_ENTRY, false, false) == pack);
  assert(rename("PACK", "pack") == 0);

  /* A different marked path must not confer its mark on a higher loose winner.
   */
  assert(tig_file_repository_add_pack("shadow", declares_utf8));
  uint64_t shadow =
      check_line(path, TIG_FILE_SOURCE_CHANGED_ENTRY, false, false);
  assert(shadow && shadow != pack);
  assert(tig_file_repository_add_pack("pack", declares_utf8));

  TigFile *writable = tig_file_fopen(path, "r+b");
  assert(writable && !tig_file_source(writable).utf8_text);
  assert(
      !tig_file_check_raw_utf8_pack(writable, dialog_utf8_validate_plain_file));
  assert(!tig_file_fclose(writable));

  /* Replace the path after open: raw validation must use the original FILE. */
  assert(rename("pack/dlg/override.dlg", "pack/dlg/good") == 0);
  FILE *f = fopen("pack/dlg/override.dlg", "wb");
  assert(f != NULL && fputc(0xff, f) != EOF && !fclose(f));
  TigFile *opened = tig_file_fopen(path, "rt");
  assert(opened != NULL && tig_file_source(opened).utf8_text);
  assert(rename("pack/dlg/good", "pack/dlg/override.dlg") == 0);
  assert(
      !tig_file_check_raw_utf8_pack(opened, dialog_utf8_validate_plain_file));
  assert(!tig_file_fclose(opened));
  f = fopen("pack/dlg/override.dlg", "ab");
  assert(f != NULL && fputc(0xff, f) != EOF && !fclose(f));
  check_line(path, TIG_FILE_SOURCE_CHANGED_ENTRY, true, false);
  check_line("./pack/dlg/override.dlg", TIG_FILE_SOURCE_DIRECT, false, false);
  assert(tig_file_repository_remove_all());

  assert(tig_file_repository_add("stock.dat"));
  check_line(path, TIG_FILE_SOURCE_DATABASE, false, false);
  assert(tig_file_repository_remove_all());
  puts("PASS: real DAT lookup + loose pack -> Classic 998 / Modern 1204 "
       "including TAIL; legacy and raw-stream controls");
}
