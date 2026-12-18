"""Media for a realised plan: every picture a shot names, treated in the house look and written into the render's
public dir, with the sidecar json the plan lint reads (`<src>.json`: what kind of picture it is).

- stage photos (photo_prop / portrait_frame): the house grade (`treatment.treat`), `photos/<id>.jpg`;
- full-bleed stills: graded and cover-cropped to 1920x1080, `stills/<id>.jpg` (sidecar kind `still`);
- archive prints: graded `archive`, mounted as a print on paper, `prints/<id>.jpg` (sidecar kind `print`);
- page scans: the evidence stage's page render mounted as a document, `pages/<ev>.jpg` (sidecar kind `evidence`),
  with the passage's centre returned so the camera can push to it;
- clips: one window of a licensed clip, pillarbox removed, LUT + grain, `clips/<id>_<offset>.mp4` (kind `footage`);
- plates: depth layers and lamps (`plate_depth.plate_props`), `plates/`;
- doc thumbs: the page or slide cropped around the passage on a portrait sheet, with the passage mark.

Everything is keyed by its inputs and skipped when already made (re-planning costs nothing here).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np

W, H = 1920, 1080
THUMB_W, THUMB_H = 412, 532


def _key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, default=str, sort_keys=True).encode()).hexdigest()[:12]


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s)


class Media:
    def __init__(self, public: Path, *, fps: int = 30, dry: bool = False):
        self.pub = Path(public)
        self.fps = fps
        self.dry = dry          # paths and sidecars only (lint without making media)
        self.pub.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ helpers
    def _fresh(self, out: Path, key: str) -> bool:
        stamp = out.with_suffix(out.suffix + ".key")
        return out.exists() and stamp.exists() and stamp.read_text() == key

    def _stamp(self, out: Path, key: str) -> None:
        out.with_suffix(out.suffix + ".key").write_text(key)

    def sidecar(self, src: str, data: dict) -> None:
        p = self.pub / Path(src).with_suffix(".json")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data))

    @staticmethod
    def _read(path: Path):
        import cv2
        img = cv2.imread(str(path))
        if img is None:
            raise FileNotFoundError(f"cannot read image {path}")
        return img

    # ------------------------------------------------------------ pictures
    def photo(self, file: Path, asset: str, *, archive: bool = False) -> str:
        """A real photo graded for a Stage print or portrait."""
        import cv2
        from ..treatment import treat
        rel = f"photos/{_safe(asset)}.jpg"
        out = self.pub / rel
        key = _key("photo", str(file), archive, 1)
        if not self.dry and not self._fresh(out, key):
            out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(out), treat(self._read(file), "archive" if archive else "photo"),
                        [cv2.IMWRITE_JPEG_QUALITY, 93])
            self._stamp(out, key)
        return rel

    def still(self, file: Path, asset: str, *, archive: bool = False, focus=(0.5, 0.5)) -> str:
        """A real photo full-bleed (cover crop), graded."""
        import cv2
        from ..treatment import mount, treat
        rel = f"stills/{_safe(asset)}.jpg"
        out = self.pub / rel
        key = _key("still", str(file), archive, list(focus), 1)
        if not self.dry and not self._fresh(out, key):
            out.parent.mkdir(parents=True, exist_ok=True)
            img = treat(self._read(file), "archive" if archive else "photo")
            cv2.imwrite(str(out), mount(img, "full", focus=tuple(focus)), [cv2.IMWRITE_JPEG_QUALITY, 93])
            self._stamp(out, key)
        self.sidecar(rel, {"kind": "still", "src": asset})
        return rel

    def print_(self, file: Path, asset: str) -> str:
        """An archive photo as a print on paper (border, contact shadow, a slight tilt)."""
        import cv2
        from ..treatment import mount, treat
        rel = f"prints/{_safe(asset)}.jpg"
        out = self.pub / rel
        key = _key("print", str(file), 1)
        if not self.dry and not self._fresh(out, key):
            out.parent.mkdir(parents=True, exist_ok=True)
            tilt = (int(hashlib.md5(asset.encode()).hexdigest(), 16) % 3 - 1) * 0.8
            img = treat(self._read(file), "archive")
            cv2.imwrite(str(out), mount(img, "print", tilt=tilt), [cv2.IMWRITE_JPEG_QUALITY, 93])
            self._stamp(out, key)
        self.sidecar(rel, {"kind": "print", "src": asset})
        return rel

    def page(self, page_png: Path, rects: list, ev_id: str) -> tuple[str, tuple[float, float]]:
        """A document page mounted on the desk; returns (src, the passage centre as 0..1 of the frame)."""
        import cv2
        from ..treatment import mount, treat
        rel = f"pages/{_safe(ev_id)}.jpg"
        out = self.pub / rel
        img = None
        h, w = 0, 0
        if Path(page_png).exists():
            img = self._read(page_png)
            h, w = img.shape[:2]
        key = _key("page", str(page_png), 1)
        if not self.dry and img is not None and not self._fresh(out, key):
            out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(out), mount(treat(img, "document"), "document"), [cv2.IMWRITE_JPEG_QUALITY, 93])
            self._stamp(out, key)
        self.sidecar(rel, {"kind": "evidence", "src": f"page:{ev_id}"})
        focus = (0.5, 0.45)
        if img is not None and rects:
            # where mount() put the page: scaled to fit 0.92 W x 0.86 H (never past 1.6x), centred
            s = min(W * 0.92 / w, H * 0.86 / h, 1.6)
            r = np.array(rects, float)
            cx = (r[:, 0].min() + (r[:, 0] + r[:, 2]).max()) / 2
            cy = (r[:, 1].min() + (r[:, 1] + r[:, 3]).max()) / 2
            fx = ((W - w * s) / 2 + cx * s) / W
            fy = ((H - h * s) / 2 + cy * s) / H
            focus = (round(float(np.clip(fx, 0.1, 0.9)), 3), round(float(np.clip(fy, 0.1, 0.9)), 3))
        return rel, focus

    def clip(self, file: Path, asset: str, offset: float, seconds: float, *, archive: bool = False) -> str:
        """One window of a licensed clip: pillarbox/letterbox removed, cover-scaled to 1920x1080 at the plan fps,
        the house LUT and grain."""
        from ..treatment import PRESETS, ffmpeg_filter
        rel = f"clips/{_safe(asset)}_{offset:g}.mp4"
        out = self.pub / rel
        key = _key("clip", str(file), round(offset, 3), round(seconds, 3), archive, 1)
        if not self.dry and not self._fresh(out, key):
            out.parent.mkdir(parents=True, exist_ok=True)
            preset = "archive" if archive else "video"
            lut = self.pub / f"house_{preset}.cube"
            if not lut.exists():
                PRESETS[preset].write_cube(lut)
            crop = self._cropdetect(file, offset)
            vf = ((f"crop={crop}," if crop else "") + "scale=1920:1080:force_original_aspect_ratio=increase,"
                  f"crop=1920:1080,fps={self.fps}," + ffmpeg_filter(lut, preset) +
                  ",tpad=stop_mode=clone:stop_duration=0.5")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{offset:.3f}", "-i", str(file), "-vf", vf,
                            "-t", f"{seconds + 0.3:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                            "-pix_fmt", "yuv420p", str(out)], check=True)
            self._stamp(out, key)
        self.sidecar(rel, {"kind": "footage", "src": f"clip:{asset}@{offset:g}"})
        return rel

    @staticmethod
    def _cropdetect(file: Path, offset: float) -> str | None:
        """The picture inside black bars, if the clip has them (a 4:3 film in a 16:9 file)."""
        try:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", f"{offset + 0.5:.2f}", "-i", str(file), "-t", "2",
                                "-vf", "cropdetect=24:2:0", "-f", "null", "-"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return None
        found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
        if not found:
            return None
        cw, ch, x, y = map(int, found[-1])
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                "-of", "csv=p=0", str(file)], capture_output=True, text=True)
        try:
            fw, fh = map(int, probe.stdout.strip().split(",")[:2])
        except ValueError:
            return None
        if cw >= fw - 8 and ch >= fh - 8:
            return None
        return f"{cw}:{ch}:{x}:{y}"

    def plate(self, file: Path) -> dict:
        """Depth layers and lights for a house plate."""
        from ..plate_depth import plate_props
        if self.dry:
            return {"src": f"plates/{Path(file).name}"}
        return plate_props(Path(file), self.pub, "plates", push="in")

    def thumb(self, ev_id: str, *, capture: str | None, rects: list | None, page: str | None,
              page_rects: list | None) -> tuple[str, dict] | None:
        """The paper prop beside a doc quote: the page (or slide) cropped around the passage, with its mark."""
        import cv2
        src, rr = (page, page_rects) if page and page_rects else (capture, rects)
        if not src or not rr or not Path(src).exists():
            return None
        rel = f"thumbs/{_safe(ev_id)}.jpg"
        out = self.pub / rel
        img = self._read(Path(src))
        Hh, Ww = img.shape[:2]
        r = np.array(rr, float)
        x0, y0 = r[:, 0].min(), r[:, 1].min()
        x1, y1 = (r[:, 0] + r[:, 2]).max(), (r[:, 1] + r[:, 3]).max()
        SW, SH = THUMB_W * 3, THUMB_H * 3
        cw = min(Ww, max((x1 - x0) * 1.2, Ww * 0.62))
        left = int(np.clip((x0 + x1) / 2 - cw / 2, 0, Ww - cw))
        piece = img[:, left:left + int(cw)]
        k = SW / piece.shape[1]
        piece = cv2.resize(piece, (SW, max(1, int(piece.shape[0] * k))), interpolation=cv2.INTER_AREA)
        top = int(SH * 0.42 - (y0 + y1) / 2 * k)
        top = int(np.clip(top, SH - piece.shape[0], 0)) if piece.shape[0] > SH else int(np.clip(top, 0, SH - piece.shape[0]))
        mx, my = (x0 - left) * k, y0 * k + top
        mark = {"x": max(0.0, (mx - 10) / SW), "y": max(0.0, (my - 8) / SH), "w": min(1.0, ((x1 - x0) * k + 20) / SW),
                "h": min(1.0, ((y1 - y0) * k + 16) / SH)}
        mark["w"] = min(mark["w"], 1.0 - mark["x"])
        mark["h"] = min(mark["h"], 1.0 - mark["y"])
        key = _key("thumb", src, rr, 1)
        if not self.dry and not self._fresh(out, key):
            out.parent.mkdir(parents=True, exist_ok=True)
            sheet = np.full((SH, SW, 3), 250, np.uint8)
            a, b = max(0, top), min(SH, top + piece.shape[0])
            sheet[a:b] = piece[a - top:b - top]
            cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
            self._stamp(out, key)
        return rel, {k: round(float(v), 4) for k, v in mark.items()}


__all__ = ["Media"]
