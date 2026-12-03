# Style Matrix System

A locally hosted garments production planning chatbot. Type or say a style name and get every stored detail about that style as an organized card: buyer, SMV, order and balance quantity, hourly output (PCS), daily and monthly targets, delivery date with days left, image and notes.

- **Runs on your own PC.** No cloud AI, no online database.
- **Never guesses.** Every number comes from the database. Anything not stored is shown as "Not in database".
- **Private admin panel.** Only the admin can add, edit, delete, import or export.

| Part | Technology |
|---|---|
| Backend | Python + FastAPI |
| Database | TinyDB (one JSON file: `data/style_matrix_db.json`) |
| Local AI | Ollama + `qwen3:0.6b` |
| Frontend | HTML, CSS, JavaScript, Tailwind CSS |
| Excel | OpenPyXL |

---

## 1. What you need

1. **Windows 10 or 11**
2. **Python 3.11 or 3.12** (64-bit). Download from <https://www.python.org/downloads/windows/>.
   During installation tick **"Add python.exe to PATH"**.
3. **Ollama** (optional but recommended, for the AI notes): <https://ollama.com/download/windows>
4. **Chrome or Edge** (needed for voice search; typing works in any browser)
5. Internet **once**, to install the packages and download the model. Afterwards the app works offline (voice search is the one exception, see section 6).

Disk space: about 600 MB for the model plus 150 MB for Python packages.

---

## 2. Install (step by step)

1. Unzip the project, for example to `C:\StyleMatrix\`.
2. Double-click **`setup.bat`**. It will:
   - create a private Python environment (`.venv`)
   - install the packages from `requirements.txt`
   - create your settings file `.env` (copy of `.env.example`)
   - save Tailwind CSS locally so the pages work offline
   - download the AI model with `ollama pull qwen3:0.6b` (if Ollama is installed)
3. Open **`.env`** in Notepad and **change `ADMIN_PASSWORD`**.
4. Double-click **`run.bat`**. A browser opens at <http://localhost:8000>.

Keep the black `run.bat` window open while people use the system. Close it (or press `Ctrl+C`) to stop.

### Daily use
Just double-click `run.bat`. The chatbot is at `http://localhost:8000/`, the admin panel at `http://localhost:8000/admin`.

---

## 3. Admin login

| | |
|---|---|
| Address | <http://localhost:8000/admin> |
| Username | `admin` |
| Password | `Admin@12345` |

**These are defaults. Change them** in `.env` (`ADMIN_USERNAME`, `ADMIN_PASSWORD`) and restart. The dashboard shows a yellow warning while the default password is in use.

Want to avoid storing the password as plain text? Run `.venv\Scripts\python.exe scripts\hash_password.py`, type a new password, and paste the printed `ADMIN_PASSWORD=pbkdf2$...` line into `.env`.

Security built in: signed `HttpOnly` session cookie, 5 wrong passwords lock the sign-in for 5 minutes, every change request needs a security header, all write routes check the session, uploaded images are re-encoded and size-limited.

---

## 4. Ollama configuration

```text
ollama pull qwen3:0.6b        (download the model, one time)
ollama list                   (qwen3:0.6b should appear)
```

Ollama normally starts with Windows and listens on `http://localhost:11434`. The defaults in `.env` already match:

```text
AI_ENABLED=true
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen3:0.6b
OLLAMA_TIMEOUT=60
```

The pill in the top-right of the chatbot shows the status: **AI ready**, **AI offline** (Ollama not running), or **AI model missing**.

**What the AI does, and what it never does**

- It helps find a style name inside a long sentence ("can you show me the status of polo 2041 please"). This is only tried when normal matching fails.
- It writes one short summary line under each card. The line is checked against the database: if it contains a number that is not in the record, it is thrown away and a fixed template sentence is shown instead.
- It never supplies data. Cards are built straight from the database, so the chatbot works fully even if Ollama is stopped.

**Slow or small PC (for example 4 GB RAM)**: `qwen3:0.6b` is the smallest Qwen3 model and fits, but the first answer can take 20-60 seconds while the model loads. Cards appear instantly; only the summary line waits. Close other heavy programs, keep `OLLAMA_TIMEOUT=60` or higher, or set `AI_SUMMARY=false` and `AI_QUERY_EXTRACTION=false` to skip the AI completely.

---

## 5. Using the chatbot

- Type a style name and press **Search**: `POLO-2041`, `polo 2041` and `polo2041` all find the same style.
- **Partial names work**: `polo` lists every style containing "polo".
- Full sentences work: "show me details of hood-3302".
- If nothing matches, you get a clear message and "did you mean" suggestions. Nothing is invented.
- Try `list styles`, `how many styles`, or `help`.

Each card shows: image, style name, category, buyer, fabric, **approximate hourly output (PCS / hour)**, order quantity, balance quantity, daily target, monthly target, SMV, PCD, delivery date and **days left** (calculated from the delivery date; shows "Overdue by N days" after the date). Missing values appear as dashed "Not in database" tiles, with a list of what is missing.

---

## 6. Voice search

Click the microphone, allow the microphone when the browser asks, and say the style name. The result appears automatically. Choose **English** or **বাংলা** next to the box.

Please know:

- Works in **Chrome and Edge** (not Firefox).
- The browser sends the audio to its own speech service (Google or Microsoft), so **voice recognition needs internet**. Typing and everything else stay fully local.
- Use `http://localhost:8000`. Browsers block the microphone on plain `http://192.168...` addresses.
- Speech engines may write letters or digits differently ("POLO 2041"). Spaces, dashes and capitals are ignored, so this still matches.

---

## 7. Admin panel guide

Open `/admin` and sign in.

- **Dashboard**: total styles, total order and balance quantity, data completeness, deliveries due within 14 days, overdue styles, duplicate groups, charts by category and buyer, next deliveries.
- **Styles**: search, sort, add, edit, delete. Only **Style name** is required. Leave unknown fields empty so the chatbot reports them as missing.
- **Add / edit form**: upload a style image (JPG, PNG, WEBP, GIF up to 5 MB; it is resized and stored in `data/uploads/`). The button *Fill daily and monthly targets from hourly output* is a helper for you: it fills the boxes with `hourly x WORKING_HOURS_PER_DAY` and `daily x WORKING_DAYS_PER_MONTH` (defaults 8 and 26, set in `.env`). You review and save; the chatbot only ever shows saved values.
- **Duplicates**: style names are compared ignoring capitals, spaces and dashes. Adding or renaming to an existing name is refused, and the Duplicates page finds any that already exist (for example from old data).
- **Excel import / export**: see below.
- **Remove demo data**: the first start loads 8 demo styles (flagged as demo). Remove them with one click when you start real work, or set `SEED_SAMPLE_DATA=false` before the first start.

### Excel

- **Export all styles** gives an `.xlsx` with every record. It doubles as a backup.
- **Download blank template** gives the correct headers and an instruction sheet.
- **Import**: only `.xlsx`. Header names are flexible (`Style`, `Style No`, `Qty`, `Buyer`, `Delivery`, `Hourly Output`, ... all recognised). Dates can be real Excel dates or text such as `31/12/2026` (day first) or `2026-12-31`.
  - *Skip existing styles* (default): styles already in the database are left untouched.
  - *Update existing styles*: filled cells replace the stored values; empty cells change nothing.
  - You get a report: added, updated, skipped, plus every row with an error and why.
  - A backup of the database is saved in `data/backups/` before each import.
- `data/sample_import.xlsx` is a ready-made example (2 new styles + 1 duplicate of a demo style).
- Images cannot be imported from Excel; add them in the Admin panel.

---

## 8. Let other PCs use it (factory network)

1. In `.env` set `HOST=0.0.0.0` and restart.
2. Find this PC's IP address (`ipconfig`, "IPv4 Address", e.g. `192.168.1.25`).
3. Other PCs open `http://192.168.1.25:8000`. Allow Python through Windows Firewall when asked.
4. Anyone who can reach the address can **read** styles in the chatbot; only the admin login can change data. Keep the admin password strong.

---

## 9. Your data and backups

| What | Where |
|---|---|
| Database | `data/style_matrix_db.json` |
| Style images | `data/uploads/` |
| Automatic backups (before import / demo removal) | `data/backups/` (last 10 kept) |
| Settings | `.env` |

To back up everything, copy the `data` folder. To move to another PC, copy the project folder (without `.venv`), then run `setup.bat` there.

---

## 10. Tests

Double-click `run_tests.bat` (installs `pytest` and `httpx`, then runs everything). The tests cover: admin login and lockout, access control, add / edit / delete, database persistence after restart, duplicate detection, image upload, Excel export / import round trip, chatbot exact and partial search, "not found" behaviour, missing-data handling, and the AI safety checks (using a fake Ollama server, so no model is needed).

---

## 11. Project structure

```text
run.py                  start the server
setup.bat / run.bat     Windows installer and launcher
.env.example            settings template (copy to .env)
requirements.txt
app/
  main.py               FastAPI app
  config.py             reads .env
  database.py           TinyDB wrapper
  security.py           admin login, sessions
  routers/              public.py (chatbot), admin.py (admin API)
  services/             styles, search, chat, ai, excel, images, seed
frontend/
  index.html            chatbot page
  admin.html            admin panel
  static/               css, js, images, vendor/tailwind.js
data/                   database, uploads, backups, sample data
scripts/                helper scripts (password hash, Tailwind download, sample files)
tests/                  automated tests
```

---

## 12. Troubleshooting

| Problem | Fix |
|---|---|
| `Python was not found` in setup | Install Python 3.11/3.12 and tick **Add python.exe to PATH**. Reopen the folder and run `setup.bat` again. If a Microsoft Store window opens, turn off the "python.exe" App execution alias in Windows Settings > Apps > Advanced app settings. |
| `pip install` fails / timeout | Check internet, run `setup.bat` again. Behind a company proxy, ask IT for pip access to pypi.org. |
| A package fails to build with a very new Python | Install Python 3.12 and delete the `.venv` folder, then run `setup.bat`. |
| `Address already in use` / port 8000 busy | Change `PORT=8001` in `.env`, restart. |
| Page opens but looks plain / unstyled | Tailwind was not saved. Connect to the internet and run `.venv\Scripts\python.exe scripts\setup_assets.py`, or just keep the PC online (the pages fall back to the Tailwind CDN). |
| Pill says **AI offline** | Start Ollama (Start menu > Ollama). Check `http://localhost:11434` in a browser says "Ollama is running". |
| Pill says **AI model missing** | Run `ollama pull qwen3:0.6b`. If you use another model, set `OLLAMA_MODEL` in `.env`. |
| AI note never appears / is slow | Normal on a small PC while the model loads. Raise `OLLAMA_TIMEOUT`, or set `AI_SUMMARY=false`. Cards and search are not affected. |
| Voice button is greyed out | Use Chrome or Edge. |
| "Microphone blocked" | Click the lock icon in the address bar, allow Microphone, and use `http://localhost:8000`. |
| "Voice recognition needs an internet connection" | Chrome/Edge send audio to an online speech service. Type the name instead. |
| Cannot sign in | Username and password come from `.env`. After editing `.env`, restart `run.bat`. After 5 wrong tries wait 5 minutes. |
| "Your session ended" | Sessions last `SESSION_HOURS` (12). Sign in again. |
| Excel import says "not an .xlsx file" | In Excel use File > Save As > **Excel Workbook (.xlsx)**. Old `.xls` and `.csv` are not supported. |
| Import says "Could not find a Style Name column" | Make sure the header row is in the first 10 rows and has a column named Style Name (or Style / Style No). Easiest: use the template. |
| Dates import wrongly | Use real Excel date cells, or text in `31/12/2026` (day first) or `2026-12-31` format. |
| "Style already exists" | Names ignore capitals, spaces and dashes. Open the existing style or use the Duplicates page. |
| Image upload refused | Use JPG, PNG, WEBP or GIF under 5 MB (`MAX_UPLOAD_MB`). |
| Database file looks corrupted | Stop the app, copy a file from `data/backups/` over `data/style_matrix_db.json`, start again. |
| Forgot the admin password | It is the `ADMIN_PASSWORD` line in `.env`. Edit it and restart. |
| Want to start fresh | Stop the app, delete `data/style_matrix_db.json` and the files in `data/uploads/`, start again. |

If something else goes wrong, the black `run.bat` window shows the error message. Read the last lines first.
