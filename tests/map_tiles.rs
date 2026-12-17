use super::*;
use std::sync::atomic::{AtomicUsize, Ordering};

fn view(pixels: &[u32], width: usize, height: usize) -> TileView {
    TileView {
        pixels: pixels.as_ptr(),
        pitch: (4 * (width + 3)) as i32,
        width: width as i32,
        height: height as i32,
        masks: [0xff00, 0xff, 0xff0000],
        shifts: [8, 0, 16],
        folder: b"test\0".as_ptr().cast(),
        x: 4,
        y: 7,
    }
}

#[test]
fn every_pixel_matches_direct_box_average() {
    let mut scratch = Scratch::default();
    for (w, h) in [(1, 1), (1, 9), (13, 1), (9, 17), (1024, 1024), (1023, 511)] {
        let pitch = w + 3;
        let pixels: Vec<_> = (0..pitch * h)
            .map(|i| (i as u32).wrapping_mul(2654435761))
            .collect();
        let source = view(&pixels, w, h);
        let tile = unsafe { Tile::snapshot(&source) }.unwrap();
        let mut levels = 0;
        assert!(tile.levels(&mut scratch, |level, width, height, rows| {
            assert_eq!(level, levels);
            levels += 1;
            let step = 1 << level;
            assert_eq!(width, (w + step - 1) / step);
            assert_eq!(height, (h + step - 1) / step);
            assert_eq!(rows.len(), height * (3 * width + 1));
            for (row, line) in rows.chunks_exact(3 * width + 1).enumerate() {
                assert_eq!(line[0], 1);
                let mut rgb = [0u8; 3];
                for col in 0..width {
                    let mut sum = [0u32; 3];
                    let mut count = 0;
                    for y in row * step..h.min((row + 1) * step) {
                        for x in col * step..w.min((col + 1) * step) {
                            let p = pixels[y * pitch + x];
                            sum[0] += (p >> 8) & 255;
                            sum[1] += p & 255;
                            sum[2] += (p >> 16) & 255;
                            count += 1;
                        }
                    }
                    for c in 0..3 {
                        rgb[c] = rgb[c].wrapping_add(line[1 + col * 3 + c]);
                        assert_eq!(rgb[c] as u32, (sum[c] + count / 2) / count);
                    }
                }
            }
            true
        }));
        assert_eq!(levels, 4);
    }
}

#[test]
fn drain_counts_only_complete_tiles() {
    static WRITES: AtomicUsize = AtomicUsize::new(0);
    unsafe extern "C" fn write(_: *const c_char, data: *const u8, _: i32, _: i32) -> bool {
        if *data.add(1) != 0xff {
            return false;
        }
        WRITES.fetch_add(1, Ordering::Relaxed);
        true
    }
    unsafe {
        let pool = map_tiles_start(3, write);
        assert!(!pool.is_null());
        for _ in 0..32 {
            let mut pixels = [0xffffffff; 35];
            assert!(map_tiles_submit(&mut *pool, &view(&pixels, 4, 5)));
            pixels.fill(0);
        }
        assert_eq!(map_tiles_collect(&mut *pool, true), 32);
        assert_eq!(WRITES.load(Ordering::Relaxed), 128);
        assert_eq!(map_tiles_collect(&mut *pool, false), 0);
        assert!(map_tiles_submit(&mut *pool, &view(&[0; 4], 1, 1)));
        assert_eq!(map_tiles_collect(&mut *pool, true), -1);
        map_tiles_stop(pool);
    }
}
