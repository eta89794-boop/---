from io import BytesIO
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import CatalogImage, Product, ProductSubmission
from .schemas import ProductCreate

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000


def read_image(upload: UploadFile) -> CatalogImage:
    raw = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Суреттің көлемі 5 МБ-тан аспауы керек.")
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise HTTPException(422, "Сурет тым үлкен. Кіші өлшемді файл жүктеңіз.")
            normalized = ImageOps.exif_transpose(image)
            normalized.thumbnail((1600, 1600))
            output = BytesIO()
            normalized.convert("RGB").save(output, "JPEG", quality=86)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
        raise HTTPException(422, "JPEG, PNG немесе WebP пішіміндегі жарамды сурет жүктеңіз.") from None
    return CatalogImage(name="upload-" + uuid4().hex + ".jpg", content=output.getvalue())


def image_url(name: str) -> str:
    return ("/product-images/" if name.startswith("upload-") else "/static/assets/") + name


def remove_unused_image(db: Session, name: str | None) -> None:
    if not name or not name.startswith("upload-"):
        return
    if db.scalar(select(Product.id).where(Product.image == name).limit(1)) is not None:
        return
    if db.scalar(select(ProductSubmission.id).where(ProductSubmission.image == name).limit(1)) is not None:
        return
    image = db.get(CatalogImage, name)
    if image is not None:
        db.delete(image)


def parse_product_form(data: Annotated[str, Form(max_length=6500)]) -> ProductCreate:
    try:
        return ProductCreate.model_validate_json(data)
    except ValidationError as error:
        raise RequestValidationError(error.errors(include_input=False)) from None


ProductForm = Annotated[ProductCreate, Depends(parse_product_form)]
