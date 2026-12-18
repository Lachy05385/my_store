from database.database import SessionLocal
from models.cash_models import CashClosure
from models.user_models import User

db = SessionLocal()
closures = db.query(CashClosure).order_by(CashClosure.id.desc()).all()
print(f"Total cierres: {len(closures)}")
for c in closures[:5]:
    print(f"  ID: {c.id}, POS: {c.pos_location_id}, Fecha: {c.closure_date}, Efectivo: {c.counted_cash}")
db.close()