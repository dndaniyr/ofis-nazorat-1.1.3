import sys

from PySide6.QtCore import Qt, QTime, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QComboBox, QScrollArea, QSlider, QSpinBox, QTimeEdit, QVBoxLayout, QWidget

from core.autostart import set_autostart
from core.i18n import LANGS, tr
from core.paths import DATA

from . import theme as T
from .live import ObjectList


class SettingsPage(QWidget):
    modeChanged = Signal()
    look = Signal(str, str)             # mavzu yoki til: (kalit, qiymat)

    def __init__(self, engine):
        super().__init__()
        self.setObjectName("page")
        self.e, self.db = engine, engine.db
        out = QVBoxLayout(self)
        out.setContentsMargins(22, 20, 22, 20)
        out.setSpacing(12)
        out.addWidget(T.label(tr("Sozlamalar"), "h1"))
        out.addWidget(T.label(tr("O'zgarishlar darrov saqlanadi."), "muted"))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        w = QWidget()
        self.l = QVBoxLayout(w)
        self.l.setContentsMargins(0, 0, 8, 0)
        self.l.setSpacing(12)
        sc.setWidget(w)
        out.addWidget(sc, 1)

        cs = []
        for key, items in (("theme", (("dark", tr("Qorong'i")), ("light", tr("Yorug'")))), ("lang", LANGS)):
            c = QComboBox()
            for k, t in items:
                c.addItem(t, k)
            c.setCurrentIndex(c.findData(self.db.settings[key]))
            c.activated.connect(lambda i, c=c, key=key: self.look.emit(key, c.itemData(i)))
            cs.append(c)
        self._card(tr("Ko'rinish va til"), (tr("Mavzu"), cs[0]), (tr("Til"), cs[1]))
        mode = QComboBox()
        for k, t in (("staff", tr("Faqat xodimlar")), ("all", tr("Hamma obyektlar")), ("list", tr("Faqat ro'yxatdagilar"))):
            mode.addItem(t, k)
        self.mode = mode
        mode.activated.connect(lambda i: (self.db.set("show_mode", mode.itemData(i)), self.modeChanged.emit()))
        self._card(tr("Ekranda nima ko'rinsin"),
                   (tr("Ko'rsatish rejimi"), mode),
                   (tr("Obyektlar ro'yxati"), T.button(tr("Tanlash"), lambda: ObjectList(self, self.db).exec())),
                   self._chk("staff_always", tr("Ro'yxat rejimida xodimlar ham doim ko'rinsin")),
                   self._chk("show_unknown", tr("Notanish odamlar ko'rinsin")),
                   self._chk("show_cards", tr("Xodim kartasi tasvir ustida ham chiqsin (o'ng panelda doim bor)")),
                   self._chk("show_desks", tr("Ish joylari chegarasi ko'rinsin")),
                   (tr("Obyektga ishonch chegarasi"), self._pct("obj_conf", 25, 80)))
        self._card(tr("Ish vaqti hisobi"),
                   (tr("Ishdan to'xtagach necha soniyada qizil bo'lsin"), self._num("idle_delay", 2, 300)),
                   (tr("Ko'rinmay qolsa necha soniyadan keyin \"chiqdi\" bo'lsin"), self._num("away_sec", 10, 900)),
                   self._chk("phone_idle", tr("Telefon ushlab o'tirsa \"ishlamayapti\" bo'lsin (namuna usulida ishlatilmaydi)")),
                   (tr("Telefonga ruxsat (soniya)"), self._num("phone_sec", 3, 600)),
                   self._chk("lunch_on", tr("Tushlik vaqti \"ishlamadi\"ga qo'shilmasin")),
                   (tr("Tushlik"), T.row(self._time("lunch_start"), T.label("-"), self._time("lunch_end"))),
                   (tr("Necha daqiqa ishlamasa ogohlantirsin (0 - kerak emas)"), self._num("alert_idle_min", 0, 240)),
                   (tr("Kechikishga ruxsat (daqiqa)"), self._num("late_min", 0, 120)))
        model, dev = QComboBox(), QComboBox()
        for k, t in (("auto", tr("Avtomatik")), ("s", tr("Tez")), ("m", tr("Aniq"))):
            model.addItem(t, k)
        for k, t in (("auto", tr("Avtomatik (videokarta bo'lsa o'sha)")), ("cpu", tr("Faqat protsessor"))):
            dev.addItem(t, k)
        for c, k in ((model, "model"), (dev, "device")):
            c.setCurrentIndex(c.findData(self.db.settings[k]))
            c.activated.connect(lambda i, c=c, k=k: (self.db.set(k, c.itemData(i)), self.e.reload_model()))
        self._card(tr("Tanib olish"),
                   (tr("Yuzni tanish qat'iyligi"), self._pct("face_thr", 34, 60)),
                   T.label(tr("Begonani xodim deb adashsa - oshiring. O'z xodimini tanimasa - kamaytiring yoki rasm qo'shing."), "muted", True),
                   (tr("Obyekt modeli"), model), (tr("Hisoblash"), dev))
        auto = self._chk("autostart", tr("Windows yoqilganda dastur o'zi ochilsin"), set_autostart)
        auto.setEnabled(sys.platform == "win32")
        self._card(tr("Boshqa"), auto, self._chk("snap_unknown", tr("Notanish odamlar kadri saqlansin")),
                   (tr("Kadrlar necha kun saqlansin"), self._num("keep_days", 1, 365)),
                   (tr("Ma'lumotlar papkasi"), T.button(tr("Papkani ochish"), lambda: QDesktopServices.openUrl(
                       QUrl.fromLocalFile(str(DATA))))),
                   T.label(str(DATA), "muted", True))
        self.l.addStretch(1)

    def showEvent(self, _):
        self.mode.setCurrentIndex(self.mode.findData(self.db.settings["show_mode"]))

    def _card(self, title, *rows):
        c = T.card(T.label(title, "h2"), spacing=11, margin=16)
        for r in rows:
            if isinstance(r, tuple):
                c.layout().addLayout(T.row(T.label(r[0]), None, r[1]))
            else:
                c.layout().addWidget(r)
        self.l.addWidget(c)

    def _chk(self, key, text, extra=None):
        c = QCheckBox(text)
        c.setChecked(bool(self.db.settings[key]))
        c.toggled.connect(lambda v: (self.db.set(key, v), extra(v) if extra else None))
        return c

    def _num(self, key, a, b):
        s = QSpinBox(minimum=a, maximum=b, value=int(self.db.settings[key]))
        s.setFixedWidth(90)
        s.valueChanged.connect(lambda v: self.db.set(key, v))
        return s

    def _time(self, key):
        t = QTimeEdit(QTime.fromString(self.db.settings[key], "HH:mm"), displayFormat="HH:mm")
        t.timeChanged.connect(lambda v: self.db.set(key, v.toString("HH:mm")))
        return t

    def _pct(self, key, a, b):
        s = QSlider(Qt.Horizontal, minimum=a, maximum=b, value=round(self.db.settings[key] * 100))
        s.setFixedWidth(190)
        n = T.label(f"{s.value()}%")
        n.setFixedWidth(40)
        s.valueChanged.connect(lambda v: (n.setText(f"{v}%"), self.db.set(key, v / 100)))
        w = QWidget()
        w.setLayout(T.row(s, n))
        return w
