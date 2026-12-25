"""store.py against a tiny fake PostgREST on 127.0.0.1 (no real Supabase needed)."""
import json
import os
import socket
import sys
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import app
from core import store

JOBS = [dict(job_no='J%d' % i, ref_doc='SUMMARY SHIPMENT', inv_no=None, customer='C', inv_date=None, sales=None,
             ss=1.0, ir=None, rr=None, diff=1.0, color='red', ss_has_inv=False,
             tax=None, voucher=None, dncn=None, dn_no=None, profit=None, cost=None) for i in range(2500)]
SEEN = {}


class Fake(BaseHTTPRequestHandler):
    MAX = 700                                   # server-side max rows below store.PAGE: paging must still get all

    def log_message(self, *a):
        pass

    def reply(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        SEEN.setdefault('keys', set()).add(self.headers['apikey'])
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == '/auth/v1/user':
            if self.headers['Authorization'] == 'Bearer good':
                return self.reply({'email': 'a@corp.com'})
            self.send_response(401)
            self.end_headers()
            return
        if u.path == '/rest/v1/runs':
            return self.reply([{'summary': {'jobs': 2500}, 'xlsx_path': 'x.xlsx'}])
        if u.path == '/rest/v1/run_jobs':
            a, b = map(int, self.headers['Range'].split('-'))
            want = q['select'][0].split(',')                    # like PostgREST: only the selected columns
            return self.reply([{k: r[k] for k in want} for r in JOBS[a:min(b + 1, a + self.MAX)]])
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        body = self.rfile.read(int(self.headers['Content-Length']))
        if self.path.startswith('/storage/v1/object/sign/'):
            return self.reply({'signedURL': '/object/sign/results/x.xlsx?token=t'})
        if self.path.startswith('/storage/v1/object/'):
            SEEN['upload'] = (self.path, self.headers['Content-Type'], body)
            return self.reply({'Key': 'results/x'})
        SEEN['save'] = json.loads(body)
        self.reply(8)


class Store(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.env = {k: os.environ.get(k) for k in ('SUPABASE_URL', 'SUPABASE_SERVICE_KEY')}
        os.environ['SUPABASE_URL'] = 'http://127.0.0.1:%d' % cls.srv.server_port
        os.environ['SUPABASE_SERVICE_KEY'] = 'test-key'

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        for k, v in cls.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_oversea_columns_and_profit_survive_history(self):
        m = dict(job='J1', docs='SUMMARY SHIPMENT', inv=None, cust='C', date=None, sales=None, rev=[1.0, None, None],
                 diff=1.0, color='red', ss_has_inv=False, tax='T1\n', voucher='V1', dncn='DN', dn_no='DN9', profit=0, cost=5)
        row = app.table_rows([m])[0]
        self.assertEqual(len(store.FIELDS), len(row))
        f = dict(name='x.xls', total=1.0)
        store.save(dict(files=dict(SS=f, IR=f, RR=f), jobs=1, color=dict(green=0, yellow=0, red=1)), [row])
        saved = SEEN['save']['jobs'][0]
        self.assertEqual([saved[k] for k in ('tax', 'voucher', 'dncn', 'dn_no', 'profit', 'cost')], ['T1\n', 'V1', 'DN', 'DN9', 0, 5])
        with mock.patch.object(sys.modules[__name__], 'JOBS', [saved]):
            self.assertEqual(store.get_run(7)[1], [row])

    def test_broken_reply_is_a_store_error(self):
        for reply in (b'', b'HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\nabc',
                      b'HTTP/1.1 500 X\r\nContent-Length: 50\r\n\r\nabc'):     # no reply / cut body / cut error body
            with socket.create_server(('127.0.0.1', 0)) as s:
                def once():
                    c = s.accept()[0]
                    c.recv(65536)
                    c.sendall(reply)
                    c.close()
                t = threading.Thread(target=once)
                t.start()
                with mock.patch.dict(os.environ, SUPABASE_URL='http://127.0.0.1:%d' % s.getsockname()[1]):
                    with self.assertRaises(store.StoreError):
                        store.list_runs()
                t.join()

    def test_save_sends_one_transactional_call(self):
        f = dict(name='2026.12.11 summary shipment.xls', total=1.0)
        summary = dict(files=dict(SS=f, IR=dict(f, name='ir.xls'), RR=dict(f, name='rr.xls')), jobs=1,
                       color=dict(green=0, yellow=0, red=1))
        rows = [['J1', 'SUMMARY SHIPMENT', '', 'C', '', '', 1.0, None, None, 1.0, 'red', False]]
        self.assertEqual(store.save(summary, rows, 'x.xlsx'), 8)
        run, jobs = SEEN['save']['run'], SEEN['save']['jobs']
        self.assertEqual((run['report_date'], run['xlsx_path']), ('2026-12-11', 'x.xlsx'))
        self.assertEqual(jobs[0]['seq'], 0)
        self.assertIsNone(jobs[0]['inv_no'])                         # empty text stored as NULL
        self.assertEqual(jobs[0]['color'], 'red')

    def test_get_run_pages_past_server_limit(self):
        summary, rows, path = store.get_run(7)
        self.assertEqual(path, 'x.xlsx')
        self.assertEqual(summary, {'jobs': 2500})
        self.assertEqual(len(rows), 2500)
        self.assertEqual(rows[-1][0], 'J2499')
        self.assertEqual(SEEN['keys'], {'test-key'})

    def test_storage_upload_and_signed_link(self):
        path = store.upload_xlsx(b'PK-data')
        self.assertTrue(path.endswith('.xlsx'))
        self.assertEqual(SEEN['upload'], ('/storage/v1/object/results/' + path, store.XLSX, b'PK-data'))
        url = store.signed_url('x.xlsx', '2026_12_11_merged_job_mapping.xlsx')
        self.assertTrue(url.endswith('/storage/v1/object/sign/results/x.xlsx?token=t&download=2026_12_11_merged_job_mapping.xlsx'))

    def test_login_token_check(self):
        self.assertEqual(store.user_email('good'), 'a@corp.com')
        self.assertIsNone(store.user_email('expired'))
        self.assertIsNone(store.user_email(''))

    def test_rejects_plain_http_remote(self):
        os.environ['SUPABASE_URL'], old = 'http://example.com', os.environ['SUPABASE_URL']
        try:
            with self.assertRaises(store.StoreError):
                store.list_runs()
        finally:
            os.environ['SUPABASE_URL'] = old


class Allowed(unittest.TestCase):
    def test_rules(self):
        old = os.environ.get('ALLOWED_EMAILS')
        try:
            os.environ['ALLOWED_EMAILS'] = '@corp.com, boss@gmail.com'
            self.assertTrue(store.allowed('A@Corp.com'))
            self.assertTrue(store.allowed('boss@gmail.com'))
            self.assertFalse(store.allowed('x@evilcorp.com.hack.io'))
            self.assertFalse(store.allowed('x@notcorp.com'))           # '@corp.com' must not match 'notcorp.com'
            os.environ['ALLOWED_EMAILS'] = ''
            self.assertFalse(store.allowed('a@corp.com'))              # empty list = nobody
        finally:
            os.environ.pop('ALLOWED_EMAILS') if old is None else os.environ.__setitem__('ALLOWED_EMAILS', old)


if __name__ == '__main__':
    unittest.main()
