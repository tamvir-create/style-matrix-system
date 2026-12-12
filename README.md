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

.bat`.

## Demo Video

# Hi, I'm Tamvirul 👋
Learning AI chatbot development. Aspiring AI Engineer.

## Featured Project

### Style Matrix System

[Demo Video](https://youtu.be/djHoSbkaJ9c) | [Source Code](https://github.com/tamvir-create/style-matrix-system)




## Screenshots

![Style card](doc/screenshoots/01-chat-style-card.png)
![Admin styles table](doc/screenshoots/02-admin-styles-table.png)
![Admin dashboard](doc/screenshoots/03-admin-dashboard.png)
![Inputed styles](doc/screenshoots/4.%20Inputed%20Styles.png)
![Excel import and export](doc/screenshoots/5.%20Excel%20file%20export%20inport.png)
