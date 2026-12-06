# Broodline

Broodline is a Django full-stack app for beekeepers with a LangChain tool-calling agent. Log hive inspections, mite washes, and treatments, see which hives need opening first, and describe an inspection to the agent in plain words — it records it through the same rules as the web forms.

## Stack

- Python 3.10+
- Django 5.2
- SQLite
- LangChain / LangGraph OpenAI agent
- Django templates + forms
- pytest-django

## Features

- Yards and hives with status `active` / `queenless` / `dead`, box count, and queen year
- Inspections: queen seen, eggs seen, brood and honey frames, queen cells, temperament, mites per 100 bees
- Treatments with start and end dates; overlapping treatments on one hive are refused
- Health rules, shared by the board, hive pages, and agent:
  - inspect weekly April–September, every three weeks otherwise; overdue hives raise an alert
  - mites 2+/100 → watch, 3+/100 → alert unless a treatment is running; washes older than 45 days are ignored
  - queen cells with 6+ brood frames → swarm risk alert; fewer → possible supersedure
  - no queen or eggs seen → watch; two inspections in a row → hive is marked queenless automatically, and back to active once eggs appear
  - defensive temperament → watch
- Hive board sorted by urgency, with yard, status, search, and "needs attention" filters
- Agent tools: list yards and hives, brief a hive, history, log inspection, start treatment, plan today's round
- Agent chat page with session history
- Django admin for yards, hives, inspections, and treatments
- Demo apiary seeded with dates relative to today

## Architecture

```
Browser
  │
  ├── Django views / templates  (board, hive page, forms)
  └── Agent chat view
          │
          ▼
    LangChain create_agent
          │
          ├── list_yards / list_hives / brief_hive / hive_history
          ├── log_inspection / start_treatment
          └── inspection_round
                │
                ▼
   apiary.services (writes)  ·  apiary.health (flags, due dates)
                │
                ▼
           Django ORM (SQLite)
```

Views and agent tools both call `apiary.services` to write and `apiary.health` to judge a hive, so the agent can't log anything the forms would refuse. The rules take `today` as an argument, which keeps the tests independent of the calendar.

## Project layout

```
broodline/
├── config/
├── apiary/
│   ├── agent/            # tools.py, service.py
│   ├── management/commands/seed_hives.py
│   ├── tests/
│   ├── health.py         # flags, intervals, board ordering
│   ├── services.py       # log_inspection, start_treatment
│   ├── models.py
│   └── views.py
├── templates/
├── static/css/
├── manage.py
├── requirements.txt
├── .env.example
├── LICENSE
└── README.md
```

## Setup

```bash
git clone https://github.com/<your-username>/broodline.git
cd broodline

python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env   # macOS/Linux: cp .env.example .env
# set OPENAI_API_KEY in .env for the agent page

python manage.py migrate
python manage.py seed_hives
```

## Run

```bash
python manage.py runserver
```

- Board: http://127.0.0.1:8000/
- Agent: http://127.0.0.1:8000/agent/
- Admin: http://127.0.0.1:8000/admin/

Optional:

```bash
python manage.py createsuperuser
```

## Seed data

| Hive | Yard | What the board shows |
|------|------|----------------------|
| `H01` | Orchard | Healthy, marked 2026 queen |
| `H02` | Orchard | Overdue inspection, mites 3.6/100 untreated |
| `H03` | Orchard | Swarm risk: 3 queen cells with 7 brood frames |
| `R01` | Rooftop | Queenless after two inspections without eggs, defensive |
| `R02` | Rooftop | Mites 3.2/100, oxalic acid treatment running |
| `R03` | Rooftop | Dead out |

## Agent prompts to try

- What should I check today?
- Brief H02 — is it safe to wait another week?
- Opened H01 just now: queen seen, eggs, 6 frames of brood, 5 of honey, calm. Wash came back 1.5.
- Started oxalic vapour on H02 today for 3 weeks
- Which rooftop hives have problems?

## Tests

Rule, service, view, and tool tests do not need an API key:

```bash
pytest
```

## License

MIT
