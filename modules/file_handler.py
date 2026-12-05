import csv
import io
import json
import os
import shutil
import sqlite3
from datetime import datetime
from config import (
    LOG_FILE,
    EXPORT_FOLDER,
    INVOICE_FOLDER,
    BACKUP_FOLDER,
    DATABASE_PATH,
    ALLOWED_CSV_EXTENSIONS,
    ALLOWED_JSON_EXTENSIONS,
    ALLOWED_DB_EXTENSIONS,
    load_settings,
    save_settings,
    ensure_directories,
)
from database import get_db_connection


def allowed_file(filename, allowed_extensions):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


def log_activity(level, message, username="System"):
    """Append a structured activity or error log entry to logs/activity.log."""
    ensure_directories()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clean_msg = str(message).replace("\n", " ").strip()
    line = f"[{timestamp}] [{level.upper()}] [User: {username}] {clean_msg}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass


def read_logs(limit=200):
    """Read the most recent log lines from logs/activity.log."""
    ensure_directories()
    if not os.path.exists(LOG_FILE):
        return []
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        return [line.rstrip("\n") for line in lines[-limit:]][::-1]
    except Exception as e:
        return [f"Error reading log file: {e}"]


def clear_logs(username="Admin"):
    ensure_directories()
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        f.write("")
    log_activity("INFO", "Activity logs cleared.", username)


def export_csv_file(filename_prefix, headers, rows):
    """Write rows to a timestamped CSV file in exports/ and return (filepath, filename)."""
    ensure_directories()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{filename_prefix}_{ts}.csv"
    filepath = os.path.join(EXPORT_FOLDER, filename)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    return filepath, filename


def export_products_csv(username="System"):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT p.product_code, p.name, c.name AS category, p.description,
               p.purchase_price, p.selling_price, p.quantity, p.min_stock_level,
               COALESCE(s.name, '') AS supplier, p.manufacturing_date, p.expiry_date, p.date_added
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        ORDER BY p.id ASC
        """
    ).fetchall()
    conn.close()
    headers = [
        "product_code", "name", "category", "description",
        "purchase_price", "selling_price", "quantity", "min_stock_level",
        "supplier", "manufacturing_date", "expiry_date", "date_added",
    ]
    data = [list(r) for r in rows]
    filepath, filename = export_csv_file("products_export", headers, data)
    log_activity("INFO", f"Exported {len(data)} products to {filename}", username)
    return filepath, filename


def export_sales_csv(username="System"):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT s.invoice_number, s.sale_date, s.customer_name, s.customer_phone,
               s.subtotal, s.discount_percent, s.discount_amount,
               s.tax_percent, s.tax_amount, s.grand_total, s.payment_method,
               COALESCE(u.username, 'system') AS sold_by
        FROM sales s
        LEFT JOIN users u ON s.user_id = u.id
        ORDER BY s.sale_date DESC
        """
    ).fetchall()
    conn.close()
    headers = [
        "invoice_number", "sale_date", "customer_name", "customer_phone",
        "subtotal", "discount_percent", "discount_amount",
        "tax_percent", "tax_amount", "grand_total", "payment_method", "sold_by",
    ]
    data = [list(r) for r in rows]
    filepath, filename = export_csv_file("sales_report", headers, data)
    log_activity("INFO", f"Exported {len(data)} sales records to {filename}", username)
    return filepath, filename


def export_purchases_csv(username="System"):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT p.invoice_number, p.purchase_date, s.name AS supplier_name,
               p.total_amount, p.notes, COALESCE(u.username, 'system') AS recorded_by
        FROM purchases p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        LEFT JOIN users u ON p.user_id = u.id
        ORDER BY p.purchase_date DESC
        """
    ).fetchall()
    conn.close()
    headers = ["invoice_number", "purchase_date", "supplier_name", "total_amount", "notes", "recorded_by"]
    data = [list(r) for r in rows]
    filepath, filename = export_csv_file("purchases_report", headers, data)
    log_activity("INFO", f"Exported {len(data)} purchase records to {filename}", username)
    return filepath, filename


def export_stock_csv(username="System"):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT p.product_code, p.name, c.name AS category, p.quantity, p.min_stock_level,
               p.purchase_price, (p.quantity * p.purchase_price) AS stock_cost_value,
               p.selling_price, (p.quantity * p.selling_price) AS stock_retail_value,
               CASE
                   WHEN p.quantity = 0 THEN 'Out of Stock'
                   WHEN p.quantity <= p.min_stock_level THEN 'Low Stock'
                   ELSE 'In Stock'
               END AS stock_status
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        ORDER BY p.quantity ASC
        """
    ).fetchall()
    conn.close()
    headers = [
        "product_code", "name", "category", "quantity", "min_stock_level",
        "purchase_price", "stock_cost_value", "selling_price", "stock_retail_value", "stock_status",
    ]
    data = [list(r) for r in rows]
    filepath, filename = export_csv_file("inventory_stock", headers, data)
    log_activity("INFO", f"Exported {len(data)} stock records to {filename}", username)
    return filepath, filename


def import_products_csv(file_stream, username="System", skip_duplicates=True):
    """Parse and validate a CSV file of products and insert valid records into SQLite."""
    raw_bytes = file_stream.read()
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    required_cols = {"product_code", "name", "category", "purchase_price", "selling_price", "quantity"}
    if not reader.fieldnames or not required_cols.issubset({c.strip() for c in reader.fieldnames}):
        missing = required_cols - set(reader.fieldnames or [])
        return {
            "inserted": 0,
            "skipped": 0,
            "errors": [f"Missing required CSV columns: {', '.join(sorted(missing))}"],
        }

    conn = get_db_connection()
    cursor = conn.cursor()
    inserted = 0
    skipped = 0
    errors = []

    try:
        for idx, row in enumerate(reader, start=2):
            code = (row.get("product_code") or "").strip()
            name = (row.get("name") or "").strip()
            cat_name = (row.get("category") or "").strip()

            if not code or not name or not cat_name:
                errors.append(f"Row {idx}: product_code, name, and category are required.")
                continue

            try:
                purchase_price = float(row.get("purchase_price", 0))
                selling_price = float(row.get("selling_price", 0))
                quantity = int(float(row.get("quantity", 0)))
                min_stock = int(float(row.get("min_stock_level") or 10))
                if purchase_price < 0 or selling_price < 0 or quantity < 0 or min_stock < 0:
                    raise ValueError("Negative values are not allowed.")
            except ValueError as ve:
                errors.append(f"Row {idx} ({code}): Invalid numeric value ({ve}).")
                continue

            existing = cursor.execute("SELECT id FROM products WHERE product_code = ?", (code,)).fetchone()
            if existing:
                if skip_duplicates:
                    skipped += 1
                    continue
                else:
                    errors.append(f"Row {idx}: Duplicate product_code '{code}'.")
                    continue

            # Resolve or create category
            cat_row = cursor.execute("SELECT id FROM categories WHERE LOWER(name) = LOWER(?)", (cat_name,)).fetchone()
            if cat_row:
                cat_id = cat_row["id"]
            else:
                cursor.execute("INSERT INTO categories (name, description) VALUES (?, ?)", (cat_name, "Imported via CSV"))
                cat_id = cursor.lastrowid

            # Resolve supplier if provided
            sup_name = (row.get("supplier") or "").strip()
            sup_id = None
            if sup_name:
                sup_row = cursor.execute("SELECT id FROM suppliers WHERE LOWER(name) = LOWER(?)", (sup_name,)).fetchone()
                if sup_row:
                    sup_id = sup_row["id"]

            cursor.execute(
                """
                INSERT INTO products (
                    product_code, name, category_id, description, purchase_price,
                    selling_price, quantity, min_stock_level, supplier_id,
                    manufacturing_date, expiry_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    code,
                    name,
                    cat_id,
                    (row.get("description") or "").strip(),
                    purchase_price,
                    selling_price,
                    quantity,
                    min_stock,
                    sup_id,
                    (row.get("manufacturing_date") or "").strip(),
                    (row.get("expiry_date") or "").strip(),
                ),
            )
            prod_id = cursor.lastrowid
            if quantity > 0:
                cursor.execute(
                    """
                    INSERT INTO stock_movements (
                        product_id, movement_type, quantity_change, previous_quantity,
                        new_quantity, reference_type, reference_id, reason
                    ) VALUES (?, 'IN', ?, 0, ?, 'CSV_IMPORT', ?, 'Initial stock from CSV import')
                    """,
                    (prod_id, quantity, quantity, code),
                )
            inserted += 1

        conn.commit()
    except Exception as e:
        conn.rollback()
        errors.append(f"Database error during import: {e}")
        log_activity("ERROR", f"CSV import failed: {e}", username)
    finally:
        conn.close()

    log_activity("INFO", f"CSV import completed: {inserted} inserted, {skipped} skipped, {len(errors)} errors.", username)
    return {"inserted": inserted, "skipped": skipped, "errors": errors}


def export_json_bundle(include_inventory=True, username="System"):
    """Export application settings and optionally inventory snapshot to JSON in exports/."""
    ensure_directories()
    payload = {
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "settings": load_settings(),
    }
    if include_inventory:
        conn = get_db_connection()
        products = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id").fetchall()]
        categories = [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY id").fetchall()]
        suppliers = [dict(r) for r in conn.execute("SELECT * FROM suppliers ORDER BY id").fetchall()]
        conn.close()
        payload["categories"] = categories
        payload["suppliers"] = suppliers
        payload["products"] = products

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"inventory_settings_bundle_{ts}.json"
    filepath = os.path.join(EXPORT_FOLDER, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=4)

    log_activity("INFO", f"Exported JSON bundle to {filename}", username)
    return filepath, filename


def import_json_bundle(file_stream, username="System"):
    """Import settings (and optionally categories/products) from a validated JSON file."""
    try:
        data = json.load(file_stream)
    except Exception as e:
        return False, f"Invalid JSON format: {e}"

    if not isinstance(data, dict):
        return False, "JSON root must be an object."

    updated_parts = []
    if "settings" in data and isinstance(data["settings"], dict):
        save_settings(data["settings"])
        updated_parts.append("application settings")

    if "categories" in data and isinstance(data["categories"], list):
        conn = get_db_connection()
        added_cats = 0
        for c in data["categories"]:
            if isinstance(c, dict) and c.get("name"):
                exists = conn.execute("SELECT id FROM categories WHERE LOWER(name) = LOWER(?)", (c["name"],)).fetchone()
                if not exists:
                    conn.execute(
                        "INSERT INTO categories (name, description) VALUES (?, ?)",
                        (c["name"], c.get("description", "")),
                    )
                    added_cats += 1
        conn.commit()
        conn.close()
        if added_cats:
            updated_parts.append(f"{added_cats} new categories")

    if not updated_parts:
        return False, "No recognized settings or category entries found in JSON."

    msg = f"Imported {', '.join(updated_parts)} from JSON."
    log_activity("INFO", msg, username)
    return True, msg


def backup_database(username="System"):
    ensure_directories()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"inventory_backup_{ts}.db"
    dest = os.path.join(BACKUP_FOLDER, filename)
    shutil.copy2(DATABASE_PATH, dest)
    log_activity("INFO", f"Database backed up to {filename}", username)
    return dest, filename


def restore_database(file_stream, username="System"):
    ensure_directories()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    temp_path = os.path.join(BACKUP_FOLDER, f"temp_restore_{ts}.db")
    file_stream.save(temp_path)
    try:
        # Validate SQLite integrity and required tables
        test_conn = sqlite3.connect(temp_path)
        tables = {r[0] for r in test_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        test_conn.close()
        if not {"users", "products", "sales", "purchases"}.issubset(tables):
            os.remove(temp_path)
            return False, "Uploaded SQLite file is missing required inventory tables."
        # Keep safety backup before overwriting
        safety_backup = os.path.join(BACKUP_FOLDER, f"pre_restore_safety_{ts}.db")
        if os.path.exists(DATABASE_PATH):
            shutil.copy2(DATABASE_PATH, safety_backup)
        shutil.move(temp_path, DATABASE_PATH)
        log_activity("WARNING", "Database restored from uploaded backup file.", username)
        return True, "Database restored successfully."
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        log_activity("ERROR", f"Database restore failed: {e}", username)
        return False, f"Invalid SQLite database file: {e}"


def list_managed_files():
    """Return file metadata for exports/, invoices/, and backups/."""
    ensure_directories()
    result = {"exports": [], "invoices": [], "backups": []}
    for key, folder in [("exports", EXPORT_FOLDER), ("invoices", INVOICE_FOLDER), ("backups", BACKUP_FOLDER)]:
        if os.path.exists(folder):
            for fname in sorted(os.listdir(folder), reverse=True):
                fpath = os.path.join(folder, fname)
                if os.path.isfile(fpath):
                    stat = os.stat(fpath)
                    result[key].append(
                        {
                            "name": fname,
                            "size_kb": round(stat.st_size / 1024, 2),
                            "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                        }
                    )
    return result
