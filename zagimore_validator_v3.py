import argparse
import csv
import datetime
import getpass
import os
import re
import sys


try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


DB_HOST = os.environ.get("DB_HOST", "mysql.clarksonmsda.org")
DB_PORT = int(os.environ.get("DB_PORT", 3306))
DB_USER = os.environ.get("DB_USER", "kanotugm")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))

TAG = "S26"

MANUAL_STUDENTS = [
    {"username": "kanotugm", "section": "A",
     "source_db": "kanotugm_ZAGIMORE",
     "ds_db": "kanotugm_ZagiClass_DS",
     "dw_db": "kanotugm_ZAGIMORE_DW"},
]

TAGGED_DS_RE   = re.compile(r'^(.+?)_' + TAG + r'_ZAGIMORE_DS$', re.IGNORECASE)
UNTAGGED_DS_RE = re.compile(r'^(.+?)_ZAGIMORE[_]?DS$',           re.IGNORECASE)

CHECKS = [
    {
        "key": "fact",
        "label": "Fact Table (Revenue)",
        "procedures": [
            "sp_validate_row_counts_enhanced",
            "sp_validate_row_counts",
            "validate_fact_row_count",
            "validate_row_counts",
            "validate_row_count",
            "p_validate_raw_counts",
        ],
        "keywords_any": ["FACT", "REVENUE"],
        "keywords_fallback": ["SALES"],
        "source_candidates": ["SOLDVIA", "SALESTRANSACTION", "SALES"],
    },
    {
        "key": "customer",
        "label": "Customer Dimension",
        "procedures": [
            "sp_validate_customer_dimension",
            "validate_customer_dimension_row_count",
            "validate_customer_dimension",
            "validate_customer_row_count",
        ],
        "keywords_any": ["CUSTOMER"],
        "keywords_fallback": ["CUST"],
        "source_candidates": ["CUSTOMER"],
    },
    {
        "key": "product",
        "label": "Product Dimension",
        "procedures": [
            "sp_validate_product_dimension",
            "validate_product_dimension_row_count",
            "validate_product_dimension",
            "validate_product_row_count",
        ],
        "keywords_any": ["PRODUCT"],
        "keywords_fallback": ["PROD"],
        "source_candidates": ["PRODUCT"],
    },
    {
        "key": "store",
        "label": "Store Dimension",
        "procedures": [
            "sp_validate_store_dimension",
            "validate_store_dimension_row_count",
            "validate_store_dimension",
            "validate_store_row_count",
        ],
        "keywords_any": ["STORE"],
        "keywords_fallback": ["STOR"],
        "source_candidates": ["STORE"],
    },
]

STATUS_COLUMNS     = ["validation_status"]
DIFFERENCE_COLUMNS = ["source_minus_ds", "ds_minus_dw", "difference", "diff"]
SOURCE_COUNT_COLS  = ["sourcerowcount", "src_rows", "src_total", "source_total"]
DS_COUNT_COLS      = ["dsrowcount", "ds_rows", "ds_total"]
DW_COUNT_COLS      = ["dwrowcount", "dw_rows", "dw_total"]


def make_connection_factory():
    import mysql.connector

    password = DB_PASSWORD or getpass.getpass(f"MySQL password for {DB_USER}: ")

    def connect(database=None):
        params = dict(host=DB_HOST, port=DB_PORT, user=DB_USER, password=password)
        if database:
            params["database"] = database
        return mysql.connector.connect(**params)

    return connect


def db_error_class():
    import mysql.connector
    return mysql.connector.Error


def discover_students(connect, cohort="all"):
    err_cls = db_error_class()
    try:
        conn = connect()
        cursor = conn.cursor()
        cursor.execute("SHOW DATABASES LIKE '%ZAGIMORE%'")
        all_dbs = [row[0] for row in cursor.fetchall()]
        cursor.close()
        conn.close()
    except err_cls as e:
        print(f"\nERROR: Could not connect to MySQL server: {e}")
        print("Make sure you are connected to the Clarkson VPN (FortiClient).")
        sys.exit(1)

    students = {}

    def record(username, section):
        key = (username.lower(), section)
        if key not in students:
            students[key] = {
                "username": username, "section": section,
                "source_db": None, "ds_db": None, "dw_db": None,
            }
        return students[key]

    for db in all_dbs:
        m = re.match(r'^(.+?)_' + TAG + r'_ZAGIMORE_DS$', db, re.IGNORECASE)
        if m:
            record(m.group(1), "A")["ds_db"] = db
            continue
        m = re.match(r'^(.+?)_' + TAG + r'_ZAGIMORE_DW$', db, re.IGNORECASE)
        if m:
            record(m.group(1), "A")["dw_db"] = db
            continue
        m = re.match(r'^(.+?)_' + TAG + r'_ZAGIMORE$', db, re.IGNORECASE)
        if m:
            record(m.group(1), "A")["source_db"] = db
            continue
        m = re.match(r'^(.+?)_ZAGIMORE[_]?DS$', db, re.IGNORECASE)
        if m:
            record(m.group(1), "B")["ds_db"] = db
            continue
        m = re.match(r'^(.+?)_ZAGIMORE[_]?DW$', db, re.IGNORECASE)
        if m:
            record(m.group(1), "B")["dw_db"] = db
            continue
        m = re.match(r'^(.+?)_ZAGIMORE$', db, re.IGNORECASE)
        if m:
            record(m.group(1), "B")["source_db"] = db

    for m in MANUAL_STUDENTS:
        for key in [k for k in students if k[0] == m["username"].lower()]:
            del students[key]
        students[(m["username"].lower(), m["section"])] = {
            "username": m["username"], "section": m["section"],
            "source_db": m.get("source_db"), "ds_db": m.get("ds_db"),
            "dw_db": m.get("dw_db"),
        }

    result = list(students.values())
    if cohort.upper() == TAG:
        result = [s for s in result if s["section"] == "A"]
    elif cohort.lower() == "legacy":
        result = [s for s in result if s["section"] == "B"]

    result = [s for s in result if s["ds_db"] or s["source_db"] or s["dw_db"]]
    result.sort(key=lambda s: (s["section"], s["username"].lower()))
    return result


def normalize(name):
    return re.sub(r'[^A-Z0-9]', '', name.upper())


def list_tables(connect, db_name):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = %s AND table_type = 'BASE TABLE'",
        (db_name,),
    )
    tables = [row[0] for row in cursor.fetchall()]
    cursor.close()
    conn.close()
    return tables


def match_warehouse_table(tables, keywords_any, keywords_fallback=None):
    def search(keywords):
        candidates = []
        for t in tables:
            n = normalize(t)
            if any(k in n for k in keywords):
                bonus = -100 if ("DIM" in n or "FACT" in n) else 0
                candidates.append((bonus, len(n), t))
        candidates.sort()
        return candidates[0][2] if candidates else None

    found = search(keywords_any)
    if found is None and keywords_fallback:
        found = search(keywords_fallback)
    return found


def match_source_table(tables, source_candidates):
    normed = {normalize(t): t for t in tables}
    for cand in source_candidates:
        if cand in normed:
            return normed[cand]
    for cand in source_candidates:
        matches = sorted((len(n), t) for n, t in normed.items() if cand in n)
        if matches:
            return matches[0][1]
    return None


def count_rows(connect, db_name, table_name):
    err_cls = db_error_class()
    try:
        conn = connect()
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*) FROM `{db_name}`.`{table_name}`")
        n = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        return int(n)
    except err_cls:
        return None


def diagnose(src, ds, dw):
    def fmt(v):
        return "?" if v is None else str(v)

    counts = f"src={fmt(src)}, DS={fmt(ds)}, DW={fmt(dw)}"

    if src is None and ds is None and dw is None:
        return "UNKNOWN", "no matching tables found in any layer"
    if ds is None:
        return "FAIL", f"DS table not found ({counts}) -- staging table missing or unrecognizable name"
    if src is None:
        return "UNKNOWN", f"source table not found ({counts}) -- cannot verify extract"

    if ds == 0:
        return "FAIL", f"DS staging table empty ({counts}) -- ETL refresh never ran"

    if dw is not None and dw == 0 and ds > 0:
        return "FAIL", f"DW not loaded ({counts}) -- DS staged but warehouse load never ran"

    problems = []
    if ds > src:
        extra = ds - src
        if dw is not None and dw == ds:
            problems.append(
                f"{extra} extra row{'s' if extra != 1 else ''} in DS carried into DW "
                f"-- likely duplicate load (refresh ran multiple times without truncate)"
            )
        else:
            problems.append(
                f"{extra} extra row{'s' if extra != 1 else ''} in DS "
                f"-- likely duplicate load (refresh ran multiple times without truncate)"
            )
    elif ds < src:
        missing = src - ds
        problems.append(
            f"{missing} row{'s' if missing != 1 else ''} missing in DS "
            f"-- incomplete extract or WHERE clause dropping rows"
        )

    if dw is None:
        problems.append("DW table not found -- warehouse layer missing or unrecognizable name")
    elif dw > ds:
        extra = dw - ds
        problems.append(
            f"{extra} extra row{'s' if extra != 1 else ''} in DW vs DS "
            f"-- DW load likely ran multiple times"
        )
    elif dw < ds and dw != 0:
        missing = ds - dw
        problems.append(
            f"{missing} row{'s' if missing != 1 else ''} missing in DW vs DS "
            f"-- incomplete warehouse load"
        )

    if not problems:
        return "PASS", f"all layers match ({counts})"
    return "FAIL", f"{counts} -- " + "; ".join(problems)


def try_procedure(connect, db_name, procedure_names):
    err_cls = db_error_class()
    last_error = None
    conn = connect(db_name)
    cursor = conn.cursor()
    try:
        for proc_name in procedure_names:
            try:
                cursor.execute(f"CALL `{db_name}`.`{proc_name}`()")
                columns = [d[0] for d in cursor.description] if cursor.description else []
                rows = cursor.fetchall() if cursor.description else []
                while cursor.nextset():
                    pass
                return columns, rows, proc_name, None
            except err_cls as e:
                last_error = str(e)
                try:
                    while cursor.nextset():
                        pass
                except Exception:
                    pass
                continue
    finally:
        cursor.close()
        conn.close()
    return [], [], None, last_error


def extract_counts(columns, rows):
    if not rows:
        return None, None, None
    cols_lower = [c.lower() for c in columns]
    first = rows[0]

    def grab(candidates):
        for c in candidates:
            if c in cols_lower:
                v = first[cols_lower.index(c)]
                try:
                    return int(v)
                except (TypeError, ValueError):
                    return None
        return None

    return grab(SOURCE_COUNT_COLS), grab(DS_COUNT_COLS), grab(DW_COUNT_COLS)


def extract_counts_long(columns, rows):
    if not rows or len(rows) < 2:
        return None, None, None

    def as_int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    ncols = len(columns)
    label_idx = next(
        (i for i in range(ncols)
         if all(isinstance(r[i], str) and not r[i].strip().isdigit() for r in rows)),
        None,
    )
    count_idx = next(
        (i for i in range(ncols)
         if i != label_idx and all(as_int(r[i]) is not None for r in rows)),
        None,
    )
    if label_idx is None or count_idx is None:
        return None, None, None

    src = ds = dw = None
    for r in rows:
        tokens = set(re.findall(r'[A-Z]+', r[label_idx].upper()))
        n = as_int(r[count_idx])
        if src is None and tokens & {"SOURCE", "SRC", "OPERATIONAL"}:
            src = n
        elif ds is None and tokens & {"DS", "STAGING", "STAGE"}:
            ds = n
        elif dw is None and tokens & {"DW", "WAREHOUSE"}:
            dw = n
    return src, ds, dw


def interpret_procedure_output(columns, rows):
    cols_lower = [c.lower() for c in columns]
    first = rows[0] if rows else []
    src, ds, dw = extract_counts(columns, rows)

    if ds is not None or src is not None:
        status, note = diagnose(src, ds, dw)
        return status, note, (src, ds, dw)

    src, ds, dw = extract_counts_long(columns, rows)
    if ds is not None:
        status, note = diagnose(src, ds, dw)
        return status, note, (src, ds, dw)

    for sc in STATUS_COLUMNS:
        if sc in cols_lower and first:
            status = str(first[cols_lower.index(sc)]).strip().upper()
            detail = " | ".join(f"{c}={v}" for c, v in zip(columns, first))
            return status, f"procedure reported {status} ({detail})", (None, None, None)

    diff_idxs = [cols_lower.index(c) for c in DIFFERENCE_COLUMNS if c in cols_lower]
    if diff_idxs and rows:
        try:
            all_zero = all(
                int(row[i]) == 0
                for row in rows for i in diff_idxs if row[i] is not None
            )
            if all_zero:
                return "PASS", "all difference columns zero", (None, None, None)
            return "FAIL", "nonzero difference reported by procedure", (None, None, None)
        except (ValueError, TypeError):
            pass

    shown = [" | ".join(f"{c}={v}" for c, v in zip(columns, r)) for r in rows[:4]]
    detail = " ;; ".join(shown)
    return "UNKNOWN", f"unrecognized procedure output format ({detail})", (None, None, None)


def generic_validation(connect, student, check, table_cache):
    layers = {}
    for layer in ("source_db", "ds_db", "dw_db"):
        db = student[layer]
        if db and db not in table_cache:
            err_cls = db_error_class()
            try:
                table_cache[db] = list_tables(connect, db)
            except err_cls:
                table_cache[db] = []
        layers[layer] = table_cache.get(db, []) if db else []

    src_table = match_source_table(layers["source_db"], check["source_candidates"]) \
        if student["source_db"] else None
    fallback = check.get("keywords_fallback")
    ds_table = match_warehouse_table(layers["ds_db"], check["keywords_any"], fallback) \
        if student["ds_db"] else None
    dw_table = match_warehouse_table(layers["dw_db"], check["keywords_any"], fallback) \
        if student["dw_db"] else None

    src = count_rows(connect, student["source_db"], src_table) if src_table else None
    ds  = count_rows(connect, student["ds_db"], ds_table) if ds_table else None
    dw  = count_rows(connect, student["dw_db"], dw_table) if dw_table else None

    status, note = diagnose(src, ds, dw)
    if ds_table is None and student["ds_db"]:
        if layers["ds_db"]:
            present = ", ".join(sorted(layers["ds_db"])[:12])
            note += f" (tables present in DS: {present}) -- review manually"
            status = "UNKNOWN"
        else:
            note += " (DS database contains no tables at all)"
    if status in ("PASS", "FAIL"):
        status = "GENERIC " + status

    tables_used = (
        f"src:{src_table or '?'} | ds:{ds_table or '?'} | dw:{dw_table or '?'}"
    )
    return status, note, (src, ds, dw), tables_used


def validate_student(connect, student):
    err_cls = db_error_class()
    results = []
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    username, section = student["username"], student["section"]

    print(f"\n{'='*70}")
    print(f"  Student  : {username}  |  Section {section}")
    print(f"  Source   : {student['source_db'] or '(none found)'}")
    print(f"  DS       : {student['ds_db'] or '(none found)'}")
    print(f"  DW       : {student['dw_db'] or '(none found)'}")
    print(f"{'='*70}")

    base = {
        "student": username, "section": section,
        "source_db": student["source_db"] or "", "ds_db": student["ds_db"] or "",
        "dw_db": student["dw_db"] or "", "timestamp": timestamp,
    }

    if not student["ds_db"]:
        for check in CHECKS:
            results.append({
                **base, "check": check["label"], "method": "N/A",
                "procedure_or_tables": "N/A", "status": "NO DS DATABASE",
                "src_count": "", "ds_count": "", "dw_count": "",
                "diagnosis": "no DS staging database found for this student",
            })
        print("  NO DS DATABASE - skipping checks")
        return results

    connectable = True
    try:
        c = connect(student["ds_db"])
        c.close()
    except err_cls as e:
        connectable = False
        for check in CHECKS:
            results.append({
                **base, "check": check["label"], "method": "N/A",
                "procedure_or_tables": "N/A", "status": "CONNECTION ERROR",
                "src_count": "", "ds_count": "", "dw_count": "",
                "diagnosis": f"could not connect to DS database: {e}",
            })
        print(f"  CONNECTION ERROR -- {e}")
    if not connectable:
        return results

    table_cache = {}
    for check in CHECKS:
        columns, rows, used_proc, error = try_procedure(
            connect, student["ds_db"], check["procedures"]
        )

        if used_proc:
            status, note, counts = interpret_procedure_output(columns, rows)
            method = "procedure"
            proc_or_tables = used_proc
        else:
            status, note, counts, tables_used = generic_validation(
                connect, student, check, table_cache
            )
            method = "generic fallback"
            proc_or_tables = tables_used
            note = "no validation procedure found; generic check: " + note

        src, ds, dw = counts
        results.append({
            **base, "check": check["label"], "method": method,
            "procedure_or_tables": proc_or_tables, "status": status,
            "src_count": "" if src is None else src,
            "ds_count": "" if ds is None else ds,
            "dw_count": "" if dw is None else dw,
            "diagnosis": note,
        })
        print(f"\n  [{check['label']}]")
        print(f"  {status}  ({method}: {proc_or_tables})")
        print(f"  {note}")

    return results


def grading_category(student_results):
    statuses = [r["status"] for r in student_results]
    methods = set(r["method"] for r in student_results)

    if all(s == "NO DS DATABASE" for s in statuses):
        return "NO DATABASE"
    if any(s == "CONNECTION ERROR" for s in statuses):
        return "NEEDS REVIEW"
    if any(s == "UNKNOWN" for s in statuses):
        return "NEEDS REVIEW"

    all_pass = all(s in ("PASS", "GENERIC PASS") for s in statuses)
    used_generic = "generic fallback" in methods
    used_proc = "procedure" in methods

    if all_pass and not used_generic:
        return "FULL PASS"
    if all_pass and used_generic and not used_proc:
        return "PARTIAL CREDIT (no procedures, pipeline clean)"
    if all_pass:
        return "MIXED (some procedures missing, pipeline clean)"
    if used_generic and not used_proc:
        return "NO PROCS + PIPELINE ISSUES"
    if used_generic:
        return "MIXED (missing procedures and pipeline issues)"
    return "PIPELINE ISSUES"


def save_csv(all_results, path):
    fieldnames = [
        "student", "section", "check", "method", "procedure_or_tables",
        "status", "src_count", "ds_count", "dw_count", "diagnosis",
        "source_db", "ds_db", "dw_db", "timestamp",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_results)
    print(f"CSV report saved to: {path}")


def save_excel(all_results, path, cohort_label):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    FONT = "Arial"
    fills = {
        "PASS":            PatternFill("solid", start_color="C6EFCE"),
        "GENERIC PASS":    PatternFill("solid", start_color="BDD7EE"),
        "FAIL":            PatternFill("solid", start_color="FFC7CE"),
        "GENERIC FAIL":    PatternFill("solid", start_color="FFD9B3"),
        "UNKNOWN":         PatternFill("solid", start_color="D9D9D9"),
        "NO DS DATABASE":  PatternFill("solid", start_color="BFBFBF"),
        "CONNECTION ERROR": PatternFill("solid", start_color="BFBFBF"),
    }
    header_fill = PatternFill("solid", start_color="1F4E79")
    header_font = Font(name=FONT, bold=True, color="FFFFFF", size=10)
    title_font = Font(name=FONT, bold=True, size=13)
    sub_font = Font(name=FONT, italic=True, size=9, color="595959")
    body_font = Font(name=FONT, size=10)
    thin = Border(*(Side(style="thin", color="BFBFBF"),) * 4)

    def style_header(ws, row, ncols):
        for c in range(1, ncols + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin

    generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    subtitle = (
        f"Generated {generated} by Zagimore ETL Validator v3 | "
        f"Cohort: {cohort_label} | Author: Godfrey M. Kanotunga | Clarkson University"
    )

    students = []
    by_student = {}
    for r in all_results:
        key = (r["section"], r["student"])
        if key not in by_student:
            by_student[key] = []
            students.append(key)
        by_student[key].append(r)

    wb = Workbook()

    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "Zagimore ETL Validation Report -- Rule-Based Diagnostics"
    ws["A1"].font = title_font
    ws["A2"] = subtitle
    ws["A2"].font = sub_font

    headers = ["Section", "Student", "Fact Table", "Customer Dim",
               "Product Dim", "Store Dim", "Grading Flag", "Key Issues"]
    ws.append([])
    ws.append(headers)
    style_header(ws, 4, len(headers))

    check_order = [c["label"] for c in CHECKS]
    for section, student in students:
        rows = by_student[(section, student)]
        status_by_check = {r["check"]: r["status"] for r in rows}
        issues = "; ".join(
            r["diagnosis"] for r in rows
            if r["status"] not in ("PASS", "GENERIC PASS")
        )
        flag = grading_category(rows)
        row_vals = [section, student] + \
            [status_by_check.get(c, "") for c in check_order] + [flag, issues]
        ws.append(row_vals)
        rix = ws.max_row
        for cix in range(1, len(headers) + 1):
            cell = ws.cell(row=rix, column=cix)
            cell.font = body_font
            cell.border = thin
        for cix, c in enumerate(check_order, start=3):
            cell = ws.cell(row=rix, column=cix)
            if status_by_check.get(c) in fills:
                cell.fill = fills[status_by_check[c]]
            cell.alignment = Alignment(horizontal="center")
        ws.cell(row=rix, column=len(headers)).alignment = Alignment(wrap_text=True, vertical="top")

    widths = [9, 14, 15, 15, 15, 15, 38, 80]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A5"

    ws2 = wb.create_sheet("Detailed Diagnostics")
    ws2["A1"] = "Detailed Failure Diagnostics"
    ws2["A1"].font = title_font
    ws2["A2"] = subtitle
    ws2["A2"].font = sub_font
    headers2 = ["Section", "Student", "Check", "Method", "Procedure / Tables Used",
                "Status", "Source Rows", "DS Rows", "DW Rows", "Diagnosis"]
    ws2.append([])
    ws2.append(headers2)
    style_header(ws2, 4, len(headers2))

    for r in all_results:
        ws2.append([
            r["section"], r["student"], r["check"], r["method"],
            r["procedure_or_tables"], r["status"],
            r["src_count"], r["ds_count"], r["dw_count"], r["diagnosis"],
        ])
        rix = ws2.max_row
        for cix in range(1, len(headers2) + 1):
            cell = ws2.cell(row=rix, column=cix)
            cell.font = body_font
            cell.border = thin
        scell = ws2.cell(row=rix, column=6)
        if r["status"] in fills:
            scell.fill = fills[r["status"]]
        scell.alignment = Alignment(horizontal="center")
        ws2.cell(row=rix, column=len(headers2)).alignment = Alignment(wrap_text=True, vertical="top")

    widths2 = [9, 14, 22, 16, 42, 16, 12, 10, 10, 85]
    for i, w in enumerate(widths2, start=1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    ws2.freeze_panes = "A5"

    ws3 = wb.create_sheet("Grading Flags")
    ws3["A1"] = "Grading Flags by Category"
    ws3["A1"].font = title_font
    ws3["A2"] = subtitle
    ws3["A2"].font = sub_font
    headers3 = ["Grading Flag", "Count", "Students"]
    ws3.append([])
    ws3.append(headers3)
    style_header(ws3, 4, len(headers3))

    categories = {}
    for section, student in students:
        flag = grading_category(by_student[(section, student)])
        categories.setdefault(flag, []).append(f"{student} ({section})")

    order = sorted(categories.keys())
    for flag in order:
        names = categories[flag]
        ws3.append([flag, len(names), ", ".join(sorted(names))])
        rix = ws3.max_row
        for cix in range(1, 4):
            cell = ws3.cell(row=rix, column=cix)
            cell.font = body_font
            cell.border = thin
        ws3.cell(row=rix, column=3).alignment = Alignment(wrap_text=True, vertical="top")

    ws3.column_dimensions["A"].width = 45
    ws3.column_dimensions["B"].width = 8
    ws3.column_dimensions["C"].width = 110

    legend_start = ws3.max_row + 3
    ws3.cell(row=legend_start, column=1, value="Status Legend").font = Font(name=FONT, bold=True, size=10)
    legend = [
        ("PASS", "Student procedure ran and all layers match"),
        ("GENERIC PASS", "No student procedure; validator's own check passed (partial credit candidate)"),
        ("FAIL", "Student procedure ran; data problems found"),
        ("GENERIC FAIL", "No student procedure and data problems found"),
        ("UNKNOWN", "Output could not be interpreted; review manually"),
        ("NO DS DATABASE", "No staging database found for this student"),
    ]
    for i, (label, desc) in enumerate(legend, start=legend_start + 1):
        c1 = ws3.cell(row=i, column=1, value=label)
        c1.font = body_font
        if label in fills:
            c1.fill = fills[label]
        c1.border = thin
        c2 = ws3.cell(row=i, column=2, value=desc)
        c2.font = body_font
        ws3.merge_cells(start_row=i, start_column=2, end_row=i, end_column=3)

    wb.save(path)
    print(f"Excel report saved to: {path}")


def run(connect, cohort="all", output_dir=None):
    output_dir = output_dir or OUTPUT_DIR
    cohort_label = {"all": "All cohorts", TAG.lower(): f"Spring 2026 ({TAG})",
                    "legacy": "Legacy (untagged)"}.get(cohort.lower(), cohort)

    print("=" * 70)
    print("  Zagimore ETL Procedure Validator v3")
    print("  Capstone-Project-2026 | Clarkson University")
    print(f"  Cohort: {cohort_label}")
    print("=" * 70)

    print("\nDiscovering student databases...")
    students = discover_students(connect, cohort)
    if not students:
        print("ERROR: No Zagimore databases found for the selected cohort.")
        sys.exit(1)

    sec_a = [s for s in students if s["section"] == "A"]
    sec_b = [s for s in students if s["section"] == "B"]
    print(f"\nFound {len(students)} student(s):")
    if sec_a:
        print(f"  Section A / tagged ({len(sec_a)}): {', '.join(s['username'] for s in sec_a)}")
    if sec_b:
        print(f"  Section B / untagged ({len(sec_b)}): {', '.join(s['username'] for s in sec_b)}")

    all_results = []
    for s in students:
        all_results.extend(validate_student(connect, s))

    print(f"\n{'='*70}")
    print("  FINAL SUMMARY")
    print(f"{'='*70}")
    print(f"  {'Sec':<5}{'Student':<15}{'Check':<26}{'Status'}")
    print(f"  {'-'*66}")
    for r in all_results:
        print(f"  {r['section']:<5}{r['student']:<15}{r['check']:<26}{r['status']}")
    print(f"{'='*70}\n")

    os.makedirs(output_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H%M")
    csv_path = os.path.join(output_dir, f"Validation Report v3 {stamp}.csv")
    xlsx_path = os.path.join(output_dir, f"Zagimore Validation v3 {stamp}.xlsx")
    save_csv(all_results, csv_path)
    save_excel(all_results, xlsx_path, cohort_label)
    return all_results, csv_path, xlsx_path


def main():
    parser = argparse.ArgumentParser(description="Zagimore ETL Procedure Validator v3")
    parser.add_argument("--cohort", default="all", choices=["all", TAG, TAG.lower(), "legacy"],
                        help="which databases to validate (default: all)")
    parser.add_argument("--output-dir", default=OUTPUT_DIR,
                        help="directory for the CSV and Excel reports")
    args = parser.parse_args()

    connect = make_connection_factory()
    run(connect, cohort=args.cohort, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
