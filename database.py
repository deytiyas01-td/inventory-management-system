import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from config import DATABASE_PATH, ensure_directories


def get_db_connection():
    ensure_directories()
    conn = sqlite3.connect(DATABASE_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Initialize SQLite schema and seed realistic sample data if empty."""
    ensure_directories()
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'staff')) DEFAULT 'staff',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            last_login TEXT
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            contact_person TEXT DEFAULT '',
            phone TEXT NOT NULL,
            email TEXT DEFAULT '',
            address TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            description TEXT DEFAULT '',
            purchase_price REAL NOT NULL CHECK(purchase_price >= 0),
            selling_price REAL NOT NULL CHECK(selling_price >= 0),
            quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
            min_stock_level INTEGER NOT NULL DEFAULT 10 CHECK(min_stock_level >= 0),
            supplier_id INTEGER,
            manufacturing_date TEXT DEFAULT '',
            expiry_date TEXT DEFAULT '',
            date_added TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE RESTRICT,
            FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT NOT NULL UNIQUE,
            supplier_id INTEGER NOT NULL,
            user_id INTEGER,
            total_amount REAL NOT NULL DEFAULT 0 CHECK(total_amount >= 0),
            notes TEXT DEFAULT '',
            purchase_date TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE RESTRICT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS purchase_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            purchase_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            subtotal REAL NOT NULL CHECK(subtotal >= 0),
            FOREIGN KEY (purchase_id) REFERENCES purchases(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT NOT NULL UNIQUE,
            customer_name TEXT DEFAULT 'Walk-in Customer',
            customer_phone TEXT DEFAULT '',
            user_id INTEGER,
            subtotal REAL NOT NULL DEFAULT 0 CHECK(subtotal >= 0),
            discount_percent REAL NOT NULL DEFAULT 0 CHECK(discount_percent >= 0),
            discount_amount REAL NOT NULL DEFAULT 0 CHECK(discount_amount >= 0),
            tax_percent REAL NOT NULL DEFAULT 0 CHECK(tax_percent >= 0),
            tax_amount REAL NOT NULL DEFAULT 0 CHECK(tax_amount >= 0),
            grand_total REAL NOT NULL DEFAULT 0 CHECK(grand_total >= 0),
            payment_method TEXT DEFAULT 'Cash',
            notes TEXT DEFAULT '',
            sale_date TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS sale_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            subtotal REAL NOT NULL CHECK(subtotal >= 0),
            FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT
        );

        CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            movement_type TEXT NOT NULL CHECK(movement_type IN ('IN', 'OUT', 'ADJUSTMENT')),
            quantity_change INTEGER NOT NULL,
            previous_quantity INTEGER NOT NULL,
            new_quantity INTEGER NOT NULL,
            reference_type TEXT DEFAULT 'MANUAL',
            reference_id TEXT DEFAULT '',
            reason TEXT DEFAULT '',
            user_id INTEGER,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
        );
        """
    )

    conn.commit()

    # Seed data only if users table is empty
    user_count = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        _seed_sample_data(conn)

    conn.close()


def _seed_sample_data(conn):
    cursor = conn.cursor()
    now = datetime.now()

    # 1. Users
    users = [
        ("admin", "Alex Morgan", "admin@smartstockpro.local", generate_password_hash("admin123"), "admin", 1),
        ("staff", "Jordan Lee", "staff@smartstockpro.local", generate_password_hash("staff123"), "staff", 1),
    ]
    cursor.executemany(
        "INSERT INTO users (username, full_name, email, password_hash, role, is_active) VALUES (?, ?, ?, ?, ?, ?)",
        users,
    )

    # 2. Categories
    categories = [
        ("Electronics", "Computers, peripherals, accessories, and smart devices"),
        ("Office Supplies", "Stationery, paper, ergonomic desk gear, and printers"),
        ("Beverages & Pantry", "Coffee, tea, bottled water, and breakroom snacks"),
        ("Hardware & Tools", "Power tools, fasteners, cables, and maintenance kits"),
        ("Health & Safety", "First aid kits, sanitizers, masks, and PPE"),
    ]
    cursor.executemany("INSERT INTO categories (name, description) VALUES (?, ?)", categories)

    # 3. Suppliers
    suppliers = [
        ("Apex Tech Distributors", "Elena Vance", "+1 (555) 301-4400", "orders@apextech.com", "450 Silicon Way, San Jose, CA", "Primary electronics & peripherals"),
        ("Metro Office Wholesale", "Marcus Sterling", "+1 (555) 482-9910", "sales@metrooffice.com", "88 Market St, Chicago, IL", "Bulk stationery & furniture"),
        ("FreshBrew & Pantry Co.", "Sofia Chen", "+1 (555) 619-2230", "supply@freshbrew.co", "210 Harbor Blvd, Seattle, WA", "Consumables with expiry tracking"),
        ("IronClad Hardware Supply", "David Kowalski", "+1 (555) 774-1180", "b2b@ironcladtools.com", "900 Industrial Pkwy, Detroit, MI", "Tools & safety equipment"),
    ]
    cursor.executemany(
        "INSERT INTO suppliers (name, contact_person, phone, email, address, notes) VALUES (?, ?, ?, ?, ?, ?)",
        suppliers,
    )

    # 4. Products (mix of healthy stock, low stock, out-of-stock, and expiring items)
    exp_soon = (now + timedelta(days=14)).strftime("%Y-%m-%d")
    exp_later = (now + timedelta(days=180)).strftime("%Y-%m-%d")
    mfg_recent = (now - timedelta(days=45)).strftime("%Y-%m-%d")
    mfg_old = (now - timedelta(days=160)).strftime("%Y-%m-%d")

    products = [
        ("PRD-1001", "Wireless Ergonomic Mouse", 1, "2.4GHz silent wireless mouse with USB-C charging", 18.50, 34.99, 48, 15, 1, "", ""),
        ("PRD-1002", "Mechanical Keyboard RGB", 1, "Compact 75% tactile mechanical keyboard", 45.00, 89.99, 24, 10, 1, "", ""),
        ("PRD-1003", "27-inch 4K IPS Monitor", 1, "Ultra-thin bezel 4K UHD USB-C display", 210.00, 349.00, 7, 10, 1, "", ""),  # Low stock
        ("PRD-1004", "USB-C Multiport Hub 7-in-1", 1, "HDMI 4K, 100W PD, SD/TF, 3x USB 3.0", 16.00, 39.99, 0, 12, 1, "", ""),   # Out of stock
        ("PRD-1005", "A4 Premium Copy Paper (500 Sheets)", 2, "80gsm bright white laser/inkjet paper", 4.20, 8.50, 120, 30, 2, "", ""),
        ("PRD-1006", "Gel Ink Pens Box (12 Pack)", 2, "0.5mm quick-dry black gel pens", 5.00, 11.99, 65, 20, 2, "", ""),
        ("PRD-1007", "Ergonomic Mesh Office Chair", 2, "Lumbar support adjustable swivel chair", 115.00, 219.00, 6, 8, 2, "", ""),  # Low stock
        ("PRD-1008", "Arabica Whole Bean Coffee 1kg", 3, "Medium roast specialty coffee beans", 12.50, 24.99, 32, 10, 3, mfg_old, exp_soon),  # Expiring soon
        ("PRD-1009", "Organic Green Tea Bags (100ct)", 3, "Individually wrapped antioxidant tea", 7.80, 16.50, 40, 15, 3, mfg_recent, exp_later),
        ("PRD-1010", "Sparkling Mineral Water (24pk)", 3, "330ml aluminum cans case", 9.00, 18.00, 8, 12, 3, mfg_recent, exp_later),  # Low stock
        ("PRD-1011", "Cordless Drill Driver Kit 20V", 4, "Brushless drill with 2 batteries & case", 68.00, 129.00, 15, 5, 4, "", ""),
        ("PRD-1012", "Precision Screwdriver Set 32pc", 4, "Magnetic S2 steel bits for electronics", 11.00, 22.99, 38, 10, 4, "", ""),
        ("PRD-1013", "Industrial First Aid Kit", 5, "OSHA compliant 150-piece emergency kit", 19.00, 36.50, 18, 8, 4, mfg_recent, exp_later),
        ("PRD-1014", "Hand Sanitizer Gel 500ml", 5, "70% ethyl alcohol moisturizing pump", 3.20, 7.99, 5, 15, 3, mfg_old, exp_soon),  # Low + expiring soon
    ]
    cursor.executemany(
        """
        INSERT INTO products (
            product_code, name, category_id, description, purchase_price,
            selling_price, quantity, min_stock_level, supplier_id,
            manufacturing_date, expiry_date
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        products,
    )

    # 5. Historical Purchases over past 5 months
    purchase_templates = [
        (135, 1, "PUR-2026-0001", [(1, 30, 18.50), (2, 20, 45.00), (3, 10, 210.00)]),
        (105, 2, "PUR-2026-0002", [(5, 100, 4.20), (6, 50, 5.00), (7, 8, 115.00)]),
        (75, 3, "PUR-2026-0003", [(8, 40, 12.50), (9, 45, 7.80), (10, 25, 9.00)]),
        (45, 4, "PUR-2026-0004", [(11, 18, 68.00), (12, 40, 11.00), (13, 20, 19.00)]),
        (18, 1, "PUR-2026-0005", [(1, 25, 18.50), (2, 10, 45.00)]),
        (5, 3, "PUR-2026-0006", [(14, 20, 3.20), (8, 10, 12.50)]),
    ]
    for days_ago, sup_id, inv_no, items in purchase_templates:
        p_date = (now - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")
        total = sum(q * p for _, q, p in items)
        cursor.execute(
            "INSERT INTO purchases (invoice_number, supplier_id, user_id, total_amount, notes, purchase_date) VALUES (?, ?, ?, ?, ?, ?)",
            (inv_no, sup_id, 1, round(total, 2), "Scheduled inventory restock", p_date),
        )
        pur_id = cursor.lastrowid
        for prod_id, qty, price in items:
            cursor.execute(
                "INSERT INTO purchase_items (purchase_id, product_id, quantity, unit_price, subtotal) VALUES (?, ?, ?, ?, ?)",
                (pur_id, prod_id, qty, price, round(qty * price, 2)),
            )

    # 6. Historical Sales over past 5 months (for rich charts & forecasting)
    sale_templates = [
        (130, "Apex Design Studio", "INV-2026-0001", 5.0, 8.0, "Card", [(1, 10, 34.99), (2, 5, 89.99)]),
        (110, "Brighton Academy", "INV-2026-0002", 0.0, 8.0, "Bank Transfer", [(5, 30, 8.50), (6, 20, 11.99)]),
        (95, "Walk-in Customer", "INV-2026-0003", 0.0, 8.0, "Cash", [(8, 12, 24.99), (9, 10, 16.50)]),
        (78, "TechNova Labs", "INV-2026-0004", 10.0, 8.0, "Card", [(3, 4, 349.00), (2, 6, 89.99)]),
        (60, "Summit Builders", "INV-2026-0005", 0.0, 8.0, "Bank Transfer", [(11, 5, 129.00), (12, 8, 22.99)]),
        (42, "GreenLeaf Cafe", "INV-2026-0006", 5.0, 8.0, "Card", [(8, 15, 24.99), (10, 12, 18.00)]),
        (28, "Horizon Legal", "INV-2026-0007", 0.0, 8.0, "Card", [(5, 25, 8.50), (7, 3, 219.00)]),
        (14, "Walk-in Customer", "INV-2026-0008", 0.0, 8.0, "Cash", [(1, 6, 34.99), (12, 5, 22.99)]),
        (4, "Nexus Coworking", "INV-2026-0009", 5.0, 8.0, "Card", [(8, 8, 24.99), (9, 8, 16.50), (14, 6, 7.99)]),
        (1, "Walk-in Customer", "INV-2026-0010", 0.0, 8.0, "Cash", [(1, 4, 34.99), (6, 6, 11.99)]),
    ]
    for days_ago, cust, inv_no, disc_pct, tax_pct, pay_method, items in sale_templates:
        s_date = (now - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")
        subtotal = sum(q * p for _, q, p in items)
        disc_amt = round(subtotal * (disc_pct / 100.0), 2)
        taxable = subtotal - disc_amt
        tax_amt = round(taxable * (tax_pct / 100.0), 2)
        grand = round(taxable + tax_amt, 2)
        cursor.execute(
            """
            INSERT INTO sales (
                invoice_number, customer_name, customer_phone, user_id,
                subtotal, discount_percent, discount_amount,
                tax_percent, tax_amount, grand_total, payment_method, sale_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (inv_no, cust, "+1 (555) 900-1234", 1, round(subtotal, 2), disc_pct, disc_amt, tax_pct, tax_amt, grand, pay_method, s_date),
        )
        sale_id = cursor.lastrowid
        for prod_id, qty, price in items:
            cursor.execute(
                "INSERT INTO sale_items (sale_id, product_id, quantity, unit_price, subtotal) VALUES (?, ?, ?, ?, ?)",
                (sale_id, prod_id, qty, price, round(qty * price, 2)),
            )

    # 7. Sample Stock Movements
    movements = [
        (1, "IN", 25, 23, 48, "PURCHASE", "PUR-2026-0005", "Restock from Apex Tech Distributors", 1),
        (14, "IN", 20, 0, 20, "PURCHASE", "PUR-2026-0006", "Restock sanitizer batch", 1),
        (14, "OUT", -15, 20, 5, "SALE", "INV-2026-0009", "Sold to Nexus Coworking & walk-ins", 1),
        (4, "OUT", -10, 10, 0, "ADJUSTMENT", "ADJ-001", "Clearance / stock depletion", 1),
    ]
    cursor.executemany(
        """
        INSERT INTO stock_movements (
            product_id, movement_type, quantity_change, previous_quantity,
            new_quantity, reference_type, reference_id, reason, user_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        movements,
    )

    conn.commit()
