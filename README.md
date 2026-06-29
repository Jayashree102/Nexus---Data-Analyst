# AI Data Analyst — Local Data Intelligence Tool


Local Server: http://192.168.20.176:5000
Live demo: https://nexus-f39y.onrender.com/

AI Data Analyst is a full-stack web application that allows users to upload datasets (CSV/Excel) and ask questions about them in plain English. The app provides real computed answers (not guesses), interactive charts, and clear explanations — all running locally on your machine with zero external APIs.

## Key Features

- **Claymorphism UI**: A soft, "puffy" 3D design language with flat pastel colors and rounded corners.
- **Rule-Based NLU Engine**: Custom natural language understanding built with keywords and fuzzy matching (no LLM/OpenAI/Claude required).
- **Proactive Insights**: Auto-discovers trends, correlations, and outliers immediately after upload.
- **Socratic Sanity Checks**: Warns about small sample sizes or potential Simpson's Paradox reversals.
- **Audit Trail**: Full history of questions, results, and the generated pandas code.
- **Show Your Work**: Collapsible code panels showing the exact pandas logic executed.

## Tech Stack

- **Backend**: Python, Flask, Jinja2
- **Data Engine**: pandas, NumPy
- **Database**: SQLite (session & history metadata)
- **Frontend**: Vanilla HTML5, CSS3, JavaScript (ES6+)
- **Charts**: Chart.js (via CDN)
- **Icons**: Font Awesome (via CDN)

## NLU Logic (How it works)

The application uses a modular NLU pipeline in `utils/nlu_parser.py`:

1.  **Tokenization**: Questions are cleaned and split into tokens, bigrams, and trigrams.
2.  **Intent Detection**: Matches phrases against a dictionary of ~200 keywords to determine the intent (aggregation, trend, comparison, correlation, top_n, etc.).
3.  **Fuzzy Column Resolution**: Uses `difflib.get_close_matches` to link user terms (e.g., "sales") to actual column names (e.g., "total_sales").
4.  **Ambiguity Detection**: If a term matches multiple columns (e.g., "revenue" matching both `revenue_gross` and `revenue_net`), the app asks for clarification instead of guessing.
5.  **Programmatic execution**: The resolved intent and columns are passed to `query_executor.py`, which builds a pandas call chain (e.g., `df.groupby('region')['sales'].mean()`) and executes it safely.

## Setup & Run

### 1. Prerequisites
- Python 3.8 or higher.

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Run the Application
```bash
python app.py
```
Wait for the server to start (typically at `http://127.0.0.1:5000`).

### 4. Load Sample Data
You can click the "Try with sample data" button on the landing page to load a synthetic e-commerce dataset containing 500 rows and 16 columns, specifically designed to test all features.

## Project Structure

```text
/
├── app.py                  # Entry point
├── config.py               # Application settings
├── database.py             # SQLite management
├── utils/                  # Core logic engine
│   ├── nlu_parser.py       # Rule-based NLU
│   ├── query_executor.py   # Pandas code generator
│   ├── data_quality.py     # Assessment logic
│   ├── insight_generator.py# Proactive discovery
│   └── sanity_checks.py    # Statistical validation
├── static/                 # CSS, JS, and UI assets
├── templates/              # HTML via Jinja2
└── sample_data/            # Synthetic CSV data
```
