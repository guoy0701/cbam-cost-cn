import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import cbam_cost_cn as c  # noqa: E402

EX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'examples', 'orders.csv')


class TestData(unittest.TestCase):
    def test_china_bolt_default(self):
        dv, _ = c.find_dv('73181582', 'CN')
        self.assertEqual(dv['code'], '731815')
        self.assertAlmostEqual(dv['direct'], 6.375)
        self.assertEqual(dv['route'], '(C)')

    def test_china_slab_default(self):
        dv, _ = c.find_dv('72071210', 'CN')
        self.assertAlmostEqual(dv['direct'], 3.169)

    def test_benchmark_routes(self):
        v, t, w = c.find_bm('73181582', ['C'], 2026)
        self.assertEqual((v, t, w), (1.364, '(C)', ''))
        v, t, _ = c.find_bm('73181582', ['E'], 2026)
        self.assertAlmostEqual(v, 0.066)

    def test_benchmark_year_split(self):
        v, t, _ = c.find_bm('72271000', ['C', 'F'], 2026)
        self.assertEqual((v, t), (1.613, '(F)(1)'))
        v, t, _ = c.find_bm('72271000', ['C', 'F'], 2028)
        self.assertEqual((v, t), (1.446, '(F)(2)'))

    def test_taric_split_needs_10_digits(self):
        with self.assertRaises(c.CbamError):
            c.quote('25231000', 1, 2026)
        r = c.quote('2523100090', 1, 2026)
        self.assertAlmostEqual(r['dv'], 1.39)  # 灰熟料算直接+间接

    def test_not_cbam_good(self):
        with self.assertRaises(c.CbamError):
            c.find_dv('84713000', 'CN')


class TestMath(unittest.TestCase):
    def test_default_cost_2026(self):
        r = c.quote('73181582', 1, 2026, price=80)
        d = r['default']
        self.assertAlmostEqual(d['see'], 6.375 * 1.1)
        self.assertAlmostEqual(d['faa'], 0.975 * 1.364)
        self.assertAlmostEqual(d['cost_per_t'], (6.375 * 1.1 - 0.975 * 1.364) * 80)

    def test_markup_schedule(self):
        self.assertEqual(c.markup('iron_steel', 2026), 0.10)
        self.assertEqual(c.markup('aluminium', 2027), 0.20)
        self.assertEqual(c.markup('cement', 2030), 0.30)
        self.assertEqual(c.markup('fertilisers', 2028), 0.01)

    def test_cbam_factor(self):
        self.assertEqual(c.cbam_factor(2026), 0.975)
        self.assertEqual(c.cbam_factor(2030), 0.515)
        self.assertEqual(c.cbam_factor(2034), 0.0)
        with self.assertRaises(c.CbamError):
            c.cbam_factor(2025)

    def test_actual_and_breakeven(self):
        r = c.quote('73181582', 100, 2026, price=80, actual=2.3, route='C')
        a = r['actual']
        self.assertAlmostEqual(a['net'], 2.3 - 0.975 * 1.364)
        cost_eur, tons = c.breakeven(r, 40000, 8.0)
        self.assertAlmostEqual(cost_eur, 5000)
        self.assertAlmostEqual(tons, 5000 / a['saving_per_t'])

    def test_no_negative_certificates(self):
        r = c.quote('73181582', 1, 2026, price=80, actual=0.5, route='C')
        self.assertEqual(r['actual']['net'], 0.0)

    def test_aluminium_direct_only(self):
        r = c.quote('76011010', 1, 2026, price=80)
        self.assertEqual(r['scope'], 'direct')
        self.assertAlmostEqual(r['dv'], 3.0)

    def test_carbon_paid_floor(self):
        r = c.quote('73181582', 1, 2026, price=80, carbon_paid=10000)
        self.assertEqual(r['default']['cost_per_t'], 0.0)

    def test_short_code_rejected(self):
        with self.assertRaises(c.CbamError):
            c.quote('7318', 1, 2026)


class TestPrecursor(unittest.TestCase):
    def test_estimate_default_value(self):
        total, details = c.precursor_estimate(0.1, [('72139110', 1.1, None)], 2026)
        self.assertAlmostEqual(total, 0.1 + 1.1 * 3.169)
        self.assertEqual(len(details), 1)
        self.assertEqual(details[0]['source'], '默认值')
        self.assertAlmostEqual(details[0]['value'], 3.169)

    def test_estimate_actual_value(self):
        total, details = c.precursor_estimate(0.1, [('72139110', 1.1, 2.0)], 2026)
        self.assertAlmostEqual(total, 0.1 + 1.1 * 2.0)
        self.assertEqual(details[0]['source'], '实际值')

    def test_estimate_markup(self):
        total, details = c.precursor_estimate(0.1, [('72139110', 1.1, None)], 2026, apply_markup=True)
        self.assertAlmostEqual(total, 0.1 + 1.1 * 3.169 * 1.1)
        self.assertEqual(details[0]['source'], '默认值+加价')

    def test_estimate_bad_cn(self):
        with self.assertRaises(c.CbamError):
            c.precursor_estimate(0.1, [('73', 1.1, None)], 2026)
        with self.assertRaises(c.CbamError):
            c.precursor_estimate(0.1, [('84713000', 1.1, None)], 2026)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        so, se = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = out, err
        try:
            code = c.main(list(args))
        finally:
            sys.stdout, sys.stderr = so, se
        return code, out.getvalue(), err.getvalue()

    def test_calc(self):
        code, out, _ = self.run_cli('calc', '--cn', '73181582', '--tons', '120', '--price', '80')
        self.assertEqual(code, 0)
        self.assertIn('每吨要交证书 5.683', out)

    def test_breakeven(self):
        code, out, _ = self.run_cli('breakeven', '--cn', '73181582', '--actual', '2.3', '--route', 'C')
        self.assertEqual(code, 0)
        self.assertIn('回本吨数', out)

    def test_batch(self):
        code, out, err = self.run_cli('batch', EX, '--price', '80')
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 6)
        self.assertIn('合计', err)

    def test_lookup_and_misc(self):
        for args in (('lookup', '73181582'), ('reply',), ('routes',), ('prices',), ('sources',)):
            code, out, _ = self.run_cli(*args)
            self.assertEqual(code, 0, args)
            self.assertTrue(out.strip())

    def test_precursor_conflicts_with_actual(self):
        code, _, err = self.run_cli('calc', '--cn', '73181582', '--own', '0.1',
                                    '--precursor', '72139110:1.1', '--actual', '2.3')
        self.assertEqual(code, 2)
        self.assertIn('只能二选一', err)

    def test_precursor_breakeven(self):
        code, out, err = self.run_cli('breakeven', '--cn', '73181582', '--own', '0.1',
                                      '--precursor', '72139110:1.1', '--route', 'C')
        self.assertEqual(code, 0, err)
        self.assertIn('前体按默认值叠加', out)
        self.assertIn('回本吨数', out)

    def test_precursor_summary_line(self):
        code, out, _ = self.run_cli('calc', '--cn', '73181582', '--own', '0.1',
                                    '--precursor', '72139110:1.1')
        self.assertEqual(code, 0)
        self.assertIn('计入排放（前体按默认值叠加）：本厂 0.1 + 72139110 × 1.1 × 3.169（默认值） = 3.586 tCO2e/吨货',
                      out)
        self.assertIn('加 --precursor-markup', out)

    def test_bad_code(self):
        code, _, err = self.run_cli('calc', '--cn', '84713000')
        self.assertEqual(code, 2)
        self.assertIn('不是 CBAM 货物', err)


if __name__ == '__main__':
    unittest.main()
