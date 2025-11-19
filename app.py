import os
from datetime import datetime
import random
import string
import sqlite3
from flask import Flask, render_template, request, redirect, session, flash, jsonify, url_for
from werkzeug.security import generate_password_hash, check_password_hash

# Configuration
DB = os.environ.get("EXPENSE_DB", "expense.db")
SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "super-secret-dev-key-change-me")
MASTER_ADMIN_PASSWORD = os.environ.get("MASTER_ADMIN_PASSWORD", "adminmaster123")

app = Flask(__name__)
app.secret_key = SECRET_KEY

# ---------------------------
# DATABASE INITIALIZATION
# ---------------------------
def init_db():
    db_dir = os.path.dirname(DB)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        # Users table
        c.execute("""
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT,
                role TEXT
            )
        """)
        # Expenses table
        c.execute("""
            CREATE TABLE IF NOT EXISTS expenses(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount REAL,
                category TEXT,
                description TEXT,
                added_on TEXT
            )
        """)
        conn.commit()

init_db()

# ---------------------------
# HELPERS
# ---------------------------
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def login_required(role=None):
    if "user_id" not in session:
        return False
    if role and session.get("role") != role:
        return False
    return True

# ---------------------------
# HOME = LOGIN + SIGNUP
# ---------------------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        action = request.form.get("action")

        if not username or not password:
            flash("Please provide both username and password.", "danger")
            return redirect(url_for("login"))

        # SIGNUP
        if action == "signup":
            with get_db() as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM users WHERE username=?", (username,))
                if c.fetchone():
                    flash("Username already exists!", "danger")
                    return redirect(url_for("login"))

                role = "admin" if password == MASTER_ADMIN_PASSWORD else "user"
                hashed_pw = generate_password_hash(password)
                c.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                          (username, hashed_pw, role))
                conn.commit()
            flash("Account created! Please login.", "success")
            return redirect(url_for("login"))

        # LOGIN
        else:
            # Master admin quick login (backwards compat)
            if password == MASTER_ADMIN_PASSWORD:
                session["user_id"] = 0
                session["username"] = "Admin"
                session["role"] = "admin"
                flash("Logged in as master admin", "info")
                return redirect(url_for("admin"))

            with get_db() as conn:
                c = conn.cursor()
                c.execute("SELECT id, password, role FROM users WHERE username=?", (username,))
                user = c.fetchone()

            if user and check_password_hash(user["password"], password):
                session["user_id"] = user["id"]
                session["username"] = username
                session["role"] = user["role"]
                flash("Login successful", "success")
                return redirect(url_for("admin" if user["role"] == "admin" else "dashboard"))
            else:
                flash("Invalid login details", "danger")
                return redirect(url_for("login"))

    return render_template("login.html")

# ---------------------------
# LOGOUT
# ---------------------------
@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

# ---------------------------
# USER DASHBOARD
# ---------------------------
@app.route("/dashboard")
def dashboard():
    if not login_required(role="user"):
        return redirect(url_for("login"))

    uid = session["user_id"]
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT amount, category, added_on, id, description FROM expenses WHERE user_id=?", (uid,))
        rows = c.fetchall()

    total = sum([r["amount"] for r in rows]) if rows else 0
    if total > 50000:
        flash("⚠ Warning: You have exceeded Ksh 50,000 in expenses!", "danger")

    return render_template("dashboard.html", rows=rows, total=total)

# ---------------------------
# ADD EXPENSE
# ---------------------------
@app.route("/add_expense", methods=["POST"])
def add_expense():
    if "user_id" not in session:
        flash("Please log in to add an expense.", "danger")
        return redirect(url_for("login"))

    try:
        amount = float(request.form.get("amount"))
    except (TypeError, ValueError):
        flash("Invalid amount provided.", "danger")
        return redirect(url_for("dashboard"))

    category = (request.form.get("category") or "").strip()
    description = (request.form.get("description") or "").strip()
    added_on = datetime.now().strftime("%Y-%m-%d")
    uid = session["user_id"]

    with get_db() as conn:
        c = conn.cursor()
        c.execute("INSERT INTO expenses(user_id, amount, category, description, added_on) VALUES(?,?,?,?,?)",
                  (uid, amount, category, description, added_on))
        conn.commit()

    flash("Expense added successfully!", "success")
    return redirect(url_for("dashboard"))

# ---------------------------
# EDIT EXPENSE
# ---------------------------
@app.route("/edit_expense/<int:eid>", methods=["GET", "POST"])
def edit_expense(eid):
    if not login_required(role="user"):
        return redirect(url_for("login"))

    uid = session["user_id"]
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, amount, category, description FROM expenses WHERE id=? AND user_id=?", (eid, uid))
        expense = c.fetchone()

    if not expense:
        flash("Expense not found!", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        try:
            new_amount = float(request.form.get("amount"))
        except (TypeError, ValueError):
            flash("Invalid amount provided.", "danger")
            return redirect(request.url)

        new_category = (request.form.get("category") or "").strip()
        new_description = (request.form.get("description") or "").strip()
        with get_db() as conn:
            c = conn.cursor()
            c.execute("UPDATE expenses SET amount=?, category=?, description=? WHERE id=? AND user_id=?",
                      (new_amount, new_category, new_description, eid, uid))
            conn.commit()
        flash("Expense updated successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("edit_expense.html", expense=expense)

# ---------------------------
# DELETE EXPENSE
# ---------------------------
@app.route("/delete_expense/<int:eid>", methods=["POST","GET"])
def delete_expense(eid):
    if not login_required(role="user"):
        return redirect(url_for("login"))

    uid = session["user_id"]
    with get_db() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM expenses WHERE id=? AND user_id=?", (eid, uid))
        conn.commit()

    flash("Expense deleted successfully!", "success")
    return redirect(url_for("dashboard"))

# ---------------------------
# USER SUMMARY
# ---------------------------
@app.route("/summary")
def summary():
    if not login_required(role="user"):
        return redirect(url_for("login"))

    uid = session["user_id"]
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT category, SUM(amount) as total FROM expenses WHERE user_id=? GROUP BY category", (uid,))
        summary_data = c.fetchall()

    total = sum([r["total"] for r in summary_data]) if summary_data else 0
    return render_template("summary.html", summary=summary_data, total=total)

# ---------------------------
# ADMIN DASHBOARD
# ---------------------------
@app.route("/admin")
def admin():
    if not login_required(role="admin"):
        return redirect(url_for("login"))

    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, username, role FROM users")
        users = c.fetchall()
        c.execute("SELECT SUM(amount) FROM expenses")
        total_spend = c.fetchone()[0] or 0

    return render_template("admin.html", users=users, total=total_spend)

# ---------------------------
# ADMIN RESET PASSWORD (hashed)
# ---------------------------
@app.route("/reset/<int:uid>", methods=["POST","GET"])
def reset(uid):
    if not login_required(role="admin"):
        flash("Unauthorized", "danger")
        return redirect(url_for("login"))

    new_pass = ''.join(random.choices(string.ascii_letters + string.digits, k=8))
    hashed_pass = generate_password_hash(new_pass)

    with get_db() as conn:
        c = conn.cursor()
        c.execute("UPDATE users SET password=? WHERE id=?", (hashed_pass, uid))
        conn.commit()

    flash(f"Password reset successful. New password: {new_pass}", "info")
    return redirect(url_for("admin"))

# ---------------------------
# CHANGE PASSWORD (ADMIN & USER)
# ---------------------------
@app.route("/change_password/<int:uid>", methods=["GET", "POST"])
def change_password(uid):
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session["role"] != "admin" and session["user_id"] != uid:
        flash("Unauthorized access!", "danger")
        return redirect(url_for("login"))

    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT id, username FROM users WHERE id=?", (uid,))
        user = c.fetchone()

    if not user:
        flash("User not found!", "danger")
        return redirect(url_for("admin" if session.get("role") == "admin" else "dashboard"))

    if request.method == "POST":
        new_password = request.form.get("new_password")
        confirm_password = request.form.get("confirm_password")

        if not new_password or not confirm_password:
            flash("Please fill in all fields!", "danger")
            return redirect(request.url)

        if new_password != confirm_password:
            flash("Passwords do not match!", "danger")
            return redirect(request.url)

        hashed_pw = generate_password_hash(new_password)
        with get_db() as conn:
            c = conn.cursor()
            c.execute("UPDATE users SET password=? WHERE id=?", (hashed_pw, uid))
            conn.commit()

        flash(f"Password for '{user['username']}' updated successfully!", "success")
        return redirect(url_for("admin" if session.get("role") == "admin" else "dashboard"))

    return render_template("change_password.html", username=user["username"])

# ---------------------------
# ADMIN DELETE USER
# ---------------------------
@app.route("/delete/<int:uid>", methods=["POST","GET"])
def delete_user(uid):
    if not login_required(role="admin"):
        return redirect(url_for("login"))

    if uid == 0:  # Protect master admin
        flash("Cannot delete master admin!", "danger")
        return redirect(url_for("admin"))

    with get_db() as conn:
        c = conn.cursor()
        c.execute("DELETE FROM users WHERE id=?", (uid,))
        c.execute("DELETE FROM expenses WHERE user_id=?", (uid,))
        conn.commit()

    flash(f"User ID {uid} deleted successfully.", "info")
    return redirect(url_for("admin"))

# ---------------------------
# ADMIN EXPENSES DATA FOR CHART
# ---------------------------
@app.route("/get_admin_expenses")
def get_admin_expenses():
    if not login_required(role="admin"):
        return jsonify({"categories":[], "amounts":[]})

    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT category, SUM(amount) as total FROM expenses GROUP BY category")
        rows = c.fetchall()

    categories = [r["category"] for r in rows]
    amounts = [r["total"] for r in rows]

    return jsonify({"categories": categories, "amounts": amounts})

# ---------------------------
# CHATBOT (smarter)
# ---------------------------
@app.route("/chatbot", methods=["POST"])
def chatbot():
    if "user_id" not in session:
        return jsonify({"reply": "Please log in to use the chatbot."})

    msg = (request.json.get("msg", "") or "").lower()
    uid = session.get("user_id")

    with get_db() as conn:
        c = conn.cursor()
        # Greetings
        if any(greet in msg for greet in ["hello", "hi", "hey"]):
            return jsonify({"reply": f"Hello {session.get('username')}! How can I help with your expenses today?"})

        # Total spending
        if "total" in msg:
            c.execute("SELECT SUM(amount) FROM expenses WHERE user_id=?", (uid,))
            total = c.fetchone()[0] or 0
            return jsonify({"reply": f"Your total spending is {total} Ksh."})

        # Highest expense
        if "highest" in msg or "max" in msg:
            c.execute("SELECT amount, category, added_on FROM expenses WHERE user_id=? ORDER BY amount DESC LIMIT 1", (uid,))
            row = c.fetchone()
            if row:
                return jsonify({"reply": f"Your highest expense is {row['amount']} Ksh in '{row['category']}' on {row['added_on']}."})
            else:
                return jsonify({"reply": "You have no recorded expenses yet."})

        # Average expense
        if "average" in msg or "avg" in msg:
            c.execute("SELECT AVG(amount) FROM expenses WHERE user_id=?", (uid,))
            avg = c.fetchone()[0] or 0
            return jsonify({"reply": f"Your average expense is {avg:.2f} Ksh."})

        # Expenses by category
        if "category" in msg or "categories" in msg:
            c.execute("SELECT category, SUM(amount) as total FROM expenses WHERE user_id=? GROUP BY category", (uid,))
            rows = c.fetchall()
            if rows:
                breakdown = ", ".join([f"{r['category']}: {r['total']} Ksh" for r in rows])
                return jsonify({"reply": f"Expenses by category: {breakdown}"})
            else:
                return jsonify({"reply": "You have no recorded expenses yet."})

        # Tips
        if "tip" in msg or "advice" in msg or "suggestion" in msg:
            tips = [
                "Try to limit spending above Ksh 50,000.",
                "Track your expenses daily to avoid surprises.",
                "Prioritize essentials before luxuries.",
                "Set monthly budgets for each category.",
                "Review your spending weekly to find savings."
            ]
            return jsonify({"reply": random.choice(tips)})

    return jsonify({"reply": "I am still learning. Ask about total, highest, average, category breakdown, or tips!"})

# ---------------------------
# RUN APP
# ---------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
