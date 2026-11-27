import os, sqlite3
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / "env" / ".env")
_configured_db = os.getenv("DATABASE_PATH", "").strip()
if _configured_db:
    _db_candidate = Path(_configured_db).expanduser()
    DB_PATH = str((_db_candidate if _db_candidate.is_absolute() else ROOT_DIR / _db_candidate).resolve())
else:
    DB_PATH = str((Path(__file__).with_name("lezzat.db")).resolve())

def connect():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con

def init_db():
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE,
            name TEXT NOT NULL,
            phone TEXT DEFAULT '',
            address TEXT DEFAULT '',
            password_hash TEXT DEFAULT '',
            role TEXT DEFAULT 'customer',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT DEFAULT '',
            price INTEGER NOT NULL CHECK(price > 0),
            category TEXT NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
            discount INTEGER NOT NULL DEFAULT 0 CHECK(discount BETWEEN 0 AND 90),
            image TEXT DEFAULT '',
            available INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS cart(
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            PRIMARY KEY(user_id, product_id),
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(product_id) REFERENCES products(id)
        );
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL,
            latitude REAL,
            longitude REAL,
            subtotal INTEGER NOT NULL,
            discount INTEGER NOT NULL DEFAULT 0,
            delivery_fee INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL,
            payment TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Yangi',
            note TEXT DEFAULT '',
            source TEXT DEFAULT 'sayt',
            seen INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS order_items(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER,
            name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price INTEGER NOT NULL,
            FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS favorites(
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            PRIMARY KEY(user_id, product_id)
        );
        CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
        CREATE TABLE IF NOT EXISTS promos(
            code TEXT PRIMARY KEY,
            percent INTEGER NOT NULL CHECK(percent BETWEEN 1 AND 90),
            active INTEGER NOT NULL DEFAULT 1
        );
        """)
        # Har bir ishga tushishda standart menyudagi yo‘q mahsulotlarni qo‘shamiz.
        # Shunday qilib, avval bo‘sh baza yaratilgan bo‘lsa ham menyu to‘ldiriladi,
        # mavjud mahsulotlar yoki admin qo‘shgan mahsulotlar takrorlanmaydi.
        seed = [
                ("Urban Classic Burger","Mol go‘shti kotleti, cheddar, yangi sabzavot va maxsus sous",32000,"burger",100,0,"https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=900"),
                ("Double Cheese Burger","Ikki qavat go‘sht, ikki karra cheddar va maxsus sous",48000,"burger",60,0,"https://images.unsplash.com/photo-1553979459-d2229ba7433a?w=900"),
                ("Crispy Chicken Burger","Qarsildoq tovuq, salat va qaymoqli sous",35000,"burger",75,0,"https://images.unsplash.com/photo-1606755962773-d324e0a13086?w=900"),
                ("BBQ Bacon Burger","BBQ sous, cheddar va karamellangan piyoz",52000,"burger",40,10,"https://images.unsplash.com/photo-1553979459-d2229ba7433a?w=900"),
                ("Classic Lavash","Mol go‘shti, pomidor, bodring va sarimsoqli sous",30000,"lavash",100,0,"https://images.unsplash.com/photo-1529006557810-274b9b2fc783?w=900"),
                ("Cheese Lavash","Pishloqli lavash, mol go‘shti va maxsus sous",36000,"lavash",80,0,"https://images.unsplash.com/photo-1562059390-aadc0c017f8b?w=900"),
                ("Chicken Lavash","Tovuq filesi va yangi sabzavotlar",29000,"lavash",80,0,"https://images.unsplash.com/photo-1626700051175-6818013e1d4f?w=900"),
                ("Margarita Pizza","Mozzarella, pomidor sousi va rayhon",52000,"pizza",45,0,"https://images.unsplash.com/photo-1574071318508-1cdbab80d002?w=900"),
                ("Pepperoni Pizza","Pepperoni, mozzarella va pomidor sousi",68000,"pizza",45,10,"https://images.unsplash.com/photo-1628840042765-356cda07504e?w=900"),
                ("Four Cheese Pizza","To‘rt xil pishloq va qaymoqli sous",72000,"pizza",35,0,"https://images.unsplash.com/photo-1513104890138-7c749659a591?w=900"),
                ("Classic Hot Dog","Sosiska, yumshoq bulochka, ketchup va xantal",18000,"hotdog",100,0,"https://images.unsplash.com/photo-1612392062798-2dbaa8f8f5f3?w=900"),
                ("Cheese Hot Dog","Pishloq sousli maxsus hot-dog",22000,"hotdog",70,0,"https://images.unsplash.com/photo-1599599810694-b5b37304c041?w=900"),
                ("French Fries","Oltin rangda qovurilgan kartoshka fri",17000,"snacks",100,0,"https://images.unsplash.com/photo-1573080496219-bb080dd4f877?w=900"),
                ("Chicken Nuggets","Qarsildoq tovuq naggets, 6 dona",28000,"snacks",90,0,"https://images.unsplash.com/photo-1562967914-608f82629710?w=900"),
                ("Onion Rings","Qarsildoq piyoz halqalari",19000,"snacks",60,0,"https://images.unsplash.com/photo-1639024471283-03518883512d?w=900"),
                ("Coca-Cola 0.5L","Muzdek gazlangan ichimlik",12000,"drinks",150,0,"https://images.unsplash.com/photo-1554866585-cd94860890b7?w=900"),
                ("Fresh Orange","Tabiiy apelsin sharbati",22000,"drinks",50,0,"https://images.unsplash.com/photo-1600271886742-f049cd451bba?w=900"),
                ("Strawberry Milkshake","Qulupnayli sovuq milkshake",25000,"drinks",40,0,"https://images.unsplash.com/photo-1572490122747-3968b75cc699?w=900"),
                ("New York Cheesecake","Mayin kremli klassik cheesecake",28000,"desserts",40,0,"https://images.unsplash.com/photo-1533134242443-d4fd215305ad?w=900"),
                ("Chocolate Brownie","Shokoladli brownie va kakao",24000,"desserts",35,0,"https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=900"),
                ("Urban Combo","Burger, fri va sovuq ichimlik",59000,"combo",40,5,"https://images.unsplash.com/photo-1550547660-d9450f859349?w=900"),
                ("Family Box","2 burger, 2 fri, 2 ichimlik va naggets",129000,"combo",20,0,"https://images.unsplash.com/photo-1561758033-d89a9ad46330?w=900")
        ]
        for item in seed:
            con.execute(
                """INSERT INTO products(name,description,price,category,stock,discount,image)
                   SELECT ?,?,?,?,?,?,?
                   WHERE NOT EXISTS (SELECT 1 FROM products WHERE name = ?)""",
                (*item, item[0]),
            )
        for promo in [("WELCOME10",10),("FASTFOOD15",15),("NEW20",20)]:
            con.execute("INSERT OR IGNORE INTO promos(code,percent) VALUES(?,?)", promo)
