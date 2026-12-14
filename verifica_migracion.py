'''from database.database import engine
from sqlalchemy import inspect

inspector = inspect(engine)
columns = inspector.get_columns('pos_locations')
for col in columns:
    print(col['name'], col['type'], col.get('default'))'''
    
    
    
from database.database import engine
from sqlalchemy import inspect

inspector = inspect(engine)
columns = inspector.get_columns('pos_locations')
for col in columns:
    if col['name'] == 'pos_type':
        print(f"Columna pos_type - Tipo: {col['type']}, Default: {col.get('default')}")