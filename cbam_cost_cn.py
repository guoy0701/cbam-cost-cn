#!/usr/bin/env python3
"""cbam-cost-cn：欧盟碳边境调节机制（CBAM）出口小厂测算——按默认值要多付多少、做实测值不值。

只用 Python 3.8+ 标准库。数据来自欧委会公布的默认值（IR 2025/2621，经 IR 2026/1740 更正）
和 CBAM 基准值（IR 2025/2620），见 cbam_data.json 和 README。
"""
import argparse
import csv
import json
import os
import sys

__version__ = '0.1.0'

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(HERE, 'cbam_data.json')

# 默认值加价（IR 2025/2621 第 4 条）：水泥、钢铁、铝、氢 2026 10%、2027 20%、2028 起 30%；化肥一律 1%
MARKUP = {2026: 0.10, 2027: 0.20}
MARKUP_LATER = 0.30
MARKUP_FERT = 0.01
# CBAM 系数（ETS 指令第 10a(1a) 条；欧委会第 4 号指南表 2-1）
CBAM_FACTOR = {2026: 0.975, 2027: 0.95, 2028: 0.90, 2029: 0.775, 2030: 0.515,
               2031: 0.39, 2032: 0.265, 2033: 0.14}
# 已公布的 2026 年季度证书价（欧元/吨 CO2e）。Q4 价预计 2027-01-04 公布。
PRICES_2026 = {'Q1': 75.36, 'Q2': 75.28, 'Q3': 82.32}
DE_MINIMIS_T = 50  # 进口商全年 CBAM 货物净重合计（不含电力、氢）

SECTOR_CN = {'iron_steel': '钢铁', 'aluminium': '铝', 'cement': '水泥', 'fertilisers': '化肥',
             'hydrogen': '氢', 'electricity': '电力', '': '未知'}
ROUTE_CN = {
    'A': '灰熟料/灰水泥', 'B': '白熟料/白水泥',
    'C': '碳钢·高炉-转炉（长流程）', 'D': '碳钢·直接还原铁-电炉', 'E': '碳钢·废钢-电炉（短流程）',
    'F': '低合金钢·高炉-转炉', 'G': '低合金钢·直接还原铁-电炉', 'H': '低合金钢·废钢-电炉',
    'J': '高合金钢（电炉）', 'K': '原铝（电解铝）', 'L': '再生铝（废铝重熔）',
}
COUNTRY_CN = {'CN': '中国', 'HK': '中国香港', 'TW': '中国台湾', 'VN': '越南', 'TH': '泰国', 'MY': '马来西亚',
              'ID': '印度尼西亚', 'IN': '印度', 'KH': '柬埔寨', 'TR': '土耳其', 'KR': '韩国', 'JP': '日本',
              'MX': '墨西哥', 'OTHER': '其他国家和地区（兜底值）'}


class CbamError(Exception):
    pass


_DATA = None


def data():
    global _DATA
    if _DATA is None:
        with open(DATA_PATH, encoding='utf-8') as f:
            _DATA = json.load(f)
    return _DATA


def norm_cn(code):
    c = ''.join(ch for ch in str(code) if ch.isdigit())
    if len(c) < 4:
        raise CbamError('CN 编码至少 4 位：%r' % code)
    return c


def markup(sector, year):
    if sector == 'electricity':
        return 0.0
    if sector == 'fertilisers':
        return MARKUP_FERT
    if year < 2026:
        raise CbamError('正式期从 2026 年开始，年份要 ≥ 2026')
    return MARKUP.get(year, MARKUP_LATER)


def cbam_factor(year):
    if year < 2026:
        raise CbamError('正式期从 2026 年开始，年份要 ≥ 2026')
    return CBAM_FACTOR.get(year, 0.0)


def find_dv(cn, country='CN'):
    """在某国默认值表里找最长前缀匹配的一行。返回 (行, 候选10位行列表)。"""
    country = country.upper()
    table = data()['countries'].get(country)
    if table is None:
        raise CbamError('内置数据没有国家 %s；可用：%s' % (country, ', '.join(data()['countries'])))
    best = None
    for row in table:
        code = row['code']
        if row['see_below']:
            continue
        if cn.startswith(code) and (best is None or len(code) > len(best['code'])):
            best = row
    longer = [r for r in table if len(r['code']) > len(cn) and r['code'].startswith(cn) and not r['see_below']]
    if longer and (best is None or len(best['code']) <= len(cn)):
        # 用户给的码不够细（如 8 位码下面还有 10 位 TARIC 码，值不同）
        vals = {(r['direct'], r['total'], r['route']) for r in longer}
        if len(vals) > 1:
            return None, longer
    if best is None and longer:
        return longer[0], longer
    if best is None:
        raise CbamError('%s 的默认值表里没有 %s：可能不是 CBAM 货物（钢铁 72/73 章部分、铝 76 章部分、水泥、化肥、氢、电力）'
                        % (COUNTRY_CN.get(country, country), cn))
    return best, []


def _route_letters(tag):
    return [t for t in tag.replace('(', ' ').replace(')', ' ').split() if t.isalpha()]


def _year_tag(tag):
    if '(1)' in tag:
        return 1
    if '(2)' in tag:
        return 2
    return 0


def find_bm(cn8, routes, year):
    """按 8 位 CN、生产路线和年份从 B 栏挑 CBAM 基准值。返回 (值, 标签, 说明)。"""
    bm = data()['benchmarks'].get(cn8[:8])
    if bm is None:
        raise CbamError('基准值表没有 %s（基准值按 8 位 CN 编码给出，请给 8 位码）' % cn8[:8])
    cands = list(bm['B'])
    want_yt = 1 if year <= 2027 else 2
    if any(_year_tag(t) for _, t in cands):
        cands = [c for c in cands if _year_tag(c[1]) in (0, want_yt)]
    lettered = [c for c in cands if _route_letters(c[1])]
    if len(cands) == 1:
        return cands[0][0], cands[0][1], ''
    if lettered:
        for r in routes:
            for v, t in lettered:
                if r in _route_letters(t):
                    return v, t, ''
        v, t = lettered[0]
        return v, t, '没有匹配到路线 %s，按第一个可选值 %s 算，请用 --route 指定' % ('/'.join(routes) or '（未给）', t)
    v, t = cands[0]
    return v, t, '有多个基准值，按第一个算'


def emissions_scope(sector):
    """钢铁、铝、氢只算直接排放；水泥、化肥算直接+间接（CBAM 条例附件 II）。"""
    return 'direct' if sector in ('iron_steel', 'aluminium', 'hydrogen') else 'total'


def default_price(year):
    if year == 2026:
        vals = list(PRICES_2026.values())
        return round(sum(vals) / len(vals), 2), '2026 年已公布 Q1～Q3 季度价的平均（Q4 价 2027-01-04 公布）'
    return PRICES_2026['Q3'], '%d 年价格未知，暂按最近公布的 2026 Q3 价，请用 --price 改' % year


def quote(cn, tons=1.0, year=2026, country='CN', price=None, actual=None, route=None,
          carbon_paid=0.0, fob=None, bm_override=None):
    """测算一种货。返回 dict，金额单位欧元。"""
    cn = norm_cn(cn)
    if len(cn) < 8:
        raise CbamError('请给 8 位 CN 编码（基准值按 8 位给出）：%s' % cn)
    dv, longer = find_dv(cn, country)
    if dv is None:
        opts = '；'.join('%s %s 默认值 %s' % (r['code'], r['desc'][:40], r['total']) for r in longer)
        raise CbamError('%s 下面按 10 位 TARIC 码分了不同默认值，请给 10 位码：%s' % (cn, opts))
    sector = dv['sector']
    scope = emissions_scope(sector)
    dv_val = dv['direct'] if scope == 'direct' else dv['total']
    if dv_val is None:
        raise CbamError('%s 的默认值是空的（N/A），本工具算不了' % dv['code'])
    mu = markup(sector, year)
    fac = cbam_factor(year)
    dv_routes = [r for r in _route_letters(dv['route'])]
    bm_d, bm_d_tag, warn_d = find_bm(cn, dv_routes, year)
    if price is None:
        price, price_note = default_price(year)
    else:
        price_note = '用户给定'
    see_default = dv_val * (1 + mu)
    faa_default = fac * bm_d
    net_default = max(0.0, see_default - faa_default)
    cost_default_t = max(0.0, net_default * price - carbon_paid)
    desc = dv['desc']
    bmrow = data()['benchmarks'].get(cn[:8])
    if bmrow and len(desc) < 20:
        desc = bmrow['desc']
    res = {
        'cn': cn, 'dv_code': dv['code'], 'desc': desc, 'country': country.upper(), 'sector': sector,
        'year': year, 'tons': tons, 'price': price, 'price_note': price_note, 'scope': scope,
        'dv': dv_val, 'markup': mu, 'cbam_factor': fac, 'dv_route': dv['route'],
        'default': {'see': see_default, 'bm': bm_d, 'bm_tag': bm_d_tag, 'faa': faa_default,
                    'net': net_default, 'cost_per_t': cost_default_t, 'cost': cost_default_t * tons,
                    'certs': net_default * tons, 'warn': warn_d},
        'carbon_paid': carbon_paid, 'fob': fob, 'actual': None,
    }
    if actual is not None:
        routes = [route.upper()] if route else dv_routes
        if bm_override is not None:
            bm_a, bm_a_tag, warn_a = bm_override, '用户给定', ''
        else:
            bm_a, bm_a_tag, warn_a = find_bm(cn, routes, year)
        faa_a = fac * bm_a
        net_a = max(0.0, actual - faa_a)
        cost_a_t = max(0.0, net_a * price - carbon_paid)
        res['actual'] = {'see': actual, 'bm': bm_a, 'bm_tag': bm_a_tag, 'faa': faa_a, 'net': net_a,
                         'cost_per_t': cost_a_t, 'cost': cost_a_t * tons, 'certs': net_a * tons,
                         'saving_per_t': cost_default_t - cost_a_t,
                         'saving': (cost_default_t - cost_a_t) * tons, 'warn': warn_a,
                         'route': routes[0] if routes else ''}
    return res


def precursor_estimate(own, items, year, country='CN', apply_markup=False):
    """计入排放 = 本厂直接排放 own + Σ（前体耗量比 × 前体值）。

    items 是 [(cn, 耗量比, 实际值或 None)]；没给实际值的前体用该国默认值表里的值
    （按 emissions_scope 取 direct 或 total）。返回 (合计值, 明细列表)。
    """
    if own is None:
        raise CbamError('用 --precursor 时必须同时给 --own（本厂加工环节直接排放 tCO2e/吨货）')
    total = float(own)
    details = []
    for cn, ratio, actual in items:
        cn = norm_cn(cn)
        if actual is not None:
            value, source = float(actual), '实际值'
        else:
            row, _ = find_dv(cn, country)
            scope = emissions_scope(row['sector'])
            value = row['direct'] if scope == 'direct' else row['total']
            if value is None:
                raise CbamError('%s 的默认值是空的（N/A），本工具算不了' % row['code'])
            source = '默认值'
            if apply_markup:
                mu = markup(row['sector'], year)
                value = value * (1 + mu)
                source = '默认值+加价'
        total += float(ratio) * value
        details.append({'cn': cn, 'ratio': float(ratio), 'value': value, 'source': source})
    return total, details


def breakeven(res, report_cost_cny, fx):
    """做一次实测+核查要多少吨才回本。"""
    a = res['actual']
    if a is None:
        raise CbamError('算回本吨数要给 --actual（估计的实际排放强度）')
    cost_eur = report_cost_cny / fx
    if a['saving_per_t'] <= 0:
        return cost_eur, None
    return cost_eur, cost_eur / a['saving_per_t']


# ---------- 输出 ----------

def _route_name(tag):
    ls = _route_letters(tag)
    yt = _year_tag(tag)
    s = '、'.join(ROUTE_CN.get(x, x) for x in ls) or '不分路线'
    if yt:
        s += '（%s 年适用）' % ('2026-27' if yt == 1 else '2028-30')
    return s


def fmt_quote(r):
    d = r['default']
    L = []
    L.append('货物：%s（默认值表行 %s）%s' % (r['cn'], r['dv_code'], r['desc'][:90]))
    L.append('原产地：%s　行业：%s　年份：%d　吨数：%g' % (COUNTRY_CN.get(r['country'], r['country']),
                                                SECTOR_CN.get(r['sector'], r['sector']), r['year'], r['tons']))
    L.append('证书价：%.2f 欧元/吨 CO2e（%s）' % (r['price'], r['price_note']))
    L.append('计入排放：%s' % ('只算直接排放（钢铁/铝/氢）' if r['scope'] == 'direct' else '直接+间接排放（水泥/化肥）'))
    L.append('')
    L.append('【用默认值】')
    L.append('  默认值 %.3f × (1+%d%% 加价) = %.3f tCO2e/吨' % (r['dv'], round(r['markup'] * 100), d['see']))
    L.append('  扣免费配额调整：CBAM 系数 %.1f%% × 基准值 %.3f（%s）= %.3f' % (
        r['cbam_factor'] * 100, d['bm'], _route_name(d['bm_tag']), d['faa']))
    L.append('  每吨要交证书 %.3f 张 → 每吨 %.0f 欧元；%g 吨合计 %.0f 欧元（%.1f 张证书）' % (
        d['net'], d['cost_per_t'], r['tons'], d['cost'], d['certs']))
    if r['fob']:
        L.append('  约占离岸价 %.1f%%（离岸价 %g 欧元/吨）' % (d['cost_per_t'] / r['fob'] * 100, r['fob']))
    if d['warn']:
        L.append('  ⚠ ' + d['warn'])
    a = r['actual']
    if a:
        L.append('')
        L.append('【用实测值（须经认可核查机构核查）】')
        L.append('  实际排放强度 %.3f tCO2e/吨；扣 %.1f%% × 基准值 %.3f（%s）= %.3f' % (
            a['see'], r['cbam_factor'] * 100, a['bm'], _route_name(a['bm_tag']), a['faa']))
        L.append('  每吨要交证书 %.3f 张 → 每吨 %.0f 欧元；%g 吨合计 %.0f 欧元' % (
            a['net'], a['cost_per_t'], r['tons'], a['cost']))
        L.append('  比默认值每吨少 %.0f 欧元，%g 吨少 %.0f 欧元' % (a['saving_per_t'], r['tons'], a['saving']))
        if a['warn']:
            L.append('  ⚠ ' + a['warn'])
        if a['route'] and a['route'] not in _route_letters(r['dv_route']) and r['dv_route']:
            L.append('  ⚠ 你的路线（%s）和默认值假定的路线（%s）不同：电炉短流程排放低，但能扣的基准值也低得多，'
                     '两边都要按同一路线算' % (ROUTE_CN.get(a['route'], a['route']), _route_name(r['dv_route'])))
    if r['carbon_paid']:
        L.append('')
        L.append('  已扣原产地已付碳价 %g 欧元/吨（要有缴费证明，免费配额部分不算）' % r['carbon_paid'])
    if r['tons'] <= DE_MINIMIS_T:
        L.append('')
        L.append('  提示：进口商全年所有 CBAM 货物（不含电力、氢）净重合计不超过 50 吨的，当年整体豁免；'
                 '超过 50 吨就全部计入。这里的 %g 吨只是你这一单，要看进口商全年合计。' % r['tons'])
    return '\n'.join(L)


def _v(x):
    return 'N/A' if x is None else '%.3f' % x


def fmt_lookup(cn, country, year):
    cn = norm_cn(cn)
    dv, longer = find_dv(cn, country)
    L = []
    rows = [dv] if dv else []
    rows += [x for x in longer if x is not dv]
    for row in rows:
        scope = emissions_scope(row['sector'])
        L.append('%s %s' % (row['code'], row['desc'][:100]))
        L.append('  行业：%s　默认值（%s）：直接 %s / 间接 %s / 合计 %s tCO2e/吨　默认路线：%s' % (
            SECTOR_CN.get(row['sector'], ''), COUNTRY_CN.get(country.upper(), country),
            _v(row['direct']), _v(row['indirect']), _v(row['total']), _route_name(row['route']) if row['route'] else '—'))
        base = row['direct'] if scope == 'direct' else row['total']
        if base is not None:
            mus = [(y, markup(row['sector'], y)) for y in (2026, 2027, 2028)]
            L.append('  含加价：' + '，'.join('%d 年 %.3f' % (y, base * (1 + m)) for y, m in mus))
    if len(cn) >= 8:
        bm = data()['benchmarks'].get(cn[:8])
        if bm:
            L.append('基准值（B 栏，用默认值或买来的前体没有核查报告时用）：' +
                     '；'.join('%.3f %s' % (v, _route_name(t)) for v, t in bm['B']))
            L.append('基准值（A 栏，只算本工序、用实测值时再加前体）：' +
                     '；'.join('%.3f %s' % (v, _route_name(t)) for v, t in bm['A']))
    else:
        L.append('（给 8 位 CN 编码可以同时查基准值）')
    return '\n'.join(L)


def fmt_breakeven(r, report_cost_cny, fx, years):
    cost_eur, tons = breakeven(r, report_cost_cny, fx)
    a = r['actual']
    L = ['实测+核查费用 %g 元 ≈ %.0f 欧元（汇率 %g）' % (report_cost_cny, cost_eur, fx),
         '%d 年：默认值每吨 %.0f 欧元，实测每吨 %.0f 欧元，每吨省 %.0f 欧元' % (
             r['year'], r['default']['cost_per_t'], a['cost_per_t'], a['saving_per_t'])]
    if tons is None:
        L.append('结论：实测值不比默认值低，做实测不省钱（可能是路线不同、能扣的基准值更低），先别做')
    else:
        L.append('回本吨数：%.1f 吨/年（出口到欧盟的这类货一年超过这个数，做实测就划算）' % tons)
        if years:
            L.append('之后几年（默认值加价、免费配额递减）：')
            for y in years:
                ry = quote(r['cn'], r['tons'], y, r['country'], None if r['price_note'] != '用户给定' else r['price'],
                           a['see'], a['route'] or None, r['carbon_paid'])
                s = ry['actual']['saving_per_t']
                L.append('  %d 年：默认值每吨 %.0f、实测每吨 %.0f，每吨省 %.0f 欧元，回本 %s 吨' % (
                    y, ry['default']['cost_per_t'], ry['actual']['cost_per_t'], s,
                    ('%.1f' % (cost_eur / s)) if s > 0 else '—'))
    L.append('说明：核查报告每年都要做；进口商自己核算的“实际值”没有核查报告不能用于申报。')
    return '\n'.join(L)


REPLY = """收到欧盟进口商的 CBAM 数据问卷，先按这张单子准备（数据都是你自己工厂的，别把别人的报告拿来用）：

一、先回答进口商的三个问题
  1. 这批货的 8 位 CN 编码、原产国、净重（吨）——进口商全年合计不超过 50 吨就整体豁免，可以先问他全年进口量
  2. 你是用默认值还是给实测值——先用本工具 calc 和 breakeven 算一算差多少钱、多少吨回本
  3. 有没有在原产地付过碳价——全国碳市场的免费配额部分不算“已付碳价”，只有实际花钱买的、有缴费凭证的才算

二、如果给实测值，要准备（对应欧委会 CBAM 第 3 号指南和运营方通讯模板）
  - 装置：名称、地址、联系人、UN/LOCODE、经纬度
  - 报告期（2026 年进口的货，报告期就是 2026 年）
  - 生产路线（高炉-转炉 / 废钢-电炉 / 原铝 / 再生铝 等）和本工序的边界
  - 本货物的直接排放强度 tCO2e/吨（水泥、化肥还要间接排放）
  - 外购前体（粗钢、钢坯、盘条、原铝……）的来源、用量、每吨排放；上游没核查报告的，按前体默认值算；多家供应商按用量加权平均，拿不到报告的部分用默认值
  - 经欧盟认可核查机构出具的核查报告（2026 年起实测值必须核查；没有核查的实际值，进口商只能退回用默认值）

三、不建议的做法
  - 拿“行业平均”“网上的值”冒充实测值：申报被查出来，罚款和补缴都落在进口商头上，下一单就没了
  - 为了数字好看把电炉短流程和长流程混着报：路线变了，能扣的基准值也跟着变（废钢电炉碳钢只有零点零几）

四、时间
  - 2027-02-01 起欧盟开卖 CBAM 证书；2027-09-30 前进口商交 2026 年度申报并清缴证书
  - 2027 年起每季度末账户里要有当年已进口货物所需证书的 50%
  - 默认值加价：2026 年 10%、2027 年 20%、2028 年起 30%（化肥 1%）
  - 免费配额调整（CBAM 系数）：2026 年 97.5%、2027 年 95%、2028 年 90%、2029 年 77.5%、2030 年 51.5%、2034 年归零
"""


def cmd_batch(path, year, price, out):
    rows = []
    with open(path, encoding='utf-8-sig', newline='') as f:
        for i, row in enumerate(csv.DictReader(f), 2):
            row = {k.strip(): (v or '').strip() for k, v in row.items() if k}
            try:
                r = quote(row['cn'], float(row.get('tons') or 1), int(row.get('year') or year),
                          row.get('country') or 'CN', price,
                          float(row['actual']) if row.get('actual') else None,
                          row.get('route') or None, float(row.get('carbon_paid') or 0),
                          float(row['fob']) if row.get('fob') else None)
                rows.append((row, r, ''))
            except (CbamError, ValueError, KeyError) as e:
                rows.append((row, None, '第 %d 行：%s' % (i, e)))
    w = csv.writer(out)
    w.writerow(['cn', 'country', 'year', 'tons', 'price', 'default_see', 'default_bm', 'default_cost_per_t',
                'default_cost', 'actual_see', 'actual_bm', 'actual_cost_per_t', 'actual_cost', 'saving', 'error'])
    tot_d = tot_a = 0.0
    for row, r, err in rows:
        if r is None:
            w.writerow([row.get('cn', '')] + [''] * 13 + [err])
            continue
        d, a = r['default'], r['actual']
        tot_d += d['cost']
        tot_a += a['cost'] if a else d['cost']
        w.writerow([r['cn'], r['country'], r['year'], r['tons'], r['price'], '%.3f' % d['see'], d['bm'],
                    '%.2f' % d['cost_per_t'], '%.2f' % d['cost'],
                    a and '%.3f' % a['see'] or '', a and a['bm'] or '', a and '%.2f' % a['cost_per_t'] or '',
                    a and '%.2f' % a['cost'] or '', a and '%.2f' % a['saving'] or '', ''])
    return tot_d, tot_a, [e for _, _, e in rows if e]


def fmt_precursor_summary(own, details, total, markup_total=None):
    parts = ['本厂 %g' % own]
    for d in details:
        v = '%s × %g × %.3f（%s）' % (d['cn'], d['ratio'], d['value'], d['source'])
        parts.append(v)
    L = ['计入排放（前体按默认值叠加）：%s = %.3f tCO2e/吨货' % (' + '.join(parts), total)]
    if markup_total is not None:
        L.append('前体默认值要不要加价，商务部问答和欧委会第 4 号指南都没写明；按加价算约 %.3f（加 --precursor-markup）'
                 % markup_total)
    return '\n'.join(L)


def main(argv=None):
    p = argparse.ArgumentParser(prog='cbam_cost_cn', description='欧盟 CBAM 出口测算：默认值要多付多少、实测值值不值')
    p.add_argument('--version', action='version', version=__version__)
    sub = p.add_subparsers(dest='cmd')

    s = sub.add_parser('lookup', help='查某个 CN 编码的默认值和基准值')
    s.add_argument('cn')
    s.add_argument('--country', default='CN')
    s.add_argument('--year', type=int, default=2026)

    def common(s):
        s.add_argument('--cn', required=True, help='8 位 CN 编码，如 73181582')
        s.add_argument('--tons', type=float, default=1.0, help='出口吨数（净重）')
        s.add_argument('--year', type=int, default=2026, help='进口年份')
        s.add_argument('--country', default='CN', help='原产国代码：CN VN TH MY ID IN KH TR KR JP MX HK TW OTHER')
        s.add_argument('--price', type=float, help='证书价，欧元/吨 CO2e')
        s.add_argument('--actual', type=float, help='估计/核查的实际排放强度 tCO2e/吨货')
        s.add_argument('--route', help='你的生产路线：C D E F G H J K L A B（见 routes 命令）')
        s.add_argument('--bm', type=float, help='直接给基准值（按 A 栏+前体自己算好的）')
        s.add_argument('--carbon-paid', type=float, default=0.0, help='原产地已付碳价，欧元/吨货')
        s.add_argument('--fob', type=float, help='离岸价，欧元/吨，用来算占比')
        s.add_argument('--own', type=float,
                       help='本厂加工环节直接排放 tCO2e/吨货（配合 --precursor 叠加前体）')
        s.add_argument('--precursor', action='append',
                       help='外购前体 CN:耗量比[:实际值]，如 72139110:1.1 或 72139110:1.1:2.0；'
                            '不给实际值就用该国默认值，可给多次')
        s.add_argument('--precursor-markup', action='store_true',
                       help='没给实际值的前体默认值也按当年加价比例加价')

    s = sub.add_parser('calc', help='算一种货按默认值和实测值各要多少钱')
    common(s)
    s = sub.add_parser('breakeven', help='做实测+核查要出口多少吨才回本')
    common(s)
    s.add_argument('--report-cost', type=float, default=30000, help='实测+核查费用，人民币元（默认 3 万）')
    s.add_argument('--fx', type=float, default=8.0, help='欧元兑人民币汇率（默认 8.0，请改成当天的）')
    s.add_argument('--years', default='2027,2028', help='再看哪几年，逗号分隔')

    s = sub.add_parser('batch', help='按 CSV 批量算（列：cn,tons,country,year,actual,route,carbon_paid,fob）')
    s.add_argument('csv')
    s.add_argument('--year', type=int, default=2026)
    s.add_argument('--price', type=float)
    s.add_argument('--out', help='结果 CSV，不给就打印')

    sub.add_parser('reply', help='回进口商 CBAM 数据问卷的准备清单')
    sub.add_parser('routes', help='生产路线代号说明')
    sub.add_parser('prices', help='已公布的证书价、加价和 CBAM 系数')
    sub.add_parser('sources', help='数据出处')

    def parse_precursor(specs):
        items = []
        for sp in specs:
            parts = sp.split(':')
            if len(parts) not in (2, 3):
                raise CbamError('--precursor 格式是 CN:耗量比[:实际值]，如 72139110:1.1；收到 %r' % sp)
            cn = parts[0].strip()
            if len(''.join(ch for ch in cn if ch.isdigit())) < 4:
                raise CbamError('前体 CN 编码至少 4 位：%r' % cn)
            try:
                ratio = float(parts[1])
            except ValueError:
                raise CbamError('--precursor 的耗量比要是数字：%r' % sp)
            actual = None
            if len(parts) == 3 and parts[2].strip():
                try:
                    actual = float(parts[2])
                except ValueError:
                    raise CbamError('--precursor 的实际值要是数字：%r' % sp)
            items.append((cn, ratio, actual))
        return items

    a = p.parse_args(argv)
    try:
        precursor_specs = getattr(a, 'precursor', None) if getattr(a, 'cmd', None) in ('calc', 'breakeven') else None
        precursor_items = parse_precursor(precursor_specs) if precursor_specs else None
        actual_eff = getattr(a, 'actual', None)
        pre_details = None
        if precursor_items is not None:
            if actual_eff is not None:
                raise CbamError('--precursor（前体按默认值叠加）和 --actual（直接给实际排放强度）只能二选一')
            if a.own is None:
                raise CbamError('用 --precursor 时必须同时给 --own（本厂加工环节直接排放 tCO2e/吨货）')
            actual_eff, pre_details = precursor_estimate(a.own, precursor_items, a.year, a.country,
                                                         a.precursor_markup)
            markup_total = None
            if any(d['source'] == '默认值' for d in pre_details):
                mt, _ = precursor_estimate(a.own, precursor_items, a.year, a.country, True)
                markup_total = mt
        if a.cmd == 'lookup':
            print(fmt_lookup(a.cn, a.country, a.year))
        elif a.cmd == 'calc':
            print(fmt_quote(quote(a.cn, a.tons, a.year, a.country, a.price, actual_eff, a.route,
                                  a.carbon_paid, a.fob, a.bm)))
            if pre_details is not None:
                print(fmt_precursor_summary(a.own, pre_details, actual_eff, markup_total))
        elif a.cmd == 'breakeven':
            r = quote(a.cn, a.tons, a.year, a.country, a.price, actual_eff, a.route, a.carbon_paid, a.fob, a.bm)
            years = [int(x) for x in a.years.split(',') if x.strip()] if a.years else []
            if pre_details is not None:
                print(fmt_precursor_summary(a.own, pre_details, actual_eff, markup_total))
            print(fmt_quote(r))
            print()
            print(fmt_breakeven(r, a.report_cost, a.fx, years))
        elif a.cmd == 'batch':
            out = open(a.out, 'w', encoding='utf-8-sig', newline='') if a.out else sys.stdout
            tot_d, tot_a, errs = cmd_batch(a.csv, a.year, a.price, out)
            if a.out:
                out.close()
            print('合计：全按默认值 %.0f 欧元；有实测值的按实测算 %.0f 欧元' % (tot_d, tot_a), file=sys.stderr)
            for e in errs:
                print('⚠ ' + e, file=sys.stderr)
        elif a.cmd == 'reply':
            print(REPLY)
        elif a.cmd == 'routes':
            for k, v in ROUTE_CN.items():
                print('(%s) %s' % (k, v))
            print('(1) 2026-27 年适用的值　(2) 2028-30 年适用的值')
        elif a.cmd == 'prices':
            print('2026 年季度证书价（欧元/吨 CO2e）：' + '，'.join('%s %.2f' % kv for kv in PRICES_2026.items()) +
                  '；Q4 预计 2027-01-04 公布；2027 年起改为按周平均')
            print('默认值加价：2026 年 10%，2027 年 20%，2028 年起 30%；化肥 1%；电力不加')
            print('CBAM 系数：' + '，'.join('%d 年 %.1f%%' % (y, f * 100) for y, f in CBAM_FACTOR.items()) +
                  '，2034 年起 0')
            print('豁免：进口商全年 CBAM 货物净重合计 ≤ 50 吨（不含电力、氢）')
        elif a.cmd == 'sources':
            for k, v in data()['source'].items():
                print('%s: %s' % (k, v))
        else:
            p.print_help()
            return 1
    except CbamError as e:
        print('错误：%s' % e, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
