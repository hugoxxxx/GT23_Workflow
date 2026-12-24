//! Windows x64. Classic light, normal orientation, 4:4:4 JPEG.
use super::{resize_rgb, shadow_alpha, valid};
use std::{ffi::c_void, ptr, slice, thread, time::Instant};
type H = *mut c_void;

#[link(name = "turbojpeg", kind = "dylib")]
extern "C" {
    fn tj3Init(kind: i32) -> H;
    fn tj3Destroy(h: H);
    fn tj3Set(h: H, key: i32, value: i32) -> i32;
    fn tj3Get(h: H, key: i32) -> i32;
    fn tj3DecompressHeader(h: H, src: *const u8, len: usize) -> i32;
    fn tj3Decompress8(
        h: H,
        src: *const u8,
        len: usize,
        dst: *mut u8,
        stride: i32,
        format: i32,
    ) -> i32;
    fn tj3Compress8(
        h: H,
        src: *const u8,
        w: i32,
        stride: i32,
        height: i32,
        format: i32,
        out: *mut *mut u8,
        len: *mut usize,
    ) -> i32;
    fn tj3Free(buf: *mut u8);
}
#[link(name = "lcms2", kind = "dylib")]
extern "C" {
    fn cmsOpenProfileFromMem(p: *const u8, len: u32) -> H;
    fn cmsCloseProfile(p: H) -> i32;
    fn cmsCreateTransform(src: H, fmt: u32, dst: H, outfmt: u32, intent: u32, flags: u32) -> H;
    fn cmsDoTransform(t: H, src: *const u8, dst: *mut u8, count: u32);
    fn cmsDeleteTransform(t: H);
}
struct Codec(H);
impl Drop for Codec {
    fn drop(&mut self) {
        unsafe { tj3Destroy(self.0) }
    }
}
fn codec(kind: i32) -> Result<Codec, i32> {
    let h = unsafe { tj3Init(kind) };
    if h.is_null() {
        Err(1)
    } else {
        Ok(Codec(h))
    }
}
fn color(rgb: &mut [u8], src: &[u8], dst: &[u8]) -> bool {
    const RGB: u32 = (4 << 16) | (3 << 3) | 1;
    unsafe {
        let a = cmsOpenProfileFromMem(src.as_ptr(), src.len() as u32);
        let b = cmsOpenProfileFromMem(dst.as_ptr(), dst.len() as u32);
        let t = if a.is_null() || b.is_null() {
            ptr::null_mut()
        } else {
            cmsCreateTransform(a, RGB, b, RGB, 0, 0)
        };
        if !a.is_null() {
            cmsCloseProfile(a);
        }
        if !b.is_null() {
            cmsCloseProfile(b);
        }
        if t.is_null() {
            return false;
        }
        cmsDoTransform(t, rgb.as_ptr(), rgb.as_mut_ptr(), (rgb.len() / 3) as u32);
        cmsDeleteTransform(t);
        true
    }
}

#[repr(C)]
pub struct Job {
    w: usize,
    h: usize,
    ow: usize,
    oh: usize,
    cw: usize,
    ch: usize,
    x: usize,
    y: usize,
    jpeg: *const u8,
    len: usize,
    icc: *const u8,
    icc_len: usize,
    srgb: *const u8,
    srgb_len: usize,
    footer: *const u8,
    footer_len: usize,
    exif: *const u8,
    exif_len: usize,
    out: *mut u8,
    cap: usize,
    written: usize,
    ms: [f64; 5],
}
fn mark(start: &mut Instant) -> f64 {
    let t = start.elapsed().as_secs_f64() * 1000.;
    *start = Instant::now();
    t
}
unsafe fn render(j: &mut Job, quality: i32, margin: usize) -> Result<(), i32> {
    if margin == 0 || margin > 256 || margin % 2 != 0 {
        return Err(2);
    }
    let pad = margin / 2;
    let mut t = Instant::now();
    let (w, h, ow, oh, cw, ch, x, y) = (j.w, j.h, j.ow, j.oh, j.cw, j.ch, j.x, j.y);
    if !(1..=100).contains(&quality)
        || !valid(w, h)
        || !valid(ow, oh)
        || !valid(cw, ch)
        || !valid(cw + margin, ch + margin)
        || x == 0
        || y == 0
        || x >= cw
        || y >= ch
        || x + ow >= cw
        || y + oh >= ch
        || j.footer_len != (ch - y - oh - 1) * cw * 3
        || j.icc_len > 4_000_000
        || j.srgb_len > 65519
        || j.exif_len > 65533
        || [j.jpeg, j.icc, j.srgb, j.footer, j.exif, j.out.cast_const()]
            .iter()
            .any(|p| p.is_null())
    {
        return Err(2);
    }
    let dst = slice::from_raw_parts(j.srgb, j.srgb_len);
    let rgb = decode(
        slice::from_raw_parts(j.jpeg, j.len),
        (w, h),
        slice::from_raw_parts(j.icc, j.icc_len),
        dst,
        &mut t,
        &mut j.ms,
    )?;
    let mut photo = vec![0; ow * oh * 3];
    if resize_rgb(
        rgb.as_ptr(),
        rgb.len(),
        w,
        h,
        photo.as_mut_ptr(),
        photo.len(),
        ow,
        oh,
    ) != 0
    {
        return Err(6);
    }
    drop(rgb);
    j.ms[2] = mark(&mut t);
    let (fw, fh) = (cw + margin, ch + margin);
    let mut alpha = vec![0; fw * fh];
    if shadow_alpha(
        alpha.as_mut_ptr(),
        alpha.len(),
        cw,
        ch,
        margin,
        margin as f32 / 4.0,
    ) != 0
    {
        return Err(7);
    }
    let mut frame = vec![255; fw * fh * 3];
    let footer = slice::from_raw_parts(j.footer, j.footer_len);
    super::rows(&mut frame, fw * 3, |r, line| {
        let a = &alpha[r * fw..(r + 1) * fw];
        for col in (0..pad).chain(fw - pad..fw) {
            line[col * 3..col * 3 + 3].fill(255 - a[col]);
        }
        let inner = &mut line[3 * pad..3 * pad + cw * 3];
        if r < pad || r >= fh - pad {
            for (px, &v) in inner.chunks_exact_mut(3).zip(&a[pad..]) {
                px.fill(255 - v)
            }
        } else if r >= pad + y + oh + 1 {
            let off = (r - pad - y - oh - 1) * cw * 3;
            inner.copy_from_slice(&footer[off..off + cw * 3])
        } else if r >= pad + y - 1 {
            inner[(x - 1) * 3..(x + ow + 1) * 3].fill(238);
            if r >= pad + y && r < pad + y + oh {
                let off = (r - pad - y) * ow * 3;
                inner[x * 3..(x + ow) * 3].copy_from_slice(&photo[off..off + ow * 3]);
            }
        }
    });
    drop(photo);
    drop(alpha);
    j.ms[3] = mark(&mut t);
    let c = codec(0)?;
    let mut buf = ptr::null_mut();
    let mut n = 0;
    if tj3Set(c.0, 3, quality) != 0 || tj3Set(c.0, 4, 0) != 0 {
        return Err(8);
    }
    let rc = tj3Compress8(
        c.0,
        frame.as_ptr(),
        fw as i32,
        0,
        fh as i32,
        0,
        &mut buf,
        &mut n,
    );
    if rc != 0 || buf.is_null() || n < 20 || n + 22 + j.exif_len + dst.len() > j.cap {
        if !buf.is_null() {
            tj3Free(buf)
        }
        return Err(9);
    }
    let enc = slice::from_raw_parts(buf, n);
    if enc[2..6] != [255, 224, 0, 16] {
        tj3Free(buf);
        return Err(10);
    }
    let out = slice::from_raw_parts_mut(j.out, j.cap);
    let mut pos = 0;
    let mut append = |data: &[u8]| {
        out[pos..pos + data.len()].copy_from_slice(data);
        pos += data.len()
    };
    append(&enc[..20]);
    if j.exif_len != 0 {
        append(&[255, 225]);
        append(&((j.exif_len + 2) as u16).to_be_bytes());
        append(slice::from_raw_parts(j.exif, j.exif_len));
    }
    append(&[255, 226]);
    append(&((dst.len() + 16) as u16).to_be_bytes());
    append(b"ICC_PROFILE\0\x01\x01");
    append(dst);
    append(&enc[20..]);
    tj3Free(buf);
    j.written = pos;
    j.ms[4] = mark(&mut t);
    Ok(())
}
/// # Safety
/// Exclusive job, live immutable inputs and disjoint writable output for their declared lengths.
#[no_mangle]
pub unsafe extern "C" fn light_jpeg(job: *mut Job) -> i32 {
    gt23_light_v1(job, std::mem::size_of::<Job>(), 95)
}

/// # Safety
/// job points to a live exclusive Job, with disjoint input and output buffers.
#[no_mangle]
pub unsafe extern "C" fn gt23_light_v1(job: *mut Job, size: usize, quality: i32) -> i32 {
    gt23_light_v2(job, size, quality, 80)
}

/// # Safety
/// Same ownership rules as gt23_light_v1. Margin is the total shadow extension.
#[no_mangle]
pub unsafe extern "C" fn gt23_light_v2(
    job: *mut Job,
    size: usize,
    quality: i32,
    margin: usize,
) -> i32 {
    if job.is_null() || size != std::mem::size_of::<Job>() {
        return -1;
    }
    (*job).written = 0;
    match std::panic::catch_unwind(|| render(&mut *job, quality, margin)) {
        Ok(Ok(())) => 0,
        Ok(Err(e)) => e,
        Err(_) => -2,
    }
}

pub(super) unsafe fn decode(
    jpeg: &[u8],
    (w, h): (usize, usize),
    src: &[u8],
    dst: &[u8],
    t: &mut Instant,
    ms: &mut [f64; 5],
) -> Result<Vec<u8>, i32> {
    let d = codec(1)?;
    if tj3Set(d.0, 0, 1) != 0
        || tj3DecompressHeader(d.0, jpeg.as_ptr(), jpeg.len()) != 0
        || tj3Get(d.0, 5) != w as i32
        || tj3Get(d.0, 6) != h as i32
    {
        return Err(3);
    }
    let mut rgb = vec![0; w * h * 3];
    if tj3Decompress8(d.0, jpeg.as_ptr(), jpeg.len(), rgb.as_mut_ptr(), 0, 0) != 0 {
        return Err(4);
    }
    drop(d);
    ms[0] = mark(t);
    let ok = src.is_empty()
        || thread::scope(|s| {
            let workers: Vec<_> = rgb
                .chunks_mut(h.div_ceil(6) * w * 3)
                .map(|part| s.spawn(move || color(part, src, dst)))
                .collect();
            workers.into_iter().all(|p| p.join().unwrap_or(false))
        });
    if !ok {
        return Err(5);
    }
    ms[1] = mark(t);
    Ok(rgb)
}
