"""Compare simple monthly strategies whose aim is SMALLER FALLS.

Rules written down before any result was seen:
 * PASS MARK: at least 80% of buy and hold's yearly return, with a worst drop no
   more than half of buy and hold's. After charges, slippage and tax.
 * One version of each idea, with textbook settings. No searching for better ones.
 * The pick is made on July 2010 to December 2018: best yearly return divided by
   worst drop. January 2019 onward is held back and scored afterwards.
 * Nearby settings are run on the earlier years only, to see if a result is fragile.

Decisions use the last close of a month. Trades happen at the next day's close.
"""
import bisect
import sys

import robot

FUNDS = ["NIFTYBEES", "JUNIORBEES", "BANKBEES", "GOLDBEES"]
CASH_YEARLY = 0.04          # guess: what idle money earns in a year after tax
SHORT_TAX = {"GOLDBEES": 0.30}  # guess: gold held up to a year, taxed at income rate
SHORT_TAX_SHARES, LONG_TAX = 0.20, 0.125
EARLY, HELD_BACK = ("2010-07-01", "2018-12-31"), ("2019-01-01", "9999")


def clean(bars):
    """Replace one-day freak closes (over 8%, undone the next day) with the day before."""
    closes, fixed = [b["close"] for b in bars], []
    for i in range(1, len(closes) - 1):
        if abs(closes[i] / closes[i - 1] - 1) > 0.08 and abs(closes[i + 1] / closes[i - 1] - 1) < 0.025:
            closes[i] = closes[i - 1]
            fixed.append(bars[i]["date"])
    return {b["date"]: c for b, c in zip(bars, closes)}, fixed


def load_funds():
    prices = {}
    for f in FUNDS:
        prices[f], fixed = clean(robot.fetch_prices(f + ".NS"))
        if fixed:
            print("Note: ignored freak %s closes on %s" % (f, ", ".join(fixed)))
    dates = sorted(set.intersection(*(set(p) for p in prices.values())))
    return dates, {f: [prices[f][d] for d in dates] for f in FUNDS}


# Each strategy maps (prices, day number, month number) to target weights, or None for "leave alone".
def fixed_mix(weights):
    def rule(p, i, month):
        return weights if month == 12 else None  # rebalance once a year
    return rule


def momentum(months=12, keep=2):
    def rule(p, i, month):
        back = i - 21 * months
        if back < 0:
            return {}
        rise = {f: p[f][i] / p[f][back] - 1 for f in FUNDS}
        best = sorted(FUNDS, key=rise.get, reverse=True)[:keep]
        return {f: 1 / keep for f in best if rise[f] > CASH_YEARLY * months / 12}
    return rule


def trend_mix(weights, days=200):
    def rule(p, i, month):
        n = min(days, i + 1)
        return {f: w for f, w in weights.items() if p[f][i] > sum(p[f][i + 1 - n:i + 1]) / n}
    return rule


def run(rule, dates, p, start, end, s, first=None):
    """Return [[date, worth]] with the last value after selling up and paying tax."""
    lo, hi = bisect.bisect_left(dates, start), bisect.bisect_right(dates, end) - 1
    cash, lots = float(s["starting_money_rupees"]), {f: [] for f in FUNDS}  # lots: [units, cost each, day]
    slip = s["slippage_percent"] / 100
    gains, stats = {}, {"trades": 0, "costs": 0.0, "tax": 0.0}

    def trade(f, units, i):
        nonlocal cash
        price = p[f][i] * (1 + slip if units > 0 else 1 - slip)
        fee = robot.charges(abs(units) * price, "BUY" if units > 0 else "SELL", s)
        cash -= units * price + fee
        stats["trades"] += 1
        stats["costs"] += fee + abs(units) * p[f][i] * slip
        if units > 0:
            lots[f].append([units, price, i])
            return
        left = -units
        while left:
            lot = lots[f][0]
            n = min(left, lot[0])
            long_held = robot.dt.date.fromisoformat(dates[i]) - robot.dt.date.fromisoformat(dates[lot[2]])
            rate = LONG_TAX if long_held.days > 365 else SHORT_TAX.get(f, SHORT_TAX_SHARES)
            gains[rate] = gains.get(rate, 0) + n * (price - lot[1])
            lot[0] -= n
            left -= n
            if not lot[0]:
                lots[f].pop(0)

    def pay_tax():
        nonlocal cash
        due = max(0.0, sum(rate * g for rate, g in gains.items()))  # losses offset gains in the year
        cash -= due
        stats["tax"] += due
        gains.clear()

    def held(f):
        return sum(lot[0] for lot in lots[f])

    def worth(i):
        return cash + sum(held(f) * p[f][i] for f in FUNDS)

    def move_to(weights, i):
        total = worth(i)
        change = {f: int(total * 0.995 * weights.get(f, 0) / p[f][i]) - held(f) for f in FUNDS}
        for f in FUNDS:  # skip tiny adjustments under 2% of the pot, unless leaving a fund
            if abs(change[f]) * p[f][i] < 0.02 * total and weights.get(f, 0):
                change[f] = 0
        for f in sorted(FUNDS, key=change.get):
            if change[f]:
                trade(f, change[f], i)

    history, order = [], first if first is not None else rule(p, lo - 1, int(dates[lo - 1][5:7]))
    for i in range(lo, hi + 1):
        if i > lo:
            gap = (robot.dt.date.fromisoformat(dates[i]) - robot.dt.date.fromisoformat(dates[i - 1])).days
            cash *= (1 + CASH_YEARLY) ** (gap / 365.25)
        if order is not None:
            move_to(order, i)
            order = None
        history.append([dates[i], worth(i)])
        if i < hi and dates[i][:7] != dates[i + 1][:7]:
            order = rule(p, i, int(dates[i][5:7]))
            if dates[i][5:7] == "12":
                pay_tax()
    before_tax = history[-1][1]
    for f in FUNDS:
        if held(f):
            trade(f, -held(f), hi)
    pay_tax()
    history[-1][1] = cash
    stats["before_final_sale"] = before_tax
    return history, stats


def line(name, h, stats, s):
    r = robot.score(h, s["starting_money_rupees"])
    print("%-36s end %8.0f  yearly %5.1f%%  worst drop %5.1f%% (%s)  trades %3d  costs %6.0f  tax %6.0f"
          % (name, r["end"], r["yearly"] * 100, -r["worst_drop"] * 100, r["worst_drop_date"],
             stats["trades"], stats["costs"], stats["tax"]))
    return r


def main():
    s = robot.load(robot.SETTINGS)
    dates, p = load_funds()
    print(len(dates), "shared market days,", dates[0], "to", dates[-1])
    mix = {"NIFTYBEES": 0.5, "GOLDBEES": 0.25}  # the rest stays in cash
    hold = {"NIFTYBEES": 1.0}
    half = {"NIFTYBEES": 0.5}
    ideas = {
        "Mix: 50 Nifty, 25 gold, 25 cash": (fixed_mix(mix), mix),
        "Momentum: best 2 of 4, 12 months": (momentum(), None),
        "Same mix, only when trend is up": (trend_mix(mix), None),
    }
    never = lambda p, i, month: None
    results = {}
    for title, (a, b) in (("EARLIER YEARS", EARLY), ("HELD-BACK YEARS", HELD_BACK)):
        print("\n" + title)
        base = line("Buy and hold Nifty", *run(never, dates, p, a, b, s, hold), s)
        line("Plain comparison: half Nifty, half cash", *run(fixed_mix(half), dates, p, a, b, s, half), s)
        for name, (rule, first) in ideas.items():
            r = line(name, *run(rule, dates, p, a, b, s, first), s)
            ok = r["yearly"] >= 0.8 * base["yearly"] and r["worst_drop"] >= 0.5 * base["worst_drop"]
            print("     pass mark:", "PASS" if ok else "FAIL",
                  "(%.0f%% of the return, %.0f%% of the drop)" % (100 * r["yearly"] / base["yearly"], 100 * r["worst_drop"] / base["worst_drop"]))
            results[title, name] = r
        if title == "EARLIER YEARS":
            pick = max(ideas, key=lambda n: results[title, n]["yearly"] / -results[title, n]["worst_drop"])
            print("PICK, made on these years only:", pick)
    print("\nNEARBY SETTINGS, EARLIER YEARS ONLY")
    for w, g in ((0.4, 0.2), (0.4, 0.3), (0.6, 0.2), (0.6, 0.3)):
        m = {"NIFTYBEES": w, "GOLDBEES": g}
        line("Mix %d Nifty, %d gold" % (w * 100, g * 100), *run(fixed_mix(m), dates, p, *EARLY, s, m), s)
    for months in (6, 9):
        line("Momentum %d months" % months, *run(momentum(months), dates, p, *EARLY, s), s)
    for days in (100, 150):
        line("Trend mix %d days" % days, *run(trend_mix(mix, days), dates, p, *EARLY, s), s)


if __name__ == "__main__":
    sys.exit(main())
