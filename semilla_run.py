# seed.py

from semilla import *
from database.database import SessionLocal
from models.inventory_models import (
    Category, Product, WarehouseStock, POSLocation, POSStock,
    TransferToPOS, Supplier, PurchaseEntry, PurchaseItem
)
from datetime import datetime

def run_seed():
    db = SessionLocal()
    try:
        # 1) Categorías
        for c in CATEGORIES:
            db.add(Category(**c))

        # 2) Productos
        for p in PRODUCTS:
            db.add(Product(**p))

        # 3) POS Locations
        for pl in POS_LOCATIONS:
            db.add(POSLocation(**pl))

        # 4) WarehouseStock
        for ws in WAREHOUSE_STOCK:
            db.add(WarehouseStock(**ws))

        # 5) POSStock
        for ps in POS_STOCK:
            db.add(POSStock(**ps))

        # 6) Suppliers
        for s in SUPPLIERS:
            db.add(Supplier(**s))

        db.flush()  # asigna IDs antes de items

        # 7) Purchase Entries + Items
        for pe in PURCHASE_ENTRIES:
            items = pe.pop("items")
            entry = PurchaseEntry(**pe)
            db.add(entry)
            db.flush()
            for it in items:
                db.add(PurchaseItem(purchase_entry_id=entry.id, **it))

        db.commit()
        print("✅ Seed cargado correctamente")
    except Exception as e:
        db.rollback()
        print(f"❌ Error en seed: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    run_seed()