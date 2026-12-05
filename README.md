# SmartStock Pro - Smart Inventory Management System

A complete, full-stack **Inventory Management System** built with **Python 3, Flask, SQLite, Bootstrap 5, Chart.js, Font Awesome**, and **Python File Handling (CSV, JSON, TXT)**.

---

## Key Features

- **User Authentication & RBAC**: Secure password hashing (`Werkzeug`), session management, Admin & Staff roles, User Management, and Change Password.
- **Interactive Dashboard**: Real-time KPI cards (Products, Stock, Suppliers, Sales, Purchases, Low Stock, Out-of-Stock, Expiring Soon) + 4 Chart.js visualizations + Recent Transactions + Alerts Panel.
- **Product & Category Management**: Full CRUD, search & category/stock filtering, manufacturing & expiry tracking, **QR Code & Code128 Barcode** generation.
- **Supplier Management**: Vendor directory, search, supplier-wise product catalog, and purchase history.
- **Transactional Purchases & Sales**: Atomic SQLite transactions (`BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`) that auto-update stock, prevent negative stock, apply discounts & taxes, generate unique invoice numbers (`INV-...`, `PUR-...`), and render printable invoices.
- **Stock Management & Audit**: Manual stock adjustments, low-stock & out-of-stock alerts, expiry warnings, and timestamped `stock_movements` audit log.
- **Reports & Analytics**: Daily/Weekly/Monthly/Annual sales, inventory valuation, best-selling products, supplier-wise purchases, **3-month Sales Forecasting**, CSV export, and print support.
- **File Handling**:
  - **CSV**: Export products, sales, purchases, stock, valuation; bulk-import products with validation & duplicate handling (`sample_products.csv` included).
  - **JSON**: Export/import application settings and inventory bundles.
  - **TXT**: Structured activity & error logging in `logs/activity.log`, plus saved TXT invoice copies in `invoices/`.
  - **SQLite Backup & Restore**: One-click `.db` backup and validated restore.
- **Modern UI/UX**: Dark navy sidebar, light/dark mode toggle, global search, notification bell, responsive layout, and client-side table pagination.

---

## Quick Start

1. **Navigate to the project directory**:
   ```bash
   cd inventory_management_system
   ```

2. **Activate the virtual environment** (already created in `.venv`):
   - Windows (PowerShell):
     ```powershell
     .\.venv\Scripts\Activate.ps1
     ```
   - macOS / Linux:
     ```bash
     source .venv/bin/activate
     ```

3. **Install dependencies** (if not already installed):
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application**:
   ```bash
   python app.py
   ```
   The SQLite database (`database/inventory.db`) and sample data are automatically initialized on first startup.

5. **Open in browser**:
   Visit `http://127.0.0.1:5000`

---

## Default Login Credentials

| Role | Username | Password |
| :--- | :--- | :--- |
| **Admin** | `admin` | `admin123` |
| **Staff** | `staff` | `staff123` |

---

## Screenshots

### Login Page
![Login Page](screenshots/login.png)

### Dashboard Overview & Analytics
![Dashboard Overview](screenshots/dashboard.png)
![Dashboard Charts](screenshots/dashboard_charts.png)

### Product Catalog
![Products](screenshots/products.png)

### Sales & Billing
![Sales](screenshots/sales.png)

### Reports & Forecasting
![Reports](screenshots/reports.png)
