



CATEGORIES = [
    {"id": 1, "name": "Alimentos",            "description": "Productos alimenticios perecederos y no perecederos"},
    {"id": 2, "name": "Bebidas",              "description": "Bebidas alcohólicas y no alcohólicas"},
    {"id": 3, "name": "Alimentos Enlatados",  "description": "Conservas y enlatados"},
    {"id": 4, "name": "Productos Secos",      "description": "Granos, harinas, especias y similares"},
    {"id": 5, "name": "Servicios Fotográficos","description": "Servicios de fotografía (sin inventario)"},
    {"id": 6, "name": "Belleza",              "description": "Productos y servicios de belleza (sin inventario)"},
]


PRODUCTS = [
    # ============ ALIMENTOS (con inventario) ============
    {"id": 1,  "name": "Pan de molde integral",   "sku": "ALI-001", "price": 3.50,  "cost": 2.10, "min_stock": 10, "category_id": 1, "has_inventory": True, "description": "Pan integral 500g"},
    {"id": 2,  "name": "Queso fresco 250g",       "sku": "ALI-002", "price": 4.80,  "cost": 3.00, "min_stock": 8,  "category_id": 1, "has_inventory": True, "description": "Queso fresco artesanal"},
    {"id": 3,  "name": "Huevos (docena)",         "sku": "ALI-003", "price": 2.90,  "cost": 1.80, "min_stock": 12, "category_id": 1, "has_inventory": True, "description": "Huevos de granja"},
    {"id": 4,  "name": "Leche entera 1L",         "sku": "ALI-004", "price": 1.60,  "cost": 1.10, "min_stock": 20, "category_id": 1, "has_inventory": True, "description": "Leche entera UHT"},

    # ============ BEBIDAS (con inventario) ============
    {"id": 5,  "name": "Agua mineral 600ml",      "sku": "BEB-001", "price": 1.00,  "cost": 0.40, "min_stock": 30, "category_id": 2, "has_inventory": True, "description": "Agua sin gas"},
    {"id": 6,  "name": "Refresco cola 2L",        "sku": "BEB-002", "price": 2.50,  "cost": 1.50, "min_stock": 24, "category_id": 2, "has_inventory": True, "description": "Refresco de cola"},
    {"id": 7,  "name": "Cerveza artesanal 330ml", "sku": "BEB-003", "price": 3.20,  "cost": 1.90, "min_stock": 18, "category_id": 2, "has_inventory": True, "description": "Cerveza IPA"},
    {"id": 8,  "name": "Jugo de naranja 1L",      "sku": "BEB-004", "price": 2.20,  "cost": 1.30, "min_stock": 15, "category_id": 2, "has_inventory": True, "description": "Jugo 100% natural"},

    # ============ ALIMENTOS ENLATADOS (con inventario) ============
    {"id": 9,  "name": "Atún en aceite 170g",     "sku": "ENL-001", "price": 2.30,  "cost": 1.40, "min_stock": 25, "category_id": 3, "has_inventory": True, "description": "Atún en lata"},
    {"id": 10, "name": "Frijoles negros 400g",    "sku": "ENL-002", "price": 1.80,  "cost": 1.00, "min_stock": 20, "category_id": 3, "has_inventory": True, "description": "Frijoles en conserva"},
    {"id": 11, "name": "Maíz dulce 340g",         "sku": "ENL-003", "price": 1.50,  "cost": 0.85, "min_stock": 20, "category_id": 3, "has_inventory": True, "description": "Maíz en lata"},
    {"id": 12, "name": "Sardinas en tomate 125g", "sku": "ENL-004", "price": 1.90,  "cost": 1.10, "min_stock": 15, "category_id": 3, "has_inventory": True, "description": "Sardinas en salsa"},

    # ============ PRODUCTOS SECOS (con inventario) ============
    {"id": 13, "name": "Arroz blanco 1kg",        "sku": "SEC-001", "price": 1.70,  "cost": 1.00, "min_stock": 30, "category_id": 4, "has_inventory": True, "description": "Arroz de grano largo"},
    {"id": 14, "name": "Harina de trigo 1kg",     "sku": "SEC-002", "price": 1.40,  "cost": 0.80, "min_stock": 25, "category_id": 4, "has_inventory": True, "description": "Harina todo uso"},
    {"id": 15, "name": "Azúcar 1kg",              "sku": "SEC-003", "price": 1.60,  "cost": 0.95, "min_stock": 25, "category_id": 4, "has_inventory": True, "description": "Azúcar refinada"},
    {"id": 16, "name": "Café molido 250g",        "sku": "SEC-004", "price": 5.50,  "cost": 3.20, "min_stock": 10, "category_id": 4, "has_inventory": True, "description": "Café tostado y molido"},
    {"id": 17, "name": "Sal fina 1kg",            "sku": "SEC-005", "price": 0.90,  "cost": 0.40, "min_stock": 15, "category_id": 4, "has_inventory": True, "description": "Sal de mesa"},

    # ============ SERVICIOS FOTOGRÁFICOS (SIN inventario) ============
    {"id": 18, "name": "Sesión de fotos individual", "sku": "SRV-FOT-001", "price": 25.00, "cost": 5.00,  "min_stock": 0, "category_id": 5, "has_inventory": False, "description": "Sesión de 30 min, 5 fotos editadas"},
    {"id": 19, "name": "Sesión de fotos familiar",   "sku": "SRV-FOT-002", "price": 45.00, "cost": 8.00,  "min_stock": 0, "category_id": 5, "has_inventory": False, "description": "Sesión grupal, 10 fotos editadas"},
    {"id": 20, "name": "Fotografía de producto",     "sku": "SRV-FOT-003", "price": 15.00, "cost": 3.00,  "min_stock": 0, "category_id": 5, "has_inventory": False, "description": "Fotos para catálogo, 3 fotos"},
    {"id": 21, "name": "Cobertura de evento (hora)","sku": "SRV-FOT-004", "price": 30.00, "cost": 6.00,  "min_stock": 0, "category_id": 5, "has_inventory": False, "description": "Cobertura fotográfica por hora"},

    # ============ BELLEZA (SIN inventario) ============
    {"id": 22, "name": "Corte de cabello",          "sku": "SRV-BEL-001", "price": 12.00, "cost": 2.00, "min_stock": 0, "category_id": 6, "has_inventory": False, "description": "Corte clásico"},
    {"id": 23, "name": "Manicure y pedicure",       "sku": "SRV-BEL-002", "price": 18.00, "cost": 4.00, "min_stock": 0, "category_id": 6, "has_inventory": False, "description": "Manicure + pedicure básico"},
    {"id": 24, "name": "Facial hidratante",         "sku": "SRV-BEL-003", "price": 22.00, "cost": 5.00, "min_stock": 0, "category_id": 6, "has_inventory": False, "description": "Tratamiento facial 45min"},
    {"id": 25, "name": "Maquillaje profesional",    "sku": "SRV-BEL-004", "price": 35.00, "cost": 7.00, "min_stock": 0, "category_id": 6, "has_inventory": False, "description": "Maquillaje para eventos"},
]

POS_LOCATIONS = [
    {"id": 1, "name": "Sucursal Centro",   "address": "Av. Principal #100",   "is_active": True},
    {"id": 2, "name": "Sucursal Norte",    "address": "Calle Norte #250",     "is_active": True},
    {"id": 3, "name": "Sucursal Express",  "address": "Mall Plaza, Local 12", "is_active": True},
]


WAREHOUSE_STOCK = [
    {"product_id": 1,  "quantity": 50, "min_stock": 10},
    {"product_id": 2,  "quantity": 30, "min_stock": 8},
    {"product_id": 3,  "quantity": 60, "min_stock": 12},
    {"product_id": 4,  "quantity": 80, "min_stock": 20},
    {"product_id": 5,  "quantity": 120,"min_stock": 30},
    {"product_id": 6,  "quantity": 96, "min_stock": 24},
    {"product_id": 7,  "quantity": 72, "min_stock": 18},
    {"product_id": 8,  "quantity": 60, "min_stock": 15},
    {"product_id": 9,  "quantity": 100,"min_stock": 25},
    {"product_id": 10, "quantity": 80, "min_stock": 20},
    {"product_id": 11, "quantity": 80, "min_stock": 20},
    {"product_id": 12, "quantity": 60, "min_stock": 15},
    {"product_id": 13, "quantity": 120,"min_stock": 30},
    {"product_id": 14, "quantity": 100,"min_stock": 25},
    {"product_id": 15, "quantity": 100,"min_stock": 25},
    {"product_id": 16, "quantity": 40, "min_stock": 10},
    {"product_id": 17, "quantity": 60, "min_stock": 15},
    # ⚠️ Los servicios (18–25) NO llevan WarehouseStock porque has_inventory=False
]

POS_STOCK = [
    # Sucursal Centro (pos_location_id=1)
    {"product_id": 1,  "pos_location_id": 1, "quantity": 20},
    {"product_id": 5,  "pos_location_id": 1, "quantity": 40},
    {"product_id": 6,  "pos_location_id": 1, "quantity": 30},
    {"product_id": 9,  "pos_location_id": 1, "quantity": 25},
    {"product_id": 13, "pos_location_id": 1, "quantity": 30},

    # Sucursal Norte (pos_location_id=2)
    {"product_id": 2,  "pos_location_id": 2, "quantity": 12},
    {"product_id": 4,  "pos_location_id": 2, "quantity": 30},
    {"product_id": 7,  "pos_location_id": 2, "quantity": 24},
    {"product_id": 10, "pos_location_id": 2, "quantity": 20},
    {"product_id": 14, "pos_location_id": 2, "quantity": 25},

    # Sucursal Express (pos_location_id=3)
    {"product_id": 3,  "pos_location_id": 3, "quantity": 18},
    {"product_id": 8,  "pos_location_id": 3, "quantity": 15},
    {"product_id": 11, "pos_location_id": 3, "quantity": 20},
    {"product_id": 12, "pos_location_id": 3, "quantity": 15},
    {"product_id": 15, "pos_location_id": 3, "quantity": 25},
    # ⚠️ Los servicios (18–25) no llevan POSStock
]

SUPPLIERS = [
    {"id": 1, "name": "Distribuidora La Cosecha", "code": "SUP-001", "contract_number": "C-2024-001",
     "document_type": "invoice", "contact_phone": "+51-999-111-111", "contact_email": "ventas@cosecha.com",
     "address": "Av. Industrial 500"},
    {"id": 2, "name": "Bebidas del Sur",          "code": "SUP-002", "contract_number": "C-2024-002",
     "document_type": "invoice", "contact_phone": "+51-999-222-222", "contact_email": "contacto@bebidasur.com",
     "address": "Jr. Comercio 120"},
    {"id": 3, "name": "Conservas Andinas",        "code": "SUP-003", "contract_number": "C-2024-003",
     "document_type": "invoice", "contact_phone": "+51-999-333-333", "contact_email": "pedidos@andinas.com",
     "address": "Calle Los Olivos 88"},
    {"id": 4, "name": "Granos & Especias SAC",    "code": "SUP-004", "contract_number": "C-2024-004",
     "document_type": "invoice", "contact_phone": "+51-999-444-444", "contact_email": "ventas@granos.com",
     "address": "Av. Los Granos 220"},
]


PURCHASE_ENTRIES = [
    {
        "id": 1, "supplier_id": 1, "total_amount": 420.00, "paid_amount": 420.00,
        "status": "paid", "notes": "Compra mensual lácteos y panadería",
        "document_number": "F001-0001", "document_date": "2024-06-01",
        "items": [
            {"product_id": 1, "quantity": 100, "unit_price": 2.10, "subtotal": 210.00},
            {"product_id": 2, "quantity": 50,  "unit_price": 3.00, "subtotal": 150.00},
            {"product_id": 3, "quantity": 33,  "unit_price": 1.80, "subtotal": 59.40, "discount": 0.00},
        ],
    },
    {
        "id": 2, "supplier_id": 2, "total_amount": 338.00, "paid_amount": 200.00,
        "status": "partial", "notes": "Bebidas semana 1",
        "document_number": "F001-0002", "document_date": "2024-06-05",
        "items": [
            {"product_id": 5, "quantity": 200, "unit_price": 0.40, "subtotal": 80.00},
            {"product_id": 6, "quantity": 120, "unit_price": 1.50, "subtotal": 180.00},
            {"product_id": 7, "quantity": 40,  "unit_price": 1.90, "subtotal": 76.00},
        ],
    },
    {
        "id": 3, "supplier_id": 3, "total_amount": 190.00, "paid_amount": 190.00,
        "status": "paid", "notes": "Reposición enlatados",
        "document_number": "F001-0003", "document_date": "2024-06-10",
        "items": [
            {"product_id": 9,  "quantity": 80, "unit_price": 1.40, "subtotal": 112.00},
            {"product_id": 10, "quantity": 60, "unit_price": 1.00, "subtotal": 60.00},
            {"product_id": 12, "quantity": 18, "unit_price": 1.10, "subtotal": 19.80},
        ],
    },
]

TRANSFERS = [
    {"product_id": 1,  "pos_location_id": 1, "warehouse_stock_id": 1, "quantity": 20, "transferred_by": 1, "status": "completed"},
    {"product_id": 5,  "pos_location_id": 1, "warehouse_stock_id": 5, "quantity": 40, "transferred_by": 1, "status": "completed"},
    {"product_id": 2,  "pos_location_id": 2, "warehouse_stock_id": 2, "quantity": 12, "transferred_by": 2, "status": "completed"},
    {"product_id": 7,  "pos_location_id": 2, "warehouse_stock_id": 7, "quantity": 24, "transferred_by": 2, "status": "completed"},
    {"product_id": 3,  "pos_location_id": 3, "warehouse_stock_id": 3, "quantity": 18, "transferred_by": 1, "status": "pending"},
]