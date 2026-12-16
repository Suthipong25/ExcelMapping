"""Job Mapping web API.

Local:   python app.py            -> http://127.0.0.1:8765 (serves public/index.html too)
Vercel:  api/index.py re-exports Handler; public/ is served as static files.

Stateless: /api/process gets all 3 files in one request, so any server instance can answer it."""
import gzip
import io
import json
import mimetypes
import os
import re
import sys
import tempfile
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from core import ReportError, by_kind, load, process, store

ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(ROOT, 'public')
store.load_env(os.path.join(ROOT, '.env'))
ON_VERCEL = bool(os.environ.get('VERCEL'))
LOGIN = ON_VERCEL or os.environ.get('REQUIRE_LOGIN') == '1'
MAX_BODY = 4_400_000 if ON_VERCEL else 50 * 1024 * 1024        # Vercel rejects request bodies over 4.5 MB
STATIC_TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',   # Windows registry
                '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml'}                    # can map .js wrongly
MAX_RAW = 50 * 1024 * 1024    # size after un-gzipping (the page gzips uploads to fit Vercel's 4.5 MB limit)
LOCAL_OUT = os.path.join(tempfile.gettempdir(), 'jobmapping_result.xlsx')   # download without Supabase (local only)


def file_info(x):
    i = x['info']
    return dict(kind=x['kind'], name=x['name'], rows=len(x['rows']), jobs=len({r['job'] for r in x['rows']}),
                total=i['detail_total'], report_total=i['net_total'])


def out_name(ss_name):
    m = re.search(r'(\d{4})[._-](\d{2})[._-](\d{2})', ss_name)
    return ('%s_%s_%s_merged_job_mapping.xlsx' % m.groups()) if m else 'merged_job_mapping.xlsx'


def table_rows(mapping):
    return [[m['job'], m['docs'], m['inv'] or '', m['cust'] or '', m['date'] or '', m['sales'] or '',
             m['rev'][0], m['rev'][1], m['rev'][2], m['diff'], m['color'], m['ss_has_inv'],
             m['tax'] or '', m['voucher'] or '', m['dncn'] or '', m['dn_no'] or '', m['profit']] for m in mapping]


def ungzip(body, flag):
    """Upload sent with X-Gzip: 1 -> original bytes. gzip checks its CRC, so a damaged upload fails here."""
    if flag != '1':
        return body
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(body)) as g:
            raw = g.read(MAX_RAW + 1)               # bounded read: a tiny "zip bomb" cannot fill memory
    except (OSError, EOFError) as e:
        raise ReportError('ไฟล์ที่ส่งมาเสียหายระหว่างทาง ลองส่งใหม่อีกครั้ง') from e
    if len(raw) > MAX_RAW:
        raise ReportError('ไฟล์รวมกันใหญ่เกิน %d MB' % (MAX_RAW // 1024 // 1024))
    return raw


def split_upload(body, header):
    """Body = the files back to back; X-Files header = url-encoded JSON [{name, size}, ...]."""
    try:
        parts = json.loads(unquote(header or ''))
        sizes = [int(p['size']) for p in parts]
    except (ValueError, KeyError, TypeError) as e:
        raise ReportError('ข้อมูลไฟล์ที่ส่งมาไม่ครบ') from e
    if len(parts) not in (3, 4) or sum(sizes) != len(body) or min(sizes) <= 0:
        raise ReportError('ต้องส่งไฟล์มา 3 ไฟล์ (หรือ 4 ไฟล์ถ้ามี OVERSEA LIST) พร้อมกัน')
    out, pos = [], 0
    for p, n in zip(parts, sizes):
        out.append((os.path.basename(str(p['name'])), body[pos:pos + n]))
        pos += n
    return out


def run_process(files):
    """Read + map + write + verify; save to Supabase (history + .xlsx) when configured."""
    loaded = by_kind([load(data=data, name=name) for name, data in files])
    fd, out = tempfile.mkstemp(suffix='.xlsx')
    os.close(fd)
    try:
        mapping, summary = process(loaded, out)
        rows = table_rows(mapping)
        res = dict(summary=summary, rows=rows, out_name=out_name(loaded['SS']['name']),
                   run_id=None, download=None, store_error=None)
        if not store.configured():
            os.replace(out, LOCAL_OUT)
            res['download'] = '/api/download?name=' + res['out_name']
            return res
        with open(out, 'rb') as f:
            data = f.read()
        path = None
        try:                                    # history is extra: on failure the user still sees the result
            prev, prev_id = store.previous_yellow()
            summary['carried'] = sorted(prev & {r[0] for r in rows if r[10] == 'yellow'})
            summary['prev_run'] = prev_id
            path = store.upload_xlsx(data)
            res['run_id'] = store.save(summary, rows, path)
            res['download'] = '/api/runs/%d/download' % res['run_id']
        except store.StoreError as e:
            res['store_error'] = str(e)
            if path:                            # file is in Storage but the run row is not: link to it directly
                try:                            # shortcut: that object is never cleaned up; delete by hand if it matters
                    res['download'] = store.signed_url(path, res['out_name'], 3600)
                except store.StoreError:
                    pass
            if not res['download'] and not ON_VERCEL:   # local: serve the file from disk instead
                os.replace(out, LOCAL_OUT)
                res['download'] = '/api/download?name=' + res['out_name']
        return res
    finally:
        if os.path.exists(out):
            os.remove(out)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, ctype, filename=None):
        with open(path, 'rb') as f:
            body = f.read()
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        if filename:
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''%s" % filename)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path):
        """Built React app (npm --prefix web run build -> public/)."""
        full = os.path.realpath(os.path.join(PUBLIC, 'index.html' if path == '/' else path.lstrip('/')))
        if not os.path.isfile(os.path.join(PUBLIC, 'index.html')):
            return self.send_json(dict(error='ยังไม่ได้ build หน้าเว็บ: npm --prefix web ci && npm --prefix web run build'), 500)
        if not full.startswith(os.path.realpath(PUBLIC) + os.sep) or not os.path.isfile(full):
            return self.send_json(dict(error='not found'), 404)
        ext = os.path.splitext(full)[1]
        return self.send_file(full, STATIC_TYPES.get(ext) or mimetypes.guess_type(full)[0] or 'application/octet-stream')

    def authorized(self):
        """True if the request may continue; otherwise the 401/403 reply is already sent."""
        if not LOGIN:
            return True
        if not store.configured():
            self.send_json(dict(error='ต้องตั้งค่า SUPABASE_URL และ SUPABASE_SERVICE_KEY ก่อนใช้งาน'), 500)
            return False
        auth = self.headers.get('Authorization') or ''
        email = store.user_email(auth[7:] if auth.startswith('Bearer ') else '')
        if not email:
            self.send_json(dict(error='กรุณาเข้าสู่ระบบ', login=True), 401)
            return False
        if not store.allowed(email):
            self.send_json(dict(error='บัญชี %s ไม่มีสิทธิ์ใช้แอพนี้' % email, login=True), 403)
            return False
        return True

    def route(self, method):
        path = urlparse(self.path).path.rstrip('/') or '/'
        if method == 'GET' and not path.startswith('/api/') and not ON_VERCEL:   # Vercel serves public/ itself
            return self.send_static(path)
        if method == 'GET' and path == '/api/config':
            ok = LOGIN and store.configured()
            return self.send_json(dict(history=store.configured(), login=LOGIN, max_body=MAX_BODY,
                                       supabase_url=store.base_url() if ok else None,
                                       anon_key=os.environ.get('SUPABASE_ANON_KEY') if ok else None))  # public by design
        if not path.startswith('/api/'):
            return self.send_json(dict(error='not found'), 404)
        if not self.authorized():
            return
        if method == 'POST' and path in ('/api/file', '/api/process'):
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > MAX_BODY:
                return self.send_json(dict(error='ไฟล์ว่าง หรือรวมกันใหญ่เกิน %.1f MB' % (MAX_BODY / 1e6)), 413)
            body = ungzip(self.rfile.read(n), self.headers.get('X-Gzip'))
            if path == '/api/file':             # check one file and tell the page what it is; nothing is kept
                name = os.path.basename(unquote(self.headers.get('X-Filename') or 'upload.xls'))
                return self.send_json(file_info(load(data=body, name=name)))
            return self.send_json(run_process(split_upload(body, self.headers.get('X-Files'))))
        if method == 'GET' and path == '/api/download' and not ON_VERCEL:
            if not os.path.exists(LOCAL_OUT):
                return self.send_json(dict(error='ยังไม่มีไฟล์ผลลัพธ์ กดประมวลผลก่อน'), 404)
            name = re.sub(r'[^\w.-]', '_', (parse_qs(urlparse(self.path).query).get('name') or ['merged_job_mapping.xlsx'])[0])
            return self.send_file(LOCAL_OUT, store.XLSX, name)
        m = re.fullmatch(r'/api/runs(?:/(\d+)(/download)?)?', path)
        if method == 'GET' and m:
            if not store.configured():
                return self.send_json(dict(error='ยังไม่ได้ตั้งค่า Supabase'), 400)
            if not m.group(1):
                return self.send_json(dict(runs=store.list_runs()))
            rid = int(m.group(1))
            if m.group(2):                      # short-lived signed link to the private .xlsx
                xpath, ss_file = store.get_xlsx_path(rid)
                if not xpath:
                    return self.send_json(dict(error='รอบนี้ไม่มีไฟล์ .xlsx เก็บไว้'), 404)
                return self.send_json(dict(url=store.signed_url(xpath, out_name(ss_file))))
            summary, rows, xpath = store.get_run(rid)
            return self.send_json(dict(summary=summary, rows=rows, run_id=rid,
                                       out_name=out_name(summary['files']['SS']['name']),
                                       download='/api/runs/%d/download' % rid if xpath else None))
        self.send_json(dict(error='not found'), 404)

    def handle_method(self, method):
        try:
            self.route(method)
        except ReportError as e:
            self.send_json(dict(error=str(e)), 400)
        except store.StoreError as e:
            self.send_json(dict(error=str(e)), 502)
        except Exception as e:  # unexpected: show the message, keep the server running
            traceback.print_exc()
            self.send_json(dict(error='เกิดข้อผิดพลาดที่ไม่คาดไว้: %s' % e), 500)

    def do_GET(self):
        self.handle_method('GET')

    def do_POST(self):
        self.handle_method('POST')


def main():
    port = int(os.environ.get('PORT', 8765))
    ThreadingHTTPServer.allow_reuse_address = False   # on Windows, True lets a 2nd server share the port silently
    try:
        srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    except OSError:
        sys.exit('พอร์ต %d ถูกใช้อยู่ (มีแอพเปิดค้างอยู่แล้ว?) ปิดตัวเก่าก่อน หรือใช้พอร์ตอื่น: $env:PORT=8766' % port)
    url = 'http://127.0.0.1:%d' % port
    print('Job Mapping running at', url, '(Ctrl+C to stop)')
    if '--no-browser' not in sys.argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
