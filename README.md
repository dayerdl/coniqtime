# ConiqTime – Time tracking check-in

Python project for the [ConiqTime](https://coniqtime.vercel.app) web app: clock in, clock out, list time entries, and an optional scheduler that runs at 09:00, 14:00, 15:00 and 18:00 (Europe/Madrid) on weekdays.

## Setup

```bash
cd python-project
python -m venv venv
source venv/bin/activate   # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Credentials

Use a `.env` file (do not commit it):

```bash
cp .env.example .env
# Edit .env and set CONIQTIME_EMAIL and CONIQTIME_PASSWORD
```

Or export in the shell:

```bash
export CONIQTIME_EMAIL=your_email@example.com
export CONIQTIME_PASSWORD='your_password'
```

## Run

### Manual clock-in / clock-out

```bash
# Start a time entry (clock in)
python coniqtime_checkin.py --clock-in

# End the current time entry (clock out)
python coniqtime_checkin.py --clock-out

# List your time entries
python coniqtime_checkin.py --list
```

### Scheduler (automatic daily)

A background daemon that clocks in and out at fixed times every weekday:

| Time  | Action    |
|-------|-----------|
| 09:00 | Clock in  |
| 14:00 | Clock out (lunch) |
| 15:00 | Clock in  |
| 18:00 | Clock out |

**Run in foreground:**

```bash
python coniqtime_scheduler.py
```

**Install as macOS background service (launchd):**

```bash
# Edit com.coniqtime.scheduler.plist: replace __WORKING_DIR__ with full path to python-project
cp com.coniqtime.scheduler.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.coniqtime.scheduler.plist

# Check status
launchctl list | grep coniqtime

# View logs
tail -f logs/coniqtime_scheduler.log

# Stop and uninstall
launchctl unload ~/Library/LaunchAgents/com.coniqtime.scheduler.plist
rm ~/Library/LaunchAgents/com.coniqtime.scheduler.plist
```

**Run via GitHub Actions (scheduled):**

A workflow runs the same clock-in/clock-out actions on a schedule (weekdays at 09:00, 14:00, 15:00, 18:00 Madrid time, using UTC cron). Add these **repository secrets** in GitHub: `CONIQTIME_EMAIL`, `CONIQTIME_PASSWORD`. The workflow is in `.github/workflows/scheduler.yml` and can also be triggered manually from the Actions tab.

The scheduler uses Europe/Madrid timezone, polls every 30 seconds, runs only on weekdays, and fires each slot once per day (1-hour tolerance).

## Project structure

- `coniqtime_checkin.py` – ConiqTime API client (login, clock-in, clock-out, list) and CLI
- `coniqtime_scheduler.py` – Daemon for automatic clock-in/out at 09:00, 14:00, 15:00, 18:00
- `com.coniqtime.scheduler.plist` – macOS launchd configuration (optional)
- `.github/workflows/scheduler.yml` – GitHub Action for scheduled clock-in/out (weekdays)
- `requirements.txt` – Dependencies
- `.env.example` – Example environment variables
- `README.md` – This file
