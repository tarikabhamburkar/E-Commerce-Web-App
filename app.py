from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3

app = Flask(__name__)
app.secret_key = 'ecommerce_secret_key'
DATABASE = 'ecommerce.db'


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    conn = get_db_connection()

    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')

    columns = [
        row['name']
        for row in conn.execute("PRAGMA table_info(users)").fetchall()
    ]
    if 'role' not in columns:
        conn.execute(
            "ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'"
        )

    conn.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            customer_name TEXT NOT NULL,
            address TEXT NOT NULL,
            phone TEXT NOT NULL,
            items TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT DEFAULT 'Pending'
        )
    ''')

    conn.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            image TEXT NOT NULL
        )
    ''')

    product_count = conn.execute(
        'SELECT COUNT(*) FROM products'
    ).fetchone()[0]

    if product_count == 0:
        sample_products = [
            ('Sports Shoes', 1499, 'https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=500'),
            ('Headphones', 999, 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=500'),
            ('Smart Watch', 2499, 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=500'),
            ('Camera', 4999, 'https://images.unsplash.com/photo-1526170375885-4d8ecf77b99f?w=500')
        ]
        conn.executemany(
            'INSERT INTO products (name, price, image) VALUES (?, ?, ?)',
            sample_products
        )

    conn.commit()
    conn.close()


def get_all_products():
    conn = get_db_connection()
    rows = conn.execute(
        'SELECT * FROM products ORDER BY id DESC'
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_product_by_id(product_id):
    conn = get_db_connection()
    row = conn.execute(
        'SELECT * FROM products WHERE id = ?', (product_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            flash('Please login first!')
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Access denied! Admin only.')
            return redirect(url_for('home'))
        return function(*args, **kwargs)
    return wrapper


@app.route('/')
def home():
    return render_template('index.html', products=get_all_products())


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        email = request.form['email'].strip()
        password = request.form['password']

        if not username or not email or not password:
            flash('Please fill all the fields!')
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)
        conn = get_db_connection()
        try:
            conn.execute(
                'INSERT INTO users (username, email, password) VALUES (?, ?, ?)',
                (username, email, hashed_password)
            )
            conn.commit()
            flash('Registration successful! Please login.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Email already registered!')
        finally:
            conn.close()
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip()
        password = request.form['password']
        conn = get_db_connection()
        user = conn.execute(
            'SELECT * FROM users WHERE email = ?', (email,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('Login successful!')
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('home'))

        flash('Invalid email or password!')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('You have logged out successfully!')
    return redirect(url_for('home'))


@app.route('/add_to_cart/<int:product_id>')
def add_to_cart(product_id):
    selected_product = get_product_by_id(product_id)
    if selected_product is None:
        flash('Product not found!')
        return redirect(url_for('home'))

    cart_items = session.get('cart', [])
    found = False
    for item in cart_items:
        if item['id'] == product_id:
            item['quantity'] += 1
            found = True
            break

    if not found:
        cart_items.append({
            'id': selected_product['id'],
            'name': selected_product['name'],
            'price': selected_product['price'],
            'quantity': 1
        })

    session['cart'] = cart_items
    session.modified = True
    flash('Product added to cart!')
    return redirect(url_for('cart'))


@app.route('/cart')
def cart():
    cart_items = session.get('cart', [])
    total = sum(item['price'] * item['quantity'] for item in cart_items)
    return render_template('cart.html', cart_items=cart_items, total=total)


@app.route('/remove_from_cart/<int:product_id>')
def remove_from_cart(product_id):
    cart_items = session.get('cart', [])
    session['cart'] = [
        item for item in cart_items if item['id'] != product_id
    ]
    session.modified = True
    flash('Product removed from cart!')
    return redirect(url_for('cart'))


@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    if not session.get('cart'):
        flash('Your cart is empty!')
        return redirect(url_for('home'))

    cart_items = session.get('cart', [])
    total = sum(item['price'] * item['quantity'] for item in cart_items)

    if request.method == 'POST':
        if not session.get('user_id'):
            flash('Please login before placing your order!')
            return redirect(url_for('login'))

        customer_name = request.form['customer_name'].strip()
        address = request.form['address'].strip()
        phone = request.form['phone'].strip()

        if not customer_name or not address or not phone:
            flash('Please fill all delivery details!')
            return redirect(url_for('checkout'))
        if not phone.isdigit() or len(phone) != 10:
            flash('Please enter a valid 10-digit phone number!')
            return redirect(url_for('checkout'))

        conn = get_db_connection()
        try:
            conn.execute('''
                INSERT INTO orders
                (user_id, customer_name, address, phone, items, total)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                session['user_id'], customer_name, address, phone,
                ', '.join(
                    f"{item['name']} x {item['quantity']}"
                    for item in cart_items
                ),
                total
            ))
            conn.commit()
        finally:
            conn.close()

        session['cart'] = []
        flash('Your order has been placed successfully!')
        return redirect(url_for('home'))

    return render_template(
        'checkout.html', cart_items=cart_items, total=total
    )


@app.route('/admin')
@admin_required
def admin_dashboard():
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT orders.*, users.username, users.email
        FROM orders
        JOIN users ON orders.user_id = users.id
        ORDER BY orders.id DESC
    ''').fetchall()
    conn.close()
    return render_template('admin.html', orders=orders)


@app.route('/admin/update_order/<int:order_id>', methods=['POST'])
@admin_required
def update_order(order_id):
    status = request.form.get('status')
    allowed_statuses = [
        'Pending', 'Processing', 'Shipped', 'Delivered', 'Cancelled'
    ]
    if status not in allowed_statuses:
        flash('Invalid order status!')
        return redirect(url_for('admin_dashboard'))

    conn = get_db_connection()
    conn.execute(
        'UPDATE orders SET status = ? WHERE id = ?', (status, order_id)
    )
    conn.commit()
    conn.close()
    flash('Order status updated successfully!')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/products')
@admin_required
def admin_products():
    return render_template(
        'admin_products.html', products=get_all_products()
    )


@app.route('/admin/products/add', methods=['GET', 'POST'])
@admin_required
def add_product():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        image = request.form.get('image', '').strip()
        price_text = request.form.get('price', '').strip()

        if not name or not image or not price_text:
            flash('Please fill all product fields!')
            return redirect(url_for('add_product'))

        try:
            price = float(price_text)
            if price <= 0:
                raise ValueError
        except ValueError:
            flash('Please enter a valid price greater than zero!')
            return redirect(url_for('add_product'))

        conn = get_db_connection()
        conn.execute(
            'INSERT INTO products (name, price, image) VALUES (?, ?, ?)',
            (name, price, image)
        )
        conn.commit()
        conn.close()
        flash('Product added successfully!')
        return redirect(url_for('admin_products'))

    return render_template('add_product.html')


@app.route('/admin/products/edit/<int:product_id>', methods=['GET', 'POST'])
@admin_required
def edit_product(product_id):
    product = get_product_by_id(product_id)
    if product is None:
        flash('Product not found!')
        return redirect(url_for('admin_products'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        image = request.form.get('image', '').strip()
        price_text = request.form.get('price', '').strip()

        if not name or not image or not price_text:
            flash('Please fill all product fields!')
            return redirect(url_for('edit_product', product_id=product_id))

        try:
            price = float(price_text)
            if price <= 0:
                raise ValueError
        except ValueError:
            flash('Please enter a valid price greater than zero!')
            return redirect(url_for('edit_product', product_id=product_id))

        conn = get_db_connection()
        conn.execute('''
            UPDATE products
            SET name = ?, price = ?, image = ?
            WHERE id = ?
        ''', (name, price, image, product_id))
        conn.commit()
        conn.close()
        flash('Product updated successfully!')
        return redirect(url_for('admin_products'))

    return render_template('edit_product.html', product=product)


@app.route('/admin/products/delete/<int:product_id>', methods=['POST'])
@admin_required
def delete_product(product_id):
    conn = get_db_connection()
    product = conn.execute(
        'SELECT id FROM products WHERE id = ?', (product_id,)
    ).fetchone()

    if product is None:
        conn.close()
        flash('Product not found!')
        return redirect(url_for('admin_products'))

    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()

    cart_items = session.get('cart', [])
    session['cart'] = [
        item for item in cart_items if item['id'] != product_id
    ]
    session.modified = True

    flash('Product deleted successfully!')
    return redirect(url_for('admin_products'))


if __name__ == '__main__':
    create_tables()
    app.run(debug=True)
