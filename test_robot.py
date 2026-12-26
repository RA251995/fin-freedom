import datetime as dt, json, random, unittest
import alerts
import robot as r

S = json.load(open(r.SETTINGS))
def bars(closes, start=dt.date(2020, 1, 1)):
    out, prev = [], closes[0]
    for k, c in enumerate(closes):
        out.append({"date": (start + dt.timedelta(k)).isoformat(), "open": prev,
                    "high": max(prev, c) * 1.005, "low": min(prev, c) * .995, "close": c})
        prev = c
    return out
def walk(n, seed, drift=.0004):
    g = random.Random(seed); p = [100.]
    for _ in range(n): p.append(p[-1] * (1 + g.gauss(drift, .011)))
    return bars(p)

class T(unittest.TestCase):
    def test_charges_by_hand(self):
        self.assertAlmostEqual(r.charges(100000, "BUY", S), 23.6 + 15 + (3.07 + .1) * 1.18, 4)
        self.assertAlmostEqual(r.charges(100000, "SELL", S), 23.6 + 1 + 23.6 + (3.07 + .1) * 1.18, 4)
    def test_future_prices_never_change_the_past(self):
        b = walk(900, 1); a, _ = r.simulate(b, S, "0", b[599]["date"])
        c = b[:600] + walk(300, 9)[1:]
        for k, x in enumerate(c[600:]): x["date"] = b[600 + k]["date"]
        d, _ = r.simulate(c, S, "0", b[-1]["date"])
        self.assertEqual(a["history"], d["history"][:600])
    def test_money_adds_up_and_never_borrows(self):
        for seed in range(20):
            b = walk(1500, seed); a, _ = r.simulate(b, S, "0", "9")
            cash = S["starting_money_rupees"]
            for t in a["trades"]:
                cash += (1 if t["side"] == "SELL" else -1) * t["shares"] * t["price"] - t["charges"]
                self.assertGreaterEqual(cash, 0)
            self.assertAlmostEqual(cash, a["cash"], 4)
    def test_stop_loss_sells_at_next_close(self):
        b = bars([100 + k * .1 for k in range(260)] + [119, 118])
        s = dict(S, average_days=200, stop_distance_in_typical_days=8)
        a, _ = r.simulate(b, s, "0", "9")
        self.assertEqual(a["trades"][-1]["why"], "stop-loss reached")
        self.assertAlmostEqual(a["trades"][-1]["price"], 118 * .999)
    def test_missed_split_is_repaired_and_crash_is_not(self):
        b = bars([128, 129, 13, 13.1, 130, 129]); f, d = r.repair_splits(b)
        self.assertEqual(d, [b[2]["date"], b[3]["date"]]); self.assertAlmostEqual(f[2]["close"], 130)
        self.assertEqual(r.repair_splits(bars([100, 70, 72, 95]))[1], [])
        self.assertEqual(r.repair_splits(bars([100, 50, 51, 49, 50, 52, 51, 50, 50]))[1], [])
    def test_overall_limit_turns_off_and_sells(self):
        s = dict(S, stop_distance_in_typical_days=60, risk_per_trade_percent=95)
        up = [100 + k * .5 for k in range(260)]
        b = bars(up + [up[-1] * .78] + [up[-1] * .8 * 1.01 ** k for k in range(200)])
        a, _ = r.simulate(b, s, "0", "9")
        self.assertIn("loss limit", a["off"]); self.assertEqual(a["shares"], 0)
        self.assertEqual(a["trades"][-1]["side"], "SELL")
    def test_day_by_day_equals_all_at_once(self):
        b = walk(700, 4); one = r.new_account(S)
        for n in range(300, 701): r.catch_up(one, b[:n], S)
        two = r.new_account(S); r.catch_up(two, b[:300], S); r.catch_up(two, b[:700], S)
        self.assertEqual(one, two); self.assertTrue(one["trades"])
    def test_split_keeps_value(self):
        b = bars([100 + k * .1 for k in range(260)]); a = r.new_account(S)
        r.catch_up(a, b[:250], S); r.catch_up(a, b[:255], S); before = r.worth(a, b[254]["close"])
        self.assertGreater(a["shares"], 0)
        z = [dict(x, **{k: x[k] / 10 for k in ("open", "high", "low", "close")}) for x in b]
        r.catch_up(a, z[:256], S)
        self.assertAlmostEqual(r.worth(a, z[254]["close"]), before, delta=1)
    def test_bad_new_price_trades_nothing(self):
        b = bars([100 + k * .1 for k in range(260)] + [12.6]); a = r.new_account(S)
        r.catch_up(a, b[:260], S); before = json.dumps(a)
        with self.assertRaises(ValueError): r.catch_up(a, b, S)
        self.assertEqual(before, json.dumps(a))
    def test_unfinished_day_ignored(self):
        b = [{"date": "2026-01-05"}, {"date": "2026-01-06"}]
        self.assertEqual(len(r.finished_days(b, dt.datetime(2026, 1, 6, 15, 0, tzinfo=r.IST))), 1)
        self.assertEqual(len(r.finished_days(b, dt.datetime(2026, 1, 6, 16, 5, tzinfo=r.IST))), 2)
    def test_no_new_buys_when_off(self):
        b = walk(900, 2); a = r.new_account(S); a["off"] = "x"
        for i in range(len(b)): r.one_day(a, b, i, S)
        self.assertEqual(a["trades"], [])

def mix_days(n, nifty, gold):
    start = dt.date(2020, 6, 1)
    return [((start + dt.timedelta(k)).isoformat(), {"NIFTYBEES.NS": nifty(k), "GOLDBEES.NS": gold(k)}) for k in range(n)]

class Mix(unittest.TestCase):
    def test_buys_target_next_day_then_resets_each_year(self):
        days = mix_days(500, lambda k: 100 + k * .2, lambda k: 40.)
        a = r.mix_simulate(days, S, "0", "9")
        self.assertEqual({t["date"] for t in a["trades"]}, {"2020-06-02", "2021-01-02"})
        self.assertEqual([t["side"] for t in a["trades"][2:]], ["SELL", "BUY"])
        b = r.mix_simulate(days[:2], S, "0", "9")
        self.assertAlmostEqual(b["held"]["NIFTYBEES.NS"] * days[1][1]["NIFTYBEES.NS"], 50000, delta=500)
        self.assertGreater(b["cash"], 24000)
    def test_loss_limit_sells_once_and_stays_off(self):
        days = mix_days(900, lambda k: 100. if k < 100 else 40., lambda k: 40.)
        a = r.mix_simulate(days, S, "0", "9")
        self.assertIn("loss limit", a["off"]); self.assertEqual(set(a["held"].values()), {0})
        self.assertEqual(len(a["trades"]), 4)
    def test_day_by_day_equals_catch_up_and_split_keeps_value(self):
        days = mix_days(300, lambda k: 100 + k * .1, lambda k: 40.)
        one, two = r.new_mix_account(S), r.new_mix_account(S)
        for n in range(50, 301): r.mix_catch_up(one, days[:n], S)
        r.mix_catch_up(two, days[:50], S); r.mix_catch_up(two, days, S)
        self.assertEqual(one, two)
        w = r.mix_worth(one, days[-1][1])
        split = [(d, dict(c, **{"NIFTYBEES.NS": c["NIFTYBEES.NS"] / 10})) for d, c in days]
        split.append(("2021-12-01", dict(split[-1][1])))
        r.mix_catch_up(one, split, dict(S, mix_cash_interest_yearly_percent=0))
        self.assertAlmostEqual(one["history"][-1][1], w, delta=w * .001)

class Alerts(unittest.TestCase):
    def test_only_trades_and_switches_alert(self):
        days = mix_days(6, lambda k: 100., lambda k: 40.); a = r.new_mix_account(S)
        def step(n):
            old = json.loads(json.dumps(a)); r.mix_catch_up(a, days[:n], S); return alerts.changes(old, a)
        self.assertIsNone(step(1))
        title, text = step(2)
        self.assertEqual(title, "Robot made 2 pretend trades"); self.assertIn("about Rs 49,", text)
        self.assertIsNone(step(3))
        off = dict(a, off="you pressed the stop switch", order="SELL ALL")
        self.assertEqual(alerts.changes(a, off)[0], "Robot switched OFF")
        self.assertIn("sell everything", alerts.changes(a, off)[1])
        self.assertEqual(alerts.changes(off, a)[0], "Robot switched back ON")

unittest.main()
