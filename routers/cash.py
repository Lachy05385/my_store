from typing import List, Optional,Dict
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from database.database import get_db
from models.user_models import User, UserRole
from models.cash_models import CashRegister, CashWithdrawal,CashClosure
from models.cash_models import CashWithdrawalRequest,Sale,SaleItem  # asumo que existe el modelo
from models.inventory_models import Product
from schemas.cash_schemas import (
    CashWithdrawalCreate,
    CashWithdrawal as CashWithdrawalSchema,
    CashWithdrawalWithDetails,
    CashRegister as CashRegisterSchema,
    CashRegisterWithLocation,
    CashWithdrawalRequestCreate,
    CashWithdrawalRequestUpdate,
    CashWithdrawalRequestAuthorize,
    CashWithdrawalRequest as CashWithdrawalRequestSchema,
    CashWithdrawalRequestWithDetails,
    WithdrawalStatus, POSLocation, CashFlowReport,CashClosureResponse
)
from models.inventory_models import TransferToPOS, POSLocation
#from schemas.cash_schemas import CashDenomination, CashBreakdownRequest, CashBreakdownResponse
from routers.auth import get_current_user
from datetime import datetime,timedelta,timezone

router = APIRouter(prefix="/cash", tags=["cash"])


# ==================== DEPENDENCIAS DE ROL ====================

def get_admin_or_warehouse(current_user: User = Depends(get_current_user)):
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Solo administradores o gerentes de almacén")
    return current_user


def get_cashier_only(current_user: User = Depends(get_current_user)):
    if current_user.role != UserRole.CASHIER:
        raise HTTPException(403, "Solo los cajeros pueden realizar esta acción")
    return current_user



# ==================== CAJA REGISTRADORA ====================
@router.get("/cash/registers", response_model=List[CashRegisterWithLocation])
def read_cash_registers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista todas las cajas registradoras.
    - Admin y warehouse: pueden ver todas.
    - Cashier: solo ve la de su POS.
    """
    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        registers = db.query(CashRegister).options(
            joinedload(CashRegister.pos_location)
        ).filter(CashRegister.pos_location_id == current_user.pos_location_id).all()
    else:
        registers = db.query(CashRegister).options(
            joinedload(CashRegister.pos_location)
        ).all()

    return registers


@router.get("/reports/sales-by-cashier")
def get_sales_by_cashier(
    start_date: str = Query(...),
    end_date: str = Query(...),
    pos_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    """Ventas y utilidad por cajero en un período."""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    query = db.query(
        Sale.cashier_id,
        User.full_name,
        func.sum(Sale.total_amount).label("total_sales"),
        func.count(Sale.id).label("total_transactions"),
    ).join(User, Sale.cashier_id == User.id).filter(
        Sale.sale_date >= start,
        Sale.sale_date < end,
    )
    if pos_id:
        query = query.filter(Sale.pos_location_id == pos_id)

    results = query.group_by(Sale.cashier_id, User.full_name).order_by(
        func.sum(Sale.total_amount).desc()
    ).all()

    # Calcular utilidad por cajero
    result_list = []
    for r in results:
        # Obtener ventas de este cajero en el período
        sales = db.query(Sale).options(
            joinedload(Sale.sale_items).joinedload(SaleItem.product)
        ).filter(
            Sale.cashier_id == r.cashier_id,
            Sale.sale_date >= start,
            Sale.sale_date < end,
        ).all()

        utilidad = 0.0
        for sale in sales:
            for item in sale.sale_items:
                if item.product and item.product.cost:
                    utilidad += (float(item.unit_price) - float(item.product.cost)) * float(item.quantity)

        result_list.append({
            "cashier_id": r.cashier_id,
            "cashier_name": r.full_name,
            "total_sales": float(r.total_sales),
            "total_transactions": r.total_transactions,
            "utilidad": utilidad,
        })

    return result_list






@router.get("/registers/summary")
def get_registers_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Resumen de todas las cajas registradoras (solo admin/warehouse).
    Devuelve el balance actual por POS y el total general.
    """
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Solo administradores o gerentes de almacén")

    registers = db.query(CashRegister).options(
        joinedload(CashRegister.pos_location)
    ).all()

    total_general = 0.0
    detalle = []

    for r in registers:
        pos_name = r.pos_location.name if r.pos_location else f"POS #{r.pos_location_id}"
        detalle.append({
            "id": r.id,
            "pos_location_id": r.pos_location_id,
            "pos_name": pos_name,
            "current_balance": float(r.current_balance or 0.0),
            "last_updated": r.last_updated.isoformat() if r.last_updated else None,
        })
        total_general += float(r.current_balance or 0.0)

    return {
        "total_cash": round(total_general, 2),
        "registers_count": len(detalle),
        "registers": detalle,
    }



from sqlalchemy.orm import joinedload
from models.user_models import User, UserRole








# ==================== RETIROS DIRECTOS (solo admin/warehouse) ====================

@router.post("/withdraw", response_model=CashWithdrawalWithDetails)
def create_cash_withdrawal(
    withdrawal: CashWithdrawalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    """
    Retiro directo de efectivo (sin solicitud previa).
    Solo admin o warehouse. Para el flujo normal, usar las solicitudes.
    """
    cash_register = db.query(CashRegister).filter(
        CashRegister.pos_location_id == withdrawal.pos_location_id
    ).first()

    if not cash_register:
        raise HTTPException(404, "Caja registradora no encontrada")

    if cash_register.current_balance < withdrawal.amount:
        raise HTTPException(
            400,
            f"Saldo insuficiente. Disponible: {cash_register.current_balance}"
        )

    db_withdrawal = CashWithdrawal(
        cash_register_id=cash_register.id,
        user_id=current_user.id,
        amount=withdrawal.amount,
        reason=withdrawal.reason,
    )

    cash_register.current_balance -= withdrawal.amount

    db.add(db_withdrawal)
    db.commit()
    db.refresh(db_withdrawal)

    return CashWithdrawalWithDetails(
        id=db_withdrawal.id,
        pos_location_id=withdrawal.pos_location_id,
        amount=db_withdrawal.amount,
        reason=db_withdrawal.reason,
        cash_register_id=db_withdrawal.cash_register_id,
        user_id=db_withdrawal.user_id,
        withdrawal_date=db_withdrawal.withdrawal_date,
        user_name=current_user.full_name,
        pos_location_name=cash_register.pos_location.name,
    )


@router.get("/withdrawals", response_model=List[CashWithdrawalWithDetails])
def read_cash_withdrawals(
    skip: int = 0,
    limit: int = 100,
    pos_location_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista retiros directos.
    - Admin y warehouse: todos.
    - Cashier: solo los de su POS.
    """
    query = db.query(CashWithdrawal).options(
        joinedload(CashWithdrawal.cash_register).joinedload(CashRegister.pos_location),
        joinedload(CashWithdrawal.user),
    )

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        query = query.join(CashRegister).filter(
            CashRegister.pos_location_id == current_user.pos_location_id
        )
    elif pos_location_id:
        query = query.join(CashRegister).filter(
            CashRegister.pos_location_id == pos_location_id
        )

    withdrawals = query.offset(skip).limit(limit).all()

    result = []
    for w in withdrawals:
        result.append(CashWithdrawalWithDetails(
            id=w.id,
            pos_location_id=w.cash_register.pos_location_id,
            amount=w.amount,
            reason=w.reason,
            cash_register_id=w.cash_register_id,
            user_id=w.user_id,
            withdrawal_date=w.withdrawal_date,
            user_name=w.user.full_name,
            pos_location_name=w.cash_register.pos_location.name,
        ))

    return result


# ==================== SOLICITUDES DE RETIRO ====================

@router.get("/withdrawal-requests", response_model=List[CashWithdrawalRequestWithDetails])
def read_withdrawal_requests(
    status: Optional[str] = Query(None, description="pending, approved, rejected, completed"),
    pos_location_id: Optional[int] = Query(None),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista solicitudes de retiro.
    - Cashier: solo las de su POS.
    - Admin y warehouse: todas.
    """
    query = db.query(CashWithdrawalRequest).options(
        joinedload(CashWithdrawalRequest.pos_location),   # Relación con POSLocation
        joinedload(CashWithdrawalRequest.cashier),
        joinedload(CashWithdrawalRequest.authorizer),
    )

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        query = query.filter(
            CashWithdrawalRequest.pos_location_id == current_user.pos_location_id
        )
    elif pos_location_id:
        query = query.filter(CashWithdrawalRequest.pos_location_id == pos_location_id)

    if status:
        query = query.filter(CashWithdrawalRequest.status == status)

    requests = query.order_by(CashWithdrawalRequest.request_date.desc()).offset(skip).limit(limit).all()

    result = []
    for r in requests:
        result.append(CashWithdrawalRequestWithDetails(
            id=r.id,
            pos_location_id=r.pos_location_id,
            amount=r.amount,
            reason=r.reason,
            cashier_id=r.cashier_id,
            authorizer_id=r.authorizer_id,
            status=r.status,
            request_date=r.request_date,
            authorized_date=r.authorized_date,
            completed_date=r.completed_date,
            rejection_reason=r.rejection_reason,
            cashier_name=r.cashier.full_name,
            authorizer_name=r.authorizer.full_name if r.authorizer else None,
            pos_location_name=r.pos_location.name if r.pos_location else "",
        ))

    return result

@router.post("/withdrawal-requests", response_model=CashWithdrawalRequestWithDetails)
def create_withdrawal_request(
    data: CashWithdrawalRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_cashier_only),
):
    """
    El cajero solicita un retiro para su POS.
    """
    # Validar que el cajero solo pueda solicitar para su propio POS
    if current_user.pos_location_id != data.pos_location_id:
        raise HTTPException(403, "Solo puedes solicitar retiros de tu propio POS")

    # Verificar que la caja registradora existe
    cash_register = db.query(CashRegister).filter(
        CashRegister.pos_location_id == data.pos_location_id
    ).first()
    if not cash_register:
        raise HTTPException(404, "Caja registradora no encontrada")

    # Verificar saldo suficiente
    if cash_register.current_balance < data.amount:
        raise HTTPException(
            400,
            f"Saldo insuficiente. Disponible: {cash_register.current_balance}"
        )

    # Crear la solicitud
    request = CashWithdrawalRequest(
        pos_location_id=data.pos_location_id,
        cashier_id=current_user.id,
        amount=data.amount,
        reason=data.reason,
        status=WithdrawalStatus.PENDING,
    )
    db.add(request)
    db.commit()
    db.refresh(request)

    # Obtener el nombre del POS
    pos = db.query(POSLocation).filter(POSLocation.id == data.pos_location_id).first()

    return CashWithdrawalRequestWithDetails(
        id=request.id,
        pos_location_id=request.pos_location_id,
        amount=request.amount,
        reason=request.reason,
        cashier_id=request.cashier_id,
        authorizer_id=request.authorizer_id,
        status=request.status,
        request_date=request.request_date,
        authorized_date=request.authorized_date,
        completed_date=request.completed_date,
        rejection_reason=request.rejection_reason,
        cashier_name=current_user.full_name,
        authorizer_name=None,
        pos_location_name=pos.name if pos else "",
    )









'''@router.get("/withdrawal-requests", response_model=List[CashWithdrawalRequestWithDetails])
def read_withdrawal_requests(
    status: Optional[str] = Query(None, description="pending, approved, rejected, completed"),
    pos_location_id: Optional[int] = Query(None),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Lista solicitudes de retiro.
    - Cashier: solo las de su POS.
    - Admin y warehouse: todas.
    """
    query = db.query(CashWithdrawalRequest).options(
        joinedload(CashWithdrawalRequest.cash_register).joinedload(CashRegister.pos_location),
        joinedload(CashWithdrawalRequest.cashier),
        joinedload(CashWithdrawalRequest.authorizer),
    )

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        query = query.filter(
            CashWithdrawalRequest.pos_location_id == current_user.pos_location_id
        )
    elif pos_location_id:
        query = query.filter(CashWithdrawalRequest.pos_location_id == pos_location_id)

    if status:
        query = query.filter(CashWithdrawalRequest.status == status)

    requests = query.order_by(CashWithdrawalRequest.request_date.desc()).offset(skip).limit(limit).all()

    result = []
    for r in requests:
        result.append(CashWithdrawalRequestWithDetails(
            id=r.id,
            pos_location_id=r.pos_location_id,
            amount=r.amount,
            reason=r.reason,
            cashier_id=r.cashier_id,
            authorizer_id=r.authorizer_id,
            status=r.status,
            request_date=r.request_date,
            authorized_date=r.authorized_date,
            completed_date=r.completed_date,
            rejection_reason=r.rejection_reason,
            cashier_name=r.cashier.full_name,
            authorizer_name=r.authorizer.full_name if r.authorizer else None,
            pos_location_name=r.cash_register.pos_location.name if r.cash_register else "",
        ))

    return result'''


'''@router.post("/register/{pos_id}/close")
def close_turn(
    pos_id: int,
    data: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != UserRole.CASHIER:
        raise HTTPException(403, "Solo el cajero puede cerrar su turno")
    if current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    
    print("="*60, "Soy el ejecutado ")

    # Verificar transferencias pendientes
    pending_transfers = db.query(TransferToPOS).filter(
        TransferToPOS.pos_location_id == pos_id,
        TransferToPOS.status == "pending"
    ).count()
    if pending_transfers > 0:
        raise HTTPException(400, f"Hay {pending_transfers} transferencias pendientes de recibir")

    # Verificar retiros pendientes
    pending_withdrawals = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status == "pending"
    ).count()
    if pending_withdrawals > 0:
        raise HTTPException(400, f"Hay {pending_withdrawals} solicitudes de retiro pendientes")

    register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
    if not register:
        raise HTTPException(404, "Caja registradora no encontrada")

    counted = float(data.get("counted_cash", 0))
    expected = float(register.current_balance)
    difference = round(counted - expected, 2)

    if abs(difference) > 0.01:
        raise HTTPException(
            400,
            f"El efectivo contado (${counted:.2f}) no coincide con el esperado (${expected:.2f}). "
            f"Diferencia: ${difference:.2f}."
        )

    # Ventas del día (para guardar en el cierre)
    from datetime import datetime, time
    today = datetime.today().date()
    start = datetime.combine(today, time.min)
    end = datetime.combine(today, time.max)

    sales_today = db.query(Sale).filter(
        Sale.pos_location_id == pos_id,
        Sale.sale_date >= start,
        Sale.sale_date <= end,
    ).all()

    total_sales = sum(float(s.total_amount) for s in sales_today)
    cash_sales = sum(float(s.cash_amount) for s in sales_today)
    transfer_sales = sum(float(s.transfer_amount) for s in sales_today)

    # Retiros del día (aprobados/completados)
    withdrawals_today = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status.in_(["approved", "completed"]),
        CashWithdrawalRequest.authorized_date >= start,
        CashWithdrawalRequest.authorized_date <= end,
    ).all()
    total_withdrawals = sum(float(w.amount) for w in withdrawals_today)

    # Crear solicitud de retiro automática por el saldo total
    withdrawal_request_id = None
    if expected > 0:
        request = CashWithdrawalRequest(
            pos_location_id=pos_id,
            cashier_id=current_user.id,
            amount=expected,
            reason="Cierre de turno - Retiro automático",
            status=WithdrawalStatus.APPROVED,
            authorizer_id=current_user.id,
            authorized_date=datetime.utcnow(),
        )
        db.add(request)
        db.flush()  # para obtener el ID
        withdrawal_request_id = request.id

    # Guardar el cierre de caja
    closure = CashClosure(
        pos_location_id=pos_id,
        cashier_id=current_user.id,
        closure_date=datetime.utcnow(),
        expected_cash=expected,
        counted_cash=counted,
        difference=difference,
        total_sales=total_sales,
        cash_sales=cash_sales,
        transfer_sales=transfer_sales,
        total_withdrawals=total_withdrawals,
        notes=data.get("notes"),
        withdrawal_request_id=withdrawal_request_id,
    )
    db.add(closure)

    # Cerrar turno: saldo a 0
    register.current_balance = 0.0

    db.commit()
    db.refresh(closure)

    return {
        "id": closure.id,
        "pos_id": pos_id,
        "pos_name": register.pos_location.name if register.pos_location else "—",
        "expected": expected,
        "counted": counted,
        "difference": difference,
        "total_sales": total_sales,
        "total_withdrawals": total_withdrawals,
        "withdrawal_created": withdrawal_request_id is not None,
        "withdrawal_amount": expected if withdrawal_request_id else 0,
        "message": "Turno cerrado correctamente. Se generó una solicitud de retiro por el saldo total."
    }
    '''
import json
from datetime import datetime, time
from decimal import Decimal
from sqlalchemy.orm import joinedload
from sqlalchemy import func

@router.post("/register/{pos_id}/close")
def close_turn(
    pos_id: int,
    data: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Permisos
    if current_user.role != UserRole.CASHIER:
        raise HTTPException(403, "Solo el cajero puede cerrar su turno")
    if current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # 2. Verificar pendientes
    pending_transfers = db.query(TransferToPOS).filter(
        TransferToPOS.pos_location_id == pos_id,
        TransferToPOS.status == "pending"
    ).count()
    if pending_transfers > 0:
        raise HTTPException(400, f"Hay {pending_transfers} transferencias pendientes de recibir")

    pending_withdrawals = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status == "pending"
    ).count()
    if pending_withdrawals > 0:
        raise HTTPException(400, f"Hay {pending_withdrawals} solicitudes de retiro pendientes")

    register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
    if not register:
        raise HTTPException(404, "Caja registradora no encontrada")

    # 3. Calcular diferencia (se ACEPTA cualquier valor, no se rechaza)
    counted = round(float(data.get("counted_cash", 0)), 2)
    expected = round(float(register.current_balance), 2)
    difference = round(counted - expected, 2)  # + sobrante, - faltante

    # 4. Determinar rango del turno
    now = datetime.utcnow()
    last_closure = (
        db.query(CashClosure)
        .filter(CashClosure.pos_location_id == pos_id)
        .order_by(CashClosure.closure_date.desc())
        .first()
    )
    if last_closure:
        turn_start = last_closure.closure_date
    else:
        today = datetime.today().date()
        turn_start = datetime.combine(today, time.min)
    turn_end = now

    # 5. Ventas del turno
    sales_turn = db.query(Sale).options(
        joinedload(Sale.sale_items).joinedload(SaleItem.product)
    ).filter(
        Sale.pos_location_id == pos_id,
        Sale.sale_date >= turn_start,
        Sale.sale_date <= turn_end,
    ).all()

    total_sales = round(sum(float(s.total_amount) for s in sales_turn), 2)
    cash_sales = round(sum(float(s.cash_amount) for s in sales_turn), 2)
    transfer_sales = round(sum(float(s.transfer_amount) for s in sales_turn), 2)
    # Crédito otorgado = total - cash - transfer (derivado, robusto)
    credit_sales = round(total_sales - cash_sales - transfer_sales, 2)

    # 6. Desglose por producto
    product_breakdown = {}
    for sale in sales_turn:
        for item in sale.sale_items:
            pid = item.product_id
            if pid not in product_breakdown:
                product_breakdown[pid] = {
                    "product_id": pid,
                    "product_name": item.product.name if item.product else "—",
                    "sku": item.product.sku if item.product else "—",
                    "quantity": 0,
                    "total": 0.0,
                }
            product_breakdown[pid]["quantity"] += float(item.quantity)
            product_breakdown[pid]["total"] = round(
                product_breakdown[pid]["total"] + float(item.subtotal), 2
            )

    # 7. Retiros del turno
    withdrawals_turn = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status.in_(["approved", "completed"]),
        CashWithdrawalRequest.authorized_date >= turn_start,
        CashWithdrawalRequest.authorized_date <= turn_end,
    ).all()
    total_withdrawals = round(sum(float(w.amount) for w in withdrawals_turn), 2)

    # 8. Detalle de ventas a crédito (para el snapshot)
    credit_breakdown = []
    for s in sales_turn:
        credito = round(float(s.total_amount) - float(s.cash_amount) - float(s.transfer_amount), 2)
        if credito > 0.009:
            client_name = "Cliente"
            if s.client_id:
                client = db.query(Client).filter(Client.id == s.client_id).first()
                if client:
                    client_name = client.name
            credit_breakdown.append({
                "sale_id": s.id,
                "client_id": s.client_id,
                "client_name": client_name,
                "total": float(s.total_amount),
                "cash": float(s.cash_amount),
                "transfer": float(s.transfer_amount),
                "credit": credito,
            })

    # 9. Crear solicitud de retiro automática por el efectivo contado (lo que realmente hay)
    #    Ojo: si hay faltante, se retira lo contado; si hay sobrante, también lo contado.
    #    El expected queda registrado en el cierre para auditoría.
    withdrawal_request_id = None
    if counted > 0:
        request = CashWithdrawalRequest(
            pos_location_id=pos_id,
            cashier_id=current_user.id,
            amount=Decimal(str(counted)),
            reason="Cierre de turno - Retiro automático",
            status=WithdrawalStatus.APPROVED,
            authorizer_id=current_user.id,
            authorized_date=now,
        )
        db.add(request)
        db.flush()
        withdrawal_request_id = request.id

    # 10. Armar snapshot inmutable (todo lo que pasó en el turno)
    snapshot_data = {
        "pos_id": pos_id,
        "pos_name": register.pos_location.name if register.pos_location else "—",
        "cashier_id": current_user.id,
        "cashier_name": current_user.full_name,
        "turn_start": turn_start.isoformat(),
        "turn_end": turn_end.isoformat(),
        "closed_at": now.isoformat(),
        "cash": {
            "expected": expected,
            "counted": counted,
            "difference": difference,
            "difference_type": (
                "exacto" if abs(difference) < 0.01
                else "sobrante" if difference > 0
                else "faltante"
            ),
        },
        "sales": {
            "total": total_sales,
            "cash": cash_sales,
            "transfer": transfer_sales,
            "credit": credit_sales,
            "count": len(sales_turn),
            "cuadre_ok": abs((cash_sales + transfer_sales + credit_sales) - total_sales) < 0.01,
        },
        "withdrawals": {
            "total": total_withdrawals,
            "count": len(withdrawals_turn),
        },
        "credit_breakdown": credit_breakdown,
        "product_breakdown": list(product_breakdown.values()),
        "sales_detail": [
            {
                "id": s.id,
                "sale_date": s.sale_date.isoformat(),
                "total": float(s.total_amount),
                "cash": float(s.cash_amount),
                "transfer": float(s.transfer_amount),
                "change": float(s.change_given),
                "sale_type": s.sale_type,
                "client_id": s.client_id,
                "balance": float(s.balance) if s.balance else 0,
            }
            for s in sales_turn
        ],
        "notes": data.get("notes"),
    }

    # 11. Guardar cierre
    closure = CashClosure(
        pos_location_id=pos_id,
        cashier_id=current_user.id,
        closure_date=now,
        expected_cash=Decimal(str(expected)),
        counted_cash=Decimal(str(counted)),
        difference=Decimal(str(difference)),
        total_sales=Decimal(str(total_sales)),
        cash_sales=Decimal(str(cash_sales)),
        transfer_sales=Decimal(str(transfer_sales)),
        credit_sales=Decimal(str(credit_sales)),
        total_withdrawals=Decimal(str(total_withdrawals)),
        notes=data.get("notes"),
        withdrawal_request_id=withdrawal_request_id,
        snapshot=json.dumps(snapshot_data, ensure_ascii=False),  # ✅ inmutable
    )
    db.add(closure)

    # 12. Saldo a 0
    register.current_balance = Decimal("0.00")

    db.commit()
    db.refresh(closure)

    # 13. Respuesta
    if abs(difference) < 0.01:
        msg = "Turno cerrado correctamente. El efectivo coincide."
    elif difference > 0:
        msg = f"Turno cerrado con SOBRANTE de ${difference:.2f}."
    else:
        msg = f"Turno cerrado con FALTANTE de ${abs(difference):.2f}."

    return {
        "id": closure.id,
        "pos_id": pos_id,
        "pos_name": snapshot_data["pos_name"],
        "expected": expected,
        "counted": counted,
        "difference": difference,
        "difference_type": snapshot_data["cash"]["difference_type"],
        "total_sales": total_sales,
        "cash_sales": cash_sales,
        "transfer_sales": transfer_sales,
        "credit_sales": credit_sales,
        "sales_count": len(sales_turn),
        "total_withdrawals": total_withdrawals,
        "withdrawal_created": withdrawal_request_id is not None,
        "withdrawal_amount": counted if withdrawal_request_id else 0,
        "turn_start": turn_start.isoformat(),
        "turn_end": turn_end.isoformat(),
        "message": msg,
    }
    
    
    
from datetime import date, time

@router.get("/closures")
def list_closures(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    pos_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(CashClosure).options(
        joinedload(CashClosure.pos_location),
        joinedload(CashClosure.cashier),
    )

    if current_user.role == UserRole.CASHIER:
        if not current_user.pos_location_id:
            return []
        query = query.filter(CashClosure.pos_location_id == current_user.pos_location_id)
    elif pos_id:
        query = query.filter(CashClosure.pos_location_id == pos_id)

    if start_date:
        start = datetime.strptime(start_date, "%Y-%m-%d")
        query = query.filter(CashClosure.closure_date >= start)
    if end_date:
        end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
        query = query.filter(CashClosure.closure_date < end)

    closures = query.order_by(CashClosure.closure_date.desc()).all()

    result = []
    for c in closures:
        # ========== LÓGICA DE TURNO ==========
        # Buscar el cierre anterior a este (mismo POS, fecha menor)
        prev_closure = (
            db.query(CashClosure)
            .filter(
                CashClosure.pos_location_id == c.pos_location_id,
                CashClosure.closure_date < c.closure_date,
            )
            .order_by(CashClosure.closure_date.desc())
            .first()
        )

        if prev_closure:
            turn_start = prev_closure.closure_date
        else:
            # No hay cierre previo → inicio del día del cierre
            closure_date = c.closure_date.date()
            turn_start = datetime.combine(closure_date, time.min)

        turn_end = c.closure_date

        sales = db.query(Sale).options(
            joinedload(Sale.sale_items).joinedload(SaleItem.product)
        ).filter(
            Sale.pos_location_id == c.pos_location_id,
            Sale.sale_date >= turn_start,
            Sale.sale_date <= turn_end,
        ).all()

        total_sales = sum(float(s.total_amount) for s in sales)
        cash_sales = sum(float(s.cash_amount) for s in sales)
        transfer_sales = sum(float(s.transfer_amount) for s in sales)

        # Desglose por producto (solo del turno)
        product_breakdown = {}
        for sale in sales:
            for item in sale.sale_items:
                pid = item.product_id
                if pid not in product_breakdown:
                    product_breakdown[pid] = {
                        "product_id": pid,
                        "product_name": item.product.name if item.product else "—",
                        "quantity": 0,
                        "total": 0.0,
                    }
                product_breakdown[pid]["quantity"] += float(item.quantity)
                product_breakdown[pid]["total"] += float(item.subtotal)

        result.append({
            "id": c.id,
            "pos_id": c.pos_location_id,
            "pos_name": c.pos_location.name if c.pos_location else "—",
            "cashier_name": c.cashier.full_name if c.cashier else "—",
            "closure_date": c.closure_date.isoformat(),
            "expected_cash": float(c.expected_cash),
            "counted_cash": float(c.counted_cash),
            "difference": float(c.difference),
            "total_sales": total_sales,
            "cash_sales": cash_sales,
            "transfer_sales": transfer_sales,
            "total_withdrawals": float(c.total_withdrawals),
            "notes": c.notes,
            "withdrawal_request": {
                "id": c.withdrawal_request.id,
                "amount": float(c.withdrawal_request.amount),
                "status": c.withdrawal_request.status,
            } if c.withdrawal_request else None,
            "product_breakdown": list(product_breakdown.values()),
        })

    return result


# ========== REPORTES ===========

@router.get("/reports/sales-summary")
def get_sales_summary(
    start_date: str = Query(..., description="YYYY-MM-DD"),
    end_date: str = Query(..., description="YYYY-MM-DD"),
    pos_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    """Resumen de ventas y utilidad en un período."""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    query = db.query(Sale).options(
        joinedload(Sale.sale_items).joinedload(SaleItem.product)
    ).filter(
        Sale.sale_date >= start,
        Sale.sale_date < end,
    )
    if pos_id:
        query = query.filter(Sale.pos_location_id == pos_id)

    sales = query.all()

    total_ventas = sum(float(s.total_amount) for s in sales)
    total_transacciones = len(sales)
    ticket_promedio = total_ventas / total_transacciones if total_transacciones else 0

    utilidad = 0.0
    for sale in sales:
        for item in sale.sale_items:
            if item.product and item.product.cost:
                utilidad += (float(item.unit_price) - float(item.product.cost)) * float(item.quantity)

    return {
        "total_ventas": total_ventas,
        "total_transacciones": total_transacciones,
        "ticket_promedio": ticket_promedio,
        "utilidad": utilidad,
    }
    
@router.get("/reports/top-products")
def get_top_products(
    start_date: str = Query(...),
    end_date: str = Query(...),
    pos_id: Optional[int] = Query(None),
    limit: int = Query(10),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    """Top productos por cantidad vendida y utilidad."""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    query = db.query(
        SaleItem.product_id,
        Product.name,
        func.sum(SaleItem.quantity).label("total_quantity"),
        func.sum(SaleItem.subtotal).label("total_sales"),
        func.sum((SaleItem.unit_price - Product.cost) * SaleItem.quantity).label("total_utilidad"),
    ).join(Sale).join(Product).filter(
        Sale.sale_date >= start,
        Sale.sale_date < end,
    )
    if pos_id:
        query = query.filter(Sale.pos_location_id == pos_id)

    results = query.group_by(SaleItem.product_id, Product.name).order_by(
        func.sum(SaleItem.quantity).desc()
    ).limit(limit).all()

    return [
        {
            "product_id": r.product_id,
            "product_name": r.name,
            "total_quantity": float(r.total_quantity),
            "total_sales": float(r.total_sales),
            "total_utilidad": float(r.total_utilidad) if r.total_utilidad else 0,
        }
        for r in results
    ]
    
@router.get("/reports/monthly-sales")
def get_monthly_sales(
    year: int = Query(...),
    pos_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    """Ventas y utilidad por mes para un año dado."""
    results = db.query(
        func.strftime("%m", Sale.sale_date).label("month"),
        func.sum(Sale.total_amount).label("total_sales"),
    ).filter(
        func.strftime("%Y", Sale.sale_date) == str(year),
    )
    if pos_id:
        results = results.filter(Sale.pos_location_id == pos_id)

    results = results.group_by(func.strftime("%m", Sale.sale_date)).all()

    # Formatear
    months = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
    data = {m: 0 for m in months}
    for r in results:
        month_index = int(r.month) - 1
        data[months[month_index]] = float(r.total_sales)

    return {
        "year": year,
        "labels": months,
        "data": list(data.values()),
    }
    
@router.get("/reports/sales-by-pos")
def get_sales_by_pos(
    start_date: str = Query(...),
    end_date: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    """Distribución de ventas por POS."""
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

    results = db.query(
        Sale.pos_location_id,
        POSLocation.name,
        func.sum(Sale.total_amount).label("total_sales"),
    ).join(POSLocation).filter(
        Sale.sale_date >= start,
        Sale.sale_date < end,
    ).group_by(Sale.pos_location_id, POSLocation.name).all()

    return [
        {
            "pos_id": r.pos_location_id,
            "pos_name": r.name,
            "total_sales": float(r.total_sales),
        }
        for r in results
    ]
    








# solicitudes 

@router.get("/register/{pos_id}/balance")
def get_register_balance(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Devuelve el saldo actual de la caja (acumulado de días anteriores + ventas del día).
    También incluye el desglose de ventas del día y retiros pendientes.
    """
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
    if not register:
        raise HTTPException(404, "Caja registradora no encontrada")

    # Ventas del día
    from datetime import datetime, time
    today = datetime.today().date()
    start = datetime.combine(today, time.min)
    end = datetime.combine(today, time.max)

    sales_today = db.query(Sale).filter(
        Sale.pos_location_id == pos_id,
        Sale.sale_date >= start,
        Sale.sale_date <= end,
    ).all()

    total_today = sum(float(s.total_amount) for s in sales_today)
    cash_today = sum(float(s.cash_amount) for s in sales_today)
    transfer_today = sum(float(s.transfer_amount) for s in sales_today)

    # Retiros pendientes (solicitudes no completadas)
    '''    pending_withdrawals = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status.in_(["pending", "approved"])
    ).all()'''
    
    pending_withdrawals = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status == "pending"   # <-- solo pending
    ).all()
    

    pending_amount = sum(float(w.amount) for w in pending_withdrawals)

    return {
        "pos_id": pos_id,
        "pos_name": pos.name,
        "current_balance": float(register.current_balance),
        "sales_today": {
            "total": total_today,
            "cash": cash_today,
            "transfer": transfer_today,
            "count": len(sales_today),
        },
        "pending_withdrawals": {
            "count": len(pending_withdrawals),
            "amount": pending_amount,
        },
    }

@router.delete("/withdrawal-requests/{request_id}")
def cancel_withdrawal_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cancela una solicitud de retiro pendiente.
    Solo el cajero que la creó o un admin/warehouse pueden cancelarla.
    No se puede cancelar si ya está aprobada, rechazada o completada.
    """
    request = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.id == request_id
    ).first()

    if not request:
        raise HTTPException(404, "Solicitud no encontrada")

    if request.status != "pending":
        raise HTTPException(400, f"Solo se pueden cancelar solicitudes pendientes. Estado actual: '{request.status}'")

    # Validar permisos
    if current_user.role == UserRole.CASHIER:
        if request.cashier_id != current_user.id:
            raise HTTPException(403, "Solo puedes cancelar tus propias solicitudes")
    elif current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(403, "Sin permisos")

    # Eliminar la solicitud (o marcarla como cancelada)
    db.delete(request)
    db.commit()

    return {"message": "Solicitud de retiro cancelada correctamente"}






@router.put("/withdrawal-requests/{request_id}/authorize", response_model=CashWithdrawalRequestWithDetails)
def authorize_withdrawal_request(
    request_id: int,
    data: CashWithdrawalRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_or_warehouse),
):
    request = db.query(CashWithdrawalRequest).options(
        joinedload(CashWithdrawalRequest.pos_location),
        joinedload(CashWithdrawalRequest.cashier),
        joinedload(CashWithdrawalRequest.authorizer),
    ).filter(CashWithdrawalRequest.id == request_id).first()

    if not request:
        raise HTTPException(404, "Solicitud no encontrada")

    if request.status != WithdrawalStatus.PENDING:
        raise HTTPException(400, "La solicitud ya fue procesada")

    if data.status == WithdrawalStatus.APPROVED:
        # Verificar saldo y descontar
        register = db.query(CashRegister).filter(
            CashRegister.pos_location_id == request.pos_location_id
        ).first()
        if not register:
            raise HTTPException(404, "Caja registradora no encontrada")
        if register.current_balance < request.amount:
            raise HTTPException(400, "Saldo insuficiente en caja")

        register.current_balance -= request.amount
        request.status = WithdrawalStatus.APPROVED
        request.authorizer_id = current_user.id
        request.authorized_date = datetime.utcnow()

    elif data.status == WithdrawalStatus.REJECTED:
        request.status = WithdrawalStatus.REJECTED
        request.authorizer_id = current_user.id
        request.authorized_date = datetime.utcnow()
        request.rejection_reason = data.rejection_reason

    else:
        raise HTTPException(400, "Estado no válido. Use 'approved' o 'rejected'")

    db.commit()
    db.refresh(request)

    return CashWithdrawalRequestWithDetails(
        id=request.id,
        pos_location_id=request.pos_location_id,
        amount=request.amount,
        reason=request.reason,
        cashier_id=request.cashier_id,
        authorizer_id=request.authorizer_id,
        status=request.status,
        request_date=request.request_date,
        authorized_date=request.authorized_date,
        completed_date=request.completed_date,
        rejection_reason=request.rejection_reason,
        cashier_name=request.cashier.full_name if request.cashier else "",
        authorizer_name=current_user.full_name,
        pos_location_name=request.pos_location.name if request.pos_location else "",
    )
    
    

    
    
    
@router.get("/register/{pos_id}/summary")
def get_register_summary(
    pos_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Devuelve el resumen de caja del POS: efectivo esperado, ventas del día, etc.
    Solo el cajero del POS o admin pueden acceder.
    """
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER, UserRole.CASHIER]:
        raise HTTPException(403, "Sin permisos")

    pos = db.query(POSLocation).filter(POSLocation.id == pos_id).first()
    if not pos:
        raise HTTPException(404, "POS no encontrado")

    register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
    if not register:
        raise HTTPException(404, "Caja registradora no encontrada")

    # Ventas del día (efectivo y transferencia)
    from datetime import datetime, time
    today = datetime.today().date()
    start = datetime.combine(today, time.min)
    end = datetime.combine(today, time.max)

    sales_today = db.query(Sale).filter(
        Sale.pos_location_id == pos_id,
        Sale.sale_date >= start,
        Sale.sale_date <= end,
    ).all()

    total_sales = sum(float(s.total_amount) for s in sales_today)
    cash_sales = sum(float(s.cash_amount) for s in sales_today)
    transfer_sales = sum(float(s.transfer_amount) for s in sales_today)

    # Transferencias pendientes
    # pending_withdrawals
    
    #pending_transfers = db.query(TransferToPOS).filter(...).count()
    pending_transfers = db.query(TransferToPOS).filter(
    TransferToPOS.pos_location_id == pos_id,
    TransferToPOS.status == "pending"
    ).count()
    
    
    
    pending_withdrawals = db.query(CashWithdrawalRequest).filter(
        CashWithdrawalRequest.pos_location_id == pos_id,
        CashWithdrawalRequest.status == "pending"
    ).count()


    return {
        "pos_id": pos_id,
        "pos_name": pos.name,
        "current_balance": float(register.current_balance),
        "sales_today": {
            "total": total_sales,
            "cash": cash_sales,
            "transfer": transfer_sales,
            "count": len(sales_today),
        },
        "pending_transfers": pending_transfers,
        "pending_withdrawals": pending_withdrawals,
    }



from pydantic import BaseModel
from typing import Dict

class CashDenomination(BaseModel):
    denomination: float  # valor del billete/moneda
    quantity: int        # cantidad de billetes/monedas

class CashBreakdownRequest(BaseModel):
    denominations: Dict[str, int]  # { "20000": 2, "10000": 1, ... }
    # También puedes recibir el total contado, pero lo calculamos nosotros

class CashBreakdownResponse(BaseModel):
    breakdown: Dict[str, dict]  # { "20000": { "quantity": 2, "subtotal": 40000 }, ... }
    total: float    
    
    
    
    
    
    
    
@router.post("/register/{pos_id}/cash-breakdown", response_model=CashBreakdownResponse)
def calculate_cash_breakdown(
    pos_id: int,
    data: Dict[str, int],  # { "20000": 2, "10000": 1, ... }
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Recibe un diccionario con la cantidad de cada denominación y devuelve el desglose total.
    Ejemplo de body: { "20000": 2, "10000": 1, "5000": 0, "2000": 3, ... }
    """
    # Validar POS y permisos (opcional)
    if current_user.role == UserRole.CASHIER and current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # Denominaciones permitidas (billetes y monedas)
    DENOMINATIONS = [20000.00, 10000.00, 5000.00, 2000.00, 1000.00, 500.00,
                     200.00, 100.00, 50.00, 20.00, 10.00, 5.00, 1.00]

    breakdown = {}
    total = 0.0

    for denom in DENOMINATIONS:
        key = str(int(denom))  # "20000", "10000", ...
        qty = data.get(key, 0)
        subtotal = denom * qty
        breakdown[key] = {
            "quantity": qty,
            "subtotal": subtotal,
        }
        total += subtotal

    return {
        "breakdown": breakdown,
        "total": total,
    }