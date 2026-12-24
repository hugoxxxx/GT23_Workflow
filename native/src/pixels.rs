//! Shared input stage for border and contact sheet renderers.
use super::{resample, rows, valid};
use std::{borrow::Cow, slice, time::Instant};

#[repr(C)]
pub struct Pixels {
    w: usize,
    h: usize,
    ow: usize,
    oh: usize,
    orientation: u32,
    jpeg: u32,
    bounds: [f32; 4],
    input: *const u8,
    len: usize,
    icc: *const u8,
    icc_len: usize,
    srgb: *const u8,
    srgb_len: usize,
    output: *mut u8,
    cap: usize,
}

// Map from EXIF-normalised coordinates back to stored pixels.
fn orient(src: &[u8], w: usize, h: usize, code: u32) -> Vec<u8> {
    let stride = if code >= 5 { h } else { w };
    let mut dst = vec![0; src.len()];
    rows(&mut dst, stride * 3, |y, line| {
        for (x, px) in line.chunks_exact_mut(3).enumerate() {
            let (i, j) = match code {
                2 => (w - 1 - x, y),
                3 => (w - 1 - x, h - 1 - y),
                4 => (x, h - 1 - y),
                5 => (y, x),
                6 => (y, h - 1 - x),
                7 => (w - 1 - y, h - 1 - x),
                8 => (w - 1 - y, x),
                _ => (x, y),
            };
            let pos = (j * w + i) * 3;
            px.copy_from_slice(&src[pos..pos + 3]);
        }
    });
    dst
}

unsafe fn process(p: &Pixels) -> Result<(), i32> {
    let (w, h, ow, oh) = (p.w, p.h, p.ow, p.oh);
    let (rw, rh) = if p.orientation >= 5 { (h, w) } else { (w, h) };
    let [l, t, r, b] = p.bounds;
    if !valid(w, h)
        || !valid(ow, oh)
        || !valid(ow, rh)
        || !(1..=8).contains(&p.orientation)
        || !(0. <= l && l < r && r <= rw as f32 && 0. <= t && t < b && b <= rh as f32)
        || p.len == 0
        || p.cap != ow * oh * 3
        || p.icc_len > 4_000_000
        || p.srgb_len > 65519
        || p.input.is_null()
        || p.output.is_null()
        || p.icc.is_null()
        || p.srgb.is_null()
    {
        return Err(2);
    }
    let data = slice::from_raw_parts(p.input, p.len);
    let mut src = match p.jpeg {
        1 => Cow::Owned(super::pipeline::decode(
            data,
            (w, h),
            slice::from_raw_parts(p.icc, p.icc_len),
            slice::from_raw_parts(p.srgb, p.srgb_len),
            &mut Instant::now(),
            &mut [0.; 5],
        )?),
        0 if p.len == w * h * 3 => Cow::Borrowed(data),
        _ => return Err(3),
    };
    if p.orientation != 1 {
        src = Cow::Owned(orient(&src, w, h, p.orientation));
    }
    let dst = slice::from_raw_parts_mut(p.output, p.cap);
    if (rw, rh) == (ow, oh) && p.bounds == [0., 0., rw as f32, rh as f32] {
        dst.copy_from_slice(&src);
    } else {
        resample(&src, (rw, rh), dst, (ow, oh), p.bounds);
    }
    Ok(())
}

/// # Safety
/// Readable request and input buffers, exclusive output buffer, valid during this call.
#[no_mangle]
pub unsafe extern "C" fn gt23_pixels_v1(p: *const Pixels, size: usize) -> i32 {
    if p.is_null() || size != std::mem::size_of::<Pixels>() {
        return -1;
    }
    match std::panic::catch_unwind(|| process(&*p)) {
        Ok(Ok(())) => 0,
        Ok(Err(e)) => e,
        Err(_) => -2,
    }
}
