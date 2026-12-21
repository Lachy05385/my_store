from sqlalchemy import Column, Integer, Float, String, DateTime, ForeignKey, Text,Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from sqlalchemy import Numeric
from database.database import Base
from datetime import datetime,timedelta,timezone


#  MODELOS DE CLIENTES 

class Client(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    document_number = Column(String(50), nullable=True)   # DNI, RUC, cédula
    phone = Column(String(30), nullable=True)
    email = Column(String(100), nullable=True)
    address = Column(String(250), nullable=True)
    notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_by = relationship("User", foreign_keys=[created_by_id])
    sales = relationship("Sale", back_populates="client")
    

class CreditPayment(Base):
    __tablename__ = "credit_payments"

    id = Column(Integer, primary_key=True, index=True)
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=False)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    pos_location_id = Column(Integer, ForeignKey("pos_locations.id"), nullable=True)
    amount = Column(Numeric(10, 3), nullable=False)
    payment_method = Column(String(20), nullable=False)   # "cash" | "transfer"
    payment_date = Column(DateTime, default=datetime.utcnow, nullable=False)
    notes = Column(Text, nullable=True)
    received_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    sale = relationship("Sale", back_populates="credit_payments")
    client = relationship("Client")
    pos_location = relationship("POSLocation")
    received_by = relationship("User", foreign_keys=[received_by_id])

    # ✅ Esta relación debe llamarse "sale" (singular)
    sale = relationship("Sale", back_populates="credit_payments")
    client = relationship("Client")









class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    pos_location_id = Column(Integer, ForeignKey("pos_locations.id"), nullable=False)
    cashier_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    total_amount = Column(Float, nullable=False)

    # Desglose de pagos (reemplaza cash_received)
    cash_amount = Column(Float, default=0.0, nullable=False)          # efectivo recibido
    transfer_amount = Column(Float, default=0.0, nullable=False)      # transferencia recibida
    change_given = Column(Float, default=0.0)                         # vuelto (antes change)

    # Tipo de venta
    sale_type = Column(String(20), default="individual", nullable=False)  # individual, batch

    # Notas (para cierre de caja, diferencias, etc.)
    notes = Column(Text, nullable=True)

    sale_date = Column(DateTime(timezone=True), server_default=func.now())
    client_id = Column(Integer,ForeignKey("clients.id"),nullable=True)
    balance = Column(Numeric(10, 2), nullable=False, default=0, server_default="0")
    
    
    #sales = relationship("Sale", back_populates="client")
    
    # Relaciones
    pos_location = relationship("POSLocation", back_populates="sales")
    cashier = relationship("User", back_populates="sales")
    sale_items = relationship("SaleItem", back_populates="sale", cascade="all, delete-orphan")
    client = relationship("Client", back_populates="sales")
    
    credit_payments = relationship("CreditPayment", back_populates="sale", cascade="all, delete-orphan"    )
    
    
    
    
class SaleItem(Base):
    __tablename__ = "sale_items"

    id = Column(Integer, primary_key=True, index=True)
    sale_id = Column(Integer, ForeignKey("sales.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    subtotal = Column(Float, nullable=False)
    
    # COMENTAR relaciones
    sale = relationship("Sale", back_populates="sale_items")
    product = relationship("Product", back_populates="sale_items")

class CashRegister(Base):
    __tablename__ = "cash_registers"

    id = Column(Integer, primary_key=True, index=True)
    pos_location_id = Column(Integer, ForeignKey("pos_locations.id"), unique=True)
    current_balance = Column(Float, default=0)
    last_updated = Column(DateTime(timezone=True), server_default=func.now())
    
    # COMENTAR relaciones
    pos_location = relationship("POSLocation", back_populates="cash_registers")
    
    withdrawals = relationship("CashWithdrawal", back_populates="cash_register")

class CashWithdrawal(Base):
    __tablename__ = "cash_withdrawals"

    id = Column(Integer, primary_key=True, index=True)
    cash_register_id = Column(Integer, ForeignKey("cash_registers.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    amount = Column(Float, nullable=False)
    reason = Column(Text, nullable=True)
    withdrawal_date = Column(DateTime(timezone=True), server_default=func.now())
    
    # COMENTAR relaciones
    cash_register = relationship("CashRegister", back_populates="withdrawals")
    user = relationship("User", back_populates="cash_withdrawals")

    
    
class CashWithdrawalRequest(Base):
    __tablename__ = "cash_withdrawal_requests"

    id = Column(Integer, primary_key=True, index=True)
    pos_location_id = Column(Integer, ForeignKey("pos_locations.id"), nullable=False)
    cashier_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    amount = Column(Float, nullable=False)
    reason = Column(String(255), nullable=False)
    status = Column(String(20), default="pending")
    request_date = Column(DateTime(timezone=True), server_default=func.now())
    #request_date = Column(DateTime, default=DateTime,utc.now)
    authorized_date = Column(DateTime, nullable=True)
    completed_date = Column(DateTime, nullable=True)
    rejection_reason = Column(String(255), nullable=True)
    authorizer_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    pos_location = relationship("POSLocation")
    cashier = relationship("User", foreign_keys=[cashier_id])
    authorizer = relationship("User", foreign_keys=[authorizer_id])
    
class CashClosure(Base):
    __tablename__ = "cash_closures"

    id = Column(Integer, primary_key=True, index=True)
    pos_location_id = Column(Integer, ForeignKey("pos_locations.id"), nullable=False)
    cashier_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    closure_date = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    expected_cash = Column(Numeric(12, 2), nullable=False)
    counted_cash = Column(Numeric(12, 2), nullable=False)
    difference = Column(Numeric(12, 2), nullable=False)
    total_sales = Column(Numeric(12, 2), nullable=False)
    cash_sales = Column(Numeric(12, 2), nullable=False)
    transfer_sales = Column(Numeric(12, 2), nullable=False)
    total_withdrawals = Column(Numeric(12, 2), nullable=False)
    notes = Column(Text, nullable=True)
    withdrawal_request_id = Column(Integer, ForeignKey("cash_withdrawal_requests.id"), nullable=True)
    credit_sales = Column(Numeric(10, 2), nullable=False, default=0, server_default="0")
    snapshot = Column(Text, nullable=True)  # JSON string con el detalle inmutable
    
    

    pos_location = relationship("POSLocation")
    cashier = relationship("User")
    withdrawal_request = relationship("CashWithdrawalRequest")
    
    

