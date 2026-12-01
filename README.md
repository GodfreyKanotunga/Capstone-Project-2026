# Zagimore ETL Procedure Validator

**Capstone Project 2026 · MS Applied Data Science · Clarkson University**
**Author:** Godfrey M. Kanotunga · **Faculty advisor:** Professor Boris Jukic

An automated tool that grades student Zagimore ETL and data warehouse projects. It finds every student's databases on the class MySQL server, runs their row count validation procedures, explains each failure in plain English, and saves a formatted Excel report with grading flags for the whole class.

Students who did not write validation procedures are still checked: the validator finds their tables itself and compares row counts directly, so they can get partial credit.

**Student databases are never changed.** The tool only reads data and runs the students' own validation procedures.

---

## Table of Contents

1. [Problem](#problem)
2. [Solution](#solution)
3. [Goals](#goals)
4. [Repository Contents](#repository-contents)
5. [Requirements](#requirements)
6. [Setup](#setup)
7. [How to Run](#how-to-run)
8. [How It Works](#how-it-works)
9. [Validation Checks](#validation-checks)
10. [Reading Procedure Results](#reading-procedure-results)
11. [Failure Diagnosis](#failure-diagnosis)
12. [Generic Fallback (No Procedures)](#generic-fallback-no-procedures)
13. [Output](#output)
14. [Statuses and Grading Flags](#statuses-and-grading-flags)
15. [Configuration](#configuration)
16. [Security and Privacy](#security-and-privacy)
17. [Troubleshooting](#troubleshooting)
18. [Limitations](#limitations)
19. [Version History](#version-history)
20. [Future Work](#future-work)
21. [Acknowledgements](#acknowledgements)

---

## Problem

In the Zagimore data warehousing course, each student builds an ETL process with three layers:

- **Source:** the operational Zagimore database
- **DS (data staging):** where data is extracted and cleaned
- **DW (data warehouse):** the final fact and dimension tables

Grading this by hand is slow:

- Open each student's account one at a time
- Run their stored procedures
- Compare row counts between source, staging and warehouse
- Work out what went wrong and write it down

With two course sections this takes many hours, and different graders can reach different results.

## Solution

The validator does the whole process in one run:

- **Finds students automatically** from the database list on the server. No student list needs to be typed in.
- **Finds all three layers** (source, DS, DW) for each student.
- **Covers both sections** and their different naming styles.
- **Handles different procedure names and output formats.** Students write their procedures differently, so the tool tries many known names and reads several result layouts.
- **Explains every failure in plain English**, for example "300 extra rows in DS carried into DW -- likely duplicate load".
- **Checks students with no procedures** by finding their tables and counting rows itself.
- **Gives each student a grading flag** such as FULL PASS, PARTIAL CREDIT or NEEDS REVIEW.
- **Saves a colour-coded Excel report** and a CSV file.

## Goals

1. Compare source tables with the fact and dimension tables in the staging and warehouse databases.
2. Access each student's databases and run the row count checks automatically.
3. Report which checks passed and which failed for each student.
4. State the type of failure for each failed check.
5. Give feedback students can use to fix their ETL.
6. Support fair partial credit for students who did not write procedures.
7. Cut the manual grading time for the professor or graduate assistant.

## Repository Contents

| File | Purpose |
|---|---|
| `zagimore_validator_v3.py` | **Current version.** Run this one. |
| `zagimore_validator_v2.py` | Earlier version, kept for reference (CSV output only) |
| `requirements.txt` | Python packages needed |
| `.env.example` | Template for database login settings |
| `.gitignore` | Keeps `.env` (passwords) and report files (student data) out of GitHub |
| `README.md` | This documentation |

## Requirements

- Python 3.8 or newer
- Access to the Clarkson MySQL server (`mysql.clarksonmsda.org`)
- **Clarkson VPN (FortiClient) connected.** The server can't be reached without it.
- A MySQL account that can see the student Zagimore databases (instructor or GA account)

## Setup

**1. Get the code**

```bash
git clone https://github.com/GodfreyKanotunga/Capstone-Project-2026.git
cd Capstone-Project-2026
```

**2. (Optional) Create a virtual environment**

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate
```

**3. Install packages**

```bash
pip install -r requirements.txt
```

**4. Add your database login**

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

Edit `.env`:

```
DB_HOST=mysql.clarksonmsda.org
DB_PORT=3306
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
```

- `DB_PASSWORD` is optional for v3. If you leave it out, v3 asks for the password when it starts (the password is not shown as you type).
- `.env` is in `.gitignore`, so it is never uploaded to GitHub.
- You can also set these as normal environment variables instead of using `.env`.

## How to Run

1. Connect to the Clarkson VPN.
2. Run one of these:

```bash
# All students, both sections
python zagimore_validator_v3.py

# Only the Spring 2026 tagged section (Section A)
python zagimore_validator_v3.py --cohort S26

# Only the untagged section (Section B)
python zagimore_validator_v3.py --cohort legacy

# Save reports to a different folder
python zagimore_validator_v3.py --output-dir reports
```

| Option | Values | Default | What it does |
|---|---|---|---|
| `--cohort` | `all`, `S26`, `legacy` | `all` | Which students to check |
| `--output-dir` | any folder | the script's folder | Where to save the reports (created if missing) |

The script will:

1. Connect to the server and list all Zagimore databases.
2. Print the students found in each section.
3. Run every check for every student and print the results.
4. Print a final summary.
5. Save two timestamped reports:
   - `Zagimore Validation v3 YYYY-MM-DD HHMM.xlsx`
   - `Validation Report v3 YYYY-MM-DD HHMM.csv`

## How It Works

```
 ┌──────────────────────────────┐
 │ 1. Connect to MySQL          │  login from .env, environment or prompt
 └──────────────┬───────────────┘
                ▼
 ┌──────────────────────────────┐
 │ 2. Discover students         │  SHOW DATABASES LIKE '%ZAGIMORE%'
 │    and their 3 layers        │  group source / DS / DW by username
 └──────────────┬───────────────┘
                ▼
 ┌──────────────────────────────┐
 │ 3. For each student & check: │
 │    try procedure names       │
 └───────┬──────────────┬───────┘
   found │              │ none found
         ▼              ▼
 ┌──────────────┐ ┌──────────────────────┐
 │ Read the     │ │ Generic fallback:    │
 │ procedure's  │ │ find tables via      │
 │ output       │ │ INFORMATION_SCHEMA,  │
 │              │ │ count rows directly  │
 └───────┬──────┘ └──────────┬───────────┘
         └─────────┬─────────┘
                   ▼
 ┌──────────────────────────────┐
 │ 4. Diagnose: compare         │  plain-English reason
 │    source vs DS vs DW        │  for every problem
 └──────────────┬───────────────┘
                ▼
 ┌──────────────────────────────┐
 │ 5. Grading flag per student  │
 │    Excel + CSV report        │
 └──────────────────────────────┘
```

### Database discovery

The script looks for every database with `ZAGIMORE` in its name and groups them by username into three layers.

| Section | Source | DS (staging) | DW (warehouse) |
|---|---|---|---|
| **A** (tagged, `S26`) | `<user>_S26_ZAGIMORE` | `<user>_S26_ZAGIMORE_DS` | `<user>_S26_ZAGIMORE_DW` |
| **B** (untagged / legacy) | `<user>_ZAGIMORE` | `<user>_ZAGIMORE_DS` or `<user>_ZAGIMOREDS` | `<user>_ZAGIMORE_DW` or `<user>_ZAGIMOREDW` |

- Matching is not case-sensitive.
- Databases with non-standard names can be added by hand in `MANUAL_STUDENTS` (see [Configuration](#configuration)).
- A student with no DS database is reported as **NO DS DATABASE**.

## Validation Checks

Each student gets four checks. For each check, the script tries these procedure names in order and uses the first one that runs.

| Check | Procedure names tried |
|---|---|
| **Fact Table (Revenue)** | `sp_validate_row_counts_enhanced`, `sp_validate_row_counts`, `validate_fact_row_count`, `validate_row_counts`, `validate_row_count`, `p_validate_raw_counts` |
| **Customer Dimension** | `sp_validate_customer_dimension`, `validate_customer_dimension_row_count`, `validate_customer_dimension`, `validate_customer_row_count` |
| **Product Dimension** | `sp_validate_product_dimension`, `validate_product_dimension_row_count`, `validate_product_dimension`, `validate_product_row_count` |
| **Store Dimension** | `sp_validate_store_dimension`, `validate_store_dimension_row_count`, `validate_store_dimension`, `validate_store_row_count` |

If none of the names run, the check uses the [generic fallback](#generic-fallback-no-procedures).

## Reading Procedure Results

Students' procedures return results in different layouts. The validator tries these in order:

| Order | Layout | Example | How it's read |
|---|---|---|---|
| 1 | **Count columns (wide)** | `SourceRowCount`, `DSRowCount`, `DWRowCount` | Counts taken from the first row, then [diagnosed](#failure-diagnosis) |
| 2 | **Label + count rows (long)** | `('Source', 50)`, `('DS staging', 50)`, `('DW', 50)` | Labels with SOURCE/SRC/OPERATIONAL, DS/STAGING/STAGE, DW/WAREHOUSE matched to counts, then diagnosed |
| 3 | **Status column** | `validation_status = PASS` | Uses the procedure's own PASS / FAIL |
| 4 | **Difference columns** | `source_minus_ds`, `ds_minus_dw`, `difference`, `diff` | PASS if every difference is 0 |

Recognised count column names (not case-sensitive):

- Source: `sourcerowcount`, `src_rows`, `src_total`, `source_total`
- DS: `dsrowcount`, `ds_rows`, `ds_total`
- DW: `dwrowcount`, `dw_rows`, `dw_total`

If none of these fit, the result is **UNKNOWN** and the raw output is shown in the report for a manual look.

## Failure Diagnosis

When row counts are available, the validator compares the three layers and explains what most likely went wrong.

| Situation | Status | Diagnosis in report | Likely cause |
|---|---|---|---|
| Source = DS = DW | PASS | `all layers match` | Correct ETL |
| DS = 0 | FAIL | `DS staging table empty -- ETL refresh never ran` | Refresh procedure never run |
| DS > 0 but DW = 0 | FAIL | `DW not loaded -- DS staged but warehouse load never ran` | Warehouse load step skipped |
| DS > Source | FAIL | `N extra rows in DS -- likely duplicate load` | Refresh run more than once without truncating |
| DS > Source and DW = DS | FAIL | `N extra rows in DS carried into DW` | Duplicate load carried through |
| DS < Source | FAIL | `N rows missing in DS -- incomplete extract or WHERE clause dropping rows` | Bad filter or join in the extract |
| DW > DS | FAIL | `N extra rows in DW vs DS -- DW load likely ran multiple times` | Warehouse load run more than once |
| DW < DS | FAIL | `N rows missing in DW vs DS -- incomplete warehouse load` | Rows lost in the load |
| DW table not found | FAIL | `DW table not found` | Warehouse layer missing or oddly named |
| DS table not found | FAIL | `DS table not found` | Staging table missing or oddly named |
| Source table not found | UNKNOWN | `source table not found -- cannot verify extract` | Can't check without the source |

Every diagnosis includes the actual counts, for example `src=300, DS=600, DW=600`.

## Generic Fallback (No Procedures)

If a student has no validation procedure for a check, the validator checks the data itself:

1. Lists the tables in the student's source, DS and DW databases using `INFORMATION_SCHEMA`.
2. Finds the right table in each layer by keyword (names are compared in upper case with symbols removed):

| Check | Source table | DS / DW table keywords | Backup keywords |
|---|---|---|---|
| Fact Table (Revenue) | `SOLDVIA`, `SALESTRANSACTION`, `SALES` | `FACT`, `REVENUE` | `SALES` |
| Customer Dimension | `CUSTOMER` | `CUSTOMER` | `CUST` |
| Product Dimension | `PRODUCT` | `PRODUCT` | `PROD` |
| Store Dimension | `STORE` | `STORE` | `STOR` |

   Tables with `DIM` or `FACT` in the name are preferred, then shorter names.

3. Runs `SELECT COUNT(*)` on each table and applies the same [diagnosis rules](#failure-diagnosis).
4. Marks the result **GENERIC PASS** or **GENERIC FAIL**, so the grader knows the student didn't write the procedure.

If the DS table can't be matched, the report lists the tables that are there and marks the check **UNKNOWN** for manual review.

## Output

### Excel report (`Zagimore Validation v3 YYYY-MM-DD HHMM.xlsx`)

| Sheet | Contents |
|---|---|
| **Summary** | One row per student: status of each of the 4 checks (colour-coded), grading flag, key issues |
| **Detailed Diagnostics** | One row per student per check: method, procedure or tables used, status, source/DS/DW row counts, full diagnosis |
| **Grading Flags** | Students grouped by grading flag with counts, plus a colour legend |

Colours: green = PASS, blue = GENERIC PASS, red = FAIL, orange = GENERIC FAIL, grey = UNKNOWN / no database / connection error.

### CSV report (`Validation Report v3 YYYY-MM-DD HHMM.csv`)

Raw data with one row per student per check:

`student, section, check, method, procedure_or_tables, status, src_count, ds_count, dw_count, diagnosis, source_db, ds_db, dw_db, timestamp`

### Console

```
======================================================================
  Student  : smithj  |  Section A
  Source   : smithj_S26_ZAGIMORE
  DS       : smithj_S26_ZAGIMORE_DS
  DW       : smithj_S26_ZAGIMORE_DW
======================================================================

  [Fact Table (Revenue)]
  FAIL  (procedure: sp_validate_row_counts_enhanced)
  src=300, DS=600, DW=600 -- 300 extra rows in DS carried into DW -- likely duplicate load (refresh ran multiple times without truncate)
```

## Statuses and Grading Flags

### Check statuses

| Status | Meaning |
|---|---|
| **PASS** | Student's procedure ran and all layers match |
| **FAIL** | Student's procedure ran and data problems were found |
| **GENERIC PASS** | No procedure; the validator's own check passed (partial credit candidate) |
| **GENERIC FAIL** | No procedure, and data problems were found |
| **UNKNOWN** | Output couldn't be read; review by hand |
| **NO DS DATABASE** | No staging database found for the student |
| **CONNECTION ERROR** | The DS database couldn't be opened |

### Grading flags (one per student)

| Flag | When it's given |
|---|---|
| **FULL PASS** | All 4 checks PASS using the student's own procedures |
| **PARTIAL CREDIT (no procedures, pipeline clean)** | No procedures, but all generic checks pass |
| **MIXED (some procedures missing, pipeline clean)** | Some procedures missing, but all checks pass |
| **PIPELINE ISSUES** | All procedures present, but at least one check fails |
| **NO PROCS + PIPELINE ISSUES** | No procedures, and data problems found |
| **MIXED (missing procedures and pipeline issues)** | Some procedures missing and some checks fail |
| **NEEDS REVIEW** | Any UNKNOWN or connection error |
| **NO DATABASE** | No DS database at all |

The flags support grading decisions; the final grade is up to the instructor.

## Configuration

Settings at the top of `zagimore_validator_v3.py`:

| Setting | Purpose |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` | Read from `.env` / environment variables |
| `TAG` | Semester tag (default `S26`). Change it (e.g. `F26`) to reuse the tool next term. |
| `MANUAL_STUDENTS` | Databases that don't follow the naming rules. Each entry gives `username`, `section`, `source_db`, `ds_db`, `dw_db`. |
| `CHECKS` | Procedure names and table keywords for each check. Add a name here to support a new student naming style. |
| `OUTPUT_DIR` | Default report folder (the script's folder) |

Example `MANUAL_STUDENTS` entry:

```python
MANUAL_STUDENTS = [
    {"username": "kanotugm", "section": "A",
     "source_db": "kanotugm_ZAGIMORE",
     "ds_db": "kanotugm_ZagiClass_DS",
     "dw_db": "kanotugm_ZAGIMORE_DW"},
]
```

## Security and Privacy

- **No passwords in the code.** Login details come from `.env`, environment variables, or a hidden prompt.
- **`.env` is never uploaded.** It is listed in `.gitignore`.
- **Student reports are never uploaded.** Report files contain student usernames and results, so `.gitignore` excludes the report files (`Validation Report*.csv`, `Zagimore Validation*.xlsx`) and `reports/`. Share reports only with the instructor.
- **Read-only on student data.** The tool runs `SHOW DATABASES`, `INFORMATION_SCHEMA` queries, `SELECT COUNT(*)`, and `CALL` on validation procedures. The procedures are written by students, so run the tool with an account that has only the access it needs.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Could not connect to MySQL server` | Connect to the Clarkson VPN (FortiClient) and check your username and password |
| `ModuleNotFoundError: No module named 'mysql'` or `'openpyxl'` | Run `pip install -r requirements.txt` |
| `No Zagimore databases found for the selected cohort` | Your account can't see student databases, or none match the naming patterns, or the wrong `--cohort` was chosen |
| A student is missing | Their database names don't match the patterns. Add them to `MANUAL_STUDENTS`. |
| Many GENERIC results | Students used procedure names not in `CHECKS`. Add the names. |
| UNKNOWN with "tables present in DS" | The table names didn't match the keywords. Check by hand or add a keyword. |
| Script asks for a password | `DB_PASSWORD` isn't set. Type it in, or add it to `.env`. |

## Limitations

### Funding

The main limitation came from the department: there was no funding for LLM API tokens. The planned next phase was to test large language models (such as Claude, ChatGPT, Gemini and Llama) against human grading of the same student work. Each model is paid for per token, and grading close to 300 student accounts across several models needs a real budget. Without that funding, this phase could not go ahead, so the current validator is fully rule-based and makes no LLM calls.

### Technical

- Naming patterns are set for the Spring 2026 sections. Other terms need `TAG` updated, and different naming styles may need `MANUAL_STUDENTS`.
- Only four checks are covered: the revenue fact table and the customer, product and store dimensions.
- The generic fallback matches tables by keyword, so unusual table names may be missed or matched wrongly. Results marked GENERIC should be spot-checked.
- Row counts show whether rows were lost or duplicated, not whether the values in each row are correct.
- UNKNOWN results need a manual look.

## Version History

| Version | Main changes |
|---|---|
| **v1** | First working version: ran row count procedures for a list of students and recorded results. |
| **v2** | Automatic discovery of student DS databases across both sections; several procedure names per check; three ways to decide PASS/FAIL; one combined CSV report; login moved out of the code into environment variables. |
| **v3** (current) | Finds all three layers (source, DS, DW) per student; plain-English failure diagnosis; reads wide and long procedure outputs; generic fallback using `INFORMATION_SCHEMA` for students without procedures; grading flags and partial credit; cohort selection (`--cohort`); formatted Excel report with Summary, Detailed Diagnostics and Grading Flags sheets; `MANUAL_STUDENTS` for non-standard names; `TAG` setting so it can be reused each semester. |

### Running v2 (reference only)

```bash
python zagimore_validator_v2.py
```

v2 needs `DB_USER` and `DB_PASSWORD` set, checks DS databases only, and saves one CSV (default `~/Desktop/ETL-project/Validation Report v2.csv`, or set `OUTPUT_CSV`).

## Future Work

- **Compare AI grading with human grading.** Run the same student work through several large language models (such as Claude, ChatGPT, Gemini and Llama) through their APIs, and compare their grades with each other and with human grading. This next phase is with Professor Shafique Chaudhry and can proceed once funding for API tokens is in place.
- **Per-student feedback files** that students can use to fix their ETL.
- **Settings file** for naming patterns, procedure names and keywords, so no code changes are needed each semester.
- **Value checks**, such as comparing revenue totals, not just row counts.
- **Web dashboard** to view results by section, student and check.

## Acknowledgements

Special thanks to **Professor Boris Jukic** for his guidance, support and project direction. This project grew from his recommendation to build a practical tool for testing student Zagimore ETL and data warehouse projects. His guidance shaped the purpose, goals, validation process and expected outcomes.

Thanks also to **Bhavana Bhandaru** for supervising capstone progress, and to **Professor Shafique Chaudhry** for his support on the next phase.
