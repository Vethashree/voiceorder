# VoiceOrder

**Tamil voice order-taking for FMCG distributors.**

A salesman stands in a shop and says the order in Tamil, English or Tanglish:

> "முருகன் ஸ்டோர்ஸ், ரெண்டு கிலோ அரிசி, மூணு பாக்கெட் பால்"

The order appears instantly on the distributor's office dashboard, with prices, GST, stock and sales updated automatically.

## Tech stack

| Part | Technology |
|---|---|
| Backend | Python 3 + FastAPI |
| Database | SQLite (built into Python) |
| Speech-to-text | Chrome's built-in Web Speech API (`ta-IN`, `en-IN`) |
| Order understanding | **Custom parser written from scratch** (`app/parser.py`) |
| Fuzzy matching | **Levenshtein distance written from scratch** (`app/fuzzy.py`) |
| Frontend | Plain HTML, CSS, JavaScript (no framework) |
| Tests | pytest (23 tests) |

## Run it

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Mac / Linux
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000 in **Google Chrome**.

- Salesman app: http://localhost:8000/salesman
- Office dashboard: http://localhost:8000/office
- API docs (auto-generated): http://localhost:8000/docs

Run the tests with `pytest -v`.

Delete the `data` folder to reset the database to fresh demo data.

## Project structure

```
voiceorder/
├── app/
│   ├── main.py        web server + API routes
│   ├── parser.py      Tamil/English order parser (the core logic)
│   ├── fuzzy.py       Levenshtein edit distance + similarity
│   ├── database.py    SQLite tables, orders, stock, dashboard queries
│   └── seed.py        demo shops, products, salesmen (edit these!)
├── static/
│   ├── index.html     home page
│   ├── salesman.html  + salesman.js   phone app with voice input
│   ├── office.html    + office.js     live office dashboard
│   └── style.css
├── tests/
│   ├── test_parser.py   sentence accuracy tests
│   └── test_api.py      order, stock and status tests
└── requirements.txt
```

## How the parser works

1. **Tokenize** — lowercase, split `2kg` into `2 kg`, strip the Tamil "-um" suffix (அரிசியும் → அரிசி + "and").
2. **Detect shop** — fuzzy-match the first words against shop names and aliases.
3. **Split into items** — handles both "quantity first" (*rendu kilo arisi*) and "item first" (*அரிசி ரெண்டு கிலோ*) orders, even mixed in one sentence, and splits products said back-to-back.
4. **Read quantity** — Tamil, Tanglish and English number words, compound numbers (இருபத்தி ஐந்து = 25), fractions (அரை = 0.5, ஒன்றரை = 1.5) and digits.
5. **Read unit** — kilo, packet, box, litre, gram, dozen …
6. **Match product** — Levenshtein similarity against every product alias, so mis-heard words like "arsi" still match "arisi".
7. **Convert units** — "500 gram" of a product sold per kg becomes 0.5 kg. An impossible unit ("5 box rice") is flagged for checking.

Every item gets a status: **matched** (confident), **check** (please confirm) or **unknown** (choose the product by hand).

## Safety rules built in

- Prices and GST always come from the database, never from the phone.
- An order is saved in one transaction: if any item is out of stock, nothing is saved.
- Status can only move forward: new → packed → dispatched → delivered. Cancelling puts stock back.

## Deploy online (free, on Render)

1. Upload these project files to a new GitHub repository (not `.venv` or `data`).
2. On render.com: **New → Web Service** → pick the repository, then set:
   - Language: **Python 3**
   - Build command: `pip install -r requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Instance type: **Free**, region **Singapore** (closest to India)
3. The live link looks like `https://voiceorder-xxxx.onrender.com`.

Notes on the free plan:
- The app sleeps after 15 minutes with no visitors; the next visit takes about a minute to wake it.
- Saved orders are wiped when it sleeps or redeploys; it restarts with fresh demo data.
- Times always use Indian Standard Time, even though Render's servers run on UTC.
