# Velmast

![Velmast logo](src/vela/web/static/logo.svg)

Velmast was called Adiutorius until 24 December 2026, Vela until 12 December 2026 ("Vela" is a registered trademark for financial software in the US) and Strateji Laboratuvarı before that. An installed old program (Adiutorius.exe or Vela.exe) switches to Velmast.exe by itself; its data folder is moved (G-1335). The repository is still named `vela`; the old `strateji-lab` address is redirected by GitHub.

## What it is for

Velmast is a Windows program that measures whether an investment idea **really worked on past data**. It gives no buy or sell advice and sends no orders. It shows whether a strategy rests on a real effect or on luck, using probabilities. The program opens in English; Turkish and German are in Settings → Language. Prices come from Yahoo Finance (delayed, personal use) and from official sources. The screenshots below use sample data.

### 1. Chart, indicators and strategy tests

Search for a symbol and open its candlestick chart. Indicators, drawing tools, TL/USD/EUR currency and news markers are on the chart. Below it you write strategy code (or pick a ready-made template) and press **Run test**. The result includes trading costs and slippage and is compared with buy and hold.

![Chart with a strategy test result](docs/ekran/chart.png)

### 2. Backtest (AI, templates or your own code)

You type a request, for example "find trend-following strategies on commodities". An AI model writes candidate strategies and Velmast tests them on past data. Every trial is counted and the "good by luck" chance is measured over all trials together (Romano-Wolf test); the final period stays locked for a one-time final test.

![Backtest: candidates, Sharpe, chance test and decision](docs/ekran/strategy-ideas.png)

### 3. Cross test

A strategy that looks good on one symbol may have fit it by chance. The cross test runs the same code on every symbol of the lists you pick (BIST 30, DAX 40, S&P 500 and others) and compares each with buy and hold. The summary table gives the chance that the result is luck.

![Cross test: list summary and symbol results](docs/ekran/cross-test.png)

### 4. Relationship statistics (cause and effect)

"What happens to Y after X?" is measured from similar past events: interest rates, oil, VIX or a news event against sectors and stocks, compared with ordinary days. The result is a reaction measure, not proof of causality and not investment advice. The screenshot uses sample data.

![Relationship statistics: past effect of an event on sectors](docs/ekran/relationship-statistics.png)

### 5. News archive

Headlines from world and Turkish news sites and official sources are collected, and each headline is classified once (event type, region, importance). You can search and filter the archive, and important events can be shown as markers on the chart.

![News archive](docs/ekran/news-archive.png)

There is more: a screener (by formula or plain text), financials (ratios, quarterly and trailing figures, peer comparison), macro series, market overview, sector explorer, portfolio and factor tests, an economic calendar, alerts and a forward test. The detailed goal is in `HEDEF.md` and the architecture principles are in `YOL_HARITASI.md` (both in Turkish).

## Installation

On Windows, once:

1. **Find the latest version:** open the [latest release page](https://github.com/yagiz-demir1/vela/releases/latest). It always shows the newest version (every code change merged into the main branch publishes a new version automatically).
2. **Download:** under **Assets** at the bottom of the page, click `Velmast.exe`. `Adiutorius.exe` and `Vela.exe` in the list are copies under the old names, kept so that old installations can switch over by themselves; for a new installation download `Velmast.exe`.
3. **Open:** double-click the file. You do not need to install Python or anything else. If Windows says "Windows protected your PC", choose **More info → Run anyway** (the program is not signed). To check that your download is the published file, run `Get-FileHash Velmast.exe` in PowerShell and compare the result with the SHA-256 on the release page.
4. On first launch the program installs itself into `%LOCALAPPDATA%\Programs\Velmast` and adds a **Velmast** shortcut to the desktop and the Start menu. Open it with that shortcut from then on.

On every launch the program checks for a newer version and installs it by itself, so you do not need to download it again. The app opens in its own window and is reachable only from this computer. Close the window to quit.

## Mac and Linux (from source)

There is no packaged app; the program runs from the source code and opens in your browser. You need Git and Python 3.12 or newer.

```bash
git clone https://github.com/yagiz-demir1/vela.git
bash vela/araclar/mac_linux.sh
```

The first start installs the packages (a few minutes); use the second line for every later start. It also fetches the newest code. Stop the program with Ctrl+C. Data is kept in `~/.local/share/Velmast`.

## Uninstall

- Delete the **Velmast** shortcut on the desktop and in the Start menu.
- Delete the program: the `%LOCALAPPDATA%\Programs\Velmast` folder.
- To delete the data as well (downloaded prices, watch lists, drawings, strategies, key file): the `%LOCALAPPDATA%\Velmast` folder. Copy what you want to keep somewhere else first (Settings → Backup can also be used).
- The old folder-based version (until 13 December; it is no longer updated and no longer opens): delete the project folder you downloaded and the old desktop shortcut. On its first launch Velmast copies the data in that folder to its own folder; open Velmast once before deleting.

## Development and tests

Development environment (Mac/Linux): `bash araclar/gelistirme_kurulum.sh`.

To run all tests:

```bash
python -m pytest                          # project tests (including browser tests; skipped if Chrome is missing)
python -m pytest .github/kontrol -q       # tests of the check scripts
```

- Browser tests (`tests/tarayici/`) use the Chrome on the computer through Playwright (`pip install -r requirements-test.txt`). They cannot be skipped on GitHub (`VELA_TARAYICI_ZORUNLU=1`).
- Acceptance tests (`tests/kabul/`) are written before the task; while the task's code does not exist they skip themselves, and the skip is removed when the task is done.

## Automatic jobs (GitHub Actions)

Times are UTC (Berlin is +1 in winter, +2 in summer). None of them writes to the main branch directly; they open a change proposal or write to the `kayit/` data branches.

| Workflow | When | What it does |
|---|---|---|
| Tests | on every pull request and every push to the main branch | all tests (including browser and JavaScript tests) |
| Windows program | when code is merged into the main branch; manual | builds `Velmast.exe`, tries it on Windows and publishes it as a release |
| Mac and Linux start | proposals that touch the start script, packages or the launcher; manual | installs and starts the program with `araclar/mac_linux.sh` on a Mac and a Linux machine |
| Index lists | weekdays 05:17 | reads index members from their sources; opens a proposal if something changed (never merges by itself) |
| Symbol check (real data) | daily 06:23; when the symbol list or the data layer changes | does every symbol open with real data; known problems are in `.github/kontrol/bilinen_sorunlar.csv` |
| Macro data and interest rates | Mondays and the 20th of the month, 06:23 | inflation, macro series, policy rates, geopolitical risk; opens a proposal if something changed |
| Economic calendar | weekdays 06:41 and 18:41 | writes rate decisions and data releases to the `kayit/takvim` branch |
| GDELT event counts | Mondays 07:41 | daily political event counts; opens a proposal if something changed |
| Forward daily | weekdays 22:17 | appends the day's signal of the fixed strategies to the `kayit/ileri` branch (virtual portfolio) |
| Data trigger | every 10 minutes | starts the due data job in the private `vela-veri` repository |
| Backup | on every push and Sundays 04:23 | copies the main branch and the `kayit/` branches to the private backup repository |
| Real data check | manual | separate trial |

## Usage

### Interface (web)

The web interface (chart, watch list; similar to TradingView):

```bash
python -m vela.web          # opens http://127.0.0.1:8000; reachable only from this computer
```

On Windows, the installed Velmast opens the same interface in its own window.

### Backtest

The "Backtest" tab (named "Strategy ideas" before 19.12) opens the research page. You write the request (for example "find trend-following strategies on BIST30"); Gemini writes candidate strategies. Each candidate is tested only on the development period. The final period is opened once per candidate.

You add the Gemini key yourself; the key stays on your computer and never enters the repository:

1. Get a free key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Paste it in Settings → AI → "Save". It is checked with Google and written to `anahtarlar.env` in `%LOCALAPPDATA%\Velmast` (the repository folder when running from source).
3. Optional: so that a paid key is used when the free quota runs out, add the line `GEMINI_UCRETLI_API_KEY=...` to that file.

News archive (optional): so that Causality → "Update headlines" also downloads the hourly headline archive from the private `vela-veri` repository, paste a data key in Settings → Data → "Save key" (it is checked and written to the same file; the data pack with prices and financials then downloads too). Create the key at GitHub → Settings → Developer settings → Fine-grained tokens, only for the `vela-veri` repository and with the "Contents: Read-only" permission.

---

For more information see `HEDEF.md`.
