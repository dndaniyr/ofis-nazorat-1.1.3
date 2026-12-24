import time

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .db import full_name
from .i18n import tr
from .worktime import late_minutes


def _sheet(ws, head, rows, widths):
    ws.append(head)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F6B44")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
        for c in ws[ws.max_row]:
            if isinstance(c.value, str):
                c.data_type = "s"        # '=' bilan boshlangan matn formula bo'lib ketmasin
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "B2"
    if rows:
        ws.auto_filter.ref = ws.dimensions


def export_xlsx(path, data, late_min):
    """data: [(xodim, kunlik hisobotlar)]"""
    wb = Workbook()
    a, b = wb.active, wb.create_sheet(tr("Kunlar"))
    a.title = tr("Umumiy")
    hm = lambda t: time.strftime("%H:%M", time.localtime(t))  # noqa: E731
    tot, days = [], []
    for e, reps in data:
        s = {k: sum(r[k] for r in reps) for k in ("work", "idle", "lunch", "away", "nodata")}
        base = s["work"] + s["idle"]
        late = [late_minutes(e, r) for r in reps]
        tot.append([full_name(e), e["position"], e["dept"], len(reps), *(s[k] / 86400 for k in
                    ("work", "idle", "lunch", "away")), s["work"] / base if base else None,
                    sum(m > late_min for m in late)])
        for r, m in zip(reps, late):
            y, mo, d = r["day"].split("-")
            days.append([full_name(e), f"{d}.{mo}.{y}", hm(r["first"]), hm(r["last"]),
                         *(r[k] / 86400 for k in ("work", "idle", "lunch", "away", "nodata")), r["eff"] / 100,
                         m if m > late_min else 0])
    _sheet(a, [tr("Xodim"), tr("Lavozim"), tr("Bo'lim"), tr("Kelgan kunlari"), tr("Ishladi"), tr("Ishlamadi"), tr("Tushlik"), tr("Ko'rinmadi"),
               tr("Samaradorlik"), tr("Kechikishlar")], tot, [28, 20, 18, 12, 12, 12, 12, 12, 14, 13])
    _sheet(b, [tr("Xodim"), tr("Kun"), tr("Keldi"), tr("Ketdi"), tr("Ishladi"), tr("Ishlamadi"), tr("Tushlik"), tr("Ko'rinmadi"),
               tr("Dastur o'chiq edi"), tr("Samaradorlik"), tr("Kechikish (daqiqa)")], days, [28, 13, 10, 10, 12, 12, 12, 12, 14, 14, 14])
    for ws, tc, pc in ((a, "EFGH", "I"), (b, "EFGHI", "J")):
        for r in range(2, ws.max_row + 1):
            for c in tc:
                ws[f"{c}{r}"].number_format = "[h]:mm:ss"
            ws[f"{pc}{r}"].number_format = "0%"
    wb.save(path)
