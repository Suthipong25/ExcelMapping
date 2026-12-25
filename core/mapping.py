"""Job Mapping rows (Skill.md 3.1-3.7, values per DESIGN.md 2) + the follow-up summary shown in the app."""
import collections
import math

from .readers import DOC_NAME, isnum, jkey, nkey

GREEN, YELLOW, RED = '92D050', 'FFFF00', 'FF5050'
COLOR = {GREEN: 'green', YELLOW: 'yellow', RED: 'red', None: 'none'}


def build_mapping(ss_rows, ir_rows, rr_rows, os_rows=()):
    S, I, R = (collections.OrderedDict() for _ in range(3))
    for x in ss_rows: S.setdefault(jkey(x['job']), []).append(x)
    for x in ir_rows: I.setdefault(jkey(x['job']), []).append(x)
    for x in rr_rows: R.setdefault(jkey(x['job']), []).append(x)
    O = {}                                                    # OVERSEA LIST: extra columns only, never a row of its own
    for x in os_rows: O.setdefault(jkey(x['job']), []).append(x)
    order = list(S) + [k for k in I if k not in S] + [k for k in R if k not in S and k not in I]
    out = []
    for k in order:
        s, i, r = S.get(k, []), I.get(k, []), R.get(k, [])
        job = (s or i or r)[0]['job']
        docs = [DOC_NAME[t] for t, v in (('SS', s), ('IR', i), ('RR', r)) if v]

        # ---- invoices + dates (positional, Skill.md 3.3)
        entries, by_inv = [], {}

        def add_dated(inv, date, src):
            if inv:
                e = by_inv.get(inv)
                if e is None:
                    e = dict(inv=inv, dates=collections.OrderedDict())
                    by_inv[inv] = e
                    entries.append(e)
                if date:
                    e['dates'].setdefault(date, []).append(src)

        for x in s:
            for inv, date in x['entries']:
                if inv:
                    add_dated(inv, date, 'SS')
                elif date:                                    # date without invoice no -> keep an empty-inv line
                    entries.append(dict(inv='', dates=collections.OrderedDict([(date, ['SS'])])))
        for x in i:
            add_dated(x['inv'], x['date'], 'IR')
        blank_rr = collections.Counter(x['date'] for x in r if not x['inv'] and x['date'])
        for x in r:
            if x['inv']:
                add_dated(x['inv'], x['date'], 'RR')
        for date, need in blank_rr.items():                   # blank-inv lines: max count seen in any one file
            have = sum(1 for e in entries if not e['inv'] and date in e['dates'])
            for _ in range(need - have):
                entries.append(dict(inv='', dates=collections.OrderedDict([(date, ['RR'])])))
            for e in entries:
                if not e['inv'] and date in e['dates'] and 'RR' not in e['dates'][date]:
                    e['dates'][date].append('RR')

        def fmt_dates(e):
            ds = list(e['dates'].items())
            if not ds:
                return ''
            if len(ds) == 1:
                return ds[0][0]
            return ' / '.join('%s [%s]' % (d, '+'.join(src)) for d, src in ds)

        inv_cell = '\n'.join(e['inv'] for e in entries)
        date_cell = '\n'.join(fmt_dates(e) for e in entries)

        # ---- customer (distinct names, SS -> IR -> RR)
        names = collections.OrderedDict()
        for x in s + i + r:
            if x['cust']:
                names.setdefault(nkey(x['cust']), x['cust'])

        # ---- sales
        salesman = next((x['salesman'] for x in s if x['salesman']), '')
        group = next((x['group'] for x in s if x['group']), '')

        # ---- values: SS Revenue / IR Total / RR Total
        vals = [[x['val'] for x in rows if isnum(x['val'])] for rows in (s, i, r)]
        rev = [round(math.fsum(v), 2) if v else None for v in vals]
        present = [v for v in rev if v is not None]
        o = O.get(k, [])

        def lines(f):                                       # one line per OVERSEA LIST row, so the 4 columns line up
            v = '\n'.join(x[f] for x in o)
            return v if v.strip() else None
        def ss_sum(f):
            v = [x[f] for x in s if isnum(x.get(f))]
            return round(math.fsum(v), 2) if v else None
        if len(present) >= 2:
            diff = round(max(present) - min(present), 2)
            fill = GREEN if diff == 0 else YELLOW
        elif len(present) == 1:
            diff = present[0]
            fill = GREEN if round(diff, 2) == 0 else RED   # one document with 0: nothing to follow up
        else:
            diff, fill = None, None
        out.append(dict(
            job=job, docs=' , '.join(docs), inv=inv_cell if inv_cell.strip() else None,
            date=date_cell if date_cell.strip() else None,
            cust='\n'.join(names.values()) or None, names=list(names.values()),
            sales=salesman or group or None, sales_from_group=bool(s) and not salesman and bool(group),
            rev=rev, n=len(present), diff=diff, fill=fill, color=COLOR[fill],
            in_doc=[bool(s), bool(i), bool(r)],
            blank_inv=dict(SS=sum(1 for x in s for inv, d in x['entries'] if not inv and d),
                           RR=sum(1 for x in r if not x['inv'] and x['date'])),
            ss_has_inv=any(inv for x in s for inv, _ in x['entries']),
            tax=lines('tax'), voucher=lines('voucher'), dncn=lines('dncn'), dn_no=lines('no'),
            cost=ss_sum('cost'), profit=ss_sum('profit'),
        ))
    return out


def _sum(xs):
    return round(math.fsum(xs), 2)


def summarize(mapping, loaded):
    """Numbers for the summary screen (DESIGN.md 5 / 5.1). `loaded` = {'SS': load(...), 'IR': ..., 'RR': ...}."""
    M = mapping
    color = collections.Counter(m['color'] for m in M)
    by_docs = collections.Counter(m['docs'] for m in M)
    ss, ir, rr = (lambda m: m['in_doc'][0]), (lambda m: m['in_doc'][1]), (lambda m: m['in_doc'][2])

    def v(m, t):
        return m['rev'][t] or 0.0

    ir_ne_rr = [dict(job=m['job'], cust=m['names'][0] if m['names'] else '', ir=m['rev'][1], rr=m['rev'][2],
                     diff=round(m['rev'][1] - m['rev'][2], 2))
                for m in M if m['rev'][1] is not None and m['rev'][2] is not None and abs(m['rev'][1] - m['rev'][2]) > 0.005]
    rr_no_ir = [m for m in M if rr(m) and not ir(m)]
    ir_no_rr = [m for m in M if ir(m) and not rr(m)]
    yellow = [m for m in M if m['color'] == 'yellow']
    ss_no_inv = [m for m in M if ss(m) and not m['ss_has_inv']]
    ss_inv_not_ir = [m for m in M if ss(m) and m['ss_has_inv'] and not ir(m)]
    n_ss = sum(1 for m in M if ss(m))

    ir_rows = loaded['IR']['rows']
    rec_bad = [dict(row=x['row'], job=x['job'], inv=x['inv'])
               for x in ir_rows
               if all(isnum(x[k]) or x[k] is None for k in ('val', 'vat', 'wh', 'rec')) and isnum(x['rec'])
               and abs((x['val'] or 0) + (x['vat'] or 0) - (x['wh'] or 0) - x['rec']) > 0.005]

    sales = collections.OrderedDict()
    for m in M:
        if not ss(m):
            continue
        key = m['sales'] or '(ไม่มีชื่อ)'
        g = sales.setdefault(key, dict(sales=key, jobs=0, yellow=0, diff=0.0, ss_only=0, ss_only_amt=0.0))
        g['jobs'] += 1
        if m['color'] == 'yellow':
            g['yellow'] += 1
            g['diff'] += m['diff']
        if m['docs'] == DOC_NAME['SS']:
            g['ss_only'] += 1
            g['ss_only_amt'] += v(m, 0)
    by_sales = sorted(sales.values(), key=lambda g: (-g['diff'], -g['ss_only_amt']))
    for g in by_sales:
        g['diff'], g['ss_only_amt'] = round(g['diff'], 2), round(g['ss_only_amt'], 2)

    return dict(
        files={k: dict(name=loaded[k]['name'], rows=len(loaded[k]['rows']),
                       jobs=len({jkey(x['job']) for x in loaded[k]['rows']}),
                       total=loaded[k]['info']['detail_total'], report_total=loaded[k]['info']['net_total'],
                       checksum_ok=loaded[k]['info']['checksum_ok']) for k in ('SS', 'IR', 'RR')},
        jobs=len(M), color=dict(green=color['green'], yellow=color['yellow'], red=color['red'], none=color['none']),
        by_docs=dict(by_docs),
        follow=dict(
            ir_ne_rr=dict(count=len(ir_ne_rr), amount=_sum(abs(x['diff']) for x in ir_ne_rr)),
            rr_no_ir=dict(count=len(rr_no_ir), amount=_sum(v(m, 2) for m in rr_no_ir)),
            ir_no_rr=dict(count=len(ir_no_rr), amount=_sum(v(m, 1) for m in ir_no_rr)),
            yellow=dict(count=len(yellow), amount=_sum(m['diff'] for m in yellow)),
            ss_no_inv=dict(count=len(ss_no_inv), amount=_sum(v(m, 0) for m in ss_no_inv),
                           zero=sum(1 for m in ss_no_inv if v(m, 0) == 0)),
        ),
        coverage=dict(ss=n_ss, ir=sum(1 for m in M if ss(m) and ir(m)), rr=sum(1 for m in M if ss(m) and rr(m)),
                      ss_inv_not_ir=len(ss_inv_not_ir), ss_inv_not_ir_amount=_sum(v(m, 0) for m in ss_inv_not_ir)),
        top_diff=[dict(job=m['job'], cust=m['names'][0] if m['names'] else '', sales=m['sales'] or '',
                       rev=m['rev'], diff=m['diff'])
                  for m in sorted(yellow, key=lambda m: -m['diff'])[:5]],
        ir_ne_rr=ir_ne_rr,
        quality=dict(
            name_mismatch=[dict(job=m['job'], names=m['names']) for m in M if len(m['names']) > 1],
            blank_inv_ss=sum(m['blank_inv']['SS'] for m in M),
            blank_inv_rr=sum(m['blank_inv']['RR'] for m in M),
            sales_blank=sum(1 for m in M if ss(m) and not m['sales']),
            sales_from_group=[m['job'] for m in M if m['sales_from_group']],
            ir_rec_mismatch=rec_bad,
        ),
        by_sales=by_sales,
        warnings=[w for k in ('SS', 'IR', 'RR', 'OS') if k in loaded for w in loaded[k]['info']['warnings']],
    )
