from database import get_db_connection
from modules.file_handler import log_activity


def adjust_stock(product_id, adjustment_type, quantity, reason="", user_id=None, username="System"):
    """Safely add or remove stock with negative-stock prevention and audit logging."""
    try:
        qty = int(quantity)
        if qty <= 0:
            return False, "Adjustment quantity must be greater than zero."
    except (ValueError, TypeError):
        return False, "Invalid quantity."

    if adjustment_type not in ("IN", "OUT"):
        return False, "Invalid adjustment type."

    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        prod = conn.execute("SELECT id, name, product_code, quantity FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod:
            conn.rollback()
            return False, "Product not found."

        prev_qty = prod["quantity"]
        if adjustment_type == "IN":
            new_qty = prev_qty + qty
            qty_change = qty
        else:
            if prev_qty < qty:
                conn.rollback()
                return False, f"Insufficient stock for '{prod['name']}'. Available: {prev_qty}, requested reduction: {qty}."
            new_qty = prev_qty - qty
            qty_change = -qty

        conn.execute("UPDATE products SET quantity = ? WHERE id = ?", (new_qty, product_id))
        conn.execute(
            """
            INSERT INTO stock_movements (
                product_id, movement_type, quantity_change, previous_quantity,
                new_quantity, reference_type, reference_id, reason, user_id
            ) VALUES (?, ?, ?, ?, ?, 'MANUAL', ?, ?, ?)
            """,
            (
                product_id,
                adjustment_type,
                qty_change,
                prev_qty,
                new_qty,
                f"ADJ-{product_id}",
                (reason or "Manual stock adjustment").strip(),
                user_id,
            ),
        )
        conn.commit()
        log_activity(
            "INFO",
            f"Stock {adjustment_type} of {qty} for '{prod['name']}' ({prod['product_code']}): {prev_qty} -> {new_qty}.",
            username,
        )
        return True, f"Stock updated for '{prod['name']}': {prev_qty} -> {new_qty}."
    except Exception as e:
        conn.rollback()
        log_activity("ERROR", f"Stock adjustment failed: {e}", username)
        return False, f"Stock adjustment failed: {e}"
    finally:
        conn.close()


def get_stock_alerts():
    conn = get_db_connection()
    out_of_stock = conn.execute(
        """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.quantity = 0
        ORDER BY p.name ASC
        """
    ).fetchall()
    low_stock = conn.execute(
        """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.quantity > 0 AND p.quantity <= p.min_stock_level
        ORDER BY p.quantity ASC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in out_of_stock], [dict(r) for r in low_stock]


def get_stock_movements(limit=150):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT sm.*, p.name AS product_name, p.product_code, COALESCE(u.username, 'system') AS username
        FROM stock_movements sm
        JOIN products p ON sm.product_id = p.id
        LEFT JOIN users u ON sm.user_id = u.id
        ORDER BY sm.created_at DESC, sm.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
