import os
from datetime import datetime, timedelta
import qrcode
import barcode
from barcode.writer import ImageWriter
from config import BARCODE_FOLDER, ensure_directories
from database import get_db_connection
from modules.file_handler import log_activity


def generate_next_product_code():
    conn = get_db_connection()
    row = conn.execute("SELECT MAX(id) AS max_id FROM products").fetchone()
    conn.close()
    next_num = (row["max_id"] or 0) + 1001
    return f"PRD-{next_num}"


def get_all_products(search="", category_id="", stock_status=""):
    conn = get_db_connection()
    query = """
        SELECT p.*, c.name AS category_name, COALESCE(s.name, 'N/A') AS supplier_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE 1=1
    """
    params = []

    if search:
        query += " AND (LOWER(p.name) LIKE LOWER(?) OR LOWER(p.product_code) LIKE LOWER(?) OR LOWER(p.description) LIKE LOWER(?))"
        like = f"%{search.strip()}%"
        params.extend([like, like, like])

    if category_id:
        query += " AND p.category_id = ?"
        params.append(category_id)

    if stock_status == "out":
        query += " AND p.quantity = 0"
    elif stock_status == "low":
        query += " AND p.quantity > 0 AND p.quantity <= p.min_stock_level"
    elif stock_status == "in":
        query += " AND p.quantity > p.min_stock_level"

    query += " ORDER BY p.id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_product_by_id(product_id):
    conn = get_db_connection()
    row = conn.execute(
        """
        SELECT p.*, c.name AS category_name, COALESCE(s.name, 'N/A') AS supplier_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE p.id = ?
        """,
        (product_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def create_product(data, user_id=None, username="System"):
    code = (data.get("product_code") or "").strip() or generate_next_product_code()
    name = (data.get("name") or "").strip()
    if not name:
        return False, "Product name is required."

    try:
        category_id = int(data.get("category_id"))
        purchase_price = float(data.get("purchase_price", 0))
        selling_price = float(data.get("selling_price", 0))
        quantity = int(data.get("quantity", 0))
        min_stock_level = int(data.get("min_stock_level", 10))
        supplier_id = int(data["supplier_id"]) if data.get("supplier_id") else None
        if purchase_price < 0 or selling_price < 0 or quantity < 0 or min_stock_level < 0:
            return False, "Prices and stock quantities cannot be negative."
    except (ValueError, TypeError):
        return False, "Invalid numeric input for prices or stock quantities."

    conn = get_db_connection()
    try:
        conn.execute(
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
                category_id,
                (data.get("description") or "").strip(),
                purchase_price,
                selling_price,
                quantity,
                min_stock_level,
                supplier_id,
                (data.get("manufacturing_date") or "").strip(),
                (data.get("expiry_date") or "").strip(),
            ),
        )
        prod_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        if quantity > 0:
            conn.execute(
                """
                INSERT INTO stock_movements (
                    product_id, movement_type, quantity_change, previous_quantity,
                    new_quantity, reference_type, reference_id, reason, user_id
                ) VALUES (?, 'IN', ?, 0, ?, 'INITIAL', ?, 'Initial product stock', ?)
                """,
                (prod_id, quantity, quantity, code, user_id),
            )
        conn.commit()
        log_activity("INFO", f"Added product '{name}' ({code}) with qty {quantity}.", username)
        return True, f"Product '{name}' ({code}) added successfully."
    except Exception as e:
        conn.rollback()
        log_activity("ERROR", f"Failed to add product '{name}': {e}", username)
        return False, f"Error adding product: {e}"
    finally:
        conn.close()


def update_product(product_id, data, username="System"):
    name = (data.get("name") or "").strip()
    code = (data.get("product_code") or "").strip()
    if not name or not code:
        return False, "Product code and name are required."
    try:
        category_id = int(data.get("category_id"))
        purchase_price = float(data.get("purchase_price", 0))
        selling_price = float(data.get("selling_price", 0))
        min_stock_level = int(data.get("min_stock_level", 10))
        supplier_id = int(data["supplier_id"]) if data.get("supplier_id") else None
        if purchase_price < 0 or selling_price < 0 or min_stock_level < 0:
            return False, "Prices and minimum stock level cannot be negative."
    except (ValueError, TypeError):
        return False, "Invalid numeric input."

    conn = get_db_connection()
    try:
        conn.execute(
            """
            UPDATE products
            SET product_code = ?, name = ?, category_id = ?, description = ?,
                purchase_price = ?, selling_price = ?, min_stock_level = ?,
                supplier_id = ?, manufacturing_date = ?, expiry_date = ?
            WHERE id = ?
            """,
            (
                code,
                name,
                category_id,
                (data.get("description") or "").strip(),
                purchase_price,
                selling_price,
                min_stock_level,
                supplier_id,
                (data.get("manufacturing_date") or "").strip(),
                (data.get("expiry_date") or "").strip(),
                product_id,
            ),
        )
        conn.commit()
        log_activity("INFO", f"Updated product '{name}' ({code}).", username)
        return True, f"Product '{name}' updated successfully."
    except Exception as e:
        conn.rollback()
        log_activity("ERROR", f"Failed to update product ID {product_id}: {e}", username)
        return False, f"Error updating product: {e}"
    finally:
        conn.close()


def delete_product(product_id, username="System"):
    conn = get_db_connection()
    try:
        prod = conn.execute("SELECT name, product_code FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod:
            return False, "Product not found."
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        conn.commit()
        log_activity("WARNING", f"Deleted product '{prod['name']}' ({prod['product_code']}).", username)
        return True, f"Product '{prod['name']}' deleted."
    except Exception as e:
        conn.rollback()
        return False, "Cannot delete product because it is referenced in existing sales or purchases."
    finally:
        conn.close()


def get_expiring_products(days=30):
    cutoff = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.expiry_date != '' AND p.expiry_date <= ?
        ORDER BY p.expiry_date ASC
        """,
        (cutoff,),
    ).fetchall()
    conn.close()
    today = datetime.now().strftime("%Y-%m-%d")
    results = []
    for r in rows:
        d = dict(r)
        d["is_expired"] = d["expiry_date"] < today
        results.append(d)
    return results


def generate_qr_and_barcode(product_code):
    """Generate QR code and Code128 barcode PNGs for a product_code and return static relative URLs."""
    ensure_directories()
    safe_code = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in product_code)

    qr_filename = f"qr_{safe_code}.png"
    qr_path = os.path.join(BARCODE_FOLDER, qr_filename)
    if not os.path.exists(qr_path):
        qr_img = qrcode.make(product_code)
        qr_img.save(qr_path)

    bar_base = os.path.join(BARCODE_FOLDER, f"bar_{safe_code}")
    bar_filename = f"bar_{safe_code}.png"
    bar_path = f"{bar_base}.png"
    if not os.path.exists(bar_path):
        code128 = barcode.get("code128", product_code, writer=ImageWriter())
        code128.save(bar_base, options={"write_text": True, "module_height": 10.0, "font_size": 8})

    return {
        "qr_url": f"images/barcodes/{qr_filename}",
        "barcode_url": f"images/barcodes/{bar_filename}",
    }
