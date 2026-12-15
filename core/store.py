"""Run history in Supabase, via its REST API (PostgREST) with urllib: no extra dependency.

Config (.env next to app.py, or environment): SUPABASE_URL, SUPABASE_SERVICE_KEY.
The service_role key stays in this server process and is never sent to the browser."""
import json
import os
import re
import urllib.error
import urllib.request
import uuid
from urllib.parse import quote

PAGE = 1000                      # PostgREST default max rows per request
FIELDS = ['job_no', 'ref_doc', 'inv_no', 'customer', 'inv_date', 'sales', 'ss', 'ir', 'rr', 'diff', 'color', 'ss_has_inv']


BUCKET = 'results'
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class StoreError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def load_env(path):
    if not os.path.exists(path):
        return
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))


def configured():
    return bool(os.environ.get('SUPABASE_URL') and os.environ.get('SUPABASE_SERVICE_KEY'))


def base_url():
    return os.environ['SUPABASE_URL'].rstrip('/')


def _req(method, path, body=None, headers=None):
    url = base_url()
    if not url.startswith(('https://', 'http://127.0.0.1', 'http://localhost')):   # http only for local `supabase start`
        raise StoreError('SUPABASE_URL ต้องขึ้นต้นด้วย https://')
    key = os.environ['SUPABASE_SERVICE_KEY']
    h = {'apikey': key, 'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    h.update(headers or {})
    data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
    req = urllib.request.Request(url + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', 'replace')[:300]
        raise StoreError('Supabase ตอบ %d: %s' % (e.code, detail), e.code) from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise StoreError('ติดต่อ Supabase ไม่ได้: %s' % getattr(e, 'reason', e)) from e
    return json.loads(raw) if raw else None


def report_date(ss_name):
    m = re.search(r'(\d{4})[._-](\d{2})[._-](\d{2})', ss_name)
    return '%s-%s-%s' % m.groups() if m else None


def previous_yellow():
    """Job No that were yellow (amounts not matching) in the latest saved run."""
    last = _req('GET', '/rest/v1/runs?select=id&order=id.desc&limit=1')
    if not last:
        return set(), None
    rid = last[0]['id']
    rows = _req('GET', '/rest/v1/run_jobs?select=job_no&run_id=eq.%d&color=eq.yellow' % rid)
    return {r['job_no'] for r in rows}, rid


def save(summary, rows, xlsx_path=None):
    """rows = app table rows ([job, docs, inv, cust, date, sales, ss, ir, rr, diff, color, ss_has_inv]). Returns run id."""
    f = summary['files']
    run = dict(report_date=report_date(f['SS']['name']), ss_file=f['SS']['name'], ir_file=f['IR']['name'],
               rr_file=f['RR']['name'], ss_total=f['SS']['total'], ir_total=f['IR']['total'], rr_total=f['RR']['total'],
               jobs=summary['jobs'], green=summary['color']['green'], yellow=summary['color']['yellow'],
               red=summary['color']['red'], summary=summary, xlsx_path=xlsx_path)
    jobs = [dict(zip(FIELDS, [r[0], r[1], r[2] or None, r[3] or None, r[4] or None, r[5] or None] + r[6:12]), seq=i)
            for i, r in enumerate(rows)]
    return _req('POST', '/rest/v1/rpc/save_run', dict(run=run, jobs=jobs))


def list_runs(limit=50):
    return _req('GET', '/rest/v1/runs?select=id,created_at,report_date,ss_file,ss_total,ir_total,rr_total,jobs,green,yellow,red,xlsx_path'
                       '&order=id.desc&limit=%d' % limit)


def get_run(run_id):
    """-> (summary, rows in app table shape, xlsx_path)."""
    found = _req('GET', '/rest/v1/runs?select=summary,xlsx_path&id=eq.%d' % run_id)
    if not found:
        raise StoreError('ไม่พบรอบที่ %d' % run_id)
    rows, start = [], 0
    while True:
        part = _req('GET', '/rest/v1/run_jobs?select=%s&run_id=eq.%d&order=seq' % (','.join(FIELDS), run_id),
                    headers={'Range-Unit': 'items', 'Range': '%d-%d' % (start, start + PAGE - 1)})
        rows += [[r['job_no'], r['ref_doc'], r['inv_no'] or '', r['customer'] or '', r['inv_date'] or '', r['sales'] or '',
                  r['ss'], r['ir'], r['rr'], r['diff'], r['color'], r['ss_has_inv']] for r in part]
        if not part:                               # stop on an empty page: the server's max-rows may be below PAGE
            break
        start += len(part)
    return found[0]['summary'], rows, found[0]['xlsx_path']


def get_xlsx_path(run_id):
    found = _req('GET', '/rest/v1/runs?select=xlsx_path,ss_file&id=eq.%d' % run_id)
    if not found:
        raise StoreError('ไม่พบรอบที่ %d' % run_id)
    return found[0]['xlsx_path'], found[0]['ss_file']


# ----------------------------------------------------------------------------- storage (private bucket)
def upload_xlsx(data):
    path = uuid.uuid4().hex + '.xlsx'
    _req('POST', '/storage/v1/object/%s/%s' % (BUCKET, path), data, {'Content-Type': XLSX})
    return path


def delete_object(path):
    _req('DELETE', '/storage/v1/object/%s/%s' % (BUCKET, path))


def signed_url(path, filename, seconds=300):
    r = _req('POST', '/storage/v1/object/sign/%s/%s' % (BUCKET, path), {'expiresIn': seconds})
    return base_url() + '/storage/v1' + r['signedURL'] + '&download=' + quote(filename)


# ----------------------------------------------------------------------------- login (Supabase Auth)
def user_email(token):
    """Email of the signed-in user behind an access token; None if the token is missing, wrong or expired."""
    if not token:
        return None
    try:
        u = _req('GET', '/auth/v1/user', headers={'Authorization': 'Bearer ' + token})
    except StoreError as e:
        if e.code in (401, 403):
            return None
        raise
    return (u or {}).get('email')


def allowed(email):
    """ALLOWED_EMAILS: comma list of addresses and/or '@company.com' domains. Empty list = nobody."""
    e = (email or '').lower()
    rules = [x.strip().lower() for x in os.environ.get('ALLOWED_EMAILS', '').split(',') if x.strip()]
    return bool(e) and any(e == r or (r.startswith('@') and e.endswith(r)) for r in rules)
