# Telegram Bot Deployment Guide (Render + GitHub)

A modular Python Telegram bot built with `python-telegram-bot` (v20+), `aiohttp`, and `SQLite`, featuring role-based access control, channel membership checks, referral tracking, rate limiting, and an admin management panel.

## Project Structure

```text
.
├── bot.py               # Main Telegram bot application
├── requirements.txt     # Python dependencies
├── render.yaml          # Render Blueprint deployment configuration
├── .env.example         # Environment variable template
├── .gitignore           # Git ignore rules
├── hosting.txt          # Step-by-step hosting checklist
└── README.md            # Project documentation
```

## Features

- **Role & Tier System**: Standard user tier with daily rate limits and extended tier access.
- **Admin Control Panel**: Manage users, protected entries, forced-join channels, broadcasts, and recent activity logs.
- **Referral System**: Automatic tracking and reward allocation via deep-link start parameters (`/start ref_<user_id>`).
- **Persistent Storage**: SQLite database (`stallion_premium.db` by default) for users, logs, and settings.

## Local Setup

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd <your-repo-folder>
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and fill in your `BOT_TOKEN` and `ADMIN_ID`.

5. **Run the bot**
   ```bash
   python bot.py
   ```

## Hosting on Render via GitHub

1. Push this repository to a GitHub repository (make sure `.env` and `*.db` are not committed).
2. Log in to [Render](https://render.com) and click **New +** -> **Blueprint** (or **Background Worker**).
3. Connect your GitHub repository. Render will automatically detect `render.yaml`.
4. Add the required secret environment variables (`BOT_TOKEN`, `ADMIN_ID`) in the Render dashboard.
5. Deploy the service. Check the **Logs** tab in Render to confirm the bot has started polling.

> **Note on SQLite Persistence on Render:** Render's default filesystem is ephemeral across deploys/restarts. To preserve your SQLite database across redeploys, attach a Render Persistent Disk mounted at `/var/data` and set `DB_NAME=/var/data/stallion_premium.db` in your environment variables.
