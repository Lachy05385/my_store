import sys
import os

# Agregar el directorio actual al path para importar los módulos
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from database.database import SessionLocal, engine, Base
from models.user_models import User, UserRole
from models.inventory_models import POSLocation
from models.cash_models import CashRegister
from routers.auth import get_password_hash

# ─────────────────────────────────────────────
# Credenciales desde variables de entorno
# ─────────────────────────────────────────────
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@inventario.com")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
ADMIN_FULL_NAME = os.getenv("ADMIN_FULL_NAME", "Administrador Principal")

CASHIER_USERNAME = os.getenv("CASHIER_USERNAME", "cajero")
CASHIER_EMAIL = os.getenv("CASHIER_EMAIL", "cajero@inventario.com")
CASHIER_PASSWORD = os.getenv("CASHIER_PASSWORD")
CASHIER_FULL_NAME = os.getenv("CASHIER_FULL_NAME", "Cajero Principal")

WAREHOUSE_USERNAME = os.getenv("WAREHOUSE_USERNAME", "almacen")
WAREHOUSE_EMAIL = os.getenv("WAREHOUSE_EMAIL", "almacen@inventario.com")
WAREHOUSE_PASSWORD = os.getenv("WAREHOUSE_PASSWORD")
WAREHOUSE_FULL_NAME = os.getenv("WAREHOUSE_FULL_NAME", "Gerente de Almacén")

POS_NAME = os.getenv("POS_NAME", "Punto de Venta Principal")
POS_ADDRESS = os.getenv("POS_ADDRESS", "Ubicación principal del negocio")


def _require_env(name: str, value: str | None) -> str:
    if not value:
        raise ValueError(f"❌ La variable de entorno {name} es obligatoria")
    return value


def initialize_database():
    """
    Script de inicialización para crear:
    1. Tablas de la base de datos
    2. Usuario administrador por defecto
    3. Punto de venta principal
    """
    print("Inicializando base de datos...")

    # Validar credenciales obligatorias antes de tocar la base de datos
    admin_password = _require_env("ADMIN_PASSWORD", ADMIN_PASSWORD)
    cashier_password = _require_env("CASHIER_PASSWORD", CASHIER_PASSWORD)
    warehouse_password = _require_env("WAREHOUSE_PASSWORD", WAREHOUSE_PASSWORD)

    # Crear todas las tablas
    Base.metadata.create_all(bind=engine)
    print("✅ Tablas de la base de datos creadas")

    db = SessionLocal()
    try:
        # Crear usuario admin si no existe
        admin = db.query(User).filter(User.role == UserRole.ADMIN).first()
        if not admin:
            admin_user = User(
                username=ADMIN_USERNAME,
                email=ADMIN_EMAIL,
                hashed_password=get_password_hash(admin_password),
                full_name=ADMIN_FULL_NAME,
                role=UserRole.ADMIN,
            )
            db.add(admin_user)
            db.commit()
            print("✅ Usuario administrador creado")
            print(f"   Usuario: {ADMIN_USERNAME}")
            print(f"   Email: {ADMIN_EMAIL}")
        else:
            print("✅ Usuario administrador ya existe")

        # Crear punto de venta principal si no existe
        main_pos = db.query(POSLocation).filter(POSLocation.name == POS_NAME).first()
        if not main_pos:
            main_pos = POSLocation(
                name=POS_NAME,
                address=POS_ADDRESS,
            )
            db.add(main_pos)
            db.commit()
            db.refresh(main_pos)

            # Crear caja registradora para el punto de venta principal
            cash_register = CashRegister(pos_location_id=main_pos.id)
            db.add(cash_register)
            db.commit()
            print("✅ Punto de venta principal creado")

            # Crear usuario cajero de ejemplo
            cashier_user = User(
                username=CASHIER_USERNAME,
                email=CASHIER_EMAIL,
                hashed_password=get_password_hash(cashier_password),
                full_name=CASHIER_FULL_NAME,
                role=UserRole.CASHIER,
                pos_location_id=main_pos.id,
            )
            db.add(cashier_user)
            db.commit()
            print("✅ Usuario cajero creado")
            print(f"   Usuario: {CASHIER_USERNAME}")
        else:
            print("✅ Punto de venta principal ya existe")

        # Crear usuario almacén de ejemplo
        warehouse_manager = db.query(User).filter(User.username == WAREHOUSE_USERNAME).first()
        if not warehouse_manager:
            warehouse_user = User(
                username=WAREHOUSE_USERNAME,
                email=WAREHOUSE_EMAIL,
                hashed_password=get_password_hash(warehouse_password),
                full_name=WAREHOUSE_FULL_NAME,
                role=UserRole.WAREHOUSE_MANAGER,
            )
            db.add(warehouse_user)
            db.commit()
            print("✅ Usuario almacén creado")
            print(f"   Usuario: {WAREHOUSE_USERNAME}")

        print("\n🎉 Inicialización completada exitosamente!")
        print("\n📋 Usuarios creados:")
        print(f"   - {ADMIN_USERNAME} (Administrador)")
        print(f"   - {WAREHOUSE_USERNAME} (Gerente de Almacén)")
        print(f"   - {CASHIER_USERNAME} (Cajero)")
        print("\n🚀 Para iniciar el servidor ejecuta: uvicorn main:app --reload")

    except Exception as e:
        print(f"❌ Error durante la inicialización: {str(e)}")
        db.rollback()
        import traceback
        traceback.print_exc()
    finally:
        db.close()


if __name__ == "__main__":
    initialize_database()