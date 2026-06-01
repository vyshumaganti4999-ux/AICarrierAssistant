# Career Pilot

AI-powered career assistant built with **Flask + SQLite + Groq**.

## Features
- Login / Signup (SQLite, password hashed)
- Profile + Resume upload (PDF/DOCX/TXT)
- Sidebar dashboard with 8 AI agents powered by Groq:
  1. Resume Analyzer
  2. Job Finder
  3. Job Matcher (match score)
  4. Resume Optimizer (ATS friendly)
  5. Cover Letter Generator
  6. Interview Coach
  7. Skill Gap Analyzer + roadmap
  8. Email Assistant
- Application Tracker (Applied / Interview / Offer / Rejected)
- Glassmorphism UI, dark theme, smooth animations
- Logout returns to login page

## Run

```bash
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000

Groq API key is already configured inside `app.py`.
