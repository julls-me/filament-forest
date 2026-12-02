"""Філаментна майстерня: склад філаменту та лог помилок принтерів."""
import os
import secrets
import sqlite3
import time
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from zoneinfo import ZoneInfo

import click
from stats import PERIODS, build_stats
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE = Path(__file__).resolve().parent
TYPES = ["PLA", "PLA Matte", "PLA Silk", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "Інше"]
LOW_STOCK = 15  # стільки котушок або менше = "ДОЗАМОВИТИ"
PRINTERS = {1: "P1S №1 (Назар)", 2: "P1S №2 (Катерина)"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS filament (
  id INTEGER PRIMARY KEY, type TEXT NOT NULL, color TEXT NOT NULL, hex TEXT NOT NULL,
  maker TEXT NOT NULL, count INTEGER NOT NULL CHECK (count >= 0));
CREATE TABLE IF NOT EXISTS errors (
  id INTEGER PRIMARY KEY, printer INTEGER NOT NULL, happened TEXT NOT NULL, text TEXT NOT NULL,
  code TEXT NOT NULL, filament TEXT NOT NULL, done INTEGER NOT NULL, fix TEXT NOT NULL,
  author TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage (
  id INTEGER PRIMARY KEY, filament_id INTEGER, label TEXT NOT NULL, spools INTEGER NOT NULL,
  used_at TEXT NOT NULL, author TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def kyiv_now():
    return datetime.now(ZoneInfo("Europe/Kyiv")).strftime("%Y-%m-%d %H:%M")


def create_app(db_path=None):
    app = Flask(__name__)
    db_path = Path(db_path or os.environ.get("DB_PATH") or BASE / "instance" / "workshop.db")
    db_path.parent.mkdir(parents=True, exist_ok=True)

    key_file = db_path.parent / "secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32))
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or key_file.read_text(),
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )

    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    with con:  # remembers the day statistics started
        con.execute("INSERT OR IGNORE INTO meta VALUES ('stats_since', ?)", (kyiv_now()[:10],))
    con.close()

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(db_path, timeout=10)
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_):
        if "db" in g:
            g.pop("db").close()

    def run(sql, args=()):
        with db():
            return db().execute(sql, args)

    def one(table, row_id):
        # table is always a constant from this file, never user input
        return db().execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone() or abort(404)

    @app.before_request
    def protect():
        g.user = None
        if "uid" in session:
            g.user = db().execute("SELECT * FROM users WHERE id = ?", (session["uid"],)).fetchone()
        if request.method == "POST":
            token = session.get("csrf", "")
            if not token or not secrets.compare_digest(token.encode(), request.form.get("csrf", "").encode()):
                abort(400)

    @app.context_processor
    def helpers():
        def csrf():
            return session.setdefault("csrf", secrets.token_hex(16))
        return {"csrf": csrf, "PRINTERS": PRINTERS, "TYPES": TYPES, "LOW_STOCK": LOW_STOCK}

    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapper

    def previous(table, column):
        # table and column are constants from this file, never user input
        return [r[0] for r in db().execute(
            f"SELECT DISTINCT {column} FROM {table} WHERE {column} != '' ORDER BY {column}")]

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = db().execute("SELECT * FROM users WHERE name = ?", (request.form.get("name", "").strip(),)).fetchone()
            if user and check_password_hash(user["password"], request.form.get("password", "")):
                session.clear()
                session.permanent = True
                session["uid"] = user["id"]
                return redirect(url_for("filament"))
            time.sleep(1)  # slows down password guessing
            flash("Неправильне ім'я або пароль.")
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def filament():
        q = request.args.get("q", "").strip().casefold()
        kind = request.args.get("type", "")
        rows = db().execute("SELECT * FROM filament ORDER BY type, color, maker").fetchall()
        shown = [r for r in rows
                 if (not kind or r["type"] == kind) and q in f'{r["color"]} {r["maker"]}'.casefold()]
        return render_template("filament.html", rows=shown, q=request.args.get("q", ""), kind=kind,
                               total=sum(r["count"] for r in rows))

    @app.route("/filament/new", methods=["GET", "POST"])
    @app.route("/filament/<int:row_id>", methods=["GET", "POST"])
    @login_required
    def filament_form(row_id=None):
        row = one("filament", row_id) if row_id else None
        if request.method == "POST":
            f = request.form
            color, maker = f.get("color", "").strip()[:120], f.get("maker", "").strip()[:120]
            hex_ = f.get("hex", "")
            count = f.get("count", type=int)
            valid_hex = len(hex_) == 7 and hex_[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in hex_[1:])
            if f.get("type") not in TYPES or not color or not maker or not valid_hex or count is None or not 0 <= count <= 9999:
                abort(400)
            values = (f["type"], color, hex_, maker, count)
            if row:
                run("UPDATE filament SET type=?, color=?, hex=?, maker=?, count=? WHERE id=?", (*values, row_id))
            else:
                run("INSERT INTO filament (type, color, hex, maker, count) VALUES (?,?,?,?,?)", values)
            return redirect(url_for("filament"))
        return render_template("filament_form.html", row=row, colors=previous("filament", "color"),
                               makers=previous("filament", "maker"))

    @app.post("/filament/<int:row_id>/step")
    @login_required
    def step(row_id):
        delta = 1 if request.form.get("delta") == "1" else -1
        # the database does the math, so two people clicking at once don't overwrite each other
        with db() as con:  # one transaction: the stock change and its history entry
            changed = con.execute(
                "UPDATE filament SET count = count + ? WHERE id = ? AND count + ? BETWEEN 0 AND 9999",
                (delta, row_id, delta)).rowcount
            if changed and delta == -1:  # "−" means a spool was used up
                con.execute(
                    "INSERT INTO usage (filament_id, label, spools, used_at, author) "
                    "SELECT id, type || ' · ' || color || ' · ' || maker, 1, ?, ? FROM filament WHERE id = ?",
                    (kyiv_now(), g.user["name"], row_id))
        return redirect(url_for("filament"))

    @app.get("/errors")
    @login_required
    def errors():
        printer = request.args.get("printer", type=int)
        status = request.args.get("status", "")
        rows = db().execute("SELECT * FROM errors ORDER BY happened DESC, id DESC").fetchall()
        shown = [r for r in rows
                 if (not printer or r["printer"] == printer)
                 and (status not in ("open", "done") or bool(r["done"]) == (status == "done"))]
        opened = {p: sum(1 for r in rows if r["printer"] == p and not r["done"]) for p in PRINTERS}
        return render_template("errors.html", rows=shown, printer=printer, status=status, opened=opened)

    @app.route("/errors/new", methods=["GET", "POST"])
    @app.route("/errors/<int:row_id>", methods=["GET", "POST"])
    @login_required
    def error_form(row_id=None):
        row = one("errors", row_id) if row_id else None
        if request.method == "POST":
            f = request.form
            printer = f.get("printer", type=int)
            text = f.get("text", "").strip()[:2000]
            try:
                happened = datetime.fromisoformat(f.get("happened", "")).strftime("%Y-%m-%d %H:%M")
            except ValueError:
                abort(400)
            if printer not in PRINTERS or not text:
                abort(400)
            values = (printer, happened, text, f.get("code", "").strip()[:120], f.get("filament", "")[:300],
                      int(f.get("done") == "1"), f.get("fix", "").strip()[:2000])
            if row:
                run("UPDATE errors SET printer=?, happened=?, text=?, code=?, filament=?, done=?, fix=? WHERE id=?",
                    (*values, row_id))
            else:
                run("INSERT INTO errors (printer, happened, text, code, filament, done, fix, author) "
                    "VALUES (?,?,?,?,?,?,?,?)", (*values, g.user["name"]))
            return redirect(url_for("errors"))
        names = [f'{r["type"]} · {r["color"]} · {r["maker"]}'
                 for r in db().execute("SELECT * FROM filament ORDER BY type, color")]
        if row and row["filament"] and row["filament"] not in names:
            names.append(row["filament"])
        return render_template("error_form.html", row=row, names=names, now=kyiv_now(),
                               texts=previous("errors", "text"), codes=previous("errors", "code"))

    @app.get("/stats")
    @login_required
    def stats():
        period = request.args.get("period", "month")
        if period not in PERIODS:
            period = "month"
        rows = db().execute("SELECT * FROM usage ORDER BY used_at DESC, id DESC").fetchall()
        since = db().execute("SELECT value FROM meta WHERE key = 'stats_since'").fetchone()[0]
        today = datetime.fromisoformat(kyiv_now()).date()
        return render_template("stats.html", period=period, periods=PERIODS, recent=rows[:10],
                               s=build_stats(rows, period, today, datetime.fromisoformat(since).date()))

    @app.post("/stats/<int:row_id>/undo")
    @login_required
    def undo(row_id):
        with db() as con:
            row = con.execute("DELETE FROM usage WHERE id = ? RETURNING filament_id, spools", (row_id,)).fetchone()
            if row:
                con.execute("UPDATE filament SET count = MIN(9999, count + ?) WHERE id = ?",
                            (row["spools"], row["filament_id"]))
        return redirect(url_for("stats"))

    @app.post("/<any(filament, errors):table>/<int:row_id>/delete")
    @login_required
    def delete(table, row_id):
        with db() as con:
            con.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
            if table == "filament":  # keep the history, but unlink it: SQLite may reuse the id
                con.execute("UPDATE usage SET filament_id = NULL WHERE filament_id = ?", (row_id,))
        return redirect(url_for(table))

    @app.cli.command("add-user")
    @click.argument("name")
    @click.password_option()
    def add_user(name, password):
        """Створити користувача або змінити його пароль."""
        if len(password) < 8:
            raise click.ClickException("Пароль має бути щонайменше 8 символів.")
        run("INSERT INTO users (name, password) VALUES (?, ?) "
            "ON CONFLICT(name) DO UPDATE SET password = excluded.password",
            (name.strip(), generate_password_hash(password)))
        click.echo(f"Готово: {name}")

    @app.cli.command("remove-user")
    @click.argument("name")
    def remove_user(name):
        """Забрати доступ."""
        click.echo("Видалено" if run("DELETE FROM users WHERE name = ?", (name,)).rowcount else "Немає такого")

    return app


app = create_app()
