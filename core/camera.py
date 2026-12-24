"""Istalgan kamera: web, IP/DVR (RTSP), telefon (HTTP), video fayl."""
import os
import re
import socket
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
os.environ.setdefault("OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS", "0")     # busiz MSMF kamerani juda sekin ochadi
import cv2  # noqa: E402

KINDS = {"web": "Web-kamera", "ip": "IP kamera / DVR", "phone": "Telefon", "url": "Havola", "file": "Video fayl"}

# marka -> (asosiy oqim, yengil oqim); {c} kanal
BRANDS = {
    "Hikvision / HiWatch": ("/Streaming/Channels/{c}01", "/Streaming/Channels/{c}02"),
    "Dahua / Imou / Amcrest": ("/cam/realmonitor?channel={c}&subtype=0", "/cam/realmonitor?channel={c}&subtype=1"),
    "EZVIZ": ("/h264/ch{c}/main/av_stream", "/h264/ch{c}/sub/av_stream"),
    "TP-Link Tapo / VIGI": ("/stream1", "/stream2"),
    "Reolink": ("/h264Preview_{c:02d}_main", "/h264Preview_{c:02d}_sub"),
    "Uniview (UNV)": ("/unicast/c{c}/s0/live", "/unicast/c{c}/s1/live"),
    "Xiongmai (XM) / NoName DVR": ("/user={u}&password={p}&channel={c}&stream=0.sdp",
                                   "/user={u}&password={p}&channel={c}&stream=1.sdp"),
    "Boshqa (ONVIF)": ("/onvif1", "/onvif2"),
}


def rtsp_url(brand, ip, port, user, pwd, channel=1, sub=False):
    path = BRANDS[brand][1 if sub else 0].format(c=int(channel), u=quote(user, safe=""), p=quote(pwd, safe=""))
    auth = f"{quote(user, safe='')}:{quote(pwd, safe='')}@" if user else ""
    return f"rtsp://{auth}{ip}:{port}{path}"


def phone_url(addr):
    """Telefondagi 'IP Webcam' ko'rsatgan manzil -> video oqimi"""
    a = addr.strip().rstrip("/")
    if not re.match(r"^\w+://", a):
        a = "http://" + a
    if a.startswith("http") and re.match(r"^https?://[^/]+$", a):
        if not re.search(r":\d+$", a):
            a += ":8080"
        a += "/video"
    return a


def mask(url):
    return re.sub(r"(password=)[^&]*", r"\1***", re.sub(r"(//[^:/@]+:)[^@]*@", r"\1***@", str(url)))


_ROT = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def rotate(img, deg):
    return cv2.rotate(img, _ROT[deg]) if deg in _ROT else img


# Web-kamerani ochish usullari: (nomi, tizim, format, kenglik, balandlik). Hamma kamera ham birinchisida yaxshi ishlamaydi.
WEB_MODES = [("DirectShow MJPG 1280x720", cv2.CAP_DSHOW, "MJPG", 1280, 720),
             ("Media Foundation 1280x720", cv2.CAP_MSMF, None, 1280, 720),
             ("DirectShow MJPG 640x480", cv2.CAP_DSHOW, "MJPG", 640, 480),
             ("Media Foundation 640x480", cv2.CAP_MSMF, None, 640, 480),
             ("DirectShow oddiy", cv2.CAP_DSHOW, None, 0, 0)]
if sys.platform != "win32":
    WEB_MODES = [("oddiy", cv2.CAP_ANY, "MJPG", 1280, 720)]
DARK, SLOW = 8, 6                      # o'rtacha yorug'lik; kadr/s
_web_best = {}                         # kamera raqami -> eng yaxshi usul


def open_web(i, mode):
    _, api, cc, w, h = WEB_MODES[mode]
    c = cv2.VideoCapture(i, api)
    if c.isOpened():
        if cc:
            c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*cc))
        if w:
            c.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            c.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    return c


def measure(c, sec=2.0):
    """-> (kadr/s, eng yorug' kadrning o'rtacha yorug'ligi). Birinchi soniya hisobga olinmaydi: kamera endi uyg'onadi"""
    t0, n, light, start = time.time(), 0, 0.0, None
    while time.time() - t0 < sec + 1:
        ok, f = c.read()
        now = time.time()
        if not ok or f is None:
            time.sleep(.03)
            continue
        if now - t0 >= 1:
            if start is None:
                start = now
            else:
                n += 1
            light = max(light, float(f[::8, ::8].mean()))
        if n >= 15 and light > DARK:
            break
    return (n / max(.001, time.time() - start) if start else 0.0), light


def pick_web(i, halt=None):
    """Usullarni sinab, ravon va yorug' tasvir beradiganini ochadi. Hammasi yomon bo'lsa eng yaxshisini"""
    res = []
    for m in range(len(WEB_MODES)):
        if halt is not None and halt.is_set():
            break
        c = open_web(i, m)
        if not c.isOpened():
            print(f"web-kamera {i}: {WEB_MODES[m][0]}: ochilmadi")
            c.release()
            continue
        fps, light = measure(c)
        print(f"web-kamera {i}: {WEB_MODES[m][0]}: {fps:.0f} kadr/s, yorug'lik {light:.0f}")
        if fps >= 12 and light > DARK:
            _web_best[i] = m
            return c
        c.release()
        res.append((light > DARK, fps, m))
    if not res:
        return open_web(i, 0)
    _web_best[i] = max(res)[2]
    print(f"web-kamera {i}: tanlandi: {WEB_MODES[_web_best[i]][0]}")
    return open_web(i, _web_best[i])


def open_capture(kind, url):
    if kind == "web":
        for m in dict.fromkeys((_web_best.get(int(url), 0), *range(len(WEB_MODES)))):
            c = open_web(int(url), m)
            if c.isOpened():
                break
            c.release()
        return c
    return cv2.VideoCapture(url, cv2.CAP_FFMPEG,
                            [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 8000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 8000])


def grab_one(kind, url, tries=15):
    """Sinov kadri yoki None"""
    c = open_capture(kind, url)
    try:
        img = None
        for _ in range(tries if c.isOpened() else 0):
            ok, f = c.read()
            if ok and f is not None:
                img = f
                if kind != "web" or f.mean() > 12:   # web-kamera avval qora kadr beradi
                    break
        return img
    finally:
        c.release()


class Camera(threading.Thread):
    """Kadrlarni uzluksiz o'qiydi, uzilsa o'zi qayta ulanadi. Faqat eng oxirgi kadr saqlanadi."""

    def __init__(self, row):
        super().__init__(daemon=True, name=f"cam{row['id']}")
        self.id, self.name_, self.kind, self.url = row["id"], row["name"], row["kind"], row["url"]
        self.rot = row.get("rot") or 0
        self.frame, self.seq, self.ts = None, 0, 0.0
        self.status = "connecting"          # connecting | ok | lost
        self.fps = 0.0
        self.note = ""                      # tasvir yomon bo'lsa sababi (ekranda chiqadi)
        self._probe_t = None                # web-kamera usullari oxirgi marta qachon sinalgan
        self._halt = threading.Event()

    def stop(self):
        self._halt.set()

    def run(self):
        wait = 2
        while not self._halt.is_set():
            cap = None
            try:
                if self.kind == "web" and self._probe_t is None:
                    cap = pick_web(int(self.url), self._halt)
                    self._probe_t = time.time()
                else:
                    cap = open_capture(self.kind, self.url)
                if cap.isOpened():
                    if self._loop(cap):
                        wait = 2
            except Exception as e:
                print(f"kamera {self.id}:", e)
            finally:
                if cap is not None:
                    cap.release()
            if self._halt.is_set():
                break
            self.status = "lost"
            self._halt.wait(wait)
            wait = min(20, wait * 1.5)

    def _loop(self, cap):
        got, bad = False, 0
        period = 1 / min(60, cap.get(cv2.CAP_PROP_FPS) or 25) if self.kind == "file" else 0
        nxt = last = good = time.time()
        lit = good                           # oxirgi marta tasvir yorug' bo'lgan vaqt
        while not self._halt.is_set():
            ok, f = cap.read()
            now = time.time()
            if not ok or f is None:
                if self.kind == "file" and got:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    bad += 1
                    if bad < 3:
                        continue
                    return got
                bad += 1
                if bad > 20:
                    return got
                self._halt.wait(0.05)
                continue
            bad, got = 0, True
            self.frame, self.ts, self.status = rotate(f, self.rot), now, "ok"
            self.seq += 1
            self.fps = 0.9 * self.fps + 0.1 / max(1e-3, now - last)
            last = now
            if self.kind == "web":
                if self.seq % 5 == 0 or self.fps < SLOW:
                    lit = now if f[::16, ::16].mean() > DARK else lit
                good = now if self.fps >= SLOW else good
                dark, slow = now - lit > 4, now - good > 6
                self.note = ("Kamera qora tasvir beryapti.\nLinza qopqog'ini, xona yorug'ini va USB kabelini tekshiring"
                             if dark else f"Kamera juda sekin: {self.fps:.0f} kadr/s.\nUni boshqa USB portga, "
                             "kompyuterning o'ziga ulab ko'ring" if slow else "")
                if (dark or slow) and now - self._probe_t > 600:      # keyin yomonlashsa, usullarni qayta sinaymiz
                    self._probe_t = None
                    return got
            if period:
                nxt = max(nxt + period, now - 0.2)
                if nxt > now:
                    self._halt.wait(nxt - now)
        return got


def scan_webcams(limit=6):
    found = []
    for i in range(limit):
        f = grab_one("web", i, 5)
        if f is not None:
            found.append((i, f.shape[1], f.shape[0]))
    return found


def _local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def scan_network():
    """Shu tarmoqdagi kameralar: ONVIF e'loni + ochiq RTSP (554) yoki IP Webcam (8080) porti. -> {ip: izoh}"""
    out = {}
    ip = _local_ip()
    msg = ('<?xml version="1.0" encoding="UTF-8"?><e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" '
           'xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
           'xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" '
           'xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><e:Header>'
           f'<w:MessageID>uuid:{uuid.uuid4()}</w:MessageID>'
           '<w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>'
           '<w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>'
           '<e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body></e:Envelope>')
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.settimeout(0.5)
        s.sendto(msg.encode(), ("239.255.255.250", 3702))
        end = time.time() + 2.5
        while time.time() < end:
            try:
                data, (addr, _) = s.recvfrom(65535)
            except socket.timeout:
                continue
            m = re.search(rb"onvif://www\.onvif\.org/(?:name|hardware)/([^\s<]+)", data)
            out[addr] = "ONVIF " + (m.group(1).decode(errors="ignore") if m else "kamera")
    except OSError:
        pass
    finally:
        s.close()
    if ip and not ip.startswith("127."):
        base = ip.rsplit(".", 1)[0]

        def probe(a):
            for port, note in ((554, "RTSP kamera / DVR"), (8080, "Telefon (IP Webcam) bo'lishi mumkin")):
                try:
                    socket.create_connection((a, port), 0.5).close()
                    return a, note
                except OSError:
                    pass

        with ThreadPoolExecutor(64) as ex:
            for r in ex.map(probe, [f"{base}.{i}" for i in range(1, 255) if f"{base}.{i}" != ip]):
                if r:
                    out.setdefault(*r)
    return out
