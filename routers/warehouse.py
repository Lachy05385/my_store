from typing import List,Optional
from fastapi import UploadFile,File,Form
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session,joinedload
from database.database import get_db
from sqlalchemy import func
from sqlalchemy.orm import joinedload
from models.user_models import User, UserRole
from models.inventory_models import Product, WarehouseStock, POSLocation, TransferToPOS, POSStock
from schemas.inventory_schemas import (
    ProductCreate, Product as ProductSchema, ProductUpdate,
    WarehouseStock as WarehouseStockSchema, WarehouseStockWithProduct, TransferReceive,
    TransferCreate, Transfer as TransferSchema, TransferWithDetails,Transfer, TransferResponse,
    POSStockWithProduct, 
)

from models.inventory_models import Transfer, TransferItem, TransferStatus

import aiofiles
from routers.auth import get_current_user

router = APIRouter(prefix="/warehouse", tags=["warehouse"])






def get_warehouse_user(current_user: User = Depends(get_current_user)):
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return current_user

def _cargar_transfer_completa(db: Session, transfer_id: int):
    """
    Carga una transferencia con todas sus relaciones:
    items, productos, POS destino, usuario que envió y usuario que recibió.
    """
    return (
        db.query(Transfer)
        .options(
            joinedload(Transfer.items).joinedload(TransferItem.product),
            joinedload(Transfer.pos_location),
            joinedload(Transfer.sent_by),
            joinedload(Transfer.received_by),
        )
        .filter(Transfer.id == transfer_id)
        .first()
    )

def get_optional_file(file: Optional[UploadFile] = File(None)) -> Optional[UploadFile]:
    # Si Swagger UI envía un archivo vacío (filename == ""), lo tratamos como None
    if file and file.filename == "":
        return None
    return file

@router.post("/products", response_model=ProductSchema)
async def create_product(
    # Datos del producto como form-data (para poder recibir archivo)
    name: str = Form(...),
    description: Optional[str] = Form(None),
    sku: str = Form(...),
    price: float = Form(...),
    cost: Optional[float] = Form(None),
    min_stock: int = Form(0),
    category_id: Optional[int] = Form(None),
    has_inventory: bool = Form(True),
    #image: UploadFile = File(None),
    image: Optional[UploadFile] = Depends(get_optional_file),# archivo opcional
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    
    # Verificar SKU
    existing = db.query(Product).filter(Product.sku == sku).first()
    if existing:
        raise HTTPException(status_code=400, detail="SKU already exists")

    # Guardar imagen si se envió
    image_url = None
    if image:
        # Validar extensión (opcional)
        allowed = ["image/png", "image/jpeg", "image/jpg"]
        if image.content_type not in allowed:
            raise HTTPException(status_code=400, detail="Invalid image format. Only PNG, JPG, JPEG allowed")
        
        # Definir ruta: static/img/{sku}.png (siempre png por simplicidad, pero podrías mantener extensión)
        # Forzamos .png para uniformar
        file_extension = ".png"
        filename = f"{sku}{file_extension}"
        file_path = f"static/img/{filename}"
        
        # Crear directorio si no existe
        os.makedirs("static/img", exist_ok=True)
        
        # Guardar archivo de forma asíncrona
        async with aiofiles.open(file_path, "wb") as out_file:
            content = await image.read()
            await out_file.write(content)
        
        # Guardar URL relativa para servir estáticamente
        image_url = f"/static/img/{filename}"
    
        
        
    # Crear producto
    db_product = Product(
        name=name,
        description=description,
        sku=sku,
        price=price,
        cost=cost,
        min_stock=min_stock,
        category_id=category_id,
        has_inventory=has_inventory,
        image_url=image_url
    )
    db.add(db_product)
    db.commit()
    db.refresh(db_product)

    # Crear stock en almacén (siempre con cantidad 0)
    if has_inventory:
        warehouse_stock = WarehouseStock(
            product_id=db_product.id,
            quantity=0,
            min_stock=10
        )
        db.add(warehouse_stock)
        db.commit()

    return db_product



#querys 
'''def get_tenant_id(current_user: User) -> int:
    """Hoy siempre 1. Mañana: current_user.tenant_id"""
    return 1  # o current_user.tenant_id si ya lo tenés

@router.get("/products")
def read_products(..., tenant_id: int = Depends(get_tenant_id)):
    return db.query(Product).filter(Product.tenant_id == tenant_id).all()

'''


def _to_transfer_response(transfer: Transfer) -> dict:
    # Convertir los items a diccionarios con los campos que espera TransferItemResponse
    items_data = []
    for item in transfer.items:
        items_data.append({
            "id": item.id,
            "product_id": item.product_id,
            "quantity": item.quantity,
            "received_quantity": item.received_quantity,
            "product": item.product,  # Pydantic lo convertirá a ProductResponse
        })

    return {
        "id": transfer.id,
        "transfer_number": transfer.transfer_number,
        "pos_location_id": transfer.pos_location_id,
        "pos_location": transfer.pos_location,  # Pydantic lo convierte a POSLocationResponse
        "sent_by_id": transfer.sent_by_id,
        "sent_by_name": transfer.sent_by.full_name if transfer.sent_by else None,
        "sent_at": transfer.sent_at,
        "received_by_id": transfer.received_by_id,
        "received_by_name": transfer.received_by.full_name if transfer.received_by else None,
        "received_at": transfer.received_at,
        "cancelled_by_id": transfer.cancelled_by_id,
        "cancelled_by_name": transfer.cancelled_by.full_name if transfer.cancelled_by else None,
        "cancelled_at": transfer.cancelled_at,
        "cancelled_reason": transfer.cancelled_reason,
        "status": transfer.status,
        "notes": transfer.notes,
        "total_items": transfer.total_items,
        "total_units": transfer.total_units,
        "items": items_data,
    }




@router.get("/products", response_model=List[ProductSchema])
def read_products(
    skip: int = 0,
    limit: int = 100,
    search: str = Query(None, description="Search by name or SKU"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):

    query = db.query(Product)
    
    if search:
        query = query.filter(
            (Product.name.ilike(f"%{search}%")) | 
            (Product.sku.ilike(f"%{search}%"))
        )
    
    products = query.offset(skip).limit(limit).all()
    return products

# routers/warehouse.py
# routers/warehouse.py
@router.delete("/products/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Verificar si tiene stock o transferencias
    if product.warehouse_stock and product.warehouse_stock.quantity > 0:
        raise HTTPException(status_code=400, detail="No se puede eliminar un producto con stock")

    # Eliminar imagen si existe
    if product.image_url:
        import os
        old_path = product.image_url.lstrip('/')
        if os.path.exists(old_path):
            os.remove(old_path)

    db.delete(product)
    db.commit()
    return {"message": f"Producto {product.name} eliminado"}


# Entradas de compras 
from models.inventory_models import Supplier, PurchaseEntry, PurchaseItem, WarehouseStock
from schemas.inventory_schemas import PurchaseEntryCreate, PurchaseEntryWithDetails
from datetime import datetime

@router.post("/purchase-entries", response_model=PurchaseEntryWithDetails)
def create_purchase_entry(
    entry_data: PurchaseEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    # 1. Verificar proveedor
    supplier = db.query(Supplier).filter(Supplier.id == entry_data.supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    
    # 2. Validar y calcular total
    total = 0
    items_data = []
    for item in entry_data.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
        if not product.has_inventory:
            raise HTTPException(status_code=400, detail=f"Product {product.name} does not have inventory")
        
        subtotal = item.quantity * item.unit_price - (item.discount or 0)
        total += subtotal
        items_data.append({
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "subtotal": subtotal,
            "discount": item.discount or 0
        })
    
    # 3. Crear entrada
    db_entry = PurchaseEntry(
        supplier_id=entry_data.supplier_id,
        total_amount=total,
        paid_amount=entry_data.paid_amount if entry_data.paid_amount else 0,
        status="pending" if (entry_data.paid_amount or 0) < total else "paid",
        notes=entry_data.notes,
        document_number=entry_data.document_number,
        document_date=entry_data.document_date or datetime.now()
    )
    db.add(db_entry)
    db.flush()  # para obtener el id
    
    # 4. Crear items y actualizar stock
    for data in items_data:
        item = PurchaseItem(
            purchase_entry_id=db_entry.id,
            **data
        )
        db.add(item)
        
        # Actualizar stock en warehouse
        warehouse = db.query(WarehouseStock).filter(
            WarehouseStock.product_id == data["product_id"]
        ).first()
        if warehouse:
            warehouse.quantity += data["quantity"]
        else:
            # Si no existe, crear (solo si el producto tiene inventario)
            product = db.query(Product).filter(Product.id == data["product_id"]).first()
            if product and product.has_inventory:
                new_stock = WarehouseStock(
                    product_id=data["product_id"],
                    quantity=data["quantity"],
                    min_stock=product.min_stock or 10
                )
                db.add(new_stock)
    
    db.commit()
    db.refresh(db_entry)
    
    # 5. Cargar relaciones para la respuesta
    result = db.query(PurchaseEntry).options(
        joinedload(PurchaseEntry.supplier),
        joinedload(PurchaseEntry.items).joinedload(PurchaseItem.product)
    ).filter(PurchaseEntry.id == db_entry.id).first()


    # 6. Agregar balance manualmente si no está en el esquema
    result = db.query(PurchaseEntry).options(
            joinedload(PurchaseEntry.supplier),
            joinedload(PurchaseEntry.items).joinedload(PurchaseItem.product)
        ).filter(PurchaseEntry.id == db_entry.id).first()

    # ✅ Ya NO asignamos balance, el esquema lo calcula solo
    return result  # FastAPI usará el response_model para validar y serializar

#get purchase enters 
@router.get("/purchase-entries", response_model=List[PurchaseEntryWithDetails])
def read_purchase_entries(
    skip: int = Query(0, ge=0, description="Registros a saltar"),
    limit: int = Query(50, ge=1, le=200, description="Máximo de registros a devolver"),
    status_filter: Optional[str] = Query(None, description="Filtrar por estado: pending, partial, paid"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    # 1. Construir query base
    query = db.query(PurchaseEntry)

    # 2. Filtro opcional por estado
    if status_filter:
        query = query.filter(PurchaseEntry.status == status_filter)

    # 3. Eager loading (evita el problema N+1)
    query = query.options(
        joinedload(PurchaseEntry.supplier),
        joinedload(PurchaseEntry.items).joinedload(PurchaseItem.product)
    )

    # 4. Ordenar: más reciente primero
    query = query.order_by(PurchaseEntry.entry_date.desc())

    # 5. Aplicar paginación y ejecutar
    entries = query.offset(skip).limit(limit).all()

    return entries
# Un proveedor 
@router.get("/purchase-entries/supplier/{supplier_id}", response_model=List[PurchaseEntryWithDetails])
def read_purchase_entries_by_supplier(
    supplier_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
    ):
    # 1. Verificar que el proveedor existe (mejor UX: 404 claro en vez de lista vacía)
    supplier = db.query(Supplier).filter(Supplier.id == supplier_id)

    if not supplier:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    # 2. Query con filtro por supplier_id
    entries = (
        db.query(PurchaseEntry).filter(PurchaseEntry.supplier_id == supplier_id).options(
            joinedload(PurchaseEntry.supplier),
            joinedload(PurchaseEntry.items).joinedload(PurchaseItem.product)
            )
        .order_by(PurchaseEntry.entry_date.desc())
        .offset(skip).limit(limit)
        .all()
        )
    
    return entries

from datetime import timedelta,date

# obtener entrdas entre dos fechas
@router.get("/purchase-entries/period", response_model=List[PurchaseEntryWithDetails])
def read_purchase_entries_by_period(
    start_date: date = Query(..., description="Fecha inicio (YYYY-MM-DD)"),
    end_date: date = Query(..., description="Fecha fin (YYYY-MM-DD)"),
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
     # 1. Validar que el rango sea lógico
    if start_date > end_date:
        raise HTTPException(
        status_code=400,
        detail="start_date no puede ser mayor que end_date"
        )
    # 2. Convertir fechas a datetime con horas extremas
    # start_date 00:00:00 → end_date 23:59:59.999999
    start_dt = datetime.combine(start_date, time.min) # 00:00:00
    end_dt = datetime.combine(end_date, time.max) # 23:59:59.999999

    # 3. Query
    entries = (
        db.query(PurchaseEntry)
        .filter(
        PurchaseEntry.entry_date >= start_dt,
        PurchaseEntry.entry_date <= end_dt
    )
    .options(
    joinedload(PurchaseEntry.supplier),
    joinedload(PurchaseEntry.items).joinedload(PurchaseItem.product)
    )
    .order_by(PurchaseEntry.entry_date.desc()).offset(skip).limit(limit).all()
    )
    
    return entries


@router.get("/products/{product_id}", response_model=ProductSchema)
def read_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
import os

@router.put("/products/{product_id}", response_model=ProductSchema)
async def update_product(
    product_id: int,
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    sku: Optional[str] = Form(None),
    price: Optional[float] = Form(None),
    cost: Optional[float] = Form(None),
    min_stock: Optional[int] = Form(None),
    category_id: Optional[int] = Form(None),
    has_inventory: Optional[bool] = Form(None),
    image: Optional[UploadFile] = Depends(get_optional_file),# archivo opcional,   # <-- Optional para que no sea obligatorio
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user),
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(404, "Product not found")




    # Validar SKU único si se cambia
    if sku and sku != product.sku:
        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing:
            raise HTTPException(400, "SKU already exists")
    
    # Actualizar campos simples
    if name is not None:
        product.name = name
    if description is not None:
        product.description = description
    if sku is not None:
        product.sku = sku
    if price is not None:
        product.price = price
    if cost is not None:
        product.cost = cost
    if min_stock is not None:
        product.min_stock = min_stock
    if category_id is not None:
        product.category_id = category_id
    if has_inventory is not None:
        product.has_inventory = has_inventory

    # Manejar imagen
    if image:
        allowed = ["image/png", "image/jpeg", "image/jpg"]
        if image.content_type not in allowed:
            raise HTTPException(400, "Invalid image format. Only PNG, JPG, JPEG allowed")

        current_sku = sku if sku else product.sku
        filename = f"{current_sku}.png"
        file_path = f"static/img/{filename}"

        # Eliminar imagen anterior si es distinta
        if product.image_url:
            old_filename = product.image_url.split("/")[-1]
            old_path = f"static/img/{old_filename}"
            if os.path.exists(old_path) and old_filename != filename:
                os.remove(old_path)

        os.makedirs("static/img", exist_ok=True)
        async with aiofiles.open(file_path, "wb") as out_file:
            content = await image.read()
            await out_file.write(content)

        product.image_url = f"/static/img/{filename}"

    # Si se activa has_inventory y no tiene stock, crear registro en WarehouseStock
    if has_inventory is True and not product.warehouse_stock:
        new_stock = WarehouseStock(product_id=product.id, quantity=0, min_stock=10)
        db.add(new_stock)

    db.commit()
    db.refresh(product)
    return product
    
from sqlalchemy.orm import joinedload

@router.get("/stock", response_model=List[WarehouseStockWithProduct])
def read_warehouse_stock(
    low_stock_only: bool = Query(False, description="Show only low stock items"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    # Carga eager de la relación 'product' para evitar consultas N+1
    query = db.query(WarehouseStock).join(Product).filter(Product.has_inventory == True)
    
    if low_stock_only:
        query = query.filter(WarehouseStock.quantity <= WarehouseStock.min_stock)
    
    stock = query.options(joinedload(WarehouseStock.product)).all()
    
    # Construye la respuesta usando el esquema Pydantic
    result = []
    for item in stock:
        result.append(WarehouseStockWithProduct(
            id=item.id,
            product_id=item.product_id,
            quantity=item.quantity,
            min_stock=item.min_stock,
            last_updated=item.last_updated,
            product=item.product   # ✅ ahora 'product' existe
        ))
    
    return result

#  NUEVO 
router.get("/low-stock", response_model=List[WarehouseStockWithProduct])
def get_low_stock(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    stock = db.query(WarehouseStock).join(Product).filter(
        Product.has_inventory == True,
        WarehouseStock.quantity < WarehouseStock.min_stock
    ).options(joinedload(WarehouseStock.product)).all()
    return stock

#  NUEVO 
@router.get("/stock/consolidated")
def get_consolidated_stock(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Stock consolidado de todos los productos en:
    - Almacén central
    - Cada punto de venta activo
    - Total global
    Solo accesible para ADMIN.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Solo administradores pueden ver el stock consolidado")

    # 1. Todos los POS activos (para las columnas)
    pos_locations = db.query(POSLocation).filter(POSLocation.is_active == True).order_by(POSLocation.name).all()
    pos_ids = [p.id for p in pos_locations]

    # 2. Todos los productos que manejan inventario
    productos = (
        db.query(Product)
        .filter(Product.has_inventory == True)
        .order_by(Product.name)
        .all()
    )

    # 3. Stock del almacén (mapa product_id -> quantity)
    warehouse_stock_rows = db.query(WarehouseStock).all()
    warehouse_map = {ws.product_id: ws.quantity for ws in warehouse_stock_rows}

    # 4. Stock de todos los POS (mapa compuesto (pos_id, product_id) -> quantity)
    pos_stock_rows = (
        db.query(POSStock)
        .filter(POSStock.pos_location_id.in_(pos_ids) if pos_ids else False)
        .all()
    )
    pos_stock_map = {}
    for ps in pos_stock_rows:
        pos_stock_map[(ps.pos_location_id, ps.product_id)] = ps.quantity

    # 5. Armar respuesta
    resultado = []
    for prod in productos:
        wh_qty = warehouse_map.get(prod.id, 0)

        pos_breakdown = []
        total_pos = 0
        for pos in pos_locations:
            qty = pos_stock_map.get((pos.id, prod.id), 0)
            pos_breakdown.append({
                "pos_id": pos.id,
                "pos_name": pos.name,
                "quantity": qty,
            })
            total_pos += qty

        total_global = wh_qty + total_pos

        # Estado del producto
        if total_global == 0:
            estado = "sin_stock"
        elif wh_qty <= prod.min_stock:
            estado = "bajo_almacen"
        elif any(pb["quantity"] == 0 for pb in pos_breakdown) and pos_breakdown:
            estado = "faltante_en_pos"
        else:
            estado = "ok"

        resultado.append({
            "product_id": prod.id,
            "sku": prod.sku,
            "name": prod.name,
            "category": prod.category.name if prod.category else None,
            "min_stock": prod.min_stock or 0,
            "price": prod.price,
            "has_inventory": prod.has_inventory,
            "warehouse_quantity": wh_qty,
            "pos_breakdown": pos_breakdown,
            "total_in_pos": total_pos,
            "total_global": total_global,
            "status": estado,
        })

    # 6. Resumen general
    total_products = len(resultado)
    sin_stock_global = sum(1 for r in resultado if r["status"] == "sin_stock")
    bajo_almacen = sum(1 for r in resultado if r["status"] == "bajo_almacen")
    faltantes_en_pos = sum(1 for r in resultado if r["status"] == "faltante_en_pos")

    return {
        "pos_locations": [{"id": p.id, "name": p.name} for p in pos_locations],
        "total_products": total_products,
        "summary": {
            "sin_stock_global": sin_stock_global,
            "bajo_almacen": bajo_almacen,
            "faltantes_en_pos": faltantes_en_pos,
        },
        "products": resultado,
    }








@router.put("/stock/{product_id}", response_model=WarehouseStockSchema)
def update_warehouse_stock(
    product_id: int,
    quantity: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    warehouse_stock = db.query(WarehouseStock).filter(
        WarehouseStock.product_id == product_id
    ).first()
    
    if not warehouse_stock:
        raise HTTPException(status_code=404, detail="Product stock not found")
    
    warehouse_stock.quantity = quantity
    db.commit()
    db.refresh(warehouse_stock)
    
    return warehouse_stock



#+++++++  transferir productos al pos ++++++++++++
@router.post("/transfer")
def transfer_to_pos(
    transfer: TransferCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user),
):
    # Validaciones
    product = db.query(Product).filter(Product.id == transfer.product_id).first()
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    if not product.has_inventory:
        raise HTTPException(400, "El producto no maneja inventario")

    warehouse_stock = db.query(WarehouseStock).filter(
        WarehouseStock.product_id == transfer.product_id
    ).first()
    if not warehouse_stock:
        raise HTTPException(404, "Producto no encontrado en almacén")
    if warehouse_stock.quantity < transfer.quantity:
        raise HTTPException(400, f"Stock insuficiente en almacén. Disponible: {warehouse_stock.quantity}")

    pos = db.query(POSLocation).filter(POSLocation.id == transfer.pos_location_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    # Crear transferencia
    db_transfer = TransferToPOS(
        warehouse_stock_id=warehouse_stock.id,
        pos_location_id=transfer.pos_location_id,
        product_id=transfer.product_id,
        quantity=transfer.quantity,
        transferred_by=current_user.id,
        status="pending",
    )

    # Restar del almacén
    warehouse_stock.quantity -= transfer.quantity

    db.add(db_transfer)
    db.commit()
    db.refresh(db_transfer)

    # Devolver un diccionario simple (sin TransferWithDetails)
    return {
        "id": db_transfer.id,
        "product_id": db_transfer.product_id,
        "pos_location_id": db_transfer.pos_location_id,
        "quantity": float(db_transfer.quantity),
        "status": db_transfer.status,
        "transfer_date": db_transfer.transfer_date.isoformat(),
        "transferred_by": db_transfer.transferred_by,
    }


# ver reportes de tranferencias 
@router.get("/transfers/report")
def get_transfers_report(
    start_date: str = Query(..., description="Fecha inicio (YYYY-MM-DD)"),
    end_date: str = Query(..., description="Fecha fin (YYYY-MM-DD)"),
    pos_id: Optional[int] = Query(None, description="Filtrar por POS (opcional)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user),
):
    """
    Genera un reporte de transferencias en un rango de fechas.
    Incluye el usuario que envió/recibió/canceló cada transferencia.
    """
    from datetime import datetime, time
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "Formato de fecha inválido. Use YYYY-MM-DD")

    start_dt = datetime.combine(start, time.min)
    end_dt = datetime.combine(end, time.max)

    query = db.query(TransferToPOS).filter(
        TransferToPOS.transfer_date >= start_dt,
        TransferToPOS.transfer_date <= end_dt,
    )
    if pos_id:
        query = query.filter(TransferToPOS.pos_location_id == pos_id)

    transfers = query.order_by(TransferToPOS.transfer_date.asc()).all()

    total = len(transfers)
    total_units = sum(t.quantity for t in transfers)
    pending = sum(1 for t in transfers if t.status == "pending")
    received = sum(1 for t in transfers if t.status == "received")
    cancelled = sum(1 for t in transfers if t.status == "cancelled")

    return {
        "date_range": f"{start_date} a {end_date}",
        "generated_by": current_user.full_name,
        "summary": {
            "total_transfers": total,
            "total_units": total_units,
            "pending": pending,
            "received": received,
            "cancelled": cancelled,
        },
        "transfers": [
            {
                "id": t.id,
                "product": t.product.name if t.product else None,
                "quantity": t.quantity,
                "pos_name": t.pos_location.name if t.pos_location else None,
                "status": t.status,
                "transfer_date": t.transfer_date.isoformat(),
                "sent_by": t.transferred_by,   # ID del usuario que envió
                # Si tienes campos para received_by/cancelled_by, agrégalos aquí
            }
            for t in transfers
        ],
    }

@router.get("/transfers/report/by-product")
def get_transfers_report_by_product(
    start_date: str = Query(..., description="Fecha inicio (YYYY-MM-DD)"),
    end_date: str = Query(..., description="Fecha fin (YYYY-MM-DD)"),
    pos_id: Optional[int] = Query(None, description="Filtrar por POS (opcional)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user),
):
    from datetime import datetime, time
    from sqlalchemy import func

    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "Formato de fecha inválido. Use YYYY-MM-DD")

    start_dt = datetime.combine(start, time.min)
    end_dt = datetime.combine(end, time.max)

    # Consulta base para agrupar por producto y POS
    query = db.query(
        TransferToPOS.product_id,
        TransferToPOS.pos_location_id,
        func.sum(TransferToPOS.quantity).label("total_quantity"),
        func.count(TransferToPOS.id).label("transfer_count"),
    ).filter(
        TransferToPOS.transfer_date >= start_dt,
        TransferToPOS.transfer_date <= end_dt,
    )

    if pos_id:
        query = query.filter(TransferToPOS.pos_location_id == pos_id)

    results = query.group_by(
        TransferToPOS.product_id,
        TransferToPOS.pos_location_id
    ).all()

    # Obtener productos y POS para nombres
    product_ids = list(set(r.product_id for r in results))
    pos_ids = list(set(r.pos_location_id for r in results))
    products = {p.id: p for p in db.query(Product).filter(Product.id.in_(product_ids)).all()}
    pos_locations = {p.id: p for p in db.query(POSLocation).filter(POSLocation.id.in_(pos_ids)).all()}

    # Agrupar por producto
    grouped = {}
    for r in results:
        if r.product_id not in grouped:
            prod = products.get(r.product_id)
            grouped[r.product_id] = {
                "product_id": r.product_id,
                "product_name": prod.name if prod else "—",
                "sku": prod.sku if prod else "—",
                "total_quantity": 0.0,
                "total_transfers": 0,
                "pos_breakdown": []
            }
        grouped[r.product_id]["pos_breakdown"].append({
            "pos_id": r.pos_location_id,
            "pos_name": pos_locations.get(r.pos_location_id).name if r.pos_location_id in pos_locations else "—",
            "quantity": float(r.total_quantity),
            "transfer_count": r.transfer_count,
        })
        grouped[r.product_id]["total_quantity"] += float(r.total_quantity)
        grouped[r.product_id]["total_transfers"] += r.transfer_count

    # Convertir a lista
    report = list(grouped.values())
    report.sort(key=lambda x: x["product_name"])

    return {
        "date_range": f"{start_date} a {end_date}",
        "generated_by": current_user.full_name,
        "pos_filter": pos_id,
        "total_products": len(report),
        "total_transfers": sum(r["total_transfers"] for r in report),
        "total_units": sum(r["total_quantity"] for r in report),
        "products": report,
        "pos_locations": [{"id": p.id, "name": p.name} for p in pos_locations.values()],
    }
#+++++++  Obtener todas las tramferencias  ++++++++++++

@router.get("/transfers", response_model=List[TransferWithDetails])
def read_transfers(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user)
):
    transfers = db.query(TransferToPOS).offset(skip).limit(limit).all()
    
    result = []
    for transfer in transfers:
        result.append(TransferWithDetails(
            id=transfer.id,
            product_id=transfer.product_id,
            pos_location_id=transfer.pos_location_id,
            quantity=transfer.quantity,
            warehouse_stock_id=transfer.warehouse_stock_id,
            transferred_by=transfer.transferred_by,
            transfer_date=transfer.transfer_date,
            status=transfer.status,
            product=transfer.product,
            pos_location=transfer.pos_location
        ))
    
    return result


from sqlalchemy import and_


@router.get("/transfers/pending", response_model=List[TransferResponse])
def read_pending_transfers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pending_only: bool = Query(False),  # Nuevo parámetro
):
    """
    Devuelve las transferencias pendientes o completadas para el POS del cajero autenticado.
    Solo accesible para CASHIER (para su propio POS) o ADMIN/WAREHOUSE.

    Parámetros:
        pending_only: Si es True, devuelve solo las transferencias pendientes. De lo contrario, todas las transferencias.
    """
  
    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        
        if pending_only:
            # Filtrar solo transferencias pendientes para el POS del cajero
            transfers = (
                db.query(Transfer)
                .options(
                    joinedload(Transfer.items).joinedload(TransferItem.product),
                    joinedload(Transfer.pos_location),
                    joinedload(Transfer.sent_by),
                )
                .filter(
                    and_(
                        Transfer.pos_location_id == current_user.pos_location_id,
                        Transfer.status == TransferStatus.PENDING.value,
                    ),
                )
                .order_by(Transfer.sent_at.asc())
                .all()
            )
        else:
            # Filtrar todas las transferencias para el POS del cajero
            transfers = (
                db.query(Transfer)
                .options(
                    joinedload(Transfer.items).joinedload(TransferItem.product),
                    joinedload(Transfer.pos_location),
                    joinedload(Transfer.sent_by),
                )
                .filter(
                    Transfer.pos_location_id == current_user.pos_location_id,
                )
                .order_by(Transfer.sent_at.asc())
                .all()
            )
    else:
        # Admin/warehouse ven todas las pendientes
        if pending_only:
            transfers = (
                db.query(Transfer)
                .options(
                    joinedload(Transfer.items).joinedload(TransferItem.product),
                    joinedload(Transfer.pos_location),
                    joinedload(Transfer.sent_by),
                )
                .filter(
                    Transfer.status == TransferStatus.PENDING.value,
                )
                .order_by(Transfer.sent_at.asc())
                .all()
            )
        else:
            transfers = (
                db.query(Transfer)
                .options(
                    joinedload(Transfer.items).joinedload(TransferItem.product),
                    joinedload(Transfer.pos_location),
                    joinedload(Transfer.sent_by),
                )
                .order_by(Transfer.sent_at.asc())
                .all()
            )
    print("devolviendo ", transfers)
    return [_to_transfer_response(t) for t in transfers]




'''@router.get("/transfers/pending", response_model=List[TransferResponse])
def read_pending_transfers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pending_only: bool = Query(False, description="Si es True, solo pendientes"),
):
    """
    Devuelve las transferencias del POS del cajero autenticado.
    - Si pending_only=True, solo las pendientes.
    - Si pending_only=False, todas (pendientes, recibidas, canceladas).
    """
    print("\n" + "="*60)
    print("🔍 read_pending_transfers")
    print(f"👤 Usuario: {current_user.username} | Rol: {current_user.role} | POS ID: {current_user.pos_location_id}")
    print(f"📌 pending_only: {pending_only}")

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            print("⚠️  Cajero sin POS asignado. Devolviendo []")
            return []
        query = db.query(Transfer).options(
            joinedload(Transfer.items).joinedload(TransferItem.product),
            joinedload(Transfer.pos_location),
            joinedload(Transfer.sent_by),
            joinedload(Transfer.received_by),
            joinedload(Transfer.cancelled_by),
        ).filter(Transfer.pos_location_id == current_user.pos_location_id)
    else:
        # Admin/warehouse: sin filtro de POS (ven todo)
        query = db.query(Transfer).options(
            joinedload(Transfer.items).joinedload(TransferItem.product),
            joinedload(Transfer.pos_location),
            joinedload(Transfer.sent_by),
            joinedload(Transfer.received_by),
            joinedload(Transfer.cancelled_by),
        )

    if pending_only:
        query = query.filter(Transfer.status == TransferStatus.PENDING.value)

    transfers = query.order_by(Transfer.sent_at.desc()).all()
    print(f"📦 Transferencias encontradas: {len(transfers)}")

    for t in transfers:
        print(f"  📄 {t.transfer_number} | Estado: {t.status} | POS: {t.pos_location_id} | Items: {len(t.items)}")

    response = [_to_transfer_response(t) for t in transfers]
    print(f"✅ Respuesta generada: {len(response)} transferencias")
    print("="*60 + "\n")
    return response'''


#  ====== Endpoint  transfer to pos =====================
@router.get("/transfers/pos/{pos_id}", response_model=List[TransferWithDetails])
def read_transfers_by_pos(
    pos_id: int,
    pending_only: bool = Query(False, description="Si es True, solo pendientes"),
    date_filter: str = Query(None, description="Fecha en formato YYYY-MM-DD para filtrar"),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Devuelve las transferencias de un POS, opcionalmente filtradas por fecha.
    """
    # Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    query = db.query(TransferToPOS).filter(TransferToPOS.pos_location_id == pos_id)

    if pending_only:
        query = query.filter(TransferToPOS.status == "pending")

    if date_filter:
        try:
            from datetime import datetime, time
            target_date = datetime.strptime(date_filter, "%Y-%m-%d").date()
            start = datetime.combine(target_date, time.min)
            end = datetime.combine(target_date, time.max)
            query = query.filter(
                TransferToPOS.transfer_date >= start,
                TransferToPOS.transfer_date <= end
            )
        except ValueError:
            raise HTTPException(400, "Formato de fecha inválido. Use YYYY-MM-DD")

    transfers = query.order_by(TransferToPOS.transfer_date.desc()).offset(skip).limit(limit).all()

    return [
        TransferWithDetails(
            id=t.id,
            product_id=t.product_id,
            pos_location_id=t.pos_location_id,
            quantity=t.quantity,
            warehouse_stock_id=t.warehouse_stock_id,
            transferred_by=t.transferred_by,
            transfer_date=t.transfer_date,
            status=t.status,
            product=t.product,
            pos_location=t.pos_location,
        )
        for t in transfers
    ]
    
    
    
# devuelve solo las pendientes 
@router.get("/transfers/pos/{pos_id}/pending-conduce")
def get_pending_conduce(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Devuelve todas las transferencias pendientes de un POS para generar un conduce.
    Incluye nombres de usuarios y POS, y el total de productos.
    """
    from models.user_models import User as UserModel
    from models.inventory_models import POSLocation

    # Validar permisos (admin, warehouse o cashier del POS)
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    # Obtener POS
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    # Obtener transferencias pendientes
    transfers = db.query(TransferToPOS).filter(
        TransferToPOS.pos_location_id == pos_id,
        TransferToPOS.status == "pending"
    ).order_by(TransferToPOS.transfer_date.asc()).all()

    # Obtener datos de productos y usuarios
    result = []
    total_items = 0
    for t in transfers:
        product = db.query(Product).filter(Product.id == t.product_id).first()
        enviado_por = db.query(UserModel).filter(UserModel.id == t.transferred_by).first()
        result.append({
            "id": t.id,
            "fecha": t.transfer_date.isoformat(),
            "producto": product.name if product else "—",
            "sku": product.sku if product else "—",
            "cantidad": float(t.quantity),
            "enviado_por": enviado_por.full_name if enviado_por else "—",
            "estado": t.status,
        })
        total_items += 1

    # Obtener cashier del POS (para la firma de recepción)
    cashier = db.query(UserModel).filter(
        UserModel.pos_location_id == pos_id,
        UserModel.role == "cashier"
    ).first()

    return {
        "pos_id": pos.id,
        "pos_nombre": pos.name,
        "pos_direccion": pos.address or "—",
        "total_transferencias": len(result),
        "total_productos": total_items,
        "fecha_generacion": datetime.utcnow().isoformat(),
        "generado_por": current_user.full_name,
        "cashier_nombre": cashier.full_name if cashier else None,
        "transferencias": result,
    }







@router.get("/transfers/pos/{pos_id}", response_model=List[TransferWithDetails])
def read_transfers_by_pos(
    pos_id: int,
    pending_only: bool = Query(False, description="Si es True, solo pendientes"),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Devuelve las transferencias de un POS específico.
    Solo el cajero de ese POS o admin/warehouse pueden acceder.
    """
    # Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    query = db.query(TransferToPOS).filter(TransferToPOS.pos_location_id == pos_id)
    if pending_only:
        query = query.filter(TransferToPOS.status == "pending")

    transfers = query.order_by(TransferToPOS.transfer_date.desc()).offset(skip).limit(limit).all()

    return [
        TransferWithDetails(
            id=t.id,
            product_id=t.product_id,
            pos_location_id=t.pos_location_id,
            quantity=t.quantity,
            warehouse_stock_id=t.warehouse_stock_id,
            transferred_by=t.transferred_by,
            transfer_date=t.transfer_date,
            status=t.status,
            product=t.product,
            pos_location=t.pos_location,
        )
        for t in transfers
    ] 
    
    
    
@router.post("/transfers/{transfer_id}/receive", response_model=TransferWithDetails)
def receive_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    transfer = db.query(TransferToPOS).filter(TransferToPOS.id == transfer_id).first()
    if not transfer:
        raise HTTPException(404, "Transferencia no encontrada")
    if transfer.status != "pending":
        raise HTTPException(400, f"La transferencia ya está en estado '{transfer.status}'")

    # Validar permisos: cashier del POS destino o admin
    if current_user.role == UserRole.CASHIER:
        if current_user.pos_location_id != transfer.pos_location_id:
            raise HTTPException(403, "Solo el cajero del POS destino puede recibir")
    elif current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Sin permisos")

    # SUMAR AL POS STOCK
    pos_stock = db.query(POSStock).filter(
        POSStock.pos_location_id == transfer.pos_location_id,
        POSStock.product_id == transfer.product_id,
    ).first()
    if pos_stock:
        pos_stock.quantity += transfer.quantity
    else:
        pos_stock = POSStock(
            pos_location_id=transfer.pos_location_id,
            product_id=transfer.product_id,
            quantity=transfer.quantity,
        )
        db.add(pos_stock)

    # Cambiar estado
    transfer.status = "received"
    db.commit()
    db.refresh(transfer)

    return TransferWithDetails(id=transfer.id,
            product_id=transfer.product_id,
            pos_location_id=transfer.pos_location_id,
            quantity=transfer.quantity,
            warehouse_stock_id=transfer.warehouse_stock_id,
            transferred_by=transfer.transferred_by,
            transfer_date=transfer.transfer_date,
            status=transfer.status,
            product=transfer.product,
            pos_location=transfer.pos_location,
            )



'''@router.post("/transfers/{transfer_id}/confirm", response_model=TransferWithDetails)
def confirm_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Confirma la recepción de una transferencia.
    Solo el cajero del POS destino puede confirmarla.
    """
    transfer = db.query(TransferToPOS).filter(TransferToPOS.id == transfer_id).first()
    if not transfer:
        raise HTTPException(404, "Transferencia no encontrada")
    if transfer.status != "pending":
        raise HTTPException(400, f"La transferencia ya está en estado '{transfer.status}'")

    # Validar permisos: solo el cajero del POS destino
    if current_user.role == UserRole.CASHIER:
        if current_user.pos_location_id != transfer.pos_location_id:
            raise HTTPException(403, "Solo el cajero del POS destino puede confirmar")
    elif current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Sin permisos")

    # Actualizar estado
    transfer.status = "received"
    # Si tienes un campo para el receptor, agrégalo (opcional)
    # transfer.received_by_id = current_user.id
    # transfer.received_at = datetime.utcnow()

    db.commit()
    db.refresh(transfer)

    return TransferWithDetails(
        id=transfer.id,
        product_id=transfer.product_id,
        pos_location_id=transfer.pos_location_id,
        quantity=transfer.quantity,
        warehouse_stock_id=transfer.warehouse_stock_id,
        transferred_by=transfer.transferred_by,
        transfer_date=transfer.transfer_date,
        status=transfer.status,
        product=transfer.product,
        pos_location=transfer.pos_location,
    )'''

def _to_transfer_with_details(transfer: TransferToPOS) -> dict:
    """Convierte una transferencia a un diccionario compatible con TransferWithDetails."""
    return {
        "id": transfer.id,
        "product_id": transfer.product_id,
        "pos_location_id": transfer.pos_location_id,
        "quantity": float(transfer.quantity),
        "warehouse_stock_id": transfer.warehouse_stock_id,
        "transferred_by": transfer.transferred_by,
        "transfer_date": transfer.transfer_date.isoformat(),
        "status": transfer.status,
        "product": transfer.product,      # objeto Product (SQLAlchemy)
        "pos_location": transfer.pos_location,  # objeto POSLocation
    }




@router.post("/transfers/{transfer_id}/cancel", response_model=TransferWithDetails)
def cancel_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cancela una transferencia.
    - Si está pendiente: devuelve el stock al almacén.
    - Si está recibida: verifica que el POS tenga stock suficiente para devolver
      la cantidad completa; si no, rechaza la cancelación.
    """
    
    
    print("CANCELANDO TRANSACCION ")
    transfer = db.query(TransferToPOS).filter(TransferToPOS.id == transfer_id).first()
    if not transfer:
        raise HTTPException(404, "Transferencia no encontrada")

    # Validar permisos
    if current_user.role == UserRole.CASHIER:
        if current_user.pos_location_id != transfer.pos_location_id:
            raise HTTPException(403, "Solo el cajero del POS destino puede cancelar")
    elif current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Sin permisos")

    # Caso 1: pendiente → devolver al almacén (sin tocar POS)
    if transfer.status == "pending":
        warehouse_stock = db.query(WarehouseStock).filter(
            WarehouseStock.id == transfer.warehouse_stock_id
        ).first()
        if warehouse_stock:
            warehouse_stock.quantity += transfer.quantity
        transfer.status = "cancelled"
        db.commit()
        db.refresh(transfer)
        return _to_transfer_with_details(transfer)

    # Caso 2: recibida → verificar stock en POS antes de devolver
    elif transfer.status == "received":
        pos_stock = db.query(POSStock).filter(
            POSStock.pos_location_id == transfer.pos_location_id,
            POSStock.product_id == transfer.product_id,
        ).first()

        if not pos_stock or pos_stock.quantity < transfer.quantity:
            disponible = pos_stock.quantity if pos_stock else 0
            raise HTTPException(
                400,
                f"No se puede cancelar: el POS solo tiene {disponible} unidades "
                f"de este producto, pero se necesitan {transfer.quantity} para "
                f"devolver la transferencia completa. Si ya se vendió parte del "
                f"producto, realiza una devolución manual."
            )

        # Restar del POS y sumar al almacén
        pos_stock.quantity -= transfer.quantity
        warehouse_stock = db.query(WarehouseStock).filter(
            WarehouseStock.id == transfer.warehouse_stock_id
        ).first()
        if warehouse_stock:
            warehouse_stock.quantity += transfer.quantity

        transfer.status = "cancelled"
        db.commit()
        db.refresh(transfer)
        return _to_transfer_with_details(transfer)

    else:
        raise HTTPException(400, f"La transferencia ya está en estado '{transfer.status}'")

@router.get("/transfers/report/{pos_id}")
def get_transfer_report(
    pos_id: int,
    date: str = Query(..., description="Fecha en formato YYYY-MM-DD"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Genera un reporte de transferencias recibidas en un POS en una fecha.
    Incluye firma digital (nombre del cajero que confirma).
    """
    from datetime import datetime, time
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "Formato de fecha inválido. Use YYYY-MM-DD")

    start = datetime.combine(target_date, time.min)
    end = datetime.combine(target_date, time.max)

    # Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    transfers = db.query(TransferToPOS).filter(
        TransferToPOS.pos_location_id == pos_id,
        TransferToPOS.transfer_date >= start,
        TransferToPOS.transfer_date <= end,
    ).order_by(TransferToPOS.transfer_date.asc()).all()

    total_items = len(transfers)
    total_units = sum(t.quantity for t in transfers)
    pending = sum(1 for t in transfers if t.status == "pending")
    received = sum(1 for t in transfers if t.status == "received")
    cancelled = sum(1 for t in transfers if t.status == "cancelled")

    # Obtener nombre del cajero que confirma (si es cashier)
    firmante = current_user.full_name if current_user.role == UserRole.CASHIER else "Admin"

    return {
        "pos_id": pos_id,
        "pos_name": transfers[0].pos_location.name if transfers else f"POS #{pos_id}",
        "date": date,
        "summary": {
            "total_transfers": total_items,
            "total_units": total_units,
            "pending": pending,
            "received": received,
            "cancelled": cancelled,
        },
        "firmante": firmante,
        "generated_at": datetime.utcnow().isoformat(),
        "transfers": [
            {
                "id": t.id,
                "product": t.product.name,
                "quantity": t.quantity,
                "status": t.status,
                "transfer_date": t.transfer_date.isoformat(),
            }
            for t in transfers
        ],
    }

@router.post("/transfers/{transfer_id}/cancel-received", response_model=TransferWithDetails)
def cancel_received_transfer(
    transfer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cancela una transferencia que ya fue recibida.
    Verifica que el POS tenga stock suficiente para devolver la cantidad completa.
    Si ya se vendió parte del producto, rechaza la cancelación.
    """
    transfer = db.query(TransferToPOS).filter(TransferToPOS.id == transfer_id).first()
    if not transfer:
        raise HTTPException(404, "Transferencia no encontrada")
    if transfer.status != "received":
        raise HTTPException(400, f"Solo se pueden cancelar transferencias recibidas. Estado actual: '{transfer.status}'")

    # Validar permisos
    if current_user.role == UserRole.CASHIER:
        if current_user.pos_location_id != transfer.pos_location_id:
            raise HTTPException(403, "Solo el cajero del POS destino puede cancelar")
    elif current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Sin permisos")

    # 🔍 VERIFICAR STOCK EN EL POS ANTES DE DEVOLVER
    pos_stock = db.query(POSStock).filter(
        POSStock.pos_location_id == transfer.pos_location_id,
        POSStock.product_id == transfer.product_id
    ).first()

    if not pos_stock or pos_stock.quantity < transfer.quantity:
        disponible = pos_stock.quantity if pos_stock else 0
        raise HTTPException(
            400,
            f"No se puede cancelar: el POS solo tiene {disponible} unidades "
            f"de este producto, pero se necesitan {transfer.quantity} para "
            f"devolver la transferencia completa. Si ya se vendió parte del "
            f"producto, realiza una devolución manual."
        )

    # Revertir stock: devolver al almacén y restar del POS
    warehouse_stock = db.query(WarehouseStock).filter(
        WarehouseStock.id == transfer.warehouse_stock_id
    ).first()
    if warehouse_stock:
        warehouse_stock.quantity += transfer.quantity

    pos_stock.quantity -= transfer.quantity

    # Actualizar estado
    transfer.status = "cancelled"
    db.commit()
    db.refresh(transfer)

    return TransferWithDetails(
        id=transfer.id,
        product_id=transfer.product_id,
        pos_location_id=transfer.pos_location_id,
        quantity=transfer.quantity,
        warehouse_stock_id=transfer.warehouse_stock_id,
        transferred_by=transfer.transferred_by,
        transfer_date=transfer.transfer_date,
        status=transfer.status,
        product=transfer.product,
        pos_location=transfer.pos_location,
    )


# ==================== STOCK CONSOLIDADO ====================
'''@router.post("/transfers/{transfer_id}/cancel", response_model=TransferResponse)
def cancel_transfer(
    transfer_id: int,
    reason: Optional[str] = Query(None, description="Motivo de la cancelación"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    
    
    print("LEJOS PERO RESPONDO :")
    transfer = _cargar_transfer_completa(db, transfer_id)
    if not transfer:
        raise HTTPException(404, "Transferencia no encontrada")
    if transfer.status != TransferStatus.PENDING.value:
        raise HTTPException(400, f"No se puede cancelar una transferencia en estado '{transfer.status}'")

    # Permisos: quien la envió (warehouse) o admin
    if current_user.role == UserRole.ADMIN:
        pass  # admin siempre puede
    elif current_user.id == transfer.sent_by_id:
        pass  # el que la envió puede cancelarla
    elif current_user.role == UserRole.CASHIER and current_user.pos_location_id == transfer.pos_location_id:
        pass  # el cashier del POS destino también puede rechazarla
    else:
        raise HTTPException(403, "Sin permisos para cancelar esta transferencia")

    # Devolver stock al almacén
    for item in transfer.items:
        ws = db.query(WarehouseStock).filter(
            WarehouseStock.product_id == item.product_id
        ).first()
        if ws:
            ws.quantity += item.quantity
        else:
            # Si no existe, crear (raro, pero por seguridad)
            db.add(WarehouseStock(product_id=item.product_id, quantity=item.quantity))

    transfer.status = TransferStatus.CANCELLED.value
    transfer.cancelled_by_id = current_user.id
    transfer.cancelled_at = datetime.utcnow()
    transfer.cancelled_reason = reason or "Cancelada por el usuario"

    db.commit()
    db.refresh(transfer)
    return _to_transfer_response(_cargar_transfer_completa(db, transfer.id))'''









import csv
import io
from fastapi import UploadFile, File
from fastapi.responses import StreamingResponse

# ==================== IMPORTAR / EXPORTAR PRODUCTOS ====================

from decimal import Decimal


@router.get("/products/export")
def export_products_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user),
):
    """Exporta todos los productos a un archivo CSV."""
    products = db.query(Product).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "sku", "name", "description", "price", "cost",
        "min_stock", "category_id", "has_inventory"
    ])

    for p in products:
        writer.writerow([
            p.sku,
            p.name,
            p.description or "",
            float(p.price) if p.price is not None else "",
            float(p.cost) if p.cost is not None else "",
            float(p.min_stock) if p.min_stock is not None else 0,
            p.category_id or "",
            "true" if p.has_inventory else "false",
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=productos.csv"}
    )





@router.post("/products/import")
def import_products_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_warehouse_user),
):
    """Importa productos desde un archivo CSV."""
    if not file.filename.endswith(".csv"):
        raise HTTPException(400, "El archivo debe ser CSV")

    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))

    created = 0
    updated = 0
    errors = []

    for row_num, row in enumerate(reader, start=2):
        try:
            sku = row["sku"].strip()
            if not sku:
                errors.append(f"Fila {row_num}: SKU vacío")
                continue

            # Verificar si ya existe
            product = db.query(Product).filter(Product.sku == sku).first()
            if product:
                # Actualizar
                product.name = row.get("name", product.name)
                product.description = row.get("description", product.description)
                product.price = float(row["price"]) if row.get("price") else product.price
                product.cost = float(row["cost"]) if row.get("cost") else product.cost
                product.min_stock = int(row["min_stock"]) if row.get("min_stock") else product.min_stock
                product.category_id = int(row["category_id"]) if row.get("category_id") else product.category_id
                product.has_inventory = row.get("has_inventory", "true").lower() == "true"
                updated += 1
            else:
                # Crear
                product = Product(
                    sku=sku,
                    name=row["name"].strip(),
                    description=row.get("description", "").strip() or None,
                    price=float(row["price"]) if row.get("price") else float("0"),
                    cost=float(row["cost"]) if row.get("cost") else None,
                    min_stock=float(row["min_stock"]) if row.get("min_stock") else float("0"),
                    category_id=int(row["category_id"]) if row.get("category_id") else None,
                    has_inventory=row.get("has_inventory", "true").lower() == "true",
                )
                db.add(product)
                created += 1
        except Exception as e:
            errors.append(f"Fila {row_num}: {str(e)}")

    db.commit()
    return {
        "created": created,
        "updated": updated,
        "errors": errors,
        "message": f"Importación completada: {created} creados, {updated} actualizados"
    }
