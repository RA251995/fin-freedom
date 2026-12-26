# Practice trading robot

- Simulated money only. Do not add broker logins, credentials or real orders unless the owner explicitly asks.
- Python standard library only. `python3 robot.py run|stop|resume|backtest`.
- Run `python3 test_robot.py` after changes. `python3 research.py` repeats the settings choice and the historical test.
- Choose settings only on prices up to 2018-12-31. 2019 onward is held back for scoring.
- Use closing prices only: Yahoo's open, high and low for NIFTYBEES.NS are unreliable.
- `account.json` is the running pretend account. Do not reset it.
- Prices come from query1.finance.yahoo.com, which the cloud environment must allow.
