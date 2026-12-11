"""把欧委会公布的两份 Excel 转成本工具内置的 cbam_data.json。

用法：python tools/build_data.py 默认值.xlsx 基准值.xlsx cbam_data.json
- 默认值：DG TAXUD "Default values definitive period"（IR 2025/2621 经 IR 2026/1740 更正，2026-08-06 版）
- 基准值：DG TAXUD "CBAM Benchmarks"（IR 2025/2620，2026-02-06 版）
两份 Excel 都只是参考件，法律效力以欧盟公报上的实施条例为准。
"""
import json, re, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from xlsx_read import read

COUNTRIES = {
    'China': 'CN', 'Hong Kong': 'HK', 'Taiwan': 'TW', 'Viet Nam': 'VN', 'Thailand': 'TH',
    'Malaysia': 'MY', 'Indonesia': 'ID', 'India': 'IN', 'Cambodia': 'KH', 'Türkiye': 'TR',
    'Korea, Republic of (South Korea': 'KR', 'Japan': 'JP', 'Mexico': 'MX',
    '_Other Countries and Territorie': 'OTHER',
}


def sector_of(code):
    """按 CN 编码前缀判断行业（Excel 里各表的行业标题写法不统一，不靠它）。"""
    c = code.replace(' ', '')
    if c.startswith(('2507', '2523')):
        return 'cement'
    if c.startswith(('2808', '2814', '2834', '3102', '3105')):
        return 'fertilisers'
    if c.startswith('2804'):
        return 'hydrogen'
    if c.startswith('2716'):
        return 'electricity'
    if c.startswith('76'):
        return 'aluminium'
    if c.startswith(('2601', '72', '73')):
        return 'iron_steel'
    return ''


def num(x):
    x = (x or '').strip().replace(',', '.')
    try:
        return round(float(x), 6)
    except ValueError:
        return None


def dv_sheet(rows):
    out = []
    for r in rows:
        r = (r + [''] * 6)[:6]
        code = r[0].strip()
        if not code or not re.match(r'^\d', code):
            continue
        out.append({'code': code.replace(' ', ''), 'desc': r[1].strip(), 'sector': sector_of(code),
                    'direct': num(r[2]), 'indirect': num(r[3]), 'total': num(r[4]),
                    'route': r[5].strip(), 'see_below': r[2].strip().lower() == 'see below'})
    return out


def bm_sheet(rows):
    out, cur = {}, None
    for r in rows:
        r = (r + [''] * 6)[:6]
        c = r[0].strip()
        if c and not re.match(r'^\d', c):
            continue
        if c:
            cur = c.replace(' ', '')
            out[cur] = {'desc': r[1].strip(), 'sector': sector_of(cur), 'A': [], 'B': []}
        if cur is None:
            continue
        a, b = num(r[2]), num(r[4])
        if a is not None:
            out[cur]['A'].append([a, r[3].strip()])
        if b is not None:
            out[cur]['B'].append([b, r[5].strip()])
    return out


def main(dv_path, bm_path, out_path):
    dv, bm = read(dv_path), read(bm_path)
    data = {
        'source': {
            'default_values': 'Commission Implementing Regulation (EU) 2025/2621, Annex I/IV, as corrected by (EU) 2026/1740; DG TAXUD Excel "DV correcting act_final update_06.08"',
            'benchmarks': 'Commission Implementing Regulation (EU) 2025/2620, Annex point 5; DG TAXUD Excel "CBAM Benchmarks_20260206"',
            'note': 'Excel files are informative only; legally binding values are those published in the Official Journal.',
        },
        'countries': {iso: dv_sheet(dv[name]) for name, iso in COUNTRIES.items()},
        'precursors_other': dv_sheet(dv['Annex IV']),
        'benchmarks': bm_sheet(bm['Benchmarks']),
    }
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print({k: len(v) for k, v in data['countries'].items()}, 'benchmarks', len(data['benchmarks']))


if __name__ == '__main__':
    main(*sys.argv[1:4])
