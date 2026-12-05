import os
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify,
    send_file,
    send_from_directory,
)
from werkzeug.utils import secure_filename

from config import (
    Config,
    ALLOWED_CSV_EXTENSIONS,
    ALLOWED_JSON_EXTENSIONS,
    ALLOWED_DB_EXTENSIONS,
    EXPORT_FOLDER,
    INVOICE_FOLDER,
    BACKUP_FOLDER,
    load_settings,
    save_settings,
    ensure_directories,
)
from database import init_db
from modules.authentication import (
    login_required,
    admin_required,
    authenticate_user,
    register_user,
    change_user_password,
    get_all_users,
    create_user,
    toggle_user_status,
    delete_user,
)
from modules.products import (
    get_all_products,
    get_product_by_id,
    generate_next_product_code,
    create_product,
    update_product,
    delete_product,
    get_expiring_products,
    generate_qr_and_barcode,
)
from modules.categories import (
    get_all_categories,
    create_category,
    update_category,
    delete_category,
)
from modules.suppliers import (
    get_all_suppliers,
    get_supplier_details,
    create_supplier,
    update_supplier,
    delete_supplier,
)
from modules.purchases import create_purchase, get_all_purchases, get_purchase_by_id
from modules.sales import create_sale, get_all_sales, get_sale_by_id
from modules.stock import adjust_stock, get_stock_alerts, get_stock_movements
from modules.reports import (
    get_dashboard_data,
    get_sales_report,
    get_inventory_valuation,
    get_supplier_purchase_report,
    get_best_selling_products,
    get_sales_forecast,
    global_search,
)
from modules.file_handler import (
    allowed_file,
    log_activity,
    read_logs,
    clear_logs,
    export_products_csv,
    export_sales_csv,
    export_purchases_csv,
    export_stock_csv,
    export_csv_file,
    import_products_csv,
    export_json_bundle,
    import_json_bundle,
    backup_database,
    restore_database,
    list_managed_files,
)

app = Flask(__name__)
app.config.from_object(Config)

# Initialize directories and SQLite database on startup
ensure_directories()
init_db()


@app.context_processor
def inject_globals():
    settings = load_settings()
    out_of_stock, low_stock = get_stock_alerts()
    expiring = get_expiring_products(settings.get("expiry_warning_days", 30))
    total_alerts = len(out_of_stock) + len(low_stock) + len(expiring)
    return {
        "app_settings": settings,
        "alert_summary": {
            "total": total_alerts,
            "out_of_stock": len(out_of_stock),
            "low_stock": len(low_stock),
            "expiring": len(expiring),
            "alert_items": (out_of_stock + low_stock)[:5],
            "expiring_items": expiring[:5],
        },
        "current_user": {
            "id": session.get("user_id"),
            "username": session.get("username"),
            "full_name": session.get("full_name"),
            "role": session.get("role"),
        },
    }


# ---------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = authenticate_user(username, password)
        if user:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password, or account is inactive.", "danger")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        ok, msg = register_user(
            request.form.get("username"),
            request.form.get("full_name"),
            request.form.get("email"),
            request.form.get("password"),
            request.form.get("confirm_password"),
        )
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/logout")
def logout():
    username = session.get("username", "User")
    if "user_id" in session:
        log_activity("INFO", "User logged out.", username)
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------
# Dashboard & Global Search
# ---------------------------------------------------------
@app.route("/")
@login_required
def dashboard():
    data = get_dashboard_data()
    expiring = get_expiring_products(load_settings().get("expiry_warning_days", 30))
    return render_template("dashboard.html", data=data, expiring=expiring)


@app.route("/search")
@login_required
def search():
    q = request.args.get("q", "").strip()
    results = global_search(q)
    return render_template("search_results.html", query=q, results=results)


# ---------------------------------------------------------
# Product Management
# ---------------------------------------------------------
@app.route("/products")
@login_required
def products():
    search_q = request.args.get("search", "").strip()
    category_id = request.args.get("category_id", "").strip()
    stock_status = request.args.get("stock_status", "").strip()
    product_list = get_all_products(search_q, category_id, stock_status)
    categories = get_all_categories()
    return render_template(
        "products.html",
        products=product_list,
        categories=categories,
        search_q=search_q,
        selected_category=category_id,
        selected_status=stock_status,
    )


@app.route("/products/add", methods=["GET", "POST"])
@login_required
def add_product():
    categories = get_all_categories()
    suppliers = get_all_suppliers()
    if request.method == "POST":
        ok, msg = create_product(request.form, session.get("user_id"), session.get("username"))
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("products"))
    next_code = generate_next_product_code()
    return render_template(
        "add_product.html",
        product=None,
        next_code=next_code,
        categories=categories,
        suppliers=suppliers,
    )


@app.route("/products/edit/<int:product_id>", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    product = get_product_by_id(product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products"))
    categories = get_all_categories()
    suppliers = get_all_suppliers()
    if request.method == "POST":
        ok, msg = update_product(product_id, request.form, session.get("username"))
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("products"))
    return render_template(
        "add_product.html",
        product=product,
        next_code=product["product_code"],
        categories=categories,
        suppliers=suppliers,
    )


@app.route("/products/delete/<int:product_id>", methods=["POST"])
@login_required
def remove_product(product_id):
    ok, msg = delete_product(product_id, session.get("username"))
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("products"))


@app.route("/api/products/<int:product_id>/codes")
@login_required
def product_codes_api(product_id):
    product = get_product_by_id(product_id)
    if not product:
        return jsonify({"error": "Product not found"}), 404
    codes = generate_qr_and_barcode(product["product_code"])
    return jsonify({
        "product_code": product["product_code"],
        "name": product["name"],
        "qr_url": url_for("static", filename=codes["qr_url"]),
        "barcode_url": url_for("static", filename=codes["barcode_url"]),
    })


# ---------------------------------------------------------
# Categories Management
# ---------------------------------------------------------
@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "create":
            ok, msg = create_category(
                request.form.get("name"),
                request.form.get("description"),
                session.get("username"),
            )
        elif action == "update":
            ok, msg = update_category(
                request.form.get("category_id"),
                request.form.get("name"),
                request.form.get("description"),
                session.get("username"),
            )
        else:
            ok, msg = False, "Unknown action."
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("categories"))

    cat_list = get_all_categories()
    return render_template("categories.html", categories=cat_list)


@app.route("/categories/delete/<int:cat_id>", methods=["POST"])
@login_required
def remove_category(cat_id):
    ok, msg = delete_category(cat_id, session.get("username"))
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("categories"))


# ---------------------------------------------------------
# Supplier Management
# ---------------------------------------------------------
@app.route("/suppliers", methods=["GET", "POST"])
@login_required
def suppliers():
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "create":
            ok, msg = create_supplier(request.form, session.get("username"))
        elif action == "update":
            ok, msg = update_supplier(request.form.get("supplier_id"), request.form, session.get("username"))
        else:
            ok, msg = False, "Unknown action."
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("suppliers"))

    search_q = request.args.get("search", "").strip()
    supplier_list = get_all_suppliers(search_q)
    return render_template("suppliers.html", suppliers=supplier_list, search_q=search_q)


@app.route("/suppliers/delete/<int:supplier_id>", methods=["POST"])
@login_required
def remove_supplier(supplier_id):
    ok, msg = delete_supplier(supplier_id, session.get("username"))
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("suppliers"))


@app.route("/api/suppliers/<int:supplier_id>")
@login_required
def supplier_details_api(supplier_id):
    sup, prods, purs = get_supplier_details(supplier_id)
    if not sup:
        return jsonify({"error": "Not found"}), 404
    return jsonify({"supplier": sup, "products": prods, "purchases": purs})


# ---------------------------------------------------------
# Purchase Management
# ---------------------------------------------------------
@app.route("/purchases", methods=["GET", "POST"])
@login_required
def purchases():
    if request.method == "POST":
        supplier_id = request.form.get("supplier_id")
        notes = request.form.get("notes", "")
        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")
        unit_prices = request.form.getlist("unit_price[]")

        items = []
        for pid, qty, price in zip(product_ids, quantities, unit_prices):
            if pid and qty:
                items.append({"product_id": pid, "quantity": qty, "unit_price": price})

        ok, msg, pur_id = create_purchase(
            supplier_id, items, notes, session.get("user_id"), session.get("username")
        )
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("purchases"))

    purchase_list = get_all_purchases()
    supplier_list = get_all_suppliers()
    product_list = get_all_products()
    return render_template(
        "purchases.html",
        purchases=purchase_list,
        suppliers=supplier_list,
        products=product_list,
    )


@app.route("/purchases/invoice/<int:purchase_id>")
@login_required
def purchase_invoice(purchase_id):
    purchase, items = get_purchase_by_id(purchase_id)
    if not purchase:
        flash("Purchase invoice not found.", "danger")
        return redirect(url_for("purchases"))
    return render_template("invoice.html", mode="purchase", doc=purchase, items=items)


# ---------------------------------------------------------
# Sales Management
# ---------------------------------------------------------
@app.route("/sales", methods=["GET", "POST"])
@login_required
def sales():
    if request.method == "POST":
        customer_name = request.form.get("customer_name", "Walk-in Customer")
        customer_phone = request.form.get("customer_phone", "")
        discount_percent = request.form.get("discount_percent", 0)
        tax_percent = request.form.get("tax_percent", 0)
        payment_method = request.form.get("payment_method", "Cash")
        notes = request.form.get("notes", "")

        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")
        unit_prices = request.form.getlist("unit_price[]")

        items = []
        for pid, qty, price in zip(product_ids, quantities, unit_prices):
            if pid and qty:
                items.append({"product_id": pid, "quantity": qty, "unit_price": price})

        ok, msg, sale_id = create_sale(
            customer_name,
            customer_phone,
            items,
            discount_percent,
            tax_percent,
            payment_method,
            notes,
            session.get("user_id"),
            session.get("username"),
        )
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("sales"))

    sales_list = get_all_sales()
    product_list = get_all_products()
    return render_template("sales.html", sales=sales_list, products=product_list)


@app.route("/sales/invoice/<int:sale_id>")
@login_required
def sale_invoice(sale_id):
    sale, items = get_sale_by_id(sale_id)
    if not sale:
        flash("Sales invoice not found.", "danger")
        return redirect(url_for("sales"))
    return render_template("invoice.html", mode="sale", doc=sale, items=items)


# ---------------------------------------------------------
# Stock Management
# ---------------------------------------------------------
@app.route("/stock", methods=["GET", "POST"])
@login_required
def stock():
    if request.method == "POST":
        product_id = request.form.get("product_id")
        adjustment_type = request.form.get("adjustment_type")
        quantity = request.form.get("quantity")
        reason = request.form.get("reason", "")
        ok, msg = adjust_stock(
            product_id,
            adjustment_type,
            quantity,
            reason,
            session.get("user_id"),
            session.get("username"),
        )
        flash(msg, "success" if ok else "danger")
        return redirect(url_for("stock"))

    products_list = get_all_products()
    out_of_stock, low_stock = get_stock_alerts()
    movements = get_stock_movements()
    expiring = get_expiring_products(load_settings().get("expiry_warning_days", 30))
    return render_template(
        "stock.html",
        products=products_list,
        out_of_stock=out_of_stock,
        low_stock=low_stock,
        movements=movements,
        expiring=expiring,
    )


# ---------------------------------------------------------
# Reports & Analytics
# ---------------------------------------------------------
@app.route("/reports")
@login_required
def reports():
    period = request.args.get("period", "monthly")
    sales_summary = get_sales_report(period)
    valuation_rows, valuation_summary = get_inventory_valuation()
    supplier_report = get_supplier_purchase_report()
    best_sellers = get_best_selling_products()
    out_of_stock, low_stock = get_stock_alerts()
    purchases_list = get_all_purchases()
    forecast = get_sales_forecast(3)

    return render_template(
        "reports.html",
        period=period,
        sales_summary=sales_summary,
        valuation_rows=valuation_rows,
        valuation_summary=valuation_summary,
        supplier_report=supplier_report,
        best_sellers=best_sellers,
        low_stock=out_of_stock + low_stock,
        purchases_list=purchases_list,
        forecast=forecast,
    )


@app.route("/reports/export/<report_type>")
@login_required
def export_report(report_type):
    uname = session.get("username", "User")
    if report_type == "products":
        path, fname = export_products_csv(uname)
    elif report_type == "sales":
        path, fname = export_sales_csv(uname)
    elif report_type == "purchases":
        path, fname = export_purchases_csv(uname)
    elif report_type == "stock":
        path, fname = export_stock_csv(uname)
    elif report_type == "valuation":
        rows, _ = get_inventory_valuation()
        headers = ["product_code", "name", "category_name", "quantity", "purchase_price", "selling_price", "cost_value", "retail_value", "potential_profit"]
        data = [[r[h] for h in headers] for r in rows]
        path, fname = export_csv_file("inventory_valuation", headers, data)
    elif report_type == "best_sellers":
        rows = get_best_selling_products()
        headers = ["product_code", "name", "category_name", "total_units_sold", "total_revenue", "current_stock"]
        data = [[r[h] for h in headers] for r in rows]
        path, fname = export_csv_file("best_selling_products", headers, data)
    else:
        flash("Unknown report type.", "danger")
        return redirect(url_for("reports"))
    return send_file(path, as_attachment=True, download_name=fname)


# ---------------------------------------------------------
# File Management (CSV, JSON, TXT Logs, DB Backup/Restore)
# ---------------------------------------------------------
@app.route("/files", methods=["GET", "POST"])
@login_required
def file_management():
    if request.method == "POST":
        action = request.form.get("action")
        uname = session.get("username", "User")

        if action == "import_csv":
            file = request.files.get("csv_file")
            if not file or file.filename == "":
                flash("Please select a CSV file to upload.", "warning")
            elif not allowed_file(file.filename, ALLOWED_CSV_EXTENSIONS):
                flash("Only .csv files are allowed.", "danger")
            else:
                skip_dup = request.form.get("skip_duplicates") == "on"
                result = import_products_csv(file.stream, uname, skip_dup)
                msg = f"CSV Import: {result['inserted']} inserted, {result['skipped']} skipped."
                flash(msg, "success" if result["inserted"] > 0 else "info")
                for err in result["errors"][:5]:
                    flash(err, "warning")

        elif action == "import_json":
            file = request.files.get("json_file")
            if not file or file.filename == "":
                flash("Please select a JSON file.", "warning")
            elif not allowed_file(file.filename, ALLOWED_JSON_EXTENSIONS):
                flash("Only .json files are allowed.", "danger")
            else:
                ok, msg = import_json_bundle(file.stream, uname)
                flash(msg, "success" if ok else "danger")

        elif action == "restore_db":
            if session.get("role") != "admin":
                flash("Only administrators can restore the database.", "danger")
                return redirect(url_for("file_management"))
            file = request.files.get("db_file")
            if not file or file.filename == "":
                flash("Please select a SQLite .db backup file.", "warning")
            elif not allowed_file(file.filename, ALLOWED_DB_EXTENSIONS):
                flash("Only .db / .sqlite files are allowed.", "danger")
            else:
                ok, msg = restore_database(file, uname)
                flash(msg, "success" if ok else "danger")

        elif action == "clear_logs":
            if session.get("role") != "admin":
                flash("Only administrators can clear logs.", "danger")
            else:
                clear_logs(uname)
                flash("Activity logs cleared.", "info")

        return redirect(url_for("file_management"))

    logs = read_logs(200)
    managed_files = list_managed_files()
    return render_template("file_management.html", logs=logs, managed_files=managed_files)


@app.route("/files/export_json")
@login_required
def export_json():
    include_inv = request.args.get("include_inventory", "1") == "1"
    path, fname = export_json_bundle(include_inv, session.get("username"))
    return send_file(path, as_attachment=True, download_name=fname)


@app.route("/files/backup_db")
@admin_required
def backup_db():
    path, fname = backup_database(session.get("username"))
    return send_file(path, as_attachment=True, download_name=fname)


@app.route("/files/download/<folder>/<path:filename>")
@login_required
def download_managed_file(folder, filename):
    safe_name = secure_filename(filename)
    folder_map = {
        "exports": EXPORT_FOLDER,
        "invoices": INVOICE_FOLDER,
        "backups": BACKUP_FOLDER,
    }
    target_dir = folder_map.get(folder)
    if not target_dir:
        flash("Invalid folder.", "danger")
        return redirect(url_for("file_management"))
    if folder == "backups" and session.get("role") != "admin":
        flash("Admin access required to download backups.", "danger")
        return redirect(url_for("file_management"))
    return send_from_directory(target_dir, safe_name, as_attachment=True)


# ---------------------------------------------------------
# User Management (Admin Only) & Settings
# ---------------------------------------------------------
@app.route("/users", methods=["GET", "POST"])
@admin_required
def users():
    if request.method == "POST":
        action = request.form.get("action")
        actor = session.get("username", "Admin")
        if action == "create":
            ok, msg = create_user(
                request.form.get("username"),
                request.form.get("full_name"),
                request.form.get("email"),
                request.form.get("password"),
                request.form.get("role", "staff"),
                actor,
            )
            flash(msg, "success" if ok else "danger")
        elif action == "toggle":
            ok, msg = toggle_user_status(request.form.get("user_id"), session.get("user_id"), actor)
            flash(msg, "success" if ok else "danger")
        elif action == "delete":
            ok, msg = delete_user(request.form.get("user_id"), session.get("user_id"), actor)
            flash(msg, "success" if ok else "danger")
        return redirect(url_for("users"))

    user_list = get_all_users()
    return render_template("users.html", users=user_list)


@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        form_type = request.form.get("form_type")
        if form_type == "password":
            ok, msg = change_user_password(
                session.get("user_id"),
                request.form.get("current_password", ""),
                request.form.get("new_password", ""),
                session.get("username"),
            )
            flash(msg, "success" if ok else "danger")
        elif form_type == "general":
            if session.get("role") != "admin":
                flash("Only administrators can update system settings.", "danger")
                return redirect(url_for("settings"))
            current = load_settings()
            current.update({
                "business_name": request.form.get("business_name", current["business_name"]).strip(),
                "business_tagline": request.form.get("business_tagline", current["business_tagline"]).strip(),
                "business_address": request.form.get("business_address", current["business_address"]).strip(),
                "business_phone": request.form.get("business_phone", current["business_phone"]).strip(),
                "business_email": request.form.get("business_email", current["business_email"]).strip(),
                "currency_symbol": request.form.get("currency_symbol", "$").strip() or "$",
                "default_tax_rate": float(request.form.get("default_tax_rate", 8.0) or 0),
                "low_stock_default": int(request.form.get("low_stock_default", 10) or 10),
                "expiry_warning_days": int(request.form.get("expiry_warning_days", 30) or 30),
            })
            save_settings(current)
            log_activity("INFO", "Updated system settings.", session.get("username"))
            flash("System settings saved successfully.", "success")
        return redirect(url_for("settings"))

    return render_template("settings.html")


@app.errorhandler(404)
def page_not_found(e):
    return render_template("base.html", error_page={"code": 404, "title": "Page Not Found", "message": "The requested page could not be found."}), 404


@app.errorhandler(500)
def internal_error(e):
    log_activity("ERROR", f"Internal server error: {e}", session.get("username", "System"))
    return render_template("base.html", error_page={"code": 500, "title": "Server Error", "message": "An unexpected error occurred."}), 500


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
