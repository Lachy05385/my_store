from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter(tags=["pages"])


# ========== PÁGINAS GENERALES ==========
'''@router.get("/", include_in_schema=False)
async def landing():
    return FileResponse("templates/index.html")'''

@router.get("/", include_in_schema=False)
async def landing():
    return FileResponse("templates/landing.html")



@router.get("/index", include_in_schema=False)
async def landing():
    return FileResponse("templates/index.html")


@router.get("/login", include_in_schema=False)
async def login_page():
    return FileResponse("templates/login.html")


@router.get("/panel", include_in_schema=False)
async def panel_page():
    return FileResponse("templates/panel.html")


@router.get("/usuarios", include_in_schema=False)
async def usuarios_page():
    return FileResponse("templates/usuarios.html")

@router.get("/prices", include_in_schema=False)
def page_clientes():
    return FileResponse("templates/prices.html")

@router.get("/pos/clientes", include_in_schema=False)
def page_clientes():
    return FileResponse("templates/pos/clientes.html")

@router.get("/pos/credito", include_in_schema=False)
def page_credito():
    return FileResponse("templates/pos/credito.html")

@router.get("/proveedores", include_in_schema=False)
def page_proveedores():
    return FileResponse("templates/proveedores/lista.html")


@router.get("/proveedores/nuevo", include_in_schema=False)
def page_proveedor_nuevo():
    return FileResponse("templates/proveedores/form.html")


@router.get("/proveedores/{proveedor_id}/editar", include_in_schema=False)
def page_proveedor_editar(proveedor_id: int):
    return FileResponse("templates/proveedores/form.html")


#POS
# ========== POS LOCATIONS ==========
@router.get("/pos/cierre-turno", include_in_schema=False)
def page_cierre_turno():
    return FileResponse("templates/pos/cierre_turno_v1.html")

@router.get("/pos/stock", include_in_schema=False)
def page_pos_stock():
    return FileResponse("templates/pos/stock.html")


@router.get("/locations", include_in_schema=False)
def page_pos_locations():
    return FileResponse("templates/locations.html")

@router.get("/pos/caja", include_in_schema=False)
def page_pos_caja():
    return FileResponse("templates/pos/caja2.html")


@router.get("/pos/devoluciones", include_in_schema=False)
def page_pos_devoluciones():
    return FileResponse("templates/pos/devoluciones.html")


@router.get("/pos/devoluciones/autorizar", include_in_schema=False)
def page_devoluciones_autorizar():
    return FileResponse("templates/pos/devoluciones_approve.html")

# ========== INVENTARIO (sin Depends) ==========




@router.get("/inventario", include_in_schema=False)
def page_productos():
    return FileResponse("templates/inventario/productos.html")


@router.get("/inventario/nuevo", include_in_schema=False)
def page_producto_nuevo():
    return FileResponse("templates/inventario/producto_form.html")


@router.get("/inventario/entradas", include_in_schema=False)
def page_entradas():
    return FileResponse("templates/inventario/entradas.html")

@router.get("/inventario/stock/consolidado", include_in_schema=False)
def page_stock_consolidado():
    return FileResponse("templates/inventario/stock_consolidado.html")

@router.get("/pos/transferencias", include_in_schema=False)
def page_pos_transferencias():
    return FileResponse("templates/pos/transferencias.html")


@router.get("/pos/historial", include_in_schema=False)
def page_pos_historial():
    return FileResponse("templates/pos/historial.html")

@router.get("/pos/conteo-fisico", include_in_schema=False)
def page_conteo_fisico():
    return FileResponse("templates/pos/conteo_fisico.html")

@router.get("/cash/withdrawal-requests/approve", include_in_schema=False)
def page_cash_withdrawal_requests_approve():
    return FileResponse("templates/cash/retiros_approve.html")

@router.get("/pos/withdrawal-requests", include_in_schema=False)
def page_cash_withdrawal_requests():
    return FileResponse("templates/pos/retiros.html")

@router.get("/modelo", include_in_schema=False)
def page_cash_withdrawal_requests():
    return FileResponse("templates/modelos-negocio-precios-multipos.html")

@router.get("/cash/cierres", include_in_schema=False)
def page_cierres():
    return FileResponse("templates/pos/cierres.html")



@router.get("/valor", include_in_schema=False)
def page_cash_withdrawal_requests():
    return FileResponse("templates/valor-desarrollo-multipos.html")


@router.get("/cash/registers", include_in_schema=False)
def page_cash_registers():
    return FileResponse("templates/pos/cajas.html")



@router.get("/inventario/entradas/nueva", include_in_schema=False)
def page_entrada_nueva():
    return FileResponse("templates/inventario/entrada_form.html")


@router.get("/inventario/stock", include_in_schema=False)
def page_stock():
    return FileResponse("templates/inventario/stock.html")


@router.get("/transferencias", include_in_schema=False)
def page_transferencias():
    return FileResponse("templates/inventario/transferencias.html")

@router.get("/inventario/conduces", include_in_schema=False)
def page_conduces():
    return FileResponse("templates/inventario/conduces.html")
# ========== INVENTARIO (ruta dinámica al final) ==========
@router.get("/inventario/{producto_id}/editar", include_in_schema=False)
def page_producto_editar(producto_id: int):
    return FileResponse("templates/inventario/producto_form.html")


# ========== ADMIN ==========

@router.get("/cash/admin/dashboard", include_in_schema=False)
def page_admin_dashboard():
    return FileResponse("templates/admin/dashboard.html")



# ========== ajustes ==========
@router.get("/ajustes", include_in_schema=False)
def page_ajustes():
    return FileResponse("templates/inventario/ajustes.html")

@router.get("/ajustes/autorizar", include_in_schema=False)
def page_ajustes_autorizar():
    return FileResponse("templates/inventario/ajustes_approve.html")


# ========== PROVEEDORES ==========


