# Romco CRM

A lightweight CRM (Customer Relationship Management) desktop web app 
built for a small business to manage leads, follow-ups, and deals.

## Features
- Add, edit, and search customers
- Track sales pipeline phases (Lead → Phase 2 → Factory Visit → Deal Done)
- Follow-up to-do list with date filters
- Analytics dashboard (state-wise, source-wise, phase distribution, monthly trends)
- Factory visit and deal tracking with history

## Tech Stack
- **Backend:** Python, Flask, Flask-SQLAlchemy
- **Database:** SQLite
- **Frontend:** HTML, CSS, Jinja2 templates
- **Packaging:** PyInstaller (for desktop deployment)

## How to Run Locally

1. Clone the repository:
```bash
   git clone https://github.com/veermehta270/romco-crm.git
   cd romco-crm
```

2. Create a virtual environment and install dependencies:
```bash
   python -m venv venv
   source venv/bin/activate      # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
```

3. Run the app:
```bash
   python app.py
```

4. Open your browser at `http://127.0.0.1:5000`

## Screenshots
*(Add screenshots here)*

## Notes
- The SQLite database file is excluded from this repository (contains client data).
- On first run, the database is automatically created via SQLAlchemy's `db.create_all()`.