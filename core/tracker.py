"""Obyektlarni kadrdan kadrga kuzatish: bitta obyekt - bitta raqam."""
import cv2
import numpy as np

from .classes import PERSON
from .vision import iou


class Track:
    _n = 0

    def __init__(self, det, t):
        Track._n += 1
        self.id = Track._n
        self.cls, self.conf = det[0], det[1]
        self.box = np.array(det[2:], np.float32)
        self.born = self.t = t
        self.hits = 1
        self.vel = np.zeros(2, np.float32)
        # faqat odamlar uchun
        self.emp = None            # xodim id
        self.by = None             # 'face' | 'place' | 'desk'
        self.sim = 0.0
        self.votes = {}
        self.unknown = 0           # begona degan ketma-ket xulosalar
        self.face_t = 0.0
        self.face_ok_t = 0.0
        self.against = 0
        self.hist = None
        self.path = []             # [(t, cx, cy)]
        self.phone_t = None
        self.phone_seen = 0.0
        self.desk_t = {}
        self.at_pc = False
        self.act, self.act_t, self.act_n = None, 0.0, 0     # namuna bo'yicha silliqlangan ball va oxirgi hisoblangan vaqt
        self.snapped = False
        self.why = "yuzi ko'rinmayapti"      # nega tanilmagani (ekranga)
        self.why_t = 0.0

    @property
    def center(self):
        return (self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2

    def update(self, det, t):
        nb = np.array(det[2:], np.float32)
        dt = max(1e-3, t - self.t)
        c0 = np.array(self.center)
        self.box = 0.3 * self.box + 0.7 * nb
        v = (np.array(self.center) - c0) / dt
        self.vel = 0.6 * self.vel + 0.4 * v
        self.cls = det[0]
        self.conf = 0.7 * self.conf + 0.3 * det[1]
        self.t = t
        self.hits += 1

    def predicted(self, t):
        d = self.vel * min(0.6, t - self.t)
        return self.box + np.array([d[0], d[1], d[0], d[1]])


class Tracker:
    def __init__(self):
        self.tracks = []

    def update(self, dets, t, conf):
        """dets: [(cls,conf,x1,y1,x2,y2)]"""
        pairs = []
        for i, tr in enumerate(self.tracks):
            p = tr.predicted(t)
            w, h = p[2] - p[0], p[3] - p[1]
            for j, d in enumerate(dets):
                if (d[0] == PERSON) != (tr.cls == PERSON):
                    continue
                s = iou(p, d[2:])
                if d[0] == PERSON and s < 0.25:   # sekin kompyuterda odam kadrlar orasida ko'proq siljiydi
                    dx = abs((d[2] + d[4]) / 2 - (p[0] + p[2]) / 2) / (w + 1)
                    dy = abs((d[3] + d[5]) / 2 - (p[1] + p[3]) / 2) / (h + 1)
                    r = (d[5] - d[3]) / (h + 1)
                    if dx < 0.8 and dy < 0.35 and 0.6 < r < 1.6:
                        s = max(s, 0.25 * (1 - dx) + 0.05)
                if s > (0.1 if d[0] == PERSON else 0.3):
                    pairs.append((s + (0.1 if d[0] == tr.cls else 0), i, j))
        ui, uj = set(), set()
        for s, i, j in sorted(pairs, reverse=True):
            if i in ui or j in uj:
                continue
            ui.add(i)
            uj.add(j)
            self.tracks[i].update(dets[j], t)
        for j, d in enumerate(dets):
            if j not in uj and d[1] >= (max(0.4, conf) if d[0] == PERSON else conf):
                self.tracks.append(Track(d, t))
        dead = [x for x in self.tracks if t - x.t > (2.5 if x.cls == PERSON else 1.2)]
        self.tracks = [x for x in self.tracks if x not in dead]
        return dead


def torso_hist(img, box):
    x1, y1, x2, y2 = map(int, box)
    w, h = x2 - x1, y2 - y1
    c = img[max(0, y1 + int(.2 * h)):y1 + int(.6 * h), max(0, x1 + int(.2 * w)):x2 - int(.2 * w)]
    if c.size < 300:
        return None
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    a = cv2.calcHist([hsv], [0, 1], None, [12, 6], [0, 180, 0, 256]).ravel()
    b = cv2.calcHist([hsv], [2], None, [8], [0, 256]).ravel()
    v = np.sqrt(np.concatenate([a, b]) / (2 * a.sum() + 1e-6))
    return v / (np.linalg.norm(v) + 1e-6)
