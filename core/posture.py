"""Namuna rasm va videolardan o'rganib, xodim ishlayotgan yoki ishlamayotganini aniqlash.

Odamning atrofi bilan kesilgan rasmi CLIP modelida 512 sonli izga aylanadi. Namunalar izi ustida kichik chiziqli
ajratgich (ridge) quriladi: natija musbat bo'lsa ishlayapti, manfiy bo'lsa ishlamayapti."""
import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

from .classes import PERSON
from .imageio import imread, imwrite
from .paths import MODELS, SAMPLES

SIZE = 224
KINDS = ("work", "idle")
VIDEO = (".mp4", ".avi", ".mkv", ".mov", ".webm", ".m4v", ".3gp", ".mpg", ".mpeg", ".wmv")
IMAGE = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
_MEAN = np.array((.4815, .4578, .4082), np.float32)
_STD = np.array((.2686, .2613, .2758), np.float32)


def crop(img, box):
    """Odam va uning yon-atrofi (stol, klaviatura ham ko'rinsin): kvadrat, chetidan chiqqan joyi kulrang"""
    H, W = img.shape[:2]
    x1, y1, x2, y2 = map(float, box)
    w, h = x2 - x1, y2 - y1
    s = max(1.7 * w, 1.3 * h, 8)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    a, b, c, d = int(cx - s / 2), int(cy - s / 2), int(cx + s / 2), int(cy + s / 2)
    q = img[max(0, b):min(H, d), max(0, a):min(W, c)]
    if not q.size:
        return np.full((SIZE, SIZE, 3), 114, np.uint8)
    q = cv2.copyMakeBorder(q, max(0, -b), max(0, d - H), max(0, -a), max(0, c - W), cv2.BORDER_CONSTANT,
                           value=(114, 114, 114))
    return cv2.resize(q, (SIZE, SIZE), interpolation=cv2.INTER_AREA if q.shape[0] > SIZE else cv2.INTER_LINEAR)


def fit(X, y, lam=.3):
    """Ridge: kam namunada ham barqaror. Sinflar soni teng bo'lmasa, og'irlik bilan tenglashtiriladi"""
    mu = (X[y > 0].mean(0) + X[y < 0].mean(0)) / 2          # chegara ikki turning o'rtasida, soniga bog'liq emas
    G = X - mu
    n = len(y)
    weight = np.where(y > 0, .5 * n / max(1, (y > 0).sum()), .5 * n / max(1, (y < 0).sum()))
    a = np.linalg.solve(G @ G.T + np.diag(.3 * lam / weight), y)
    w = G.T @ a
    return w, -float(mu @ w)


class Posture:
    def __init__(self, db):
        self.db = db
        self.sess = None
        self.lock = threading.Lock()
        self.model = None                 # (vektor, siljish) yoki None: namuna yetarli emas
        self.quality = None               # o'z namunalarida tekshirilgan aniqlik, 0..1
        self.reload()

    # --- iz
    def embed(self, crop_img):
        with self.lock:
            if self.sess is None:
                so = ort.SessionOptions()
                so.log_severity_level = 4
                so.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 4) // 2))
                so.add_session_config_entry("session.intra_op.allow_spinning", "0")
                self.sess = ort.InferenceSession(str(MODELS / "holat.onnx"), so, providers=["CPUExecutionProvider"])
            x = ((crop_img[:, :, ::-1].astype(np.float32) / 255 - _MEAN) / _STD).transpose(2, 0, 1)[None]
            v = self.sess.run(None, {"pixel_values": x})[0][0]
        return v / (np.linalg.norm(v) + 1e-9)

    # --- o'rganish
    def reload(self):
        rows = self.db.q("SELECT kind,src,emb FROM examples")
        y = np.array([1. if r["kind"] == "work" else -1. for r in rows])
        self.model = self.quality = None
        if not ((y > 0).any() and (y < 0).any()):
            return
        X = np.stack([np.frombuffer(r["emb"], np.float32) for r in rows]).astype(np.float64)
        self.model = fit(X, y)
        self.quality = self._check(X, y, np.array([r["src"] for r in rows]))

    @staticmethod
    def _check(X, y, src):
        """Har manbani (rasm yoki video) navbat bilan chetga olib, qolganidan o'rganib tekshiradi"""
        hit = {1.: [], -1.: []}
        for s in dict.fromkeys(src):
            m = src == s
            if not ((y[~m] > 0).any() and (y[~m] < 0).any()):
                return None                           # bir turda bittagina manba: hali tekshirib bo'lmaydi
            w, b = fit(X[~m], y[~m])
            hit[y[m][0]] += list(((X[m] @ w + b) > 0) == (y[m] > 0))
        return float(np.mean([np.mean(v) for v in hit.values()]))

    def score(self, img, box):
        """> 0 ishlayapti, < 0 ishlamayapti"""
        m = self.model
        return None if m is None else float(self.embed(crop(img, box)) @ m[0] + m[1])

    # --- namuna qo'shish
    def add(self, kind, name, shots):
        """shots: kesilgan rasmlar. Deyarli bir xillari tashlanadi. -> nechta qo'shildi"""
        src, embs = f"{time.time():.3f}|{name}", []
        d = SAMPLES / f"{int(time.time() * 1000)}"
        d.mkdir(parents=True, exist_ok=True)
        for c in shots:
            v = self.embed(c)
            if any(float(v @ o) > .995 for o in embs):
                continue
            p = d / f"{len(embs):03d}.jpg"
            imwrite(p, c)
            embs.append(v)
            self.db.x("INSERT INTO examples(kind,src,path,emb) VALUES(?,?,?,?)", kind, src, str(p),
                      v.astype(np.float32).tobytes())
        self.reload()
        return len(embs)

    def sources(self, kind):
        """[{src, name, n, path}] oxirgi qo'shilgani birinchi"""
        out = self.db.q("SELECT src,COUNT(*) n,MIN(path) path FROM examples WHERE kind=? GROUP BY src "
                        "ORDER BY MAX(id) DESC", kind)
        for r in out:
            r["name"] = r["src"].split("|", 1)[1]
        return out

    def remove(self, src):
        for r in self.db.q("SELECT path FROM examples WHERE src=?", src):
            p = Path(r["path"])
            p.unlink(missing_ok=True)
            try:
                p.parent.rmdir()
            except OSError:
                pass                                  # papkada hali rasm bor
        self.db.x("DELETE FROM examples WHERE src=?", src)
        self.reload()


def biggest_person(det, img, near=None):
    """Kadrdagi eng katta odamning kesilgan rasmi (near berilsa o'shanga eng yaqini)"""
    P = [d for d in det(img, .35) if d[0] == PERSON]
    if not P:
        return None, None
    if near is not None:
        k = min(P, key=lambda d: abs((d[2] + d[4]) / 2 - near[0]) + abs((d[3] + d[5]) / 2 - near[1]))
    else:
        k = max(P, key=lambda d: (d[4] - d[2]) * (d[5] - d[3]))
    return crop(img, k[2:]), ((k[2] + k[4]) / 2, (k[3] + k[5]) / 2)


def shots_from_file(path, det, most=40):
    """Rasm yoki video fayl -> odam kesimlari"""
    path = Path(path)
    if path.suffix.lower() not in VIDEO:
        img = imread(path)
        c = biggest_person(det, img)[0] if img is not None else None
        return [] if c is None else [c, c[:, ::-1].copy()]             # ko'zgu aksi ham: chap-o'ngga bog'lanib qolmasin
    cap, out, near = cv2.VideoCapture(str(path)), [], None
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
        step = max(1, int(max(fps * .4, total / most)))
        n = 0
        while len(out) < most:
            if not cap.grab():
                break
            if n % step == 0:
                ok, f = cap.retrieve()
                if ok:
                    c, near2 = biggest_person(det, f, near)
                    if c is not None:
                        out.append(c)
                        near = near2
            n += 1
    finally:
        cap.release()
    return out
