"""Modellar: D-FINE (obyektlar), YuNet (yuz topish), SFace (yuzni tanish)."""
import json
import os
import threading
import time

import cv2
import numpy as np
import onnxruntime as ort

from . import split
from .imageio import imread
from .paths import ASSETS, DATA, MODELS

ort.set_default_logger_severity(4)
SIZE = 640


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


IMG = (1, 3, SIZE, SIZE)
# Videokartada hisoblash usullari, tezidan ishonchlisiga qarab: (nomi, bo'lingan, sessiya sozlamalari, qurilma sozlamalari).
# DirectML ayrim amallarni xato birlashtiradi (onnxruntime #32146), shuning uchun har usul avval sinovdan o'tadi.
NO_FUSION = {"ep.dml.disable_graph_fusion": "1"}
NO_META = {"disable_metacommands": "true"}
MODES = [("to'liq", False, {}, {}),
         ("birlashtirishsiz", False, NO_FUSION, {}),
         ("metabuyruqsiz", False, NO_FUSION, NO_META),
         ("bo'lingan", True, {}, {}),
         ("bo'lingan, birlashtirishsiz", True, NO_FUSION, {}),
         ("bo'lingan, metabuyruqsiz", True, NO_FUSION, NO_META)]


def gpu_name():
    """Windows'dagi videokartalar nomi (jurnal uchun)"""
    try:
        import winreg
        root, out = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}", []
        for i in range(8):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{root}\\{i:04d}") as k:
                    out.append(f"{winreg.QueryValueEx(k, 'DriverDesc')[0]} {winreg.QueryValueEx(k, 'DriverVersion')[0]}")
            except OSError:
                pass
        return "; ".join(out) or "?"
    except ImportError:
        return "?"


class ObjectDetector:
    """Videokarta (DirectML) to'g'ri hisoblasa o'shanda, bo'lmasa protsessorda ishlaydi."""

    def __init__(self, model="auto", device="auto"):
        self.device = "cpu"
        self.run = None
        self.lock = threading.Lock()          # videokarta sessiyasini ikki oqim birga ishlatolmaydi
        if device != "cpu" and "DmlExecutionProvider" in ort.get_available_providers():
            try:
                self._pick_gpu("s" if model == "s" else "m")
            except Exception as e:
                print("Videokarta ishlamadi:", e)
        if self.run is None:
            self.model = "m" if model == "m" else "s"
            s = self._session(str(MODELS / f"objects_{self.model}.onnx"))
            self.run = lambda x: s.run(None, {"pixel_values": x})

    # --- videokarta
    def _pick_gpu(self, name):
        """Usullarni birma-bir sinab, protsessor bilan bir xil natija beradigan eng tezini oladi"""
        path = MODELS / f"objects_{name}.onnx"
        x = self._prep(imread(ASSETS / "sinov.jpg"))          # ichida odam va stullar bor haqiqiy kadr
        cpu = self._session(str(path))
        ref = cpu.run(None, {"pixel_values": x})
        cpu_ms = self._ms(lambda: cpu.run(None, {"pixel_values": x}))
        memo, key = DATA / "videokarta.json", f"{ort.__version__} {name} {gpu_name()}"
        try:
            old = json.loads(memo.read_text("utf-8")).get(key)
        except (OSError, ValueError, AttributeError):
            old = None
        print(f"Videokarta: {gpu_name()}, model {name}, protsessorda {cpu_ms:.0f} ms")
        for m in sorted(MODES, key=lambda m: m[0] != old):    # o'tgan safar yaragan usul birinchi sinaladi
            try:
                run = self._gpu_run(path, m)
                ok, txt = self._compare(run(x), ref)
                ms = self._ms(lambda: run(x)) if ok else 0
            except Exception as e:
                print(f"Videokarta sinovi: {m[0]}: xato {str(e)[:300]}")
                continue
            print(f"Videokarta sinovi: {m[0]}: {'yaxshi' if ok else 'mos kelmadi'}, {txt}" + (f", {ms:.0f} ms" if ok else ""))
            if ok and ms < cpu_ms:
                self.run, self.model, self.device = run, name, "gpu"
                memo.write_text(json.dumps({key: m[0]}), "utf-8")
                return
        self._find_bad(path, x)

    def _gpu_run(self, path, mode):
        _, parts, conf, opts = mode
        if not parts:
            s = self._session(str(path), conf, opts)
            return lambda x: s.run(None, {"pixel_values": x})
        m = split.load(path)
        a = self._session(split.extract(m, {"pixel_values": IMG}, split.CUT), conf, opts)
        b = self._session(split.extract(m, dict(zip(split.CUT, split.CUT_SHAPES)), ["logits", "pred_boxes"]))
        return lambda x: b.run(None, dict(zip(split.CUT, a.run(split.CUT, {"pixel_values": x}))))

    @staticmethod
    def _ms(f, n=5):
        f()
        t = time.perf_counter()
        for _ in range(n):
            f()
        return (time.perf_counter() - t) / n * 1000

    @staticmethod
    def _compare(a, b):
        if not (np.isfinite(a[0]).all() and np.isfinite(a[1]).all()):
            return False, "natijada son emas (nan)"
        pa, pb = _sigmoid(a[0][0]), _sigmoid(b[0][0])
        diff = np.abs(np.sort(pa.max(1)) - np.sort(pb.max(1))).max()
        i, j = pa[:, 1].argmax(), pb[:, 1].argmax()            # eng ishonchli odam ikkalasida bir joyda bo'lsin
        move = np.abs(a[1][0][i] - b[1][0][j]).max()
        return (bool(diff < 0.1 and pa[i, 1] > 0.5 and move < 0.05),
                f"farq {diff:.3f}, odam {pa[i, 1]:.2f}/{pb[j, 1]:.2f}, siljish {move:.3f}")

    def _find_bad(self, path, x):
        """Hech bir usul yaramasa: xato qaysi qatlamdan boshlanganini jurnalga yozadi"""
        m = split.load(path)
        conv = [n.output[0] for n in m.graph.node if n.op_type == "Conv"]
        outs = conv[::max(1, len(conv) // 12)] + split.CUT
        part = split.extract(m, {"pixel_values": IMG}, outs)
        a = self._session(part, {}, {}).run(outs, {"pixel_values": x})
        b = self._session(part).run(outs, {"pixel_values": x})
        for n, p, q in zip(outs, a, b):
            print(f"  {n}: farq {np.abs(p - q).max() / (np.abs(q).max() + 1e-9):.4f}")

    @staticmethod
    def _session(model, conf=None, opts=None):
        """model: fayl yo'li yoki baytlar. conf berilsa videokartada ochiladi"""
        so = ort.SessionOptions()
        so.log_severity_level = 4
        so.add_free_dimension_override_by_name("batch_size", 1)
        so.add_free_dimension_override_by_name("height", SIZE)
        so.add_free_dimension_override_by_name("width", SIZE)
        prov = ["CPUExecutionProvider"]
        if conf is not None:
            so.enable_mem_pattern = False
            so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            for k, v in conf.items():
                so.add_session_config_entry(k, v)
            # ikki videokarta bo'lsa (o'rnatilgan va alohida) kuchlisi olinsin; eski Windows bu tanlovni bilmaydi
            for pick in ({"performance_preference": "high_performance", "device_filter": "gpu"}, {}):
                s = ort.InferenceSession(model, so, providers=[("DmlExecutionProvider", {**pick, **opts})] + prov)
                if "DmlExecutionProvider" in s.get_providers():
                    return s
            raise RuntimeError("DirectML ishga tushmadi")
        n = os.cpu_count() or 4
        so.intra_op_num_threads = max(2, min(8, n - 2 if n > 4 else n - 1))
        so.add_session_config_entry("session.intra_op.allow_spinning", "0")
        return ort.InferenceSession(model, so, providers=prov)

    @staticmethod
    def _prep(img):
        x = cv2.resize(img, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
        return cv2.dnn.blobFromImage(x, 1 / 255.0, swapRB=True)

    def __call__(self, img, conf=0.2):
        """-> [(sinf, ishonch, x1, y1, x2, y2)] piksellarda"""
        h, w = img.shape[:2]
        with self.lock:
            logits, boxes = self.run(self._prep(img))
        p = _sigmoid(logits[0])
        cls, sc = p.argmax(1), p.max(1)
        k = np.where((sc >= conf) & (cls > 0))[0]
        k = k[np.argsort(-sc[k])]
        cx, cy, bw, bh = boxes[0][k].T
        b = np.stack([(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h], 1)
        b[:, 0::2] = b[:, 0::2].clip(0, w - 1)
        b[:, 1::2] = b[:, 1::2].clip(0, h - 1)
        out = []
        for i, j in enumerate(k):           # takror ramkalarni olib tashlash
            c = int(cls[j])
            lim = 0.8 if c == 1 else 0.6
            if any((o[0] == c or c != 1 != o[0]) and iou(o[2:], b[i]) > lim for o in out):
                continue
            out.append((c, float(sc[j]), *map(float, b[i])))
        return out


def iou(a, b):
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-6)


_REF = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]],
                np.float32)


class FaceEngine:
    def __init__(self):
        self.lock = threading.Lock()   # interfeys ham, kuzatuv ham ishlatadi
        self.det = cv2.FaceDetectorYN.create(str(MODELS / "yunet.onnx"), "", (320, 320), 0.6, 0.3, 50)
        so = ort.SessionOptions()
        so.log_severity_level = 4
        so.intra_op_num_threads = 2
        self.rec = ort.InferenceSession(str(MODELS / "sface.onnx"), so, providers=["CPUExecutionProvider"])
        self.inp = self.rec.get_inputs()[0].name

    def detect(self, img, min_side=0):
        """-> [(x,y,w,h,ishonch,5 nuqta)] ; min_side: kichik kadr shu o'lchamgacha kattalashtiriladi"""
        h, w = img.shape[:2]
        if h < 12 or w < 12:
            return []
        s = 1.0
        if min_side and min(h, w) < min_side:
            s = min(4.0, min_side / min(h, w))
        elif max(h, w) > 1280:
            s = 1280 / max(h, w)
        im = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA) \
            if s != 1 else img
        with self.lock:
            self.det.setInputSize((im.shape[1], im.shape[0]))
            _, f = self.det.detect(im)
        if f is None:
            return []
        return [(*(r[:4] / s), float(r[14]), (r[4:14] / s).reshape(5, 2).astype(np.float32)) for r in f]

    def embed(self, img, pts):
        m, _ = cv2.estimateAffinePartial2D(pts, _REF, method=cv2.LMEDS)
        if m is None:
            return None
        a = cv2.warpAffine(img, m, (112, 112))
        with self.lock:
            e = self.rec.run(None, {self.inp: cv2.dnn.blobFromImage(a, 1.0, swapRB=True)})[0][0]
        n = np.linalg.norm(e)
        return (e / n).astype(np.float32) if n > 0 else None

    @staticmethod
    def frontal(pts):
        """0..1: yuz kameraga qanchalik qaragan (yon tomondan ko'ringan yuz ishonchsiz)"""
        l, r, n = pts[0], pts[1], pts[2]
        dl, dr = abs(n[0] - l[0]), abs(r[0] - n[0])
        return float(min(dl, dr) / (max(dl, dr) + 1e-3))
