from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from decimal import Decimal
from typing import List, Optional

from database.database import get_db
from models.user_models import User, UserRole
from models.cash_models import Client, Sale, CreditPayment, CashRegister
from schemas.cash_schemas import (
    ClientCreate, ClientUpdate, ClientResponse,
    CreditPaymentCreate, CreditPaymentResponse, CreditSaleSummary,
)
from routers.auth import get_current_user

router = APIRouter(prefix="/clients", tags=["clients"])


# ==================== HELPERS ====================

def _client_balance(db: Session, client_id: int) -> float:
    """Suma de saldos pendientes de todas las ventas a crédito del cliente."""
    sales = (
        db.query(Sale)
        .filter(Sale.client_id == client_id, Sale.sale_type == "credit")
        .all()
    )
    total = 0.0
    for s in sales:
        pagado = float(s.cash_amount or 0) + float(s.transfer_amount or 0)
        credit_paid = (
            db.query(func.coalesce(func.sum(CreditPayment.amount), 0))
            .filter(CreditPayment.sale_id == s.id)
            .scalar()
        )
        balance = float(s.total_amount) - pagado - float(credit_paid)
        if balance > 0:
            total += balance
    return total


def _sale_balance(db: Session, sale: Sale) -> float:
    """Saldo pendiente de una venta específica."""
    pagado = float(sale.cash_amount or 0) + float(sale.transfer_amount or 0)
    credit_paid = (
        db.query(func.coalesce(func.sum(CreditPayment.amount), 0))
        .filter(CreditPayment.sale_id == sale.id)
        .scalar()
    )
    return max(0.0, float(sale.total_amount) - pagado - float(credit_paid))


def _to_client_response(db: Session, c: Client) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "document_number": c.document_number,
        "phone": c.phone,
        "email": c.email,
        "address": c.address,
        "notes": c.notes,
        "is_active": c.is_active,
        "created_at": c.created_at,
        "balance": _client_balance(db, c.id),
    }


# ==================== CRUD CLIENTES ====================

@router.post("/", response_model=ClientResponse, status_code=201)
def create_client(
    data: ClientCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Validar unicidad de documento si se proporciona
    if data.document_number:
        existing = db.query(Client).filter(
            Client.document_number == data.document_number,
            Client.is_active == True
        ).first()
        if existing:
            raise HTTPException(400, f"Ya existe un cliente con documento {data.document_number}")

    client = Client(
        name=data.name,
        document_number=data.document_number,
        phone=data.phone,
        email=data.email,
        address=data.address,
        notes=data.notes,
        is_active=True,
        created_by_id=current_user.id,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    return _to_client_response(db, client)


@router.get("/", response_model=List[ClientResponse])
def list_clients(
    search: Optional[str] = Query(None, description="Buscar por nombre o documento"),
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(Client)
    if not include_inactive:
        query = query.filter(Client.is_active == True)
    if search:
        query = query.filter(
            (Client.name.ilike(f"%{search}%")) |
            (Client.document_number.ilike(f"%{search}%"))
        )
    clients = query.order_by(Client.name).all()
    return [_to_client_response(db, c) for c in clients]


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(
    client_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    c = db.query(Client).filter(Client.id == client_id).first()
    if not c:
        raise HTTPException(404, "Cliente no encontrado")
    return _to_client_response(db, c)


@router.put("/{client_id}", response_model=ClientResponse)
def update_client(
    client_id: int,
    data: ClientUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    c = db.query(Client).filter(Client.id == client_id).first()
    if not c:
        raise HTTPException(404, "Cliente no encontrado")

    update_data = data.model_dump(exclude_unset=True)

    # Si cambia documento, validar unicidad
    if "document_number" in update_data and update_data["document_number"]:
        existing = db.query(Client).filter(
            Client.document_number == update_data["document_number"],
            Client.id != client_id,
            Client.is_active == True
        ).first()
        if existing:
            raise HTTPException(400, "Ya existe otro cliente con ese documento")

    for field, value in update_data.items():
        setattr(c, field, value)

    db.commit()
    db.refresh(c)
    return _to_client_response(db, c)


@router.delete("/{client_id}")
def delete_client(
    client_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    c = db.query(Client).filter(Client.id == client_id).first()
    if not c:
        raise HTTPException(404, "Cliente no encontrado")

    # No permitir eliminar si tiene deuda
    balance = _client_balance(db, client_id)
    if balance > 0.01:
        raise HTTPException(
            400,
            f"No se puede desactivar: el cliente tiene un saldo pendiente de ${balance:.2f}"
        )

    c.is_active = False
    db.commit()
    return {"message": "Cliente desactivado"}


# ==================== VENTAS A CRÉDITO Y PAGOS ====================

@router.get("/{client_id}/credit-sales", response_model=List[CreditSaleSummary])
def list_credit_sales(
    client_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Devuelve todas las ventas a crédito del cliente con su saldo actual."""
    c = db.query(Client).filter(Client.id == client_id).first()
    if not c:
        raise HTTPException(404, "Cliente no encontrado")

    sales = (
        db.query(Sale)
        .filter(Sale.client_id == client_id, Sale.sale_type == "credit")
        .order_by(Sale.sale_date.desc())
        .all()
    )

    result = []
    for s in sales:
        pagado = float(s.cash_amount or 0) + float(s.transfer_amount or 0)
        credit_paid = (
            db.query(func.coalesce(func.sum(CreditPayment.amount), 0))
            .filter(CreditPayment.sale_id == s.id)
            .scalar()
        )
        result.append({
            "sale_id": s.id,
            "sale_date": s.sale_date,
            "total_amount": float(s.total_amount),
            "paid_amount": pagado + float(credit_paid),
            "balance": max(0.0, float(s.total_amount) - pagado - float(credit_paid)),
        })
    return result


@router.post("/sales/{sale_id}/payments", response_model=CreditPaymentResponse)
def register_credit_payment(
    sale_id: int,
    data: CreditPaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Registra un pago contra una venta a crédito.
    Si es efectivo, se suma a la caja del POS del cajero.
    """
    sale = db.query(Sale).filter(Sale.id == sale_id).first()
    if not sale:
        raise HTTPException(404, "Venta no encontrada")
    if sale.sale_type != "credit":
        raise HTTPException(400, "Esta venta no es a crédito")
    if not sale.client_id:
        raise HTTPException(400, "La venta no tiene cliente asociado")

    if data.payment_method not in ["cash", "transfer"]:
        raise HTTPException(400, "Método de pago inválido. Use 'cash' o 'transfer'")

    # Verificar que no se pague de más
    current_balance = _sale_balance(db, sale)
    if data.amount > current_balance:
        raise HTTPException(
            400,
            f"El monto (${data.amount:.2f}) excede el saldo pendiente (${current_balance:.2f})"
        )

    pos_id = current_user.pos_location_id

    payment = CreditPayment(
        sale_id=sale.id,
        client_id=sale.client_id,
        pos_location_id=pos_id,
        amount=Decimal(str(data.amount)),
        payment_method=data.payment_method,
        payment_date=datetime.utcnow(),
        notes=data.notes,
        received_by_id=current_user.id,
    )
    db.add(payment)

    # Si es efectivo, sumar a la caja del POS
    if data.payment_method == "cash" and pos_id:
        register = db.query(CashRegister).filter(
            CashRegister.pos_location_id == pos_id
        ).first()
        if register:
            balance_actual = Decimal(str(register.current_balance))
            register.current_balance = balance_actual + Decimal(str(data.amount))

    db.commit()
    db.refresh(payment)

    client = db.query(Client).filter(Client.id == payment.client_id).first()

    return {
        "id": payment.id,
        "sale_id": payment.sale_id,
        "client_id": payment.client_id,
        "client_name": client.name if client else None,
        "amount": float(payment.amount),
        "payment_method": payment.payment_method,
        "payment_date": payment.payment_date,
        "notes": payment.notes,
        "received_by_id": payment.received_by_id,
        "received_by_name": current_user.full_name,
    }


@router.get("/sales/{sale_id}/payments", response_model=List[CreditPaymentResponse])
def list_sale_payments(
    sale_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Lista los pagos registrados para una venta a crédito."""
    payments = (
        db.query(CreditPayment)
        .options(joinedload(CreditPayment.client), joinedload(CreditPayment.received_by))
        .filter(CreditPayment.sale_id == sale_id)
        .order_by(CreditPayment.payment_date.asc())
        .all()
    )
    return [
        {
            "id": p.id,
            "sale_id": p.sale_id,
            "client_id": p.client_id,
            "client_name": p.client.name if p.client else None,
            "amount": float(p.amount),
            "payment_method": p.payment_method,
            "payment_date": p.payment_date,
            "notes": p.notes,
            "received_by_id": p.received_by_id,
            "received_by_name": p.received_by.full_name if p.received_by else None,
        }
        for p in payments
    ]