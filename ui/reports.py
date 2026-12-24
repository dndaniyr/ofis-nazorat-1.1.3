import time
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDateEdit, QFileDialog, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget)

from core.db import full_name
from core.export import export_xlsx
from core.i18n import say, tr
from core.worktime import late_minutes, period_report

from . import theme as T
from .widgets import Ask, DayBar, busy, cell, table

hm = lambda t: time.strftime("%H:%M", time.localtime(t))  # noqa: E731


class ReportPage(QWidget):
    openStaff = Signal(int)

    def __init__(self, engine):
        super().__init__()
        self.setObjectName("page")
        self.e, self.db = engine, engine.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        self.g = QButtonGroup(self)
        segs = []
        for k, t in (("day", tr("Bugun")), ("yest", tr("Kecha")), ("week", tr("Shu hafta")), ("month", tr("Shu oy"))):
            b = T.button(t, name="seg")
            b.setCheckable(True)
            b.setProperty("k", k)
            self.g.addButton(b)
            segs.append(b)
        segs[0].setChecked(True)
        self.g.buttonClicked.connect(lambda b: self._period(b.property("k")))
        self.d1, self.d2 = (QDateEdit(QDate.currentDate(), displayFormat="dd.MM.yyyy", calendarPopup=True) for _ in "12")
        for d in (self.d1, self.d2):
            d.userDateChanged.connect(self._custom)
        lay.addLayout(T.row(T.label(tr("Hisobot"), "h1"), None, T.button(tr("Excel'ga chiqarish"), self._export, "primary")))
        lay.addLayout(T.row(T.card(*segs, horizontal=True, margin=3, spacing=3), None, self.d1, T.label("-"), self.d2))
        self.tab = table([tr("Xodim"), tr("Keldi"), tr("Ketdi"), tr("Ishladi"), tr("Ishlamadi"), tr("Tushlik"), tr("Ko'rinmadi"), tr("Samara"),
                          tr("Kechikish")])
        self.tab.setCursor(Qt.PointingHandCursor)
        self.tab.cellClicked.connect(lambda r, c: self.openStaff.emit(self.tab.item(r, 0).data(Qt.UserRole)))
        lay.addWidget(self.tab, 3)
        self.lt = T.label(tr("Kun lentasi"), "h2")
        lay.addWidget(self.lt)
        leg = [T.label(f"<span style='color:{c}'>■</span> {n}", "muted") for n, c in
               ((tr("Ishladi"), T.GREEN), (tr("Ishlamadi"), T.RED), (tr("Tushlik"), T.AMBER), (tr("Ko'rinmadi"), T.NOSEE))]
        self.leg = QWidget()
        self.leg.setLayout(T.row(*leg, None, spacing=16))
        lay.addWidget(self.leg)
        self.sc = QScrollArea()
        self.sc.setWidgetResizable(True)
        w = QWidget()
        self.bars = QVBoxLayout(w)
        self.bars.setContentsMargins(0, 0, 6, 0)
        self.sc.setWidget(w)
        lay.addWidget(self.sc, 3)

    def showEvent(self, _):
        self.refresh()

    def _period(self, k):
        t = date.today()
        a, b = {"day": (t, t), "yest": (t - timedelta(1),) * 2, "week": (t - timedelta(t.weekday()), t),
                "month": (t.replace(day=1), t)}[k]
        for w, d in ((self.d1, a), (self.d2, b)):
            w.blockSignals(True)
            w.setDate(QDate(d.year, d.month, d.day))
            w.blockSignals(False)
        self.refresh()

    def _custom(self, *_):
        self.g.setExclusive(False)
        for b in self.g.buttons():
            b.setChecked(False)
        self.g.setExclusive(True)
        self.refresh()

    def _range(self):
        a, b = sorted((self.d1.date().toString("yyyy-MM-dd"), self.d2.date().toString("yyyy-MM-dd")))
        return a, b

    def data(self):
        a, b = self._range()
        return [(e, period_report(self.db, e["id"], a, b)) for e in self.db.employees()]

    def refresh(self):
        a, b = self._range()
        one = a == b
        data = self.data()
        self.tab.horizontalHeaderItem(1).setText(tr("Keldi") if one else tr("Kelgan kunlari"))
        self.tab.horizontalHeaderItem(2).setText(tr("Ketdi") if one else tr("O'rtacha kelishi"))
        self.tab.setRowCount(len(data))
        for i, (e, reps) in enumerate(data):
            s = {k: sum(r[k] for r in reps) for k in ("work", "idle", "lunch", "away")}
            late = [m for m in (late_minutes(e, r) for r in reps) if m > self.db.settings["late_min"]]
            if not reps:
                v = [cell(tr("Kelmadi"), T.MUTED)] + [cell("-", T.MUTED)] * 1 + [cell("-", T.MUTED) for _ in range(6)]
            else:
                if one:
                    c1, c2 = cell(hm(reps[0]["first"])), cell(hm(reps[0]["last"]))
                else:
                    m = sum(time.localtime(r["first"]).tm_hour * 60 + time.localtime(r["first"]).tm_min
                            for r in reps) // len(reps)
                    c1, c2 = cell(tr("{n} kun", n=len(reps))), cell(f"{m // 60:02d}:{m % 60:02d}")
                b_ = s["work"] + s["idle"]
                v = [c1, c2, cell(T.dur(s["work"], True), T.GREEN), cell(T.dur(s["idle"], True), T.SOFT),
                     cell(T.dur(s["lunch"], True)), cell(T.dur(s["away"], True)),
                     cell(f"{s['work'] / b_ * 100 if b_ else 0:.0f}%"),
                     cell((tr("{m} daq", m=late[0]) if one else tr("{n} marta", n=len(late))) if late else "-",
                          T.AMBER if late else T.MUTED)]
            for c, x in enumerate([cell(full_name(e), None, e["id"])] + v):
                self.tab.setItem(i, c, x)
        T.clear(self.bars)
        for x in (self.lt, self.leg, self.sc):
            x.setVisible(one)
        if one:
            ok = [(e, r[0]) for e, r in data if r]
            lo = min([time.localtime(r["first"]).tm_hour for _, r in ok] + [8])
            hi = max([time.localtime(r["last"]).tm_hour + 1 for _, r in ok] + [19])
            for e, r in ok:
                n = T.label(full_name(e))
                n.setFixedWidth(170)
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 0, 0, 0)
                h.addWidget(n, 0, Qt.AlignTop)
                h.addWidget(DayBar(r, lo, hi), 1)
                w.setFixedHeight(46)
                self.bars.addWidget(w)
            if not ok:
                self.bars.addWidget(T.label(tr("Bu kuni hech kim qayd etilmagan."), "muted"))
            self.bars.addStretch(1)

    def _export(self):
        a, b = self._range()
        docs = Path.home() / "Documents"
        name = str((docs if docs.exists() else Path.home()) / f"{tr('Hisobot')}_{a}_{b}.xlsx")
        p, _ = QFileDialog.getSaveFileName(self, tr("Hisobotni saqlash"), name, "Excel (*.xlsx)")
        if not p:
            return
        try:
            busy(lambda: export_xlsx(p, self.data(), self.db.settings["late_min"]))
            Ask.info(self, tr("Hisobot saqlandi"), p)
        except OSError:
            Ask.info(self, tr("Saqlanmadi"), tr("Fayl Excel'da ochiq bo'lsa, uni yoping va qayta urinib ko'ring."))


def kinds():
    return {"arrive": ("Keldi", T.GREEN), "back": ("Qaytdi", T.GREEN), "left": ("Chiqdi", T.GRAY),
            "late": ("Kechikdi", T.AMBER), "idle": ("Ishlamayapti", T.RED), "unknown": ("Notanish", T.AMBER),
            "known": ("Tanildi", T.GREEN)}


class EventsPage(QWidget):
    addFrom = Signal(str)

    def __init__(self, engine):
        super().__init__()
        self.setObjectName("page")
        self.db = engine.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        self.d = QDateEdit(QDate.currentDate(), displayFormat="dd.MM.yyyy", calendarPopup=True)
        self.d.dateChanged.connect(self.refresh)
        lay.addLayout(T.row(T.label(tr("Voqealar"), "h1"), None, self.d))
        self.tab = table([tr("Vaqt"), tr("Turi"), tr("Tafsilot")], 2)
        self.tab.currentCellChanged.connect(self._sel)
        self.img = T.label(tr("Notanish odam qatorini tanlasangiz, kadri shu yerda chiqadi."), "muted", True)
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setFixedSize(280, 340)
        self.btn = T.button(tr("Xodim qilib qo'shish"), self._add, "primary")
        self.btn.hide()
        r = QVBoxLayout()
        r.addWidget(T.card(self.img))
        r.addWidget(self.btn)
        r.addStretch(1)
        h = QHBoxLayout()
        h.setSpacing(14)
        h.addWidget(self.tab, 1)
        h.addLayout(r)
        lay.addLayout(h, 1)
        self.snap = None

    def showEvent(self, _):
        self.refresh()

    def refresh(self, *_):
        kind = kinds()
        ev = self.db.q("SELECT * FROM events WHERE day=? ORDER BY ts DESC LIMIT 1000", self.d.date().toString("yyyy-MM-dd"))
        r = self.tab.currentRow()
        cur = self.tab.item(r, 0).data(Qt.UserRole) if r >= 0 and self.tab.item(r, 0) else None
        self.tab.blockSignals(True)
        self.tab.setRowCount(len(ev))
        for i, e in enumerate(ev):
            n, c = kind.get(e["kind"], (e["kind"], None))
            for k, x in enumerate((cell(time.strftime("%H:%M:%S", time.localtime(e["ts"])), None, e["id"]), cell(tr(n), c),
                                   cell(say(e["text"]), None, e["snap"]))):
                self.tab.setItem(i, k, x)
        # yangi voqea tepadan qo'shilsa ham tanlangan qator o'sha voqeada qolsin
        row = next((i for i, e in enumerate(ev) if e["id"] == cur), -1)
        self.tab.setCurrentCell(row, 0) if row >= 0 else self.tab.setCurrentItem(None)
        self.tab.blockSignals(False)
        if cur is not None and row < 0:
            self._sel(-1)

    def _sel(self, r, *_):
        it = self.tab.item(r, 2) if r >= 0 else None
        self.snap = it.data(Qt.UserRole) if it else None
        pm = QPixmap(self.snap) if self.snap else QPixmap()
        self.btn.setVisible(not pm.isNull())
        if pm.isNull():
            self.img.setText(tr("Bu voqeada kadr yo'q."))
        else:
            self.img.setPixmap(pm.scaled(self.img.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _add(self):
        if self.snap:
            self.addFrom.emit(self.snap)
