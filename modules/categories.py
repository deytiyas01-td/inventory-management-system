from database import get_db_connection
from modules.file_handler import log_activity


def get_all_categories():
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT c.*, COUNT(p.id) AS product_count, COALESCE(SUM(p.quantity), 0) AS total_stock
        FROM categories c
        LEFT JOIN products p ON c.id = p.category_id
        GROUP BY c.id
        ORDER BY c.name ASC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def create_category(name, description="", username="System"):
    name = (name or "").strip()
    if not name:
        return False, "Category name is required."
    conn = get_db_connection()
    try:
        conn.execute(
            "INSERT INTO categories (name, description) VALUES (?, ?)",
            (name, (description or "").strip()),
        )
        conn.commit()
        log_activity("INFO", f"Created category '{name}'.", username)
        return True, f"Category '{name}' created successfully."
    except Exception as e:
        conn.rollback()
        return False, f"Category already exists or invalid: {e}"
    finally:
        conn.close()


def update_category(cat_id, name, description="", username="System"):
    name = (name or "").strip()
    if not name:
        return False, "Category name is required."
    conn = get_db_connection()
    try:
        conn.execute(
            "UPDATE categories SET name = ?, description = ? WHERE id = ?",
            (name, (description or "").strip(), cat_id),
        )
        conn.commit()
        log_activity("INFO", f"Updated category '{name}'.", username)
        return True, f"Category '{name}' updated."
    except Exception as e:
        conn.rollback()
        return False, f"Error updating category: {e}"
    finally:
        conn.close()


def delete_category(cat_id, username="System"):
    conn = get_db_connection()
    try:
        cat = conn.execute("SELECT name FROM categories WHERE id = ?", (cat_id,)).fetchone()
        if not cat:
            return False, "Category not found."
        conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        conn.commit()
        log_activity("WARNING", f"Deleted category '{cat['name']}'.", username)
        return True, f"Category '{cat['name']}' deleted."
    except Exception:
        conn.rollback()
        return False, "Cannot delete category because it still has assigned products."
    finally:
        conn.close()
