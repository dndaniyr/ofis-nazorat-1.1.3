"""Jonli video ustidagi HUD: ramkalar, yorliqlar, xodim kartasi."""
import time

import cv2
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from core.classes import PERSON
from core.engine import visible
from core.i18n import obj, say, tr

from . import theme as T

PALETTE = ["#4DB8FF", "#FFC145", "#C792FF", "#FF8A5C", "#3FE0D0", "#FF7AC3", "#A8E05F", "#8FA8FF"]


def text_on(c):
    c = QColor(c)
    return QColor("#06100B") if c.red() * .3 + c.green() * .59 + c.blue() * .11 > 120 else QColor("white")


class VideoView(QWidget):
    clicked = Signal(int)
    opened = Signal(int)
    staff = Signal(int)

    def __init__(self, engine, thumbs, cam_id):
        super().__init__()
        self.e, self.thumbs, self.cam_id = engine, thumbs, cam_id
        self.setMinimumSize(280, 170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.disp = {}          # tid -> silliqlangan ramka
        self.side = {}          # tid -> kartaning ramkaga nisbatan o'rni (sakramasligi uchun)
        self.cards = {}         # tid -> silliqlangan karta o'rni
        self.hits = []
        self._img = None
        self._buf = None

    def mouseDoubleClickEvent(self, ev):
        self.opened.emit(self.cam_id)

    def mousePressEvent(self, ev):
        for r, emp in self.hits:
            if r.contains(ev.position()):
                self.staff.emit(emp)
                return

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.fillRect(self.rect(), QColor("#050807"))
        cam, st = self.e.cams.get(self.cam_id), self.e.state.get(self.cam_id)
        self.hits = []
        if cam is None:
            return
        f = cam.frame
        if f is None or cam.status != "ok" and time.time() - cam.ts > 5:
            self._message(p, cam)
            return
        H, W = f.shape[:2]
        dpr = self.devicePixelRatioF()
        k = min(self.width() / W, self.height() / H)
        w, h = max(1, int(W * k * dpr)), max(1, int(H * k * dpr))
        self._buf = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA if w < W * .6 else cv2.INTER_LINEAR)
        self._img = QImage(self._buf.data, w, h, w * 3, QImage.Format_BGR888)
        area = QRectF((self.width() - w / dpr) / 2, (self.height() - h / dpr) / 2, w / dpr, h / dpr)
        p.drawImage(area, self._img)
        p.setClipRect(area)
        if st:
            self._draw(p, area, list(st.items))
        self._frame(p, area, cam, st)
        note = say(cam.note)
        if note:
            p.setFont(T.mono(12, True))
            q = p.boundingRect(area, Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap, note)
            q.translate(0, -area.height() * .12)
            p.fillRect(q.adjusted(-12, -8, 12, 8), QColor(8, 14, 11, 230))
            p.setPen(QColor(T.VID.AMBER))
            p.drawText(q, Qt.AlignCenter | Qt.TextWordWrap, note)

    def _message(self, p, cam):
        lost = cam.status == "lost"
        p.setPen(QColor(T.VID.RED if lost else T.VID.MUTED))
        p.setFont(T.mono(13, True))
        p.drawText(self.rect(), Qt.AlignCenter,
                   f"{cam.name_}\n\n" + (tr("Ulanib bo'lmadi, qayta urinilmoqda...") if lost else tr("Ulanmoqda...")))

    def _frame(self, p, a, cam, st):
        """Kamera nomi, vaqt, burchaklar"""
        s = max(.75, min(1.25, a.width() / 900))
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.5))
        m, L = 10 * s, 46 * s
        for x, y, dx, dy in ((a.left() + m, a.top() + m, 1, 1), (a.right() - m, a.top() + m, -1, 1),
                             (a.left() + m, a.bottom() - m, 1, -1), (a.right() - m, a.bottom() - m, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * L, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy * L * .6))
        p.setFont(T.mono(11 * s, True))
        fm = QFontMetricsF(p.font())
        for txt, right, bottom in ((cam.name_.upper(), 0, 0), (time.strftime("%d.%m.%Y  %H:%M:%S"), 1, 0),
                                   (f"{W_H(cam)}  {tr('{n} kadr/s', n=round(cam.fps))}"
                                    + (f"  {tr('tahlil {n}/s', n=round(st.fps))}" if st else ""),
                                    0, 1)):
            w = fm.horizontalAdvance(txt)
            x = a.right() - m - 8 * s - w if right else a.left() + m + 8 * s
            y = a.bottom() - m - 8 * s if bottom else a.top() + m + 16 * s
            p.setPen(QColor(0, 0, 0, 200))
            p.drawText(QPointF(x + 1, y + 1), txt)
            p.setPen(QColor(255, 255, 255, 220))
            p.drawText(QPointF(x, y), txt)

    def _draw(self, p, a, items):
        s = self.e.db.settings
        items = [i for i in items if visible(i, s)]
        sc = max(.8, min(1.3, a.width() / 900))
        ids = {i.tid for i in items}
        for d in (self.disp, self.side, self.cards):
            for k in [k for k in d if k not in ids]:
                del d[k]
        rects = {}
        for i in items:
            o = self.disp.get(i.tid)
            b = i.box if o is None else tuple(o[n] + (i.box[n] - o[n]) * .4 for n in range(4))
            self.disp[i.tid] = b
            rects[i.tid] = QRectF(a.left() + b[0] * a.width(), a.top() + b[1] * a.height(),
                                  (b[2] - b[0]) * a.width(), (b[3] - b[1]) * a.height())
        if s["show_desks"]:
            for d in self.e.desks:
                if d["cam_id"] == self.cam_id and d["emp_id"] in self.e.time.emps:
                    r = QRectF(a.left() + d["x"] * a.width(), a.top() + d["y"] * a.height(), d["w"] * a.width(),
                               d["h"] * a.height())
                    p.setPen(QPen(QColor(255, 255, 255, 120), 1, Qt.DashLine))
                    p.drawRect(r)
                    p.setFont(T.mono(10 * sc))
                    p.drawText(r.adjusted(5, 3, 0, 0), Qt.AlignLeft | Qt.AlignTop,
                               tr("joy: {name}", name=self.e.time.emps[d["emp_id"]]["first"]))
        order = {"object": 0, "checking": 1, "unknown": 2, "staff": 3}
        staff = []
        for i in sorted(items, key=lambda i: order[i.kind]):
            r = rects[i.tid]
            if i.kind == "staff":
                staff.append((i, r))
                continue
            c = QColor(T.VID.AMBER if i.kind == "unknown" else "#DDE5E0" if i.kind == "checking" else
                       PALETTE[i.cls % len(PALETTE)])
            p.setPen(QPen(c, 1.2 if i.cls == PERSON else 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
            self._tag(p, a, r, obj(i.label), c, 10 * sc)
        blocked = [r.adjusted(-6, -22 * sc, 6, 6) for _, r in staff]
        big = s["show_cards"] and a.width() > 620
        for i, r in staff:
            st = self.e.time.status(i.emp)
            state = st["state"] if st["state"] != "away" else "idle"
            c = QColor(T.VSTATE[state])
            self._staff_box(p, r, c, sc)
            if big:
                title = tr("Telefonda") if st["phone"] and state == "idle" else T.STATE[state][0]
                self._card(p, a, i, r, st, c, title, T.dur(st["timer"]), sc, blocked)
            self._tag(p, a, r, i.label, c, 10.5 * sc, True)
            self.hits.append((r, i.emp))

    @staticmethod
    def _tag(p, a, r, txt, c, px, bold=False):
        p.setFont(T.mono(px, bold))
        fm = QFontMetricsF(p.font())
        w, h = fm.horizontalAdvance(txt) + 8, fm.height() + 1
        x = max(a.left(), min(r.left() - .8, a.right() - w))
        y = r.top() - h if r.top() - h > a.top() else r.top()
        q = QRectF(x, y, w, h)
        p.fillRect(q, c)
        p.setPen(text_on(c))
        p.drawText(q, Qt.AlignCenter, txt)

    @staticmethod
    def _staff_box(p, r, c, sc):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, 1.2))
        p.drawRect(r)
        L = min(16 * sc, min(r.width(), r.height()) * .15)
        p.setPen(QPen(c, 2.4))
        for x, y, dx, dy in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1), (r.left(), r.bottom(), 1, -1),
                             (r.right(), r.bottom(), -1, -1)):
            p.drawPolyline(QPolygonF([QPointF(x + dx * L, y), QPointF(x, y), QPointF(x, y + dy * L)]))

    def _card(self, p, a, i, r, st, c, title, timer, sc, blocked):
        e = self.e.time.emps.get(i.emp)
        if not e:
            return False
        w, h = 246 * sc, 118 * sc
        inner = a.adjusted(12, 34 * sc, -12, -30 * sc)
        gap, best = 30 * sc, None
        xs = {r.right() + gap, r.left() - gap - w, r.center().x() - w / 2, r.right() + gap * 3, r.left() - gap * 3 - w}
        ys = {r.top(), r.bottom() - h, r.top() - gap - h, r.bottom() + gap, r.center().y() - h / 2}
        prev = self.side.get(i.tid)          # (dx, dy): karta o'rni ramkaga nisbatan
        spots = [(x, y) for x in xs for y in ys]
        if prev:
            spots.append((r.left() + prev[0], r.top() + prev[1]))
        for n, (x, y) in enumerate(spots):
            q = QRectF(max(inner.left(), min(x, inner.right() - w)), max(inner.top(), min(y, inner.bottom() - h)), w, h)
            over = sum((q & b).width() * (q & b).height() for b in blocked if q.intersects(b)) / (w * h)
            dist = abs(q.center().x() - r.center().x()) + abs(q.center().y() - r.center().y())
            cost = over * 6 + dist / a.width() - (.25 if prev and n == len(spots) - 1 else 0)
            if best is None or cost < best[0]:
                best = (cost, over, q)
        if best[1] > .12:
            self.side.pop(i.tid, None)
            self.cards.pop(i.tid, None)
            return False
        q = best[2]
        self.side[i.tid] = (q.x() - r.left(), q.y() - r.top())
        blocked.append(q.adjusted(-6, -6, 6, 6))
        o = self.cards.get(i.tid)
        if o is not None:
            q = QRectF(o.x() + (q.x() - o.x()) * .25, o.y() + (q.y() - o.y()) * .25, w, h)
        self.cards[i.tid] = q
        # ulovchi chiziq
        right = q.center().x() > r.center().x()
        p.setPen(QPen(c, 1.5))
        if q.left() > r.right() or q.right() < r.left():
            p.drawLine(QPointF(r.right() if right else r.left(), max(r.top(), min(r.bottom(), q.top() + 12 * sc))),
                       QPointF(q.left() if right else q.right(), q.top() + 12 * sc))
        else:
            below = q.top() > r.center().y()
            p.drawLine(QPointF(r.center().x(), r.bottom() if below else r.top()),
                       QPointF(max(q.left(), min(q.right(), r.center().x())), q.top() if below else q.bottom()))
        p.fillRect(q, QColor(8, 14, 11, 240))
        p.setBrush(Qt.NoBrush)
        p.drawRect(q)
        head = QRectF(q.left(), q.top(), w, 23 * sc)
        p.fillRect(head, c)
        p.setPen(text_on(c))
        p.setFont(T.mono(12 * sc, True))
        p.drawText(head.adjusted(8 * sc, 0, -8 * sc, 0), Qt.AlignVCenter | Qt.AlignLeft, title.upper())
        p.drawText(head.adjusted(8 * sc, 0, -8 * sc, 0), Qt.AlignVCenter | Qt.AlignRight, timer)
        ph = 78 * sc
        pr = QRectF(q.left() + 8 * sc, q.top() + 32 * sc, ph, ph)
        pm = self.thumbs.get(i.emp)
        if not pm.isNull():
            m = min(pm.width(), pm.height())
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(pr, pm, QRectF((pm.width() - m) / 2, (pm.height() - m) / 2, m, m))
        p.setPen(QPen(c, 1))
        p.drawRect(pr)
        x, y = pr.right() + 9 * sc, pr.top() + 9 * sc
        tw = q.right() - x - 6 * sc
        lines = [(i.label, "#FFFFFF", True), (e["position"] or e["dept"] or tr("Xodim"), "#A9BBB1", False),
                 (f"ID {e['code'] or str(e['id']).zfill(4)}", "#A9BBB1", False),
                 (f"{tr('Ish'):<7}{T.dur(st['today']['work'])}", T.VID.GREEN, False),
                 (f"{tr('Ishsiz'):<7}{T.dur(st['today']['idle'])}", T.VID.SOFT, False)]
        for txt, col, b in lines:
            p.setFont(T.mono((12 if b else 10.5) * sc, b))
            p.setPen(QColor(col))
            p.drawText(QPointF(x, y), QFontMetricsF(p.font()).elidedText(txt, Qt.ElideRight, tw))
            y += 16.5 * sc
        self.hits.append((q, i.emp))
        return True


def W_H(cam):
    return f"{cam.frame.shape[1]}x{cam.frame.shape[0]}" if cam.frame is not None else ""
