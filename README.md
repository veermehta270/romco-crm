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

## Notes
- The SQLite database file is excluded from this repository (contains client data).
- On first run, the database is automatically created via SQLAlchemy's `db.create_all()`.

## Preview
<img width="1919" height="1089" alt="image" src="https://github.com/user-attachments/assets/eef40cd1-3119-430a-8e0a-059bed9c41b6" />
<img width="1919" height="1090" alt="image" src="https://github.com/user-attachments/assets/4366a404-d3ea-4253-b009-5e0d44bebe98" />
<img width="1910" height="1011" alt="image" src="https://github.com/user-attachments/assets/10833508-e7a0-4b01-bb6e-66af5cf2b039" />
<img width="1909" height="1040" alt="image" src="https://github.com/user-attachments/assets/df473dff-449b-416c-91a7-24b3106f1c69" />
<img width="1918" height="916" alt="image" src="https://github.com/user-attachments/assets/a150bcec-7545-42b1-b7d7-fcd82495730c" />
<img width="1863" height="1035" alt="image" src="https://github.com/user-attachments/assets/5745120e-636f-4864-a6e4-b2fac0948285" />
<img width="1865" height="1038" alt="image" src="https://github.com/user-attachments/assets/2f391081-b166-48fc-9ae6-55eefe0e3bbb" />

