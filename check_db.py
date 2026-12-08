from sqlalchemy import text
from database.database import engine

print("Base de datos:", engine.url.database)

with engine.connect() as conn:
    sin_costo = conn.execute(
        text("SELECT COUNT(*) FROM products WHERE cost IS NULL")
    ).scalar()
    print("Productos sin costo:", sin_costo)

    for columna in conn.execute(text("PRAGMA table_info(purchase_items)")):
        if columna[1] == "purchase_entry_id":
            print("Tipo de purchase_entry_id:", columna[2])