---
title: Mock Interview Coach
emoji: 🎤
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 6.26.0
python_version: "3.12"
app_file: app.py
pinned: false
---

# AI Mock Interview Coach

An AI-powered mock interview app built with the OpenAI Agents SDK and Google Gemini.

Enter your target role, domain or topic, and experience level. Choose three to six questions. The AI interviewer asks
questions one at a time (with memory of your previous answers), evaluates each response
(correctness, clarity, relevance, depth, and an originality/copy-paste check), and produces a
full coaching report at the end.

The report includes an example answer and correctness score for every question. Strengths
are linked to exact quotes from submitted answers and measurable answer-quality criteria.
Behavioral examples are illustrative and technical answers explain the relevant concepts.

## Gemini quotas

All agent requests, including tool follow-ups, use a persistent SQLite request ledger.
The two approved Flash-Lite models each have a conservative local ceiling of 12 requests
per minute and 450 per Pacific-time day. The client waits and switches between the models
when capacity is low. Provider quota errors trigger a cooldown and daily exhaustion is
shown as a friendly message. A busy request can be retried without losing the interview.

The ledger is local to this deployment. Use `GEMINI_QUOTA_DB` to set its path. Other apps
using the same Google project will also consume its provider quota, so separate hosted
apps need a shared quota service for coordinated budgeting.

## Run locally

With Python 3.12 and uv installed, run these commands from the project directory.

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
cp .env.example .env
```

Fill in your credentials in `.env` and start the app.

```sh
.venv/bin/python app.py
```

If you already have the agents course environment and credentials, use the existing
virtual environment to try the copied application locally.

```sh
"$HOME/Desktop/Apps/agents/.venv/bin/python" -m dotenv \
  -f "$HOME/Desktop/Apps/agents/.env" run -- \
  "$HOME/Desktop/Apps/agents/.venv/bin/python" app.py
```

## Environment variables and Space secrets

- `GOOGLE_API_KEY`
- `GOOGLE_BASE_URL` (`https://generativelanguage.googleapis.com/v1beta/openai`)
- `SERPER_API_KEY` (optional - enables the verbatim web-match check)
- `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` (optional - sends the final report to Telegram)

## Deploy on Render Free

The repository includes `render.yaml` and `.python-version` for a free Python web service. Render reads the `PORT` environment variable, and `app.py` binds Gradio to that port on `0.0.0.0`.

1. Push this project to a GitHub repository. Keep `.env`, API keys, and SQLite files out of Git; `.gitignore` excludes them.
2. In Render, create a new Blueprint from the repository and review the free web service in `render.yaml`.
3. During the first Blueprint setup, enter `GOOGLE_API_KEY`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID` as secret environment variables. The Telegram pair sends a completed interview summary to the configured owner's chat. Set `SERPER_API_KEY` in the service's Environment settings only if verbatim web checking is wanted.
4. Open the public service URL after the deploy succeeds. Complete a three-question interview, check that the report appears, and confirm that the configured Telegram chat receives one summary. Check the Render logs if a request fails.

Render's free service sleeps after inactivity and can restart at any time. An interrupted interview must be restarted. Its local SQLite quota ledger also resets on restart, so the actual Gemini project quotas remain the final limit; check those limits in Google AI Studio before sharing the link widely. The service may take about a minute to wake after sleeping.
