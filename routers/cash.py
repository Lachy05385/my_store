from typing import List, Optional,Dict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from database.database import get_db
from models.user_models import User, UserRole
from models.cash_models import CashRegister, CashWithdrawal
from models.cash_models import CashWithdrawalRequest,Sale,SaleItem  # asumo que existe el modelo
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
    WithdrawalStatus, POSLocation, CashFlowReport
)
from models.inventory_models import TransferToPOS, POSLocation
#from schemas.cash_schemas import CashDenomination, CashBreakdownRequest, CashBreakdownResponse
from routers.auth import get_current_user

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

    return result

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
    pending_transfers = db.query(TransferToPOS).filter(
        TransferToPOS.pos_location_id == pos_id,
        TransferToPOS.status == "pending"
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
    }


@router.post("/register/{pos_id}/close")
def close_register(
    pos_id: int,
    data: dict,   # { "counted_cash": float, "notes": str }
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cierra el turno de caja. Verifica que no haya transferencias pendientes.
    Compara el efectivo contado con el esperado.
    """
    if current_user.role != UserRole.CASHIER:
        raise HTTPException(403, "Solo el cajero puede cerrar su turno")
    if current_user.pos_location_id != pos_id:
        raise HTTPException(403, "No tienes acceso a este POS")

    # Verificar transferencias pendientes
    pending = db.query(TransferToPOS).filter(
        TransferToPOS.pos_location_id == pos_id,
        TransferToPOS.status == "pending"
    ).count()
    if pending > 0:
        raise HTTPException(400, f"Hay {pending} transferencias pendientes de recibir. Recíbelas antes de cerrar.")

    register = db.query(CashRegister).filter(CashRegister.pos_location_id == pos_id).first()
    if not register:
        raise HTTPException(404, "Caja registradora no encontrada")

    counted = float(data.get("counted_cash", 0))
    expected = float(register.current_balance)
    difference = counted - expected

    # Registrar cierre (puedes crear un modelo CashClosure o solo actualizar el balance)
    # Por simplicidad, actualizamos el balance al contado y guardamos una nota.
    register.current_balance = counted
    # Opcional: guardar un registro de cierre en una tabla aparte.

    db.commit()

    return {
        "pos_id": pos_id,
        "pos_name": register.pos_location.name if register.pos_location else "—",
        "expected": expected,
        "counted": counted,
        "difference": difference,
        "message": "Cierre de turno registrado correctamente" if difference == 0 else f"Cierre con diferencia de ${difference:.2f}",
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