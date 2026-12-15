from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from decimal import Decimal
from datetime import datetime
from typing import List, Optional

from database.database import get_db
from models.user_models import User, UserRole
from models.inventory_models import (
    ProductReturn, ReturnReason, ReturnStatus,
    POSLocation, POSStock, WarehouseStock, Product,
)
from schemas.inventory_schemas import (
    ProductReturnCreate, ProductReturnAuthorize, ProductReturnResponse,
)
from routers.auth import get_current_user

router = APIRouter(prefix="/returns", tags=["returns"])


def _to_return_response(r: ProductReturn) -> dict:
    return {
        "id": r.id,
        "return_number": r.return_number,
        "pos_location_id": r.pos_location_id,
        "pos_name": r.pos_location.name if r.pos_location else None,
        "cashier_id": r.cashier_id,
        "cashier_name": r.cashier.full_name if r.cashier else None,
        "product_id": r.product_id,
        "product_name": r.product.name if r.product else None,
        "product_sku": r.product.sku if r.product else None,
        "quantity": float(r.quantity),
        "reason": r.reason,
        "notes": r.notes,
        "status": r.status,
        "requested_at": r.requested_at,
        "authorized_by_id": r.authorized_by_id,
        "authorized_by_name": r.authorized_by.full_name if r.authorized_by else None,
        "authorized_at": r.authorized_at,
        "rejection_reason": r.rejection_reason,
    }


@router.post("/", response_model=List[ProductReturnResponse])
def create_returns(
    data: ProductReturnCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.CASHIER:
        raise HTTPException(403, "Solo los cajeros pueden solicitar devoluciones")

    if current_user.pos_location_id != data.pos_location_id:
        raise HTTPException(403, "Solo puedes devolver productos de tu propio POS")

    pos = db.query(POSLocation).filter(POSLocation.id == data.pos_location_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    created = []

    for item in data.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(404, f"Producto {item.product_id} no encontrado")
        if not product.has_inventory:
            raise HTTPException(400, f"'{product.name}' no maneja inventario")

        pos_stock = db.query(POSStock).filter(
            POSStock.pos_location_id == data.pos_location_id,
            POSStock.product_id == item.product_id,
        ).first()

        disponible = float(pos_stock.quantity) if pos_stock else 0
        if Decimal(str(item.quantity)) > Decimal(str(disponible)):
            raise HTTPException(
                400,
                f"Stock insuficiente de '{product.name}'. "
                f"Disponible en POS: {disponible}, solicitado: {item.quantity}"
            )

        if item.reason not in [r.value for r in ReturnReason]:
            raise HTTPException(400, f"Motivo inválido: {item.reason}")

        new_return = ProductReturn(
            pos_location_id=data.pos_location_id,
            cashier_id=current_user.id,
            product_id=item.product_id,
            quantity=Decimal(str(item.quantity)),
            reason=item.reason,
            notes=item.notes,
            status=ReturnStatus.PENDING.value,
            return_number="TEMP",
        )
        db.add(new_return)
        db.flush()
        new_return.return_number = f"RET-{new_return.id:06d}"
        created.append(new_return)

    db.commit()

    result = []
    for r in created:
        full = db.query(ProductReturn).options(
            joinedload(ProductReturn.product),
            joinedload(ProductReturn.pos_location),
            joinedload(ProductReturn.cashier),
        ).filter(ProductReturn.id == r.id).first()
        result.append(_to_return_response(full))

    return result


@router.get("/", response_model=List[ProductReturnResponse])
def read_returns(
    status: Optional[str] = Query(None),
    pos_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(ProductReturn).options(
        joinedload(ProductReturn.product),
        joinedload(ProductReturn.pos_location),
        joinedload(ProductReturn.cashier),
        joinedload(ProductReturn.authorized_by),
    )

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        query = query.filter(ProductReturn.pos_location_id == current_user.pos_location_id)
    elif current_user.role in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        if pos_id:
            query = query.filter(ProductReturn.pos_location_id == pos_id)
    else:
        raise HTTPException(403, "Sin permisos")

    if status:
        query = query.filter(ProductReturn.status == status)

    returns = query.order_by(ProductReturn.requested_at.desc()).all()
    return [_to_return_response(r) for r in returns]


@router.put("/{return_id}/authorize", response_model=ProductReturnResponse)
def authorize_return(
    return_id: int,
    data: ProductReturnAuthorize,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Solo admin/warehouse pueden autorizar devoluciones")

    return_req = db.query(ProductReturn).filter(ProductReturn.id == return_id).first()
    if not return_req:
        raise HTTPException(404, "Solicitud de devolución no encontrada")
    if return_req.status != ReturnStatus.PENDING.value:
        raise HTTPException(400, f"Ya está en estado '{return_req.status}'")

    if data.status == "approved":
        pos_stock = db.query(POSStock).filter(
            POSStock.pos_location_id == return_req.pos_location_id,
            POSStock.product_id == return_req.product_id,
        ).first()

        if not pos_stock or Decimal(str(pos_stock.quantity)) < Decimal(str(return_req.quantity)):
            disponible = float(pos_stock.quantity) if pos_stock else 0
            raise HTTPException(400, f"Stock insuficiente en POS para devolver. Disponible: {disponible}")

        pos_stock.quantity -= return_req.quantity

        warehouse_stock = db.query(WarehouseStock).filter(
            WarehouseStock.product_id == return_req.product_id
        ).first()
        if warehouse_stock:
            warehouse_stock.quantity += return_req.quantity
        else:
            warehouse_stock = WarehouseStock(
                product_id=return_req.product_id,
                quantity=return_req.quantity,
                min_stock=0,
            )
            db.add(warehouse_stock)

        return_req.status = ReturnStatus.APPROVED.value
        return_req.authorized_by_id = current_user.id
        return_req.authorized_at = datetime.utcnow()

    elif data.status == "rejected":
        return_req.status = ReturnStatus.REJECTED.value
        return_req.authorized_by_id = current_user.id
        return_req.authorized_at = datetime.utcnow()
        return_req.rejection_reason = data.rejection_reason or "Sin motivo"

    else:
        raise HTTPException(400, "Estado inválido. Use 'approved' o 'rejected'")

    db.commit()
    db.refresh(return_req)

    full = db.query(ProductReturn).options(
        joinedload(ProductReturn.product),
        joinedload(ProductReturn.pos_location),
        joinedload(ProductReturn.cashier),
        joinedload(ProductReturn.authorized_by),
    ).filter(ProductReturn.id == return_id).first()

    return _to_return_response(full)


@router.delete("/{return_id}")
def cancel_return(
    return_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return_req = db.query(ProductReturn).filter(ProductReturn.id == return_id).first()
    if not return_req:
        raise HTTPException(404, "Solicitud no encontrada")

    if current_user.role != UserRole.CASHIER or return_req.cashier_id != current_user.id:
        raise HTTPException(403, "Solo puedes cancelar tus propias solicitudes")

    if return_req.status != ReturnStatus.PENDING.value:
        raise HTTPException(400, f"No se puede cancelar en estado '{return_req.status}'")

    db.delete(return_req)
    db.commit()
    return {"message": "Solicitud de devolución cancelada"}




# REVISAR 


from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from decimal import Decimal
from datetime import datetime
from typing import List, Optional

from database.database import get_db
from models.user_models import User, UserRole
from models.inventory_models import (
    ProductReturn, ReturnReason, ReturnStatus,
    POSLocation, POSStock, WarehouseStock, Product,
)
from schemas.inventory_schemas import (
    ProductReturnCreate, ProductReturnAuthorize, ProductReturnResponse,
)
from routers.auth import get_current_user

router = APIRouter(prefix="/returns", tags=["returns"])


def _to_return_response(r: ProductReturn) -> dict:
    return {
        "id": r.id,
        "return_number": r.return_number,
        "pos_location_id": r.pos_location_id,
        "pos_name": r.pos_location.name if r.pos_location else None,
        "cashier_id": r.cashier_id,
        "cashier_name": r.cashier.full_name if r.cashier else None,
        "product_id": r.product_id,
        "product_name": r.product.name if r.product else None,
        "product_sku": r.product.sku if r.product else None,
        "quantity": float(r.quantity),
        "reason": r.reason,
        "notes": r.notes,
        "status": r.status,
        "requested_at": r.requested_at,
        "authorized_by_id": r.authorized_by_id,
        "authorized_by_name": r.authorized_by.full_name if r.authorized_by else None,
        "authorized_at": r.authorized_at,
        "rejection_reason": r.rejection_reason,
    }


# ==================== CREAR SOLICITUD DE DEVOLUCIÓN ====================

@router.post("/returns", response_model=List[ProductReturnResponse])
def create_returns(
    data: ProductReturnCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cajero solicita devolución de uno o más productos al almacén.
    El stock NO se mueve hasta que el admin/warehouse apruebe.
    """
    if current_user.role != UserRole.CASHIER:
        raise HTTPException(403, "Solo los cajeros pueden solicitar devoluciones")

    if current_user.pos_location_id != data.pos_location_id:
        raise HTTPException(403, "Solo puedes devolver productos de tu propio POS")

    pos = db.query(POSLocation).filter(POSLocation.id == data.pos_location_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    created = []

    for item in data.items:
        # Validar producto y stock en POS
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(404, f"Producto {item.product_id} no encontrado")
        if not product.has_inventory:
            raise HTTPException(400, f"'{product.name}' no maneja inventario")

        pos_stock = db.query(POSStock).filter(
            POSStock.pos_location_id == data.pos_location_id,
            POSStock.product_id == item.product_id,
        ).first()

        disponible = float(pos_stock.quantity) if pos_stock else 0
        if Decimal(str(item.quantity)) > Decimal(str(disponible)):
            raise HTTPException(
                400,
                f"Stock insuficiente de '{product.name}'. "
                f"Disponible en POS: {disponible}, solicitado: {item.quantity}"
            )

        # Validar reason
        if item.reason not in [r.value for r in ReturnReason]:
            raise HTTPException(400, f"Motivo inválido: {item.reason}")

        # Crear la solicitud
        new_return = ProductReturn(
            pos_location_id=data.pos_location_id,
            cashier_id=current_user.id,
            product_id=item.product_id,
            quantity=Decimal(str(item.quantity)),
            reason=item.reason,
            notes=item.notes,
            status=ReturnStatus.PENDING.value,
            return_number="TEMP",
        )
        db.add(new_return)
        db.flush()
        new_return.return_number = f"RET-{new_return.id:06d}"
        created.append(new_return)

    db.commit()

    # Cargar con relaciones
    result = []
    for r in created:
        full = db.query(ProductReturn).options(
            joinedload(ProductReturn.product),
            joinedload(ProductReturn.pos_location),
            joinedload(ProductReturn.cashier),
        ).filter(ProductReturn.id == r.id).first()
        result.append(_to_return_response(full))

    return result


# ==================== LISTAR ====================

@router.get("/returns", response_model=List[ProductReturnResponse])
def read_returns(
    status: Optional[str] = Query(None, description="pending, approved, rejected"),
    pos_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista solicitudes de devolución.
    - Cajero: solo las de su POS.
    - Admin/warehouse: todas, con filtro por POS.
    """
    query = db.query(ProductReturn).options(
        joinedload(ProductReturn.product),
        joinedload(ProductReturn.pos_location),
        joinedload(ProductReturn.cashier),
        joinedload(ProductReturn.authorized_by),
    )

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        query = query.filter(ProductReturn.pos_location_id == current_user.pos_location_id)
    elif current_user.role in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        if pos_id:
            query = query.filter(ProductReturn.pos_location_id == pos_id)
    else:
        raise HTTPException(403, "Sin permisos")

    if status:
        query = query.filter(ProductReturn.status == status)

    returns = query.order_by(ProductReturn.requested_at.desc()).all()
    return [_to_return_response(r) for r in returns]


# ==================== AUTORIZAR / RECHAZAR ====================

@router.put("/{return_id}/authorize", response_model=ProductReturnResponse)
def authorize_return(
    return_id: int,
    data: ProductReturnAuthorize,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Admin/warehouse aprueba o rechaza una devolución.
    - Aprobado: mueve stock del POS al almacén.
    - Rechazado: no toca stock.
    """
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Solo admin/warehouse pueden autorizar devoluciones")

    return_req = db.query(ProductReturn).filter(ProductReturn.id == return_id).first()
    if not return_req:
        raise HTTPException(404, "Solicitud de devolución no encontrada")
    if return_req.status != ReturnStatus.PENDING.value:
        raise HTTPException(400, f"Ya está en estado '{return_req.status}'")

    if data.status == "approved":
        # Mover stock del POS al almacén
        pos_stock = db.query(POSStock).filter(
            POSStock.pos_location_id == return_req.pos_location_id,
            POSStock.product_id == return_req.product_id,
        ).first()

        if not pos_stock or Decimal(str(pos_stock.quantity)) < Decimal(str(return_req.quantity)):
            disponible = float(pos_stock.quantity) if pos_stock else 0
            raise HTTPException(
                400,
                f"Stock insuficiente en POS para devolver. Disponible: {disponible}"
            )

        # Restar del POS
        pos_stock.quantity -= return_req.quantity

        # Sumar al almacén
        warehouse_stock = db.query(WarehouseStock).filter(
            WarehouseStock.product_id == return_req.product_id
        ).first()
        if warehouse_stock:
            warehouse_stock.quantity += return_req.quantity
        else:
            warehouse_stock = WarehouseStock(
                product_id=return_req.product_id,
                quantity=return_req.quantity,
                min_stock=0,
            )
            db.add(warehouse_stock)

        return_req.status = ReturnStatus.APPROVED.value
        return_req.authorized_by_id = current_user.id
        return_req.authorized_at = datetime.utcnow()

    elif data.status == "rejected":
        return_req.status = ReturnStatus.REJECTED.value
        return_req.authorized_by_id = current_user.id
        return_req.authorized_at = datetime.utcnow()
        return_req.rejection_reason = data.rejection_reason or "Sin motivo"

    else:
        raise HTTPException(400, "Estado inválido. Use 'approved' o 'rejected'")

    db.commit()
    db.refresh(return_req)

    full = db.query(ProductReturn).options(
        joinedload(ProductReturn.product),
        joinedload(ProductReturn.pos_location),
        joinedload(ProductReturn.cashier),
        joinedload(ProductReturn.authorized_by),
    ).filter(ProductReturn.id == return_id).first()

    return _to_return_response(full)


@router.delete("/{return_id}")
def cancel_return(
    return_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    El cajero cancela su propia solicitud si aún está pendiente.
    """
    return_req = db.query(ProductReturn).filter(ProductReturn.id == return_id).first()
    if not return_req:
        raise HTTPException(404, "Solicitud no encontrada")

    if current_user.role != UserRole.CASHIER or return_req.cashier_id != current_user.id:
        raise HTTPException(403, "Solo puedes cancelar tus propias solicitudes")

    if return_req.status != ReturnStatus.PENDING.value:
        raise HTTPException(400, f"No se puede cancelar en estado '{return_req.status}'")

    db.delete(return_req)
    db.commit()
    return {"message": "Solicitud de devolución cancelada"}