"""Read SS / IR / RR .xls reports (rules: Compare Summary Shipment Script Skill.md section 1, 3, 4 + DESIGN.md section 2)."""
import math
import re

import xlrd

DOC_NAME = {'SS': 'SUMMARY SHIPMENT', 'IR': 'INVOICE REPORT', 'RR': 'RECEIPT REPORT', 'OS': 'OVERSEA LIST'}
IR_PARTS = ['AmtNoVat', 'AmtVat 0', 'AmtVat']          # IR Total = sum of these (DESIGN.md 2)


class ReportError(Exception):
    """Problem the user must fix in an uploaded file (shown on screen as-is)."""


# ----------------------------------------------------------------------------- helpers
def fix_text(v):
    # The .xls files are BIFF7 with Thai cp874 bytes; xlrd can only open them as latin-1, so map bytes back to cp874.
    if isinstance(v, str) and any(ord(ch) > 127 for ch in v) and all(ord(ch) < 256 for ch in v):
        return v.encode('latin1').decode('cp874', 'replace')
    return v


def is_seq(a):
    if isinstance(a, bool):
        return False
    if isinstance(a, (int, float)):
        return float(a).is_integer()
    return isinstance(a, str) and a.strip().isdigit()


def isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def txt(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return v.strip() if isinstance(v, str) else str(v)


def jkey(job):                       # join key for Job No (display keeps the original text)
    return re.sub(r'\s+', '', job).upper()


def nkey(name):                      # compare key for Customer Name
    return re.sub(r'\s+', ' ', name.strip())


def split_lines(v):                  # multi-line cell -> positional list (only the trailing-newline artifact is dropped)
    if not isinstance(v, str):
        return []
    parts = v.split('\n')
    if parts and parts[-1] == '':
        parts = parts[:-1]
    return [p.strip() for p in parts]


class Sheet:
    """1-based, openpyxl-like view over the first xlrd sheet, with Thai text fixed. Keeps the xlrd objects for copying."""

    def __init__(self, path, data=None):
        try:
            self.book = xlrd.open_workbook(path, file_contents=data, encoding_override='latin_1', formatting_info=True)
        except Exception as e:  # xlrd raises many types for a non-.xls file
            raise ReportError('อ่านไฟล์ไม่ได้ ต้องเป็นไฟล์ .xls ที่ export จากระบบ (%s)' % e) from e
        self.xs = self.book.sheet_by_index(0)
        self.max_row, self.max_column = self.xs.nrows, self.xs.ncols
        self.rows = [[self._val(r, c) for c in range(self.max_column)] for r in range(self.max_row)]

    def _val(self, r, c):
        cell = self.xs.cell(r, c)
        if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
            return None
        if cell.ctype == xlrd.XL_CELL_ERROR:
            return None
        return fix_text(cell.value)

    def v(self, r, c):
        if 1 <= r <= self.max_row and 1 <= c <= self.max_column:
            return self.rows[r - 1][c - 1]
        return None


def find_header(ws, must, start=1, max_row=12):
    for r in range(start, min(max_row, ws.max_row) + 1):
        m = {}
        for c in range(1, ws.max_column + 1):
            v = ws.v(r, c)
            if isinstance(v, str):
                m.setdefault(v.strip(), c)
        if all(h in m for h in must):
            return r, m
    return None, None


def find_total_row(ws, prefix, first_row):
    for r in range(first_row, ws.max_row + 1):
        for c in range(1, ws.max_column + 1):
            v = ws.v(r, c)
            if isinstance(v, str) and v.strip().startswith(prefix):
                return r
    return None


SS_HEAD = ['Job No', 'Customer Name', 'Salesman', 'Inv No', 'Inv Date', 'Revenue']
IR_HEAD = ['Invoice Date', 'Invoice No', 'Customer Name', 'Job No', 'Rec. Amt.'] + IR_PARTS
RR_HEAD = ['Inv Date', 'Job No', 'Total', 'Rec. Amt.']
OS_HEAD = ['No.', 'Tax Invoice No.', 'Voucher No.', 'Job No', 'Amount']


def detect(ws):
    """Kind of report from its header row, not from file name or upload order."""
    if find_header(ws, SS_HEAD)[0]:
        return 'SS'
    if find_header(ws, IR_HEAD)[0]:
        return 'IR'
    if find_header(ws, RR_HEAD)[0]:
        return 'RR'
    if find_header(ws, OS_HEAD)[0]:
        return 'OS'
    raise ReportError('ไม่พบหัวตารางของ SUMMARY SHIPMENT / INVOICE REPORT / RECEIPT REPORT / OVERSEA LIST ในไฟล์นี้')


# ----------------------------------------------------------------------------- readers
def read_ss(ws):
    hr, h = find_header(ws, SS_HEAD)
    cJ, cC, cS, cI, cD, cR = (h[k] for k in SS_HEAD)
    cP, cK = h.get('Net Profit'), h.get('Cost')      # older exports may not have them
    rows, group, skipped = [], '', []
    for r in range(hr + 1, ws.max_row + 1):
        a = ws.v(r, 1)
        if isinstance(a, str) and a.strip().startswith('Sales Name'):
            group = a.split(':', 1)[1].strip()
            continue
        if not is_seq(a):
            continue
        job = txt(ws.v(r, cJ))
        if not job:
            skipped.append(ws.v(r, cR))
            continue
        il, dl = split_lines(ws.v(r, cI)), split_lines(ws.v(r, cD))
        n = max(len(il), len(dl))
        il += [''] * (n - len(il)); dl += [''] * (n - len(dl))
        rows.append(dict(row=r, job=job, cust=txt(ws.v(r, cC)), salesman=txt(ws.v(r, cS)),
                         group=group, entries=list(zip(il, dl)), val=ws.v(r, cR),
                         profit=ws.v(r, cP) if cP else None, cost=ws.v(r, cK) if cK else None))
    tr = find_total_row(ws, 'Net Total', hr + 1)
    net = ws.v(tr, cR) if tr else None
    return rows, dict(header_row=hr, job_col=cJ, val_col=cR, net_total=net, skipped=skipped)


def read_ir(ws):
    hr, h = find_header(ws, IR_HEAD)
    cD, cI, cC, cJ, cRec = (h[k] for k in IR_HEAD[:5])
    parts = [h[k] for k in IR_PARTS]
    cVat, cWh = h.get('Vat'), h.get('W.H Tax')
    rows, skipped = [], []
    for r in range(hr + 1, ws.max_row + 1):
        if not is_seq(ws.v(r, 1)):
            continue
        pv = [ws.v(r, c) for c in parts]
        total = round(math.fsum(x for x in pv if isnum(x)), 2) if any(isnum(x) for x in pv) else None
        job = txt(ws.v(r, cJ))
        if not job:
            skipped.append(total)
            continue
        rows.append(dict(row=r, job=job, inv=txt(ws.v(r, cI)), date=txt(ws.v(r, cD)), cust=txt(ws.v(r, cC)),
                         val=total, rec=ws.v(r, cRec),
                         vat=ws.v(r, cVat) if cVat else None, wh=ws.v(r, cWh) if cWh else None))
    tr = find_total_row(ws, 'Net Total', hr + 1)
    net = round(math.fsum(ws.v(tr, c) for c in parts if isnum(ws.v(tr, c))), 2) if tr else None
    return rows, dict(header_row=hr, job_col=cJ, part_cols=parts, last_part_col=max(parts), net_total=net, skipped=skipped)


def read_rr(ws):
    hr, h = find_header(ws, RR_HEAD)
    hr2, h2 = find_header(ws, ['Inv No', 'Receipt Name'], start=hr + 1, max_row=hr + 3)
    if not hr2:
        raise ReportError('RECEIPT REPORT: ไม่พบหัวบรรทัดที่สอง (Inv No / Receipt Name)')
    cD, cJ, cR = h['Inv Date'], h['Job No'], h['Total']
    cI, cN = h2['Inv No'], h2['Receipt Name']
    rows, skipped, r = [], [], hr2 + 1
    while r <= ws.max_row:
        if is_seq(ws.v(r, 1)):                       # main line; the next line holds Inv No + Receipt Name
            job = txt(ws.v(r, cJ))
            if job:
                rows.append(dict(row=r, job=job, date=txt(ws.v(r, cD)), val=ws.v(r, cR),
                                 inv=txt(ws.v(r + 1, cI)), cust=txt(ws.v(r + 1, cN))))
            else:
                skipped.append(ws.v(r, cR))
            r += 2
        else:
            r += 1
    tr = find_total_row(ws, 'Total Amount', hr2 + 1)
    net = ws.v(tr, cR) if tr else None
    return rows, dict(header_row=hr, job_col=cJ, val_col=cR, net_total=net, skipped=skipped)


def read_os(ws):
    hr, h = find_header(ws, OS_HEAD)
    cN, cT, cV, cJ, cA = (h[k] for k in OS_HEAD)
    rows, skipped = [], []
    for r in range(hr + 1, ws.max_row + 1):
        if not is_seq(ws.v(r, 1)):
            continue
        job = txt(ws.v(r, cJ))
        if not job:
            skipped.append(ws.v(r, cA))
            continue
        no = txt(ws.v(r, cN))
        rows.append(dict(row=r, job=job, no=no, dncn=re.match(r'[A-Za-z]*', no).group().upper(),
                         tax=txt(ws.v(r, cT)), voucher=txt(ws.v(r, cV)), val=ws.v(r, cA)))
    tr = find_total_row(ws, 'Total', hr + 1)
    net = ws.v(tr, cA) if tr else None
    return rows, dict(header_row=hr, job_col=cJ, val_col=cA, net_total=net, skipped=skipped)


READERS = {'SS': read_ss, 'IR': read_ir, 'RR': read_rr, 'OS': read_os}


def load(path=None, data=None, name=None):
    """Open one upload -> dict(kind, name, sheet, rows, info). Compares the items with the report's own total line;
    a difference is a warning, not a stop (the table is still built)."""
    ws = Sheet(path, data)
    kind = detect(ws)
    rows, info = READERS[kind](ws)
    if not rows:
        raise ReportError('%s: ไม่พบแถวข้อมูล' % DOC_NAME[kind])
    tot = round(math.fsum(x['val'] for x in rows if isnum(x['val'])), 2)
    skip = info.pop('skipped')
    skip_amt = round(math.fsum(v for v in skip if isnum(v)), 2)
    info['detail_total'] = tot
    net = info['net_total']
    info['checksum_ok'] = isnum(net) and abs(tot + skip_amt - net) <= 0.005   # every item, with or without Job No
    warn = info['warnings'] = []
    d, m = DOC_NAME[kind], lambda v: format(v, ',.2f')
    if skip:
        warn.append('%s: %s รายการไม่มี Job No ยอด %s ไม่ได้นำมาเทียบ' % (d, format(len(skip), ','), m(skip_amt)))
    if not isnum(net):
        if ws.max_row >= 16384:                     # the export tool cuts .xls at 2^14 rows, dropping the total line
            warn.append('%s: ไฟล์ถูกตัดที่ %s แถว ข้อมูลอาจไม่ครบ ถ้าต้องการครบให้ export ใหม่โดยเลือกช่วงวันที่ให้แคบลง'
                        % (d, format(ws.max_row, ',')))
        else:
            warn.append('%s: ไม่พบแถวยอดรวมท้ายรายงาน จึงไม่ได้ตรวจยอดรวม' % d)
    elif not info['checksum_ok']:
        warn.append('%s: ยอดรายการรวมกัน %s ไม่เท่ากับยอดท้ายรายงาน %s' % (d, m(tot + skip_amt), m(net)))
    return dict(kind=kind, name=name or path, sheet=ws, rows=rows, info=info)
