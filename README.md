# Day Trader Desk with an automatic feed

A page that sizes a day trade and shows a Top 10 board of stocks to watch. A scheduled GitHub workflow
screens about 100 liquid US stocks every 15 minutes on weekdays using free Yahoo Finance daily bars, then
publishes the page and the data together. No API key, no signup beyond GitHub, no cost for a public repository.

Not financial advice. Yahoo's free data is unofficial and delayed. Use it to find names to look at, not to time an order.

## Set up (about five minutes)

1. On GitHub, create a new **public** repository, for example `day-trader-desk`.
2. Upload every file from this folder to it, keeping the `.github/workflows/update.yml` path. On the repository page use
   Add file > Upload files, and drag the whole folder in.
3. Go to Settings > Pages. Under Build and deployment, set Source to **GitHub Actions**.
4. Go to the Actions tab. If asked, click to enable workflows. Open "Update market data and deploy" and click Run workflow.
5. When the run finishes (about a minute), your page is at `https://YOUR-NAME.github.io/day-trader-desk/`. Bookmark it.

After that it refreshes itself every 15 minutes during US market hours. The page also re-reads its data every 5 minutes while it is open.

## Add your own tickers

Edit `tickers.txt`, one ticker per line. They are screened with the built-in list, and the calculator's Get latest price button can price them.

## Good to know

- If Yahoo refuses a run, the job fails and the site keeps the last good data. The page shows how old the data is.
- GitHub schedules are best effort and can run several minutes late.
- GitHub pauses scheduled workflows in a public repository after 60 days without activity. Click Run workflow to wake it.
- To run it on your own computer instead: `python3 desk_update.py --extra tickers.txt --out desk-data.json`, then open the page with a local web server.
- The screen: close above the 20-day average, RSI between 50 and 75, volume at least 1.2 times its 20-day average, ranked by relative volume.
