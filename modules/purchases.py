import os
from datetime import datetime
from config import INVOICE_FOLDER, ensure_directories
from database import get_db_connection
from modules.file_handler import log_activity


def generate_purchase_invoice_number(conn):
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"PUR-{today}-"
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM purchases WHERE invoice_number LIKE ?",
        (f"{prefix}%",),
    ).fetchone()
    seq = (row["cnt"] or 0) + 1
    return f"{prefix}{seq:04d}"


def create_purchase(supplier_id, items, notes="", user_id=None, username="System"):
    """
    Create a purchase transaction atomically:
    items = list of dicts: [{"product_id": int, "quantity": int, "unit_price": float}, ...]
    """
    if not supplier_id:
        return False, "Please select a supplier.", None
    if not items:
        return False, "Please add at least one product to the purchase order.", None

    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        inv_no = generate_purchase_invoice_number(conn)
        total_amount = 0.0
        validated_items = []

        for item in items:
            prod_id = int(item["product_id"])
            qty = int(item["quantity"])
            unit_price = float(item["unit_price"])
            if qty <= 0 or unit_price < 0:
                raise ValueError("Quantity must be > 0 and unit price >= 0.")
            prod = conn.execute("SELECT id, name, quantity FROM products WHERE id = ?", (prod_id,)).fetchone()
            if not prod:
                raise ValueError(f"Product ID {prod_id} not found.")
            subtotal = round(qty * unit_price, 2)
            total_amount += subtotal
            validated_items.append((prod, qty, unit_price, subtotal))

        total_amount = round(total_amount, 2)
        cursor = conn.execute(
            """
            INSERT INTO purchases (invoice_number, supplier_id, user_id, total_amount, notes)
            VALUES (?, ?, ?, ?, ?)
            """,
            (inv_no, int(supplier_id), user_id, total_amount, (notes or "").strip()),
        )
        purchase_id = cursor.lastrowid

        for prod, qty, unit_price, subtotal in validated_items:
            conn.execute(
                """
                INSERT INTO purchase_items (purchase_id, product_id, quantity, unit_price, subtotal)
                VALUES (?, ?, ?, ?, ?)
                """,
                (purchase_id, prod["id"], qty, unit_price, subtotal),
            )
            prev_qty = prod["quantity"]
            new_qty = prev_qty + qty
            conn.execute(
                "UPDATE products SET quantity = ?, purchase_price = ? WHERE id = ?",
                (new_qty, unit_price, prod["id"]),
            )
            conn.execute(
                """
                INSERT INTO stock_movements (
                    product_id, movement_type, quantity_change, previous_quantity,
                    new_quantity, reference_type, reference_id, reason, user_id
                ) VALUES (?, 'IN', ?, ?, ?, 'PURCHASE', ?, ?, ?)
                """,
                (prod["id"], qty, prev_qty, new_qty, inv_no, f"Purchase Order {inv_no}", user_id),
            )

        conn.commit()
        _save_purchase_invoice_txt(purchase_id)
        log_activity("INFO", f"Recorded purchase {inv_no} (Total: {total_amount:.2f}).", username)
        return True, f"Purchase {inv_no} recorded and stock updated!", purchase_id
    except Exception as e:
        conn.rollback()
        log_activity("ERROR", f"Purchase transaction failed: {e}", username)
        return False, f"Purchase failed: {e}", None
    finally:
        conn.close()


def _save_purchase_invoice_txt(purchase_id):
    """Save a formatted TXT invoice copy in invoices/ for file management."""
    ensure_directories()
    purchase, items = get_purchase_by_id(purchase_id)
    if not purchase:
        return
    filepath = os.path.join(INVOICE_FOLDER, f"{purchase['invoice_number']}.txt")
    lines = [
        "==========================================",
        f"PURCHASE INVOICE: {purchase['invoice_number']}",
        f"Date: {purchase['purchase_date']}",
        f"Supplier: {purchase['supplier_name']}",
        "------------------------------------------",
    ]
    for it in items:
        lines.append(f"{it['product_name']} x {it['quantity']} @ {it['unit_price']:.2f} = {it['subtotal']:.2f}")
    lines.extend([
        "------------------------------------------",
        f"TOTAL AMOUNT: {purchase['total_amount']:.2f}",
        "==========================================",
    ])
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def get_all_purchases():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT p.*, s.name AS supplier_name, COALESCE(u.username, 'system') AS recorded_by,
               (SELECT COUNT(*) FROM purchase_items pi WHERE pi.purchase_id = p.id) AS item_count
        FROM purchases p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        LEFT JOIN users u ON p.user_id = u.id
        ORDER BY p.purchase_date DESC, p.id DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_purchase_by_id(purchase_id):
    conn = get_db_connection()
    purchase = conn.execute(
        """
        SELECT p.*, s.name AS supplier_name, s.phone AS supplier_phone,
               s.email AS supplier_email, s.address AS supplier_address,
               COALESCE(u.full_name, 'System') AS recorded_by
        FROM purchases p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        LEFT JOIN users u ON p.user_id = u.id
        WHERE p.id = ?
        """,
        (purchase_id,),
    ).fetchone()
    if not purchase:
        conn.close()
        return None, []
    items = conn.execute(
        """
        SELECT pi.*, pr.name AS product_name, pr.product_code
        FROM purchase_items pi
        JOIN products pr ON pi.product_id = pr.id
        WHERE pi.purchase_id = ?
        """,
        (purchase_id,),
    ).fetchall()
    conn.close()
    return dict(purchase), [dict(i) for i in items]
