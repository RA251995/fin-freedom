# Practice trading robot

This robot trades with **pretend money only**. It cannot log in to a broker or place a real order.

## What it does now: the yearly mix

1. It keeps 50% of the pot in a Nifty 50 fund (NIFTYBEES), 25% in a gold fund (GOLDBEES) and 25% in cash. The cash is assumed to earn 4% a year.
2. Each January it resets the pot to those shares. Differences under 2% of the pot are left alone.
3. **Overall loss limit:** if the pot falls 25% from its highest value, it sells everything and switches off until you turn it back on. The mix has no stop-loss on each fund.
4. **Stop switch:** you can stop it at any time, and it sells at the next market close.

It decides after the market closes and trades at the next day's close, so a sudden fall can cost more than the limit.

The 25% limit is a guess, set after seeing the past results. With the old 15% limit, the robot would have sold in the March 2020 crash and stayed out: 3.3% a year instead of 12.1% (before income tax).

**To go back to the old rule,** open settings.json and change `"yearly_mix"` to `"fifty_day"`. Each strategy has its own pretend account: account_mix.json and account.json.

The results for the mix are under "Second round" near the end. The next sections describe the old 50-day rule, except "How to run it", which covers both.

## Running on GitHub

GitHub runs the robot every weekday at about 4:37 pm India time and saves the pretend account in this repository. It can start late, so a backup run follows at about 7:53 pm; it does nothing if the first one worked. On market holidays nothing changes.

To see a report, open **Actions**, then **Practice robot**, then the newest run. To stop the robot, press **Run workflow** there and choose **stop**. Choose **resume** to turn it back on. On a phone, use GitHub's website or app.

**Alerts:** GitHub opens an issue assigned to you when the robot trades, is switched on or off, or fails to finish a run. Whether that reaches you by email or phone depends on your GitHub notification settings. Close the issue once you have read it. Choose **test-alert** under **Run workflow** to try it.

If you also run the robot on your own computer, that copy keeps a separate account.

## The old 50-day rule: how it behaved

The robot's settings were chosen using prices up to the end of 2018. The results below are for January 2019 to 24 December 2026, which was kept aside. Trading charges and a small allowance for getting a worse price are included. Income tax on gains is not.

| ₹1,00,000 in the Nifty 50 fund, NSE | Robot | Simply buying and holding |
|---|---|---|
| Ended at | ₹1,40,747 | ₹2,52,609 |
| Per year | 4.4% | 12.3% |
| Worst drop from a high point | 13.5% | 36.3% |

**The robot did much worse than buying and holding.** Its worst drop was smaller, partly because it was out of the market about 40% of the time. It lost money on 35 of its 58 finished trades.

The same rules on the BSE Sensex gave the robot 1.7% a year, against 8.6% for holding (dividends left out of both). The Sensex and Nifty move closely together, so this is a weak second check.

Past results do not promise future profit. Most trading robots do not beat the market. Do not use this one with real money.

## The old 50-day rule: how it works

1. **What it trades:** NIFTYBEES, a fund on the NSE that follows India's 50 biggest companies.
2. **When it buys:** when the price closes above its average of the last 50 trading days.
3. **When it sells:** when the price closes below that average.
4. **How much it buys:** enough that reaching the stop-loss should cost about 5% of the pot, and never more than 95% of the pot. It buys less when prices are jumpy.
5. **Stop-loss:** it sells if the price closes a set distance below what it paid. That distance is 12 times a typical day's move.
6. **Overall loss limit:** if the pot falls 15% from its highest value, the robot sells and switches itself off until you turn it back on.
7. **Stop switch:** you can stop it at any time.

It decides after the market closes and trades at the next day's closing price. A sudden fall can therefore cost more than these limits.

## How to run it on Windows

1. Install Python from python.org (free).
2. Unzip the whole folder.
3. After 4 pm India time, double-click **1 Run robot**. It shows the pretend account and what the robot will do next. If you miss days, it catches up next time.
4. Double-click **2 STOP robot** to stop it, and **3 Turn robot back on** to restart it.
5. **4 Test on past prices** tests the chosen strategy on past prices.

On a Mac, open Terminal in the folder and type `python3 robot.py run`. You can replace `run` with `stop`, `resume` or `backtest`.

## My guesses, which you can change in settings.json

| Guess | Value |
|---|---|
| Fund | NIFTYBEES on the NSE |
| Pretend pot | ₹1,00,000 |
| Risk on each trade | 5% of the pot |
| Overall loss limit | 15% |
| Worse price on each trade | 0.10% |
| Broker's charges | Upstox: ₹20 an order and ₹20 a sale, plus 18% GST |
| Interest on unused cash | none |

If you change the funds, first move that strategy's account file out of the folder. Charges are set for a share fund (ETF), so ordinary shares would need a higher tax rate.

## Things to know about the test

- Prices come from Yahoo Finance, which needs no sign-in. It is an unofficial source and has mistakes.
- The first test run was spoiled by two days of wrong prices in December 2019. The daily opening, high and low prices were also unreliable. I repaired those two days and changed the robot to use closing prices only.
- I then corrected the trading tax to the lower rate for share funds. That raised the robot's held-back result from 2.9% to 4.4% a year.
- Because I saw early held-back results before making these fixes, the period was not perfectly untouched. The settings themselves were still chosen only on the earlier years.

Charges: https://www.zerodha.com/charges and https://support.zerodha.com/category/account-opening/charges-at-zerodha/articles/stt-etfs

## Second round: strategies with smaller falls

`python3 strategies.py` compares three simple ideas with buying and holding the Nifty 50 fund. The pass mark was set first: at least 80% of buy and hold's yearly return, with no more than half its worst drop. Figures are after charges, slippage and approximate tax. Idle cash is assumed to earn 4% a year.

| January 2019 to 24 December 2026 | Per year | Worst drop |
|---|---|---|
| Buy and hold | 11.2% | 36.2% |
| Mix: 50% Nifty, 25% gold, 25% cash, rebalanced yearly | 11.0% | 18.6% |
| The same mix, holding each fund only while its trend is up | 9.7% | 8.0% |
| Momentum: best 2 of 4 funds, monthly | 4.3% | 25.6% |
| For comparison: half Nifty, half cash | 7.6% | 17.8% |

- The mix was the pick on the earlier years (July 2010 to 2018), where it passed. On the held-back years it just missed the pass mark, because its worst drop was 51% of buy and hold's.
- The trend version passed on the held-back years but failed on the earlier ones, so its good result may be luck.
- Gold rose unusually fast in the held-back years. Do not expect that to repeat.
- These figures were made with Zerodha's charges. The robot now uses [Upstox's](https://upstox.com/brokerage-charges/), so running the tests again gives slightly different numbers.
- Tax uses a guess of 30% for gold held up to a year, and ignores the yearly tax-free allowance, surcharge and cess.
- These were run once with the rules already written down, but the 2019 onward prices had been seen in the first round.
