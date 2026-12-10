# -*- coding: utf-8 -*-
"""Phần xử lý ảnh (chỉ numpy) cho SkinTool. Không phụ thuộc Maya/Qt để test được độc lập."""
try:
    import numpy as np
except ImportError:  # Maya 2022: skin_tool._need_np() se cai va gan lai np
    np = None

BASE_W, BASE_H = 2048, 1024  # toạ độ ô mặt được nhập theo kích thước 2048x1024


def scale_rect(rect, w, h):
    x, y, rw, rh = rect
    sx, sy = w / float(BASE_W), h / float(BASE_H)
    x0, y0 = int(round(x * sx)), int(round(y * sy))
    x1, y1 = int(round((x + rw) * sx)), int(round((y + rh) * sy))
    return max(0, x0), max(0, y0), min(w, x1), min(h, y1)


def skin_mask(a, skin, tol):
    """Pixel có màu gần màu da (|R-r|,|G-g|,|B-b| <= tol) và không trong suốt."""
    d = np.abs(a[..., :3].astype(np.int16) - np.array(skin, np.int16)[None, None, :])
    return (d.max(axis=-1) <= tol) & (a[..., 3] > 0)


def bg_erase(a, skin, tol_pct, region=None, kmin=0.45, kmax=1.15):
    """Giống Background Eraser (Discontiguous): xoá màu da kể cả vùng da bị đổ bóng, viền mềm + khử màu viền."""
    h,w=a.shape[:2]
    p=a[...,:3].astype(np.float32); s=np.array(skin,np.float32)
    k=(p@s)/(s@s)
    r=np.abs(p-k[...,None]*s).max(-1)
    t1=tol_pct*255/100*0.4; t2=t1*2
    ok=(k>=kmin)&(k<=kmax)&(a[...,3]>0)
    if region is not None:
        x0,y0,x1,y1=region; R=np.zeros((h,w),bool); R[y0:y1,x0:x1]=True; ok&=R
    hard=ok&(r<=t1)
    # dải viền: nằm cạnh vùng xoá (2px)
    near=hard.copy()
    for _ in range(2):
        n=near.copy(); n[1:]|=near[:-1]; n[:-1]|=near[1:]; n[:,1:]|=near[:,:-1]; n[:,:-1]|=near[:,1:]; near=n
    soft=ok&~hard&(r<=t2)&near
    out=a.copy()
    out[...,3][hard]=0
    al=np.clip((r-t1)/(t2-t1),0,1)
    ys,xs=np.nonzero(soft)
    aa=al[ys,xs][:,None]
    bgc=k[ys,xs][:,None]*s
    fg=(p[ys,xs]-(1-aa)*bgc)/np.maximum(aa,1e-3)
    out[ys,xs,:3]=np.clip(fg,0,255).astype(np.uint8)
    out[ys,xs,3]=(a[ys,xs,3]*aa[:,0]).astype(np.uint8)
    return out


def fill_cell(a, cell, skin):
    h, w = a.shape[:2]
    x0, y0, x1, y1 = scale_rect(cell, w, h)
    a[y0:y1, x0:x1, 0:3] = skin
    a[y0:y1, x0:x1, 3] = 255


def clear_cell(a, cell, pad=4):
    h, w = a.shape[:2]
    x, y, rw, rh = cell
    x0, y0, x1, y1 = scale_rect((x - pad, y - pad, rw + 2 * pad, rh + 2 * pad), w, h)
    a[y0:y1, x0:x1, 3] = 0


def paste_face(a, face_rgba_resized, rect):
    """Alpha-over ảnh face (đã resize đúng kích thước rect) lên a."""
    h, w = a.shape[:2]
    x0, y0, x1, y1 = scale_rect(rect, w, h)
    f = face_rgba_resized[: y1 - y0, : x1 - x0].astype(np.float32) / 255.0
    dst = a[y0:y1, x0:x1].astype(np.float32) / 255.0
    fa = f[..., 3:4]
    da = dst[..., 3:4]
    out_a = fa + da * (1 - fa)
    safe = np.where(out_a == 0, 1, out_a)
    out_rgb = (f[..., :3] * fa + dst[..., :3] * da * (1 - fa)) / safe
    a[y0:y1, x0:x1, :3] = np.clip(out_rgb * 255 + 0.5, 0, 255).astype(np.uint8)
    a[y0:y1, x0:x1, 3] = np.clip(out_a[..., 0] * 255 + 0.5, 0, 255).astype(np.uint8)


def face_target_size(rect, w, h):
    x0, y0, x1, y1 = scale_rect(rect, w, h)
    return x1 - x0, y1 - y0


def process(src, mode, skin, tol_pct, cell, face_rect, face=None, upscale=None, resize=None,
            skin_cells=(), erase_region=(0, 0, 1536, 1024)):
    """
    src        : np.uint8 HxWx4 (RGBA) texture gốc
    mode       : 'TH1' (game skin thường) | 'TH2' (game Outfits đổi màu da)
    tol_pct    : dung sai % như Background Eraser của Photoshop (mặc định 20)
    face       : np.uint8 RGBA ảnh face (hoặc None)
    upscale    : hàm(np RGBA) -> np RGB đã làm nét x2 (hoặc None)
    resize     : hàm(np 2D/3D uint8, (w,h)) -> np đã resize mượt
    skin_cells : các ô chỉ là màu da (TH1: tô màu da, TH2: xoá)
    erase_region: vùng được phép xoá màu da (TH2), theo toạ độ 2048x1024
    Thứ tự: (TH1 tô ô mặt) -> làm nét -> xoá màu da / tô ô mặt ở độ phân giải cuối -> dán face
    """
    a = src.copy()
    if mode == 'TH1':
        fill_cell(a, cell, skin)          # xoá mặt cũ trước khi làm nét
        for sc in skin_cells:
            fill_cell(a, sc, skin)

    if upscale is not None:
        up = upscale(a)
        W, H = a.shape[1] * 2, a.shape[0] * 2
        if up.shape[1] != W or up.shape[0] != H:
            up = resize(up, (W, H))
        out = np.zeros((H, W, 4), np.uint8)
        out[..., :3] = up[..., :3]
        out[..., 3] = resize(np.ascontiguousarray(a[..., 3]), (W, H))  # giữ vùng trong suốt của ảnh gốc
    else:
        out = a

    if mode == 'TH1':
        fill_cell(out, cell, skin)        # ô mặt sắc nét ở độ phân giải cuối
        for sc in skin_cells:
            fill_cell(out, sc, skin)
    else:
        h, w = out.shape[:2]
        out = bg_erase(out, skin, tol_pct, scale_rect(erase_region, w, h))
        clear_cell(out, cell)
        for sc in skin_cells:
            clear_cell(out, sc)

    if face is not None:
        tw, th = face_target_size(face_rect, out.shape[1], out.shape[0])
        paste_face(out, resize(face, (tw, th)), face_rect)
    return out
