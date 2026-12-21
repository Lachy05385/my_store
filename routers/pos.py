from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session,joinedload
from database.database import get_db
from models.user_models import User, UserRole
from models.inventory_models import POSLocation, POSStock, Product
from models.cash_models import Sale, SaleItem, CashRegister
from schemas.inventory_schemas import POSLocationCreate, POSLocation as POSLocationSchema, POSStockWithProduct,POSLocationUpdate
from schemas.cash_schemas import SaleCreate, SaleItemBase, SaleWithDetails, SaleItemCreate,SaleResponse,ClientBase
from decimal import Decimal
from models.cash_models import Sale, SaleItem, Client
from routers.auth import get_current_user, require_admin
from datetime import datetime, time
from schemas.cash_schemas import (
    SaleCreate,
    SaleResponse,
    BatchSaleClose,
    BatchSaleResponse,
    SaleItemCreate,
)

router = APIRouter(prefix="/pos", tags=["point-of-sale"])

@router.post("/locations", response_model=POSLocationSchema)
def create_pos_location(
    location: POSLocationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Not enough permissions")

    db_location = POSLocation(
        name=location.name,
        address=location.address,
        pos_type=location.pos_type or "products",
    )
    db.add(db_location)
    db.commit()
    db.refresh(db_location)

    # Crear caja registradora
    cash_register = CashRegister(pos_location_id=db_location.id)
    db.add(cash_register)
    db.commit()

    return db_location






@router.get("/locations", response_model=List[POSLocationSchema])
def read_pos_locations(
    active_only: bool = Query(True, description="Show only active locations"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    query = db.query(POSLocation)
    
    if active_only:
        query = query.filter(POSLocation.is_active == True)
    
    locations = query.all()
    return locations

@router.get("/{pos_id}/stock", response_model=List[POSStockWithProduct])
def read_pos_stock(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    print(current_user.role)
    # Verificar que el usuario tenga acceso a este POS
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(status_code=403, detail="Access denied to this POS location")
    
    # Verificar que el POS existe
    pos_location = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos_location:
        raise HTTPException(status_code=404, detail="POS location not found")
    
    stock_items = db.query(POSStock).filter(POSStock.pos_location_id == pos_id).all()
    
    result = []
    for item in stock_items:
        result.append(POSStockWithProduct(
            id=item.id,
            product_id=item.product_id,
            pos_location_id=item.pos_location_id,
            quantity=item.quantity,
            last_updated=item.last_updated,
            product=item.product,         # ⭐ ahora existe
            pos_location=item.pos_location  # ⭐ ahora existe
            
        ))
    
    return result



@router.get("/{pos_id}/catalog")
def get_pos_catalog(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # ... validaciones de permisos ...

    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    pos_stocks = db.query(POSStock).filter(POSStock.pos_location_id == pos_id).all()
    stock_map = {s.product_id: float(s.quantity) for s in pos_stocks}

    if pos.pos_type == "products":
        products = db.query(Product).options(joinedload(Product.category)).filter(
            Product.has_inventory == True
        ).all()
        products = [p for p in products if stock_map.get(p.id, 0) > 0]
    elif pos.pos_type == "services":
        products = db.query(Product).options(joinedload(Product.category)).filter(
            Product.has_inventory == False
        ).all()
    else:
        products_with_stock = [
            p for p in db.query(Product).options(joinedload(Product.category)).filter(
                Product.has_inventory == True
            ).all()
            if stock_map.get(p.id, 0) > 0
        ]
        services = db.query(Product).options(joinedload(Product.category)).filter(
            Product.has_inventory == False
        ).all()
        products = products_with_stock + services

    result = []
    for p in products:
        stock = stock_map.get(p.id, 0)
        result.append({
            "id": p.id,
            "name": p.name,
            "sku": p.sku,
            "price": float(p.price) if p.price else 0,
            "has_inventory": p.has_inventory,
            "stock": stock if p.has_inventory else None,
            "category_id": p.category_id,
            "category_name": p.category.name if p.category else "Sin categoría",
        })

    return result




from decimal import Decimal






# OBTENER SEREVICIOS EN POS 
@router.get("/{pos_id}/services")
def get_pos_services(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Devuelve los productos que no manejan inventario (servicios) para vender en el POS.
    """
    # Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    # Obtener productos sin inventario
    services = db.query(Product).filter(Product.has_inventory == False).all()

    return [
        {
            "id": p.id,
            "name": p.name,
            "sku": p.sku,
            "price": float(p.price) if p.price else 0,
            "has_inventory": False,
        }
        for p in services
    ]






'''@router.post("/{pos_id}/sale", response_model=SaleResponse)
def create_sale(
    pos_id: int,
    sale: SaleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Validar POS
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    # 2. Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # 3. Validar stock y calcular total
    total = Decimal("0.0")
    items_data = []

    for item in sale.items:
        # Obtener producto
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(404, f"Producto {item.product_id} no encontrado")

        # Validar stock SOLO si el producto maneja inventario
        if product.has_inventory:
            pos_stock = db.query(POSStock).filter(
                POSStock.pos_location_id == pos_id,
                POSStock.product_id == item.product_id,
            ).first()
            if not pos_stock or Decimal(str(pos_stock.quantity)) < Decimal(str(item.quantity)):
                raise HTTPException(
                    400,
                    f"Stock insuficiente para '{product.name}'. "
                    f"Disponible: {pos_stock.quantity if pos_stock else 0}"
                )

        # Calcular subtotal
        precio = Decimal(str(product.price))
        cantidad = Decimal(str(item.quantity))
        subtotal = precio * cantidad
        total += subtotal

        items_data.append({
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": precio,
            "subtotal": subtotal,
            "product_name": product.name,
            "has_inventory": product.has_inventory,
        })

    # 4. Validar pagos
    cash = Decimal(str(sale.cash_amount or 0))
    transfer = Decimal(str(sale.transfer_amount or 0))
    total_paid = cash + transfer

    if total_paid < total:
        raise HTTPException(
            400,
            f"Pago insuficiente. Total: {total}, recibido: {total_paid}"
        )
    change = (total_paid - total).quantize(Decimal("0.01"))

    # 5. Crear la venta
    db_sale = Sale(
        pos_location_id=pos_id,
        cashier_id=current_user.id,
        total_amount=total,
        cash_amount=cash,
        transfer_amount=transfer,
        change_given=change,
        sale_type="individual",
        notes=sale.notes,
    )
    db.add(db_sale)
    db.flush()  # para obtener el id

    # 6. Crear items y actualizar stock (solo si el producto tiene inventario)
    sale_items_response = []

    for item_data in items_data:
        db_item = SaleItem(
            sale_id=db_sale.id,
            product_id=item_data["product_id"],
            quantity=item_data["quantity"],
            unit_price=item_data["unit_price"],
            subtotal=item_data["subtotal"],
        )
        db.add(db_item)
        db.flush()  # para obtener el id del item

        # Actualizar stock en el POS solo si el producto tiene inventario
        if item_data["has_inventory"]:
            pos_stock = db.query(POSStock).filter(
                POSStock.pos_location_id == pos_id,
                POSStock.product_id == item_data["product_id"],
            ).first()
            if pos_stock:
                pos_stock.quantity -= Decimal(str(item_data["quantity"]))

        sale_items_response.append({
            "id": db_item.id,
            "product_id": db_item.product_id,
            "quantity": db_item.quantity,
            "unit_price": float(db_item.unit_price),
            "subtotal": float(db_item.subtotal),
            "product_name": item_data["product_name"],
        })

    # 7. Actualizar caja (solo efectivo)
    
    cash_register = db.query(CashRegister).filter(
    CashRegister.pos_location_id == pos_id
    ).first()
    if cash_register:
        # Convertir current_balance a Decimal antes de sumar
        balance_actual = Decimal(str(cash_register.current_balance))
        cash_register.current_balance = balance_actual + cash
        
    
    

    db.commit()
    db.refresh(db_sale)

    # 8. Respuesta
    return SaleResponse(
        id=db_sale.id,
        pos_location_id=db_sale.pos_location_id,
        cashier_id=db_sale.cashier_id,
        total_amount=float(db_sale.total_amount),
        cash_amount=float(db_sale.cash_amount),
        transfer_amount=float(db_sale.transfer_amount),
        change_given=float(db_sale.change_given),
        sale_type=db_sale.sale_type,
        notes=db_sale.notes,
        sale_date=db_sale.sale_date,
        items=sale_items_response,
        cashier_name=current_user.full_name,
        pos_location_name=pos.name,
    )

'''

'''# create sale 2do
@router.post("/{pos_id}/sale", response_model=SaleResponse)
def create_sale(
    pos_id: int,
    sale: SaleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # ... validaciones existentes (POS, permisos) ...

    # ← NUEVO: Validar crédito
    is_credit = sale.sale_type == "credit"
    client = None
    if is_credit:
        if not sale.client_id:
            raise HTTPException(400, "Se requiere client_id para venta a crédito")
        client = db.query(Client).filter(
            Client.id == sale.client_id,
            Client.is_active == True
        ).first()
        if not client:
            raise HTTPException(404, "Cliente no encontrado")

    # ... validar stock y calcular total (código existente) ...

    # ← MODIFICADO: Validación de pagos según tipo
    cash = Decimal(str(sale.cash_amount or 0))
    transfer = Decimal(str(sale.transfer_amount or 0))
    total_paid = cash + transfer

    if is_credit:
        if total_paid > total:
            raise HTTPException(400, f"Pago ({total_paid}) no puede ser mayor al total ({total})")
        change = Decimal("0.00")
    else:
        if total_paid < total:
            raise HTTPException(
                400,
                f"Pago insuficiente. Total: {total}, recibido: {total_paid}"
            )
        change = (total_paid - total).quantize(Decimal("0.01"))

    # ← MODIFICADO: Crear venta con client_id y sale_type
    db_sale = Sale(
        pos_location_id=pos_id,
        cashier_id=current_user.id,
        total_amount=total,
        cash_amount=cash,
        transfer_amount=transfer,
        change_given=change,
        sale_type="credit" if is_credit else "individual",
        notes=sale.notes,
        client_id=sale.client_id if is_credit else None,   # ← NUEVO
    )
    # ... resto del código (items, stock, cash register) ...

    # ← MODIFICADO: Respuesta
    balance = float(total - cash - transfer) if is_credit else 0.0
    return SaleResponse(
        # ... campos existentes ...
        client_id=db_sale.client_id,
        client_name=client.name if client else None,
        balance=balance,
    )'''


# venta a credito
# venta a credito
@router.post("/{pos_id}/sale", response_model=SaleResponse)
def create_sale(
    pos_id: int,
    sale: SaleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Validar POS
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    # 2. Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # 3. Determinar si es venta a crédito
    is_credit = sale.sale_type == "credit"

    # 4. Si es crédito, validar cliente
    client = None
    if is_credit:
        if not sale.client_id:
            raise HTTPException(400, "Se requiere client_id para ventas a crédito")
        client = db.query(Client).filter(
            Client.id == sale.client_id,
            Client.is_active == True
        ).first()
        if not client:
            raise HTTPException(404, "Cliente no encontrado o inactivo")

    # 5. Validar stock y calcular total
    total = Decimal("0.0")
    items_data = []

    for item in sale.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(404, f"Producto {item.product_id} no encontrado")

        if product.has_inventory:
            pos_stock = db.query(POSStock).filter(
                POSStock.pos_location_id == pos_id,
                POSStock.product_id == item.product_id,
            ).first()
            if not pos_stock or Decimal(str(pos_stock.quantity)) < Decimal(str(item.quantity)):
                raise HTTPException(
                    400,
                    f"Stock insuficiente para '{product.name}'. "
                    f"Disponible: {pos_stock.quantity if pos_stock else 0}"
                )

        precio = Decimal(str(product.price))
        cantidad = Decimal(str(item.quantity))
        subtotal = precio * cantidad
        total += subtotal

        items_data.append({
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": precio,
            "subtotal": subtotal,
            "product_name": product.name,
            "has_inventory": product.has_inventory,
        })

    # 6. Validar pagos según tipo de venta
    cash = Decimal(str(sale.cash_amount or 0))
    transfer = Decimal(str(sale.transfer_amount or 0))
    total_paid = cash + transfer

    if is_credit:
        # Crédito: el pago no puede superar el total, pero puede ser menor o cero
        if total_paid > total:
            raise HTTPException(
                400,
                f"El pago ({total_paid}) no puede ser mayor al total ({total})"
            )
        change = Decimal("0.00")
        balance = (total - total_paid).quantize(Decimal("0.01"))
    else:
        # Venta normal: debe pagar el total completo
        if total_paid < total:
            raise HTTPException(
                400,
                f"Pago insuficiente. Total: {total}, recibido: {total_paid}"
            )
        change = (total_paid - total).quantize(Decimal("0.01"))
        balance = Decimal("0.00")

    # 6.1 Efectivo NETO que realmente entra a la caja
    #     = lo recibido - el vuelto entregado.
    #     En crédito, change siempre es 0 → cash_neto = lo que el cliente pagó en efectivo
    #     (o 0 si no pagó nada). En contado, cash_neto = total - transfer.
    cash_neto = (cash - change).quantize(Decimal("0.01"))

    # 7. Crear la venta
    db_sale = Sale(
        pos_location_id=pos_id,
        cashier_id=current_user.id,
        total_amount=total,
        cash_amount=cash_neto,      # ✅ efectivo real que quedó en caja
        transfer_amount=transfer,
        change_given=change,        # se guarda el vuelto para el vale impreso
        sale_type=sale.sale_type,
        notes=sale.notes,
        client_id=sale.client_id if is_credit else None,
        balance=balance,
    )
    db.add(db_sale)
    db.flush()

    # 8. Crear items y actualizar stock
    sale_items_response = []
    for item_data in items_data:
        db_item = SaleItem(
            sale_id=db_sale.id,
            product_id=item_data["product_id"],
            quantity=item_data["quantity"],
            unit_price=item_data["unit_price"],
            subtotal=item_data["subtotal"],
        )
        db.add(db_item)
        db.flush()

        if item_data["has_inventory"]:
            pos_stock = db.query(POSStock).filter(
                POSStock.pos_location_id == pos_id,
                POSStock.product_id == item_data["product_id"],
            ).first()
            if pos_stock:
                pos_stock.quantity -= Decimal(str(item_data["quantity"]))

        sale_items_response.append({
            "id": db_item.id,
            "product_id": db_item.product_id,
            "quantity": db_item.quantity,
            "unit_price": float(db_item.unit_price),
            "subtotal": float(db_item.subtotal),
            "product_name": item_data["product_name"],
        })

    # 9. Actualizar caja con el efectivo NETO
    cash_register = db.query(CashRegister).filter(
        CashRegister.pos_location_id == pos_id
    ).first()
    if cash_register:
        balance_actual = Decimal(str(cash_register.current_balance))
        cash_register.current_balance = balance_actual + cash_neto   # ✅ neto

    db.commit()
    db.refresh(db_sale)

    # 10. Respuesta
    return SaleResponse(
        id=db_sale.id,
        pos_location_id=db_sale.pos_location_id,
        cashier_id=db_sale.cashier_id,
        total_amount=float(db_sale.total_amount),
        cash_amount=float(db_sale.cash_amount),
        transfer_amount=float(db_sale.transfer_amount),
        change_given=float(db_sale.change_given),
        sale_type=db_sale.sale_type,
        notes=db_sale.notes,
        sale_date=db_sale.sale_date,
        items=sale_items_response,
        cashier_name=current_user.full_name,
        pos_location_name=pos.name,
        client_id=db_sale.client_id,
        client_name=client.name if client else None,
        balance=float(balance),
    )

from schemas.cash_schemas import PhysicalCountClose
from models.inventory_models import POSStock, Product
from models.cash_models import Sale, SaleItem, CashRegister

@router.post("/{pos_id}/physical-count-close")
def physical_count_close(
    pos_id: int,
    data: PhysicalCountClose,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cierre por conteo físico de inventario.
    Registra las ventas no capturadas como una venta con tipo 'physical_count'
    y actualiza el stock del POS.
    """
    # Validar POS y permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    # Obtener stock actual del POS
    pos_stocks = db.query(POSStock).filter(POSStock.pos_location_id == pos_id).all()
    stock_map = {s.product_id: s for s in pos_stocks}

    # Calcular diferencias y total de venta
    sales_detected = []
    total_sales_amount = 0.0
    total_items_sold = 0
    
    for item in data.items:
        stock = stock_map.get(item.product_id)
        if not stock:
            continue

        system_quantity = float(stock.quantity)
        counted = float(item.counted_quantity)

        # Validar que no haya sobrante (contado > sistema)
        if counted > system_quantity:
            raise HTTPException(
                400,
                f"El conteo físico del producto ID {item.product_id} no puede ser mayor al stock del sistema ({system_quantity})"
            )

        difference = system_quantity - counted  # positivo = vendido/no registrado

        if difference > 0:
            product = db.query(Product).filter(Product.id == item.product_id).first()
            if product:
                price = float(product.price)
                subtotal = difference * price
                sales_detected.append({
                    "product_id": item.product_id,
                    "product_name": product.name,
                    "quantity": difference,
                    "unit_price": price,
                    "subtotal": subtotal,
                })
                total_sales_amount += subtotal
                total_items_sold += difference

        # Actualizar el stock al conteo físico
        stock.quantity = counted

    # Crear venta con tipo "physical_count"
    if sales_detected:
        adjustment_sale = Sale(
            pos_location_id=pos_id,
            cashier_id=current_user.id,
            total_amount=total_sales_amount,
            cash_amount=total_sales_amount,  # Asumimos pago en efectivo
            transfer_amount=0,
            change_given=0,
            sale_type="physical_count",
            notes=data.notes or "Cierre por conteo físico",
        )
        db.add(adjustment_sale)
        db.flush()

        for item in sales_detected:
            db.add(SaleItem(
                sale_id=adjustment_sale.id,
                product_id=item["product_id"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
                subtotal=item["subtotal"],
            ))

        # Sumar a la caja (efectivo)
        register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
        if register:
            register.current_balance += total_sales_amount

    # Si se proporciona efectivo contado, actualizar la caja (opcional)
    if data.cash_counted is not None:
        register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
        if register:
            register.current_balance = data.cash_counted

    db.commit()

    return {
        "pos_id": pos_id,
        "pos_name": pos.name,
        "total_items_sold": total_items_sold,
        "total_sales_amount": total_sales_amount,
        "sales_detected": sales_detected,
        "message": "Cierre por conteo físico registrado correctamente. Ventas sumadas al efectivo de la caja."
    }








from datetime import datetime, time
from sqlalchemy import func

@router.post("/{pos_id}/batch-sale")
def create_batch_sale(
    pos_id: int,
    data: BatchSaleClose,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Validar POS y permisos
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # Rango del día
    today = datetime.today().date()
    start = datetime.combine(today, time.min)
    end = datetime.combine(today, time.max)

    # Suma de ventas individuales del día
    total_individual = (
        db.query(func.sum(Sale.total_amount))
        .filter(
            Sale.pos_location_id == pos_id,
            Sale.sale_date >= start,
            Sale.sale_date <= end,
            Sale.sale_type == "individual",
        )
        .scalar()
    ) or 0.0

    # Lo que el cajero declara al cierre
    total_declarado = data.cash_amount + data.transfer_amount
    diferencia = round(total_declarado - total_individual, 2)

    # Crear registro de cierre (tipo batch)
    db_sale = Sale(
        pos_location_id=pos_id,
        cashier_id=current_user.id,
        total_amount=total_declarado,
        cash_amount=data.cash_amount,
        transfer_amount=data.transfer_amount,
        change_given=0.0,
        sale_type="batch",
        notes=f"Cierre de caja. Diferencia: {diferencia}",
    )
    db.add(db_sale)

    # Actualizar caja con el efectivo declarado
    cash_register = db.query(CashRegister).filter(
        CashRegister.pos_location_id == pos_id
    ).first()
    if cash_register:
        cash_register.current_balance += data.cash_amount

    db.commit()
    db.refresh(db_sale)

    return {
        "id": db_sale.id,
        "pos_location_id": pos_id,
        "total_amount": db_sale.total_amount,
        "cash_amount": db_sale.cash_amount,
        "transfer_amount": db_sale.transfer_amount,
        "sale_type": "batch",
        "sale_date": db_sale.sale_date,
        "total_individual_sales": total_individual,
        "difference": diferencia,
        "message": "Cierre registrado. Diferencia: " + str(diferencia) if diferencia != 0 else "Cierre perfecto",
    }




@router.get("/{pos_id}/sales", response_model=List[SaleResponse])
def read_pos_sales(
    pos_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Validar POS y permisos
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # Obtener ventas con eager loading de items y relaciones
    sales = (
        db.query(Sale)
        .options(
            joinedload(Sale.sale_items).joinedload(SaleItem.product),
            joinedload(Sale.cashier),
        )
        .filter(Sale.pos_location_id == pos_id)
        .order_by(Sale.sale_date.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Construir respuesta manualmente
    result = []
    for sale in sales:
        items_data = []
        for item in sale.sale_items:
            items_data.append({
                "id": item.id,
                "product_id": item.product_id,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "subtotal": item.subtotal,
                "product_name": item.product.name if item.product else None,
            })

        result.append({
            "id": sale.id,
            "pos_location_id": sale.pos_location_id,
            "cashier_id": sale.cashier_id,
            "total_amount": sale.total_amount,
            "cash_amount": sale.cash_amount,
            "transfer_amount": sale.transfer_amount,
            "change_given": sale.change_given,
            "sale_type": sale.sale_type,
            "notes": sale.notes,
            "sale_date": sale.sale_date,
            "items": items_data,
            "cashier_name": sale.cashier.full_name if sale.cashier else None,
            "pos_location_name": pos.name,
        })

    return result

@router.get("/{pos_id}/cash-summary")
def get_cash_summary(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Validar permisos
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    cash_register = db.query(CashRegister).filter(
        CashRegister.pos_location_id == pos_id
    ).first()

    # Totales del día (opcional)
    from datetime import datetime, time
    today = datetime.today().date()
    start = datetime.combine(today, time.min)
    end = datetime.combine(today, time.max)

    sales_today = (
        db.query(
            func.sum(Sale.total_amount).label("total"),
            func.sum(Sale.cash_amount).label("cash"),
            func.sum(Sale.transfer_amount).label("transfer"),
        )
        .filter(
            Sale.pos_location_id == pos_id,
            Sale.sale_date >= start,
            Sale.sale_date <= end,
        )
        .first()
    )

    return {
        "pos_location_id": pos_id,
        "pos_location_name": pos.name,
        "current_balance": cash_register.current_balance if cash_register else 0.0,
        "today": {
            "total_sales": float(sales_today.total or 0),
            "cash": float(sales_today.cash or 0),
            "transfer": float(sales_today.transfer or 0),
        },
    }



@router.put("/locations/{pos_id}", response_model=POSLocationSchema)
def update_pos_location(
    pos_id: int,
    location: POSLocationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(status_code=404, detail="POS location not found")

    data = location.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(pos, field, value)

    db.commit()
    db.refresh(pos)
    return pos


@router.delete("/locations/{pos_id}")
def delete_pos_location(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(status_code=404, detail="POS location not found")

    # ⚠️ Verificar que no tenga ventas
    from models.cash_models import Sale
    ventas = db.query(Sale).filter(Sale.pos_location_id == pos_id).count()
    if ventas > 0:
        raise HTTPException(status_code=400, detail=f"No se puede eliminar: tiene {ventas} venta(s) asociada(s)")

    # Soft delete
    pos.is_active = False
    db.commit()
    return {"message": f"POS '{pos.name}' desactivado"}



