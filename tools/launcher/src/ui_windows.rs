use super::*;
use crate::platform::wide;
use anyhow::{ensure, Context};
use std::{
    cell::{Cell, RefCell},
    collections::HashMap,
    io,
    mem::{size_of, zeroed},
    ptr::{null, null_mut},
    rc::Rc,
};
use windows_sys::Win32::{
    Foundation::{HWND, LPARAM, LRESULT, RECT, WPARAM},
    Graphics::{Dwm::DwmSetWindowAttribute, Gdi::*},
    System::LibraryLoader::GetModuleHandleW,
    UI::{
        Controls::{DRAWITEMSTRUCT, EM_SETLIMITTEXT, EM_SETMARGINS},
        Input::KeyboardAndMouse::{EnableWindow, VK_RETURN},
        Shell::ShellExecuteW,
        WindowsAndMessaging::*,
    },
};

const PLAY: i32 = 101;
const AUTO: i32 = 102;
const LANGUAGE: i32 = 103;
const NOTES: i32 = 104;
const INSTALL: i32 = 105;
const NEWS: i32 = 106;
const FEEDBACK: i32 = 107;
const EDIT: i32 = 108;
const SEND: i32 = 109;
const EMAIL: i32 = 110;
const PRIVACY: i32 = 111;
const STATUS: i32 = 112;
const GITHUB: i32 = 113;
const RELEASES: i32 = 114;
const PACK: i32 = 115;
const EMAIL_LABEL: i32 = 120;
const DISCORD: i32 = 121;
const PACK_ACTIONS: [&str; 5] = ["previous", "next", "apply", "remove", "refresh"];
const GOLD: u32 = 0x9fcef1;
const MUTED: u32 = 0x83999e;
const DARK: u32 = 0x0c1117;

struct Background {
    pixels: Vec<u8>,
    info: BITMAPINFO,
}
impl Background {
    fn decode() -> Result<Self> {
        let mut reader =
            png::Decoder::new(&include_bytes!("../assets/background.png")[..]).read_info()?;
        let mut bytes = vec![0; reader.output_buffer_size()];
        let frame = reader.next_frame(&mut bytes)?;
        ensure!(
            frame.color_type == png::ColorType::Rgb && frame.bit_depth == png::BitDepth::Eight,
            "invalid launcher background"
        );
        let pixels = bytes
            .chunks_exact(3)
            .flat_map(|rgb| [rgb[2], rgb[1], rgb[0], 255])
            .collect();
        let mut info: BITMAPINFO = unsafe { zeroed() };
        info.bmiHeader.biSize = size_of::<BITMAPINFOHEADER>() as u32;
        info.bmiHeader.biWidth = frame.width as i32;
        info.bmiHeader.biHeight = -(frame.height as i32);
        info.bmiHeader.biPlanes = 1;
        info.bmiHeader.biBitCount = 32;
        Ok(Self { pixels, info })
    }
}

struct Window {
    hwnd: HWND,
    scale: f64,
    font: HFONT,
    title_font: HFONT,
    small_font: HFONT,
    brush: HBRUSH,
    discord: HICON,
    background: Background,
    ui: RefCell<Controls>,
    labels: RefCell<HashMap<i32, String>>,
    launch: Cell<bool>,
    picker_in_progress: Cell<bool>,
}

// A Win32 call can synchronously re-enter the window procedure. Keep the
// window alive throughout dispatch without aliasing a mutable reference.
thread_local! { static ACTIVE:RefCell<Option<Rc<Window>>>=const{RefCell::new(None)}; }

impl Drop for Window {
    fn drop(&mut self) {
        unsafe {
            if !self.discord.is_null() {
                DestroyIcon(self.discord);
            }
            for h in [self.font, self.title_font, self.small_font, self.brush] {
                DeleteObject(h);
            }
        }
    }
}

impl Window {
    fn s(&self, n: i32) -> i32 {
        (f64::from(n) * self.scale) as i32
    }
    fn rect(&self, left: i32, top: i32, right: i32, bottom: i32) -> RECT {
        RECT {
            left: self.s(left),
            top: self.s(top),
            right: self.s(right),
            bottom: self.s(bottom),
        }
    }
    unsafe fn control(&self, id: i32) -> HWND {
        GetDlgItem(self.hwnd, id)
    }
    unsafe fn create_controls(&self) -> Result<()> {
        let create = |id: i32, class: &str, style: u32, x, y, width, height| -> Result<HWND> {
            let h = CreateWindowExW(
                0,
                wide(class).as_ptr(),
                wide("").as_ptr(),
                style | WS_CHILD | WS_VISIBLE,
                self.s(x),
                self.s(y),
                self.s(width),
                self.s(height),
                self.hwnd,
                id as HMENU,
                GetModuleHandleW(null()),
                null(),
            );
            if h.is_null() {
                return Err(io::Error::last_os_error().into());
            }
            SendMessageW(h, WM_SETFONT, self.font as usize, 1);
            Ok(h)
        };
        let button =
            |id, x, y, w, h| create(id, "BUTTON", WS_TABSTOP | BS_OWNERDRAW as u32, x, y, w, h);
        let edit = WS_VSCROLL | WS_TABSTOP | ES_AUTOVSCROLL as u32 | ES_MULTILINE as u32;
        let notes = create(NOTES, "EDIT", edit | ES_READONLY as u32, 82, 343, 736, 138)?;
        button(RELEASES, 82, 489, 736, 26)?;
        button(NEWS, 82, 303, 130, 30)?;
        button(FEEDBACK, 222, 303, 140, 30)?;
        let feedback = create(EDIT, "EDIT", edit | ES_WANTRETURN as u32, 82, 343, 736, 78)?;
        SendMessageW(feedback, EM_SETLIMITTEXT, 4000, 0);
        create(EMAIL_LABEL, "STATIC", 0, 82, 430, 310, 24)?;
        let email = create(
            EMAIL, "EDIT", WS_TABSTOP | ES_AUTOHSCROLL as u32, 400, 427, 418, 26,
        )?;
        SendMessageW(email, EM_SETLIMITTEXT, 1024, 0);
        create(STATUS, "STATIC", 0, 82, 458, 736, 28)?;
        button(PRIVACY, 82, 489, 150, 26)?;
        button(GITHUB, 244, 489, 350, 26)?;
        button(SEND, 608, 489, 210, 26)?;
        let margin = self.s(10) as isize;
        SendMessageW(notes, EM_SETMARGINS, 3, margin | (margin << 16));
        button(PLAY, 562, 525, 256, 42)?;
        button(INSTALL, 82, 525, 210, 42)?;
        let auto = create(
            AUTO,
            "BUTTON",
            WS_TABSTOP | BS_AUTOCHECKBOX as u32,
            82,
            535,
            370,
            24,
        )?;
        SendMessageW(
            auto,
            BM_SETCHECK,
            self.ui.borrow().prefs.auto_play as usize,
            0,
        );
        if !self.discord.is_null() {
            let discord = button(DISCORD, 442, 33, 34, 28)?;
            // The owner-drawn icon still needs a name for screen readers.
            SetWindowTextW(discord, wide("Discord").as_ptr());
        }
        button(LANGUAGE, 486, 33, 331, 28)?;
        for (i, (x, w)) in [(82, 61), (151, 61), (220, 202), (430, 162), (600, 218)]
            .into_iter()
            .enumerate()
        {
            button(PACK + i as i32, x, 489, w, 26)?;
        }
        Ok(())
    }

    fn label(ui: &Controls, id: i32) -> String {
        let lang = &ui.prefs.language;
        let v = &ui.view;
        match id {
            PLAY => v.play_label(lang),
            AUTO => ui.tr(
                "Lancer le jeu automatiquement",
                "Launch the game automatically",
            ),
            LANGUAGE if v.pack.picker_pending => ui.tr("Annuler", "Cancel"),
            LANGUAGE if !v.pack.picker_title.is_empty() => v.pack.picker_title.clone(),
            LANGUAGE => ui.tr("Langue du jeu", "Game language"),
            NOTES if v.pack.open => v.pack.text.clone(),
            NOTES => v.notes(lang),
            INSTALL => v.secondary_label(lang),
            NEWS => ui.tr("Actualités", "News"),
            FEEDBACK => ui.tr("Feedbacks", "Feedbacks"),
            EMAIL_LABEL => ui.email_label(),
            SEND => ui.tr("Envoyer", "Send"),
            PRIVACY => ui.tr("Confidentialité", "Privacy"),
            STATUS => ui.feedback_label(),
            GITHUB => ui.tr(
                "Ça vous plaît ? Une étoile sur GitHub !",
                "You like it? Star it on GitHub!",
            ),
            RELEASES => ui.tr(
                "Versions plus anciennes sur GitHub",
                "Older releases on GitHub",
            ),
            115 => "<".into(),
            116 => ">".into(),
            117 => v.pack.action.clone(),
            118 => ui.tr("Retirer", "Remove"),
            119 => ui.tr("Actualiser", "Refresh"),
            _ => String::new(),
        }
    }

    unsafe fn refresh(&self) {
        let next = self.ui.borrow_mut().tick();
        if next != Next::Wait {
            self.launch.set(next == Next::Launch);
            KillTimer(self.hwnd, 1);
            DestroyWindow(self.hwnd);
            return;
        }
        let ui = self.ui.borrow();
        let v = &ui.view;
        // Don't reset the scroll position or replace the player's draft.
        for id in PLAY..=EMAIL_LABEL {
            if id == EDIT || id == EMAIL {
                continue;
            }
            let label = Self::label(&ui, id);
            let h = self.control(id);
            if self.labels.borrow().get(&id) != Some(&label) {
                SetWindowTextW(h, wide(&label).as_ptr());
                self.labels.borrow_mut().insert(id, label);
                InvalidateRect(h, null(), 1);
            }
        }
        let visible = |id, show| {
            let h = self.control(id);
            if (GetWindowLongW(h, GWL_STYLE) as u32 & WS_VISIBLE != 0) != show {
                ShowWindow(h, if show { SW_SHOWNORMAL } else { SW_HIDE });
            }
        };
        visible(NOTES, !ui.feedback);
        visible(RELEASES, !ui.feedback && !v.pack.open);
        for id in [EDIT, EMAIL_LABEL, EMAIL, SEND, PRIVACY, GITHUB, STATUS] {
            visible(id, ui.feedback);
        }
        for id in PACK..=119 {
            visible(id, v.pack.open);
        }
        visible(AUTO, !v.phase.has_offer());
        visible(INSTALL, v.phase.has_offer());
        EnableWindow(self.control(PLAY), (!v.busy() && !v.phase.fatal()) as i32);
        EnableWindow(self.control(SEND), ui.can_send() as i32);
        EnableWindow(self.control(LANGUAGE), (v.pack.picker_pending
            || (v.ready && !v.busy() && !v.phase.has_offer() && !v.phase.fatal() && !ui.app.preview)) as i32);
        InvalidateRect(self.hwnd, null(), 0);
        let popup = (v.pack.picker_open && !v.pack.working && !self.picker_in_progress.get())
            .then(|| (v.pack.picker_choices.clone(), v.pack.picker_selected.clone()));
        drop(ui);
        if let Some((choices, selected)) = popup {
            self.language_popup(&choices, &selected);
        }
    }

    unsafe fn language_popup(&self, choices: &[crate::packs::LanguageChoice], selected: &str) {
        self.picker_in_progress.set(true);
        let menu = CreatePopupMenu();
        let mut action = "close-picker".to_owned();
        if !menu.is_null() {
            for (index, choice) in choices.iter().enumerate() {
                let flag = if !choice.id.is_empty() && choice.id == selected {
                    MF_CHECKED
                } else {
                    0
                };
                let title = wide(&choice.native_menu_caption().replace('&', "&&"));
                AppendMenuW(menu, MF_STRING | flag, index + 1, title.as_ptr());
            }
            let mut r: RECT = zeroed();
            if GetWindowRect(self.control(LANGUAGE), &mut r) != 0 {
                let index = TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY | TPM_RIGHTALIGN, r.right, r.bottom, 0,
                    self.hwnd, null());
                if index > 0 {
                    if let Some(choice) = choices.get(index as usize - 1) {
                        action = choice.command();
                    }
                }
            }
            DestroyMenu(menu);
        }
        // Native menus dispatch messages. Do not retain a RefCell borrow.
        self.ui.borrow_mut().action(&action);
        self.picker_in_progress.set(false);
    }

    unsafe fn command(&self, id: i32) {
        let action = match id {
            1 | PLAY => "play",
            2 => {
                PostMessageW(self.hwnd, WM_CLOSE, 0, 0);
                return;
            }
            AUTO => "auto",
            INSTALL => "install",
            NEWS => "news",
            FEEDBACK => "feedback",
            LANGUAGE if self.ui.borrow().view.pack.picker_pending => "cancel-picker",
            LANGUAGE => "game-language",
            115..=119 => PACK_ACTIONS[(id - PACK) as usize],
            SEND => {
                let draft = |id| {
                    let mut buf = [0u16; 4097];
                    let n = GetWindowTextW(self.control(id), buf.as_mut_ptr(), buf.len() as i32);
                    String::from_utf16_lossy(&buf[..n as usize])
                };
                let (body, email) = (draft(EDIT), draft(EMAIL));
                self.ui.borrow_mut().send(body, email);
                self.refresh();
                return;
            }
            PRIVACY => {
                let title = self.ui.borrow().tr("Confidentialité", "Privacy");
                let text = community_notice(&self.ui.borrow().prefs.language);
                MessageBoxW(self.hwnd, wide(&text).as_ptr(), wide(&title).as_ptr(), 0);
                return;
            }
            RELEASES | GITHUB | DISCORD => {
                let url = match id {
                    RELEASES => RELEASES_URL,
                    DISCORD => DISCORD_URL,
                    _ => REPOSITORY_URL,
                };
                ShellExecuteW(
                    self.hwnd,
                    wide("open").as_ptr(),
                    wide(url).as_ptr(),
                    null(),
                    null(),
                    SW_SHOWNORMAL,
                );
                return;
            }
            _ => return,
        };
        self.ui.borrow_mut().action(action);
        self.refresh();
    }

    unsafe fn text(dc: HDC, value: &str, mut r: RECT, font: HFONT, color: u32, flags: u32) {
        let old = SelectObject(dc, font);
        SetTextColor(dc, color);
        SetBkMode(dc, TRANSPARENT as i32);
        DrawTextW(dc, wide(value).as_ptr(), -1, &mut r, flags | DT_SINGLELINE);
        SelectObject(dc, old);
    }

    unsafe fn fill(dc: HDC, r: RECT, color: u32) {
        let brush = CreateSolidBrush(color);
        FillRect(dc, &r, brush);
        DeleteObject(brush);
    }

    unsafe fn draw_button(&self, item: &DRAWITEMSTRUCT) {
        let mut r = item.rcItem;
        Self::fill(
            item.hDC,
            r,
            if item.itemState & 1 != 0 {
                0x293c4c
            } else {
                0x182832
            },
        );
        let border = CreateSolidBrush(0x5c829c);
        FrameRect(item.hDC, &r, border);
        DeleteObject(border);
        if item.CtlID == DISCORD as u32 {
            let (w, h) = (self.s(20), self.s(15));
            DrawIconEx(
                item.hDC,
                (r.right - w) / 2,
                (r.bottom - h) / 2,
                self.discord,
                w,
                h,
                0,
                null_mut(),
                DI_NORMAL,
            );
        } else {
            let label = Self::label(&self.ui.borrow(), item.CtlID as i32);
            let tint = if item.itemState & 4 != 0 { 0x677477 } else { GOLD };
            Self::text(item.hDC, &label, r, self.font, tint, DT_CENTER | DT_VCENTER);
        }
        if item.itemState & 0x10 != 0 {
            r.left += 4;
            r.top += 4;
            r.right -= 4;
            r.bottom -= 4;
            DrawFocusRect(item.hDC, &r);
        }
    }

    unsafe fn paint(&self) {
        let mut ps: PAINTSTRUCT = zeroed();
        let dc = BeginPaint(self.hwnd, &mut ps);
        let memory = CreateCompatibleDC(dc);
        let (width, height) = (self.s(900), self.s(620));
        let bitmap = CreateCompatibleBitmap(dc, width, height);
        let old = SelectObject(memory, bitmap);
        let bg = &self.background;
        SetStretchBltMode(memory, HALFTONE);
        StretchDIBits(
            memory,
            0,
            0,
            width,
            height,
            0,
            0,
            bg.info.bmiHeader.biWidth,
            -bg.info.bmiHeader.biHeight,
            bg.pixels.as_ptr().cast(),
            &bg.info,
            DIB_RGB_COLORS,
            SRCCOPY,
        );
        let ui = self.ui.borrow();
        let v = &ui.view;
        let lang = &ui.prefs.language;
        if !v.pack.picker_status.is_empty() {
            Self::text(
                memory,
                &v.pack.picker_status,
                self.rect(82, 208, 818, 236),
                self.font,
                MUTED,
                DT_CENTER | DT_VCENTER | DT_END_ELLIPSIS | DT_NOPREFIX,
            );
        }
        Self::text(
            memory,
            &status_text(v, lang),
            self.rect(60, 238, 840, 270),
            self.title_font,
            GOLD,
            DT_CENTER | DT_VCENTER,
        );
        let mut track = self.rect(80, 282, 820, 287);
        Self::fill(memory, track, 0x26303c);
        if !v.ready {
            if matches!(v.phase, Phase::Downloading | Phase::Preparing(_)) {
                track.right = track.left + (track.right - track.left) * v.percent / 100;
            } else {
                let segment = self.s(95);
                let width = (track.right - track.left - segment).max(1);
                let ms = std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_millis();
                track.left += ((ms / 12) % width as u128) as i32;
                track.right = track.left + segment;
            }
        }
        Self::fill(memory, track, 0x6199c1);
        if !ui.feedback && !v.pack.open {
            Self::text(
                memory,
                &v.heading(lang),
                self.rect(382, 307, 820, 332),
                self.small_font,
                MUTED,
                0,
            );
        }
        let version = ui
            .tr("Version installée : %s", "Installed version: %s")
            .replace("%s", &v.installed);
        Self::text(
            memory,
            &version,
            self.rect(80, 576, 820, 600),
            self.small_font,
            MUTED,
            0,
        );
        if ui.auto_start() && ui.ready_at.is_some() {
            let countdown = ui
                .tr("Lancement dans %d s", "Starting in %d s")
                .replace("%d", &ui.seconds_left().to_string());
            Self::text(
                memory,
                &countdown,
                self.rect(480, 576, 820, 600),
                self.small_font,
                GOLD,
                DT_RIGHT,
            );
        }
        BitBlt(dc, 0, 0, width, height, memory, 0, 0, SRCCOPY);
        SelectObject(memory, old);
        DeleteObject(bitmap);
        DeleteDC(memory);
        EndPaint(self.hwnd, &ps);
    }
}

unsafe extern "system" fn window_proc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    let Some(w) = ACTIVE.with(|active| active.borrow().clone()) else {
        return DefWindowProcW(hwnd, msg, wp, lp);
    };
    match msg {
        WM_ERASEBKGND => return 1,
        WM_PAINT => w.paint(),
        WM_TIMER => w.refresh(),
        WM_DRAWITEM => {
            if lp != 0 {
                w.draw_button(&*(lp as *const DRAWITEMSTRUCT));
            }
            return 1;
        }
        WM_CTLCOLORSTATIC | WM_CTLCOLOREDIT => {
            SetTextColor(wp as HDC, 0xb0c9dc);
            SetBkColor(wp as HDC, DARK);
            return w.brush as isize;
        }
        WM_COMMAND => w.command((wp & 0xffff) as i32),
        WM_CLOSE => {
            w.ui.borrow_mut().action("quit");
            w.refresh();
        }
        WM_DESTROY => PostQuitMessage(0),
        _ => return DefWindowProcW(hwnd, msg, wp, lp),
    }
    0
}

unsafe fn create_window(app: &Arc<App>, prefs: Preferences) -> Result<Rc<Window>> {
    SetProcessDPIAware();
    let background = Background::decode()?;
    let screen_w = GetSystemMetrics(SM_CXSCREEN);
    let screen_h = GetSystemMetrics(SM_CYSCREEN);
    let dc = GetDC(null_mut());
    let dpi = GetDeviceCaps(dc, LOGPIXELSY as i32);
    ReleaseDC(null_mut(), dc);
    let scale = (f64::from(dpi) / 96.)
        .min(f64::from(screen_h - 90) / 620.)
        .min(f64::from(screen_w - 60) / 900.);
    ensure!(scale > 0.0, "invalid screen size");
    let instance = GetModuleHandleW(null());
    let name = wide("RenaissanceLauncherWindow");
    let wc = WNDCLASSEXW {
        cbSize: size_of::<WNDCLASSEXW>() as u32,
        hInstance: instance,
        hCursor: LoadCursorW(null_mut(), IDC_ARROW),
        lpszClassName: name.as_ptr(),
        lpfnWndProc: Some(window_proc),
        ..zeroed()
    };
    if RegisterClassExW(&wc) == 0 {
        return Err(io::Error::last_os_error().into());
    }
    let style = WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_CLIPCHILDREN;
    let mut r = RECT {
        left: 0,
        top: 0,
        right: (scale * 900.) as i32,
        bottom: (scale * 620.) as i32,
    };
    AdjustWindowRect(&mut r, style, 0);
    let width = r.right - r.left;
    let height = r.bottom - r.top;
    let hwnd = CreateWindowExW(
        0,
        name.as_ptr(),
        wide("Arcanum Renaissance").as_ptr(),
        style,
        (screen_w - width) / 2,
        (screen_h - height) / 2,
        width,
        height,
        null_mut(),
        null_mut(),
        instance,
        null(),
    );
    if hwnd.is_null() {
        return Err(io::Error::last_os_error().into());
    }
    let dark = 1i32;
    DwmSetWindowAttribute(hwnd, 20, (&dark as *const i32).cast(), 4);
    let font = |height: f64| {
        CreateFontW(
            -(scale * height) as i32,
            0,
            0,
            0,
            400,
            0,
            0,
            0,
            1,
            0,
            0,
            5,
            0,
            wide("Segoe UI").as_ptr(),
        )
    };
    // CreateIconFromResourceEx expects DWORD-aligned resource bytes.
    #[repr(C, align(4))]
    struct IconData<const N: usize>([u8; N]);
    let png = IconData(*include_bytes!("../assets/discord.png"));
    let discord = CreateIconFromResourceEx(
        png.0.as_ptr(),
        png.0.len() as u32,
        1,
        0x00030000,
        64,
        48,
        LR_DEFAULTCOLOR,
    );
    Ok(Rc::new(Window {
        hwnd,
        discord,
        scale,
        background,
        font: font(16.),
        title_font: font(20.),
        small_font: font(13.),
        brush: CreateSolidBrush(DARK),
        ui: RefCell::new(Controls::new(app, prefs)),
        labels: RefCell::new(HashMap::new()),
        launch: Cell::new(false),
        picker_in_progress: Cell::new(false),
    }))
}

unsafe fn message_loop(window: &Window) -> Result<()> {
    window.create_controls()?;
    ShowWindow(window.hwnd, SW_SHOWNORMAL);
    if SetTimer(window.hwnd, 1, TICK_MS, None) == 0 {
        return Err(io::Error::last_os_error().into());
    }
    window.refresh();
    let mut msg: MSG = zeroed();
    loop {
        match GetMessageW(&mut msg, null_mut(), 0, 0) {
            0 => return Ok(()),
            -1 => return Err(io::Error::last_os_error().into()),
            _ => {}
        }
        if msg.message == WM_KEYDOWN && msg.wParam == VK_RETURN as usize {
            // Avoid dispatching the default Play command from these controls.
            if msg.hwnd == window.control(EMAIL) {
                continue;
            }
            if !window.discord.is_null() && msg.hwnd == window.control(DISCORD) {
                if msg.lParam & (1 << 30) == 0 {
                    window.command(DISCORD);
                }
                continue;
            }
        }
        if IsDialogMessageW(window.hwnd, &msg) == 0 {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
}

pub fn show_launcher(app: &Arc<App>, prefs: Preferences) -> Result<()> {
    let launch = unsafe {
        let w = create_window(app, prefs)?;
        ACTIVE.with(|active| active.replace(Some(w.clone())));
        let result = message_loop(&w);
        if result.is_err() {
            DestroyWindow(w.hwnd);
        }
        ACTIVE.with(|active| active.replace(None));
        UnregisterClassW(
            wide("RenaissanceLauncherWindow").as_ptr(),
            GetModuleHandleW(null()),
        );
        result.context("launcher window")?;
        w.launch.get()
    };
    if launch {
        app.launch()?;
    }
    Ok(())
}
