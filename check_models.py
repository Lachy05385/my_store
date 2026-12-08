from sqlalchemy.orm import configure_mappers

import models.user_models
import models.inventory_models
import models.cash_models
import models.cash_models

configure_mappers()
print("Relaciones OK")