import os
from datetime import datetime
from config import INVOICE_FOLDER, ensure_directories
from database import get_db_connection
from modules.file_handler import log_activity


def generate_sale_invoice_number(conn):
    today = datetime.now().strftime("%Y%m%d")
    prefix = f"INV-{today}-"
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM sales WHERE invoice_number LIKE ?",
        (f"{prefix}%",),
    ).fetchone()
    seq = (row["cnt"] or 0) + 1
    return f"{prefix}{seq:04d}"


def create_sale(customer_name, customer_phone, items, discount_percent=0.0, tax_percent=0.0, payment_method="Cash", notes="", user_id=None, username="System"):
    """
    Create a sales transaction atomically:
    - Validates stock availability for all items before modifying anything
    - Prevents negative stock
    - Updates products.quantity and inserts stock_movements
    """
    if not items:
        return False, "Please add at least one product to the sale.", None

    try:
        discount_pct = max(0.0, min(100.0, float(discount_percent or 0)))
        tax_pct = max(0.0, min(100.0, float(tax_percent or 0)))
    except (ValueError, TypeError):
        return False, "Invalid discount or tax percentage.", None

    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        inv_no = generate_sale_invoice_number(conn)
        subtotal = 0.0
        validated_items = []

        for item in items:
            prod_id = int(item["product_id"])
            qty = int(item["quantity"])
            if qty <= 0:
                raise ValueError("Sale quantity must be greater than zero.")
            prod = conn.execute(
                "SELECT id, name, product_code, quantity, selling_price FROM products WHERE id = ?",
                (prod_id,),
            ).fetchone()
            if not prod:
                raise ValueError(f"Product ID {prod_id} not found.")
            if prod["quantity"] < qty:
                raise ValueError(
                    f"Insufficient stock for '{prod['name']}' ({prod['product_code']}). Available: {prod['quantity']}, Requested: {qty}."
                )
            unit_price = float(item.get("unit_price", prod["selling_price"]))
            line_sub = round(qty * unit_price, 2)
            subtotal += line_sub
            validated_items.append((prod, qty, unit_price, line_sub))

        subtotal = round(subtotal, 2)
        discount_amount = round(subtotal * (discount_pct / 100.0), 2)
        taxable = max(0.0, subtotal - discount_amount)
        tax_amount = round(taxable * (tax_pct / 100.0), 2)
        grand_total = round(taxable + tax_amount, 2)

        cursor = conn.execute(
            """
            INSERT INTO sales (
                invoice_number, customer_name, customer_phone, user_id,
                subtotal, discount_percent, discount_amount,
                tax_percent, tax_amount, grand_total, payment_method, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                inv_no,
                (customer_name or "Walk-in Customer").strip(),
                (customer_phone or "").strip(),
                user_id,
                subtotal,
                discount_pct,
                discount_amount,
                tax_pct,
                tax_amount,
                grand_total,
                payment_method or "Cash",
                (notes or "").strip(),
            ),
        )
        sale_id = cursor.lastrowid

        for prod, qty, unit_price, line_sub in validated_items:
            conn.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, quantity, unit_price, subtotal)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sale_id, prod["id"], qty, unit_price, line_sub),
            )
            prev_qty = prod["quantity"]
            new_qty = prev_qty - qty
            conn.execute("UPDATE products SET quantity = ? WHERE id = ?", (new_qty, prod["id"]))
            conn.execute(
                """
                INSERT INTO stock_movements (
                    product_id, movement_type, quantity_change, previous_quantity,
                    new_quantity, reference_type, reference_id, reason, user_id
                ) VALUES (?, 'OUT', ?, ?, ?, 'SALE', ?, ?, ?)
                """,
                (prod["id"], -qty, prev_qty, new_qty, inv_no, f"Sale Invoice {inv_no}", user_id),
            )

        conn.commit()
        _save_sale_invoice_txt(sale_id)
        log_activity("INFO", f"Completed sale {inv_no} (Grand Total: {grand_total:.2f}).", username)
        return True, f"Sale {inv_no} completed successfully!", sale_id
    except Exception as e:
        conn.rollback()
        log_activity("ERROR", f"Sale transaction failed: {e}", username)
        return False, f"Sale failed: {e}", None
    finally:
        conn.close()


def _save_sale_invoice_txt(sale_id):
    ensure_directories()
    sale, items = get_sale_by_id(sale_id)
    if not sale:
        return
    filepath = os.path.join(INVOICE_FOLDER, f"{sale['invoice_number']}.txt")
    lines = [
        "==========================================",
        f"SALES INVOICE: {sale['invoice_number']}",
        f"Date: {sale['sale_date']}",
        f"Customer: {sale['customer_name']}",
        f"Payment: {sale['payment_method']}",
        "------------------------------------------",
    ]
    for it in items:
        lines.append(f"{it['product_name']} x {it['quantity']} @ {it['unit_price']:.2f} = {it['subtotal']:.2f}")
    lines.extend([
        "------------------------------------------",
        f"Subtotal: {sale['subtotal']:.2f}",
        f"Discount ({sale['discount_percent']}%): -{sale['discount_amount']:.2f}",
        f"Tax ({sale['tax_percent']}%): +{sale['tax_amount']:.2f}",
        f"GRAND TOTAL: {sale['grand_total']:.2f}",
        "==========================================",
    ])
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def get_all_sales():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT s.*, COALESCE(u.username, 'system') AS sold_by,
               (SELECT COUNT(*) FROM sale_items si WHERE si.sale_id = s.id) AS item_count
        FROM sales s
        LEFT JOIN users u ON s.user_id = u.id
        ORDER BY s.sale_date DESC, s.id DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_sale_by_id(sale_id):
    conn = get_db_connection()
    sale = conn.execute(
        """
        SELECT s.*, COALESCE(u.full_name, 'System') AS sold_by
        FROM sales s
        LEFT JOIN users u ON s.user_id = u.id
        WHERE s.id = ?
        """,
        (sale_id,),
    ).fetchone()
    if not sale:
        conn.close()
        return None, []
    items = conn.execute(
        """
        SELECT si.*, pr.name AS product_name, pr.product_code
        FROM sale_items si
        JOIN products pr ON si.product_id = pr.id
        WHERE si.sale_id = ?
        """,
        (sale_id,),
    ).fetchall()
    conn.close()
    return dict(sale), [dict(i) for i in items]
