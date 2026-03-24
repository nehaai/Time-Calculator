# SoThatsWhereMyTimeWent

> "It's only been 5 minutes on Reddit..." *checks tracker* "...it's been 3 hours."

Ever wonder where your day actually goes? This app watches so you don't have to. It silently tracks every app, every tab, every rabbit hole — then shows you the brutal truth.

**100% local. 100% private. 100% honest.**

---

## What it does

It runs quietly in the background on your Mac, sampling your active window every 3 seconds. At the end of the day, you get a full breakdown of where your time *actually* went — not where you *think* it went.

## The full feature list (yes, it does all of this)

| Feature | What it does |
|---|---|
| **App tracking** | Detects your active window every 3 seconds |
| **Browser tracking** | Captures URLs from Chrome, Safari, Brave, Arc, Firefox, Edge |
| **Native desktop app** | Opens in a real macOS window — no browser needed |
| **Live dashboard** | Real-time web dashboard with daily, weekly & monthly views |
| **Productivity score** | Rates your day — are you working or "working"? |
| **Usage alerts** | "You've been on YouTube for 45 minutes" |
| **Focus mode** | Blocks distracting apps/sites for a set duration |
| **Pomodoro timer** | 25min work / 5min break cycles |
| **Daily goals** | Set targets like "4hrs of coding" |
| **Categories** | Group apps into Work, Social, Entertainment, etc. |
| **Projects** | Map apps + sites to specific projects |
| **Week vs week** | Compare this week to last week (or any two weeks) |
| **Streaks** | "5 days in a row hitting your goal" |
| **Heatmap** | Your most productive hours at a glance |
| **Break reminders** | "You've been at it for 2 hours, take a walk" |
| **AI insights** | "You spent 40% more time on Slack this week" |
| **Email reports** | Send daily/weekly/monthly reports to anyone |
| **CSV / PDF export** | Your data, your way |
| **Menubar widget** | Live stats in your macOS menubar |
| **Auto-start** | Starts tracking when you log in |

## Get started

```bash
git clone https://github.com/nehaai/Time-Calculator.git
cd Time-Calculator
pip install -e .
```

### Option 1: Native desktop app (recommended)

```bash
timecalc app            # Opens dashboard in a native macOS window
```

No browser, no localhost URL — just a clean native window with your full dashboard.

### Option 2: Browser dashboard

```bash
timecalc start          # Start tracking in background
timecalc live           # Open dashboard at localhost:7777
```

### Build as a standalone .app

```bash
pip install pyinstaller
pyinstaller app.spec
```

This creates `dist/SoThatsWhereMyTimeWent.app` — drag it to Applications and double-click to run.

## Other commands

```bash
timecalc stop           # Stop tracking
timecalc status         # Check if running
timecalc report         # Today's report (terminal)
timecalc report --week  # Weekly report
timecalc report --month # Monthly report
timecalc autostart --install  # Auto-start on login
```

## Requirements

- macOS 12+
- Python 3.10+
- `pywebview` (installed automatically with `pip install -e .`)
- Grant Accessibility permission to your terminal app or the .app (System Settings > Privacy & Security > Accessibility)

## Privacy

Your data never leaves your machine. Everything is stored locally at `~/.timecalc/`. No accounts, no cloud, no telemetry. Just you and the uncomfortable truth about your screen time.

## License

MIT
