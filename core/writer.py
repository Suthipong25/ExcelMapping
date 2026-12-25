"""Write the merged .xlsx: one sheet per upload (IR gets a Total column; OVERSEA LIST if uploaded), last = Job Mapping."""
import math
from copy import copy
import os
import re

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .readers import jkey, txt

MAP_SHEET = 'Job Mapping'
HEADERS = ['Job No', 'Ref.Doc', 'INV. NO', 'Customer Name', 'INV. Date', 'Sales',
           'Tax Inv No', 'Voucher No', 'DN/CN', 'DN No. / CN No.',
           'SS : Revenue', 'IR : Revenue', 'RR : Revenue', 'Diff', 'Cost', 'Net Profit']
WIDTHS = [17, 58, 16, 42, 13, 24, 16, 16, 9, 16, 18, 18, 18, 18, 18, 18]
VAL = 11                                     # first amount column (K): SS, IR, RR, then Diff, Cost, Net Profit
LAST = get_column_letter(len(HEADERS))
H_ALIGN = {1: 'left', 2: 'center', 3: 'right', 4: 'fill', 5: 'justify', 6: 'centerContinuous'}
V_ALIGN = {0: 'top', 1: 'center', 2: 'bottom', 3: 'justify'}
BORDER = {1: 'thin', 2: 'medium', 3: 'dashed', 4: 'dotted', 5: 'thick', 6: 'double', 7: 'hair'}


def sheet_name(upload_name):
    return re.sub(r"[\[\]\*\?/\\:']", '_', os.path.splitext(os.path.basename(upload_name))[0])[:31]


def _rgb(book, idx):
    c = book.colour_map.get(idx)
    return '%02X%02X%02X' % c if c else None


class _Styles:
    """xlrd XF index -> openpyxl style objects (cached)."""

    def __init__(self, book):
        self.book, self.cache = book, {}

    def get(self, xf_index):
        if xf_index in self.cache:
            return self.cache[xf_index]
        b = self.book
        xf = b.xf_list[xf_index]
        f = b.font_list[xf.font_index]
        font = Font(name=f.name, size=f.height / 20, bold=f.bold, italic=f.italic,
                    underline='single' if f.underline_type else None, color=_rgb(b, f.colour_index))
        a = xf.alignment
        align = Alignment(horizontal=H_ALIGN.get(a.hor_align), vertical=V_ALIGN.get(a.vert_align),
                          wrap_text=bool(a.text_wrapped))
        bg = xf.background
        rgb = _rgb(b, bg.pattern_colour_index) if bg.fill_pattern else None
        fill = PatternFill('solid', fgColor=rgb) if rgb else None
        br = xf.border

        def side(style, colour):
            return Side(style=BORDER[style], color=_rgb(b, colour)) if style in BORDER else Side()
        border = Border(left=side(br.left_line_style, br.left_colour_index),
                        right=side(br.right_line_style, br.right_colour_index),
                        top=side(br.top_line_style, br.top_colour_index),
                        bottom=side(br.bottom_line_style, br.bottom_colour_index))
        fmt = b.format_map[xf.format_key].format_str if xf.format_key in b.format_map else 'General'
        self.cache[xf_index] = s = (font, align, fill, border, fmt)
        return s


def copy_sheet(src, wb, title, insert_after=None):
    """Copy values + styles + widths/heights + merges. insert_after=col -> leave an empty column after it (1-based)."""
    ws = wb.create_sheet(title)
    xs, styles, done = src.xs, _Styles(src.book), {}
    shift = (lambda c: c + 1 if c > insert_after else c) if insert_after else (lambda c: c)
    for r in range(src.max_row):
        for c in range(src.max_column):
            v = src.rows[r][c]
            xf = xs.cell_xf_index(r, c)
            if v is None and xf == 15:                     # 15 = default cell style, nothing to copy
                continue
            d = ws.cell(r + 1, shift(c + 1))
            if v is not None:
                d.value = v
                if isinstance(v, str) and v.startswith('='):
                    d.data_type = 's'                         # keep literal text, never a formula
            if xf in done:                                    # same xlrd style as an earlier cell: reuse its style ids
                d._style = copy(done[xf])                     # (openpyxl hashes every style object on assignment: slow)
                continue
            font, align, fill, border, fmt = styles.get(xf)
            d.font, d.alignment, d.border, d.number_format = font, align, border, fmt
            if fill:
                d.fill = fill
            done[xf] = copy(d._style)
    for c, info in xs.colinfo_map.items():
        ws.column_dimensions[get_column_letter(shift(c + 1))].width = info.width / 256
    for r, info in xs.rowinfo_map.items():
        if info.height:
            ws.row_dimensions[r + 1].height = info.height / 20
    for r1, r2, c1, c2 in xs.merged_cells:
        ws.merge_cells(start_row=r1 + 1, end_row=r2, start_column=shift(c1 + 1), end_column=shift(c2))
    return ws


def add_ir_total(ws, src, info):
    """New `Total` column right after AmtVat: =AmtNoVat+AmtVat 0+AmtVat on every row that has one of them."""
    col = info['last_part_col'] + 1
    letters = [get_column_letter(c) for c in info['part_cols']]    # part cols are all <= last_part_col: not shifted
    head = ws.cell(info['header_row'], info['last_part_col'])
    h = ws.cell(info['header_row'], col, 'Total')
    h.font, h.alignment, h.border, h.fill = copy(head.font), copy(head.alignment), copy(head.border), copy(head.fill)
    for r in range(info['header_row'] + 1, src.max_row + 1):
        if any(isinstance(src.v(r, c), (int, float)) for c in info['part_cols']):
            ref = ws.cell(r, info['last_part_col'])
            d = ws.cell(r, col, '=' + '+'.join('%s%d' % (L, r) for L in letters))
            d.font, d.alignment, d.border, d.number_format = (copy(ref.font), copy(ref.alignment), copy(ref.border),
                                                              ref.number_format)
    w = ws.column_dimensions[get_column_letter(info['last_part_col'])].width
    ws.column_dimensions[get_column_letter(col)].width = w or 12
    return col


def _spellings(loaded, info):
    """{job key: [Job No cell texts as typed]}. SUMIFS ignores case but not spaces, so one term per spelling."""
    out = {}
    for x in loaded['rows']:
        raw = loaded['sheet'].v(x['row'], info['job_col'])
        raw = raw if isinstance(raw, str) else txt(raw)
        out.setdefault(jkey(x['job']), {}).setdefault(raw.upper(), raw)
    return {k: list(v.values()) for k, v in out.items()}


def _est_lines(cell, chars):
    if not cell:
        return 1
    return sum(max(1, math.ceil(len(p) / chars)) for p in cell.split('\n'))


def write(loaded, mapping, out_path):
    """loaded = {'SS'|'IR'|'RR'[|'OS']: readers.load(...)}. Returns dict(names, value cols) used by verify."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    names, cols = [], {}
    for k in [k for k in ('SS', 'IR', 'RR', 'OS') if k in loaded]:
        nm = sheet_name(loaded[k]['name'])
        if nm in names or nm == MAP_SHEET:
            nm = (nm[:28] + ' ' + k)[:31]
        names.append(nm)
        src, info = loaded[k]['sheet'], loaded[k]['info']
        if k == 'IR':
            ws = copy_sheet(src, wb, nm, insert_after=info['last_part_col'])
            val_col = add_ir_total(ws, src, info)
            job_col = info['job_col'] + (1 if info['job_col'] > info['last_part_col'] else 0)
        else:
            copy_sheet(src, wb, nm)
            val_col, job_col = info['val_col'], info['job_col']
        cols[k] = dict(sheet=nm, val_col=val_col, job_col=job_col, max_row=src.max_row,
                       spellings=_spellings(loaded[k], info))

    ws = wb.create_sheet(MAP_SHEET)
    arial = Font(name='Arial', size=10, color='000000')      # explicit black: 'automatic' turns white on red in some viewers
    bold = Font(name='Arial', size=10, bold=True, color='000000')
    thin = Side(style='thin', color='BFBFBF')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for c, h in enumerate(HEADERS, 1):
        cell = ws.cell(1, c, h)
        cell.font, cell.border = bold, border
        cell.fill = PatternFill('solid', fgColor='D9D9D9')
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[1].height = 22

    def rng(k, col):
        c = cols[k]
        L = get_column_letter(col)
        return "'%s'!$%s$1:$%s$%d" % (c['sheet'], L, L, c['max_row'])

    top = Alignment(vertical='top', wrap_text=True)
    right = Alignment(vertical='top', horizontal='right')
    look = {}                                                # (kind, fill) -> style ids, built once from a scratch cell

    def styled(cell, kind, fill=None):
        key = (kind, fill)
        if key not in look:
            t = ws.cell(1, 50)
            t.font, t.border = arial, border
            t.alignment, t.number_format = (top, 'General') if kind == 'text' else (right, '#,##0.00')
            if fill:
                t.fill = PatternFill('solid', fgColor=fill)
            look[key] = copy(t._style)
            ws._cells.pop((1, 50))                           # drop the scratch cell
        cell._style = copy(look[key])                        # same as setting font/border/... but no re-hashing

    for idx, m in enumerate(mapping):
        r = idx + 2
        for c, v in enumerate([m['job'], m['docs'], m['inv'], m['cust'], m['date'], m['sales'],
                               m['tax'], m['voucher'], m['dncn'], m['dn_no']], 1):
            cell = ws.cell(r, c, v)
            styled(cell, 'text')
            if isinstance(v, str) and v.startswith('='):
                cell.data_type = 's'                          # keep literal text, never a formula
        for t, k in enumerate(('SS', 'IR', 'RR')):          # live SUMIFS on sheets 1-3
            cell = ws.cell(r, VAL + t)
            styled(cell, 'num', m['fill'] if m['n'] == 1 and m['rev'][t] is not None else None)
            if m['rev'][t] is not None:
                args = rng(k, cols[k]['val_col']), rng(k, cols[k]['job_col'])
                crit = ['$A%d' % r if s.upper() == m['job'].upper() else '"%s"' % s.replace('"', '""')
                        for s in cols[k]['spellings'][jkey(m['job'])]]
                cell.value = '=' + '+'.join('SUMIFS(%s,%s,%s)' % (*args, x) for x in crit)
        d = ws.cell(r, VAL + 3)
        styled(d, 'num', m['fill'])
        if m['fill']:
            d.value = '=IF(COUNT(K{0}:M{0})>=2,ROUND(MAX(K{0}:M{0})-MIN(K{0}:M{0}),2),IF(COUNT(K{0}:M{0})=1,SUM(K{0}:M{0}),""))'.format(r)
        styled(ws.cell(r, VAL + 4, m['cost']), 'num')
        styled(ws.cell(r, VAL + 5, m['profit']), 'num')
        lines = max(_est_lines(m['inv'], 16), _est_lines(m['date'], 12), _est_lines(m['cust'], 40), _est_lines(m['dn_no'], 16))
        ws.row_dimensions[r].height = 13.5 * lines + 1.5

    last = len(mapping) + 1
    tr = last + 1
    ws.cell(tr, 1, 'Total')
    for c in range(1, len(HEADERS) + 1):
        cell = ws.cell(tr, c)
        cell.font = bold
        cell.border = Border(left=thin, right=thin, top=Side(style='medium'), bottom=Side(style='medium'))
    for c in (VAL, VAL + 1, VAL + 2, VAL + 4, VAL + 5):
        L = get_column_letter(c)
        cell = ws.cell(tr, c, '=SUM(%s2:%s%d)' % (L, L, last))
        cell.number_format, cell.alignment = '#,##0.00', Alignment(horizontal='right')

    for c, w in enumerate(WIDTHS, 1):
        ws.column_dimensions[get_column_letter(c)].width = w
    ws.freeze_panes = 'B2'
    ws.auto_filter.ref = 'A1:%s%d' % (LAST, last)
    notes = {
        'G': 'Tax Invoice No. จาก OVERSEA LIST (1 บรรทัดต่อ 1 รายการของ Job นี้)',
        'H': 'Voucher No. จาก OVERSEA LIST',
        'I': 'DN = เดบิต (Debit Note), CN = เครดิต (Credit Note) จากตัวอักษรหน้าเลข No. ของ OVERSEA LIST',
        'J': 'No. ของ OVERSEA LIST (เลข DN / CN)',
        'K': 'Revenue ของ SUMMARY SHIPMENT ของ Job No นี้ (ว่าง = ไม่มีในไฟล์นั้น)',
        'L': 'ผลรวม Total (AmtNoVat + AmtVat 0 + AmtVat) ทุกแถวของ INVOICE REPORT ที่เป็น Job No นี้ (ว่าง = ไม่มีในไฟล์นั้น)',
        'M': 'ผลรวม Total ทุกรายการของ RECEIPT REPORT ที่เป็น Job No นี้ (ว่าง = ไม่มีในไฟล์นั้น)',
        'N': 'มีค่า 2-3 เอกสาร: ค่ามากสุด - ค่าน้อยสุด (ปัด 2 ตำแหน่ง) 0 = เขียว, ไม่ใช่ 0 = เหลือง\n'
             'มีค่าเอกสารเดียว: แสดงค่านั้น สีแดง (เทียบไม่ได้)',
        'O': 'ผลรวม Cost ของ SUMMARY SHIPMENT ของ Job No นี้',
        'P': 'ผลรวม Net Profit ของ SUMMARY SHIPMENT ของ Job No นี้',
    }
    for col, t in notes.items():
        cm = Comment(t, 'Job Mapping')
        cm.width, cm.height = 320, 110
        ws[col + '1'].comment = cm
    wb.calculation.fullCalcOnLoad = True                     # formulas have no cached values: Excel computes on open
    wb.active = 0
    wb.save(out_path)
    return dict(names=names, cols=cols, total_row=tr)
