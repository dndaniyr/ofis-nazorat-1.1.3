import time
from datetime import date, timedelta
from pathlib import Path

import cv2
from PySide6.QtCore import QSize, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap, QShortcut
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QGridLayout, QLineEdit, QPlainTextEdit, QScrollArea,
                               QTimeEdit, QVBoxLayout, QWidget)

from core.db import full_name
from core.i18n import tr
from core.imageio import imread, imwrite
from core.paths import PHOTOS
from core.worktime import day_of, day_report, late_minutes, period_report

from . import theme as T
from .widgets import Ask, BarChart, DayBar, busy, cell, kpi, table

DAYS = ("Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya")


def face_photo(faces, img):
    """Rasmdan eng katta yuzni oladi -> (kvadrat rasm, iz) yoki (None, sabab)"""
    if img is None:
        return None, "rasm ochilmadi"
    fs = faces.detect(img, 320)
    if not fs:
        return None, "yuz topilmadi"
    f = max(fs, key=lambda r: r[2] * r[3])
    if f[2] < 28:
        return None, "yuz juda mayda"
    if faces.frontal(f[5]) < 0.2:
        return None, "yuz yon tomondan tushgan"
    emb = faces.embed(img, f[5])
    if emb is None:
        return None, "yuz aniq emas"
    H, W = img.shape[:2]
    cx, cy, r = f[0] + f[2] / 2, f[1] + f[3] / 2, max(f[2], f[3]) * .85
    crop = img[max(0, int(cy - r)):min(H, int(cy + r)), max(0, int(cx - r)):min(W, int(cx + r))]
    s = 480 / max(crop.shape[:2])
    if s < 1:
        crop = cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return crop.copy(), emb


class CamShot(QDialog):
    """Ulangan kameradan xodimning bir nechta rasmini olish"""

    def __init__(self, parent, engine):
        super().__init__(parent)
        self.e, self.shots = engine, []
        self.setWindowTitle(tr("Kameradan rasm olish"))
        self.resize(760, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        from PySide6.QtWidgets import QComboBox
        self.cam = QComboBox()
        for c in engine.cams.values():
            self.cam.addItem(c.name_, c.id)
        lay.addWidget(self.cam)
        lay.addWidget(T.label(tr("Kadrda faqat shu xodim tursin. Har safar boshini biroz burib, 5-6 marta oling."), "muted", True))
        self.view = T.label(tr("Kamera kutilmoqda..."))
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumHeight(400)
        lay.addWidget(self.view, 1)
        self.msg = T.label("")
        self.btn = T.button(tr("Rasmga olish"), self.shot)
        self.done_b = T.button(tr("Tayyor"), self.accept, "primary")
        lay.addLayout(T.row(self.msg, None, self.btn, self.done_b))
        self.t = QTimer(self, interval=60)
        self.t.timeout.connect(self._show)
        self.t.start()

    def _frame(self):
        c = self.e.cams.get(self.cam.currentData())
        return c.frame if c else None

    def _show(self):
        f = self._frame()
        if f is not None:
            s = min(self.view.width() / f.shape[1], self.view.height() / f.shape[0])
            self.view.setPixmap(T.to_pixmap(cv2.resize(f, None, fx=s, fy=s)))

    def shot(self):
        f = self._frame()
        crop, emb = face_photo(self.e.faces, None if f is None else f.copy())
        if crop is None:
            self.msg.setText(tr("Olinmadi: {why}", why=tr(emb)))
            self.msg.setStyleSheet(f"color:{T.RED}")
        else:
            self.shots.append((crop, emb))
            self.msg.setText(tr("{n} ta rasm olindi", n=len(self.shots)))
            self.msg.setStyleSheet(f"color:{T.GREEN}")


class StaffPicker(QDialog):
    """Notanish odam kadrini biriktirish uchun mavjud xodimni tanlash"""

    def __init__(self, parent, db, photo, embs, bad):
        super().__init__(parent)
        self.eid = None
        self.setWindowTitle(tr("Ro'yxatdan qo'shish"))
        self.resize(720, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        face = T.label()
        face.setPixmap(T.rounded(QPixmap(photo), 72))
        lay.addLayout(T.row(face, T.label(tr("Bu odam qaysi xodim? Tanlang va \"Biriktirish\"ni bosing."), wrap=True), None))
        self.find = QLineEdit(placeholderText=tr("Qidirish..."))
        self.find.textChanged.connect(self._filter)
        lay.addWidget(self.find)
        ids, g = db.gallery()
        sim = {}
        for e in embs:
            for i, s in zip(ids, g @ e if len(ids) else []):
                sim[int(i)] = max(sim.get(int(i), -1), float(s))
        em = sorted(db.employees(), key=lambda p: -sim.get(p["id"], -1))        # eng o'xshashi birinchi
        self.tab = table(["", tr("Ism, familiya"), tr("Lavozim"), tr("Bo'lim"), tr("Telefon"), tr("Rasmlar")], 1)
        self.tab.setIconSize(QSize(38, 38))
        self.tab.verticalHeader().setDefaultSectionSize(52)
        self.tab.setRowCount(len(em))
        for i, p in enumerate(em):
            ph = db.photos(p["id"])
            ic = cell("")
            ic.setIcon(QIcon(T.rounded(QPixmap(ph[0]["path"]) if ph else QPixmap(), 38)))
            for c, x in enumerate((ic, cell(full_name(p), None, p["id"]), cell(p["position"] or ""), cell(p["dept"] or ""),
                                   cell(p["phone"] or ""), cell(tr("{n} ta", n=len(ph)) if ph else tr("Rasm yo'q")))):
                self.tab.setItem(i, c, x)
        self.tab.itemSelectionChanged.connect(self._sel)
        self.tab.cellDoubleClicked.connect(self._ok)
        lay.addWidget(self.tab, 1)
        if not embs:
            w = T.label(tr("Bu kadr tanish uchun yaramaydi ({why}). Voqea xodim nomiga o'tadi, lekin rasm qo'shilmaydi.",
                           why="; ".join(bad) or "yuz aniq emas"), wrap=True)
            w.setStyleSheet(f"color:{T.AMBER}")
            lay.addWidget(w)
        self.ok = T.button(tr("Biriktirish"), self._ok, "primary")
        self.ok.setEnabled(False)
        self.ok.setDefault(True)
        lay.addLayout(T.row(None, T.button(tr("Bekor qilish"), self.reject), self.ok))

    def _row(self):
        s = self.tab.selectionModel().selectedRows()
        return s[0].row() if s and not self.tab.isRowHidden(s[0].row()) else -1

    def _sel(self):
        r = self._row()
        self.ok.setEnabled(r >= 0)
        self.ok.setText(tr("{name}ga biriktirish", name=self.tab.item(r, 1).text()) if r >= 0 else tr("Biriktirish"))

    def _filter(self, t):
        for r in range(self.tab.rowCount()):
            s = " ".join(self.tab.item(r, c).text() for c in (1, 2, 3, 4)).lower()
            self.tab.setRowHidden(r, t.strip().lower() not in s)
        self._sel()

    def _ok(self, *_):
        r = self._row()
        if r >= 0:
            self.eid = self.tab.item(r, 1).data(Qt.UserRole)
            self.accept()


class EmployeeForm(QDialog):
    def __init__(self, parent, engine, eid=None, photo=None):
        super().__init__(parent)
        self.e, self.db, self.eid = engine, engine.db, eid
        self.new, self.gone, self.photo, self.bad = [], set(), photo, []
        d = self.db.employee(eid) if eid else {}
        self.setWindowTitle(tr("Xodimni tahrirlash") if eid else tr("Yangi xodim"))
        self.resize(640, 720)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        pick = T.button(tr("Ro'yxatdan qo'shish"), self._pick)
        pick.setAutoDefault(False)
        pick.setVisible(bool(photo and self.db.employees()))    # voqeadagi odam bazada bor xodim bo'lishi mumkin
        root.addLayout(T.row(T.label(self.windowTitle(), "h1"), None, pick))
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(5)
        self.f = {}
        for n, (k, t, ph) in enumerate((("first", tr("Ism *"), tr("Doniyor")), ("last", tr("Familiya"), tr("Karimov")),
                                        ("position", tr("Lavozim"), tr("Menejer")), ("dept", tr("Bo'lim"), tr("Savdo")),
                                        ("phone", tr("Telefon"), "+998 90 123 45 67"), ("code", tr("ID / tabel raqami"), "0001"))):
            w = QLineEdit(str(d.get(k) or ""), placeholderText=ph)
            self.f[k] = w
            g.addWidget(T.label(t, "muted"), n // 2 * 2, n % 2)
            g.addWidget(w, n // 2 * 2 + 1, n % 2)
        root.addLayout(g)
        self.t1, self.t2 = QTimeEdit(displayFormat="HH:mm"), QTimeEdit(displayFormat="HH:mm")
        self.t1.setTime(QTime.fromString(d.get("work_start") or "09:00", "HH:mm"))
        self.t2.setTime(QTime.fromString(d.get("work_end") or "18:00", "HH:mm"))
        self.days = []
        for i, n in enumerate(DAYS):
            c = QCheckBox(tr(n))
            c.setChecked((d.get("days") or "1111100")[i] == "1")
            self.days.append(c)
        root.addLayout(T.row(T.label(tr("Ish vaqti"), "muted"), self.t1, T.label("-"), self.t2, None, *self.days))
        root.addWidget(T.label(tr("Rasmlar"), "h2"))
        root.addWidget(T.label(tr("Kamida 3-5 ta rasm qo'shing: to'g'ridan va biroz yondan. Eng yaxshi natija - rasmni o'sha "
                               "ofis kamerasining o'zidan olish."), "muted", True))
        self.box = QWidget()
        self.pg = QGridLayout(self.box)
        self.pg.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.box)
        sc.setMinimumHeight(170)
        root.addWidget(sc, 1)
        cam = T.button(tr("Kameradan olish"), self._cam)
        cam.setEnabled(bool(engine.cams))
        if not engine.cams:
            cam.setToolTip(tr("Avval kamera ulang"))
        self.msg = T.label("", wrap=True)
        root.addLayout(T.row(T.button(tr("Fayldan qo'shish"), self._files), cam, None))
        root.addWidget(self.msg)
        self.note = QPlainTextEdit(d.get("note") or "", placeholderText=tr("Izoh"))
        self.note.setFixedHeight(56)
        root.addWidget(self.note)
        save = T.button(tr("Saqlash"), self._save, "primary")
        save.setDefault(True)                                   # Enter = Saqlash
        root.addLayout(T.row(None, T.button(tr("Bekor qilish"), self.reject), save))
        if photo:
            self._add([photo])
        self._draw()

    def _pick(self):
        """Kadrni yangi xodimga emas, bazadagi xodimga biriktirish"""
        d = StaffPicker(self, self.db, self.photo, [e for _, e in self.new], self.bad)
        if d.exec():
            self.eid = d.eid
            self._store()
            self.accept()

    def _draw(self):
        T.clear(self.pg)
        items = [(T.rounded(QPixmap(p["path"]), 92), ("db", p["id"]))
                 for p in (self.db.photos(self.eid) if self.eid else []) if p["id"] not in self.gone]
        items += [(T.rounded(T.to_pixmap(c), 92), ("new", i)) for i, (c, _) in enumerate(self.new)]
        for n, (pm, key) in enumerate(items):
            l = T.label()
            l.setPixmap(pm)
            b = T.button(tr("O'chirish"), lambda k=key: self._drop(k), "danger")
            b.setStyleSheet("padding:3px 6px;font-size:11px")
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(4)
            v.addWidget(l)
            v.addWidget(b)
            self.pg.addWidget(w, n // 5, n % 5, Qt.AlignLeft | Qt.AlignTop)
        if not items:
            self.pg.addWidget(T.label(tr("Hali rasm yo'q"), "muted"), 0, 0, Qt.AlignCenter)
        self.count = len(items)

    def _drop(self, key):
        if key[0] == "db":
            self.gone.add(key[1])
        else:
            self.new.pop(key[1])
        self._draw()

    def _add(self, paths):
        bad = []
        for p in paths:
            crop, emb = face_photo(self.e.faces, imread(p))
            if crop is None:
                bad.append(f"{Path(p).name}: {tr(emb)}")
            else:
                self.new.append((crop, emb))
        self._warn(bad)

    def _warn(self, bad):
        self.bad = [b.split(": ", 1)[-1] for b in bad]
        other = self._similar()
        txt = tr("Qabul qilinmadi - {why}", why="; ".join(bad)) if bad else ""
        if other:
            txt += ("\n" if txt else "") + tr("Diqqat: bu yuz bazadagi {name} ga juda o'xshaydi.", name=other)
        self.msg.setText(txt)
        self.msg.setStyleSheet(f"color:{T.AMBER}")

    def _similar(self):
        ids, g = self.db.gallery()
        for _, e in self.new:
            for i, s in zip(ids, g @ e if len(ids) else []):
                if i != self.eid and s > .5:
                    return full_name(self.db.employee(int(i)))
        return None

    def _files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, tr("Xodim rasmlari"), "", tr("Rasmlar ({ext})", ext="*.jpg *.jpeg *.png *.bmp *.webp"))
        if fs:
            busy(lambda: self._add(fs))
            self._draw()

    def _cam(self):
        d = CamShot(self, self.e)
        d.exec()
        d.t.stop()
        self.new += d.shots
        self._warn([])
        self._draw()

    def _save(self):
        d = {k: w.text().strip() for k, w in self.f.items()}
        if not d["first"]:
            self.f["first"].setFocus()
            self.msg.setText(tr("Ismini yozing"))
            self.msg.setStyleSheet(f"color:{T.RED}")
            return
        if not self.count and not Ask.confirm(self, tr("Rasm qo'shilmagan"), tr("Rasmsiz xodimni kamera taniy olmaydi. "
                                              "Baribir saqlansinmi?"), tr("Rasmsiz saqlash"), False):
            return
        d |= {"work_start": self.t1.time().toString("HH:mm"), "work_end": self.t2.time().toString("HH:mm"),
              "days": "".join("1" if c.isChecked() else "0" for c in self.days), "note": self.note.toPlainText().strip()}
        self.eid = self.db.save_employee(d, self.eid)
        for p in self.db.photos(self.eid):
            if p["id"] in self.gone:
                self.db.x("DELETE FROM photos WHERE id=?", p["id"])
                Path(p["path"]).unlink(missing_ok=True)
        self._store()
        self.accept()

    def _store(self):
        for n, (crop, emb) in enumerate(self.new):
            path = PHOTOS / f"{self.eid}_{int(time.time() * 1000)}_{n}.jpg"
            imwrite(path, crop)
            self.db.add_photo(self.eid, path, emb)
        if self.photo:
            self.db.name_unknown(self.photo, self.eid)


class Profile(QDialog):
    changed = Signal()

    def __init__(self, parent, engine, thumbs, eid):
        super().__init__(parent)
        self.e, self.db, self.thumbs, self.eid = engine, engine.db, thumbs, eid
        self.span = 30
        self.resize(980, 780)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(22, 20, 22, 20)
        self.root.setSpacing(12)
        self.t = QTimer(self, interval=1000)
        self.t.timeout.connect(self.tick)
        self.build()
        self.t.start()

    def build(self):
        T.clear(self.root)
        e = self.emp = self.db.employee(self.eid)
        self.setWindowTitle(full_name(e))
        ph = T.label()
        ph.setPixmap(T.rounded(self.thumbs.get(self.eid), 96, 12))
        info = QVBoxLayout()
        info.setSpacing(3)
        info.addWidget(T.label(full_name(e), "h1"))
        info.addWidget(T.label(", ".join(x for x in (e["position"], e["dept"]) if x) or tr("Lavozim kiritilmagan"), "muted"))
        info.addWidget(T.label(f"ID {e['code'] or str(e['id']).zfill(4)}"
                               + ("   " + tr("Tel: {x}", x=e["phone"]) if e["phone"] else "")
                               + "   " + tr("Ish vaqti: {x}", x=f"{e['work_start']}-{e['work_end']}"), "muted"))
        if e["note"]:
            info.addWidget(T.label(e["note"], "muted", True))
        self.st = T.label("")
        self.st.setFont(T.mono(17, True))
        info.addWidget(self.st)
        b = QVBoxLayout()
        b.addWidget(T.button(tr("Tahrirlash"), self._edit))
        b.addWidget(T.button(tr("O'chirish"), self._delete, "danger"))
        b.addStretch(1)
        self.root.addLayout(T.row(ph, info, None, b, spacing=16))
        self.root.addWidget(T.label(tr("Bugun"), "h2"))
        self.k = [kpi(tr("Keldi"), "-"), kpi(tr("Oxirgi ko'rindi"), "-"), kpi(tr("Ishladi"), "-", T.GREEN),
                  kpi(tr("Ishlamadi"), "-", T.RED), kpi(tr("Ko'rinmadi"), "-"), kpi(tr("Samaradorlik"), "-")]
        self.root.addLayout(T.row(*self.k))
        self.bar = DayBar()
        self.bar.setFixedHeight(46)
        self.root.addWidget(self.bar)
        self.b7 = T.button(tr("7 kun"), lambda: self._span(7), "seg")
        self.b30 = T.button(tr("30 kun"), lambda: self._span(30), "seg")
        for x in (self.b7, self.b30):
            x.setCheckable(True)
        self.root.addLayout(T.row(T.label(tr("Kunlar bo'yicha"), "h2"), None, self.b7, self.b30))
        self.chart = BarChart()
        self.chart.setFixedHeight(170)
        self.root.addWidget(self.chart)
        self.tab = table([tr("Kun"), tr("Keldi"), tr("Ketdi"), tr("Ishladi"), tr("Ishlamadi"), tr("Tushlik"), tr("Ko'rinmadi"), tr("Samara"), tr("Kechikish")])
        self.tab.currentCellChanged.connect(lambda r, *_: None)
        self.root.addWidget(self.tab, 1)
        self._span(self.span)
        self.tick()

    def _span(self, n):
        self.span = n
        self.b7.setChecked(n == 7)
        self.b30.setChecked(n == 30)
        reps = period_report(self.db, self.eid, str(date.today() - timedelta(days=n - 1)), str(date.today()))
        self.chart.set(reps)
        self.tab.setRowCount(len(reps))
        hm = lambda t: time.strftime("%H:%M", time.localtime(t))  # noqa: E731
        for i, r in enumerate(reversed(reps)):
            late = late_minutes(self.emp, r)
            y, m, d = r["day"].split("-")
            wd = DAYS[date(int(y), int(m), int(d)).weekday()]
            for c, x in enumerate((cell(f"{d}.{m}.{y}, {tr(wd)}"), cell(hm(r["first"])), cell(hm(r["last"])),
                                   cell(T.dur(r["work"], True), T.GREEN), cell(T.dur(r["idle"], True), T.SOFT),
                                   cell(T.dur(r["lunch"], True)), cell(T.dur(r["away"], True)),
                                   cell(f"{r['eff']:.0f}%"),
                                   cell(tr("{m} daq", m=late) if late > self.db.settings["late_min"] else "-",
                                        T.AMBER if late > self.db.settings["late_min"] else T.MUTED))):
                self.tab.setItem(i, c, x)

    def tick(self):
        s = self.e.time.status(self.eid)
        name, c = T.STATE[s["state"]]
        self.st.setText(name + (f"  {T.dur(s['timer'])}" if s["timer"] is not None else ""))
        self.st.setStyleSheet(f"color:{c};font-family:'{T.MONO}';font-size:17px;font-weight:700")
        r = day_report(self.db, self.eid, day_of(time.time()))
        if r:
            hm = lambda t: time.strftime("%H:%M", time.localtime(t))  # noqa: E731
            w, i = s["today"]["work"], s["today"]["idle"]
            vals = (hm(r["first"]), hm(r["last"]), T.dur(w), T.dur(i), T.dur(r["away"]),
                    f"{w / (w + i) * 100 if w + i else 0:.0f}%")
            for k, v in zip(self.k, vals):
                k.value.setText(v)
            self.bar.set(r)

    def _edit(self):
        if EmployeeForm(self, self.e, self.eid).exec():
            self.thumbs.drop(self.eid)
            self.changed.emit()
            self.build()

    def _delete(self):
        if Ask.confirm(self, tr("Xodim o'chirilsinmi?"), tr(
                "{name}, uning rasmlari va butun ish vaqti tarixi o'chadi. Buni qaytarib bo'lmaydi.",
                name=full_name(self.emp)), tr("O'chirish")):
            for p in self.db.photos(self.eid):
                Path(p["path"]).unlink(missing_ok=True)
            self.db.delete_employee(self.eid)
            self.thumbs.drop(self.eid)
            self.t.stop()
            self.changed.emit()
            self.accept()


class PeoplePage(QWidget):
    changed = Signal()
    openStaff = Signal(int)

    def __init__(self, engine, thumbs):
        super().__init__()
        self.setObjectName("page")
        self.e, self.db, self.thumbs = engine, engine.db, thumbs
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)
        self.find = QLineEdit(placeholderText=tr("Qidirish..."))
        self.find.setFixedWidth(230)
        self.find.textChanged.connect(self._filter)
        lay.addLayout(T.row(T.label(tr("Xodimlar"), "h1"), None, self.find,
                            T.button(tr("Xodim qo'shish"), self.add, "primary")))
        self.tab = table(["", tr("Ism, familiya"), tr("Lavozim"), tr("Bo'lim"), tr("Ish vaqti"), tr("Rasmlar"), tr("Hozir")], 1)
        self.tab.setIconSize(QSize(38, 38))
        self.tab.verticalHeader().setDefaultSectionSize(52)
        self.tab.setCursor(Qt.PointingHandCursor)
        self.tab.cellClicked.connect(lambda r, c: self.openStaff.emit(self.tab.item(r, 1).data(Qt.UserRole)))
        for k in (Qt.Key_Return, Qt.Key_Enter):
            QShortcut(k, self.tab, self._open, context=Qt.WidgetShortcut)
        self.empty = T.label(tr("Hali xodim yo'q. \"Xodim qo'shish\" tugmasi bilan ismini va rasmlarini kiriting."), "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.empty, 1)
        lay.addWidget(self.tab, 1)

    def showEvent(self, _):
        self.refresh()

    def refresh(self):
        em = self.db.employees()
        self.empty.setVisible(not em)
        self.tab.setVisible(bool(em))
        n = {r["emp_id"]: r["n"] for r in self.db.q("SELECT emp_id,COUNT(*) n FROM photos GROUP BY emp_id")}
        self.tab.setRowCount(len(em))
        for i, e in enumerate(em):
            ic = cell("")
            ic.setIcon(QIcon(T.rounded(self.thumbs.get(e["id"]), 38)))
            k = n.get(e["id"], 0)
            st = T.STATE[self.e.time.status(e["id"])["state"]]
            for c, x in enumerate((ic, cell(full_name(e), None, e["id"]), cell(e["position"]), cell(e["dept"]),
                                   cell(f"{e['work_start']}-{e['work_end']}"),
                                   cell(tr("{n} ta", n=k) if k else tr("Rasm yo'q"), T.AMBER if k < 3 else None), cell(*st))):
                self.tab.setItem(i, c, x)
        self._filter(self.find.text())

    def _open(self):
        r = self.tab.currentRow()
        if r >= 0:
            self.openStaff.emit(self.tab.item(r, 1).data(Qt.UserRole))

    def _filter(self, t):
        for r in range(self.tab.rowCount()):
            s = " ".join(self.tab.item(r, c).text() for c in (1, 2, 3)).lower()
            self.tab.setRowHidden(r, t.strip().lower() not in s)

    def add(self, photo=None):
        if EmployeeForm(self.window(), self.e, None, photo).exec():
            self.changed.emit()
            self.refresh()
            return True
