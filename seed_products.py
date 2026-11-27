"""Standart LEZZAT mahsulotlarini bazaga qo'shish (takrorlamaydi)."""
from database import connect, init_db

if __name__ == "__main__":
    init_db()
    with connect() as con:
        rows = con.execute(
            "SELECT category, COUNT(*) AS total FROM products GROUP BY category ORDER BY category"
        ).fetchall()
        total = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    print(f"Tayyor! Bazada jami {total} ta mahsulot bor.")
    for row in rows:
        print(f"- {row['category']}: {row['total']} ta")
