from database import get_db_connection
from modules.file_handler import log_activity


def get_all_suppliers(search=""):
    conn = get_db_connection()
    query = """
        SELECT s.*,
               COUNT(DISTINCT p.id) AS product_count,
               COUNT(DISTINCT pu.id) AS purchase_count,
               COALESCE(SUM(DISTINCT pu.total_amount), 0) AS total_purchased
        FROM suppliers s
        LEFT JOIN products p ON s.id = p.supplier_id
        LEFT JOIN purchases pu ON s.id = pu.supplier_id
        WHERE 1=1
    """
    params = []
    if search:
        query += " AND (LOWER(s.name) LIKE LOWER(?) OR LOWER(s.contact_person) LIKE LOWER(?) OR LOWER(s.email) LIKE LOWER(?) OR LOWER(s.phone) LIKE LOWER(?))"
        like = f"%{search.strip()}%"
        params.extend([like, like, like, like])
    query += " GROUP BY s.id ORDER BY s.name ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_supplier_details(supplier_id):
    conn = get_db_connection()
    supplier = conn.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
    if not supplier:
        conn.close()
        return None, [], []
    products = conn.execute(
        """
        SELECT p.*, c.name AS category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.id
        WHERE p.supplier_id = ?
        ORDER BY p.name ASC
        """,
        (supplier_id,),
    ).fetchall()
    purchases = conn.execute(
        "SELECT * FROM purchases WHERE supplier_id = ? ORDER BY purchase_date DESC",
        (supplier_id,),
    ).fetchall()
    conn.close()
    return dict(supplier), [dict(p) for p in products], [dict(pu) for pu in purchases]


def create_supplier(data, username="System"):
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    if not name or not phone:
        return False, "Supplier name and phone number are required."
    conn = get_db_connection()
    try:
        conn.execute(
            "INSERT INTO suppliers (name, contact_person, phone, email, address, notes) VALUES (?, ?, ?, ?, ?, ?)",
            (
                name,
                (data.get("contact_person") or "").strip(),
                phone,
                (data.get("email") or "").strip(),
                (data.get("address") or "").strip(),
                (data.get("notes") or "").strip(),
            ),
        )
        conn.commit()
        log_activity("INFO", f"Added supplier '{name}'.", username)
        return True, f"Supplier '{name}' added successfully."
    except Exception as e:
        conn.rollback()
        return False, f"Error adding supplier: {e}"
    finally:
        conn.close()


def update_supplier(supplier_id, data, username="System"):
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    if not name or not phone:
        return False, "Supplier name and phone number are required."
    conn = get_db_connection()
    try:
        conn.execute(
            """
            UPDATE suppliers
            SET name = ?, contact_person = ?, phone = ?, email = ?, address = ?, notes = ?
            WHERE id = ?
            """,
            (
                name,
                (data.get("contact_person") or "").strip(),
                phone,
                (data.get("email") or "").strip(),
                (data.get("address") or "").strip(),
                (data.get("notes") or "").strip(),
                supplier_id,
            ),
        )
        conn.commit()
        log_activity("INFO", f"Updated supplier '{name}'.", username)
        return True, f"Supplier '{name}' updated."
    except Exception as e:
        conn.rollback()
        return False, f"Error updating supplier: {e}"
    finally:
        conn.close()


def delete_supplier(supplier_id, username="System"):
    conn = get_db_connection()
    try:
        sup = conn.execute("SELECT name FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
        if not sup:
            return False, "Supplier not found."
        conn.execute("DELETE FROM suppliers WHERE id = ?", (supplier_id,))
        conn.commit()
        log_activity("WARNING", f"Deleted supplier '{sup['name']}'.", username)
        return True, f"Supplier '{sup['name']}' deleted."
    except Exception:
        conn.rollback()
        return False, "Cannot delete supplier with existing purchase records."
    finally:
        conn.close()
