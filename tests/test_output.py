"""load -> map -> write -> verify on small made-up sheets (runs without the private .xls samples)."""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest import mock

import openpyxl

from core import by_kind, load, process, readers

PARTS = readers.IR_PARTS


class FakeSheet(readers.Sheet):
    """readers.Sheet without an .xls file: values from a list of rows, one default style."""

    def __init__(self, rows):
        width = max(map(len, rows))
        self.rows = [list(r) + [None] * (width - len(r)) for r in rows]
        self.max_row, self.max_column = len(rows), width
        font = NS(name='Arial', height=200, bold=0, italic=0, underline_type=0, colour_index=0)
        side = {'%s_%s' % (s, a): 0 for s in ('left', 'right', 'top', 'bottom') for a in ('line_style', 'colour_index')}
        xf = NS(font_index=0, format_key=0, border=NS(**side), alignment=NS(hor_align=0, vert_align=2, text_wrapped=0),
                background=NS(fill_pattern=0, pattern_colour_index=0))
        self.book = NS(colour_map={}, format_map={}, font_list=[font], xf_list=[xf])
        self.xs = NS(cell_xf_index=lambda r, c: 0, colinfo_map={}, rowinfo_map={}, merged_cells=[])


def sheets(jobs_ss, jobs_ir, jobs_rr, cust='A'):
    """jobs_* = [(job cell value, amount)]."""
    ss = [readers.SS_HEAD] + [[n, j, cust, 'S', 'IV%d' % n, '01/12/2026', v] for n, (j, v) in enumerate(jobs_ss, 1)]
    ss = [['No'] + ss[0]] + ss[1:]
    ir = [['No'] + readers.IR_HEAD[:4] + PARTS + ['Rec. Amt.']]
    ir += [[n, '01/12/2026', 'IV%d' % n, cust, j, v, 0, 0, v] for n, (j, v) in enumerate(jobs_ir, 1)]
    rr = [['No'] + readers.RR_HEAD, [None, 'Inv No', 'Receipt Name']]
    for n, (j, v) in enumerate(jobs_rr, 1):
        rr += [[n, '01/12/2026', j, v, v], [None, 'IV%d' % n, cust]]
    os_ = [readers.OS_HEAD, [1, 'T1', 'V1', jobs_ss[0][0], 5.0]]
    return dict(ss=ss, ir=ir, rr=rr, os=os_)


class Output(unittest.TestCase):
    def run_files(self, rows, names=None):
        names = names or {k: k + '.xls' for k in rows}
        fakes = {names[k]: FakeSheet(v) for k, v in rows.items()}
        with mock.patch.object(readers, 'Sheet', lambda path, data=None: fakes[path]):
            loaded = by_kind([load(n) for n in fakes])
        out = os.path.join(tempfile.mkdtemp(), 'o.xlsx')
        mapping, _ = process(loaded, out)                      # raises ReportError when verify fails
        return mapping, openpyxl.load_workbook(out)

    def test_four_files(self):
        m, wb = self.run_files(sheets([('J1', 10.0), ('J2', 5.0)], [('J1', 10.0)], [('J1', 9.0)]))
        self.assertEqual(wb.sheetnames, ['ss', 'ir', 'rr', 'os', 'Job Mapping'])
        self.assertEqual([x['color'] for x in m], ['yellow', 'red'])

    def test_job_spelled_differently(self):
        # inner space, case only, trailing space in the cell; two case variants must not be summed twice
        _, wb = self.run_files(sheets([('SI26', 30.0)], [('si26 ', 10.0), ('SI26', 15.0), ('si26', 5.0)],
                                      [('si 26', 10.0), ('si26', 20.0)]))
        ws = wb['Job Mapping']
        self.assertEqual(ws['L2'].value.count('SUMIFS'), 2)    # 'si26 ' (space kept) and 'SI26'
        self.assertEqual(ws['M2'].value.count('SUMIFS'), 2)    # 'si 26' and 'si26'

    def test_numeric_job(self):
        self.run_files(sheets([(12345.0, 10.0)], [('12345', 10.0)], [(12345.0, 10.0)]))

    def test_apostrophe_in_file_name(self):
        rows = sheets([('J1', 1.0)], [('J1', 1.0)], [('J1', 1.0)])
        _, wb = self.run_files(rows, names=dict(ss="Ann's+ss.xls", ir='ir.xls', rr='rr.xls', os='os.xls'))
        self.assertEqual(wb.sheetnames[0], 'Ann_s+ss')

    def test_text_starting_with_equals_stays_text(self):
        _, wb = self.run_files(sheets([('J1', 1.0)], [('J1', 1.0)], [('J1', 1.0)], cust='=1+1'))
        cell = wb['Job Mapping']['D2']
        self.assertEqual((cell.value, cell.data_type), ('=1+1', 's'))


if __name__ == '__main__':
    unittest.main()
