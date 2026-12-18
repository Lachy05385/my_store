
from models.cash_models import Sale, CreditPayment, Client
print('Sale OK')
print('Sale.credit_payments:', hasattr(Sale, 'credit_payments'))
print('CreditPayment.sale:', hasattr(CreditPayment, 'sale'))
