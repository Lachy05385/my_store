"""
Test de conexión a Turso DB.
Uso: python scripts/test_turso.py
"""
from sqlalchemy import create_engine, MetaData
import os
import asyncio
from dotenv import load_dotenv
import libsql_client

load_dotenv()


TURSO_DATABASE_URL = os.getenv("TURSO_DATABASE_URL")
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN")

print(TURSO_AUTH_TOKEN)
print(TURSO_DATABASE_URL)


if not TURSO_DATABASE_URL or not TURSO_AUTH_TOKEN:
    print("❌ Faltan variables de entorno.")
    print("   Crea un archivo .env con:")
    print("   TURSO_DATABASE_URL=libsql://...")
    print("   TURSO_AUTH_TOKEN=...")
    raise SystemExit(1)


async def main():
    print(f"📡 Conectando a: {TURSO_DATABASE_URL}")
    print(f"🔑 Token: {'*' * (len(TURSO_AUTH_TOKEN) - 8) + TURSO_AUTH_TOKEN[-8:]}")
    print()

    try:
        # libsql_client usa el formato "libsql://..."
        async with libsql_client.create_client(
            url=TURSO_DATABASE_URL,
            auth_token=TURSO_AUTH_TOKEN,
        ) as client:
            # Test 1: consulta simple
            result = await client.execute("SELECT 1 as ok")
            print("✅ Conexión exitosa")
            print(f"   SELECT 1 → {result.rows[0][0]}")
            print()

            # Test 2: ver tablas existentes
            result = await client.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            tables = [row[0] for row in result.rows]
            print(f"📋 Tablas existentes ({len(tables)}):")
            if tables:
                for t in tables:
                    print(f"   - {t}")
            else:
                print("   (ninguna todavía)")

    except Exception as e:
        print(f"❌ Error de conexión: {type(e).__name__}: {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())