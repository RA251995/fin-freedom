# Practice trading robot

- Simulated money only. Do not add broker logins, credentials or real orders unless the owner explicitly asks.
- Python standard library only. `python3 robot.py run|stop|resume|backtest`.
- Run `python3 test_robot.py` after changes. `python3 research.py` repeats the settings choice and the historical test.
- Choose settings only on prices up to 2018-12-31. 2019 onward is held back for scoring.
- Use closing prices only: Yahoo's open, high and low for NIFTYBEES.NS are unreliable.
- `strategy` in settings.json picks `yearly_mix` (current, account_mix.json) or `fifty_day` (account.json). Do not reset either account.
- `strategies.py` compares monthly strategies. Its rules and pass mark were fixed before running.
- Prices come from query1.finance.yahoo.com, which the cloud environment must allow.
- `.github/workflows/robot.yml` runs the robot on weekdays and commits the account files to main, so pull before you push.
