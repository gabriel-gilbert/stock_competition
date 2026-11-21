# AGENTS.md

## Goal
A website for a class stock competition. Each student gets the same amount of pretend cash, buys and sells real stocks at real (delayed) prices, and a leaderboard shows who is winning. Everything must be free: no paid services, only the AI agents we already have.

## Stack
- **Python 3** and **Streamlit**: the website, written in plain Python.
- **yfinance**: free stock prices from Yahoo Finance.
- **Supabase (free tier)**: online database for players, trades and portfolios, so data survives restarts and everyone sees the same leaderboard.
- **Streamlit Community Cloud (free)**: hosting, so classmates can open it with a link.

## How to run
(To be filled in once the app exists.)
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Rules
- Check the current branch first. Never change main unless I explicitly say so. Work on the task's branch (reuse it if it exists, else create feature/x or fix/x from up-to-date main), commit there. Pushing branches is fine.
- Merge or push to main only with my approval. Delete the branch after merging.
- Never commit secrets.
- If I say "plan": plan and wait for my OK. Otherwise just build.
- Test before saying done. Explain simply, I'm a beginner.
- End of session: update Current state, Decisions, Lessons, and add a PROGRESS.md entry.

## Lessons
- (none yet)

## Current state
- **Done:** Project setup (git, docs, private GitHub repo).
- **In progress:** nothing (branch: main)
- **Next:** Basic app on `feature/basic-trading`: sign up, buy/sell with pretend cash, portfolio page.

## Decisions
| Date | Decision | Why |
|------|----------|-----|
| 2026-11-21 | Python + Streamlit + yfinance + Supabase free tier, hosted on Streamlit Community Cloud | All free, beginner-friendly (only Python), shared online data so the whole class sees one leaderboard |
