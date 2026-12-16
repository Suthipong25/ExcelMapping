"""Job Mapping core: process(uploads) -> summary, mapping rows, verified .xlsx."""
from .mapping import build_mapping, summarize
from .readers import DOC_NAME, ReportError, load
from .verify import verify
from .writer import write


def by_kind(loaded_list):
    """List of readers.load() results -> {'SS','IR','RR'} (+ optional 'OS'); each kind at most once."""
    out = {}
    for x in loaded_list:
        if x['kind'] in out:
            raise ReportError('อัปโหลด %s มา 2 ไฟล์: %s และ %s' % (DOC_NAME[x['kind']], out[x['kind']]['name'], x['name']))
        out[x['kind']] = x
    missing = [DOC_NAME[k] for k in ('SS', 'IR', 'RR') if k not in out]
    if missing:
        raise ReportError('ยังขาดไฟล์: ' + ', '.join(missing))
    return out


def process(loaded, out_path):
    """loaded = by_kind(...). Writes out_path and verifies it; raises ReportError if verification fails."""
    mapping = build_mapping(loaded['SS']['rows'], loaded['IR']['rows'], loaded['RR']['rows'],
                            loaded['OS']['rows'] if 'OS' in loaded else ())
    meta = write(loaded, mapping, out_path)
    problems = verify(out_path, loaded, meta)
    if problems:
        raise ReportError('ตรวจไฟล์ผลลัพธ์ไม่ผ่าน: ' + ' | '.join(problems[:5]))
    return mapping, summarize(mapping, loaded)
