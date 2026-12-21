
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection, init_db
from datetime import date,timedelta
from datetime import datetime
import os
from werkzeug.utils import secure_filename
from flask import send_file
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from flask import jsonify
app = Flask(__name__)
app.secret_key = "lifeassist-development-secret-key"
UPLOAD_FOLDER = os.path.join(
    app.root_path, "uploads", "documents"
)

ALLOWED_EXTENSIONS = {"pdf"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )

# Home page
@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()

        try:
            connection.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, hashed_password)
            )

            connection.commit()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))

        except Exception:
            flash("This email may already be registered.", "error")

        finally:
            connection.close()

    return render_template("register.html")


# Login
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        connection = get_db_connection()

        user = connection.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        connection.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


# Dashboard

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor()

    # Today's date and current month
    today = datetime.now().strftime("%Y-%m-%d")
    current_month = datetime.now().strftime("%Y-%m")

    # 1. TASK STATISTICS
    cursor.execute("""
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) AS pending,
            SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed
        FROM tasks
        WHERE user_id = ?
    """, (user_id,))

    task_stats = cursor.fetchone()

    # 2. MONTHLY EXPENSES
    cursor.execute("""
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM expenses
        WHERE user_id = ?
        AND substr(expense_date, 1, 7) = ?
    """, (user_id, current_month))

    monthly_expenses = cursor.fetchone()["total"]

    # 3. MONTHLY BUDGET
    cursor.execute("""
        SELECT amount
        FROM budgets
        WHERE user_id = ? AND month = ?
    """, (user_id, current_month))

    budget_record = cursor.fetchone()
    monthly_budget = budget_record["amount"] if budget_record else 0

    remaining_budget = monthly_budget - monthly_expenses

    budget_percentage = (
        min((monthly_expenses / monthly_budget) * 100, 100)
        if monthly_budget > 0 else 0
    )

    # 4. STUDY STATISTICS
    cursor.execute("""
        SELECT
            COALESCE(SUM(duration), 0) AS total_minutes
        FROM study_plans
        WHERE user_id = ?
    """, (user_id,))

    study_stats = cursor.fetchone()
    total_study_hours = round(study_stats["total_minutes"] / 60, 2)

    # Today's study plans
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM study_plans
        WHERE user_id = ? AND study_date = ?
    """, (user_id, today))

    today_study_count = cursor.fetchone()["total"]

    # 5. DOCUMENT STATISTICS
    cursor.execute("""
        SELECT COUNT(*) AS total
        FROM documents
        WHERE user_id = ?
    """, (user_id,))

    document_count = cursor.fetchone()["total"]

    # 6. UPCOMING TASKS
    cursor.execute("""
        SELECT title, due_date, status
        FROM tasks
        WHERE user_id = ?
        AND status = 'Pending'
        AND due_date >= ?
        ORDER BY due_date ASC
        LIMIT 5
    """, (user_id, today))

    upcoming_tasks = cursor.fetchall()

    # 7. RECENT STUDY PLANS
    cursor.execute("""
        SELECT subject, topic, study_date, duration
        FROM study_plans
        WHERE user_id = ?
        ORDER BY study_date DESC, id DESC
        LIMIT 5
    """, (user_id,))

    recent_studies = cursor.fetchall()

    # 8. EXPENSE CATEGORY BREAKDOWN
    cursor.execute("""
        SELECT category, SUM(amount) AS total
        FROM expenses
        WHERE user_id = ?
        AND substr(expense_date, 1, 7) = ?
        GROUP BY category
        ORDER BY total DESC
    """, (user_id, current_month))

    expense_categories = cursor.fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        name=session["user_name"],
        task_stats=task_stats,
        monthly_expenses=monthly_expenses,
        monthly_budget=monthly_budget,
        remaining_budget=remaining_budget,
        budget_percentage=budget_percentage,
        total_study_hours=total_study_hours,
        today_study_count=today_study_count,
        document_count=document_count,
        upcoming_tasks=upcoming_tasks,
        recent_studies=recent_studies,
        expense_categories=expense_categories
    )


# Logout
@app.route("/logout")
def logout():

    session.clear()
    flash("You have logged out successfully.", "success")

    return redirect(url_for("login"))

# Smart Tasks page
@app.route("/tasks")
def tasks():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    all_tasks = connection.execute(
        "SELECT * FROM tasks WHERE user_id = ? ORDER BY id DESC",
        (session["user_id"],)
    ).fetchall()

    connection.close()

    return render_template("tasks.html", tasks=all_tasks)


# Add task
@app.route("/add_task", methods=["POST"])
def add_task():

    if "user_id" not in session:
        return redirect(url_for("login"))

    title = request.form["title"]
    description = request.form.get("description", "")
    due_date = request.form.get("due_date", "")

    connection = get_db_connection()

    connection.execute(
        """INSERT INTO tasks
        (user_id, title, description, due_date)
        VALUES (?, ?, ?, ?)""",
        (session["user_id"], title, description, due_date)
    )

    connection.commit()
    connection.close()

    flash("Task added successfully!", "success")

    return redirect(url_for("tasks"))


# Complete task
@app.route("/complete_task/<int:task_id>", methods=["POST"])
def complete_task(task_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    connection.execute(
        """UPDATE tasks SET status = 'Completed'
        WHERE id = ? AND user_id = ?""",
        (task_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    return redirect(url_for("tasks"))


# Delete task
@app.route("/delete_task/<int:task_id>", methods=["POST"])
def delete_task(task_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    connection.execute(
        "DELETE FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    return redirect(url_for("tasks"))


# Expense Manager
@app.route("/expenses")
def expenses():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    all_expenses = connection.execute(
        "SELECT * FROM expenses WHERE user_id = ? ORDER BY expense_date DESC, id DESC",
        (session["user_id"],)
    ).fetchall()

    total = connection.execute(
        "SELECT SUM(amount) FROM expenses WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()[0]

    connection.close()

    return render_template(
        "expenses.html",
        expenses=all_expenses,
        total=total or 0
    )


# Add expense
@app.route("/add_expense", methods=["POST"])
def add_expense():

    if "user_id" not in session:
        return redirect(url_for("login"))

    title = request.form["title"]
    amount = float(request.form["amount"])
    category = request.form["category"]
    expense_date = request.form["expense_date"]

    if amount <= 0:
        flash("Expense amount must be greater than zero.", "error")
        return redirect(url_for("expenses"))

    connection = get_db_connection()

    connection.execute(
        """INSERT INTO expenses
        (user_id, title, amount, category, expense_date)
        VALUES (?, ?, ?, ?, ?)""",
        (session["user_id"], title, amount, category, expense_date)
    )

    connection.commit()
    connection.close()

    flash("Expense added successfully!", "success")

    return redirect(url_for("expenses"))


# Delete expense
@app.route("/delete_expense/<int:expense_id>", methods=["POST"])
def delete_expense(expense_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    connection.execute(
        "DELETE FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    return redirect(url_for("expenses"))

# Monthly Budget Page
@app.route("/budget", methods=["GET", "POST"])
def budget():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]
    current_month = date.today().strftime("%Y-%m")

    connection = get_db_connection()

    if request.method == "POST":
        amount = float(request.form["amount"])

        if amount <= 0:
            flash("Budget must be greater than zero.", "error")
            connection.close()
            return redirect(url_for("budget"))

        connection.execute(
            """INSERT INTO budgets (user_id, month, amount)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, month)
            DO UPDATE SET amount = excluded.amount""",
            (user_id, current_month, amount)
        )

        connection.commit()
        flash("Monthly budget saved!", "success")

    budget_record = connection.execute(
        "SELECT amount FROM budgets WHERE user_id = ? AND month = ?",
        (user_id, current_month)
    ).fetchone()

    monthly_expenses = connection.execute(
        """SELECT COALESCE(SUM(amount), 0)
        FROM expenses
        WHERE user_id = ? AND substr(expense_date, 1, 7) = ?""",
        (user_id, current_month)
    ).fetchone()[0]

    connection.close()

    budget_amount = budget_record["amount"] if budget_record else 0
    remaining = budget_amount - monthly_expenses

    percentage = (
        (monthly_expenses / budget_amount) * 100
        if budget_amount > 0 else 0
    )

    return render_template(
        "budget.html",
        budget_amount=budget_amount,
        monthly_expenses=monthly_expenses,
        remaining=remaining,
        percentage=percentage
    )

# Smart Study Planner
@app.route("/study")
def study():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    plans = connection.execute(
        "SELECT * FROM study_plans WHERE user_id = ? ORDER BY study_date ASC",
        (session["user_id"],)
    ).fetchall()

    connection.close()

    return render_template("study.html", plans=plans)


# Add Study Plan
@app.route("/add_study", methods=["POST"])
def add_study():

    if "user_id" not in session:
        return redirect(url_for("login"))

    subject = request.form["subject"]
    topic = request.form["topic"]
    study_date = request.form["study_date"]
    duration = int(request.form["duration"])

    if duration <= 0:
        flash("Study duration must be greater than zero.", "error")
        return redirect(url_for("study"))

    connection = get_db_connection()

    connection.execute(
        """INSERT INTO study_plans
        (user_id, subject, topic, study_date, duration)
        VALUES (?, ?, ?, ?, ?)""",
        (
            session["user_id"],
            subject,
            topic,
            study_date,
            duration
        )
    )

    connection.commit()
    connection.close()

    flash("Study plan added successfully!", "success")

    return redirect(url_for("study"))


# Delete Study Plan
@app.route("/delete_study/<int:plan_id>", methods=["POST"])
def delete_study(plan_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    connection.execute(
        "DELETE FROM study_plans WHERE id = ? AND user_id = ?",
        (plan_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    return redirect(url_for("study"))

# Document Organizer - Upload PDF
@app.route("/documents", methods=["GET", "POST"])
def documents():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        if "document" not in request.files:
            flash("No file selected.", "error")
            return redirect(url_for("documents"))

        file = request.files["document"]

        if file.filename == "":
            flash("Please select a PDF file.", "error")
            return redirect(url_for("documents"))

        if not allowed_file(file.filename):
            flash("Only PDF files are allowed.", "error")
            return redirect(url_for("documents"))

        original_name = secure_filename(file.filename)

        if not original_name:
            flash("Invalid filename.", "error")
            return redirect(url_for("documents"))

        stored_name = f"{session['user_id']}_{original_name}"
        file_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_name)

        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

        file.save(file_path)

        connection = get_db_connection()

        connection.execute(
            """INSERT INTO documents (user_id, filename, file_path)
            VALUES (?, ?, ?)""",
            (session["user_id"], original_name, file_path)
        )

        connection.commit()
        connection.close()

        flash("PDF uploaded successfully!", "success")

        return redirect(url_for("documents"))

    connection = get_db_connection()

    docs = connection.execute(
        "SELECT * FROM documents WHERE user_id = ? ORDER BY uploaded_at DESC",
        (session["user_id"],)
    ).fetchall()

    connection.close()

    return render_template("documents.html", docs=docs)
# Open uploaded PDF
@app.route("/view_document/<int:document_id>")
def view_document(document_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    doc = connection.execute(
        """SELECT * FROM documents
        WHERE id = ? AND user_id = ?""",
        (document_id, session["user_id"])
    ).fetchone()

    connection.close()

    if doc is None:
        flash("Document not found.", "error")
        return redirect(url_for("documents"))

    file_path = doc["file_path"]

    if not os.path.isfile(file_path):
        flash("PDF file is missing.", "error")
        return redirect(url_for("documents"))

    return send_file(
        file_path,
        mimetype="application/pdf",
        as_attachment=False,
        download_name=doc["filename"]
    )
# Delete uploaded PDF
@app.route("/delete_document/<int:document_id>", methods=["POST"])
def delete_document(document_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    doc = connection.execute(
        """SELECT * FROM documents
        WHERE id = ? AND user_id = ?""",
        (document_id, session["user_id"])
    ).fetchone()

    if doc is None:
        connection.close()
        flash("Document not found.", "error")
        return redirect(url_for("documents"))

    file_path = doc["file_path"]

    connection.execute(
        "DELETE FROM documents WHERE id = ? AND user_id = ?",
        (document_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    if os.path.isfile(file_path):
        os.remove(file_path)

    flash("Document deleted successfully!", "success")

    return redirect(url_for("documents"))
# Extract text from uploaded PDF
@app.route("/extract_text/<int:document_id>")
def extract_text(document_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    doc = connection.execute(
        """SELECT * FROM documents
        WHERE id = ? AND user_id = ?""",
        (document_id, session["user_id"])
    ).fetchone()

    connection.close()

    if doc is None:
        flash("Document not found.", "error")
        return redirect(url_for("documents"))

    import fitz

    try:
        pdf = fitz.open(doc["file_path"])

        extracted_text = ""

        for page in pdf:
            extracted_text += page.get_text() + "\n"

        pdf.close()

    except Exception:
        flash("Unable to read this PDF.", "error")
        return redirect(url_for("documents"))

    return render_template(
        "extracted_text.html",
        filename=doc["filename"],
        extracted_text=extracted_text
    )
# Productivity Analytics
@app.route("/analytics")
def analytics():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    user_id = session["user_id"]

    # Total tasks
    task_stats = connection.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed
        FROM tasks
        WHERE user_id = ?
        """,
        (user_id,)
    ).fetchone()
    # Task Completion Statistics
    task_status_stats = connection.execute(
        """
        SELECT status, COUNT(*) AS total
        FROM tasks
        WHERE user_id = ?
        GROUP BY status
        """,
        (user_id,)
    ).fetchall()

    # Total study time in minutes
    study_stats = connection.execute(
        """
        SELECT COALESCE(SUM(duration), 0) AS total_minutes
        FROM study_plans
        WHERE user_id = ?
        """,
        (user_id,)
    ).fetchone()



    # Total expenses
    expense_stats = connection.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS total_expenses
        FROM expenses
        WHERE user_id = ?
        """,
        (user_id,)
    ).fetchone()
    
    category_stats = connection.execute(
        """
        SELECT category, SUM(amount) AS total_amount
        FROM expenses
        WHERE user_id = ?
        GROUP BY category
        """,
        (user_id,)
    ).fetchall()

    # Subject-wise study statistics
    subject_stats = connection.execute(
        """
        SELECT subject, SUM(duration) AS total_minutes
        FROM study_plans
        WHERE user_id = ?
        GROUP BY subject
        """,
        (user_id,)
    ).fetchall()

    connection.close()
    # Generate Subject-wise Study Chart
    chart_folder = os.path.join(app.root_path, "static", "charts")
    os.makedirs(chart_folder, exist_ok=True)

    chart_filename = f"study_chart_{user_id}.png"
    chart_path = os.path.join(chart_folder, chart_filename)

    if subject_stats:
        subjects = [row["subject"] for row in subject_stats]
        hours = [row["total_minutes"] / 60 for row in subject_stats]

        plt.figure(figsize=(9, 5))
        plt.bar(subjects, hours)
        plt.title("Subject-wise Study Hours")
        plt.xlabel("Subjects")
        plt.ylabel("Study Hours")
        plt.xticks(rotation=30)
        plt.tight_layout()
        plt.savefig(chart_path)
        plt.close()
    else:
        chart_filename = None


    
    # Expense Category Pie Chart
    expense_chart_filename = f"expense_chart_{user_id}.png"
    expense_chart_path = os.path.join(chart_folder, expense_chart_filename)

    if category_stats:
        categories = [
            row["category"] or "Other"
            for row in category_stats
        ]
        amounts = [
            row["total_amount"]
            for row in category_stats
        ]

        plt.figure(figsize=(8, 6))
        plt.pie(
            amounts,
            labels=categories,
            autopct="%1.1f%%",
            startangle=90
        )
        plt.title("Expense Distribution by Category")
        plt.tight_layout()
        plt.savefig(expense_chart_path)
        plt.close()
    else:
        expense_chart_filename = None


    # Task Completion Doughnut Chart
    task_chart_filename = f"task_chart_{user_id}.png"
    task_chart_path = os.path.join(chart_folder, task_chart_filename)

    status_labels = [
        row["status"] for row in task_status_stats
    ]
    status_counts = [
        row["total"] for row in task_status_stats
    ]

    if status_counts:
        plt.figure(figsize=(7, 6))
        plt.pie(
            status_counts,
            labels=status_labels,
            autopct="%1.1f%%",
            startangle=90,
            wedgeprops={"width": 0.4}
        )
        plt.title("Task Completion Status")
        plt.tight_layout()
        plt.savefig(task_chart_path)
        plt.close()
    else:
        task_chart_filename = None

    return render_template(
        "analytics.html",
        task_stats=task_stats,
        study_stats=study_stats,
        expense_stats=expense_stats,
        subject_stats=subject_stats,
        category_stats=category_stats,
        study_chart=chart_filename,
        expense_chart=expense_chart_filename,
        task_chart=task_chart_filename
    )

# AI Personal Assistant Page
@app.route("/assistant")
def assistant():
    if "user_id" not in session:
        return redirect(url_for("login"))

    return render_template("assistant.html")

# LifeAssist Database Connected Chatbot


@app.route("/chat", methods=["POST"])
def chat():

    if "user_id" not in session:
        return jsonify({"reply": "Please login first."}), 401

    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip().lower()

    if not message:
        return jsonify({"reply": "Please enter a message."}), 400

    user_id = session["user_id"]
    connection = get_db_connection()

    try:
        today = date.today()
        today_text = today.isoformat()
        month = today.strftime("%Y-%m")
        week_start = today - timedelta(days=today.weekday())
        week_end = week_start + timedelta(days=6)

        # 1. ADD TASK
        if message.startswith("add task:"):
            details = message.replace("add task:", "", 1).strip()
            parts = [x.strip() for x in details.split("|", 1)]

            title = parts[0]
            due_date = parts[1] if len(parts) > 1 else None

            if not title:
                reply = "Please enter a task name."
            else:
                if due_date:
                    try:
                        date.fromisoformat(due_date)
                    except ValueError:
                        reply = "Use deadline format YYYY-MM-DD."
                        return jsonify({"reply": reply})

                connection.execute(
                    """
                    INSERT INTO tasks
                    (user_id, title, description, due_date)
                    VALUES (?, ?, ?, ?)
                    """,
                    (user_id, title, "", due_date)
                )
                connection.commit()
                reply = f"✅ Task added successfully!\n\n📋 {title}"

        # 2. COMPLETE TASK
        elif message.startswith("complete task:"):
            title = message.replace("complete task:", "", 1).strip()

            task = connection.execute(
                """
                SELECT id, title FROM tasks
                WHERE user_id = ?
                AND LOWER(title) = LOWER(?)
                AND status = 'Pending'
                """,
                (user_id, title)
            ).fetchone()

            if task:
                connection.execute(
                    """
                    UPDATE tasks SET status = 'Completed'
                    WHERE id = ? AND user_id = ?
                    """,
                    (task["id"], user_id)
                )
                connection.commit()
                reply = f"✅ Task completed!\n\n📋 {task['title']}"
            else:
                reply = "Pending task not found."

        # 3. DELETE TASK
        elif message.startswith("delete task:"):
            title = message.replace("delete task:", "", 1).strip()

            task = connection.execute(
                """
                SELECT id, title FROM tasks
                WHERE user_id = ? AND LOWER(title) = LOWER(?)
                """,
                (user_id, title)
            ).fetchone()

            if task:
                connection.execute(
                    "DELETE FROM tasks WHERE id = ? AND user_id = ?",
                    (task["id"], user_id)
                )
                connection.commit()
                reply = f"🗑️ Task deleted successfully!\n\n{task['title']}"
            else:
                reply = "Task not found."

        # 4. UPDATE TASK TITLE
        elif message.startswith("update task:"):
            details = message.replace("update task:", "", 1).strip()
            parts = [x.strip() for x in details.split(",", 1)]

            if len(parts) != 2 or not all(parts):
                reply = "Use: Update task: Old title, New title"
            else:
                old_title, new_title = parts
                task = connection.execute(
                    """
                    SELECT id FROM tasks
                    WHERE user_id = ? AND LOWER(title) = LOWER(?)
                    """,
                    (user_id, old_title)
                ).fetchone()

                if task:
                    connection.execute(
                        """
                        UPDATE tasks SET title = ?
                        WHERE id = ? AND user_id = ?
                        """,
                        (new_title, task["id"], user_id)
                    )
                    connection.commit()
                    reply = f"✏️ Task updated!\n\n{new_title}"
                else:
                    reply = "Task not found."

        # 5. SEARCH TASK
        elif message.startswith("search task:"):
            keyword = message.replace("search task:", "", 1).strip()

            tasks = connection.execute(
                """
                SELECT title, status, due_date FROM tasks
                WHERE user_id = ? AND LOWER(title) LIKE ?
                ORDER BY due_date
                """,
                (user_id, f"%{keyword}%")
            ).fetchall()

            if tasks:
                reply = "🔎 SEARCH RESULTS\n\n"
                for task in tasks:
                    reply += (
                        f"📋 {task['title']}\n"
                        f"Status: {task['status']}\n"
                        f"Due: {task['due_date'] or 'Not set'}\n\n"
                    )
            else:
                reply = "No matching tasks found."

        # 6. ADD STUDY PLAN
        elif message.startswith("add study:"):
            details = message.replace("add study:", "", 1).strip()
            parts = [x.strip() for x in details.split(",")]

            if len(parts) == 3:
                subject, topic, duration_text = parts
                try:
                    duration = int(duration_text)
                    if duration <= 0:
                        raise ValueError

                    connection.execute(
                        """
                        INSERT INTO study_plans
                        (user_id, subject, topic, study_date, duration)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (user_id, subject, topic, today_text, duration)
                    )
                    connection.commit()
                    reply = (
                        "✅ Study plan added!\n\n"
                        f"📚 {subject}\n"
                        f"📖 {topic}\n"
                        f"⏱️ {duration} minutes"
                    )
                except ValueError:
                    reply = "Duration must be a positive number."
            else:
                reply = "Use: Add study: Java, Inheritance, 60"

        # 7. SHOW TODAY'S STUDY PLANS
        elif "study plans" in message or message == "show my study":
            plans = connection.execute(
                """
                SELECT subject, topic, duration
                FROM study_plans
                WHERE user_id = ? AND study_date = ?
                """,
                (user_id, today_text)
            ).fetchall()

            if plans:
                reply = "📚 YOUR STUDY PLANS FOR TODAY\n\n"
                for plan in plans:
                    reply += (
                        f"• {plan['subject']} - "
                        f"{plan['topic'] or 'General'} "
                        f"({plan['duration']} minutes)\n"
                    )
            else:
                reply = "You have no study plans for today."

        # 8. WEEKLY STUDY REPORT
        elif "weekly study" in message:
            plans = connection.execute(
                """
                SELECT subject, SUM(duration) AS minutes,
                       COUNT(*) AS sessions
                FROM study_plans
                WHERE user_id = ?
                AND study_date BETWEEN ? AND ?
                GROUP BY subject
                ORDER BY minutes DESC
                """,
                (user_id, week_start.isoformat(), week_end.isoformat())
            ).fetchall()

            if plans:
                total = sum(p["minutes"] or 0 for p in plans)
                reply = (
                    "📅 WEEKLY STUDY REPORT\n\n"
                    f"Total study time: {total} minutes\n\n"
                )
                for p in plans:
                    reply += (
                        f"📚 {p['subject']}: {p['minutes']} minutes "
                        f"({p['sessions']} sessions)\n"
                    )
            else:
                reply = "No study records found for this week."

        # 9. SUBJECT-WISE STUDY ANALYSIS
        elif "subject-wise" in message or "subject analysis" in message:
            subjects = connection.execute(
                """
                SELECT subject, SUM(duration) AS minutes,
                       COUNT(*) AS sessions
                FROM study_plans
                WHERE user_id = ?
                GROUP BY subject
                ORDER BY minutes DESC
                """,
                (user_id,)
            ).fetchall()

            if subjects:
                reply = "📊 SUBJECT-WISE STUDY ANALYSIS\n\n"
                for p in subjects:
                    reply += (
                        f"📚 {p['subject']}\n"
                        f"Time: {p['minutes']} minutes\n"
                        f"Sessions: {p['sessions']}\n\n"
                    )
            else:
                reply = "No study records found."

        # 10. ADD EXPENSE
        elif message.startswith("add expense:"):
            details = message.replace("add expense:", "", 1).strip()
            parts = [x.strip() for x in details.split(",")]

            if len(parts) == 3:
                title, amount_text, category = parts
                try:
                    amount = float(amount_text)
                    if amount <= 0:
                        raise ValueError

                    connection.execute(
                        """
                        INSERT INTO expenses
                        (user_id, title, amount, category, expense_date)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (user_id, title, amount, category, today_text)
                    )
                    connection.commit()
                    reply = (
                        "✅ Expense added!\n\n"
                        f"📝 {title}\n"
                        f"💰 ₹{amount:.2f}\n"
                        f"📂 {category}"
                    )
                except ValueError:
                    reply = "Enter a valid positive expense amount."
            else:
                reply = "Use: Add expense: Notebook, 100, Education"

        # 11. DELETE EXPENSE
        elif message.startswith("delete expense:"):
            title = message.replace("delete expense:", "", 1).strip()

            expense = connection.execute(
                """
                SELECT id, title, amount FROM expenses
                WHERE user_id = ? AND LOWER(title) = LOWER(?)
                ORDER BY id DESC LIMIT 1
                """,
                (user_id, title)
            ).fetchone()

            if expense:
                connection.execute(
                    "DELETE FROM expenses WHERE id = ? AND user_id = ?",
                    (expense["id"], user_id)
                )
                connection.commit()
                reply = (
                    f"🗑️ Expense deleted: {expense['title']} "
                    f"(₹{expense['amount']:.2f})"
                )
            else:
                reply = "Expense not found."

        # 12. MONTHLY EXPENSE REPORT
        elif "monthly expenses" in message or "monthly expense report" in message:
            records = connection.execute(
                """
                SELECT category, SUM(amount) AS total, COUNT(*) AS transactions
                FROM expenses
                WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
                GROUP BY category
                ORDER BY total DESC
                """,
                (user_id, month)
            ).fetchall()

            if records:
                total = sum(r["total"] for r in records)
                reply = (
                    f"💰 MONTHLY EXPENSE REPORT - {month}\n\n"
                    f"Total spending: ₹{total:.2f}\n\n"
                )
                for r in records:
                    reply += (
                        f"• {r['category'] or 'Uncategorized'}: "
                        f"₹{r['total']:.2f} "
                        f"({r['transactions']} transactions)\n"
                    )
            else:
                reply = "No expenses recorded this month."

        # 13. BUDGET STATUS
        elif "budget status" in message or "budget warning" in message:
            budget = connection.execute(
                """
                SELECT amount FROM budgets
                WHERE user_id = ? AND month = ?
                """,
                (user_id, month)
            ).fetchone()

            spent = connection.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses
                WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
                """,
                (user_id, month)
            ).fetchone()["total"]

            if budget:
                remaining = budget["amount"] - spent
                percentage = (spent / budget["amount"]) * 100

                reply = (
                    f"💰 MONTHLY BUDGET STATUS\n\n"
                    f"Budget: ₹{budget['amount']:.2f}\n"
                    f"Spent: ₹{spent:.2f}\n"
                    f"Remaining: ₹{remaining:.2f}\n"
                    f"Used: {percentage:.1f}%\n\n"
                )

                if remaining < 0:
                    reply += "🔴 Warning! You exceeded your budget."
                elif percentage >= 80:
                    reply += "🟠 Warning! You have used at least 80% of your budget."
                else:
                    reply += "✅ Your spending is within budget."
            else:
                reply = "No monthly budget found. Set a budget in Monthly Budget."

        # 14. SAVING SUGGESTIONS
        elif "saving suggestion" in message or "save money" in message:
            categories = connection.execute(
                """
                SELECT category, SUM(amount) AS total
                FROM expenses
                WHERE user_id = ? AND substr(expense_date, 1, 7) = ?
                GROUP BY category ORDER BY total DESC
                """,
                (user_id, month)
            ).fetchall()

            if categories:
                top = categories[0]
                reply = (
                    "💡 SAVING SUGGESTIONS\n\n"
                    f"Your highest spending category is "
                    f"{top['category'] or 'Uncategorized'} "
                    f"(₹{top['total']:.2f}).\n\n"
                    "Suggestions:\n"
                    "1. Review unnecessary purchases.\n"
                    "2. Set a weekly spending limit.\n"
                    "3. Track small daily expenses.\n"
                    "4. Compare your spending with your monthly budget."
                )
            else:
                reply = "No expense data available to make saving suggestions."

        # 15. SMART EXPENSE INSIGHTS
        elif "expense insights" in message or "spending analysis" in message:
            result = connection.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total,
                       COUNT(*) AS count
                FROM expenses WHERE user_id = ?
                """,
                (user_id,)
            ).fetchone()

            highest = connection.execute(
                """
                SELECT title, amount FROM expenses
                WHERE user_id = ?
                ORDER BY amount DESC LIMIT 1
                """,
                (user_id,)
            ).fetchone()

            categories = connection.execute(
                """
                SELECT category, SUM(amount) AS total
                FROM expenses WHERE user_id = ?
                GROUP BY category ORDER BY total DESC
                """,
                (user_id,)
            ).fetchall()

            reply = (
                "💰 SMART EXPENSE INSIGHTS\n\n"
                f"Total spending: ₹{result['total']:.2f}\n"
                f"Transactions: {result['count']}\n\n"
            )

            if highest:
                reply += (
                    f"Highest expense: {highest['title']} "
                    f"(₹{highest['amount']:.2f})\n\n"
                )

            reply += "CATEGORY-WISE SPENDING\n"
            for c in categories:
                reply += (
                    f"• {c['category'] or 'Uncategorized'}: "
                    f"₹{c['total']:.2f}\n"
                )

        # 16. GENERAL EXPENSE TOTAL
        elif "expense" in message or "spending" in message:
            total = connection.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses WHERE user_id = ?
                """,
                (user_id,)
            ).fetchone()["total"]

            reply = f"💰 Your total expenses are ₹{total:.2f}."

        # 17. PENDING TASKS
        elif "pending" in message or "show my tasks" in message:
            tasks = connection.execute(
                """
                SELECT title, due_date FROM tasks
                WHERE user_id = ? AND status = 'Pending'
                """,
                (user_id,)
            ).fetchall()

            if tasks:
                reply = "📋 YOUR PENDING TASKS\n\n"
                for t in tasks:
                    reply += (
                        f"• {t['title']} - "
                        f"Due: {t['due_date'] or 'Not set'}\n"
                    )
            else:
                reply = "✅ You have no pending tasks."

        # 18. COMPLETED TASKS
        elif "completed" in message:
            tasks = connection.execute(
                """
                SELECT title FROM tasks
                WHERE user_id = ? AND status = 'Completed'
                """,
                (user_id,)
            ).fetchall()

            if tasks:
                reply = "✅ COMPLETED TASKS\n\n"
                for t in tasks:
                    reply += f"• {t['title']}\n"
            else:
                reply = "No completed tasks found."

        # 19. PRODUCTIVITY SCORE
        elif "productivity score" in message:
            task_data = connection.execute(
                """
                SELECT COUNT(*) AS total,
                SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed
                FROM tasks WHERE user_id = ?
                """,
                (user_id,)
            ).fetchone()

            study_minutes = connection.execute(
                """
                SELECT COALESCE(SUM(duration), 0) AS total
                FROM study_plans
                WHERE user_id = ? AND study_date BETWEEN ? AND ?
                """,
                (user_id, week_start.isoformat(), week_end.isoformat())
            ).fetchone()["total"]

            total_tasks = task_data["total"]
            completed_tasks = task_data["completed"] or 0

            task_score = (
                completed_tasks / total_tasks * 70
                if total_tasks else 0
            )
            study_score = min(study_minutes / 600 * 30, 30)
            score = round(task_score + study_score)

            reply = (
                "🏆 YOUR PRODUCTIVITY SCORE\n\n"
                f"Score: {score}/100\n"
                f"Completed tasks: {completed_tasks}/{total_tasks}\n"
                f"This week's study time: {study_minutes} minutes\n\n"
            )

            if score >= 80:
                reply += "🌟 Excellent productivity!"
            elif score >= 50:
                reply += "👍 Good progress. Keep improving!"
            else:
                reply += "💪 Set small daily goals and stay consistent."

        # 20. WEEKLY PRODUCTIVITY REPORT
        elif "weekly productivity" in message:
            study = connection.execute(
                """
                SELECT COALESCE(SUM(duration), 0) AS total
                FROM study_plans
                WHERE user_id = ? AND study_date BETWEEN ? AND ?
                """,
                (user_id, week_start.isoformat(), week_end.isoformat())
            ).fetchone()["total"]

            pending = connection.execute(
                """
                SELECT COUNT(*) AS total FROM tasks
                WHERE user_id = ? AND status = 'Pending'
                """,
                (user_id,)
            ).fetchone()["total"]

            completed = connection.execute(
                """
                SELECT COUNT(*) AS total FROM tasks
                WHERE user_id = ? AND status = 'Completed'
                """,
                (user_id,)
            ).fetchone()["total"]

            reply = (
                "📊 WEEKLY PRODUCTIVITY REPORT\n\n"
                f"Study time this week: {study} minutes\n"
                f"Completed tasks: {completed}\n"
                f"Pending tasks: {pending}\n\n"
                "Keep working towards your weekly goals!"
            )

        # 21. DAILY SUMMARY
        elif "daily summary" in message or "today summary" in message:
            pending = connection.execute(
                """
                SELECT COUNT(*) AS total FROM tasks
                WHERE user_id = ? AND status = 'Pending'
                """,
                (user_id,)
            ).fetchone()["total"]

            completed = connection.execute(
                """
                SELECT COUNT(*) AS total FROM tasks
                WHERE user_id = ? AND status = 'Completed'
                """,
                (user_id,)
            ).fetchone()["total"]

            study = connection.execute(
                """
                SELECT COUNT(*) AS total_plans,
                       COALESCE(SUM(duration), 0) AS minutes
                FROM study_plans
                WHERE user_id = ? AND study_date = ?
                """,
                (user_id, today_text)
            ).fetchone()

            expense = connection.execute(
                """
                SELECT COALESCE(SUM(amount), 0) AS total
                FROM expenses WHERE user_id = ?
                """,
                (user_id,)
            ).fetchone()["total"]

            reply = (
                "📅 DAILY SUMMARY\n\n"
                f"📋 Pending tasks: {pending}\n"
                f"✅ Completed tasks: {completed}\n"
                f"📚 Study plans: {study['total_plans']}\n"
                f"⏱️ Study time: {study['minutes']} minutes\n"
                f"💰 Total expenses: ₹{expense:.2f}"
            )

        # 22. PRODUCTIVITY SUGGESTIONS
        elif "suggestion" in message or "productivity" in message:
            pending = connection.execute(
                """
                SELECT COUNT(*) AS total FROM tasks
                WHERE user_id = ? AND status = 'Pending'
                """,
                (user_id,)
            ).fetchone()["total"]

            study = connection.execute(
                """
                SELECT COALESCE(SUM(duration), 0) AS total
                FROM study_plans WHERE user_id = ?
                """,
                (user_id,)
            ).fetchone()["total"]

            reply = "🤖 PRODUCTIVITY SUGGESTIONS\n\n"

            if pending:
                reply += f"📋 You have {pending} pending tasks. Prioritize them.\n\n"
            else:
                reply += "✅ No pending tasks. Great job!\n\n"

            if study < 120:
                reply += "📚 Try to schedule more study time.\n\n"
            else:
                reply += "🎯 Good study progress. Maintain consistency.\n\n"

            reply += "💡 Use focused study sessions and take short breaks."

        # 23. TASK PRIORITY
        elif "priority" in message or "overdue" in message:
            tasks = connection.execute(
                """
                SELECT title, due_date FROM tasks
                WHERE user_id = ? AND status = 'Pending'
                ORDER BY
                    CASE
                        WHEN due_date IS NULL OR due_date = '' THEN 2
                        WHEN due_date < ? THEN 0
                        ELSE 1
                    END,
                    due_date ASC
                """,
                (user_id, today_text)
            ).fetchall()

            if tasks:
                reply = "🎯 SMART TASK PRIORITY\n\n"
                for t in tasks:
                    if not t["due_date"]:
                        label = "⚪ No deadline"
                    elif t["due_date"] < today_text:
                        label = "🔴 Overdue"
                    else:
                        label = "🟢 Upcoming"

                    reply += (
                        f"📋 {t['title']}\n"
                        f"{label} | Due: {t['due_date'] or 'Not set'}\n\n"
                    )
            else:
                reply = "🎉 No pending tasks."

        # 24. DEADLINE ALERTS
        elif (
            "deadline alert" in message
            or "upcoming deadlines" in message
            or "due soon" in message
        ):
            tasks = connection.execute(
                """
                SELECT title, due_date FROM tasks
                WHERE user_id = ?
                AND status = 'Pending'
                AND due_date IS NOT NULL
                AND due_date != ''
                AND due_date <= ?
                ORDER BY due_date
                """,
                (user_id, (today + timedelta(days=7)).isoformat())
            ).fetchall()

            if tasks:
                reply = "🔔 DEADLINE ALERTS\n\n"
                for t in tasks:
                    try:
                        due = date.fromisoformat(t["due_date"])
                        if due < today:
                            label = "🔴 OVERDUE"
                        elif due == today:
                            label = "🟠 DUE TODAY"
                        elif due == today + timedelta(days=1):
                            label = "🟡 DUE TOMORROW"
                        else:
                            label = "🟢 UPCOMING"
                    except ValueError:
                        label = "Deadline"

                    reply += f"• {t['title']} - {label} ({t['due_date']})\n"
            else:
                reply = "🎉 No upcoming deadlines!"

        # 25. PDF SUMMARY
        elif message.startswith("summarize pdf:"):
            filename = message.replace("summarize pdf:", "", 1).strip()

            document = connection.execute(
                """
                SELECT filename, file_path FROM documents
                WHERE user_id = ? AND LOWER(filename) = LOWER(?)
                """,
                (user_id, filename)
            ).fetchone()

            if document:
                try:
                    import fitz
                    from pathlib import Path

                    file_path = Path(document["file_path"])

                    if not file_path.is_file():
                        reply = "PDF file could not be found."
                    else:
                        pdf = fitz.open(str(file_path))
                        text_content = "\n".join(
                            page.get_text() for page in pdf
                        )
                        pdf.close()

                        if text_content.strip():
                            sentences = [
                                s.strip()
                                for s in text_content.replace("\n", " ").split(".")
                                if s.strip()
                            ]
                            summary = ". ".join(sentences[:5])

                            reply = (
                                f"📄 PDF SUMMARY: {filename}\n\n"
                                f"{summary[:3000]}"
                            )
                        else:
                            reply = "No readable text found in this PDF."
                except Exception:
                    reply = "Could not read this PDF. Please check the file."
            else:
                reply = "Document not found. Check the uploaded filename."

        # 26. ASK QUESTION FROM PDF
        elif message.startswith("ask pdf:"):
            details = message.replace("ask pdf:", "", 1).strip()
            parts = [x.strip() for x in details.split(",", 1)]

            if len(parts) != 2:
                reply = "Use: Ask PDF: filename.pdf, your question"
            else:
                filename, question = parts

                document = connection.execute(
                    """
                    SELECT file_path FROM documents
                    WHERE user_id = ? AND LOWER(filename) = LOWER(?)
                    """,
                    (user_id, filename)
                ).fetchone()

                if document:
                    try:
                        import fitz
                        from pathlib import Path

                        file_path = Path(document["file_path"])

                        if not file_path.is_file():
                            reply = "PDF file could not be found."
                        else:
                            pdf = fitz.open(str(file_path))
                            content = "\n".join(
                                page.get_text() for page in pdf
                            )
                            pdf.close()

                            words = [
                                w.lower().strip(".,?!:")
                                for w in question.split()
                                if len(w) > 2
                            ]

                            sentences = [
                                s.strip()
                                for s in content.replace("\n", " ").split(".")
                                if s.strip()
                            ]

                            matches = [
                                s for s in sentences
                                if any(word in s.lower() for word in words)
                            ]

                            if matches:
                                reply = (
                                    "📄 ANSWER FROM YOUR PDF\n\n"
                                    + ". ".join(matches[:5])[:2500]
                                )
                            else:
                                reply = (
                                    "I couldn't find a matching answer "
                                    "in the extracted PDF text."
                                )
                    except Exception:
                        reply = "Could not read this PDF."
                else:
                    reply = "Document not found. Check the uploaded filename."

        # 27. GREETINGS
        elif message in ["hi", "hello", "hey"]:
            reply = (
                "Hello! 👋 Welcome to LifeAssist.\n"
                "How can I help you today?"
            )

        # 28. THANK YOU
        elif "thank" in message:
            reply = "You're welcome! Keep being productive. 🌟"

        # 29. HELP
        else:
            reply = (
                "🤖 LIFEASSIST - AVAILABLE COMMANDS\n\n"
                "TASKS:\n"
                "• Add task: Title | 2026-12-20\n"
                "• Complete task: Task title\n"
                "• Delete task: Task title\n"
                "• Update task: Old title, New title\n"
                "• Search task: Keyword\n"
                "• Show my pending tasks\n"
                "• Show my completed tasks\n"
                "• Show my task priority\n"
                "• Show my upcoming deadlines\n\n"
                "EXPENSES:\n"
                "• Add expense: Notebook, 100, Education\n"
                "• Delete expense: Notebook\n"
                "• Show my expenses\n"
                "• Show monthly expenses\n"
                "• Show my expense insights\n"
                "• Show budget status\n"
                "• Give me saving suggestions\n\n"
                "STUDY:\n"
                "• Add study: Java, Inheritance, 60\n"
                "• Show my study plans\n"
                "• Show weekly study report\n"
                "• Show subject-wise study analysis\n\n"
                "PRODUCTIVITY:\n"
                "• Show my productivity score\n"
                "• Show weekly productivity report\n"
                "• Show my daily summary\n"
                "• Give me productivity suggestions\n\n"
                "PDF:\n"
                "• Summarize PDF: filename.pdf\n"
                "• Ask PDF: filename.pdf, your question"
            )

    finally:
        connection.close()

    return jsonify({"reply": reply})



# DAILY REMINDER AND NOTIFICATION SYSTEM


# Display all reminders
@app.route("/reminders")
def reminders():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    all_reminders = connection.execute(
        """
        SELECT * FROM reminders
        WHERE user_id = ?
        ORDER BY reminder_date ASC, reminder_time ASC
        """,
        (session["user_id"],)
    ).fetchall()

    connection.close()

    return render_template(
        "reminders.html",
        reminders=all_reminders
    )


# Add a new reminder

    
@app.route("/add_reminder", methods=["POST"])
def add_reminder():

    print("ADD REMINDER ROUTE CALLED")
    print("FORM DATA:", request.form.to_dict())
    print("USER ID:", session.get("user_id"))
    if "user_id" not in session:
        return redirect(url_for("login"))

    title = request.form.get("title", "").strip()
    message = request.form.get("message", "").strip()
    reminder_date = request.form.get("reminder_date", "").strip()
    reminder_time = request.form.get("reminder_time", "").strip()

    repeat_daily = 1 if request.form.get("repeat_daily") == "on" else 0

    if not title or not message or not reminder_date or not reminder_time:
        flash("Please fill in all fields.", "error")
        return redirect(url_for("reminders"))

    connection = get_db_connection()

    try:
        connection.execute(
            """
            INSERT INTO reminders
            (user_id, title, message, reminder_date, reminder_time, repeat_daily)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                title,
                message,
                reminder_date,
                reminder_time,
                repeat_daily
            )
        )

        connection.commit()

        print("REMINDER SAVED SUCCESSFULLY!")

        flash("Reminder added successfully!", "success")

    except Exception as e:
        connection.rollback()
        print("REMINDER ERROR:", e)
        flash("Could not save reminder. Check terminal.", "error")

    finally:
        connection.close()

    return redirect(url_for("reminders"))

# Delete a reminder
@app.route("/delete_reminder/<int:reminder_id>", methods=["POST"])
def delete_reminder(reminder_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()

    connection.execute(
        """
        DELETE FROM reminders
        WHERE id = ? AND user_id = ?
        """,
        (reminder_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    flash("Reminder deleted successfully!", "success")

    return redirect(url_for("reminders"))


# Check reminders and create notifications
@app.route("/api/check_reminders")
def check_reminders():

    if "user_id" not in session:
        return jsonify({"error": "Please login first."}), 401

    user_id = session["user_id"]
    now = datetime.now()

    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")

    connection = get_db_connection()

    due_reminders = connection.execute(
        """
        SELECT * FROM reminders
        WHERE user_id = ?
        AND is_active = 1
        AND (
            reminder_date < ?
            OR (reminder_date = ? AND reminder_time <= ?)
        )
        """,
        (user_id, today, today, current_time)
    ).fetchall()

    triggered = []

    for reminder in due_reminders:

        if reminder["last_triggered_date"] == today:
            continue

        # One-time reminders should only trigger on their scheduled date.
        if not reminder["repeat_daily"] and reminder["reminder_date"] != today:
            continue

        connection.execute(
            """
            INSERT INTO notifications
            (user_id, title, message, notification_type)
            VALUES (?, ?, ?, ?)
            """,
            (
                user_id,
                reminder["title"],
                reminder["message"],
                "reminder"
            )
        )

        connection.execute(
            """
            UPDATE reminders
            SET last_triggered_date = ?
            WHERE id = ? AND user_id = ?
            """,
            (today, reminder["id"], user_id)
        )

        if not reminder["repeat_daily"]:
            connection.execute(
                """
                UPDATE reminders
                SET is_active = 0
                WHERE id = ? AND user_id = ?
                """,
                (reminder["id"], user_id)
            )

        triggered.append({
            "title": reminder["title"],
            "message": reminder["message"]
        })

    connection.commit()

    notifications = connection.execute(
        """
        SELECT id, title, message, notification_type,
               is_read, created_at
        FROM notifications
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 20
        """,
        (user_id,)
    ).fetchall()

    unread_count = connection.execute(
        """
        SELECT COUNT(*) AS total
        FROM notifications
        WHERE user_id = ? AND is_read = 0
        """,
        (user_id,)
    ).fetchone()["total"]

    connection.close()

    return jsonify({
        "triggered": triggered,
        "notifications": [dict(n) for n in notifications],
        "unread_count": unread_count
    })


# Mark notification as read
@app.route(
    "/api/notifications/read/<int:notification_id>",
    methods=["POST"]
)
def mark_notification_read(notification_id):

    if "user_id" not in session:
        return jsonify({"error": "Please login first."}), 401

    connection = get_db_connection()

    connection.execute(
        """
        UPDATE notifications
        SET is_read = 1
        WHERE id = ? AND user_id = ?
        """,
        (notification_id, session["user_id"])
    )

    connection.commit()
    connection.close()

    return jsonify({"success": True})

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
