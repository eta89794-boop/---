from contextlib import asynccontextmanager
from datetime import timedelta, timezone
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from starlette.exceptions import HTTPException as StarletteHTTPException

from .create_admin import initialize_admin
from .database import ROOT, initialize_database
from .i18n import LANGUAGE_COOKIE, LANGUAGES, client_messages, get_language, language_link, localized_catalog, t, translate
from .images import image_url
from .models import CatalogImage, Product, ProductSubmission, User
from .routers import auth, catalog, seller, shop
from .schemas import CatalogQuery
from .security import CurrentUser, Db, OptionalUser


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    initialize_admin()
    yield


app = FastAPI(title="Дала Дәмі API", description="№18 нұсқа — фермерлік өнімдерді сату веб-платформасы.",
              version="1.0.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(catalog.admin)
app.include_router(shop.router)
app.include_router(seller.router)
STATIC_DIR = ROOT / "app" / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
templates.env.filters["money"] = lambda value: f"{value:,}".replace(",", " ") + " ₸"
templates.env.filters["image_url"] = image_url
templates.env.globals["role_labels"] = {"buyer": "Сатып алушы", "seller": "Сатушы", "admin": "Әкімші"}
templates.env.globals.update(t=t, ct=localized_catalog, get_language=get_language, languages=LANGUAGES,
                             language_link=language_link, client_messages=client_messages)


def static_asset(filename: str) -> str:
    return f"/static/{filename}?v={(STATIC_DIR / filename).stat().st_mtime_ns}"


templates.env.globals["static_asset"] = static_asset


def local_datetime(value, date_format="%d.%m.%Y %H:%M"):
    return value.replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=5))).strftime(date_format)


templates.env.filters["local_datetime"] = local_datetime


@app.middleware("http")
async def restrict_browser_writes(request: Request, call_next):
    origin = request.headers.get("origin")
    cross_site = request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}
    if request.method not in {"GET", "HEAD", "OPTIONS"} and (
        cross_site or (origin and origin != str(request.base_url).rstrip("/"))
    ):
        return JSONResponse({"detail": translate(get_language(request), "Сұранысты сайттың өз бетінен жіберіңіз.")}, status_code=403)
    response = await call_next(request)
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, error: StarletteHTTPException):
    detail = error.detail
    if isinstance(detail, str):
        detail = translate(get_language(request), detail)
    return JSONResponse({"detail": detail}, status_code=error.status_code, headers=error.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    language = get_language(request)
    return JSONResponse({"detail": [
        {"loc": item["loc"], "type": item["type"], "msg": translate(language, item["msg"].removeprefix("Value error, "))}
        for item in error.errors()
    ]}, status_code=422)


def storefront_context(db, user):
    return {"user": user, "cart_count": shop.cart_read(db, user.id).count}


def login_redirect(request: Request):
    destination = request.url.path
    if request.url.query:
        destination += "?" + request.url.query
    if destination == "/":
        return RedirectResponse("/login", status_code=303)
    return RedirectResponse("/login?" + urlencode({"next": destination}), status_code=303)


@app.get("/language/{language}", include_in_schema=False)
def set_language(request: Request, language: Literal["kk", "ru"], next: str = "/"):
    safe_target = (next.startswith("/") and not next.startswith("//") and
                   "\\" not in next and not any(ord(char) < 32 or ord(char) == 127 for char in next))
    response = RedirectResponse(next if safe_target else "/", status_code=303)
    response.set_cookie(LANGUAGE_COOKIE, language, max_age=60 * 60 * 24 * 365,
                        samesite="lax", httponly=True, secure=request.url.scheme == "https")
    return response


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
@app.get("/register", response_class=HTMLResponse, include_in_schema=False)
def auth_page(request: Request, user: OptionalUser):
    if user is not None:
        return RedirectResponse("/", status_code=303)
    destination = request.query_params.get("next")
    return templates.TemplateResponse(request=request, name="auth.html", context={
        "is_register": request.url.path == "/register",
        "next_query": "?" + urlencode({"next": destination}) if destination else "",
    })


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request, db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    if any(key in CatalogQuery.model_fields for key in request.query_params):
        return RedirectResponse("/products?" + request.url.query, status_code=307)
    return templates.TemplateResponse(request=request, name="home.html", context=storefront_context(db, user))


@app.get("/products", response_class=HTMLResponse, include_in_schema=False)
def products_page(request: Request, query: Annotated[CatalogQuery, Query()], db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    return templates.TemplateResponse(
        request=request, name="products.html", context={
            **storefront_context(db, user),
            "categories": catalog.list_categories(db),
            "catalog": catalog.catalog_page(db, query),
            "query": query,
        },
    )


@app.get("/delivery", response_class=HTMLResponse, include_in_schema=False)
def delivery_page(request: Request, db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    return templates.TemplateResponse(
        request=request, name="delivery.html", context={
            **storefront_context(db, user),
            "delivery_charge": shop.DELIVERY_CHARGE,
            "free_delivery_minimum": shop.FREE_DELIVERY_MINIMUM,
        },
    )


@app.get("/catalog-fragment", response_class=HTMLResponse, include_in_schema=False)
def catalog_fragment(request: Request, query: Annotated[CatalogQuery, Query()], db: Db, _: CurrentUser):
    return templates.TemplateResponse(request=request, name="catalog.html",
                                      context={"catalog": catalog.catalog_page(db, query), "query": query})


@app.get("/products/{product_id}", response_class=HTMLResponse, include_in_schema=False)
def product_detail(request: Request, product_id: catalog.RecordId, db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    context = storefront_context(db, user)
    try:
        context["product"] = catalog.product_by_id(db, product_id)
    except HTTPException:
        return templates.TemplateResponse(request=request, name="missing.html", context=context, status_code=404)
    return templates.TemplateResponse(request=request, name="product.html", context=context)


@app.get("/product-images/{filename}", include_in_schema=False)
def uploaded_image(filename: Annotated[str, Path(pattern=r"^upload-[0-9a-f]{32}\.jpg$")],
                   db: Db, user: OptionalUser):
    public = db.scalar(select(Product.id).where(Product.image == filename).limit(1)) is not None
    seller_owns = user and user.role == "seller" and db.scalar(
        select(ProductSubmission.id).where(ProductSubmission.image == filename, ProductSubmission.seller_id == user.id).limit(1)
    ) is not None
    if public or seller_owns or (user and user.role == "admin"):
        image = db.get(CatalogImage, filename)
        if image is not None:
            return Response(image.content, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})
    raise HTTPException(404, "Сурет табылмады.")


@app.get("/account", response_class=HTMLResponse, include_in_schema=False)
def account(request: Request, db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    orders = shop.user_orders(db, user.id)
    initials = "".join(word[0] for word in user.display_name.split()[:2]).upper()
    return templates.TemplateResponse(request=request, name="account.html", context={
        **storefront_context(db, user), "orders": orders, "initials": initials,
        "order_total": sum(order.total for order in orders),
    })


@app.get("/settings", response_class=HTMLResponse, include_in_schema=False)
def settings_page(request: Request, db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    return templates.TemplateResponse(request=request, name="settings.html", context=storefront_context(db, user))


@app.get("/seller", response_class=HTMLResponse, include_in_schema=False)
def seller_page(request: Request, db: Db, user: OptionalUser):
    if user is None:
        return login_redirect(request)
    if user.role != "seller":
        return templates.TemplateResponse(request=request, name="missing.html", context={
            **storefront_context(db, user), "message": "Бұл бөлім тек сатушыға қолжетімді.",
        }, status_code=403)
    return templates.TemplateResponse(request=request, name="seller.html", context={
        **storefront_context(db, user), "categories": catalog.list_categories(db),
        "submissions": seller.seller_submissions(db, user.id),
    })


def admin_access_denial(request: Request, db, user: User | None) -> Response | None:
    if user is None:
        return login_redirect(request)
    if user.role != "admin":
        return templates.TemplateResponse(request=request, name="missing.html", context={
            **storefront_context(db, user), "message": "Бұл бөлім тек әкімшіге қолжетімді.",
        }, status_code=403)
    return None


@app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
def admin_page(request: Request, db: Db, user: OptionalUser):
    denial = admin_access_denial(request, db, user)
    if denial is not None:
        return denial
    return templates.TemplateResponse(request=request, name="admin.html", context={
        **storefront_context(db, user), "categories": catalog.list_categories(db),
        "products": db.scalars(select(Product).order_by(Product.id)).all(),
        "submissions": seller.pending_submissions(db),
    })


@app.get("/admin/users", response_class=HTMLResponse, include_in_schema=False)
def admin_users_page(request: Request, db: Db, user: OptionalUser):
    denial = admin_access_denial(request, db, user)
    if denial is not None:
        return denial
    users = db.execute(select(User.display_name, User.username, User.role).order_by(User.username)).all()
    return templates.TemplateResponse(request=request, name="admin_users.html", context={
        **storefront_context(db, user), "users": users,
    })
