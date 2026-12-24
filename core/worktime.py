"""Ish vaqti hisobi. Faqat 'work' / 'idle' / 'lunch' bo'laklari yoziladi, 'ko'rinmadi' ular orasidagi bo'shliqdan chiqadi."""
import threading
import time
from datetime import date, datetime, timedelta

from .db import full_name

GAP = 30          # shuncha soniya hisob yurmasa (kompyuter uxlagan va h.k.) - dastur ishlamagan hisoblanadi
STATES = ("work", "idle", "lunch")


def day_of(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def day_start(day):
    return datetime.strptime(day, "%Y-%m-%d").timestamp()


def next_midnight(ts):
    d = date.fromtimestamp(ts) + timedelta(days=1)
    return datetime(d.year, d.month, d.day).timestamp()


def hm(s):
    """'HH:MM' -> kun boshidan daqiqa"""
    try:
        a, b = str(s).split(":")
        return int(a) * 60 + int(b)
    except ValueError:
        return 0


def minute_of(ts):
    t = time.localtime(ts)
    return t.tm_hour * 60 + t.tm_min


class Live:
    __slots__ = ("state", "seg_id", "seg_start", "since", "last_seen", "cand", "cand_t", "obs", "saved", "alerted",
                 "cam", "phone")

    def __init__(self):
        self.state = self.seg_id = self.cand = self.cam = None
        self.seg_start = self.since = self.last_seen = self.cand_t = self.saved = 0.0
        self.obs = {}
        self.alerted = self.phone = False


class TimeKeeper:
    def __init__(self, db, clock=time.time):
        self.db, self.clock = db, clock
        self.lock = threading.RLock()
        self.live = {}
        self.emps = {}
        self.closed = {}          # (emp, day) -> {state: soniya}
        self.on_event = None
        self.run_id = None
        self.last_tick = self.run_saved = 0.0
        self.reload()

    def reload(self):
        with self.lock:
            self.emps = {e["id"]: e for e in self.db.employees()}
            for k in [k for k in self.live if k not in self.emps]:
                self.live.pop(k)

    # --- kuzatuvdan keladi
    def observe(self, emp_id, at_computer, phone, cam_id, now):
        with self.lock:
            if emp_id in self.emps:
                self.live.setdefault(emp_id, Live()).obs[cam_id] = (now, at_computer, phone)

    def _emit(self, kind, text, emp_id, cam_id, ts):
        eid = self.db.event(kind, text, emp_id, cam_id, None, ts)
        if self.on_event:
            self.on_event(eid, kind, text, emp_id)

    def emit_unknown(self, cam_name, cam_id, snap, ts):
        text = f"Notanish odam: {cam_name}"
        eid = self.db.event("unknown", text, None, cam_id, snap, ts)
        if self.on_event:
            self.on_event(eid, "unknown", text, None)

    def _is_lunch(self, now):
        s = self.db.settings
        return s["lunch_on"] and hm(s["lunch_start"]) <= minute_of(now) < hm(s["lunch_end"])

    def _begin(self, eid, v, state, t):
        v.seg_id = self.db.x("INSERT INTO segments(emp_id,day,state,start,end) VALUES(?,?,?,?,?)", eid, day_of(t),
                             state, t, t)
        v.state, v.seg_start, v.cand, v.saved = state, t, None, t

    def _finish(self, eid, v, t):
        t = max(t, v.seg_start)
        d = self._totals(eid, day_of(v.seg_start))
        d[v.state] += t - v.seg_start
        if t - v.seg_start < 0.5:
            self.db.x("DELETE FROM segments WHERE id=?", v.seg_id)
        else:
            self.db.x("UPDATE segments SET end=? WHERE id=?", t, v.seg_id)
        v.seg_id = None

    def _totals(self, eid, day):
        k = (eid, day)
        if k not in self.closed:
            d = dict.fromkeys(STATES, 0.0)
            v = self.live.get(eid)
            for r in self.db.q("SELECT state,SUM(end-start) s FROM segments WHERE emp_id=? AND day=? AND id<>? "
                               "GROUP BY state", eid, day, (v.seg_id if v and v.seg_id else -1)):
                d[r["state"]] = r["s"]
            self.closed[k] = d
        return self.closed[k]

    def tick(self, now=None):
        now = now or self.clock()
        s = self.db.settings
        with self.lock:
            if self.run_id is None or now - self.last_tick > GAP or now < self.last_tick - 1:
                if self.run_id is not None:
                    self._close_all(min(self.last_tick, now))
                    self.db.x("UPDATE runs SET end=? WHERE id=?", self.last_tick, self.run_id)
                self.run_id = self.db.x("INSERT INTO runs(start,end) VALUES(?,?)", now, now)
                self.run_saved = now
            self.last_tick = now
            if now - self.run_saved > 5:
                self.db.x("UPDATE runs SET end=? WHERE id=?", now, self.run_id)
                self.run_saved = now
            lunch = self._is_lunch(now)
            for eid, v in list(self.live.items()):
                self._tick_one(eid, v, now, s, lunch)

    def _tick_one(self, eid, v, now, s, lunch):
        fresh = {c: o for c, o in v.obs.items() if now - o[0] < 3}
        v.obs = fresh
        e = self.emps[eid]
        if not fresh:
            if v.state and now - v.last_seen > s["away_sec"]:
                self._finish(eid, v, v.last_seen)
                self._emit("left", f"{full_name(e)} kameradan chiqdi", eid, v.cam, v.last_seen)
                v.state = v.cand = None
                v.since = v.last_seen
            return
        t = max(o[0] for o in fresh.values())
        v.cam = max(fresh, key=lambda c: (fresh[c][1], fresh[c][0]))
        working = any(o[1] and not o[2] for o in fresh.values())
        v.phone = any(o[2] for o in fresh.values())
        raw = "work" if working else "lunch" if lunch else "idle"
        v.last_seen = t
        if v.state and day_of(v.seg_start) != day_of(t):          # yarim tun
            m = next_midnight(v.seg_start)
            st, since = v.state, v.since
            self._finish(eid, v, m)
            self._begin(eid, v, st, m)
            v.since = since
        if v.state is None:
            first = not self.db.q("SELECT 1 FROM segments WHERE emp_id=? AND day=? LIMIT 1", eid, day_of(t))
            self._begin(eid, v, raw, t)
            v.since, v.alerted = t, False
            if first:
                late = minute_of(t) - hm(e["work_start"])
                workday = e["days"][time.localtime(t).tm_wday] == "1"
                if workday and late > s["late_min"]:
                    self._emit("late", f"{full_name(e)} keldi, {late} daqiqa kechikdi", eid, v.cam, t)
                else:
                    self._emit("arrive", f"{full_name(e)} keldi", eid, v.cam, t)
            else:
                self._emit("back", f"{full_name(e)} qaytib keldi", eid, v.cam, t)
        elif raw == v.state:
            v.cand = None
        else:
            if v.cand != raw:
                v.cand, v.cand_t = raw, t
            if now - v.cand_t >= (s["work_delay"] if raw == "work" else s["idle_delay"]):
                c = max(v.cand_t, v.seg_start)
                self._finish(eid, v, c)
                self._begin(eid, v, raw, c)
                v.since, v.alerted = c, False
        if now - v.saved > 5:
            self.db.x("UPDATE segments SET end=? WHERE id=?", t, v.seg_id)
            v.saved = now
        lim = s["alert_idle_min"] * 60
        if v.state == "idle" and lim and not v.alerted and now - v.since >= lim:
            v.alerted = True
            self._emit("idle", f"{full_name(e)} {s['alert_idle_min']} daqiqadan beri ishlamayapti", eid, v.cam, now)

    def _close_all(self, t):
        for eid, v in self.live.items():
            if v.state:
                self._finish(eid, v, min(t, v.last_seen))
                v.since = v.last_seen
                v.state = v.cand = None
            v.obs = {}

    def stop(self):
        with self.lock:
            if self.run_id is not None:
                self._close_all(self.last_tick)
                self.db.x("UPDATE runs SET end=? WHERE id=?", self.last_tick, self.run_id)
                self.run_id = None

    def arrived(self, eid, now=None):
        """Bugun birinchi ko'ringan vaqti yoki None"""
        return self.db.q("SELECT MIN(start) m FROM segments WHERE emp_id=? AND day=?", eid,
                         day_of(now or self.clock()))[0]["m"]

    def status(self, eid, now=None):
        """Jonli ko'rsatkich: holat, sekundomer, bugungi jami"""
        now = now or self.clock()
        with self.lock:
            v = self.live.get(eid)
            d = dict(self._totals(eid, day_of(now)))
            if not v or not v.state:
                return {"state": "away", "timer": (now - v.since) if v and v.since else None, "today": d,
                        "last_seen": v.last_seen if v else None, "phone": False, "cam": v.cam if v else None}
            if day_of(v.seg_start) == day_of(now):
                d[v.state] += max(0, now - v.seg_start)
            return {"state": v.state, "timer": max(0, now - v.since), "today": d, "last_seen": v.last_seen,
                    "phone": v.phone, "cam": v.cam}


def day_report(db, eid, day):
    """Bir kun: kelgan/ketgan vaqti, ishladi, ishlamadi, tushlik, ko'rinmadi. Kelmagan bo'lsa None"""
    segs = db.q("SELECT state,start,end FROM segments WHERE emp_id=? AND day=? ORDER BY start", eid, day)
    segs = [s for s in segs if s["end"] > s["start"]]
    if not segs:
        return None
    first, last = segs[0]["start"], max(s["end"] for s in segs)
    r = {"day": day, "first": first, "last": last, "work": 0.0, "idle": 0.0, "lunch": 0.0, "segs": segs}
    for s in segs:
        r[s["state"]] += s["end"] - s["start"]
    on = sum(max(0, min(last, x["end"]) - max(first, x["start"]))
             for x in db.q("SELECT start,end FROM runs WHERE end>? AND start<?", first, last))
    span = last - first
    r["nodata"] = max(0.0, span - on)
    if r["nodata"] < 5:
        r["nodata"] = 0.0
    r["away"] = max(0.0, span - r["work"] - r["idle"] - r["lunch"] - r["nodata"])
    b = r["work"] + r["idle"]
    r["eff"] = r["work"] / b * 100 if b else 0.0
    return r


def period_report(db, eid, d1, d2):
    days = [x["day"] for x in db.q("SELECT DISTINCT day FROM segments WHERE emp_id=? AND day>=? AND day<=? ORDER BY day",
                                   eid, d1, d2)]
    return [r for r in (day_report(db, eid, d) for d in days) if r]


def late_minutes(emp, rep):
    wd = datetime.strptime(rep["day"], "%Y-%m-%d").weekday()
    return max(0, minute_of(rep["first"]) - hm(emp["work_start"])) if emp["days"][wd] == "1" else 0
