"""python cli.py <file1.xls> <file2.xls> <file3.xls> <output.xlsx>   (files in any order)"""
import json
import sys

from core import ReportError, by_kind, load, process


def main(argv):
    if len(argv) != 4:
        sys.exit(__doc__)
    try:
        loaded = by_kind([load(p) for p in argv[:3]])
        mapping, summary = process(loaded, argv[3])
    except ReportError as e:
        sys.exit('ERROR: %s' % e)
    s = summary
    print(json.dumps(dict(totals={k: v['total'] for k, v in s['files'].items()}, jobs=s['jobs'], color=s['color'],
                          by_docs=s['by_docs'], follow=s['follow'], warnings=s['warnings']), ensure_ascii=False, indent=1))
    print('OK ->', argv[3])


if __name__ == '__main__':
    main(sys.argv[1:])
