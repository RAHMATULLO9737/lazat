import os, hmac, secrets, time, json, threading, urllib.request
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Header, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from database import connect, init_db
from schemas import ProductIn, CheckoutIn, CartItemIn, PromoIn

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / 'env' / '.env')
ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', 'admin')
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'Lezzat2026!')
BOT_TOKEN = os.getenv('BOT_TOKEN', '').strip()
ADMIN_IDS = {int(x) for x in ','.join([os.getenv('ADMIN_ID', ''), os.getenv('ADMIN_IDS', '')]).split(',') if x.strip().isdigit() and int(x) > 0}
CORS_ORIGINS = [o.strip() for o in os.getenv('CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',') if o.strip()]
CATEGORIES = {'burger':'Burgerlar','lavash':'Lavashlar','pizza':'Pizzalar','hotdog':'Hot-doglar','snacks':'Gazaklar','drinks':'Ichimliklar','desserts':'Desertlar','combo':'Combo'}
STATUSES = ['Yangi','Qabul qilindi','Tayyorlanmoqda','Yetkazilmoqda','Yetkazildi','Bekor qilindi']
SESSIONS = {}   # token -> expiry (admin sessiyalari, 12 soat)

app = FastAPI(title='Lezzat API', version='5.0.0', description='Lezzat fast-food buyurtma tizimi')
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_origin_regex=r'https://([a-z0-9-]+\.)*(netlify\.app|onrender\.com|vercel\.app)', allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

@app.on_event('startup')
def startup(): init_db()

def admin_guard(x_admin_key: str = Header(default='')):
    exp = SESSIONS.get(x_admin_key)
    if not exp or exp < time.time():
        SESSIONS.pop(x_admin_key, None)
        raise HTTPException(401, 'Sessiya tugagan. Qayta kiring.')

def effective(p): return p['price'] * (100 - p['discount']) // 100
def money(n): return f"{int(n):,}".replace(',', ' ') + " so'm"

def notify_admins(order_id: int):
    """Yangi buyurtma haqida adminlarga Telegram xabari (BOT_TOKEN va ADMIN_ID bo'lsa)."""
    if not BOT_TOKEN or not ADMIN_IDS: return
    with connect() as con:
        o = con.execute('SELECT * FROM orders WHERE id=?', (order_id,)).fetchone()
        items = con.execute('SELECT name,quantity,unit_price FROM order_items WHERE order_id=?', (order_id,)).fetchall()
    if not o: return
    lines = '\n'.join(f"• {i['name']} × {i['quantity']} — {money(i['unit_price']*i['quantity'])}" for i in items)
    text = (f"🆕 <b>Yangi buyurtma #{o['id']}</b> ({o['source']})\n\n👤 {o['customer_name']}\n📞 {o['phone']}\n📍 {o['address']}\n"
            + (f"📝 {o['note']}\n" if o['note'] else '') + f"\n{lines}\n\n💳 {o['payment']}\n💰 <b>Jami: {money(o['total'])}</b>")
    for aid in ADMIN_IDS:
        try:
            req = urllib.request.Request(f'https://api.telegram.org/bot{BOT_TOKEN}/sendMessage', data=json.dumps({'chat_id': aid, 'text': text, 'parse_mode': 'HTML'}).encode(), headers={'Content-Type': 'application/json'})
            urllib.request.urlopen(req, timeout=8).read()
        except Exception as e: print('Telegram xabari yuborilmadi:', aid, e)

@app.get('/')
def home(): return {'status': 'success', 'project': 'Lezzat', 'version': '5.0.0'}

@app.post('/api/admin/login')
def admin_login(data: dict):
    u, p = str(data.get('username', '')).strip(), str(data.get('password', ''))
    if not (hmac.compare_digest(u, ADMIN_USERNAME) and hmac.compare_digest(p, ADMIN_PASSWORD)):
        time.sleep(0.6); raise HTTPException(401, 'Login yoki parol xato.')
    for t in [t for t, e in SESSIONS.items() if e < time.time()]: SESSIONS.pop(t, None)
    token = secrets.token_urlsafe(32); SESSIONS[token] = time.time() + 12 * 3600
    return {'ok': True, 'token': token, 'username': ADMIN_USERNAME}

@app.get('/api/categories')
def categories(): return [{'key': k, 'name': v} for k, v in CATEGORIES.items()]

@app.get('/api/products')
def products(category: Optional[str] = None, q: Optional[str] = None, discount: bool = False):
    sql, args = 'SELECT * FROM products WHERE available=1', []
    if category: sql += ' AND category=?'; args.append(category)
    if q: sql += ' AND (lower(name) LIKE ? OR lower(description) LIKE ?)'; args += ['%' + q.lower() + '%'] * 2
    if discount: sql += ' AND discount>0'
    with connect() as con: rows = [dict(x) for x in con.execute(sql + ' ORDER BY id', args).fetchall()]
    for p in rows: p['final_price'] = effective(p)
    return {'total': len(rows), 'products': rows}

@app.get('/api/products/{pid}')
def product(pid: int):
    with connect() as con: r = con.execute('SELECT * FROM products WHERE id=?', (pid,)).fetchone()
    if not r: raise HTTPException(404, 'Mahsulot topilmadi')
    p = dict(r); p['final_price'] = effective(p); return p

@app.get('/api/promo/{code}')
def check_promo(code: str):
    with connect() as con: r = con.execute('SELECT percent FROM promos WHERE code=? AND active=1', (code.upper(),)).fetchone()
    if not r: raise HTTPException(404, 'Promo-kod topilmadi')
    return {'code': code.upper(), 'percent': r['percent']}

# ---------- ADMIN: mahsulotlar ----------
def _check_cat(c):
    if c not in CATEGORIES: raise HTTPException(400, 'Kategoriya noto‘g‘ri')

@app.get('/api/admin/products', dependencies=[Depends(admin_guard)])
def admin_products():
    with connect() as con: return {'products': [dict(r) for r in con.execute('SELECT * FROM products ORDER BY id DESC').fetchall()]}

@app.post('/api/admin/products', dependencies=[Depends(admin_guard)])
def add_product(d: ProductIn):
    _check_cat(d.category)
    with connect() as con:
        cur = con.execute('INSERT INTO products(name,description,price,category,stock,discount,image,available) VALUES(?,?,?,?,?,?,?,?)', (d.name, d.description, d.price, d.category, d.stock, d.discount, d.image, int(d.available)))
    return {'ok': True, 'id': cur.lastrowid}

@app.put('/api/admin/products/{pid}', dependencies=[Depends(admin_guard)])
def update_product(pid: int, d: ProductIn):
    _check_cat(d.category)
    with connect() as con:
        cur = con.execute('UPDATE products SET name=?,description=?,price=?,category=?,stock=?,discount=?,image=?,available=? WHERE id=?', (d.name, d.description, d.price, d.category, d.stock, d.discount, d.image, int(d.available), pid))
        if not cur.rowcount: raise HTTPException(404, 'Mahsulot topilmadi')
    return {'ok': True}

@app.delete('/api/admin/products/{pid}', dependencies=[Depends(admin_guard)])
def delete_product(pid: int):
    with connect() as con:
        con.execute('DELETE FROM cart WHERE product_id=?', (pid,)); con.execute('DELETE FROM favorites WHERE product_id=?', (pid,))
        con.execute('UPDATE order_items SET product_id=NULL WHERE product_id=?', (pid,))
        if not con.execute('DELETE FROM products WHERE id=?', (pid,)).rowcount: raise HTTPException(404, 'Mahsulot topilmadi')
    return {'ok': True}

# ---------- ADMIN: buyurtmalar ----------
@app.get('/api/admin/orders', dependencies=[Depends(admin_guard)])
def admin_orders(status: Optional[str] = None, q: Optional[str] = None, limit: int = 300):
    sql, args = 'SELECT * FROM orders WHERE 1=1', []
    if status: sql += ' AND status=?'; args.append(status)
    if q: sql += ' AND (customer_name LIKE ? OR phone LIKE ? OR CAST(id AS TEXT)=?)'; args += [f'%{q}%', f'%{q}%', q.lstrip('#')]
    with connect() as con:
        orders = [dict(r) for r in con.execute(sql + ' ORDER BY id DESC LIMIT ?', args + [min(limit, 500)]).fetchall()]
        for o in orders: o['items'] = [dict(x) for x in con.execute('SELECT * FROM order_items WHERE order_id=?', (o['id'],)).fetchall()]
    return {'orders': orders, 'new_count': sum(1 for o in orders if not o['seen'])}

@app.post('/api/admin/orders/{oid}/seen', dependencies=[Depends(admin_guard)])
def order_seen(oid: int):
    with connect() as con: con.execute('UPDATE orders SET seen=1 WHERE id=?', (oid,))
    return {'ok': True}

@app.post('/api/admin/orders/seen-all', dependencies=[Depends(admin_guard)])
def orders_seen_all():
    with connect() as con: con.execute('UPDATE orders SET seen=1')
    return {'ok': True}

@app.patch('/api/admin/orders/{oid}/status', dependencies=[Depends(admin_guard)])
def order_status(oid: int, status: str):
    if status not in STATUSES: raise HTTPException(400, 'Status noto‘g‘ri')
    with connect() as con:
        o = con.execute('SELECT status FROM orders WHERE id=?', (oid,)).fetchone()
        if not o: raise HTTPException(404, 'Buyurtma topilmadi')
        if o['status'] == 'Bekor qilindi' and status != o['status']: raise HTTPException(400, 'Bekor qilingan buyurtma qayta ochilmaydi')
        if status == 'Bekor qilindi' and o['status'] != status:
            for it in con.execute('SELECT product_id,quantity FROM order_items WHERE order_id=?', (oid,)).fetchall():
                if it['product_id']: con.execute('UPDATE products SET stock=stock+? WHERE id=?', (it['quantity'], it['product_id']))
        con.execute('UPDATE orders SET status=?, seen=1 WHERE id=?', (status, oid))
    return {'ok': True, 'status': status}

@app.get('/api/admin/stats', dependencies=[Depends(admin_guard)])
def stats():
    with connect() as con:
        one = lambda sql, a=(): con.execute(sql, a).fetchone()[0]
        daily = [dict(r) for r in con.execute("SELECT date(created_at) d, COUNT(*) orders, COALESCE(SUM(total),0) revenue FROM orders WHERE status!='Bekor qilindi' AND date(created_at)>=date('now','-6 day') GROUP BY d ORDER BY d").fetchall()]
        top = [dict(r) for r in con.execute("SELECT name, SUM(quantity) qty FROM order_items GROUP BY name ORDER BY qty DESC LIMIT 5").fetchall()]
        return {'users': one('SELECT COUNT(*) FROM users'), 'products': one('SELECT COUNT(*) FROM products'), 'orders': one('SELECT COUNT(*) FROM orders'),
                'revenue': one("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Bekor qilindi'"),
                'today_revenue': one("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Bekor qilindi' AND date(created_at)=date('now')"),
                'today_orders': one("SELECT COUNT(*) FROM orders WHERE date(created_at)=date('now')"),
                'pending': one("SELECT COUNT(*) FROM orders WHERE status NOT IN ('Yetkazildi','Bekor qilindi')"),
                'new_orders': one('SELECT COUNT(*) FROM orders WHERE seen=0'), 'low_stock': one('SELECT COUNT(*) FROM products WHERE stock<6'),
                'daily': daily, 'top': top}

@app.get('/api/admin/users', dependencies=[Depends(admin_guard)])
def users():
    with connect() as con:
        rows = [dict(r) for r in con.execute('SELECT u.id,u.telegram_id,u.name,u.phone,u.address,u.created_at,(SELECT COUNT(*) FROM orders o WHERE o.user_id=u.id) orders,(SELECT COALESCE(SUM(total),0) FROM orders o WHERE o.user_id=u.id AND o.status!="Bekor qilindi") spent FROM users u ORDER BY u.id DESC').fetchall()]
    return {'users': rows}

@app.get('/api/admin/promos', dependencies=[Depends(admin_guard)])
def promos():
    with connect() as con: return {'promos': [dict(r) for r in con.execute('SELECT * FROM promos ORDER BY percent DESC').fetchall()]}

@app.post('/api/admin/promos', dependencies=[Depends(admin_guard)])
def add_promo(d: PromoIn):
    with connect() as con: con.execute('INSERT OR REPLACE INTO promos(code,percent,active) VALUES(?,?,1)', (d.code.upper(), d.percent))
    return {'ok': True}

@app.patch('/api/admin/promos/{code}', dependencies=[Depends(admin_guard)])
def toggle_promo(code: str):
    with connect() as con: con.execute('UPDATE promos SET active=1-active WHERE code=?', (code.upper(),))
    return {'ok': True}

@app.delete('/api/admin/promos/{code}', dependencies=[Depends(admin_guard)])
def del_promo(code: str):
    with connect() as con: con.execute('DELETE FROM promos WHERE code=?', (code.upper(),))
    return {'ok': True}

# ---------- Telegram bot uchun savatcha (avvalgidek) ----------
def _user(con, tid, name='Mijoz'):
    u = con.execute('SELECT id FROM users WHERE telegram_id=?', (tid,)).fetchone()
    if not u:
        con.execute('INSERT INTO users(telegram_id,name) VALUES(?,?)', (tid, f'{name} {tid}')); u = con.execute('SELECT id FROM users WHERE telegram_id=?', (tid,)).fetchone()
    return u

@app.post('/api/cart/{telegram_id}/items')
def cart_add(telegram_id: int, d: CartItemIn):
    with connect() as con:
        u = _user(con, telegram_id)
        p = con.execute('SELECT stock,available FROM products WHERE id=?', (d.product_id,)).fetchone()
        if not p or not p['available']: raise HTTPException(404, 'Mahsulot mavjud emas')
        cur = con.execute('SELECT quantity FROM cart WHERE user_id=? AND product_id=?', (u['id'], d.product_id)).fetchone()
        qty = (cur['quantity'] if cur else 0) + d.quantity
        if qty > p['stock']: raise HTTPException(400, 'Omborda yetarli mahsulot yo‘q')
        con.execute('INSERT INTO cart(user_id,product_id,quantity) VALUES(?,?,?) ON CONFLICT(user_id,product_id) DO UPDATE SET quantity=excluded.quantity', (u['id'], d.product_id, qty))
    return {'ok': True}

@app.get('/api/cart/{telegram_id}')
def cart_get(telegram_id: int):
    with connect() as con:
        u = con.execute('SELECT id FROM users WHERE telegram_id=?', (telegram_id,)).fetchone()
        if not u: return {'items': [], 'total': 0}
        rows = [dict(r) for r in con.execute('SELECT c.product_id,c.quantity,p.name,p.price,p.discount,p.stock FROM cart c JOIN products p ON p.id=c.product_id WHERE c.user_id=?', (u['id'],)).fetchall()]
    for r in rows: r['unit_price'] = effective(r); r['line_total'] = r['unit_price'] * r['quantity']
    return {'items': rows, 'total': sum(r['line_total'] for r in rows)}

@app.delete('/api/cart/{telegram_id}/items/{pid}')
def cart_remove(telegram_id: int, pid: int):
    with connect() as con:
        u = con.execute('SELECT id FROM users WHERE telegram_id=?', (telegram_id,)).fetchone()
        if u: con.execute('DELETE FROM cart WHERE user_id=? AND product_id=?', (u['id'], pid))
    return {'ok': True}

# ---------- Buyurtma berish (sayt va API) ----------
@app.post('/api/orders/{customer_id}')
def create_order(customer_id: int, d: CheckoutIn, bg: BackgroundTasks):
    if d.payment not in ['Naqd pul', 'Karta orqali']: raise HTTPException(400, 'To‘lov turi noto‘g‘ri')
    with connect() as con:
        u = _user(con, customer_id, d.customer_name)
        if d.items:   # sayt: savat so'rov ichida keladi
            merged = {}
            for it in d.items: merged[it.product_id] = merged.get(it.product_id, 0) + it.quantity
            rows = []
            for pid, qty in merged.items():
                p = con.execute('SELECT id product_id,name,price,discount,stock,available FROM products WHERE id=?', (pid,)).fetchone()
                if not p: raise HTTPException(400, 'Mahsulot topilmadi')
                rows.append({**dict(p), 'quantity': qty})
        else:         # bot: bazadagi savat
            rows = [dict(r) for r in con.execute('SELECT c.product_id,c.quantity,p.name,p.price,p.discount,p.stock,p.available FROM cart c JOIN products p ON p.id=c.product_id WHERE c.user_id=?', (u['id'],)).fetchall()]
        if not rows: raise HTTPException(400, 'Savatcha bo‘sh')
        for r in rows:
            if not r['available'] or r['stock'] < r['quantity']: raise HTTPException(400, f"{r['name']} omborida yetarli emas")
        subtotal = sum(effective(r) * r['quantity'] for r in rows); discount = 0
        if d.promo_code:
            pr = con.execute('SELECT percent FROM promos WHERE code=? AND active=1', (d.promo_code.upper(),)).fetchone()
            if not pr: raise HTTPException(400, 'Promo-kod noto‘g‘ri')
            discount = subtotal * pr['percent'] // 100
        delivery = 10000 if subtotal - discount < 100000 else 0; total = subtotal - discount + delivery
        oid = con.execute('INSERT INTO orders(user_id,customer_name,phone,address,latitude,longitude,subtotal,discount,delivery_fee,total,payment,note,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                          (u['id'], d.customer_name, d.phone, d.address, d.latitude, d.longitude, subtotal, discount, delivery, total, d.payment, d.note, 'sayt' if d.items else 'api')).lastrowid
        for r in rows:
            con.execute('INSERT INTO order_items(order_id,product_id,name,quantity,unit_price) VALUES(?,?,?,?,?)', (oid, r['product_id'], r['name'], r['quantity'], effective(r)))
            con.execute('UPDATE products SET stock=stock-? WHERE id=?', (r['quantity'], r['product_id']))
        con.execute('DELETE FROM cart WHERE user_id=?', (u['id'],))
        con.execute('UPDATE users SET name=?,phone=?,address=? WHERE id=?', (d.customer_name, d.phone, d.address, u['id']))
    bg.add_task(notify_admins, oid)
    return {'ok': True, 'order_id': oid, 'total': total, 'delivery_fee': delivery, 'discount': discount, 'status': 'Yangi'}

@app.get('/api/orders/{customer_id}')
def customer_orders(customer_id: int):
    with connect() as con:
        u = con.execute('SELECT id FROM users WHERE telegram_id=?', (customer_id,)).fetchone()
        if not u: return {'orders': []}
        orders = [dict(r) for r in con.execute('SELECT * FROM orders WHERE user_id=? ORDER BY id DESC', (u['id'],)).fetchall()]
        for o in orders: o['items'] = [dict(x) for x in con.execute('SELECT * FROM order_items WHERE order_id=?', (o['id'],)).fetchall()]
    return {'orders': orders}
