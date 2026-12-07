from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Path, Query, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import begin_write
from ..images import ProductForm, read_image, remove_unused_image
from ..models import CatalogImage, Category, Product
from ..schemas import CatalogQuery, CategoryCreate, CategoryRead, ProductCreate, ProductPage, ProductRead
from ..security import AdminUser, Db
from ..seed import PRODUCT_IMAGES

router = APIRouter(prefix="/api", tags=["Каталог"])
admin = APIRouter(prefix="/api/admin", tags=["Каталогты басқару"])
RecordId = Annotated[int, Path(gt=0)]


def list_categories(db: Session):
    return db.scalars(select(Category).order_by(Category.id)).all()


def product_by_id(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(404, "Өнім табылмады.")
    return product


def catalog_page(db: Session, query: CatalogQuery) -> ProductPage:
    conditions = []
    if query.q.strip():
        search = query.q.strip().casefold()
        original = func.instr(func.unicode_fold(Product.name), search) > 0
        localized = func.instr(func.unicode_fold(func.catalog_ru(Product.name)), search) > 0
        conditions.append(or_(original, localized))
    if query.category_id is not None:
        conditions.append(Product.category_id == query.category_id)
    if query.min_price is not None:
        conditions.append(Product.price >= query.min_price)
    if query.max_price is not None:
        conditions.append(Product.price <= query.max_price)
    if query.favorites_only:
        conditions.append(Product.id.in_(query.saved_ids))

    total = db.scalar(select(func.count(Product.id)).where(*conditions))
    pages = max(1, (total + query.page_size - 1) // query.page_size)
    page = min(query.page, pages)
    order_by = {
        "featured": (Product.id,),
        "price-low": (Product.price.asc(), Product.id),
        "price-high": (Product.price.desc(), Product.id),
    }
    statement = (select(Product).where(*conditions).order_by(*order_by[query.sort])
                 .offset((page - 1) * query.page_size).limit(query.page_size))
    return ProductPage(items=[ProductRead.model_validate(product) for product in db.scalars(statement)],
                       page=page, page_size=query.page_size, total=total, pages=pages)


@router.get("/categories", response_model=list[CategoryRead])
def get_categories(db: Db):
    return list_categories(db)


@router.get("/products", response_model=ProductPage)
def get_products(query: Annotated[CatalogQuery, Query()], db: Db):
    return catalog_page(db, query)


@router.get("/products/{product_id}", response_model=ProductRead)
def get_product(product_id: RecordId, db: Db):
    return product_by_id(db, product_id)


def category_by_id(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(404, "Санат табылмады.")
    return category


def save_category(db: Session, category: Category, data: CategoryCreate) -> Category:
    category.name = data.name
    category.name_key = data.name.casefold()
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Бұл атаумен санат бар.")
    return category


@admin.post("/categories", response_model=CategoryRead, status_code=201)
def create_category(data: CategoryCreate, db: Db, _: AdminUser):
    return save_category(db, Category(), data)


@admin.put("/categories/{category_id}", response_model=CategoryRead)
def update_category(category_id: RecordId, data: CategoryCreate, db: Db, _: AdminUser):
    return save_category(db, category_by_id(db, category_id), data)


@admin.delete("/categories/{category_id}", status_code=204, response_class=Response)
def delete_category(category_id: RecordId, db: Db, _: AdminUser):
    db.delete(category_by_id(db, category_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Бұл санатта өнімдер бар. Алдымен оларды басқа санатқа ауыстырыңыз.")


def save_product(db: Session, product: Product, data: ProductCreate, *,
                 uploaded: CatalogImage | None = None, approved_image: str | None = None):
    category = db.get(Category, data.category_id)
    if category is None:
        raise HTTPException(422, "Таңдалған санат табылмады.")
    previous_image = product.image
    image = uploaded.name if uploaded else approved_image or data.image
    if not uploaded and not approved_image and image != previous_image and image not in (*PRODUCT_IMAGES, "harvest.jpg"):
        raise HTTPException(422, "Өнімге жаңа сурет жүктеңіз.")
    for field, value in data.model_dump(exclude={"category_id", "image"}).items():
        setattr(product, field, value)
    if uploaded is not None:
        db.add(uploaded)
    product.image = image
    product.category = category
    db.add(product)
    if previous_image != image:
        db.flush()
        remove_unused_image(db, previous_image)
    db.commit()
    return product


@admin.post("/products", response_model=ProductRead, status_code=201)
def create_product(data: ProductCreate, db: Db, _: AdminUser):
    begin_write(db)
    return save_product(db, Product(), data)


@admin.put("/products/{product_id}", response_model=ProductRead)
def update_product(product_id: RecordId, data: ProductCreate, db: Db, _: AdminUser):
    begin_write(db)
    return save_product(db, product_by_id(db, product_id), data)


@admin.post("/product-forms", response_model=ProductRead, status_code=201)
def create_product_with_image(data: ProductForm, db: Db, _: AdminUser,
                              image: Annotated[UploadFile | None, File()] = None):
    uploaded = read_image(image) if image else None
    begin_write(db)
    return save_product(db, Product(), data, uploaded=uploaded)


@admin.put("/product-forms/{product_id}", response_model=ProductRead)
def update_product_with_image(product_id: RecordId, data: ProductForm, db: Db, _: AdminUser,
                              image: Annotated[UploadFile | None, File()] = None):
    uploaded = read_image(image) if image else None
    begin_write(db)
    product = product_by_id(db, product_id)
    return save_product(db, product, data.model_copy(update={"image": product.image}), uploaded=uploaded)


@admin.delete("/products/{product_id}", status_code=204, response_class=Response)
def delete_product(product_id: RecordId, db: Db, _: AdminUser):
    begin_write(db)
    product = product_by_id(db, product_id)
    image = product.image
    db.delete(product)
    db.flush()
    remove_unused_image(db, image)
    db.commit()
