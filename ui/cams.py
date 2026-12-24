import threading

import cv2
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from core import camera as C
from core.db import full_name
from core.i18n import say, tr

from . import theme as T
from .widgets import Ask, cell, table


class Worker(threading.Thread):
    """Uzoq ishni orqa fonda bajarib, natijani interfeysga qaytaradi"""

    alive = set()          # natija olinguncha obyekt o'chib ketmasin (PySide bog'langan metodni ushlab turmaydi)

    def __init__(self, owner, fn, done):
        super().__init__(daemon=True)
        Worker.alive.add(self)
        self.fn, self.done, self.res, self.ok = fn, done, None, False
        self.t = QTimer(owner, interval=100)
        self.t.timeout.connect(self._poll)
        self.t.start()
        self.start()

    def run(self):
        try:
            self.res = self.fn()
        except Exception as e:
            print("xato:", e)
        self.ok = True

    def _poll(self):
        if self.ok:
            self.t.stop()
            Worker.alive.discard(self)
            self.done(self.res)


class CameraForm(QDialog):
    def __init__(self, parent, db, busy_web=()):
        super().__init__(parent)
        self.db, self.busy_web = db, set(busy_web)
        self.setWindowTitle(tr("Kamera qo'shish"))
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)
        lay.addWidget(T.label(tr("Kamera qo'shish"), "h1"))
        self.kind = QComboBox()
        for k, t in (("web", tr("Web-kamera (kompyuterga ulangan)")), ("ip", tr("IP kamera yoki DVR (ofis, ko'cha kamerasi)")),
                     ("phone", tr("Telefon kamerasi")), ("url", tr("Tayyor havola (RTSP / HTTP)")), ("file", tr("Video fayl (sinab ko'rish uchun)"))):
            self.kind.addItem(t, k)
        lay.addWidget(self.kind)
        self.st = QStackedWidget()
        lay.addWidget(self.st)
        for w in (self._web(), self._ip(), self._phone(), self._url(), self._file()):
            self.st.addWidget(w)
        self.kind.currentIndexChanged.connect(self._switch)
        lay.addWidget(T.label(tr("Kamera nomi"), "muted"))
        self.name = QLineEdit(placeholderText=tr("Masalan: Ofis, 1-xona"))
        lay.addWidget(self.name)
        self.view = T.label(tr("Saqlashdan oldin \"Tekshirish\"ni bosing: kameradan bitta kadr chiqadi."), "muted", True)
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setFixedHeight(230)
        lay.addWidget(T.card(self.view, margin=6))
        self.test_b = T.button(tr("Tekshirish"), self._test)
        lay.addLayout(T.row(self.test_b, None, T.button(tr("Bekor qilish"), self.reject), T.button(tr("Saqlash"), self._save, "primary")))

    @staticmethod
    def _page(*rows):
        w = QWidget()
        g = QVBoxLayout(w)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        for r in rows:
            g.addWidget(r) if isinstance(r, QWidget) else g.addLayout(r)
        g.addStretch(1)
        return w

    def _web(self):
        self.web = QComboBox()
        for i in range(6):
            self.web.addItem(tr("Web-kamera {n} (ulangan)" if i in self.busy_web else "Web-kamera {n}", n=i + 1), i)
        self.web_b = T.button(tr("Ulanganlarini topish"), self._scan_web)
        return self._page(T.row(self.web, self.web_b),
                          T.label(tr("Bitta kamera bo'lsa, odatda \"Web-kamera 1\" to'g'ri keladi."), "muted", True))

    def _ip(self):
        self.brand = QComboBox()
        for b in C.BRANDS:
            self.brand.addItem(tr(b), b)
        self.ip, self.user = QLineEdit(placeholderText="192.168.1.64"), QLineEdit("admin")
        self.pwd = QLineEdit(echoMode=QLineEdit.Password)
        self.port, self.ch = QSpinBox(minimum=1, maximum=65535, value=554), QSpinBox(minimum=1, maximum=64, value=1)
        self.sub = QCheckBox(tr("Yengil oqim (kompyuter sekin bo'lsa)"))
        g = QGridLayout()
        g.setVerticalSpacing(5)
        for i, (t, w) in enumerate(((tr("Markasi"), self.brand), (tr("IP manzili"), self.ip), (tr("Login"), self.user),
                                    (tr("Parol"), self.pwd), (tr("Port"), self.port), (tr("Kanal (DVR'da kamera raqami)"), self.ch))):
            g.addWidget(T.label(t, "muted"), i // 2 * 2, i % 2)
            g.addWidget(w, i // 2 * 2 + 1, i % 2)
        self.net_b = T.button(tr("Tarmoqdan qidirish"), self._scan_net)
        self.found = QComboBox()
        self.found.hide()
        self.found.activated.connect(lambda i: self.ip.setText(self.found.itemData(i) or self.ip.text()))
        return self._page(g, T.row(self.sub, None, self.found, self.net_b),
                          T.label(tr("Shiftdagi simli (analog) kameralar DVR qutisi orqali ulanadi: DVR'ning IP manzilini va "
                                  "kamera raqamini yozing."), "muted", True))

    def _phone(self):
        self.ph = QLineEdit(placeholderText="192.168.1.35:8080")
        return self._page(T.label(tr("1. Telefonga \"IP Webcam\" (Android) ilovasini o'rnating va \"Start server\"ni bosing.\n"
                                  "2. Telefon va kompyuter bitta Wi-Fi'da bo'lsin.\n"
                                  "3. Ekranda chiqqan manzilni shu yerga yozing.\n"
                                  "iPhone uchun RTSP beradigan kamera ilovasini oling va \"Tayyor havola\"ni tanlang."), "muted", True), self.ph)

    def _url(self):
        self.url = QLineEdit(placeholderText="rtsp://login:parol@192.168.1.64:554/...")
        return self._page(self.url)

    def _file(self):
        self.path = QLineEdit(placeholderText=tr("Video fayl"))

        def pick():
            p, _ = QFileDialog.getOpenFileName(self, tr("Video"), "", tr("Video ({ext})", ext="*.mp4 *.avi *.mkv *.mov *.webm"))
            if p:
                self.path.setText(p)
        return self._page(T.row(self.path, T.button(tr("Tanlash"), pick)))

    def _switch(self, i):
        self.st.setCurrentIndex(i)

    def _scan_web(self):
        self.web_b.setEnabled(False)
        self.web_b.setText(tr("Qidirilmoqda..."))

        def done(r):
            self.web_b.setEnabled(True)
            self.web_b.setText(tr("Ulanganlarini topish"))
            free = [x for x in r or [] if x[0] not in self.busy_web]
            if free:
                self.web.clear()
                for i, w, h in free:
                    self.web.addItem(tr("Web-kamera {n}", n=i + 1) + f" ({w}x{h})", i)
            else:
                self.view.setText(tr("Yangi web-kamera topilmadi. Kabelni va Windows'dagi kamera ruxsatini tekshiring."))
        Worker(self, C.scan_webcams, done)

    def _scan_net(self):
        self.net_b.setEnabled(False)
        self.net_b.setText(tr("Qidirilmoqda..."))

        def done(r):
            self.net_b.setEnabled(True)
            self.net_b.setText(tr("Tarmoqdan qidirish"))
            self.found.clear()
            if r:
                self.found.addItem(tr("{n} ta topildi, tanlang", n=len(r)), None)
                for ip, n in sorted(r.items()):
                    self.found.addItem(f"{ip} - {say(n)}", ip)
                self.found.show()
            else:
                self.view.setText(tr("Bu tarmoqda kamera topilmadi. Kompyuter va kamera bitta tarmoqda ekanini tekshiring."))
        Worker(self, C.scan_network, done)

    def source(self):
        k = self.kind.currentData()
        if k == "web":
            return k, str(self.web.currentData())
        if k == "ip":
            ip = self.ip.text().strip()
            return k, C.rtsp_url(self.brand.currentData(), ip, self.port.value(), self.user.text().strip(), self.pwd.text(),
                                 self.ch.value(), self.sub.isChecked()) if ip else ""
        if k == "phone":
            return "phone", C.phone_url(self.ph.text()) if self.ph.text().strip() else ""
        return k, (self.url if k == "url" else self.path).text().strip().strip('"')

    def _test(self):
        k, u = self.source()
        if not u:
            self.view.setText(tr("Avval kamera manzilini kiriting."))
            return
        self.test_b.setEnabled(False)
        self.view.setText(tr("Ulanmoqda, 10 soniyagacha kuting..."))

        def done(img):
            self.test_b.setEnabled(True)
            if img is None:
                self.view.setText({"web": tr("Kamera ochilmadi. Uni boshqa dastur (Zoom, Telegram) band qilgan bo'lishi mumkin."),
                                   "ip": tr("Ulanib bo'lmadi. IP manzil, login, parol va markani tekshiring."),
                                   "phone": tr("Ulanib bo'lmadi. Ilovada server yoqilganini va Wi-Fi bir xilligini tekshiring.")}
                                  .get(k, tr("Ochilmadi. Manzilni tekshiring.")))
            else:
                s = min(self.view.width() / img.shape[1], self.view.height() / img.shape[0])
                self.view.setPixmap(T.to_pixmap(cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)))
        Worker(self, lambda: C.grab_one(k, u), done)

    def _save(self):
        k, u = self.source()
        if not u:
            self.view.setText(tr("Avval kamera manzilini kiriting."))
            return
        n = self.db.q("SELECT COUNT(*) n FROM cameras")[0]["n"]
        self.db.x("INSERT INTO cameras(name,kind,url) VALUES(?,?,?)", self.name.text().strip() or tr("Kamera {n}", n=n + 1), k, u)
        self.accept()


class DeskCanvas(QWidget):
    drawn = Signal(object)

    def __init__(self, dlg):
        super().__init__()
        self.d, self.a, self.b = dlg, None, None
        self.setMinimumSize(640, 380)
        self.setCursor(Qt.CrossCursor)

    def _area(self):
        f = self.d.frame
        if f is None:
            return QRectF(self.rect())
        k = min(self.width() / f.shape[1], self.height() / f.shape[0])
        w, h = f.shape[1] * k, f.shape[0] * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def paintEvent(self, _):
        p = QPainter(self)
        a = self._area()
        p.fillRect(self.rect(), QColor("#050807"))
        if self.d.pix is None:
            p.setPen(QColor(T.VID.MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, tr("Kameradan tasvir kelishi kutilmoqda..."))
            return
        p.drawPixmap(a, self.d.pix, QRectF(self.d.pix.rect()))
        for eid, z in self.d.zones.items():
            sel = eid == self.d.current()
            r = QRectF(a.left() + z[0] * a.width(), a.top() + z[1] * a.height(), z[2] * a.width(), z[3] * a.height())
            p.fillRect(r, QColor(43, 255, 136, 50 if sel else 20))
            p.setPen(QPen(QColor(T.VID.GREEN if sel else "#C5D3CB"), 2))
            p.drawRect(r)
            p.setFont(T.mono(12, True))
            p.drawText(r.adjusted(6, 4, 0, 0), Qt.AlignLeft | Qt.AlignTop, self.d.names.get(eid, ""))
        if self.a and self.b:
            p.setPen(QPen(QColor(T.VID.GREEN), 2, Qt.DashLine))
            p.drawRect(QRectF(self.a, self.b).normalized())

    def mousePressEvent(self, e):
        if self.d.current() and self.d.pix:
            self.a = self.b = e.position()

    def mouseMoveEvent(self, e):
        if self.a:
            self.b = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        if not self.a:
            return
        a = self._area()
        r = QRectF(self.a, QPointF(e.position())).normalized() & a
        self.a = self.b = None
        if r.width() > 15 and r.height() > 15:
            self.drawn.emit(((r.left() - a.left()) / a.width(), (r.top() - a.top()) / a.height(), r.width() / a.width(),
                             r.height() / a.height()))
        self.update()


class DeskDialog(QDialog):
    """Har bir xodimning ish joyi: shu to'rtburchak ichida bo'lsa - ishlayapti"""

    def __init__(self, parent, engine, cam_id):
        super().__init__(parent)
        self.e, self.db, self.cam_id = engine, engine.db, cam_id
        self.frame = self.pix = None
        self.setWindowTitle(tr("Ish joylari"))
        self.resize(1080, 660)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.addWidget(T.label(tr("Ish joylarini belgilash"), "h1"))
        lay.addWidget(T.label(tr("Chapdan xodimni tanlang va rasmda uning o'tiradigan joyini sichqoncha bilan to'rtburchak qilib "
                              "chizing. Xodim shu joyda bo'lsa \"ishlayapti\" hisoblanadi. Joyi "
                              "chizilmagan xodim uchun avtomatik usul ishlaydi."), "muted", True))
        self.lst = QListWidget()
        self.lst.setFixedWidth(220)
        self.names = {e["id"]: full_name(e) for e in self.db.employees()}
        self.zones = {d["emp_id"]: (d["x"], d["y"], d["w"], d["h"])
                      for d in self.db.q("SELECT * FROM desks WHERE cam_id=?", cam_id)}
        for i, n in self.names.items():
            it = QListWidgetItem(n)
            it.setData(Qt.UserRole, i)
            self.lst.addItem(it)
        self.cv = DeskCanvas(self)
        self.cv.drawn.connect(self._drawn)
        self.lst.currentRowChanged.connect(lambda _: self.cv.update())
        self.lst.setCurrentRow(0)
        lay.addLayout(T.row(self.lst, self.cv), 1)
        lay.addLayout(T.row(T.button(tr("Tanlangan xodim joyini olib tashlash"), self._drop, "danger"), None,
                            T.button(tr("Bekor qilish"), self.reject), T.button(tr("Saqlash"), self._save, "primary")))
        self.t = QTimer(self, interval=400)
        self.t.timeout.connect(self._grab)
        self.t.start()
        self._grab()

    def current(self):
        i = self.lst.currentItem()
        return i.data(Qt.UserRole) if i else None

    def _grab(self):
        c = self.e.cams.get(self.cam_id)
        if c and c.frame is not None:
            self.frame = c.frame
            self.pix = T.to_pixmap(self.frame)
            self.cv.update()

    def _drawn(self, z):
        self.zones[self.current()] = z

    def _drop(self):
        self.zones.pop(self.current(), None)
        self.cv.update()

    def _save(self):
        self.db.x("DELETE FROM desks WHERE cam_id=?", self.cam_id)
        for i, z in self.zones.items():
            self.db.x("INSERT INTO desks(cam_id,emp_id,x,y,w,h) VALUES(?,?,?,?,?,?)", self.cam_id, i, *z)
        self.accept()


class CamerasPage(QWidget):
    changed = Signal()

    def __init__(self, engine):
        super().__init__()
        self.setObjectName("page")
        self.e, self.db = engine, engine.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)
        lay.addLayout(T.row(T.label(tr("Kameralar"), "h1"), None, T.button(tr("Kamera qo'shish"), self.add, "primary")))
        self.tab = table([tr("Nomi"), tr("Turi"), tr("Manzil"), tr("Holat"), ""], 2)
        self.tab.verticalHeader().setDefaultSectionSize(56)
        self.tab.setSelectionMode(self.tab.SelectionMode.NoSelection)
        self.tab.horizontalHeader().setSectionResizeMode(4, self.tab.horizontalHeader().ResizeMode.Fixed)
        self.tab.setColumnWidth(4, 460)
        lay.addWidget(self.tab, 1)
        self.t = QTimer(self, interval=1000)
        self.t.timeout.connect(self._status)

    def showEvent(self, _):
        self.refresh()
        self.t.start()

    def hideEvent(self, _):
        self.t.stop()

    def refresh(self):
        self.rows = self.db.q("SELECT * FROM cameras ORDER BY id")
        self.tab.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            u = tr("Web-kamera {n}", n=int(r["url"]) + 1) if r["kind"] == "web" else C.mask(r["url"])
            for c, x in enumerate((cell(r["name"]), cell(tr(C.KINDS.get(r["kind"], ""))), cell(u, T.MUTED), cell(""))):
                self.tab.setItem(i, c, x)
            w = QWidget()
            w.setLayout(T.row(T.button(tr("Ish joylari"), lambda r=r: self._desks(r)),
                              T.button(tr("Burish"), lambda r=r: self._rotate(r), tip=tr("Tasvir yonboshlab chiqsa, 90 gradusga buradi")),
                              T.button(tr("O'chirib turish") if r["enabled"] else tr("Yoqish"), lambda r=r: self._toggle(r)),
                              T.button(tr("Olib tashlash"), lambda r=r: self._remove(r), "danger")))
            w.layout().setContentsMargins(6, 4, 6, 4)
            self.tab.setCellWidget(i, 4, w)
        self._status()

    def _status(self):
        for i, r in enumerate(self.rows):
            c = self.e.cams.get(r["id"])
            t, col = (tr("O'chirilgan"), T.MUTED) if not r["enabled"] or not c else \
                {"ok": (tr("Ishlayapti, {n} kadr/s", n=round(c.fps)), T.GREEN), "lost": (tr("Aloqa yo'q"), T.RED)}.get(c.status,
                                                                                         (tr("Ulanmoqda"), T.AMBER))
            self.tab.item(i, 3).setText(t)
            self.tab.item(i, 3).setForeground(QColor(col))

    def add(self):
        web = [int(r["url"]) for r in self.db.q("SELECT url FROM cameras WHERE kind='web' AND enabled=1")]
        if CameraForm(self.window(), self.db, web).exec():
            self.changed.emit()
            self.refresh()

    def _desks(self, r):
        if not self.db.employees():
            Ask.info(self, tr("Avval xodim qo'shing"), tr("Ish joyini belgilash uchun bazada kamida bitta xodim bo'lishi kerak."))
            return
        d = DeskDialog(self.window(), self.e, r["id"])
        ok = d.exec()
        d.t.stop()
        if ok:
            self.e.reload_desks()
            if self.e.desks and self.db.settings["method"] != "desk" and Ask.confirm(
                    self, tr("Ish joyi usuliga o'tilsinmi?"), tr("Hozir boshqa usul tanlangan, chizilgan joylar hisobga olinmaydi. "
                    "O'tsangiz, xodim joyida bo'lsa ishlayapti, chiqib ketsa ishlamayapti bo'ladi."), tr("O'tish"), False):
                self.db.set("method", "desk")

    def _rotate(self, r):
        cur = self.db.q("SELECT rot FROM cameras WHERE id=?", r["id"])[0]["rot"] or 0
        if self.db.q("SELECT 1 FROM desks WHERE cam_id=?", r["id"]) and not Ask.confirm(
                self, tr("Tasvir burilsinmi?"), tr("Bu kamerada chizilgan ish joylari o'chadi, ularni qayta chizish kerak bo'ladi."),
                tr("Burish")):
            return
        self.db.x("DELETE FROM desks WHERE cam_id=?", r["id"])
        self.db.x("UPDATE cameras SET rot=? WHERE id=?", (cur + 90) % 360, r["id"])
        self.e.reload_desks()
        self.changed.emit()

    def _toggle(self, r):
        self.db.x("UPDATE cameras SET enabled=? WHERE id=?", 0 if r["enabled"] else 1, r["id"])
        self.changed.emit()
        self.refresh()

    def _remove(self, r):
        if Ask.confirm(self, tr("Kamera olib tashlansinmi?"), tr(
                "\"{name}\" va unda belgilangan ish joylari o'chadi. Xodimlarning ish vaqti tarixi saqlanib qoladi.",
                name=r["name"]), tr("Olib tashlash")):
            self.db.x("DELETE FROM desks WHERE cam_id=?", r["id"])
            self.db.x("DELETE FROM cameras WHERE id=?", r["id"])
            self.e.reload_desks()
            self.changed.emit()
            self.refresh()
