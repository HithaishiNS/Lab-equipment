
from flask import Flask, render_template, request, redirect, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = "change-this-to-a-secure-secret"

DB = "labtrack.db"

def get_db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    con = get_db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS equipment (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        quantity INTEGER NOT NULL
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        equipment_id INTEGER,
        status TEXT DEFAULT 'Pending'
    );

    CREATE TABLE IF NOT EXISTS issues (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        equipment_id INTEGER,
        description TEXT,
        status TEXT DEFAULT 'Reported'
    );
    """)

    count = con.execute("SELECT COUNT(*) FROM equipment").fetchone()[0]
    if count == 0:
        con.executemany(
            "INSERT INTO equipment (name, quantity) VALUES (?, ?)",
            [("Oscilloscope", 5), ("Multimeter", 10),
             ("Arduino Kit", 8), ("Digital Trainer Kit", 4)]
        )

    con.commit()
    con.close()

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect("/login")
        return f(*args, **kwargs)
    return wrapper

def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            return "Access denied", 403
        return f(*args, **kwargs)
    return wrapper

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(request.form["password"])
        con = get_db()
        try:
            con.execute(
                "INSERT INTO users (username, password, role) VALUES (?, ?, 'student')",
                (username, password)
            )
            con.commit()
            flash("Registration successful. Please login.")
            return redirect("/login")
        except sqlite3.IntegrityError:
            flash("Username already exists.")
        finally:
            con.close()
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        con = get_db()
        user = con.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        con.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect("/dashboard")
        flash("Invalid username or password.")
    return render_template("login.html")

@app.route("/dashboard")
@login_required
def dashboard():
    con = get_db()
    equipment = con.execute("SELECT * FROM equipment").fetchall()
    bookings = con.execute(
        """SELECT bookings.*, equipment.name
        FROM bookings JOIN equipment
        ON bookings.equipment_id = equipment.id
        WHERE bookings.user_id = ?""",
        (session["user_id"],)
    ).fetchall()
    con.close()
    return render_template("dashboard.html", equipment=equipment,
                           bookings=bookings)

@app.route("/book/<int:eid>", methods=["POST"])
@login_required
def book(eid):
    con = get_db()
    equipment = con.execute(
        "SELECT * FROM equipment WHERE id = ?", (eid,)
    ).fetchone()
    if equipment and equipment["quantity"] > 0:
        con.execute(
            "INSERT INTO bookings (user_id, equipment_id) VALUES (?, ?)",
            (session["user_id"], eid)
        )
        con.commit()
        flash("Booking request submitted.")
    else:
        flash("Equipment unavailable.")
    con.close()
    return redirect("/dashboard")

@app.route("/report/<int:eid>", methods=["POST"])
@login_required
def report(eid):
    description = request.form["description"]
    con = get_db()
    con.execute(
        """INSERT INTO issues (user_id, equipment_id, description)
        VALUES (?, ?, ?)""",
        (session["user_id"], eid, description)
    )
    con.commit()
    con.close()
    flash("Maintenance issue reported.")
    return redirect("/dashboard")

@app.route("/admin")
@login_required
@admin_required
def admin():
    con = get_db()
    bookings = con.execute(
        """SELECT bookings.id, users.username, equipment.name, bookings.status
        FROM bookings
        JOIN users ON bookings.user_id = users.id
        JOIN equipment ON bookings.equipment_id = equipment.id"""
    ).fetchall()
    issues = con.execute(
        """SELECT issues.*, users.username, equipment.name
        FROM issues
        JOIN users ON issues.user_id = users.id
        JOIN equipment ON issues.equipment_id = equipment.id"""
    ).fetchall()
    con.close()
    return render_template("admin.html", bookings=bookings, issues=issues)

@app.route("/approve/<int:bid>", methods=["POST"])
@login_required
@admin_required
def approve(bid):
    con = get_db()
    con.execute(
        "UPDATE bookings SET status = 'Approved' WHERE id = ?", (bid,)
    )
    con.commit()
    con.close()
    return redirect("/admin")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
