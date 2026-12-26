"""How the settings were chosen and checked. Rules fixed before any price was seen:
 * settings are chosen ONLY on prices up to 2018-12-31
 * the pick is the best yearly return divided by worst drop
 * 2019 onward is the held-back period, scored for the pick alone
"""
import itertools, json, sys
import robot as r

CUT = "2018-12-31"
s = r.load(r.SETTINGS)
def show(name, h):
    x = r.score(h, s["starting_money_rupees"])
    print("%-22s %s..%s end %8.0f total %+7.1f%% yearly %+5.1f%% worst %6.1f%% (%s)" % (
        name, x["from"], x["to"], x["end"], x["total"]*100, x["yearly"]*100, x["worst_drop"]*100, x["worst_drop_date"]))
    return x
def both(bars, cfg, a, b):
    acc, days = r.simulate(bars, cfg, a, b)
    show("robot", acc["history"]); show("buy and hold", r.buy_and_hold(bars, days, cfg))
    t = r.closed_trades(acc)
    held = sum(1 for d in acc["history"])
    print("   finished trades %d, winners %d, charges Rs %.0f, off: %s, still holding %d" % (
        len(t), sum(x > 0 for x in t), sum(x["charges"] for x in acc["trades"]), acc["off"], acc["shares"]))
    return acc
bars = r.fetch_prices(s["symbol"])
print(s["symbol"], len(bars), bars[0]["date"], bars[-1]["date"], "odd days:", r.suspicious_days(bars))
begin = bars[200]["date"]
best = None
print("\nTUNING PERIOD")
for n, m in itertools.product((50, 100, 150, 200), (5, 8, 12)):
    cfg = dict(s, average_days=n, stop_distance_in_typical_days=m)
    acc, _ = r.simulate(bars, cfg, begin, CUT)
    x = show("average %d stop %d" % (n, m), acc["history"])
    if acc["off"]: print("     ", acc["off"])
    q = x["yearly"] / max(-x["worst_drop"], .01)
    if best is None or q > best[0]: best = (q, cfg)
cfg = best[1]
print("\nPICK", cfg["average_days"], cfg["stop_distance_in_typical_days"])
both(bars, cfg, begin, CUT)
print("\nHELD-BACK PERIOD"); acc = both(bars, cfg, "2019-01-01", "9999")
for t in acc["trades"]: print("  ", t["date"], t["side"], t["shares"], round(t["price"], 2), t["why"])
print("\nSAME SETTINGS ON THE BSE SENSEX (index level, not directly buyable, dividends left out)")
b = r.fetch_prices("%5EBSESN"); print(len(b), b[0]["date"], b[-1]["date"], "odd days:", r.suspicious_days(b, .1))
both(b, cfg, "2019-01-01", "9999")
