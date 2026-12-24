"""Asosiy kuzatuv: kadr -> obyektlar -> kim ekani -> ishlayaptimi -> ekranga chiqadigan ro'yxat."""
import threading
import time
import traceback
from dataclasses import dataclass, field

import numpy as np

from .camera import Camera, rotate
from .classes import COMPUTERS, NAMES, PERSON, PHONE
from .db import full_name
from .imageio import imwrite
from .paths import SNAPS
from .posture import Posture
from .tracker import Tracker, torso_hist
from .vision import FaceEngine, ObjectDetector, iou
from .worktime import TimeKeeper


@dataclass
class Item:
    """Ekranda chiziladigan bitta ramka; koordinatalar 0..1"""
    tid: int
    cls: int
    box: tuple
    kind: str                       # staff | unknown | checking | object
    label: str
    conf: float = 0.0
    emp: int = None
    by: str = None
    why: str = ""


@dataclass
class CamState:
    tracker: Tracker = field(default_factory=Tracker)
    seq: int = -1
    lost: list = field(default_factory=list)       # yaqinda yo'qolgan tanilgan odamlar
    pcs: list = field(default_factory=list)        # [(box, oxirgi ko'ringan vaqt)] kompyuterlar
    items: list = field(default_factory=list)
    fps: float = 0.0
    last: float = 0.0
    scan_t: float = 0.0
    faces: list = field(default_factory=list)      # [(kvadrat, vaqt)] odam topilmagan joydagi yuzlar
    rot_votes: dict = field(default_factory=dict)
    rot_t: float = 0.0
    upright_t: float = 0.0                         # oxirgi marta to'g'ri turgan yuz ko'ringan vaqt
    log_t: float = 0.0


class Engine(threading.Thread):
    def __init__(self, db, clock=time.time):
        super().__init__(daemon=True, name="engine")
        self.db, self.clock = db, clock
        self.time = TimeKeeper(db, clock)
        self.faces = FaceEngine()
        self.posture = Posture(db)
        self.det = None
        self.cams = {}
        self.state = {}
        self.lock = threading.RLock()
        self.gal_ids, self.gal = db.gallery()
        self.desks = []
        self.strangers = []          # [(vaqt, iz)] yaqinda ko'rilgan notanishlar
        self._halt = threading.Event()
        self._new_det = True
        self.info = "Model yuklanmoqda..."
        self.reload_desks()

    # --- boshqaruv
    def reload_people(self):
        ids, g = self.db.gallery()
        with self.lock:
            self.gal_ids, self.gal = ids, g
            self.time.reload()
            for st in self.state.values():
                st.lost = []
                for t in st.tracker.tracks:
                    t.unknown, t.votes, t.face_t = 0, {}, 0
                    if t.emp not in self.time.emps:
                        t.emp = t.by = None
        self.reload_desks()

    def reload_desks(self):
        self.desks = self.db.q("SELECT d.* FROM desks d JOIN employees e ON e.id=d.emp_id WHERE e.active=1")

    def reload_model(self):
        self._new_det = True

    def sync_cameras(self):
        rows = {r["id"]: r for r in self.db.q("SELECT * FROM cameras WHERE enabled=1 ORDER BY id")}
        with self.lock:
            for i, c in list(self.cams.items()):
                r = rows.get(i)
                if not r or (r["kind"], r["url"]) != (c.kind, c.url):
                    c.stop()
                    del self.cams[i]
                    self.state.pop(i, None)
                else:
                    c.name_ = r["name"]
                    if c.rot != (r["rot"] or 0):
                        c.rot = r["rot"] or 0
                        self.state[i] = CamState()
            for i, r in rows.items():
                if i not in self.cams:
                    self.state[i] = CamState()
                    self.cams[i] = Camera(r)
                    self.cams[i].start()
            self.cams = dict(sorted(self.cams.items()))

    def stop(self):
        self._halt.set()
        for c in self.cams.values():
            c.stop()
        if self.is_alive():
            self.join(5)
        self.time.stop()

    # --- asosiy sikl
    def run(self):
        while not self._halt.is_set():
            try:
                if self._new_det:
                    self._new_det = False
                    self.info = "Model yuklanmoqda..."
                    s = self.db.settings
                    self.det = None
                    self.det = ObjectDetector(s["model"], s["device"])
                    self.info = ("Videokarta" if self.det.device == "gpu" else "Protsessor") + \
                                f", model {self.det.model.upper()}"
                    print(time.strftime("%d.%m %H:%M:%S"), "Hisoblash:", self.info)
                busy = False
                gap = 1 / 15 if self.det.device == "gpu" else 1 / 6
                for cid, cam in list(self.cams.items()):
                    st = self.state.get(cid)
                    f, seq, ts = cam.frame, cam.seq, cam.ts
                    now = self.clock()
                    if st is None or f is None or seq == st.seq or time.time() - ts > 3 or now - st.last < gap:
                        continue
                    st.seq = seq
                    self.process(cid, f, now)
                    busy = True
                self.time.tick()
                if not busy:
                    self._halt.wait(0.01)
            except Exception:
                traceback.print_exc()
                self.info = "Xato yuz berdi, qayta urinilmoqda"
                self._halt.wait(1)
                if self.det is None:
                    self._new_det = True

    def process(self, cid, img, now):
        s = self.db.settings
        dets = self._scan_faces(cid, img, self.det(img, 0.25), now)
        with self.lock:
            st = self.state.get(cid)
            if st is None:
                return
            if st.last:
                st.fps = 0.8 * st.fps + 0.2 / max(1e-3, now - st.last)
            st.last = now
            H, W = img.shape[:2]
            for d in st.tracker.update(dets, now, s["obj_conf"]):
                if d.cls == PERSON and d.emp:
                    st.lost.append(d)
            st.lost = [x for x in st.lost if now - x.t < 12]
            people = [t for t in st.tracker.tracks if t.cls == PERSON]
            things = [t for t in st.tracker.tracks if t.cls != PERSON]
            seen = [t for t in people if t.t == now]
            self._computers(st, things, seen, now)
            for t in seen:
                self._identify(cid, st, t, img, now, s)
            self._one_place(people, now)
            for t in seen:
                self._activity(cid, st, t, things, now, s, img)
                if t.emp:
                    self.time.observe(t.emp, t.at_pc, self._on_phone(t, now, s), cid, now)
            st.items = self._items(st, now, W, H)
            if now - st.log_t > 30:            # nosozlikni keyin topish uchun qisqa iz
                st.log_t = now
                print(time.strftime("%d.%m %H:%M:%S"), f"kamera {cid} {W}x{H} burish {self._rot(cid)}:",
                      [("xodim" if t.emp else t.why, round(t.sim, 2)) for t in seen] or "odam yo'q")

    def _rot(self, cid):
        return self.cams[cid].rot if cid in self.cams else 0

    def _scan_faces(self, cid, img, dets, now):
        """Butun kadrdan yuz qidirish: juda yaqin turgan odam uchun va kadr yonboshlab kelganini bilish uchun"""
        st = self.state.get(cid)
        if st is None:
            return dets
        if now - st.scan_t >= 0.7:
            st.scan_t = now
            fs = [f for f in self.faces.detect(img, 320) if f[4] > 0.8]
            st.faces = [((f[0], f[1], f[0] + f[2], f[1] + f[3]), now) for f in fs]
            if fs:
                st.upright_t, st.rot_votes = now, {}
            elif cid in self.cams and now - st.upright_t > 4 and not any(d["cam_id"] == cid for d in self.desks):
                self._find_rotation(cid, st, img)
        H, W = img.shape[:2]
        out = list(dets)
        for (x1, y1, x2, y2), t in st.faces:
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            if now - t < 1 and not any(d[0] == PERSON and d[2] <= cx <= d[4] and d[3] <= cy <= d[5] for d in dets):
                w, h = x2 - x1, y2 - y1
                out.append((PERSON, 0.6, float(max(0, cx - 1.3 * w)), float(max(0, y1 - .4 * h)),
                            float(min(W - 1, cx + 1.3 * w)), float(min(H - 1, y2 + 1.8 * h))))
        return out

    def _find_rotation(self, cid, st, img):
        """Telefon tik ushlansa, tasvir yonboshlab keladi va yuz topilmaydi. Yuz qaysi burilishda chiqsa, o'shani olamiz"""
        best = max(((max([f[4] for f in self.faces.detect(rotate(img, d), 320)
                          if self.faces.frontal(f[5]) > .3] or [0]), d) for d in (90, 270, 180)))
        if best[0] < 0.85:
            return
        if self.clock() - st.rot_t > 10:         # tasodifiy bittalik xatolar yig'ilib qolmasin
            st.rot_votes = {}
        st.rot_t = self.clock()
        st.rot_votes[best[1]] = st.rot_votes.get(best[1], 0) + 1
        if st.rot_votes[best[1]] >= 4:
            cam = self.cams[cid]
            cam.rot = (cam.rot + best[1]) % 360
            self.db.x("UPDATE cameras SET rot=? WHERE id=?", cam.rot, cid)
            print(time.strftime("%d.%m %H:%M:%S"), f"kamera {cid}: tasvir {cam.rot} gradusga burildi")
            with self.lock:
                self.state[cid] = CamState(upright_t=self.clock())

    # --- kim ekani
    def _identify(self, cid, st, t, img, now, s):
        if t.hist is None or t.hits % 10 == 0:
            h = torso_hist(img, t.box)
            if h is not None:
                t.hist = h if t.hist is None else 0.7 * t.hist + 0.3 * h
        if t.emp is None and t.hits == 2 and t.hist is not None:   # hozirgina to'silib qolgan xodim qaytdimi?
            best = None
            for l in st.lost:
                if l.hist is None or any(o.emp == l.emp for o in st.tracker.tracks):
                    continue
                w = max(l.box[2] - l.box[0], t.box[2] - t.box[0])
                dist = np.hypot(*(np.array(l.center) - np.array(t.center))) / (w + 1)
                c = float(l.hist @ t.hist)
                if dist < 1.2 and c > 0.85 and (best is None or c > best[0]):
                    best = (c, l)
            if best:
                t.emp, t.by, t.sim = best[1].emp, "place", best[1].sim
        if len(self.gal_ids):
            wait = 0.25 if t.emp is None and t.unknown < 6 else 1.0
            if now - t.face_t >= wait:
                t.face_t = now
                self._face(cid, t, img, now, s)
        elif t.hits > 5:
            t.unknown, t.why = 6, "bazada xodim rasmi yo'q"
        if t.emp is None:
            self._by_desk(cid, st, t, img, now)

    def _face(self, cid, t, img, now, s):
        H, W = img.shape[:2]
        x1, y1, x2, y2 = t.box
        w, h = x2 - x1, y2 - y1
        a, b = max(0, int(x1 - .1 * w)), min(W, int(x2 + .1 * w))
        c, d = max(0, int(y1 - .08 * h)), min(H, int(y1 + max(.5 * h, min(h, .9 * w))))
        crop = img[c:d, a:b]
        fs = self.faces.detect(crop, 320)
        if now - t.why_t > 3:
            t.why = "yuzi ko'rinmayapti"
        if not fs:
            return
        f = max(fs, key=lambda r: r[2] * r[3])
        if f[2] < 16:
            t.why, t.why_t = "yuzi juda mayda, yaqinroq kelsin", now
            return
        if f[4] < 0.65 or self.faces.frontal(f[5]) < 0.18:
            t.why, t.why_t = "kameraga qarasin", now
            return
        e = self.faces.embed(crop, f[5])
        if e is None:
            return
        sims = {}
        for i, v in zip(self.gal_ids, self.gal @ e):
            sims[int(i)] = max(sims.get(int(i), -1), float(v))
        r = sorted(sims.items(), key=lambda z: -z[1])
        eid, top = r[0]
        second = r[1][1] if len(r) > 1 else -1
        thr = s["face_thr"]
        t.why = "tekshirilmoqda" if top >= thr else f"o'xshashlik {max(0, top) * 100:.0f}%, kerak {thr * 100:.0f}%"
        t.why_t = now
        if top >= thr and top - second > 0.04:
            t.unknown = 0
            if t.emp == eid:
                t.by, t.sim, t.face_ok_t, t.against = "face", 0.7 * t.sim + 0.3 * top if t.sim else top, now, 0
                return
            t.votes[eid] = t.votes.get(eid, 0) + (2 if top >= thr + 0.12 else 1)
            need = 2 if t.emp is None or t.by != "face" else 5     # avval tanilgan bo'lsa, almashtirish qiyinroq
            if t.votes[eid] >= need:
                t.emp, t.by, t.sim, t.face_ok_t, t.votes = eid, "face", top, now, {}
        elif top < thr - 0.07 and f[2] >= 24 and self.faces.frontal(f[5]) > 0.45:
            if t.emp is not None:
                t.against += 1
                if t.against >= (3 if t.by != "face" else 12):     # yuz to'g'ri kelmayapti: xato tanilgan
                    t.emp = t.by = None
                    t.against, t.votes = 0, {}
            else:
                t.unknown += 1
                if t.unknown == 6 and s["snap_unknown"] and not t.snapped:
                    t.snapped = True
                    self._snap_unknown(cid, img[c:d, a:b], e, now)

    def _snap_unknown(self, cid, crop, emb, now):
        self.strangers = [x for x in self.strangers if now - x[0] < 1800]
        if any(float(x[1] @ emb) > .45 for x in self.strangers):      # shu odam yaqinda yozilgan
            return
        self.strangers.append((now, emb))
        p = SNAPS / f"{time.strftime('%Y%m%d_%H%M%S', time.localtime(now))}_{cid}_{int(now * 1000) % 1000}.jpg"
        imwrite(p, crop)
        name = self.cams[cid].name_ if cid in self.cams else ""
        self.time.emit_unknown(name, cid, str(p), now)

    def _by_desk(self, cid, st, t, img, now):
        """Yuzi ko'rinmay o'z joyida o'tirgan odam: joy egasi deb olinadi (yuz aksini ko'rsatmaguncha)"""
        if t.unknown >= 6:
            return
        H, W = img.shape[:2]
        for d in self.desks:
            if d["cam_id"] != cid:
                continue
            if self._in_desk(t, d, W, H):
                t.desk_t.setdefault(d["emp_id"], now)
                if now - t.desk_t[d["emp_id"]] > 8 and not self._visible_elsewhere(d["emp_id"], t):
                    t.emp, t.by, t.sim = d["emp_id"], "desk", 0.0
                    return
            else:
                t.desk_t.pop(d["emp_id"], None)

    def _visible_elsewhere(self, emp, me):
        return any(o is not me and o.emp == emp for s in self.state.values() for o in s.tracker.tracks)

    @staticmethod
    def _in_desk(t, d, W, H):
        b = (d["x"] * W, d["y"] * H, (d["x"] + d["w"]) * W, (d["y"] + d["h"]) * H)
        zh, ph = b[3] - b[1], t.box[3] - t.box[1]
        if zh > .4 * ph and t.box[1] < b[1] - .35 * zh:      # joyi yonida tik turibdi
            return False
        cx, cy = t.center
        if b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
            return True
        ix = max(0, min(t.box[2], b[2]) - max(t.box[0], b[0]))
        iy = max(0, min(t.box[3], b[3]) - max(t.box[1], b[1]))
        return ix * iy > 0.6 * (t.box[2] - t.box[0]) * (t.box[3] - t.box[1])

    @staticmethod
    def _one_place(people, now):
        """Bir kadrda bitta xodim ikki kishi bo'lolmaydi: ishonchlirog'i qoladi"""
        best = {}
        rank = {"face": 2, "place": 1, "desk": 0}
        for t in people:
            if t.emp is None:
                continue
            o = best.get(t.emp)
            if o is None:
                best[t.emp] = t
                continue
            a = (rank[t.by], t.face_ok_t, t.sim)
            b = (rank[o.by], o.face_ok_t, o.sim)
            lose = o if a > b else t
            best[t.emp] = t if a > b else o
            lose.emp = lose.by = None
            lose.votes, lose.desk_t = {}, {}

    # --- nima qilyapti
    @staticmethod
    def _computers(st, things, people, now):
        """Odam to'sib qo'ygan monitor ham esda qoladi. Bo'sh turgan, lekin endi ko'rinmaydiganlari o'chadi"""
        for t in things:
            if t.cls in COMPUTERS and t.hits >= 3:
                for m in st.pcs:
                    if iou(m[0], t.box) > 0.4:
                        m[0], m[1] = t.box.copy(), now
                        break
                else:
                    st.pcs.append([t.box.copy(), now])
        keep = []
        for m in st.pcs:
            hidden = any(iou(m[0], p.box) > 0.02 for p in people)
            if now - m[1] < (900 if hidden else 20):
                keep.append(m)
        st.pcs = keep

    def _activity(self, cid, st, t, things, now, s, img):
        H, W = img.shape[:2]
        x1, y1, x2, y2 = t.box
        w, h = x2 - x1, y2 - y1
        t.path.append((now, *t.center))
        t.path = [p for p in t.path if now - p[0] <= 3]
        px, py = [p[1] for p in t.path], [p[2] for p in t.path]
        still = now - t.born > 1 and (max(px) - min(px)) < 0.6 * w and (max(py) - min(py)) < 0.35 * h
        mine = [d for d in self.desks if d["emp_id"] == t.emp] if t.emp and s["method"] == "desk" else []
        if s["method"] == "examples" and self.posture.model is not None:
            if t.emp:
                self._by_examples(t, img, now)
        elif mine:                    # joyi chizilgan xodim: faqat shu joyda bo'lsa ishlayapti (boshqa kamerada ham)
            t.at_pc = any(d["cam_id"] == cid and self._in_desk(t, d, W, H) for d in mine)
        else:
            zone = (x1 - .35 * w, y1, x2 + .35 * w, y2 + .1 * h)
            near = False
            for b, _ in st.pcs:
                bw, bh = b[2] - b[0], b[3] - b[1]
                ix = min(zone[2], b[2]) - max(zone[0], b[0])
                iy = min(zone[3], b[3]) - max(zone[1], b[1])
                if ix > .15 * bw and iy > .3 * bh and .12 * w < bw < 3.5 * w:
                    near = True
                    break
            t.at_pc = near and (still or t.at_pc and (max(px) - min(px)) < 1.2 * w)
        ph = False
        for o in things:
            if o.cls == PHONE and o.hits >= 2 and now - o.t < 1:
                cx, cy = o.center
                if x1 - .1 * w < cx < x2 + .1 * w and y1 < cy < y1 + .75 * h:
                    ph = True
        if ph:
            t.phone_seen = now
            t.phone_t = t.phone_t or now
        elif now - t.phone_seen > 4:
            t.phone_t = None

    def _by_examples(self, t, img, now):
        """Yuklangan namunalarga o'xshashligi bo'yicha. Bitta kadrga qarab sakramasligi uchun silliqlanadi"""
        if now - t.act_t < .4:
            return
        v = float(np.clip(self.posture.score(img, t.box), -1, 1))
        t.act = v if t.act is None or now - t.act_t > 3 else .65 * t.act + .35 * v
        t.act_t = now
        if abs(t.act) > .1 or not t.act_n:                 # chegarada tebransa, oldingi holati qoladi
            t.at_pc = t.act > 0
        t.act_n += 1

    def _on_phone(self, t, now, s):
        if s["method"] == "examples" and self.posture.model is not None:
            return False                                   # telefon ushlagan holat ham namunalardan o'rganiladi
        return bool(s["phone_idle"] and t.phone_t and now - t.phone_t > s["phone_sec"])

    # --- ekran uchun
    def _items(self, st, now, W, H):
        out = []
        for t in st.tracker.tracks:
            if t.hits < 2 or now - t.t > (1.0 if t.cls == PERSON else 0.8):
                continue
            b = tuple(float(v) for v in t.box / (W, H, W, H))
            if t.cls != PERSON:
                out.append(Item(t.id, t.cls, b, "object", NAMES[t.cls], t.conf))
            elif t.emp in self.time.emps:
                out.append(Item(t.id, 1, b, "staff", full_name(self.time.emps[t.emp]), t.sim, t.emp, t.by))
            else:
                k = "unknown" if t.unknown >= 6 else "checking"
                out.append(Item(t.id, 1, b, k, "Notanish" if k == "unknown" else "Odam", t.conf,
                                why=t.why))
        return out


def visible(item, s):
    """Sozlamadagi ko'rsatish rejimi"""
    m = s["show_mode"]
    if item.kind == "staff":
        return m != "list" or s["staff_always"] or PERSON in s["show_list"]
    if m == "staff":
        return False
    if item.cls == PERSON:
        return (m == "all" or PERSON in s["show_list"]) and (s["show_unknown"] or item.kind != "unknown")
    if item.conf < s["obj_conf"] - 0.08:
        return False
    return m == "all" or item.cls in s["show_list"]
