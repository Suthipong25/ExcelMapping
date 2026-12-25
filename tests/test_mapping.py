"""python -m unittest -v   (real-file tests need the 11/12/2026 .xls files; set JOBMAP_SAMPLES to their folder)"""
import os
import tempfile
import unittest

import openpyxl

from core import by_kind, load, process
from core.mapping import GREEN, RED, YELLOW, build_mapping
from core.readers import ReportError, fix_text
from core.verify import verify

SAMPLES = os.environ.get('JOBMAP_SAMPLES', os.path.expanduser('~/Downloads'))
FILES = ['2026.12.11 summary shipment.xls', '2026.12.11 invoice report.xls', '2026.12.11 receipt report.xls']
HAVE = all(os.path.exists(os.path.join(SAMPLES, f)) for f in FILES)


def ss(job, val, entries=(('IV1', '01/12/2026'),), cust='A', salesman='S', group=''):
    return dict(job=job, val=val, entries=list(entries), cust=cust, salesman=salesman, group=group)


def ir(job, val, inv='IV1', date='01/12/2026', cust='A'):
    return dict(job=job, val=val, inv=inv, date=date, cust=cust)


rr = ir


class Rules(unittest.TestCase):
    def test_colors_and_diff(self):
        m = {x['job']: x for x in build_mapping(
            [ss('J1', 100.0), ss('J2', 100.0), ss('J3', 50.0), ss('J4', None)],
            [ir('J1', 100.0), ir('J2', 60.0), ir('J2', 30.0, inv='IV2')],
            [rr('J1', 100.0), rr('j 2', 90.0), rr('J5', 0.0)])}
        self.assertEqual((m['J1']['fill'], m['J1']['diff']), (GREEN, 0))
        self.assertEqual((m['J2']['fill'], m['J2']['diff'], m['J2']['rev']), (YELLOW, 10.0, [100.0, 90.0, 90.0]))
        self.assertEqual(m['J2']['inv'], 'IV1\nIV2')                    # 'j 2' in RR joins J2 (spaces/case ignored)
        self.assertEqual((m['J3']['fill'], m['J3']['diff']), (RED, 50.0))
        self.assertEqual((m['J4']['fill'], m['J4']['diff']), (None, None))
        self.assertEqual((m['J5']['fill'], m['J5']['diff']), (GREEN, 0.0))  # one document with 0: Diff 0 -> green
        self.assertEqual(list(m), ['J1', 'J2', 'J3', 'J4', 'J5'])        # SS order first, then IR, then RR

    def test_oversea_columns_and_profit(self):
        s = [dict(ss('J1', 100), profit=30, cost=70), dict(ss('J1', 50), profit=-10, cost=60), ss('J2', 5)]
        o = [dict(job='J1', no='DN1', dncn='DN', tax='', voucher='PV1'), dict(job='j1', no='CN2', dncn='CN', tax='', voucher=''),
             dict(job='J9', no='CN3', dncn='CN', tax='T', voucher='')]
        m = {x['job']: x for x in build_mapping(s, [], [], o)}
        self.assertEqual(list(m), ['J1', 'J2'])                             # OVERSEA LIST never adds a row
        self.assertEqual((m['J1']['dncn'], m['J1']['dn_no'], m['J1']['voucher'], m['J1']['tax']), ('DN\nCN', 'DN1\nCN2', 'PV1\n', None))
        self.assertEqual((m['J1']['profit'], m['J2']['profit'], m['J2']['dncn']), (20, None, None))
        self.assertEqual((m['J1']['cost'], m['J2']['cost']), (130, None))

    def test_blank_invoice_lines_and_names(self):
        m = build_mapping([ss('J1', 1.0, entries=[('', '02/12/2026'), ('IV9', '03/12/2026')], cust='Acme  Co', group='G')],
                          [ir('J1', 1.0, inv='IV9', date='04/12/2026', cust='Acme Co')],
                          [rr('J1', 1.0, inv='', date='02/12/2026', cust='ACME CO')])[0]
        self.assertEqual(m['inv'], '\nIV9')                              # one blank line, not counted twice across files
        self.assertEqual(m['date'], '02/12/2026\n03/12/2026 [SS] / 04/12/2026 [IR]')
        self.assertEqual(m['names'], ['Acme  Co', 'ACME CO'])            # spaces collapsed, case kept
        self.assertEqual(m['sales'], 'S')

    def test_fix_text(self):
        self.assertEqual(fix_text('\xe4\xc1\xe8\xe4\xb4\xe9\xc3\xd0\xba\xd8'), 'ไม่ได้ระบุ')
        self.assertEqual(fix_text('plain'), 'plain')

    def test_not_an_xls(self):
        with self.assertRaises(ReportError):
            load(data=b'hello', name='x.xls')


@unittest.skipUnless(HAVE, 'sample .xls files not found in ' + SAMPLES)
class RealFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loaded = by_kind([load(os.path.join(SAMPLES, f)) for f in reversed(FILES)])   # order must not matter
        cls.out = os.path.join(tempfile.mkdtemp(), 'out.xlsx')
        cls.mapping, cls.s = process(cls.loaded, cls.out)

    def test_totals_match_report_footers(self):
        self.assertEqual({k: v['total'] for k, v in self.s['files'].items()},
                         dict(SS=186635536.68, IR=8923474.46, RR=9286932.25))

    def test_counts(self):
        self.assertEqual(self.s['jobs'], 3802)
        self.assertEqual(self.s['color'], dict(green=422, yellow=90, red=3290, none=0))
        self.assertEqual(self.s['by_docs']['SUMMARY SHIPMENT , INVOICE REPORT , RECEIPT REPORT'], 410)
        self.assertEqual(self.s['quality']['ir_rec_mismatch'], [])
        self.assertEqual(len(self.s['quality']['name_mismatch']), 14)

    def test_output_layout(self):
        wb = openpyxl.load_workbook(self.out)
        self.assertEqual(wb.sheetnames[-1], 'Job Mapping')
        ir_ws = wb.worksheets[1]
        info = self.loaded['IR']['info']
        col = info['last_part_col'] + 1
        self.assertEqual(ir_ws.cell(info['header_row'], col).value, 'Total')
        self.assertEqual(ir_ws.cell(info['header_row'] + 1, col).value, '=V3+W3+X3')

    def test_verify_catches_tampering(self):
        wb = openpyxl.load_workbook(self.out)
        ws = wb['Job Mapping']
        h = next(c for c in ws['L'][1:] if c.value)
        h.value = h.value.replace("'!$Y$", "'!$X$")                    # point IR at AmtVat instead of Total
        ws['N3'].fill = openpyxl.styles.PatternFill('solid', fgColor=GREEN)
        bad = os.path.join(os.path.dirname(self.out), 'bad.xlsx')
        wb.save(bad)
        meta = dict(names=wb.sheetnames[:3])
        problems = verify(bad, self.loaded, meta)
        self.assertTrue(any('ยอด IR' in p for p in problems), problems)
        self.assertTrue(any('สีช่อง Diff' in p for p in problems), problems)


if __name__ == '__main__':
    unittest.main()


NOV_RR = os.path.join(SAMPLES, '2026.11_receipt report.xls')


@unittest.skipUnless(os.path.exists(NOV_RR), 'sample ' + NOV_RR + ' not found')
class NoJobRows(unittest.TestCase):
    def test_items_without_job_warn_instead_of_stop(self):
        x = load(NOV_RR)
        self.assertTrue(x['info']['checksum_ok'])          # items with + without Job No = report total
        self.assertEqual(x['info']['net_total'], 187541902.46)
        self.assertEqual(x['info']['detail_total'], 181150549.05)
        self.assertEqual(len(x['info']['warnings']), 1)
        self.assertIn('2,652 รายการไม่มี Job No ยอด 6,391,353.41', x['info']['warnings'][0])
