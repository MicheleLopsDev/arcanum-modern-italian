//! HD map post-processing. Only owned pixels and paths leave the rendering thread.
use std::ffi::{c_char, CStr, CString};
use std::sync::{mpsc, Arc, Mutex};
use std::thread;

const TILE: usize = 1024;
type WritePng = unsafe extern "C" fn(*const c_char, *const u8, i32, i32) -> bool;

#[repr(C)]
pub struct TileView {
    pixels: *const u32,
    pitch: i32,
    width: i32,
    height: i32,
    masks: [u32; 3],
    shifts: [u32; 3],
    folder: *const c_char,
    x: i32,
    y: i32,
}

struct Tile {
    pixels: Vec<u32>,
    width: usize,
    height: usize,
    masks: [u32; 3],
    shifts: [u32; 3],
    folder: CString,
    x: i32,
    y: i32,
}

impl Tile {
    // The caller holds the TIG lock until the last row has been copied.
    unsafe fn snapshot(view: &TileView) -> Option<Self> {
        let w = view.width as usize;
        let h = view.height as usize;
        if !(1..=TILE).contains(&w)
            || !(1..=TILE).contains(&h)
            || view.pixels.is_null()
            || view.folder.is_null()
            || view.pitch < 4 * view.width
            || view.pitch % 4 != 0
            || view.shifts.iter().any(|&v| v >= 32)
        {
            return None;
        }
        let mut pixels = Vec::with_capacity(w * h);
        for row in 0..h {
            let src = view.pixels.add(row * (view.pitch as usize / 4));
            pixels.extend_from_slice(std::slice::from_raw_parts(src, w));
        }
        Some(Self {
            pixels,
            width: w,
            height: h,
            masks: view.masks,
            shifts: view.shifts,
            folder: CStr::from_ptr(view.folder).to_owned(),
            x: view.x,
            y: view.y,
        })
    }

    fn write(&self, writer: WritePng, scratch: &mut Scratch) -> bool {
        self.levels(scratch, |level, w, h, bytes| {
            let mut path = self.folder.as_bytes().to_vec();
            path.extend_from_slice(format!("/{}_{}_{}.png", level, self.x, self.y).as_bytes());
            path.push(0);
            // The synchronous C writer owns compression, CRCs and atomic replacement.
            unsafe { writer(path.as_ptr().cast(), bytes.as_ptr(), w as i32, h as i32) }
        })
    }

    fn levels(
        &self,
        scratch: &mut Scratch,
        mut emit: impl FnMut(usize, usize, usize, &[u8]) -> bool,
    ) -> bool {
        let (w, h) = (self.width, self.height);
        let Scratch { rows, sums } = scratch;
        rows.clear();
        rows.reserve((3 * w + 1) * h);
        let half = (w + 1) / 2;
        sums.clear();
        sums.resize(half * ((h + 1) / 2), [0; 3]);
        for (y, line) in self.pixels.chunks_exact(w).enumerate() {
            let mut prev = [0u8; 3];
            rows.push(1); // PNG Sub filter
            for (x, &pixel) in line.iter().enumerate() {
                let sum = &mut sums[(y / 2) * half + x / 2];
                for c in 0..3 {
                    let value = ((pixel & self.masks[c]) >> self.shifts[c]) as u8;
                    sum[c] += u16::from(value);
                    rows.push(value.wrapping_sub(prev[c]));
                    prev[c] = value;
                }
            }
        }
        if !emit(0, w, h, rows) {
            return false;
        }

        // Keep exact sums (at most 64*255), never averages of rounded averages.
        // Each next level can overwrite the already-consumed prefix in place.
        for level in 1..4 {
            let step = 1 << level;
            let width = (w + step - 1) / step;
            let height = (h + step - 1) / step;
            rows.clear();
            for y in 0..height {
                let mut prev = [0u8; 3];
                rows.push(1);
                for x in 0..width {
                    let index = y * width + x;
                    let sum = sums[index];
                    let count = ((w - x * step).min(step) * (h - y * step).min(step)) as u16;
                    let next = (y / 2) * ((width + 1) / 2) + x / 2;
                    if level < 3 && x % 2 == 0 && y % 2 == 0 {
                        sums[next] = [0; 3];
                    }
                    for c in 0..3 {
                        if level < 3 {
                            sums[next][c] += sum[c];
                        }
                        let value = ((sum[c] + count / 2) / count) as u8;
                        rows.push(value.wrapping_sub(prev[c]));
                        prev[c] = value;
                    }
                }
            }
            if !emit(level, width, height, rows) {
                return false;
            }
        }
        true
    }
}

#[derive(Default)]
struct Scratch {
    rows: Vec<u8>,
    sums: Vec<[u16; 3]>,
}

pub struct Pool {
    jobs: mpsc::SyncSender<Tile>,
    results: mpsc::Receiver<bool>,
    threads: Vec<thread::JoinHandle<()>>,
    pending: usize,
}

#[no_mangle]
pub extern "C" fn map_tiles_start(count: u32, writer: WritePng) -> *mut Pool {
    if !(1..=8).contains(&count) {
        return std::ptr::null_mut();
    }
    let (jobs, queue) = mpsc::sync_channel::<Tile>(count as usize);
    let queue = Arc::new(Mutex::new(queue));
    let (done, results) = mpsc::channel();
    let mut threads = Vec::new();
    for _ in 0..count {
        let queue = queue.clone();
        let done = done.clone();
        let worker = thread::Builder::new().spawn(move || {
            let mut scratch = Scratch::default();
            loop {
                let job = queue.lock().unwrap().recv();
                let Ok(tile) = job else { break };
                if done.send(tile.write(writer, &mut scratch)).is_err() {
                    break;
                }
            }
        });
        if let Ok(handle) = worker {
            threads.push(handle);
        }
    }
    if threads.is_empty() {
        return std::ptr::null_mut();
    }
    Box::into_raw(Box::new(Pool {
        jobs,
        results,
        threads,
        pending: 0,
    }))
}

// All pool calls are serialized on the generator thread. No borrowed view
// survives submit, and stop consumes the handle even on a failed map.
#[no_mangle]
pub unsafe extern "C" fn map_tiles_submit(pool: &mut Pool, view: &TileView) -> bool {
    let Some(tile) = Tile::snapshot(view) else {
        return false;
    };
    if pool.jobs.send(tile).is_err() {
        return false;
    }
    pool.pending += 1;
    true
}

#[no_mangle]
pub extern "C" fn map_tiles_collect(pool: &mut Pool, wait: bool) -> i32 {
    let mut finished = 0;
    while pool.pending > 0 {
        let result = if wait {
            pool.results.recv().ok()
        } else {
            match pool.results.try_recv() {
                Err(mpsc::TryRecvError::Empty) => break,
                other => other.ok(),
            }
        };
        if result != Some(true) {
            return -1;
        }
        pool.pending -= 1;
        finished += 1;
    }
    finished
}

#[no_mangle]
pub unsafe extern "C" fn map_tiles_stop(pool: *mut Pool) {
    let pool = Box::from_raw(pool);
    drop(pool.jobs);
    for thread in pool.threads {
        let _ = thread.join();
    }
}

#[cfg(test)]
#[path = "../../../tests/map_tiles.rs"]
mod tests;
