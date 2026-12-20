from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database.database import get_db
from models.user_models import User, UserRole
from models.inventory_models import Category
from schemas.inventory_schemas import CategoryCreate, CategoryUpdate, Category as CategorySchema
from routers.auth import get_current_user

router = APIRouter(prefix="/categories", tags=["categories"])

def get_admin_user(current_user: User = Depends(get_current_user)):
    if current_user.role not in [UserRole.ADMIN, UserRole.WAREHOUSE_MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return current_user

@router.post("/", response_model=CategorySchema)
def create_category(
    category: CategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user)
):
    existing = db.query(Category).filter(Category.name == category.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists")
    db_category = Category(name=category.name, description=category.description)
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    return db_category

@router.get("/", response_model=List[CategorySchema])
def read_categories(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user)
):
    categories = db.query(Category).offset(skip).limit(limit).all()
    return categories


import csv
import io
from fastapi import UploadFile, File
from fastapi.responses import StreamingResponse

@router.get("/export")
def export_categories_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Exporta todas las categorías a CSV."""
    categories = db.query(Category).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "name", "description"])

    for c in categories:
        writer.writerow([c.id, c.name, c.description or ""])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=categorias.csv"}
    )


@router.post("/import")
def import_categories_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Importa categorías desde CSV."""
    if not file.filename.endswith(".csv"):
        raise HTTPException(400, "El archivo debe ser CSV")

    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))

    created = 0
    updated = 0
    errors = []

    for row_num, row in enumerate(reader, start=2):
        try:
            name = row["name"].strip()
            if not name:
                errors.append(f"Fila {row_num}: Nombre vacío")
                continue

            category = db.query(Category).filter(Category.name == name).first()
            if category:
                category.description = row.get("description", category.description)
                updated += 1
            else:
                category = Category(
                    name=name,
                    description=row.get("description", "").strip() or None
                )
                db.add(category)
                created += 1
        except Exception as e:
            errors.append(f"Fila {row_num}: {str(e)}")

    db.commit()
    return {
        "created": created,
        "updated": updated,
        "errors": errors,
        "message": f"Importación completada: {created} creadas, {updated} actualizadas"
    }








@router.get("/{category_id}", response_model=CategorySchema)
def read_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user)
):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    return category

@router.put("/{category_id}", response_model=CategorySchema)
def update_category(
    category_id: int,
    category_update: CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user)
):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    update_data = category_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)
    db.commit()
    db.refresh(category)
    return category

@router.delete("/{category_id}")
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user)
):
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    # Verificar si hay productos asociados
    if category.products:
        raise HTTPException(status_code=400, detail="Cannot delete category with associated products")
    db.delete(category)
    db.commit()
    return {"detail": "Category deleted"}





