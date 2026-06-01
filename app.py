"""
Career Pilot - AI-powered career assistant
Flask + SQLite + Groq API with Voice Assistant Enhancements
"""
import os
import sqlite3
import json
from datetime import datetime
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, jsonify, flash, send_from_directory
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import requests

# Optional resume parsers
try:
    from PyPDF2 import PdfReader
except Exception:
    PdfReader = None
try:
    import docx
except Exception:
    docx = None

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "career_pilot.db")
UPLOAD_DIR = os.path.join(APP_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

GROQ_API_KEY = "your key "
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"

ALLOWED_EXT = {"pdf", "docx", "txt"}

app = Flask(__name__)
app.secret_key = "career-pilot-secret-key-change-me"
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10MB


# ----------------------------------------------------------------------------
# Database
# ----------------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS profiles (
        user_id INTEGER PRIMARY KEY,
        skills TEXT,
        experience TEXT,
        preferred_role TEXT,
        location TEXT,
        resume_filename TEXT,
        resume_text TEXT,
        summary TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        company TEXT,
        role TEXT,
        status TEXT,
        notes TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)
    conn.commit()
    conn.close()


init_db()


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def extract_text(path):
    ext = path.rsplit(".", 1)[-1].lower()
    try:
        if ext == "pdf" and PdfReader:
            r = PdfReader(path)
            return "\n".join((p.extract_text() or "") for p in r.pages)
        if ext == "docx" and docx:
            d = docx.Document(path)
            return "\n".join(p.text for p in d.paragraphs)
        if ext == "txt":
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
    except Exception as e:
        return f"(Could not parse file: {e})"
    return ""


def groq_chat(messages, temperature=0.6, max_tokens=1200):
    """Call Groq chat completion."""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    try:
        r = requests.post(GROQ_URL, headers=headers, json=body, timeout=60)
        if r.status_code != 200:
            return f"[Groq error {r.status_code}] {r.text[:300]}"
        return r.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        return f"[Request failed] {e}"


def get_profile(user_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM profiles WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else {}


# ----------------------------------------------------------------------------
# Auth Routes
# ----------------------------------------------------------------------------
@app.route("/")
def root():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not (name and email and password):
            flash("All fields are required.", "error")
            return redirect(url_for("signup"))
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users(name,email,password) VALUES(?,?,?)",
                (name, email, generate_password_hash(password)),
            )
            conn.commit()
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            conn.execute("INSERT INTO profiles(user_id) VALUES(?)", (user["id"],))
            conn.commit()
        except sqlite3.IntegrityError:
            flash("Email already registered.", "error")
            return redirect(url_for("signup"))
        finally:
            conn.close()
        flash("Account created. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ----------------------------------------------------------------------------
# Dashboard
# ----------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    profile = get_profile(session["user_id"])
    conn = get_db()
    apps = conn.execute(
        "SELECT * FROM applications WHERE user_id=? ORDER BY id DESC",
        (session["user_id"],),
    ).fetchall()
    conn.close()
    stats = {
        "applied": len(apps),
        "interview": sum(1 for a in apps if a["status"] == "Interview"),
        "offer": sum(1 for a in apps if a["status"] == "Offer"),
        "rejected": sum(1 for a in apps if a["status"] == "Rejected"),
        "pending": sum(1 for a in apps if a["status"] == "Applied"),
    }
    return render_template(
        "dashboard.html",
        profile=profile,
        applications=[dict(a) for a in apps],
        stats=stats,
        user_name=session.get("user_name"),
    )


# ----------------------------------------------------------------------------
# Profile + Resume upload
# ----------------------------------------------------------------------------
@app.route("/api/profile", methods=["POST"])
@login_required
def save_profile():
    uid = session["user_id"]
    skills = request.form.get("skills", "")
    experience = request.form.get("experience", "")
    preferred_role = request.form.get("preferred_role", "")
    location = request.form.get("location", "")

    resume_filename = None
    resume_text = None
    f = request.files.get("resume")
    if f and f.filename and allowed_file(f.filename):
        safe = secure_filename(f"{uid}_{f.filename}")
        path = os.path.join(UPLOAD_DIR, safe)
        f.save(path)
        resume_filename = safe
        resume_text = extract_text(path)

    conn = get_db()
    existing = conn.execute("SELECT * FROM profiles WHERE user_id=?", (uid,)).fetchone()
    if existing:
        fields = {
            "skills": skills,
            "experience": experience,
            "preferred_role": preferred_role,
            "location": location,
        }
        if resume_filename:
            fields["resume_filename"] = resume_filename
            fields["resume_text"] = resume_text
        sets = ", ".join(f"{k}=?" for k in fields)
        conn.execute(f"UPDATE profiles SET {sets} WHERE user_id=?", (*fields.values(), uid))
    else:
        conn.execute(
            """INSERT INTO profiles(user_id,skills,experience,preferred_role,location,resume_filename,resume_text)
               VALUES(?,?,?,?,?,?,?)""",
            (uid, skills, experience, preferred_role, location, resume_filename, resume_text),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "message": "Profile saved."})


# ----------------------------------------------------------------------------
# AI Agent endpoints
# ----------------------------------------------------------------------------
def context_block(profile):
    return (
        f"Candidate profile:\n"
        f"- Preferred role: {profile.get('preferred_role','')}\n"
        f"- Location: {profile.get('location','')}\n"
        f"- Skills: {profile.get('skills','')}\n"
        f"- Experience: {profile.get('experience','')}\n"
        f"- Resume excerpt: {(profile.get('resume_text') or '')[:2500]}\n"
    )


@app.route("/api/agent/<name>", methods=["POST"])
@login_required
def agent(name):
    profile = get_profile(session["user_id"])
    data = request.get_json(silent=True) or {}
    extra = data.get("input", "")

    prompts = {
        "analyze": "You are a resume analyzer. From the profile, extract technical skills, key projects, education, and experience. Then write a polished professional profile summary (5–7 sentences). Use clear headings and bullet points.",
        "jobs": "You are a job search agent. Based on the profile and preferences, suggest 6 realistic job openings (mix from LinkedIn, Indeed, Naukri, Internshala, and company career pages). For each: Company, Role, Location, Salary range, Experience required, Apply link (use a realistic platform URL). Use markdown.",
        "match": f"You are a job matching agent. For the role '{extra or profile.get('preferred_role','')}', compute a Match Score (0–100), list Strengths and Missing Skills in bullets.",
        "optimize": f"You are a resume optimizer. Rewrite the candidate's resume to be ATS-friendly for the target role '{extra or profile.get('preferred_role','')}'. Add relevant keywords and improve project descriptions. Output the full optimized resume.",
        "cover": f"You are a cover letter writer. Write a personalized, recruiter-professional cover letter for: {extra or profile.get('preferred_role','')}. Professional tone, ~300 words.",
        # Refactored for easy speech parse readability
        "interview": f"You are an expert interview coach. For role '{extra or profile.get('preferred_role','')}', generate  key technical questions,  HR questions, and  coding puzzle. Keep the answers separate, brief, and in simple spoken formatting styles so a voice synthesizer can read them comfortably without stuttering over complex punctuation symbols.",
        "gap": f"You are a career advisor. Identify skill gaps for target job '{extra or profile.get('preferred_role','')}'. Provide a learning roadmap with courses, certifications, and project ideas.",
        "email": f"You are an email assistant. Write 4 short professional emails (follow-up, HR response, interview request, thank-you) for context: {extra or 'recent application'}.",
    }
    if name not in prompts:
        return jsonify({"ok": False, "error": "Unknown agent"}), 400

    messages = [
        {"role": "system", "content": "You are Career Pilot, an expert career assistant. Be concise, specific, and structured using markdown."},
        {"role": "user", "content": context_block(profile) + "\n\nTask:\n" + prompts[name]},
    ]
    result = groq_chat(messages)
    return jsonify({"ok": True, "result": result})


# ----------------------------------------------------------------------------
# Applications CRUD
# ----------------------------------------------------------------------------
@app.route("/api/applications", methods=["POST"])
@login_required
def add_application():
    d = request.get_json(silent=True) or {}
    conn = get_db()
    conn.execute(
        "INSERT INTO applications(user_id,company,role,status,notes) VALUES(?,?,?,?,?)",
        (session["user_id"], d.get("company", ""), d.get("role", ""),
         d.get("status", "Applied"), d.get("notes", "")),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/applications/<int:aid>", methods=["DELETE"])
@login_required
def delete_application(aid):
    conn = get_db()
    conn.execute("DELETE FROM applications WHERE id=? AND user_id=?", (aid, session["user_id"]))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)