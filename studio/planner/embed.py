"""Picture relevance by meaning: a local CLIP (ViT-B/32, open weights, int8 ONNX, CPU).

The tag matcher (`moves.Matcher`) knows that a photo is tagged "united"; it cannot tell that a 1956 propeller plane
is not "stuck inside the wreckage". This module embeds every library picture (photos and plates from their files,
footage from one frame per usable window) and every line of narration into CLIP's shared space, and scores a
(line, picture) pair by

    image  - the line against the picture itself (what is actually in frame)
    text   - the line against the asset's caption / metadata (what the archive says it is)

Both are cosine similarities, calibrated to 0..1 per episode (`Relevance.score`): raw CLIP cosines sit in a narrow
band (~0.15-0.35), so each is mapped against the spread of that line's scores over the whole library (a z-score),
then squashed. The tag overlap stays as a weak prior in `moves`.

Weights: openai/clip-vit-base-patch32 (MIT) as exported to ONNX by Xenova/clip-vit-base-patch32, pinned to a
revision and fetched once from huggingface.co into data/models/clip-vit-b32 (`ensure_model`). Embeddings are cached
by content (`studio.cache`, kind "embed"): a library is embedded once, a re-plan costs nothing.

No randomness: the same files and lines give the same scores. If the model cannot be loaded (offline, no weights),
`Relevance.load` returns None and the planner falls back to tags alone (and says so in its report).
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..cache import ROOT, cache

REPO = "Xenova/clip-vit-base-patch32"
REVISION = "6b7c523703ae26e39be4b03774966f8571c7f523"
FILES = {"vision": "onnx/vision_model_quantized.onnx", "text": "onnx/text_model_quantized.onnx",
         "vocab": "vocab.json", "merges": "merges.txt"}
MODEL_DIR = ROOT / "data" / "models" / "clip-vit-b32"
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
VERSION = "clip-b32-int8-1"
ABS_MID, ABS_SCALE = 0.235, 0.02   # raw CLIP cosine: ~0.26+ is a real match for ViT-B/32, ~0.21 is noise


def ensure_model(model_dir: Path = MODEL_DIR) -> Path:
    """The weights on disk (fetched once, pinned revision). Raises on failure."""
    model_dir.mkdir(parents=True, exist_ok=True)
    for rel in FILES.values():
        dst = model_dir / Path(rel).name
        if dst.exists() and dst.stat().st_size > 0:
            continue
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{rel}"
        tmp = dst.with_suffix(dst.suffix + ".part")
        with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.rename(dst)
    return model_dir


# ---------------------------------------------------------------- the CLIP tokenizer (byte-level BPE, as openai/CLIP)

def _bytes_to_unicode() -> dict[int, str]:
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) + list(range(ord("®"), ord("ÿ") + 1))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, map(chr, cs)))


_PAT = re.compile(r"<\|startoftext\|>|<\|endoftext\|>|'s|'t|'re|'ve|'m|'ll|'d|[^\W\d_]+|\d|[^\s\w]+|_+", re.I)


class Tokenizer:
    SOT, EOT, CTX = 49406, 49407, 77

    def __init__(self, model_dir: Path):
        self.encoder = json.loads((model_dir / "vocab.json").read_text())
        merges = (model_dir / "merges.txt").read_text(encoding="utf-8").split("\n")[1:]
        merges = [tuple(m.split()) for m in merges if m.strip()]
        self.ranks = {m: i for i, m in enumerate(merges)}
        self.b2u = _bytes_to_unicode()
        self._cache: dict[str, str] = {}

    def _bpe(self, token: str) -> str:
        if token in self._cache:
            return self._cache[token]
        word = tuple(token[:-1]) + (token[-1] + "</w>",)
        while len(word) > 1:
            pairs = {(word[i], word[i + 1]) for i in range(len(word) - 1)}
            best = min(pairs, key=lambda p: self.ranks.get(p, 1 << 30))
            if best not in self.ranks:
                break
            a, b = best
            out, i = [], 0
            while i < len(word):
                if i < len(word) - 1 and word[i] == a and word[i + 1] == b:
                    out.append(a + b)
                    i += 2
                else:
                    out.append(word[i])
                    i += 1
            word = tuple(out)
        s = " ".join(word)
        self._cache[token] = s
        return s

    def encode(self, text: str) -> list[int]:
        text = re.sub(r"\s+", " ", html.unescape(html.unescape(text))).strip().lower()
        ids = []
        for tok in _PAT.findall(text):
            tok = "".join(self.b2u[b] for b in tok.encode("utf-8"))
            ids += [self.encoder[t] for t in self._bpe(tok).split(" ") if t in self.encoder]
        ids = [self.SOT] + ids[: self.CTX - 2] + [self.EOT]
        return ids


# ---------------------------------------------------------------- the encoders

class Clip:
    def __init__(self, model_dir: Path = MODEL_DIR):
        import onnxruntime as ort
        ensure_model(model_dir)
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 4
        opt.log_severity_level = 3
        self.vision = ort.InferenceSession(str(model_dir / "vision_model_quantized.onnx"), opt,
                                           providers=["CPUExecutionProvider"])
        self.text = ort.InferenceSession(str(model_dir / "text_model_quantized.onnx"), opt,
                                         providers=["CPUExecutionProvider"])
        self.tok = Tokenizer(model_dir)
        self.c = cache("embed")

    @staticmethod
    def _pixels(img) -> np.ndarray:
        from PIL import Image
        im = img.convert("RGB")
        w, h = im.size
        s = 224 / min(w, h)
        im = im.resize((max(224, round(w * s)), max(224, round(h * s))), Image.BICUBIC)
        w, h = im.size
        l, t = (w - 224) // 2, (h - 224) // 2
        a = np.asarray(im.crop((l, t, l + 224, t + 224)), np.float32) / 255.0
        return ((a - MEAN) / STD).transpose(2, 0, 1)

    def image(self, data: bytes) -> np.ndarray:
        """One picture (encoded image bytes) -> unit vector (512)."""
        key = self.c.key(VERSION, "image", data)

        def make() -> bytes:
            import io
            from PIL import Image
            x = self._pixels(Image.open(io.BytesIO(data)))[None]
            v = self.vision.run(None, {"pixel_values": x})[0][0]
            return (v / (np.linalg.norm(v) + 1e-9)).astype(np.float32).tobytes()
        return np.frombuffer(self.c.get_or_make_bytes(key, make, ".f32"), np.float32)

    def texts(self, texts: list[str]) -> np.ndarray:
        """Lines -> unit vectors (n, 512); each cached on its own."""
        out = []
        for t in texts:
            key = self.c.key(VERSION, "text", t)

            def make(t=t) -> bytes:
                ids = np.array([self.tok.encode(t)], np.int64)
                v = self.text.run(None, {"input_ids": ids})[0][0]
                return (v / (np.linalg.norm(v) + 1e-9)).astype(np.float32).tobytes()
            out.append(np.frombuffer(self.c.get_or_make_bytes(key, make, ".f32"), np.float32))
        return np.stack(out) if out else np.zeros((0, 512), np.float32)


def video_frame(path: Path, t: float, width: int = 448) -> bytes:
    """One frame of a clip as JPEG bytes (the picture the window shows)."""
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{max(0.0, t):.2f}", "-i", str(path), "-frames:v",
                           "1", "-vf", f"scale={width}:-2", "-f", "image2", "-c:v", "mjpeg", "-"],
                          capture_output=True, check=True).stdout


# ---------------------------------------------------------------- relevance

def _squash(z: np.ndarray) -> np.ndarray:
    """z-score -> 0..1 (0.5 at the library mean, ~0.88 at +2 SD)."""
    return 1.0 / (1.0 + np.exp(-z))


class Relevance:
    """Per-episode (line, picture) relevance from CLIP. `score(unit_idx, key)` -> (image, caption, combined) in 0..1,
    where key is an asset id (photo/plate) or "asset_id@offset" (a footage window)."""

    def __init__(self, keys: list[str], img: np.ndarray, cap: np.ndarray, lines: np.ndarray, cap_keys: list[str]):
        self.keys = keys
        self.ix = {k: i for i, k in enumerate(keys)}
        self.cap_ix = {k: i for i, k in enumerate(cap_keys)}
        si = lines @ img.T                      # (units, pictures)
        sc = lines @ cap.T if len(cap) else np.zeros((len(lines), 0), np.float32)
        self.raw_img = si
        self.raw_cap = sc

        def calib(s: np.ndarray, absolute: bool = True) -> np.ndarray:
            if s.shape[1] < 2:
                return np.full_like(s, 0.5)
            mu = s.mean(axis=1, keepdims=True)
            sd = s.std(axis=1, keepdims=True) + 1e-6
            if not absolute:   # text-text cosines live in another band: rank within the library only
                return _squash(0.9 * (s - mu) / sd)
            # the absolute level matters too: a line nothing in the library resembles should not get a 0.9 by rank
            absol = np.clip((s - ABS_MID) / ABS_SCALE, -3.0, 3.0)
            return _squash(0.5 * (s - mu) / sd + 0.8 * absol)
        self.img = calib(si)
        self.cap = calib(sc, absolute=False)

    def score(self, u: int, key: str) -> tuple[float, float, float]:
        base = key.split("@")[0]
        i = self.ix.get(key, self.ix.get(base))
        if i is None:
            return 0.5, 0.5, 0.5
        im = float(self.img[u, i])
        j = self.cap_ix.get(base)
        cp = float(self.cap[u, j]) if j is not None else im
        return im, cp, 0.75 * im + 0.25 * cp

    @classmethod
    def load(cls, inp, units, *, say=lambda *_: None) -> "Relevance | None":
        """Embed the episode's library and lines (cached). None if the model is unavailable or no picture has a
        file to look at."""
        if not any(a.kind in ("photo", "video", "portrait", "plate") and a.file and Path(a.file).exists()
                   for a in inp.assets):
            return None
        try:
            clip = _clip()
        except Exception as e:   # offline or no weights: the planner falls back to tags (reported)
            say(f"picture relevance: CLIP unavailable ({type(e).__name__}: {str(e)[:80]}); tags only")
            return None
        keys, vecs, cap_keys, caps = [], [], [], []
        for a in inp.assets:
            if a.kind not in ("photo", "video", "portrait", "plate") or not a.file or not Path(a.file).exists():
                continue
            if a.kind == "video":
                for off, ln in (a.windows or [(0.0, a.duration or 4.0)]):
                    try:
                        vecs.append(clip.image(video_frame(Path(a.file), off + min(ln, 6.0) / 2)))
                        keys.append(f"{a.id}@{off:g}")
                    except Exception:
                        continue
            else:
                try:
                    vecs.append(clip.image(Path(a.file).read_bytes()))
                    keys.append(a.id)
                except Exception:
                    continue
            if a.text:
                cap_keys.append(a.id)
                caps.append(_caption(a.text))
        if not keys:
            return None
        lines = clip.texts([_line(u) for u in units])
        cap = clip.texts(caps)
        return cls(keys, np.stack(vecs), cap, lines, cap_keys)


@lru_cache(maxsize=1)
def _clip() -> Clip:
    return Clip()


def _caption(text: str) -> str:
    t = re.sub(r"\b(cc[- ]by[- ]?(sa)?[- ]?\d\.\d|public domain|wikimedia commons|licen[cs]e\w*)\b", " ", text, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()[:300]


def _line(u) -> str:
    """The narration as CLIP reads it: the line, with the named entities first (they carry the picture)."""
    names = [e.name for e in getattr(u.intent, "entities", []) if getattr(e, "name", None)]
    head = (", ".join(dict.fromkeys(names)) + ": ") if names else ""
    return (head + u.text)[:300]


__all__ = ["Relevance", "Clip", "Tokenizer", "ensure_model", "video_frame"]
