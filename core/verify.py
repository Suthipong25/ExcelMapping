"""Independent re-check of the written .xlsx (no Excel/LibreOffice here, so formulas are evaluated in Python).

Expected values are recomputed straight from the raw source cells with simpler code than readers/mapping,
then compared with what the formulas in the output actually point at."""
import collections
import re

import openpyxl
from openpyxl.utils import column_index_from_string

from .mapping import GREEN, RED, YELLOW
from .readers import IR_PARTS, find_header, is_seq, isnum, jkey, txt
from .writer import HEADERS, MAP_SHEET, VAL

TERM = r"""SUMIFS\('([^']+)'!\$([A-Z]+)\$1:\$[A-Z]+\$(\d+),'([^']+)'!\$([A-Z]+)\$1:\$[A-Z]+\$\d+,(\$A\d+|"(?:[^"]|"")*")\)"""
SUMIFS = re.compile(r'=%s(?:\+%s)*' % (TERM, TERM))
ADD = re.compile(r'^=([A-Z]+\d+(?:\+[A-Z]+\d+)*)$')


def _expected(loaded):
    """{kind: {job key: total}} straight from source cells."""
    out = {}
    for k, head, vals in (('SS', ['Job No', 'Revenue'], ['Revenue']), ('IR', ['Job No'] + IR_PARTS, IR_PARTS),
                          ('RR', ['Job No', 'Total', 'Inv Date'], ['Total'])):
        ws = loaded[k]['sheet']
        hr, h = find_header(ws, head)
        tot = collections.defaultdict(list)
        for r in range(hr + 1, ws.max_row + 1):
            if not is_seq(ws.v(r, 1)):
                continue
            job = jkey(txt(ws.v(r, h['Job No'])))
            if not job:
                continue
            nums = [ws.v(r, h[c]) for c in vals if isnum(ws.v(r, h[c]))]
            if nums:
                tot[job].append(sum(nums))
            else:
                tot.setdefault(job, [])
        out[k] = {j: (round(sum(v), 2) if v else None) for j, v in tot.items()}
    ws = loaded['SS']['sheet']                             # Cost / Net Profit (optional columns)
    for key, col in (('cost', 'Cost'), ('profit', 'Net Profit')):
        hr, h = find_header(ws, ['Job No', col])
        tot = collections.defaultdict(list)
        for r in range(hr + 1, ws.max_row + 1) if hr else ():
            job, v = jkey(txt(ws.v(r, h['Job No']))), ws.v(r, h[col])
            if is_seq(ws.v(r, 1)) and job and isnum(v):
                tot[job].append(v)
        out[key] = {j: round(sum(v), 2) for j, v in tot.items()}
    return out


def verify(out_path, loaded, meta):
    P = []
    wb = openpyxl.load_workbook(out_path)
    if wb.sheetnames != meta['names'] + [MAP_SHEET]:
        P.append('ชื่อ/ลำดับ sheet ผิด: %s' % wb.sheetnames)
        return P

    # ---- upload sheets identical to the uploads (IR: one column inserted after AmtVat)
    for k, nm in zip([k for k in ('SS', 'IR', 'RR', 'OS') if k in loaded], meta['names']):
        src, ws = loaded[k]['sheet'], wb[nm]
        ins = loaded[k]['info']['last_part_col'] if k == 'IR' else None
        bad = 0
        for r in range(1, src.max_row + 1):
            for c in range(1, src.max_column + 1):
                oc = c + 1 if ins and c > ins else c
                a, b = src.v(r, c), ws.cell(r, oc).value
                a = None if a == '' else a                     # xlsx cannot hold an empty string: it reads back as None
                if a != b and not (isnum(a) and isnum(b) and abs(a - b) < 1e-9):
                    bad += 1
                    if bad <= 3:
                        P.append('%s เซลล์ %s%d ไม่ตรงต้นฉบับ' % (nm, openpyxl.utils.get_column_letter(oc), r))
        if ws.max_row > src.max_row:
            P.append('%s มีแถวเกินต้นฉบับ' % nm)

    # ---- evaluate SUMIFS exactly like Excel: criteria = whole cell text, case-insensitive
    cache = {}

    def cell_num(sheet, ref):
        v = wb[sheet][ref].value
        if isinstance(v, str):
            m = ADD.match(v)
            if not m:
                return None
            parts = [wb[sheet][x].value for x in m.group(1).split('+')]
            return sum(p for p in parts if isnum(p))
        return v if isnum(v) else None

    def index(sv, vc, mx, sj, jc):
        key = (sv, vc, sj, jc)
        if key not in cache:
            idx = collections.defaultdict(float)
            for r in range(1, int(mx) + 1):
                j = wb[sj].cell(r, column_index_from_string(jc)).value
                n = cell_num(sv, '%s%d' % (vc, r))
                if j is not None and n is not None:
                    idx[txt(j).upper() if isnum(j) else str(j).upper()] += n
            cache[key] = idx
        return cache[key]

    def sumifs(f, ws):
        """Value of =SUMIFS(..)[+SUMIFS(..)], or None if the formula has another shape."""
        if not SUMIFS.fullmatch(f or ''):
            return None
        total = 0.0
        for *ranges, crit in re.findall(TERM, f):
            want = ws[crit.replace('$', '')].value if crit[0] == '$' else crit[1:-1].replace('""', '"')
            total += index(*ranges[:5]).get(str(want).upper(), 0.0)
        return total

    exp = _expected(loaded)
    allj = set(exp['SS']) | set(exp['IR']) | set(exp['RR'])
    ws = wb[MAP_SHEET]
    if [ws.cell(1, c).value for c in range(1, len(HEADERS) + 1)] != HEADERS or ws.max_column != len(HEADERS):
        P.append('หัวคอลัมน์ Job Mapping ไม่ตรง %d คอลัมน์ที่กำหนด' % len(HEADERS))
    V = VAL - 1                                            # 0-based index of SS : Revenue in a row tuple
    rows = list(ws.iter_rows(min_row=2, max_row=ws.max_row))
    trow = rows.pop() if rows and rows[-1][0].value == 'Total' else None
    if trow is None:
        P.append('ไม่มีแถว Total ท้ายตาราง')
    jobs = [jkey(r[0].value or '') for r in rows]
    if len(jobs) != len(set(jobs)):
        P.append('Job No ซ้ำใน Job Mapping')
    if set(jobs) != allj:
        P.append('ชุด Job No ไม่ตรงต้นฉบับ: ขาด %s เกิน %s' % (sorted(allj - set(jobs))[:5], sorted(set(jobs) - allj)[:5]))
    tot = [0.0, 0.0, 0.0]
    for r in rows:
        j = r[0].value
        key = jkey(j or '')
        e = [exp[k].get(key) for k in ('SS', 'IR', 'RR')]
        docs = [n for n, k in (('SUMMARY SHIPMENT', 'SS'), ('INVOICE REPORT', 'IR'), ('RECEIPT REPORT', 'RR')) if key in exp[k]]
        if r[1].value != ' , '.join(docs):
            P.append('%s Ref.Doc ไม่ตรง' % j)
        got = []
        for t in range(3):
            f = r[V + t].value
            g = None
            if f is not None:
                g = sumifs(f, ws)
                if g is None:
                    P.append('%s สูตรคอลัมน์ %s ผิดรูปแบบ' % (j, 'KLM'[t]))
                else:
                    g = round(g, 2)
            got.append(g)
            if (e[t] is None) != (g is None) or (g is not None and abs(e[t] - g) > 0.005):
                P.append('%s ยอด %s = %r ควรเป็น %r' % (j, ('SS', 'IR', 'RR')[t], g, e[t]))
            if g is not None:
                tot[t] += g
        present = [v for v in e if v is not None]
        if len(present) >= 2:
            ef = GREEN if round(max(present) - min(present), 2) == 0 else YELLOW
        elif len(present) == 1:
            ef = GREEN if round(present[0], 2) == 0 else RED
        else:
            ef = None
        fill = r[V + 3].fill.fgColor.rgb[-6:] if r[V + 3].fill.fill_type else None
        if fill != ef:
            P.append('%s สีช่อง Diff %s ควรเป็น %s' % (j, fill, ef))
        if (r[V + 3].value is None) != (ef is None):
            P.append('%s ช่อง Diff ไม่ตรงกฎ' % j)
        for t in range(3):
            f = r[V + t].fill.fgColor.rgb[-6:] if r[V + t].fill.fill_type else None
            want = ef if (len(present) == 1 and got[t] is not None) else None
            if f != want:
                P.append('%s สีช่อง %s ไม่ตรงกฎ' % (j, ('SS', 'IR', 'RR')[t]))
        for c, name, k in ((4, 'Cost', 'cost'), (5, 'Net Profit', 'profit')):
            p, ep = r[V + c].value, exp[k].get(key)
            if (p is None) != (ep is None) or (p is not None and abs(p - ep) > 0.005):
                P.append('%s %s = %r ควรเป็น %r' % (j, name, p, ep))
    if trow is not None:
        last = len(rows) + 1
        for t, L in enumerate('KLM'):
            if trow[V + t].value != '=SUM(%s2:%s%d)' % (L, L, last):
                P.append('แถว Total คอลัมน์ %s สูตรผิด' % L)
            if abs(tot[t] - loaded[('SS', 'IR', 'RR')[t]]['info']['detail_total']) > 0.01:   # items with a Job No
                P.append('ยอดรวมคอลัมน์ %s = %.2f ไม่เท่ายอดรายการที่มี Job No' % (L, tot[t]))
    return P[:50]
