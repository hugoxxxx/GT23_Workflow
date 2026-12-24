//! GT23 image kernels. Packed row-major pixels, no ownership transfer.
use std::{f64::consts::PI, slice, thread};

const LIMIT: usize = 85_000_000;

fn valid(w: usize, h: usize) -> bool {
    w > 0 && h > 0 && w <= 65536 && h <= 65536 && w * h <= LIMIT
}

fn rows(buf: &mut [u8], stride: usize, f: impl Fn(usize, &mut [u8]) + Sync) {
    let n = (buf.len() / stride).div_ceil(6);
    let f = &f;
    thread::scope(|scope| {
        for (i, block) in buf.chunks_mut(n * stride).enumerate() {
            scope.spawn(move || {
                for (j, row) in block.chunks_exact_mut(stride).enumerate() {
                    f(i * n + j, row);
                }
            });
        }
    });
}

fn sinc(x: f64) -> f64 {
    if x == 0.0 {
        1.0
    } else {
        (PI * x).sin() / (PI * x)
    }
}

const SHIFT: u32 = 22;
const HALF: i32 = 1 << (SHIFT - 1);
fn weights(input: usize, output: usize, lo: f32, hi: f32) -> Vec<(usize, Vec<i32>)> {
    let scale = (hi - lo) as f64 / output as f64;
    let step = scale.max(1.0);
    (0..output)
        .map(|i| {
            let center = lo as f64 + (i as f64 + 0.5) * scale;
            let a = (center - 3.0 * step + 0.5) as usize;
            let b = ((center + 3.0 * step + 0.5) as usize).min(input);
            let ws: Vec<_> = (a..b)
                .map(|j| {
                    let x = (j as f64 - center + 0.5) * (1.0 / step);
                    if (-3.0..3.0).contains(&x) {
                        sinc(x) * sinc(x / 3.0)
                    } else {
                        0.0
                    }
                })
                .collect();
            let sum: f64 = ws.iter().sum();
            (
                a,
                ws.into_iter()
                    .map(|v| (v / sum * ((1 << SHIFT) as f64)).round() as i32)
                    .collect(),
            )
        })
        .collect()
}

fn quant(v: i32) -> u8 {
    (v >> SHIFT).clamp(0, 255) as u8
}

/// # Safety
/// src and dst must be disjoint, valid for the supplied byte lengths during the call.
#[no_mangle]
pub unsafe extern "C" fn resize_rgb(
    src: *const u8,
    len: usize,
    w: usize,
    h: usize,
    dst: *mut u8,
    cap: usize,
    ow: usize,
    oh: usize,
) -> i32 {
    if !valid(w, h)
        || !valid(ow, oh)
        || !valid(ow, h)
        || src.is_null()
        || dst.is_null()
        || len != w * h * 3
        || cap != ow * oh * 3
    {
        return -1;
    }
    let src = slice::from_raw_parts(src, len);
    let dst = slice::from_raw_parts_mut(dst, cap);
    resample(src, (w, h), dst, (ow, oh), [0., 0., w as f32, h as f32]);
    0
}

fn resample(
    src: &[u8],
    (w, h): (usize, usize),
    dst: &mut [u8],
    (ow, oh): (usize, usize),
    bounds: [f32; 4],
) {
    let wx = weights(w, ow, bounds[0], bounds[2]);
    let wy = weights(h, oh, bounds[1], bounds[3]);
    let stride = ow * 3;
    let mut tmp = vec![0u8; stride * h];
    rows(&mut tmp, stride, |y, row| {
        let line = &src[y * w * 3..(y + 1) * w * 3];
        for ((a, k), pixel) in wx.iter().zip(row.chunks_exact_mut(3)) {
            let mut rgb = [HALF; 3];
            for (p, &c) in line[a * 3..].chunks_exact(3).zip(k) {
                for i in 0..3 {
                    rgb[i] += p[i] as i32 * c;
                }
            }
            for i in 0..3 {
                pixel[i] = quant(rgb[i]);
            }
        }
    });
    rows(dst, stride, |y, row| {
        let (start, k) = &wy[y];
        for (j, part) in row.chunks_mut(512).enumerate() {
            let mut sum = [HALF; 512];
            for (i, &c) in k.iter().enumerate() {
                let off = (start + i) * stride + j * 512;
                for (v, &s) in sum.iter_mut().zip(&tmp[off..off + part.len()]) {
                    *v += s as i32 * c;
                }
            }
            for (p, &v) in part.iter_mut().zip(&sum) {
                *p = quant(v);
            }
        }
    });
}

/// # Safety
/// src and dst must be disjoint RGB buffers, tile must point to 256 * 256 gray bytes.
#[no_mangle]
pub unsafe extern "C" fn texture_rgb(
    src: *const u8,
    len: usize,
    w: usize,
    h: usize,
    dst: *mut u8,
    cap: usize,
    tile: *const u8,
    tile_len: usize,
    intensity: f32,
) -> i32 {
    if !valid(w, h)
        || src.is_null()
        || dst.is_null()
        || tile.is_null()
        || len != w * h * 3
        || cap != len
        || tile_len != 65536
        || !(0.0..=1.0).contains(&intensity)
    {
        return -1;
    }
    let src = slice::from_raw_parts(src, len);
    let dst = slice::from_raw_parts_mut(dst, cap);
    let tile = slice::from_raw_parts(tile, tile_len);
    let mut lut = vec![0; 65536];
    for (idx, val) in lut.iter_mut().enumerate() {
        let a = (idx % 256) as f32;
        *val = (a + intensity * ((idx / 256) as f32 - a)) as u8;
    }
    rows(dst, w * 3, |y, row| {
        let noise = &tile[(y % 256) * 256..];
        for (i, (s, p)) in src[y * w * 3..]
            .chunks_exact(3)
            .zip(row.chunks_exact_mut(3))
            .enumerate()
        {
            let offset = noise[i % 256] as usize * 256;
            for c in 0..3 {
                p[c] = lut[offset + s[c] as usize];
            }
        }
    });
    0
}

// The shadow is a black rectangle. Blur one horizontal profile, then only
// the distinct vertical profiles instead of filtering every pixel six times.
fn profile(n: usize, start: usize, width: usize, level: u8, radius: f32) -> Vec<u8> {
    let variance = radius * radius / 3.0;
    let r = (((12.0 * variance + 1.0).sqrt() - 1.0) / 2.0).floor();
    let frac = (2.0 * r + 1.0) * (r * (r + 1.0) - 3.0 * variance)
        / (6.0 * (variance - (r + 1.0) * (r + 1.0)));
    let weight = ((1 << 24) as f32 / (2.0 * (r + frac) + 1.0)) as i64;
    let r = r as usize;
    let outer = ((1 << 24) - (2 * r + 1) as i64 * weight) / 2;
    let mut line = vec![0; n];
    line[start..start + width].fill(level);
    let mut next = vec![0; n];
    for _ in 0..3 {
        let pos = |i: usize| line[i.min(n - 1)] as i64;
        let mut sum = r as i64 * pos(0) + (0..=r).map(pos).sum::<i64>();
        for (i, v) in next.iter_mut().enumerate() {
            let sides = pos(i.saturating_sub(r + 1)) + pos(i + r + 1);
            *v = ((sum * weight + sides * outer + (1 << 23)) >> 24) as u8;
            sum += pos(i + r + 1) - pos(i.saturating_sub(r));
        }
        std::mem::swap(&mut line, &mut next);
    }
    line
}

/// # Safety
/// dst must be writable for cap bytes and not aliased during the call.
#[no_mangle]
pub unsafe extern "C" fn shadow_alpha(
    dst: *mut u8,
    cap: usize,
    w: usize,
    h: usize,
    m: usize,
    radius: f32,
) -> i32 {
    if m > 4096
        || !valid(w, h)
        || !valid(w + m, h + m)
        || dst.is_null()
        || cap != (w + m) * (h + m)
        || !(0.0..=1024.0).contains(&radius)
    {
        return -1;
    }
    let dst = slice::from_raw_parts_mut(dst, cap);
    let x = profile(w + m, m / 2, w, 140, radius);
    let mut columns = vec![Vec::new(); 256];
    let mut runs = Vec::new();
    let mut begin = 0;
    while begin < x.len() {
        let value = x[begin] as usize;
        let mut end = begin + 1;
        while end < x.len() && x[end] == x[begin] {
            end += 1;
        }
        if columns[value].is_empty() {
            columns[value] = profile(h + m, m / 2 + m / 8, h, value as u8, radius);
        }
        runs.push((begin, end, value));
        begin = end;
    }
    rows(dst, w + m, |y, row| {
        for &(a, b, v) in &runs {
            row[a..b].fill(columns[v][y]);
        }
    });
    0
}

#[cfg(feature = "pipeline")]
mod pipeline;
#[cfg(feature = "pipeline")]
mod pixels;
