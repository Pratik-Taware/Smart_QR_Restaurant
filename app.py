import os, io
from decimal import Decimal, InvalidOperation
import qrcode
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, abort
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy import func
from config import Config
from extensions import db, login_manager
from models import Admin, Category, MenuItem, RestaurantTable, Order, OrderItem

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
login_manager.init_app(app)
STATUSES = ["Received", "Preparing", "Ready", "Served", "Cancelled"]

@app.context_processor
def helpers():
    return {"money": lambda n: f"₹{Decimal(n):.2f}", "statuses": STATUSES}

@app.route("/")
def home():
    return render_template("index.html", foods=MenuItem.query.filter_by(available=True).limit(6).all())

@app.route("/menu")
def menu():
    number = request.args.get("table", "1")
    table = RestaurantTable.query.filter_by(table_number=number, active=True).first()
    if not table:
        flash("Invalid or inactive table QR. Please contact staff.", "warning")
        return redirect(url_for("home"))
    category = request.args.get("category", type=int)
    q = MenuItem.query.filter_by(available=True)
    if category: q = q.filter_by(category_id=category)
    return render_template("menu.html", foods=q.order_by(MenuItem.name).all(),
                           categories=Category.query.all(), table=table)

@app.post("/cart/add/<int:item_id>")
def add(item_id):
    item = db.session.get(MenuItem, item_id)
    if not item or not item.available: abort(404)
    number = request.form.get("table", "1")
    if not RestaurantTable.query.filter_by(table_number=number, active=True).first(): abort(400)
    cart = session.get("cart", {})
    cart[str(item_id)] = min(int(cart.get(str(item_id), 0)) + 1, 20)
    session["cart"], session["table"] = cart, number
    flash("Added to cart.", "success")
    return redirect(url_for("menu", table=number))

@app.route("/cart")
def cart():
    rows, total = [], Decimal("0")
    for key, qty in session.get("cart", {}).items():
        item = db.session.get(MenuItem, int(key))
        if item and item.available:
            sub = item.price * int(qty)
            rows.append({"item": item, "qty": int(qty), "subtotal": sub})
            total += sub
    return render_template("cart.html", rows=rows, total=total, table=session.get("table", "1"))

@app.post("/cart/update")
def update_cart():
    cart = session.get("cart", {})
    for key in list(cart):
        try:
            qty = int(request.form.get("q"+key, cart[key]))
            if qty <= 0: cart.pop(key, None)
            else: cart[key] = min(qty, 20)
        except ValueError: pass
    session["cart"] = cart
    return redirect(url_for("cart"))

@app.post("/checkout")
def checkout():
    cart = session.get("cart", {})
    table = RestaurantTable.query.filter_by(table_number=session.get("table", "1"), active=True).first()
    if not cart or not table:
        flash("Cart is empty or table is invalid.", "warning")
        return redirect(url_for("cart"))
    total, chosen = Decimal("0"), []
    for key, qty in cart.items():
        item = db.session.get(MenuItem, int(key))
        if item and item.available:
            total += item.price * int(qty)
            chosen.append((item, int(qty)))
    if not chosen: return redirect(url_for("menu", table=table.table_number))
    order = Order(table=table, customer_name=request.form.get("customer_name", "Guest")[:100] or "Guest", total=total)
    db.session.add(order); db.session.flush()
    for item, qty in chosen:
        db.session.add(OrderItem(order_id=order.id, menu_item_id=item.id, item_name=item.name, quantity=qty, unit_price=item.price))
    db.session.commit()
    session["cart"] = {}
    return redirect(url_for("confirmation", order_id=order.id))

@app.route("/order/<int:order_id>")
def confirmation(order_id):
    order = db.session.get(Order, order_id)
    if not order: abort(404)
    return render_template("confirmation.html", order=order)

@app.route("/track/<int:order_id>")
def track(order_id):
    order = db.session.get(Order, order_id)
    if not order: abort(404)
    return render_template("track.html", order=order)

@app.route("/admin/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        user = Admin.query.filter_by(username=request.form.get("username","")).first()
        if user and user.check_password(request.form.get("password","")):
            login_user(user); return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")

@app.route("/admin/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))

@app.route("/admin")
@login_required
def dashboard():
    count = Order.query.count()
    active = Order.query.filter(Order.status.in_(["Received","Preparing"])).count()
    sales = db.session.query(func.coalesce(func.sum(Order.total),0)).filter(Order.status != "Cancelled").scalar()
    recent = Order.query.order_by(Order.created_at.desc()).limit(10).all()
    return render_template("dashboard.html", count=count, active=active, sales=sales, recent=recent)

@app.route("/admin/menu", methods=["GET","POST"])
@login_required
def manage_menu():
    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            price = Decimal(request.form["price"])
            cat = int(request.form["category_id"])
            if not name or price <= 0 or not db.session.get(Category, cat): raise ValueError()
        except (ValueError, InvalidOperation, KeyError):
            flash("Enter valid item details.", "danger"); return redirect(url_for("manage_menu"))
        db.session.add(MenuItem(name=name, description=request.form.get("description",""),
            price=price, category_id=cat, image_url=request.form.get("image_url","")))
        db.session.commit(); flash("Food item added.", "success")
        return redirect(url_for("manage_menu"))
    return render_template("manage_menu.html", foods=MenuItem.query.all(), categories=Category.query.all())

@app.post("/admin/menu/<int:item_id>/toggle")
@login_required
def toggle_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if not item: abort(404)
    item.available = not item.available
    db.session.commit()
    return redirect(url_for("manage_menu"))

@app.post("/admin/menu/<int:item_id>/delete")
@login_required
def delete_item(item_id):
    item = db.session.get(MenuItem, item_id)
    if not item: abort(404)
    if OrderItem.query.filter_by(menu_item_id=item.id).first():
        item.available = False
        flash("Item has order history, so it was hidden instead of deleted.", "warning")
    else:
        db.session.delete(item); flash("Item deleted.", "success")
    db.session.commit()
    return redirect(url_for("manage_menu"))

@app.route("/admin/categories", methods=["GET","POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name","").strip()
        if name and not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name)); db.session.commit()
        return redirect(url_for("categories"))
    return render_template("categories.html", categories=Category.query.all())

@app.route("/admin/tables", methods=["GET","POST"])
@login_required
def tables():
    if request.method == "POST":
        number = request.form.get("table_number","").strip()
        if number and not RestaurantTable.query.filter_by(table_number=number).first():
            db.session.add(RestaurantTable(table_number=number)); db.session.commit()
        else: flash("Table number already exists or is empty.", "warning")
        return redirect(url_for("tables"))
    return render_template("tables.html", tables=RestaurantTable.query.all())

@app.route("/admin/qr/<int:table_id>")
@login_required
def qr(table_id):
    table = db.session.get(RestaurantTable, table_id)
    if not table: abort(404)
    url = url_for("menu", table=table.table_number, _external=True)
    image = qrcode.make(url); output = io.BytesIO(); image.save(output, "PNG"); output.seek(0)
    return send_file(output, mimetype="image/png", download_name=f"table_{table.table_number}.png")

@app.route("/admin/orders")
@login_required
def orders():
    return render_template("orders.html", orders=Order.query.order_by(Order.created_at.desc()).all())

@app.post("/admin/orders/<int:order_id>/status")
@login_required
def set_status(order_id):
    order = db.session.get(Order, order_id)
    status = request.form.get("status")
    if not order or status not in STATUSES: abort(400)
    order.status = status; db.session.commit()
    return redirect(request.referrer or url_for("orders"))

@app.post("/admin/orders/<int:order_id>/paid")
@login_required
def paid(order_id):
    order = db.session.get(Order, order_id)
    if not order: abort(404)
    order.payment_status = "Paid"; order.payment_method = request.form.get("method","Cash")
    db.session.commit()
    return redirect(request.referrer or url_for("orders"))

@app.route("/kitchen")
@login_required
def kitchen():
    queue = Order.query.filter(Order.status.in_(["Received","Preparing"])).order_by(Order.created_at.asc()).all()
    return render_template("kitchen.html", queue=queue)

@app.route("/admin/bill/<int:order_id>")
@login_required
def bill(order_id):
    order = db.session.get(Order, order_id)
    if not order: abort(404)
    return render_template("bill.html", order=order)

@app.cli.command("init-db")
def init_db():
    db.create_all()
    if not Admin.query.filter_by(username="admin").first():
        a = Admin(username="admin"); a.set_password("admin123"); db.session.add(a)
    if Category.query.count() == 0:
        cats = [Category(name=x) for x in ["Starters","Main Course","Pizza","Beverages","Desserts"]]
        db.session.add_all(cats); db.session.flush()
        samples = [
            ("Paneer Tikka","Grilled paneer with Indian spices.",219,"Starters","https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?w=700"),
            ("Veg Spring Rolls","Crispy rolls served with dip.",149,"Starters","https://images.unsplash.com/photo-1604908176997-125f25cc6f3d?w=700"),
            ("Veg Biryani","Aromatic rice with vegetables.",199,"Main Course","https://images.unsplash.com/photo-1563379091339-03246963d96c?w=700"),
            ("Margherita Pizza","Classic cheese and tomato pizza.",249,"Pizza","https://images.unsplash.com/photo-157 pizza?w=700".replace(" ","")),
            ("Cold Coffee","Chilled creamy coffee.",119,"Beverages","https://images.unsplash.com/photo-1461023058943-07fcbe16d735?w=700"),
            ("Chocolate Brownie","Rich chocolate dessert.",99,"Desserts","https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=700")]
        for n,d,p,c,img in samples:
            db.session.add(MenuItem(name=n, description=d, price=p, category_id=Category.query.filter_by(name=c).first().id, image_url=img))
    if RestaurantTable.query.count() == 0:
        db.session.add_all([RestaurantTable(table_number=str(i)) for i in range(1,11)])
    db.session.commit()
    print("Database ready. Demo admin: admin / admin123")

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.getenv("FLASK_DEBUG","1")=="1")
