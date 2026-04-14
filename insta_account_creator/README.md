# InstaCreator - Instagram Account Factory

A completely separate tool to bulk create Instagram accounts using Selenium and temp-mail automation.

## Setup & Run

```bash
cd insta_account_creator
.\START_CREATOR.bat
```

Then open: **http://localhost:8001/dashboard**

> Main farm runs on port **8000**. This tool runs on port **8001**. They are completely independent.

## Output

Created accounts are saved to: `data/created_accounts.txt`

Format: `username:password:email` (one per line)

## Features

- Random identity generation (name, username, password, DOB)
- Temp email via Guerrilla Mail (no registration needed)
- Selenium-based signup automation
- Proxy support (reads from main farm's proxies or set manually)
- Job queue — run multiple batches
- Download `created_accounts.txt` directly from dashboard

## Notes

- Instagram actively fights automation. Expect some failures.
- Use proxies for better success rate (rotating residential proxies work best)
- Each account creation takes ~2-5 minutes (manual steps + email verification)

## File Structure

```
insta_account_creator/
├── app.py                  # FastAPI backend (port 8001)
├── creator.py              # Selenium signup automation
├── requirements.txt        # Dependencies
├── START_CREATOR.bat       # Launch script
├── utils/
│   ├── identity.py         # Random identity generator
│   └── tempmail.py         # Guerrilla Mail API wrapper
├── frontend/
│   ├── index.html          # Dashboard UI
│   ├── app.js              # Frontend logic
│   └── styles.css          # Styles
└── data/
    ├── created_accounts.txt # username:password:email
    └── jobs.json           # Job history
```
