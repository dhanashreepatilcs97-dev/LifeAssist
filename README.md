**LifeAssist – Smart Personal Assistant**

LifeAssist is a Python-based web application designed to help students and individuals manage their daily activities, study schedules, tasks, expenses and important documents in one place.
 Features

- **User Authentication:** Secure registration and login.
- **Smart Task Manager:** Add, complete and manage daily tasks.
- **Study Planner:** Organize study schedules by subject and topic.
- **Expense Manager:** Record and track daily expenses.
- **Monthly Budget:** Set budgets and monitor spending.
- **Daily Reminders:** Create reminders for important activities.
- **AI Personal Assistant:** Get information about tasks, expenses and study plans.
- **Document Organizer:** Upload and manage PDF documents.
- **PDF Assistant:** Extract and search information from PDF files.
- **Productivity Analytics:** View task, study and expense statistics through charts.
- **Excel Database Export:** Export database tables into an Excel workbook.

 Technologies Used

- Python
- Flask
- SQLite
- HTML
- CSS
- JavaScript
- Matplotlib
- Pandas / PyMuPDF (where used)
- OpenPyXL

## Project Structure

```text
LifeAssistant/
│
├── app.py
├── database.py
├── export_database.py
├── requirements.txt
├── .gitignore
│
├── static/
│   ├── charts/
│   ├── images/
│   └── style.css
│
└── templates/
    ├── dashboard.html
    ├── login.html
    ├── register.html
    ├── tasks.html
    ├── study.html
    ├── expenses.html
    ├── budget.html
    ├── reminders.html
    ├── documents.html
    ├── assistant.html
    └── analytics.html
```

## Installation and Setup

### 1. Clone the repository

bash
git clone https://github.com/dhanashreepatilcs97-dev/LifeAssist.git


### 2. Open the project folder

```bash
cd LifeAssist
```

### 3. Create a virtual environment

```bash
python -m venv venv
```

### 4. Activate the virtual environment

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Initialize the database

Follow the database initialization instructions in `database.py`.

### 7. Run the application

```bash
python app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

## Project Objective

The main objective of LifeAssist is to provide a single platform for managing personal productivity, academic activities and everyday tasks.

## Developer

**Dhanashree Patil**

MCA Student | Data Science

## GitHub Repository

https://github.com/dhanashreepatilcs97-dev/LifeAssist
