# Style Matrix System

A garments production-planning chatbot. Type a style name like `POLO-2041`
and get the full picture in one card: buyer, SMV, order and balance quantity,
hourly output, daily and monthly target, delivery date, days left, and the
style image.

I built it from my own experience as a production planner in a garments
factory, where this information was spread across many Excel sheets.

## Features
- Style lookup by exact name, partial name, or a name inside a sentence
- Short AI summary written by a local model (Ollama, qwen3:0.6b). Every
  number comes from the database, and the summary is checked against it
- Admin panel: login, add / edit / delete styles, duplicate check, dashboard
- Excel import and export
- Voice search
- Runs fully offline on a normal laptop, with no cloud and no API keys
- Automated tests with pytest

## Tech stack
Python, FastAPI, TinyDB, Ollama, HTML / CSS / JavaScript, Tailwind CSS, OpenPyXL

## Screenshots
(add 3-4 screenshots here: chat card, admin dashboard, Excel import)

## Run it
See the setup steps below, or double-click `setup.bat`, then `run.bat`.
