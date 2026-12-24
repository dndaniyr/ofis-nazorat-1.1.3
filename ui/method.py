"""Ish holati sahifasi: xodim ishlayotganini qaysi usulda aniqlash va namunalar."""
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QGridLayout, QScrollArea, QSizePolicy, QStackedWidget,
                               QVBoxLayout, QWidget)

from core.db import full_name
from core.i18n import tr
from core.posture import IMAGE, VIDEO, biggest_person, shots_from_file

from . import theme as T
from .cams import DeskDialog, Worker
from .widgets import Ask, ClickFrame

METHODS = (("examples", "Namuna bo'yicha", "Ishlayotgan va ishlamayotgan odam rasm yoki videosini yuklaysiz, dastur "
                                           "shunga o'xshatib aniqlaydi."),
           ("desk", "Ish joyi bo'yicha", "Har bir xodimning joyini chizasiz. Ichida bo'lsa ishlayapti, chiqib ketsa "
                                         "ishlamayapti."),
           ("auto", "Avtomatik", "Xodim kompyuter oldida bo'lsa ishlayapti. Hech narsa sozlash shart emas."))


def kinds():
    return {"work": (tr("Ishlayotgan holat"), T.GREEN,
                     tr("Masalan: monitorga qarab o'tiribdi, klaviaturada yozyapti, hujjat o'qiyapti.")),
            "idle": (tr("Ishlamayotgan holat"), T.RED,
                     tr("Masalan: telefonda SMS yozyapti, gaplashyapti, uxlayapti, stoldan nari turibdi."))}


class Recorder(QDialog):
    """Ulangan kameradan 10 soniyalik namuna yozish"""
    WAIT, LEN = 4, 10

    def __init__(self, parent, engine, kind):
        super().__init__(parent)
        self.e, self.shots, self.t0, self.near, self.busy = engine, [], None, None, False
        title, color, hint = kinds()[kind]
        self.setWindowTitle(tr("Kameradan yozish"))
        self.resize(760, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(T.label(title, "h1"))
        lay.addWidget(T.label(tr("Boshlashni bosing va {a} soniya ichida kerakli holatga o'ting. {b} soniya yoziladi. "
                                 "{hint}", a=self.WAIT, b=self.LEN, hint=hint), "muted", True))
        self.cam = QComboBox()
        for c in engine.cams.values():
            self.cam.addItem(c.name_, c.id)
        self.view = T.label(tr("Kameradan tasvir kutilmoqda..."))
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(640, 360)
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        lay.addWidget(self.cam)
        lay.addWidget(self.view, 1)
        self.msg = T.label("", "h2")
        self.go = T.button(tr("Boshlash"), self._start, "primary")
        lay.addLayout(T.row(self.msg, None, T.button(tr("Bekor qilish"), self.reject), self.go))
        self.tm = QTimer(self, interval=80)
        self.tm.timeout.connect(self._tick)
        self.tm.start()

    def _start(self):
        self.t0, self.shots, self.near, self.last = time.time(), [], None, 0
        self.go.setEnabled(False)
        self.cam.setEnabled(False)

    def _tick(self):
        c = self.e.cams.get(self.cam.currentData())
        f = c.frame if c else None
        if f is None:
            return
        self.view.setPixmap(T.to_pixmap(f).scaled(self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if self.t0 is None:
            return
        dt = time.time() - self.t0 - self.WAIT
        if dt < 0:
            self.msg.setText(tr("Tayyorlaning: {n}", n=int(-dt) + 1))
        elif dt < self.LEN:
            self.msg.setText(tr("Yozilmoqda: {n}", n=int(self.LEN - dt) + 1))
            if not self.busy and time.time() - self.last > .4 and self.e.det:
                self.busy, self.last = True, time.time()
                Worker(self, lambda: biggest_person(self.e.det, f, self.near), self._got)
        elif not self.busy:
            self.tm.stop()
            if self.shots:
                self.accept()
            else:
                self.msg.setText(tr("Kadrda odam topilmadi. Qayta urinib ko'ring."))
                self.t0 = None
                self.go.setEnabled(True)
                self.cam.setEnabled(True)
                self.tm.start()

    def _got(self, r):
        self.busy = False
        if r and r[0] is not None:
            self.shots.append(r[0])
            self.near = r[1]

    def done(self, r):
        self.tm.stop()
        super().done(r)


class MethodPage(QWidget):
    changed = Signal()

    def __init__(self, engine):
        super().__init__()
        self.setObjectName("page")
        self.e, self.db, self.p = engine, engine.db, engine.posture
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        lay.addWidget(T.label(tr("Ish holati"), "h1"))
        lay.addWidget(T.label(tr("Xodim ishlayotganini dastur qaysi usulda aniqlasin? Bittasini tanlang."), "muted"))
        top = QGridLayout()
        top.setSpacing(10)
        self.cards = {}
        for i, (k, name, text) in enumerate(METHODS):
            f = ClickFrame()
            v = QVBoxLayout(f)
            v.setContentsMargins(16, 14, 16, 14)
            v.setSpacing(5)
            mark = T.label()
            v.addLayout(T.row(T.label(tr(name), "h2"), None, mark))
            v.addWidget(T.label(tr(text), "muted", True))
            v.addStretch(1)
            f.clicked.connect(lambda k=k: self.choose(k))
            self.cards[k] = (f, mark)
            top.addWidget(f, 0, i)
            top.setColumnStretch(i, 1)
        lay.addLayout(top)
        self.warn = T.label("", wrap=True)
        self.warn.setStyleSheet(f"color:{T.AMBER}")
        lay.addWidget(self.warn)
        self.stack = QStackedWidget()
        for w in (self._examples(), self._desks(), self._auto()):
            self.stack.addWidget(w)
        lay.addWidget(self.stack, 1)
        self.refresh()

    def showEvent(self, _):
        self.refresh()

    def choose(self, k):
        self.db.set("method", k)
        self.refresh()
        self.changed.emit()

    # --- sahifalar
    def _examples(self):
        w = QWidget()
        g = QGridLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(10)
        self.cols = {}
        for i, (k, (title, color, hint)) in enumerate(kinds().items()):
            head = T.label(title, "h2")
            head.setStyleSheet(f"color:{color}")
            n = T.label("", "muted")
            up = T.button(tr("Rasm yoki video yuklash"), lambda k=k: self._pick(k), "primary")
            rec = T.button(tr("Kameradan yozish"), lambda k=k: self._record(k))
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            inner = QWidget()
            lst = QVBoxLayout(inner)
            lst.setContentsMargins(0, 0, 4, 0)
            lst.setSpacing(6)
            lst.setAlignment(Qt.AlignTop)
            sc.setWidget(inner)
            c = T.card(T.row(head, None, n), T.label(hint, "muted", True), T.row(up, rec, None), sc, spacing=10)
            c.layout().setStretch(3, 1)
            g.addWidget(c, 0, i)
            g.setColumnStretch(i, 1)
            self.cols[k] = (n, lst, up, rec)
        self.info = T.label("", "muted", True)
        g.addWidget(self.info, 1, 0, 1, 2)
        g.setRowStretch(0, 1)
        return w

    def _desks(self):
        self.desk_box = T.card(spacing=10, margin=16)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.desk_box)
        v.addStretch(1)
        return w

    def _auto(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(T.card(
            T.label(tr("Dastur nimaga qaraydi"), "h2"),
            T.label(tr("Yashil: xodim yonida monitor yoki noutbuk ko'rinib turibdi va u bir joyda turibdi yoki o'tiribdi."),
                    wrap=True),
            T.label(tr("Qizil: xodim kompyuterdan uzoqda, yurib yuribdi yoki qo'lida telefon ushlab turibdi."), wrap=True),
            T.label(tr("Monitor kadrda ko'rinishi shart. Ko'rinmasa, ish joyi yoki namuna usulini tanlang. Telefon qoidasi va "
                    "kutish vaqtlari Sozlamalar sahifasida."), "muted", True), margin=16))
        v.addStretch(1)
        return w

    # --- holat
    def refresh(self):
        m = self.db.settings["method"]
        for k, (f, mark) in self.cards.items():
            on = k == m
            f.setStyleSheet("QFrame#card{border:%s;border-radius:10px;background:%s}" % (
                (f"2px solid {T.GREEN}", T.ON) if on else (f"1px solid {T.LINE}", T.CARD)))
            mark.setText(tr("Tanlangan") if on else tr("Tanlash"))
            mark.setStyleSheet(f"color:{T.GREEN if on else T.MUTED};font-size:12px")
        self.stack.setCurrentIndex([x[0] for x in METHODS].index(m))
        warn, total = "", {}
        for k, (n, lst, *_) in self.cols.items():
            T.clear(lst)
            src = self.p.sources(k)
            total[k] = len(src)
            n.setText(tr("{n} ta namuna", n=len(src)) if src else "")
            for s in src:
                lst.addWidget(self._tile(s))
            if not src:
                lst.addWidget(T.label(tr("Hali namuna yo'q"), "muted"))
        if m == "examples":
            if self.p.model is None:
                warn = (tr("Ikkala turga ham kamida bittadan namuna qo'shing. Ungacha dastur avtomatik usulda ishlab turadi."))
            q = self.p.quality
            tip = (tr("Eng yaxshi natija uchun har turga 5-10 ta namuna qo'shing va ularni xodimlarni kuzatadigan kameraning "
                   "o'zidan yozing. Rasmda bir nechta odam bo'lsa, eng kattasi olinadi."))
            pct = f"<b style='color:{T.GREEN if q >= .85 else T.AMBER}'>{q * 100:.0f}%</b>" if q is not None else ""
            self.info.setText((tr("O'z namunalarida tekshirilgan aniqlik: {x}.", x=pct) + " " if pct else "") + tip)
        elif m == "desk":
            warn = self._fill_desks()
        self.warn.setText(warn)
        self.warn.setVisible(bool(warn))

    def _tile(self, s):
        pic = T.label()
        pic.setPixmap(T.rounded(QPixmap(s["path"]), 48))
        name = T.label(s["name"])
        name.setToolTip(s["name"])
        name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v = QVBoxLayout()
        v.setSpacing(1)
        v.addWidget(name)
        v.addWidget(T.label(tr("{n} kadr", n=s["n"]), "muted"))
        c = T.card(pic, v, T.button(tr("O'chirish"), lambda: self._remove(s)), horizontal=True, margin=8, spacing=10)
        c.layout().setStretch(1, 1)
        return c

    def _fill_desks(self):
        lay = self.desk_box.layout()
        T.clear(lay)
        lay.addWidget(T.label(tr("Ish joylarini chizish"), "h2"))
        lay.addWidget(T.label(tr("Kamerani tanlang, xodimni belgilang va uning o'tiradigan joyini to'rtburchak qilib chizing. "
                              "Chizilgandan keyin kamerani qo'zg'atmang."), "muted", True))
        names = {e["id"]: full_name(e) for e in self.db.employees()}
        desks = self.db.q("SELECT cam_id,emp_id FROM desks")
        cams = self.db.q("SELECT id,name FROM cameras WHERE enabled=1 ORDER BY id")
        for c in cams:
            who = [names[d["emp_id"]] for d in desks if d["cam_id"] == c["id"] and d["emp_id"] in names]
            t = T.label(", ".join(who) or tr("hali joy chizilmagan"), "muted", True)
            lay.addLayout(T.row(T.label(c["name"]), t, T.button(tr("Joylarni chizish"), lambda c=c: self._draw(c["id"]),
                                                                "primary" if not who else None)))
            lay.itemAt(lay.count() - 1).layout().setStretch(1, 1)
        if not cams:
            lay.addWidget(T.label(tr("Avval Kameralar sahifasida kamera qo'shing."), "muted"))
        have = {d["emp_id"] for d in desks}
        rest = [n for i, n in names.items() if i not in have]
        return tr("Joyi chizilmagan: {names}. Ular uchun avtomatik usul ishlaydi.", names=", ".join(rest)) if rest else ""

    def _draw(self, cid):
        if not self.db.employees():
            Ask.info(self, tr("Avval xodim qo'shing"), tr("Ish joyini belgilash uchun bazada kamida bitta xodim bo'lishi kerak."))
            return
        d = DeskDialog(self.window(), self.e, cid)
        if d.exec():
            self.e.reload_desks()
        d.t.stop()
        self.refresh()

    # --- namunalar
    def _wait(self, text=None):
        for n, _, up, rec in self.cols.values():
            up.setEnabled(text is None)
            rec.setEnabled(text is None)
        if text:
            self.info.setText(text)

    def _pick(self, kind):
        ext = " ".join("*" + e for e in IMAGE + VIDEO)
        fs, _ = QFileDialog.getOpenFileNames(self, kinds()[kind][0], "", tr("Rasm va videolar ({ext})", ext=ext))
        if fs:
            self.load(kind, fs)

    def load(self, kind, files):
        if self.e.det is None:
            Ask.info(self, tr("Model hali yuklanmoqda"), tr("Bir necha soniyadan keyin qayta urinib ko'ring."))
            return
        self._wait(tr("{n} ta fayl o'rganilmoqda, kuting...", n=len(files)))

        def work():
            bad = []
            for f in files:
                try:
                    s = shots_from_file(f, self.e.det)
                    if not s or not self.p.add(kind, Path(f).name, s):
                        bad.append(Path(f).name)
                except Exception as x:
                    print("namuna:", f, x)
                    bad.append(Path(f).name)
            return bad

        def done(bad):
            self._wait()
            self.refresh()
            if bad:
                Ask.info(self, tr("Ayrim fayllar qo'shilmadi"), tr("Bu fayllarda odam topilmadi yoki fayl ochilmadi: {names}",
                                                              names=", ".join(bad[:8]) + (" va boshqalar" if len(bad) > 8 else "")))
        Worker(self, work, done)

    def _record(self, kind):
        if not self.e.cams:
            Ask.info(self, tr("Kamera ulanmagan"), tr("Avval Kameralar sahifasida kamera qo'shing."))
            return
        d = Recorder(self.window(), self.e, kind)
        if d.exec():
            self._wait(tr("Yozilgan namuna o'rganilmoqda, kuting..."))
            name = f"{d.cam.currentText()}, {time.strftime('%d.%m %H:%M')}"
            Worker(self, lambda: self.p.add(kind, name, d.shots), lambda _: (self._wait(), self.refresh()))

    def _remove(self, s):
        if Ask.confirm(self, tr("Namuna o'chirilsinmi?"), tr("\"{name}\" namunasi o'chadi va dastur qolganlaridan qayta o'rganadi.",
                                                              name=s["name"]), tr("O'chirish")):
            self.p.remove(s["src"])
            self.refresh()
