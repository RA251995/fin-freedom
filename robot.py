#!/usr/bin/env python3
"""Practice trading robot. SIMULATED MONEY ONLY.

Two strategies, chosen by "strategy" in settings.json:
    yearly_mix    fixed shares of a Nifty 50 fund, a gold fund and cash, reset yearly
    fifty_day     in the Nifty 50 fund only while it is above its 50-day average

It reads public prices and keeps a pretend account in a file. It has no code for logging in to a broker or placing a real order.

    python robot.py run        update the pretend account with the newest prices
    python robot.py stop       STOP SWITCH: sell everything, make no new trades
    python robot.py resume     turn the robot back on after a stop or loss limit
    python robot.py backtest   test the settings on past prices
"""
import datetime as dt
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, "settings.json")
ACCOUNT = os.path.join(HERE, "account.json")          # the 50-day rule
MIX_ACCOUNT = os.path.join(HERE, "account_mix.json")  # the yearly mix
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TYPICAL_DAYS = 20  # days used to measure how far the price normally moves in a day


# ---------------------------------------------------------------- prices
def parse_prices(payload):
    """Turn Yahoo's answer into a list of daily bars, oldest first."""
    result = payload["chart"]["result"][0]
    quote = result["indicators"]["quote"][0]
    by_date = {}
    for i, stamp in enumerate(result["timestamp"]):
        o, h, l, c = (quote[k][i] for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c) or min(o, h, l, c) <= 0:
            continue
        date = dt.datetime.fromtimestamp(stamp, IST).date().isoformat()
        by_date[date] = {"date": date, "open": o, "high": max(o, h, l, c),
                         "low": min(o, h, l, c), "close": c}
    return [by_date[d] for d in sorted(by_date)]


def fetch_prices(symbol, now=None):
    now = now or dt.datetime.now(IST)
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/%s"
           "?period1=0&period2=%d&interval=1d" % (symbol, int(now.timestamp()) + 86400))
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        bars = parse_prices(json.load(reply))
    bars, fixed = repair_splits(bars)
    if fixed:
        print("Note: repaired prices on %s, where the source missed a share split." % ", ".join(fixed))
    return finished_days(bars, now)


def repair_splits(bars):
    """Fix short stretches where the source forgot to adjust for a share split.

    Such a stretch shows the price suddenly at 1/2, 1/5, 1/10 or 1/100 of its level (or
    2, 5, 10 or 100 times it), then back to normal within five days.
    """
    bars, fixed, i = [dict(b) for b in bars], [], 1
    while i < len(bars):
        before = bars[i - 1]["close"]
        for k in (2, 5, 10, 100, 1 / 2, 1 / 5, 1 / 10, 1 / 100):
            if abs(bars[i]["close"] * k / before - 1) > 0.12:
                continue
            back = next((j for j in range(i + 1, min(i + 6, len(bars)))
                         if abs(bars[j]["close"] / before - 1) < 0.12), None)
            if back:
                for b in bars[i:back]:
                    for part in ("open", "high", "low", "close"):
                        b[part] *= k
                    fixed.append(b["date"])
            break
        i += 1
    return bars, fixed


def finished_days(bars, now):
    """Drop today's prices until the market has closed (15:30, plus a margin)."""
    today = now.date().isoformat()
    closed = (now.hour, now.minute) >= (16, 0)
    return [b for b in bars if b["date"] < today or (b["date"] == today and closed)]


def suspicious_days(bars, limit=0.20):
    return [b["date"] for a, b in zip(bars, bars[1:])
            if abs(b["close"] / a["close"] - 1) > limit]


# ---------------------------------------------------------------- costs
def charges(value, side, s):
    """Every charge on one trade, in rupees."""
    levies = value * (s["exchange_charge_percent"] + s["sebi_charge_percent"]) / 100
    total = s["brokerage_per_order_rupees_with_gst"] + levies * (1 + s["gst_on_charges_percent"] / 100)
    if side == "BUY":
        total += value * (s["stamp_duty_on_buys_percent"] + s["stt_tax_on_buys_percent"]) / 100
    else:
        total += value * s["stt_tax_on_sales_percent"] / 100 + s["fixed_charge_per_sale_rupees"]
    return total


# ---------------------------------------------------------------- the robot
def new_account(s):
    money = float(s["starting_money_rupees"])
    return {"cash": money, "shares": 0, "stop_price": None, "peak": money,
            "order": None, "wait": 0, "off": None, "last_date": None,
            "last_close": None, "trades": [], "history": []}


def worth(acc, price):
    return acc["cash"] + acc["shares"] * price


def sell(acc, price, date, why, s):
    price *= 1 - s["slippage_percent"] / 100
    value = acc["shares"] * price
    fee = charges(value, "SELL", s)
    acc["trades"].append({"date": date, "side": "SELL", "shares": acc["shares"],
                          "price": price, "charges": fee, "why": why})
    acc["cash"] += value - fee
    acc["shares"], acc["stop_price"] = 0, None


def buy(acc, close_price, date, gap, s):
    price = close_price * (1 + s["slippage_percent"] / 100)
    pot = acc["cash"]
    by_risk = pot * s["risk_per_trade_percent"] / 100 / gap
    by_cap = pot * s["most_of_pot_in_market_percent"] / 100 / price
    shares = int(min(by_risk, by_cap))
    if shares < 1:
        return
    fee = charges(shares * price, "BUY", s)
    acc["cash"] -= shares * price + fee
    acc["shares"], acc["stop_price"] = shares, price - gap
    acc["trades"].append({"date": date, "side": "BUY", "shares": shares,
                          "price": price, "charges": fee,
                          "why": "price above its %d-day average" % s["average_days"]})


def one_day(acc, bars, i, s):
    """Live through day i, using closing prices only.

    The first and highest or lowest prices of a day are often freak trades for
    this fund, so the robot ignores them. A decision made at one day's close is
    carried out at the NEXT day's close.
    """
    bar, date = bars[i], bars[i]["date"]
    order, acc["order"] = acc["order"], None
    acc["wait"] = max(0, acc["wait"] - 1)

    if order and order["side"] == "SELL" and acc["shares"]:
        sell(acc, bar["close"], date, order["why"], s)
    elif order and order["side"] == "BUY" and not acc["shares"] and not acc["off"]:
        buy(acc, bar["close"], date, order["gap"], s)

    now_worth = worth(acc, bar["close"])
    acc["peak"] = max(acc["peak"], now_worth)
    if not acc["off"] and now_worth <= acc["peak"] * (1 - s["overall_loss_limit_percent"] / 100):
        acc["off"] = "overall loss limit reached on " + date

    n = s["average_days"]
    if i + 1 >= max(n, TYPICAL_DAYS + 1):
        average = sum(b["close"] for b in bars[i + 1 - n:i + 1]) / n
        if acc["shares"] and acc["off"]:
            acc["order"] = {"side": "SELL", "why": acc["off"]}
        elif acc["shares"] and bar["close"] <= acc["stop_price"]:
            acc["order"] = {"side": "SELL", "why": "stop-loss reached"}
            acc["wait"] = s["wait_days_after_stop_loss"]
        elif acc["shares"] and bar["close"] < average:
            acc["order"] = {"side": "SELL", "why": "price fell below its %d-day average" % n}
        elif not acc["shares"] and not acc["off"] and not acc["wait"] and bar["close"] > average:
            moves = [abs(bars[k]["close"] - bars[k - 1]["close"])
                     for k in range(i + 1 - TYPICAL_DAYS, i + 1)]
            gap = s["stop_distance_in_typical_days"] * sum(moves) / TYPICAL_DAYS
            if gap > 0:
                acc["order"] = {"side": "BUY", "gap": gap}

    acc["history"].append([date, round(now_worth, 2)])
    acc["last_date"], acc["last_close"] = date, bar["close"]


# ---------------------------------------------------------------- testing on the past
def simulate(bars, s, start, end):
    """Fresh account from start to end. Earlier bars only feed the averages."""
    acc = new_account(s)
    days = [i for i, b in enumerate(bars) if start <= b["date"] <= end]
    for i in days:
        one_day(acc, bars, i, s)
    return acc, days


def buy_and_hold(bars, days, s):
    pot = float(s["starting_money_rupees"])
    price = bars[days[0]]["close"] * (1 + s["slippage_percent"] / 100)
    shares = int(pot / (price * 1.0015))
    cash = pot - shares * price - charges(shares * price, "BUY", s)
    return [[bars[i]["date"], cash + shares * bars[i]["close"]] for i in days]


def score(history, starting_money):
    peak, worst, drop_date = starting_money, 0.0, None
    for date, value in history:
        peak = max(peak, value)
        if value / peak - 1 < worst:
            worst, drop_date = value / peak - 1, date
    first, last = (dt.date.fromisoformat(history[k][0]) for k in (0, -1))
    years = max((last - first).days / 365.25, 1 / 365.25)
    end = history[-1][1]
    return {"from": history[0][0], "to": history[-1][0], "end": end,
            "total": end / starting_money - 1,
            "yearly": (end / starting_money) ** (1 / years) - 1,
            "worst_drop": worst, "worst_drop_date": drop_date}


def closed_trades(acc):
    """Profit or loss in rupees of each completed buy and sell pair."""
    results, bought = [], None
    for t in acc["trades"]:
        if t["side"] == "BUY":
            bought = t
        elif bought:
            results.append(t["shares"] * (t["price"] - bought["price"])
                           - t["charges"] - bought["charges"])
            bought = None
    return results


def describe(name, r):
    print("  %-14s pot ends at Rs %s | total %+.1f%% | per year %+.1f%% | worst drop %.1f%%"
          % (name, format(round(r["end"]), ","), r["total"] * 100, r["yearly"] * 100, r["worst_drop"] * 100))


def backtest(s):
    bars = fetch_prices(s["symbol"])
    odd = suspicious_days(bars)
    if odd:
        print("WARNING: price jumps over 20% that may be bad data:", ", ".join(odd))
    acc, days = simulate(bars, s, s["test_on_past_from"], bars[-1]["date"])
    print("%s, %s to %s, charges and slippage included" % (s["symbol"], bars[days[0]]["date"], bars[-1]["date"]))
    describe("Robot", score(acc["history"], s["starting_money_rupees"]))
    describe("Buy and hold", score(buy_and_hold(bars, days, s), s["starting_money_rupees"]))
    trades = closed_trades(acc)
    print("  %d finished trades, %d made money" % (len(trades), sum(t > 0 for t in trades)))
    if acc["off"]:
        print("  The robot switched itself off:", acc["off"])
    print("Past results do not promise future profit. Most trading robots do not beat the market.")


# ---------------------------------------------------------------- pretend account on today's prices
def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(acc, path=ACCOUNT):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(acc, f, indent=1)
    os.replace(path + ".tmp", path)


def catch_up(acc, bars, s):
    """Live through every finished market day the account has not seen yet."""
    if acc["last_date"] is None:
        first = len(bars) - 1  # begin on the newest finished day, never in the past
    else:
        same = [b for b in bars if b["date"] == acc["last_date"]]
        if same and abs(same[0]["close"] / acc["last_close"] - 1) > 0.05 and acc["shares"]:
            # The past was rescaled, which means a share split. Rescale the holding too.
            ratio = same[0]["close"] / acc["last_close"]
            acc["shares"] = round(acc["shares"] / ratio)
            acc["stop_price"] *= ratio
        if acc["order"] and acc["order"].get("gap") and same:
            acc["order"]["gap"] *= same[0]["close"] / acc["last_close"]
        first = next((i for i, b in enumerate(bars) if b["date"] > acc["last_date"]), len(bars))
    odd = suspicious_days(bars[max(first - 1, 0):])
    if odd:  # more likely a price mistake or a missed split than a real move
        raise ValueError("the price moved more than 20%% in a day on %s, please check it" % odd[0])
    for i in range(first, len(bars)):
        one_day(acc, bars, i, s)
    return len(bars) - first


def report(acc, s):
    value = acc["history"][-1][1] if acc["history"] else acc["cash"]
    start = s["starting_money_rupees"]
    print("PRETEND ACCOUNT, no real money")
    print("  Prices up to:    ", acc["last_date"])
    print("  Worth:            Rs %s (%+.2f%% since the start)" % (format(round(value), ","), (value / start - 1) * 100))
    print("  Cash:             Rs %s" % format(round(acc["cash"]), ","))
    print("  Holding:          %d shares of %s" % (acc["shares"], s["symbol"]))
    if acc["shares"]:
        print("  Stop-loss price:  Rs %.2f" % acc["stop_price"])
    order = acc["order"]
    if order:
        print("  Next step:        %s at the next market close" % order["side"])
    else:
        print("  Next step:        nothing to do")
    print("  Robot is:         %s" % ("OFF, " + acc["off"] if acc["off"] else "ON"))
    for t in acc["trades"][-5:]:
        print("   %s %s %d at Rs %.2f, charges Rs %.2f, because %s"
              % (t["date"], t["side"], t["shares"], t["price"], t["charges"], t["why"]))


# ---------------------------------------------------------------- the yearly mix
def new_mix_account(s):
    money = float(s["starting_money_rupees"])
    return {"funds": s["mix_percent"], "cash": money, "held": {f: 0 for f in s["mix_percent"]},
            "peak": money, "order": None, "off": None, "year": None, "last_date": None,
            "last_close": {}, "trades": [], "history": []}


def fetch_mix(s):
    """Closing prices by day, for days on which every fund has a price."""
    funds = {f: {b["date"]: b["close"] for b in fetch_prices(f)} for f in s["mix_percent"]}
    return [(d, {f: p[d] for f, p in funds.items()})
            for d in sorted(set.intersection(*(set(p) for p in funds.values())))]


def mix_worth(acc, closes):
    return acc["cash"] + sum(n * closes[f] for f, n in acc["held"].items())


def mix_trade(acc, target, closes, date, why, s):
    total = mix_worth(acc, closes)
    slip = s["slippage_percent"] / 100
    change = {f: int(total * 0.995 * target.get(f, 0) / 100 / closes[f]) - n for f, n in acc["held"].items()}
    for f in sorted(change, key=change.get):  # sales first, to free the money
        n = change[f]
        if not n or (target.get(f, 0) and abs(n) * closes[f] < 0.02 * total):
            continue  # skip adjustments under 2% of the pot
        side = "BUY" if n > 0 else "SELL"
        price = closes[f] * (1 + slip if n > 0 else 1 - slip)
        fee = charges(abs(n) * price, side, s)
        acc["cash"] -= n * price + fee
        acc["held"][f] += n
        acc["trades"].append({"date": date, "side": side, "fund": f, "shares": abs(n),
                              "price": price, "charges": fee, "why": why})


def mix_day(acc, date, closes, s):
    """Live through one day. Decisions at one close are carried out at the next close."""
    if acc["last_date"]:
        days = (dt.date.fromisoformat(date) - dt.date.fromisoformat(acc["last_date"])).days
        acc["cash"] *= (1 + s["mix_cash_interest_yearly_percent"] / 100) ** (days / 365.25)
    order, acc["order"] = acc["order"], None
    if order == "SELL ALL":
        mix_trade(acc, {}, closes, date, acc["off"] or "sell everything", s)
    elif order == "SET MIX" and not acc["off"]:
        mix_trade(acc, s["mix_percent"], closes, date, "yearly reset" if any(acc["held"].values()) else "first purchase", s)
        acc["year"] = date[:4]
    now_worth = mix_worth(acc, closes)
    acc["peak"] = max(acc["peak"], now_worth)
    if not acc["off"] and now_worth <= acc["peak"] * (1 - s["mix_loss_limit_percent"] / 100):
        acc["off"] = "overall loss limit reached on " + date
    if acc["off"]:
        acc["order"] = "SELL ALL" if any(acc["held"].values()) else None
    elif acc["year"] != date[:4]:
        acc["order"] = "SET MIX"
    acc["history"].append([date, round(now_worth, 2)])
    acc["last_date"], acc["last_close"] = date, dict(closes)


def mix_catch_up(acc, days, s):
    first = len(days) - 1
    if acc["last_date"]:
        first = next((i for i, d in enumerate(days) if d[0] > acc["last_date"]), len(days))
    for (_, a), (date, b) in zip(days[max(first - 1, 0):], days[max(first, 1):]):
        for f in b:
            if abs(b[f] / a[f] - 1) > 0.20:
                raise ValueError("%s moved more than 20%% in a day on %s, please check it" % (f, date))
    same = dict(days).get(acc["last_date"])
    for f, n in acc["held"].items():
        if same and n and abs(same[f] / acc["last_close"][f] - 1) > 0.05:  # a share split rescaled the past
            acc["held"][f] = round(n * acc["last_close"][f] / same[f])
    for date, closes in days[first:]:
        mix_day(acc, date, closes, s)


def mix_report(acc, s):
    value = acc["history"][-1][1] if acc["history"] else acc["cash"]
    print("PRETEND ACCOUNT, no real money. Strategy: yearly mix")
    print("  Prices up to:    ", acc["last_date"])
    print("  Worth:            Rs %s (%+.2f%% since the start)"
          % (format(round(value), ","), (value / s["starting_money_rupees"] - 1) * 100))
    print("  Cash:             Rs %s" % format(round(acc["cash"]), ","))
    for f, n in acc["held"].items():
        print("  Holding:          %d of %s (target %s%% of the pot)" % (n, f, s["mix_percent"].get(f, 0)))
    step = {"SET MIX": "buy or adjust to the target mix at the next market close",
            "SELL ALL": "sell everything at the next market close"}
    print("  Next step:        %s" % step.get(acc["order"], "nothing to do"))
    print("  Robot is:         %s" % ("OFF, " + acc["off"] if acc["off"] else "ON"))
    for t in acc["trades"][-6:]:
        print("   %s %s %d %s at Rs %.2f, charges Rs %.2f, %s"
              % (t["date"], t["side"], t["shares"], t["fund"], t["price"], t["charges"], t["why"]))


def mix_simulate(days, s, start, end):
    acc = new_mix_account(s)
    for date, closes in days:
        if start <= date <= end:
            mix_day(acc, date, closes, s)
    return acc


def mix_main(command, s):
    if command == "backtest":
        days = fetch_mix(s)
        acc = mix_simulate(days, s, s["test_on_past_from"], "9999")
        print("Yearly mix, %s to %s, charges and slippage included, income tax not" % (acc["history"][0][0], acc["last_date"]))
        describe("Robot", score(acc["history"], s["starting_money_rupees"]))
        nifty = [{"date": d, "close": c["NIFTYBEES.NS"]} for d, c in days if "NIFTYBEES.NS" in c and d >= s["test_on_past_from"]]
        if nifty:
            describe("Buy and hold", score(buy_and_hold(nifty, range(len(nifty)), s), s["starting_money_rupees"]))
        print("  %d trades. %s" % (len(acc["trades"]), acc["off"] or "The loss limit was not reached."))
        print("Past results do not promise future profit. Most trading robots do not beat the market.")
        return 0
    acc = load(MIX_ACCOUNT) if os.path.exists(MIX_ACCOUNT) else new_mix_account(s)
    if set(acc["funds"]) != set(s["mix_percent"]):
        print("settings.json now names different funds. Move account_mix.json away to start a new pretend account.")
        return 1
    problem = None
    try:
        mix_catch_up(acc, fetch_mix(s), s)
    except Exception as error:  # the stop switch must work even when prices do not
        problem = error
    if command == "stop":
        acc["off"] = "you pressed the stop switch"
        acc["order"] = "SELL ALL" if any(acc["held"].values()) else None
    elif command == "resume":
        acc["off"], acc["order"] = None, "SET MIX"
        acc["peak"] = acc["history"][-1][1] if acc["history"] else acc["cash"]
    save(acc, MIX_ACCOUNT)
    mix_report(acc, s)
    if problem:
        print("Could not get new prices, so nothing was traded:", problem)
        return 1
    return 0


def main(argv):
    command = argv[1] if len(argv) > 1 else "run"
    if command not in ("run", "stop", "resume", "backtest"):
        print(__doc__)
        return 2
    s = load(SETTINGS)
    if s["strategy"] == "yearly_mix":
        return mix_main(command, s)
    if s["strategy"] != "fifty_day":
        print('"strategy" in settings.json must be yearly_mix or fifty_day')
        return 2
    if command == "backtest":
        backtest(s)
        return 0

    acc = load(ACCOUNT) if os.path.exists(ACCOUNT) else dict(new_account(s), symbol=s["symbol"])
    if acc["symbol"] != s["symbol"]:
        print("settings.json now names a different share. Move account.json away to start a new pretend account.")
        return 1
    problem = None
    try:
        catch_up(acc, fetch_prices(s["symbol"]), s)
    except Exception as error:  # the stop switch must work even when prices do not
        problem = error

    if command == "stop":
        acc["off"] = "you pressed the stop switch"
        acc["order"] = {"side": "SELL", "why": acc["off"]} if acc["shares"] else None
    elif command == "resume":
        acc["off"], acc["order"] = None, None
        acc["peak"] = acc["history"][-1][1] if acc["history"] else acc["cash"]
    save(acc)
    report(acc, s)
    if problem:
        print("Could not get new prices, so nothing was traded:", problem)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
