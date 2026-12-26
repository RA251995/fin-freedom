"""Say what changed in the pretend account, if anything is worth an alert.

    python alerts.py FOLDER_WITH_OLD_ACCOUNTS

Prints a title, a blank line and a message when the robot traded or was switched
on or off. Prints nothing otherwise.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS = ("account_mix.json", "account.json")


def rupees(x):
    return "Rs %s" % format(round(x), ",")


def changes(old, new):
    """Return (title, message), or None when nothing notable happened."""
    trades = new["trades"][len(old["trades"]):]
    titles, lines = [], []
    if trades:
        titles.append("Robot made %d pretend trade%s" % (len(trades), "" if len(trades) == 1 else "s"))
        for t in trades:
            lines.append("- %s: %s %d %s at Rs %.2f, about %s (%s)" % (
                t["date"], "bought" if t["side"] == "BUY" else "sold", t["shares"],
                t.get("fund", "shares"), t["price"], rupees(t["shares"] * t["price"]), t["why"]))
    if new["off"] and not old["off"]:
        titles.append("Robot switched OFF")
        lines.append("- Switched off: %s. It makes no new purchases until you choose resume." % new["off"])
        if new["order"]:
            lines.append("- It will sell everything at the next market close.")
    elif old["off"] and not new["off"]:
        titles.append("Robot switched back ON")
        lines.append("- Switched back on.")
    if not titles:
        return None
    if new["history"]:
        lines.append("- The pretend pot is worth %s." % rupees(new["history"][-1][1]))
    lines.append("\nPretend money only. No real order was placed.")
    return " and ".join(titles), "\n".join(lines)


def main(folder):
    for name in ACCOUNTS:
        before, after = os.path.join(folder, name), os.path.join(HERE, name)
        if not (os.path.exists(before) and os.path.exists(after)):
            continue
        with open(before, encoding="utf-8") as a, open(after, encoding="utf-8") as b:
            found = changes(json.load(a), json.load(b))
        if found:
            print("%s\n\n%s" % found)
            return


if __name__ == "__main__":
    main(sys.argv[1])
