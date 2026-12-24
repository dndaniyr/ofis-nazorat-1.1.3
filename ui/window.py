import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QApplication, QButtonGroup, QComboBox,
                               QHBoxLayout, QLineEdit, QMainWindow, QPlainTextEdit, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from core.i18n import LANGS, lang, say, tr

from . import theme as T
from .cams import CamerasPage
from .live import LivePage
from .method import MethodPage
from .people import PeoplePage, Profile
from .reports import EventsPage, ReportPage, kinds
from .settings import SettingsPage
from .widgets import Ask, Toast


class Bridge(QObject):
    event = Signal(int, str, str, object)


# bu maydonlar strelkalarni o'zi ishlatadi
OWN_KEYS = (QAbstractItemView, QAbstractSlider, QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit)
MOVE = {Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End}


class Main(QMainWindow):
    def __init__(self, engine):
        super().__init__()
        self.e, self.db = engine, engine.db
        self.setWindowTitle("Ofis Nazorat")
        self.resize(1440, 860)
        self.setMinimumSize(1080, 660)
        self.thumbs = T.Thumbs(self.db)
        self.nav = self.toast = self.fold = None
        self.fold_until = 0.0
        self.edge = QTimer(self, interval=100)
        self.edge.timeout.connect(self._edge)
        self._build()
        QApplication.instance().installEventFilter(self)
        self.bridge = Bridge()
        self.bridge.event.connect(self._event)
        engine.time.on_event = lambda *a: self.bridge.event.emit(*a)
        t = QTimer(self, interval=1000)
        t.timeout.connect(self._tick)
        t.start()
        self.cleanup()

    def _tick(self):
        self.clock.setText(time.strftime("%d.%m.%Y  %H:%M:%S"))

    def _build(self):
        """Oyna ichini qurish. Mavzu yoki til o'zgarganda qaytadan chaqiriladi"""
        engine = self.e
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = self.side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(196)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(12, 18, 12, 14)
        sv.setSpacing(4)
        logo = T.label()
        logo.setPixmap(T.app_icon().pixmap(30, 30))
        name = T.label("Ofis Nazorat", "h2")
        hide = T.button("\u2039", lambda: self.show_side(False), "fold", tr("Menyuni yopish"))
        hide.setFixedSize(26, 26)
        hide.setFocusPolicy(Qt.NoFocus)
        sv.addLayout(T.row(logo, name, None, hide))
        sv.addSpacing(16)
        self.stack = QStackedWidget()
        self.live = LivePage(engine, self.thumbs)
        self.people = PeoplePage(engine, self.thumbs)
        self.rep = ReportPage(engine)
        self.ev = EventsPage(engine)
        self.cams = CamerasPage(engine)
        self.method = MethodPage(engine)
        self.sett = SettingsPage(engine)
        self.nav = QButtonGroup(self)
        for i, (t, p) in enumerate(((tr("Jonli ekran"), self.live), (tr("Xodimlar"), self.people), (tr("Hisobot"), self.rep),
                                    (tr("Voqealar"), self.ev), (tr("Kameralar"), self.cams), (tr("Ish holati"), self.method),
                                    (tr("Sozlamalar"), self.sett))):
            b = T.button(t, name="nav")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)      # strelkalar menyuda emas, ochiq oynada yursin
            p.setFocusPolicy(Qt.ClickFocus)
            self.nav.addButton(b, i)
            sv.addWidget(b)
            self.stack.addWidget(p)
        self.nav.idClicked.connect(self.go)
        self.nav.button(0).setChecked(True)
        sv.addStretch(1)
        langs = QButtonGroup(side)
        look = []
        for k, name in LANGS:
            b = T.button({"uz": "O'Z"}.get(k, k.upper()), lambda k=k: self.look("lang", k), "mini", name)
            b.setCheckable(True)
            b.setChecked(k == lang())
            langs.addButton(b)
            look.append(b)
        light = self.db.settings["theme"] == "light"
        b = T.button("", lambda: self.look("theme", "dark" if light else "light"), "mini",
                     tr("Qorong'i mavzu") if light else tr("Yorug' mavzu"))
        b.setIcon(T.theme_icon(not light))
        for x in (*look, b):
            x.setFocusPolicy(Qt.NoFocus)
        sv.addLayout(T.row(*look, None, b, spacing=4))
        sv.addSpacing(8)
        self.clock = T.label("", "muted")
        self.clock.setAlignment(Qt.AlignCenter)
        sv.addWidget(self.clock)
        h.addWidget(side)
        h.addWidget(self.stack, 1)
        self.toast = Toast(self)
        self.fold = T.button("\u203a", lambda: self.show_side(True), "fold", tr("Menyuni ochish"))
        self.fold.setParent(self)
        self.fold.setFixedSize(24, 72)
        self.fold.setFocusPolicy(Qt.NoFocus)
        self.fold.hide()

        self.live.openStaff.connect(self.profile)
        self.live.goCameras.connect(lambda: (self.go(4), self.cams.add()))
        self.live.goStaff.connect(lambda: (self.go(1), self.people.add()))
        self.people.openStaff.connect(self.profile)
        self.people.changed.connect(self.people_changed)
        self.rep.openStaff.connect(self.profile)
        self.ev.addFrom.connect(lambda p: self.people.add(p) and self.ev.refresh())
        self.cams.changed.connect(self.cams_changed)
        self.sett.modeChanged.connect(self.mode_changed)
        self.sett.look.connect(self.look)
        self._tick()
        self.setCentralWidget(root)               # eski sahifalar shu yerda o'chadi
        if not self.db.settings["sidebar"]:
            self.show_side(False)

    def go(self, i):
        self.nav.button(i).setChecked(True)
        self.stack.setCurrentIndex(i)
        self._target().setFocus()

    def look(self, key, val):
        """Mavzu yoki tilni almashtirish"""
        if self.db.settings[key] != val:
            self.db.set(key, val)
            QTimer.singleShot(0, self._relook)    # bosilgan tugmaning o'zi ham qayta quriladi, avval u ishini tugatsin

    def _relook(self):
        page = self.nav.checkedId()
        for x in (self.nav, self.toast, self.fold):
            x.deleteLater()
        self.toast.hide()
        self.fold.hide()
        T.setup(QApplication.instance(), self.db.settings["theme"], self.db.settings["lang"])
        self._build()
        self.go(page)

    # --- chap menyu
    def show_side(self, on):
        self.side.setVisible(on)
        self.db.set("sidebar", on)
        self.fold.hide()
        self.fold_until = time.time() + 2.5       # yopilgandan keyin tugma qayerdaligi bir oz ko'rinib tursin
        self.edge.stop() if on else self.edge.start()

    def _edge(self):
        """Menyu yopiq: sichqoncha chap chetga kelganda ochish tugmasi chiqadi"""
        p = self.mapFromGlobal(QCursor.pos())
        near = self.isActiveWindow() and 0 <= p.x() < 44 and 0 <= p.y() < self.height()
        on = near or time.time() < self.fold_until
        if on:
            self.fold.move(0, (self.height() - self.fold.height()) // 2)
            self.fold.raise_()
        if on != self.fold.isVisible():
            self.fold.setVisible(on)

    # --- klaviatura
    def _target(self):
        """Ochiq sahifada strelkalar nimani yurgizadi: jadval, bo'lmasa sahifaning o'zi"""
        page = self.stack.currentWidget()
        tab = getattr(page, "tab", None)
        return tab if tab is not None and not tab.isHidden() else page

    def eventFilter(self, o, ev):
        if ev.type() == QEvent.KeyPress and ev.key() in MOVE and not ev.modifiers() & ~Qt.KeypadModifier \
                and QApplication.activeWindow() is self and not QApplication.activePopupWidget():
            f = QApplication.focusWidget()
            t = self._target()
            first = (isinstance(t, QAbstractItemView) and t.rowCount() > 0 and not t.selectedIndexes()
                     and t.selectionMode() != QAbstractItemView.NoSelection)      # hali qator tanlanmagan
            if o is not (f or self) or isinstance(f, OWN_KEYS) and not (f is t and first):
                return False
            if isinstance(t, QAbstractItemView):
                t.setFocus()
                if first:
                    t.setCurrentCell(0, 0)
                else:
                    QApplication.sendEvent(t, ev)
                return True
            for a in t.findChildren(QScrollArea):
                b = a.verticalScrollBar()
                if a.isVisible() and b.maximum() > 0:
                    b.setValue({Qt.Key_Up: b.value() - 60, Qt.Key_Down: b.value() + 60, Qt.Key_Home: 0,
                                Qt.Key_End: b.maximum(), Qt.Key_PageUp: b.value() - b.pageStep(),
                                Qt.Key_PageDown: b.value() + b.pageStep()}[ev.key()])
                    break
            return True
        return False

    def profile(self, eid):
        d = Profile(self, self.e, self.thumbs, eid)
        d.changed.connect(self.people_changed)
        d.exec()
        d.t.stop()
        if self.people.isVisible():
            self.people.refresh()

    def people_changed(self):
        self.thumbs.drop()
        self.e.reload_people()
        self.live.rebuild()

    def cams_changed(self):
        self.e.sync_cameras()
        self.live.rebuild()

    def mode_changed(self):
        for b in self.live.group.buttons():
            b.setChecked(b.property("mode") == self.db.settings["show_mode"])
        self.live.pick.setVisible(self.db.settings["show_mode"] == "list")

    def _event(self, _id, kind, text, _emp):
        self.toast.show_text(say(text), kinds().get(kind, ("", T.GREEN))[1])
        if self.ev.isVisible():
            self.ev.refresh()

    def cleanup(self):
        """Eskirgan notanish kadrlarni o'chirish"""
        lim = time.time() - self.db.settings["keep_days"] * 86400
        for r in self.db.q("SELECT id,snap FROM events WHERE snap IS NOT NULL AND ts<?", lim):
            Path(r["snap"]).unlink(missing_ok=True)
            self.db.x("UPDATE events SET snap=NULL WHERE id=?", r["id"])

    def closeEvent(self, ev):
        if self.e.cams and not Ask.confirm(self, tr("Dastur yopilsinmi?"), tr("Yopilsa, kuzatuv va ish vaqti hisobi to'xtaydi. "
                                           "Orqa fonda ishlashi uchun oynani yig'ib qo'ying."), tr("Yopish")):
            ev.ignore()
            return
        self.hide()
        self.e.stop()
        ev.accept()
