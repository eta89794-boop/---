from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import begin_write
from ..images import ProductForm, read_image
from ..models import Category, Product, ProductSubmission
from ..schemas import CategoryCreate, CategoryRead, ProductCreate, SubmissionDecision, SubmissionRead
from ..security import AdminUser, Db, SellerUser
from .catalog import RecordId, save_category, save_product

router = APIRouter(tags=["Сатушы және өнімді мақұлдау"])


def seller_submissions(db: Session, seller_id: int):
    return db.scalars(select(ProductSubmission).where(ProductSubmission.seller_id == seller_id)
                      .order_by(ProductSubmission.id.desc())).all()


def pending_submissions(db: Session):
    return db.scalars(select(ProductSubmission).where(
        ProductSubmission.status == "pending", ProductSubmission.withdrawn.is_(False))
                      .order_by(ProductSubmission.id)).all()


@router.post("/api/seller/categories", response_model=CategoryRead, status_code=201)
def create_seller_category(data: CategoryCreate, db: Db, _: SellerUser):
    return save_category(db, Category(), data)


@router.get("/api/seller/submissions", response_model=list[SubmissionRead])
def own_submissions(db: Db, user: SellerUser):
    return seller_submissions(db, user.id)


@router.post("/api/seller/submissions", response_model=SubmissionRead, status_code=201)
def submit_product(data: ProductForm, image: Annotated[UploadFile, File()], db: Db, user: SellerUser):
    uploaded = read_image(image)
    begin_write(db)
    if db.get(Category, data.category_id) is None:
        raise HTTPException(422, "Таңдалған санат табылмады.")
    submission = ProductSubmission(**data.model_dump(exclude={"image"}), seller_id=user.id, image=uploaded.name)
    db.add_all([uploaded, submission])
    db.commit()
    return submission


@router.put("/api/seller/submissions/{submission_id}/withdraw", response_model=SubmissionRead)
def withdraw_submission(submission_id: RecordId, db: Db, user: SellerUser):
    begin_write(db)
    submission = db.scalar(select(ProductSubmission).where(
        ProductSubmission.id == submission_id, ProductSubmission.seller_id == user.id))
    if submission is None:
        raise HTTPException(404, "Өтінім табылмады.")
    if submission.status != "pending":
        raise HTTPException(409, "Тек тексеріліп жатқан өтінімді кері қайтаруға болады.")
    submission.withdrawn = True
    db.commit()
    return submission


@router.get("/api/admin/submissions", response_model=list[SubmissionRead])
def list_pending(db: Db, _: AdminUser):
    return pending_submissions(db)


@router.put("/api/admin/submissions/{submission_id}", response_model=SubmissionRead)
def moderate_product(submission_id: RecordId, decision: SubmissionDecision, db: Db, _: AdminUser):
    begin_write(db)
    submission = db.get(ProductSubmission, submission_id)
    if submission is None:
        raise HTTPException(404, "Өтінім табылмады.")
    if submission.effective_status != "pending":
        raise HTTPException(409, "Бұл өтінім жабылған. Өтінімдер тізімін жаңартыңыз.")
    submission.status = decision.status
    if decision.status == "approved":
        if submission.category_id is None:
            raise HTTPException(422, "Өнімнің санаты жойылған. Өтінімді қабылдамаңыз.")
        data = ProductCreate(category_id=submission.category_id, name=submission.name, farm=submission.farm,
                             price=submission.price, unit=submission.unit, description=submission.description)
        save_product(db, Product(), data, approved_image=submission.image)
    else:
        db.commit()
    return submission
