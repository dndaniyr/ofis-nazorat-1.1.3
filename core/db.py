"""SQLite baza: xodimlar, rasmlar, kameralar, ish vaqtlari, voqealar, sozlamalar."""
import json
import sqlite3
import threading
import time

import numpy as np

from .paths import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY AUTOINCREMENT, first TEXT NOT NULL, last TEXT DEFAULT '', position TEXT DEFAULT '',
  dept TEXT DEFAULT '', phone TEXT DEFAULT '', code TEXT DEFAULT '', note TEXT DEFAULT '',
  work_start TEXT DEFAULT '09:00', work_end TEXT DEFAULT '18:00', days TEXT DEFAULT '1111100',
  active INTEGER DEFAULT 1, created REAL);
CREATE TABLE IF NOT EXISTS photos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, path TEXT, emb BLOB);
CREATE TABLE IF NOT EXISTS cameras(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, kind TEXT, url TEXT, enabled INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS desks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cam_id INTEGER, emp_id INTEGER, x REAL, y REAL, w REAL, h REAL,
  UNIQUE(cam_id, emp_id));
CREATE TABLE IF NOT EXISTS segments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER, day TEXT, state TEXT, start REAL, end REAL);
CREATE INDEX IF NOT EXISTS seg_i ON segments(day, emp_id);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, start REAL, end REAL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, day TEXT, kind TEXT, emp_id INTEGER, cam_id INTEGER,
  text TEXT, snap TEXT);
CREATE INDEX IF NOT EXISTS ev_i ON events(day);
CREATE TABLE IF NOT EXISTS examples(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, src TEXT, path TEXT, emb BLOB);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, val TEXT);
"""

DEFAULTS = {
    "show_mode": "all",            # staff | all | list
    "show_list": [1, 10, 11, 83, 38, 74, 62],
    "staff_always": True,          # ro'yxat rejimida xodimlar ham ko'rinsin
    "show_unknown": True,
    "show_cards": False,           # karta tasvir ustida ham chiqsin
    "show_desks": False,
    "obj_conf": 0.45,
    "face_thr": 0.42,
    "model": "auto",               # auto | s | m
    "device": "auto",              # auto | cpu
    "method": "auto",              # examples | desk | auto: ishlayotganini aniqlash usuli
    "work_delay": 3,
    "idle_delay": 10,
    "away_sec": 30,
    "phone_idle": True,
    "phone_sec": 15,
    "lunch_on": True,
    "lunch_start": "13:00",
    "lunch_end": "14:00",
    "alert_idle_min": 15,
    "late_min": 5,
    "snap_unknown": True,
    "theme": "dark",               # dark | light
    "lang": "uz",                  # uz | ru | en
    "sidebar": True,               # chap menyu ochiqmi
    "keep_days": 30,
    "autostart": False,
}


class DB:
    def __init__(self, path=None):
        self.lock = threading.RLock()
        self.con = sqlite3.connect(str(path or DATA / "baza.db"), check_same_thread=False, timeout=15)
        self.con.row_factory = sqlite3.Row
        with self.lock:
            self.con.execute("PRAGMA journal_mode=WAL")
            self.con.execute("PRAGMA synchronous=NORMAL")
            self.con.executescript(SCHEMA)
            if "rot" not in [r["name"] for r in self.con.execute("PRAGMA table_info(cameras)")]:
                self.con.execute("ALTER TABLE cameras ADD COLUMN rot INTEGER DEFAULT 0")
            self.con.commit()
        self.settings = dict(DEFAULTS)
        for r in self.q("SELECT key,val FROM settings"):
            if r["key"] in DEFAULTS:
                self.settings[r["key"]] = json.loads(r["val"])
        if not self.q("SELECT 1 FROM settings WHERE key='method'"):     # 1.0 da joy chizilgan bo'lsa, o'sha ishlatilardi
            self.set("method", "desk" if self.q("SELECT 1 FROM desks") else "auto")

    def q(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, a).fetchall()]

    def x(self, sql, *a):
        with self.lock:
            cur = self.con.execute(sql, a)
            self.con.commit()
            return cur.lastrowid

    def set(self, key, val):
        self.settings[key] = val
        self.x("INSERT INTO settings(key,val) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET val=excluded.val",
               key, json.dumps(val))

    # --- xodimlar
    EMP_FIELDS = ("first", "last", "position", "dept", "phone", "code", "note", "work_start", "work_end", "days",
                  "active")

    def employees(self, active_only=True):
        w = "WHERE active=1" if active_only else ""
        return self.q(f"SELECT * FROM employees {w} ORDER BY first COLLATE NOCASE, last COLLATE NOCASE")

    def employee(self, eid):
        r = self.q("SELECT * FROM employees WHERE id=?", eid)
        return r[0] if r else None

    def save_employee(self, d, eid=None):
        f = [k for k in self.EMP_FIELDS if k in d]
        v = [d[k] for k in f]
        if eid is None:
            return self.x(f"INSERT INTO employees({','.join(f)},created) VALUES({','.join('?' * len(f))},?)",
                          *v, time.time())
        self.x(f"UPDATE employees SET {','.join(k + '=?' for k in f)} WHERE id=?", *v, eid)
        return eid

    def delete_employee(self, eid):
        for t in ("photos", "desks", "segments"):
            self.x(f"DELETE FROM {t} WHERE emp_id=?", eid)
        self.x("UPDATE events SET emp_id=NULL WHERE emp_id=?", eid)
        self.x("DELETE FROM employees WHERE id=?", eid)

    def photos(self, eid):
        return self.q("SELECT id,path FROM photos WHERE emp_id=? ORDER BY id", eid)

    def add_photo(self, eid, path, emb):
        return self.x("INSERT INTO photos(emp_id,path,emb) VALUES(?,?,?)", eid, str(path),
                      emb.astype(np.float32).tobytes())

    def gallery(self):
        """(emp_id massivi, normallashgan izlar matritsasi)"""
        rows = self.q("SELECT p.emp_id,p.emb FROM photos p JOIN employees e ON e.id=p.emp_id WHERE e.active=1")
        if not rows:
            return np.zeros(0, int), np.zeros((0, 128), np.float32)
        return np.array([r["emp_id"] for r in rows]), np.stack([np.frombuffer(r["emb"], np.float32) for r in rows])

    def event(self, kind, text, emp_id=None, cam_id=None, snap=None, ts=None):
        ts = ts or time.time()
        return self.x("INSERT INTO events(ts,day,kind,emp_id,cam_id,text,snap) VALUES(?,?,?,?,?,?,?)", ts,
                      time.strftime("%Y-%m-%d", time.localtime(ts)), kind, emp_id, cam_id, text, snap)

    def name_unknown(self, snap, eid):
        """Notanish deb yozilgan voqea kimligi aniqlangach xodim nomiga o'tadi"""
        self.x("UPDATE events SET kind='known',emp_id=?,text=? WHERE snap=? AND kind IN('unknown','known')", eid,
               f"{full_name(self.employee(eid))} (avval notanish deb yozilgan)", snap)


def full_name(e):
    return f"{e['first']} {e['last']}".strip()


def peek(key):
    """Bitta sozlama, bazani ochmasdan (dastur ikkinchi marta ochilganda ham, xato bo'lsa ham ishlaydi)"""
    try:
        con = sqlite3.connect((DATA / "baza.db").as_uri() + "?mode=ro", uri=True, timeout=2)
        r = con.execute("SELECT val FROM settings WHERE key=?", (key,)).fetchone()
        con.close()
        return json.loads(r[0]) if r else DEFAULTS[key]
    except (sqlite3.Error, ValueError):
        return DEFAULTS[key]
