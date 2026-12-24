import time

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from core.classes import NAMES, PERSON
from core.db import full_name
from core.engine import visible
from core.i18n import obj, say, tr

from . import theme as T
from .overlay import VideoView
from .widgets import ClickFrame

MODES = (("staff", "Faqat xodimlar"), ("all", "Hamma obyektlar"), ("list", "Tanlangan ro'yxat"))


def crop(img, box, side=96):
    """Obyekt atrofidan kvadrat rasm"""
    H, W = img.shape[:2]
    cx, cy = (box[0] + box[2]) / 2 * W, (box[1] + box[3]) / 2 * H
    w, h = (box[2] - box[0]) * W, (box[3] - box[1]) * H
    r = max(8, min(max(w, h) * .55, min(H, W) / 2))
    if h > w * 1.5:                                      # tik turgan odamning boshi tomoni
        r = max(8, w * .55)
        cy = box[1] * H + r * .9
    cx, cy = min(max(cx, r), W - r), min(max(cy, r), H - r)
    c = img[int(cy - r):int(cy + r), int(cx - r):int(cx + r)]
    return np.ascontiguousarray(cv2.resize(c, (side, side), interpolation=cv2.INTER_AREA)) if c.size else None


class ObjectList(QDialog):
    """Qaysi obyektlar ko'rsatilsin"""

    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle(tr("Ko'rsatiladigan obyektlar"))
        self.resize(460, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(10)
        lay.addWidget(T.label(tr("Ko'rsatiladigan obyektlar"), "h2"))
        lay.addWidget(T.label(tr("Faqat belgilanganlari ekranda chiqadi, qolgani ko'rsatilmaydi."), "muted", True))
        self.find = QLineEdit(placeholderText=tr("Qidirish: stol, krujka, olma..."))
        self.find.textChanged.connect(self._filter)
        lay.addWidget(self.find)
        self.lst = QListWidget()
        on = set(db.settings["show_list"])
        for c in sorted(range(1, len(NAMES)), key=lambda c: (c not in on, obj(NAMES[c]).lower())):
            i = QListWidgetItem(obj(NAMES[c]))
            i.setData(Qt.UserRole, c)
            i.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            i.setCheckState(Qt.Checked if c in on else Qt.Unchecked)
            self.lst.addItem(i)
        self.lst.itemClicked.connect(lambda i: None)
        self.lst.itemChanged.connect(self._count)
        lay.addWidget(self.lst, 1)
        self.n = T.label("", "muted")
        lay.addLayout(T.row(self.n, None, T.button(tr("Hammasini olib tashlash"), self._none),
                            T.button(tr("Saqlash"), self._save, "primary")))
        self._count()

    def _items(self):
        return [self.lst.item(i) for i in range(self.lst.count())]

    def _filter(self, t):
        t = t.strip().lower().replace("‘", "'").replace("’", "'").replace("ʻ", "'")
        for i in self._items():
            i.setHidden(t not in i.text().lower())

    def _none(self):
        for i in self._items():
            i.setCheckState(Qt.Unchecked)

    def _count(self, *_):
        self.n.setText(tr("{n} ta tanlandi", n=sum(i.checkState() == Qt.Checked for i in self._items())))

    def _save(self):
        self.db.set("show_list", [i.data(Qt.UserRole) for i in self._items() if i.checkState() == Qt.Checked])
        self.accept()


def small(text="", color=None, size=11, mono=False):
    w = T.label(text)
    w.setStyleSheet(f"color:{color or T.MUTED};font-size:{size}px" + (f";font-family:'{T.MONO}'" if mono else ""))
    return w


class StaffRow(ClickFrame):
    """Xodim haqida ixcham karta: holat, sekundomer, bugungi hisob"""

    def __init__(self, emp, thumbs):
        super().__init__()
        self.emp, self.key = emp, None
        g = QGridLayout(self)
        g.setContentsMargins(9, 8, 10, 8)
        g.setHorizontalSpacing(9)
        g.setVerticalSpacing(1)
        ph = T.label()
        ph.setPixmap(T.rounded(thumbs.get(emp["id"]), 40))
        n = T.label(full_name(emp))
        n.setStyleSheet("font-weight:600")
        n.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.st, self.tm = T.label(), T.label()
        self.tm.setAlignment(Qt.AlignRight)
        job = " / ".join(x for x in (emp["position"], emp["dept"]) if x)
        self.job = small((job + "   " if job else "") + f"ID {emp['code'] or str(emp['id']).zfill(4)}")
        self.job.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        g.addWidget(ph, 0, 0, 2, 1)
        g.addWidget(n, 0, 1)
        g.addWidget(self.tm, 0, 2)
        g.addWidget(self.job, 1, 1)
        g.addWidget(self.st, 1, 2, Qt.AlignRight)
        g.setColumnStretch(1, 1)
        # uchta teng ustun: soatlar uzaysa ham (10:25:40) kartaga sig'adi
        self.sum = QWidget()
        r = QGridLayout(self.sum)
        r.setContentsMargins(0, 5, 0, 0)
        r.setSpacing(0)
        self.vals = []
        for i, (cap, col) in enumerate(((tr("Ishladi"), T.GREEN), (tr("Ishlamadi"), T.SOFT), (tr("Keldi"), T.TXT))):
            v = small("", col, 12, True)
            r.addWidget(small(cap, size=10), 0, i)
            r.addWidget(v, 1, i)
            r.setColumnStretch(i, 1)
            self.vals.append(v)
        g.addWidget(self.sum, 2, 0, 1, 3)

    def refresh(self, s, came):
        name, c = T.STATE[s["state"]]
        if s["phone"] and s["state"] == "idle":
            name = tr("Telefonda")
        if s["state"] == "away" and came is None:
            name = tr("Bugun kelmadi")
        self.st.setText(name)
        self.tm.setText(T.dur(s["timer"]) if s["timer"] is not None else "-")
        d = s["today"]
        if came:
            for w, x in zip(self.vals, (T.dur(d["work"]), T.dur(d["idle"]),
                                        time.strftime("%H:%M", time.localtime(came)))):
                w.setText(x)
        self.sum.setVisible(came is not None)
        if self.key != (name, c):
            self.key = (name, c)
            self.st.setStyleSheet(f"color:{c};font-size:11px")
            self.tm.setStyleSheet(f"color:{c};font-family:'{T.MONO}';font-size:14px;font-weight:700")
            self.setStyleSheet(f"QFrame#card{{border:1px solid {T.LINE};border-left:3px solid {c};border-radius:8px;"
                               f"background:{T.CARD}}} QFrame#card:hover{{background:{T.HOVER}}}")


class SeenTile(QFrame):
    """Kadrda topilgan narsa: kesib olingan rasmi va nomi"""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.setStyleSheet(f"QFrame#card{{border:1px solid {T.LINE};border-radius:8px;background:{T.CARD}}}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 8, 6)
        lay.setSpacing(8)
        self.pic, self.name, self.note = T.label(), T.label(), small()
        for w in (self.name, self.note):
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.name.setStyleSheet("font-size:12px;font-weight:600")
        v = QVBoxLayout()
        v.setSpacing(0)
        v.addWidget(self.name)
        v.addWidget(self.note)
        lay.addWidget(self.pic)
        lay.addLayout(v, 1)

    def set(self, crop, name, note, tip):
        if crop is not None and crop.size:
            self.pic.setPixmap(T.rounded(T.to_pixmap(crop), 38, 6))
        w = self.name.width() if self.name.isVisible() else 90
        self.name.setText(self.name.fontMetrics().elidedText(name, Qt.ElideRight, w))
        self.note.setText(note)
        self.setToolTip(tip if tip.startswith(name) else f"{name}\n{tip}")


class LivePage(QWidget):
    openStaff = Signal(int)
    goCameras = Signal()
    goStaff = Signal()

    def __init__(self, engine, thumbs):
        super().__init__()
        self.setObjectName("page")
        self.e, self.db, self.thumbs = engine, engine.db, thumbs
        self.views, self.solo, self.rows = {}, None, {}
        root = QHBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(10)
        self.group = QButtonGroup(self)
        segs = []
        for k, t in MODES:
            b = T.button(tr(t), name="seg")
            b.setCheckable(True)
            b.setProperty("mode", k)
            b.setChecked(self.db.settings["show_mode"] == k)
            self.group.addButton(b)
            segs.append(b)
        self.group.buttonClicked.connect(self._mode)
        box = T.card(*segs, horizontal=True, margin=3, spacing=3)
        self.pick = T.button(tr("Ro'yxatni tanlash"), self._pick)
        self.back = T.button(tr("Hamma kameralar"), lambda: self.show_solo(None))
        self.info = T.label("", "muted")
        left.addLayout(T.row(box, self.pick, None, self.info, self.back))
        self.grid_w = QWidget()
        self.grid = QGridLayout(self.grid_w)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        left.addWidget(self.grid_w, 1)
        root.addLayout(left, 1)

        side = QWidget()
        side.setFixedWidth(316)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(10)
        self.sum = T.label("", "muted")
        sv.addLayout(T.row(T.label(tr("Xodimlar"), "h2"), None, self.sum))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, 0, 4, 0)
        self.list.setSpacing(7)
        self.scroll.setWidget(inner)
        sv.addWidget(self.scroll, 3)
        self.seen_n = T.label("", "muted")
        sv.addLayout(T.row(T.label(tr("Kadrda"), "h2"), None, self.seen_n))
        sc2 = QScrollArea()
        sc2.setWidgetResizable(True)
        sc2.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        w2 = QWidget()
        self.seen = QGridLayout(w2)
        self.seen.setContentsMargins(0, 0, 4, 0)
        self.seen.setSpacing(6)
        self.seen.setAlignment(Qt.AlignTop)
        self.seen.setColumnStretch(0, 1)
        self.seen.setColumnStretch(1, 1)
        sc2.setWidget(w2)
        sv.addWidget(sc2, 2)
        self.tiles, self.seen_t = [], 0.0
        root.addWidget(side)
        self.anim = QTimer(self, interval=40)
        self.anim.timeout.connect(self._repaint)
        self.sec = QTimer(self, interval=500)
        self.sec.timeout.connect(self.refresh)
        self.rebuild()

    def showEvent(self, ev):
        self.anim.start()
        self.sec.start()
        self.refresh()

    def hideEvent(self, ev):
        self.anim.stop()
        self.sec.stop()

    def _repaint(self):
        for v in self.views.values():
            if v.isVisible():
                v.update()

    def _mode(self, b):
        self.db.set("show_mode", b.property("mode"))
        self.pick.setVisible(b.property("mode") == "list")

    def _pick(self):
        ObjectList(self, self.db).exec()

    def show_solo(self, cid):
        self.solo = None if self.solo == cid else cid
        self._layout_cams()

    def rebuild(self):
        """Kameralar yoki xodimlar o'zgarganda"""
        T.clear(self.grid)
        self.views = {}
        for cid in self.e.cams:
            v = VideoView(self.e, self.thumbs, cid)
            v.opened.connect(self.show_solo)
            v.staff.connect(self.openStaff)
            self.views[cid] = v
        if self.solo not in self.views:
            self.solo = None
        self._layout_cams()
        T.clear(self.list)
        self.rows = {}
        for e in self.e.time.emps.values():
            r = StaffRow(e, self.thumbs)
            r.clicked.connect(lambda i=e["id"]: self.openStaff.emit(i))
            self.rows[e["id"]] = r
            self.list.addWidget(r)
        if not self.rows:
            self.list.addWidget(T.card(T.label(tr("Hali xodim kiritilmagan"), "h2"),
                                       T.label(tr("Xodimni rasmi bilan qo'shing, kamera uni taniy boshlaydi."), "muted", True),
                                       T.button(tr("Xodim qo'shish"), self.goStaff.emit, "primary")))
        self.list.addStretch(1)
        self.pick.setVisible(self.db.settings["show_mode"] == "list")
        self.refresh()

    def _layout_cams(self):
        while self.grid.count():
            it = self.grid.takeAt(0).widget()
            if it and it not in self.views.values():
                it.deleteLater()
        self.back.setVisible(self.solo is not None and len(self.views) > 1)
        show = [self.solo] if self.solo is not None else list(self.views)
        for c, v in self.views.items():
            v.setVisible(c in show)
        for i in range(4):
            self.grid.setRowStretch(i, 0)
            self.grid.setColumnStretch(i, 0)
        n = len(show)
        cols = 1 if n <= 1 else 2 if n <= 4 else 3 if n <= 9 else 4
        for i, c in enumerate(show):
            self.grid.addWidget(self.views[c], i // cols, i % cols)
            self.grid.setRowStretch(i // cols, 1)
            self.grid.setColumnStretch(i % cols, 1)
        if not n:
            t = T.label(tr("Kamera ulanmagan"), "h1")
            m = T.label(tr("Web-kamera, IP kamera, ofisdagi kuzatuv kamerasi yoki telefonni ulang."), "muted")
            w = QWidget()
            lay = QVBoxLayout(w)
            lay.addStretch(1)
            for x in (t, m, T.button(tr("Kamera qo'shish"), self.goCameras.emit, "primary")):
                lay.addWidget(x, 0, Qt.AlignHCenter)
            lay.addStretch(1)
            self.grid.addWidget(w, 0, 0)

    def refresh(self):
        self.info.setText(say(self.e.info))
        cnt = {"work": 0, "idle": 0}
        for i, r in self.rows.items():
            s = self.e.time.status(i)
            r.refresh(s, self.e.time.arrived(i))
            if s["state"] in cnt:
                cnt[s["state"]] += 1
        self.scroll.setMaximumHeight(self.scroll.widget().sizeHint().height() + 2)      # "Kadrda" shu zahoti ostida tursin
        self.sum.setText(f"<span style='color:{T.GREEN}'>{tr('{n} ishlayapti', n=cnt['work'])}</span> &nbsp; "
                         f"<span style='color:{T.RED}'>{tr('{n} ishlamayapti', n=cnt['idle'])}</span>" if self.rows else "")
        if time.time() - self.seen_t > .9:
            self.seen_t = time.time()
            self._show_seen()

    def _show_seen(self):
        """Hozir kadrda ko'ringan (va rejimga mos) obyektlar rasmi bilan. Bir xil obyektlar bitta qilib sanaladi"""
        s, groups, people = self.db.settings, {}, []
        for cid, st in list(self.e.state.items()):
            cam = self.e.cams.get(cid)
            f = cam.frame if cam else None
            if f is None or cam.status != "ok":
                continue
            for i in list(st.items):
                if i.kind == "staff" or not (visible(i, s) or i.cls == PERSON and s["show_mode"] == "staff"):
                    continue
                if i.cls == PERSON:
                    people.append((i, f, cam.name_))
                else:
                    groups.setdefault(i.label, []).append((i, f, cam.name_))
        rows = [(i, f, obj(i.label), say(i.why), f"{c}: {say(i.why)}") for i, f, c in people]
        for name, g in sorted(groups.items(), key=lambda z: (-len(z[1]), z[0])):
            i, f, c = max(g, key=lambda z: z[0].conf)
            rows.append((i, f, obj(name), tr("{n} ta", n=len(g)) if len(g) > 1 else f"{i.conf * 100:.0f}%", c))
        while len(self.tiles) < min(40, len(rows)):
            self.tiles.append(SeenTile())
        pos = 0
        for n, t in enumerate(self.tiles):
            if n >= len(rows):
                t.hide()
                continue
            i, f, name, note, tip = rows[n]
            t.set(crop(f, i.box), name, note, tip)
            wide = i.cls == PERSON                       # odamga butun qator: sababi sig'sin
            pos += pos % 2 if wide else 0
            if t.property("pos") != (pos, wide):
                t.setProperty("pos", (pos, wide))
                self.seen.addWidget(t, pos // 2, pos % 2, 1, 2 if wide else 1)
            t.show()
            pos += 2 if wide else 1
        self.seen_n.setText(tr("{n} ta", n=sum(map(len, groups.values())) + len(people)) if rows else tr("hech narsa yo'q"))
