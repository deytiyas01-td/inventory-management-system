from datetime import datetime, timedelta
from database import get_db_connection


def get_dashboard_data():
    conn = get_db_connection()

    total_products = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    total_stock = conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM products").fetchone()[0]
    total_suppliers = conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0]
    total_sales_amt = conn.execute("SELECT COALESCE(SUM(grand_total), 0) FROM sales").fetchone()[0]
    total_sales_cnt = conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
    total_purchases_amt = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM purchases").fetchone()[0]
    total_purchases_cnt = conn.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]
    low_stock_cnt = conn.execute("SELECT COUNT(*) FROM products WHERE quantity > 0 AND quantity <= min_stock_level").fetchone()[0]
    out_of_stock_cnt = conn.execute("SELECT COUNT(*) FROM products WHERE quantity = 0").fetchone()[0]

    # Monthly sales (last 6 months)
    monthly_sales_rows = conn.execute(
        """
        SELECT strftime('%Y-%m', sale_date) AS month, COALESCE(SUM(grand_total), 0) AS total
        FROM sales
        GROUP BY month
        ORDER BY month ASC
        LIMIT 12
        """
    ).fetchall()

    # Monthly purchases
    monthly_purchase_rows = conn.execute(
        """
        SELECT strftime('%Y-%m', purchase_date) AS month, COALESCE(SUM(total_amount), 0) AS total
        FROM purchases
        GROUP BY month
        ORDER BY month ASC
        LIMIT 12
        """
    ).fetchall()

    # Merge months for Purchase vs Sales chart
    sales_map = {r["month"]: round(r["total"], 2) for r in monthly_sales_rows}
    purchase_map = {r["month"]: round(r["total"], 2) for r in monthly_purchase_rows}
    all_months = sorted(set(sales_map.keys()) | set(purchase_map.keys()))

    # Stock distribution by category
    cat_dist = conn.execute(
        """
        SELECT c.name, COALESCE(SUM(p.quantity), 0) AS total_qty
        FROM categories c
        LEFT JOIN products p ON c.id = p.category_id
        GROUP BY c.id
        ORDER BY total_qty DESC
        """
    ).fetchall()

    # Top-selling products (by units sold)
    top_products = conn.execute(
        """
        SELECT pr.name, COALESCE(SUM(si.quantity), 0) AS units_sold, COALESCE(SUM(si.subtotal), 0) AS revenue
        FROM sale_items si
        JOIN products pr ON si.product_id = pr.id
        GROUP BY si.product_id
        ORDER BY units_sold DESC
        LIMIT 6
        """
    ).fetchall()

    # Recent combined transactions
    recent_sales = conn.execute(
        """
        SELECT 'Sale' AS tx_type, invoice_number AS ref_no, customer_name AS party,
               grand_total AS amount, sale_date AS tx_date, id
        FROM sales
        ORDER BY sale_date DESC
        LIMIT 5
        """
    ).fetchall()

    recent_purchases = conn.execute(
        """
        SELECT 'Purchase' AS tx_type, p.invoice_number AS ref_no, COALESCE(s.name, 'Supplier') AS party,
               p.total_amount AS amount, p.purchase_date AS tx_date, p.id
        FROM purchases p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        ORDER BY p.purchase_date DESC
        LIMIT 5
        """
    ).fetchall()

    recent_transactions = sorted(
        [dict(r) for r in recent_sales] + [dict(r) for r in recent_purchases],
        key=lambda x: x["tx_date"],
        reverse=True,
    )[:8]

    # Low stock & out-of-stock items for panel
    alert_items = conn.execute(
        """
        SELECT id, product_code, name, quantity, min_stock_level
        FROM products
        WHERE quantity <= min_stock_level
        ORDER BY quantity ASC
        LIMIT 8
        """
    ).fetchall()

    conn.close()

    return {
        "stats": {
            "total_products": total_products,
            "total_stock": total_stock,
            "total_suppliers": total_suppliers,
            "total_sales_amt": round(total_sales_amt, 2),
            "total_sales_cnt": total_sales_cnt,
            "total_purchases_amt": round(total_purchases_amt, 2),
            "total_purchases_cnt": total_purchases_cnt,
            "low_stock_cnt": low_stock_cnt,
            "out_of_stock_cnt": out_of_stock_cnt,
        },
        "charts": {
            "months": all_months,
            "monthly_sales": [sales_map.get(m, 0) for m in all_months],
            "monthly_purchases": [purchase_map.get(m, 0) for m in all_months],
            "category_labels": [r["name"] for r in cat_dist],
            "category_values": [r["total_qty"] for r in cat_dist],
            "top_product_labels": [r["name"] for r in top_products],
            "top_product_units": [r["units_sold"] for r in top_products],
        },
        "recent_transactions": recent_transactions,
        "alert_items": [dict(r) for r in alert_items],
    }


def get_sales_report(period="monthly"):
    conn = get_db_connection()
    if period == "daily":
        fmt = "%Y-%m-%d"
    elif period == "weekly":
        fmt = "%Y-W%W"
    elif period == "annual":
        fmt = "%Y"
    else:
        fmt = "%Y-%m"

    rows = conn.execute(
        f"""
        SELECT strftime('{fmt}', sale_date) AS period_label,
               COUNT(*) AS order_count,
               COALESCE(SUM(subtotal), 0) AS total_subtotal,
               COALESCE(SUM(discount_amount), 0) AS total_discount,
               COALESCE(SUM(tax_amount), 0) AS total_tax,
               COALESCE(SUM(grand_total), 0) AS total_revenue
        FROM sales
        GROUP BY period_label
        ORDER BY period_label DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_inventory_valuation():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT p.product_code, p.name, c.name AS category_name, p.quantity,
               p.purchase_price, p.selling_price,
               ROUND(p.quantity * p.purchase_price, 2) AS cost_value,
               ROUND(p.quantity * p.selling_price, 2) AS retail_value,
               ROUND(p.quantity * (p.selling_price - p.purchase_price), 2) AS potential_profit
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        ORDER BY cost_value DESC
        """
    ).fetchall()
    summary = conn.execute(
        """
        SELECT COALESCE(SUM(quantity), 0) AS total_units,
               ROUND(COALESCE(SUM(quantity * purchase_price), 0), 2) AS total_cost_value,
               ROUND(COALESCE(SUM(quantity * selling_price), 0), 2) AS total_retail_value,
               ROUND(COALESCE(SUM(quantity * (selling_price - purchase_price)), 0), 2) AS total_potential_profit
        FROM products
        """
    ).fetchone()
    conn.close()
    return [dict(r) for r in rows], dict(summary)


def get_supplier_purchase_report():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT s.id, s.name AS supplier_name, s.contact_person, s.phone,
               COUNT(p.id) AS total_orders,
               COALESCE(SUM(p.total_amount), 0) AS total_spent,
               MAX(p.purchase_date) AS last_purchase_date
        FROM suppliers s
        LEFT JOIN purchases p ON s.id = p.supplier_id
        GROUP BY s.id
        ORDER BY total_spent DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_best_selling_products():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT pr.product_code, pr.name, c.name AS category_name,
               COALESCE(SUM(si.quantity), 0) AS total_units_sold,
               ROUND(COALESCE(SUM(si.subtotal), 0), 2) AS total_revenue,
               pr.quantity AS current_stock
        FROM products pr
        LEFT JOIN categories c ON pr.category_id = c.id
        LEFT JOIN sale_items si ON pr.id = si.product_id
        GROUP BY pr.id
        ORDER BY total_units_sold DESC, total_revenue DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_sales_forecast(months_ahead=3):
    """Simple linear regression + moving average forecast based on historical monthly sales."""
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT strftime('%Y-%m', sale_date) AS month, COALESCE(SUM(grand_total), 0) AS total
        FROM sales
        GROUP BY month
        ORDER BY month ASC
        """
    ).fetchall()
    conn.close()

    history = [{"month": r["month"], "actual": round(r["total"], 2)} for r in rows]
    n = len(history)
    if n == 0:
        return {"history": [], "forecast": [], "trend": "Insufficient data"}

    y_vals = [h["actual"] for h in history]
    if n >= 2:
        x_vals = list(range(n))
        x_mean = sum(x_vals) / n
        y_mean = sum(y_vals) / n
        num = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_vals, y_vals))
        den = sum((x - x_mean) ** 2 for x in x_vals) or 1
        slope = num / den
        intercept = y_mean - slope * x_mean
    else:
        slope = 0.0
        intercept = y_vals[0]

    last_month_str = history[-1]["month"]
    last_year, last_mon = map(int, last_month_str.split("-"))

    forecast = []
    for i in range(1, months_ahead + 1):
        m_idx = last_mon + i
        y_offset = (m_idx - 1) // 12
        new_mon = ((m_idx - 1) % 12) + 1
        new_year = last_year + y_offset
        label = f"{new_year:04d}-{new_mon:02d}"
        predicted = max(0.0, round(intercept + slope * (n - 1 + i), 2))
        forecast.append({"month": label, "predicted": predicted})

    trend = "Upward" if slope > 5 else ("Downward" if slope < -5 else "Stable")
    return {"history": history, "forecast": forecast, "trend": trend, "monthly_slope": round(slope, 2)}


def global_search(query_text):
    q = (query_text or "").strip()
    if not q:
        return {"products": [], "suppliers": [], "sales": [], "purchases": []}
    like = f"%{q}%"
    conn = get_db_connection()
    products = conn.execute(
        """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE LOWER(p.name) LIKE LOWER(?) OR LOWER(p.product_code) LIKE LOWER(?) OR LOWER(p.description) LIKE LOWER(?)
        LIMIT 20
        """,
        (like, like, like),
    ).fetchall()
    suppliers = conn.execute(
        """
        SELECT * FROM suppliers
        WHERE LOWER(name) LIKE LOWER(?) OR LOWER(contact_person) LIKE LOWER(?) OR LOWER(email) LIKE LOWER(?)
        LIMIT 20
        """,
        (like, like, like),
    ).fetchall()
    sales = conn.execute(
        """
        SELECT * FROM sales
        WHERE LOWER(invoice_number) LIKE LOWER(?) OR LOWER(customer_name) LIKE LOWER(?)
        ORDER BY sale_date DESC LIMIT 20
        """,
        (like, like),
    ).fetchall()
    purchases = conn.execute(
        """
        SELECT p.*, s.name AS supplier_name
        FROM purchases p
        LEFT JOIN suppliers s ON p.supplier_id = s.id
        WHERE LOWER(p.invoice_number) LIKE LOWER(?) OR LOWER(s.name) LIKE LOWER(?)
        ORDER BY p.purchase_date DESC LIMIT 20
        """,
        (like, like),
    ).fetchall()
    conn.close()
    return {
        "products": [dict(r) for r in products],
        "suppliers": [dict(r) for r in suppliers],
        "sales": [dict(r) for r in sales],
        "purchases": [dict(r) for r in purchases],
    }
