# SoThatsWhereMyTimeWent

A macOS desktop time tracker that monitors your app usage, browser activity, and productivity — all stored 100% locally.

## Features

- **Automatic app tracking** — detects the active window every 3 seconds
- **Browser tracking** — captures URLs and domains from Chrome, Safari, Brave, Arc, Firefox, Edge
- **Live dashboard** — web UI at `localhost:7777` with daily/weekly/monthly views
- **Productivity scoring** — auto-categorizes apps as productive, neutral, or distracting
- **Usage alerts** — get notified when you spend too long on specific apps or sites
- **Focus mode** — block distracting apps/sites for a set duration
- **Pomodoro timer** — built-in 25/5 timer with session tracking
- **Daily goals** — set targets like "4hrs coding" and track progress
- **Categories & projects** — group apps into categories and map them to projects
- **Comparisons** — week vs week, month vs month trend analysis
- **Streaks** — track consecutive days of hitting your goals
- **Heatmap** — see your most productive hours and days
- **Break reminders** — alerts after extended work sessions
- **AI insights** — local pattern analysis with weekly summaries
- **Email reports** — send reports to yourself or others with CSV attachments
- **CSV/PDF export** — download your data anytime
- **Menubar widget** — native macOS menubar showing live stats
- **Auto-start on login** — LaunchAgent integration

## Install

```bash
git clone https://github.com/YOUR_USERNAME/SoThatsWhereMyTimeWent.git
cd SoThatsWhereMyTimeWent
pip install -e .
```

## Quick Start

```bash
timecalc start          # Start tracking (background)
timecalc stop           # Stop tracking
timecalc status         # Check if running
timecalc report         # Today's report
timecalc report --week  # Weekly report
timecalc report --month # Monthly report
timecalc live           # Open dashboard at localhost:7777
```

## Dashboard

```bash
timecalc live
# Open http://127.0.0.1:7777
```

## Auto-start on login

```bash
timecalc autostart --install
```

## Requirements

- macOS 12+
- Python 3.10+
- Accessibility permission for your terminal app (System Settings > Privacy & Security > Accessibility)

## Privacy

All data is stored locally at `~/.timecalc/`. Nothing is sent to any server. Your usage data never leaves your machine.

## License

MIT
