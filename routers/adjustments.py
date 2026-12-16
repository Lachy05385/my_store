# routers/adjustments.py

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from decimal import Decimal
from datetime import datetime
from typing import List, Optional

from database.database import get_db
from models.user_models import User, UserRole
from models.inventory_models import (
    InventoryAdjustment, AdjustmentType, AdjustmentReason, AdjustmentStatus,
    Product, WarehouseStock
)
from schemas.inventory_schemas import AdjustmentCreate, AdjustmentAuthorize, AdjustmentResponse
from routers.auth import get_current_user

router = APIRouter(prefix="/adjustments", tags=["adjustments"])

def _to_response(a: InventoryAdjustment, current_stock=None) -> dict:
    return {
        "id": a.id,
        "adjustment_number": a.adjustment_number,
        "product_id": a.product_id,
        "product_name": a.product.name if a.product else None,
        "product_sku": a.product.sku if a.product else None,
        "adjustment_type": a.adjustment_type,
        "quantity": float(a.quantity),
        "reason": a.reason,
        "notes": a.notes,
        "status": a.status,
        "requested_by_id": a.requested_by_id,
        "requested_by_name": a.requested_by.full_name if a.requested_by else None,
        "requested_at": a.requested_at,
        "authorized_by_id": a.authorized_by_id,
        "authorized_by_name": a.authorized_by.full_name if a.authorized_by else None,
        "authorized_at": a.authorized_at,
        "rejection_reason": a.rejection_reason,
        "current_stock": current_stock,
    }

@router.post("/", response_model=AdjustmentResponse)
def create_adjustment(
    data: AdjustmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Solo admin o encargado de almacén pueden crear ajustes")
    
    product = db.query(Product).filter(Product.id == data.product_id).first()
    if not product:
        raise HTTPException(404, "Producto no encontrado")
    if not product.has_inventory:
        raise HTTPException(400, "El producto no maneja inventario")
    
    if data.adjustment_type not in [t.value for t in AdjustmentType]:
        raise HTTPException(400, f"Tipo inválido: {data.adjustment_type}")
    if data.reason not in [r.value for r in AdjustmentReason]:
        raise HTTPException(400, f"Motivo inválido: {data.reason}")
    
    # Verificar stock si es shortage
    ws = db.query(WarehouseStock).filter(WarehouseStock.product_id == data.product_id).first()
    current = float(ws.quantity) if ws else 0
    
    if data.adjustment_type == AdjustmentType.SHORTAGE.value and data.quantity > current:
        raise HTTPException(400, f"Stock insuficiente para ajustar. Disponible: {current}")
    
    adj = InventoryAdjustment(
        product_id=data.product_id,
        adjustment_type=data.adjustment_type,
        quantity=Decimal(str(data.quantity)),
        reason=data.reason,
        notes=data.notes,
        status=AdjustmentStatus.PENDING.value,
        requested_by_id=current_user.id,
        adjustment_number="TEMP",
    )
    db.add(adj)
    db.flush()
    adj.adjustment_number = f"ADJ-{adj.id:06d}"
    db.commit()
    db.refresh(adj)
    
    full = db.query(InventoryAdjustment).options(
        joinedload(InventoryAdjustment.product),
        joinedload(InventoryAdjustment.requested_by),
    ).filter(InventoryAdjustment.id == adj.id).first()
    
    return _to_response(full, current)

@router.get("/", response_model=List[AdjustmentResponse])
def list_adjustments(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(InventoryAdjustment).options(
        joinedload(InventoryAdjustment.product),
        joinedload(InventoryAdjustment.requested_by),
        joinedload(InventoryAdjustment.authorized_by),
    )
    
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Sin permisos")
    
    if status:
        query = query.filter(InventoryAdjustment.status == status)
    
    adjustments = query.order_by(InventoryAdjustment.requested_at.desc()).all()
    
    result = []
    for a in adjustments:
        ws = db.query(WarehouseStock).filter(WarehouseStock.product_id == a.product_id).first()
        current = float(ws.quantity) if ws else 0
        result.append(_to_response(a, current))
    return result

@router.put("/{adj_id}/authorize", response_model=AdjustmentResponse)
def authorize_adjustment(
    adj_id: int,
    data: AdjustmentAuthorize,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(403, "Solo el administrador puede autorizar ajustes")
    
    adj = db.query(InventoryAdjustment).filter(InventoryAdjustment.id == adj_id).first()
    if not adj:
        raise HTTPException(404, "Ajuste no encontrado")
    if adj.status != AdjustmentStatus.PENDING.value:
        raise HTTPException(400, f"Ya está en estado '{adj.status}'")
    
    if data.status == "approved":
        ws = db.query(WarehouseStock).filter(WarehouseStock.product_id == adj.product_id).first()
        if not ws:
            ws = WarehouseStock(product_id=adj.product_id, quantity=0, min_stock=0)
            db.add(ws)
        
        if adj.adjustment_type == AdjustmentType.SHORTAGE.value:
            if ws.quantity < adj.quantity:
                raise HTTPException(400, f"Stock insuficiente. Disponible: {ws.quantity}")
            ws.quantity -= adj.quantity
        else:  # surplus
            ws.quantity += adj.quantity
        
        adj.status = AdjustmentStatus.APPROVED.value
        adj.authorized_by_id = current_user.id
        adj.authorized_at = datetime.utcnow()
    elif data.status == "rejected":
        adj.status = AdjustmentStatus.REJECTED.value
        adj.authorized_by_id = current_user.id
        adj.authorized_at = datetime.utcnow()
        adj.rejection_reason = data.rejection_reason or "Sin motivo"
    else:
        raise HTTPException(400, "Estado inválido")
    
    db.commit()
    db.refresh(adj)
    
    ws = db.query(WarehouseStock).filter(WarehouseStock.product_id == adj.product_id).first()
    current = float(ws.quantity) if ws else 0
    
    full = db.query(InventoryAdjustment).options(
        joinedload(InventoryAdjustment.product),
        joinedload(InventoryAdjustment.requested_by),
        joinedload(InventoryAdjustment.authorized_by),
    ).filter(InventoryAdjustment.id == adj_id).first()
    
    return _to_response(full, current)

@router.delete("/{adj_id}")
def cancel_adjustment(
    adj_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    adj = db.query(InventoryAdjustment).filter(InventoryAdjustment.id == adj_id).first()
    if not adj:
        raise HTTPException(404, "Ajuste no encontrado")
    if adj.requested_by_id != current_user.id:
        raise HTTPException(403, "Solo puedes cancelar tus propios ajustes")
    if adj.status != AdjustmentStatus.PENDING.value:
        raise HTTPException(400, f"No se puede cancelar en estado '{adj.status}'")
    
    db.delete(adj)
    db.commit()
    return {"message": "Ajuste cancelado"}