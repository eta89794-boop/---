import re
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Price = Annotated[int, Field(gt=0, le=1_000_000)]
Quantity = Annotated[int, Field(ge=1, le=99)]
Username = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-zA-Z0-9_.-]{3,32}$")]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
DeliveryMethod = Literal["delivery", "pickup"]


def check_password_size(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Құпиясөзде жарамсыз таңба бар.")
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Құпиясөздің ұзындығы 72 байттан аспауы керек.")
    return value


Password = Annotated[str, Field(min_length=8, max_length=72), AfterValidator(check_password_size)]


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CategoryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=2, max_length=70)


class CategoryRead(ReadModel):
    id: int
    name: str


class ProductCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    category_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=100)
    farm: str = Field(min_length=2, max_length=100)
    price: Price
    unit: str = Field(min_length=1, max_length=20)
    image: str = Field(default="harvest.jpg", pattern=r"^(?:[a-z-]+|upload-[0-9a-f]{32})\.jpg$", max_length=80)
    description: str = Field(min_length=10, max_length=1000)


class ProductRead(ReadModel, ProductCreate):
    id: int
    category: CategoryRead


class CatalogQuery(BaseModel):
    q: str = Field(default="", max_length=100)
    category_id: int | None = Field(default=None, gt=0)
    min_price: int | None = Field(default=None, ge=0, le=1_000_000)
    max_price: int | None = Field(default=None, ge=0, le=1_000_000)
    sort: Literal["featured", "price-low", "price-high"] = "featured"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=3, ge=1, le=50)
    favorites_only: bool = False
    saved_ids: list[Annotated[int, Field(gt=0)]] = Field(default_factory=list, max_length=200)

    @field_validator("category_id", "min_price", "max_price", mode="before")
    @classmethod
    def empty_filter(cls, value):
        return None if value == "" else value

    @model_validator(mode="after")
    def validate_range(self):
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("Ең төменгі баға ең жоғарғы бағадан аспауы керек.")
        return self


class ProductPage(BaseModel):
    items: list[ProductRead]
    page: int
    page_size: int
    total: int
    pages: int


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: Username
    display_name: DisplayName
    password: Password
    role: Literal["buyer", "seller"] = "buyer"


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: DisplayName | None = None
    username: Username | None = None


class PasswordUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: Annotated[str, Field(min_length=1, max_length=72), AfterValidator(check_password_size)]
    new_password: Password

    @model_validator(mode="after")
    def validate_new_password(self):
        if self.current_password == self.new_password:
            raise ValueError("Жаңа құпиясөз қазіргі құпиясөзден өзгеше болуы керек.")
        return self


class UserRead(ReadModel):
    id: int
    username: str
    display_name: str
    role: Literal["buyer", "seller", "admin"]


class SubmissionRead(ReadModel):
    id: int
    name: str
    farm: str
    description: str
    price: Price
    unit: str
    image: str
    category_id: int | None
    seller_id: int
    status: Literal["pending", "approved", "rejected", "withdrawn"] = Field(validation_alias="effective_status")


class SubmissionDecision(BaseModel):
    status: Literal["approved", "rejected"]


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class CartAdd(BaseModel):
    product_id: int = Field(gt=0)
    quantity: Quantity = 1


class CartUpdate(BaseModel):
    quantity: Quantity


class CartItemRead(ReadModel):
    quantity: int
    product: ProductRead


class CartRead(BaseModel):
    items: list[CartItemRead]
    count: int
    subtotal: int
    delivery_fee: int


class OrderCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    method: DeliveryMethod
    customer: DisplayName
    phone: str = Field(min_length=10, max_length=24, pattern=r"^\+?[0-9 ()-]+$")
    address: str | None = Field(default=None, max_length=160)

    @field_validator("phone")
    @classmethod
    def check_digits(cls, value: str) -> str:
        if len(re.sub(r"[^0-9]", "", value)) not in (10, 11):
            raise ValueError("Телефон нөмірінде 10 немесе 11 цифр болуы керек.")
        return value

    @model_validator(mode="after")
    def check_delivery_address(self):
        if self.method == "delivery" and len(self.address or "") < 5:
            raise ValueError("Жеткізу үшін көшені және үй нөмірін көрсетіңіз.")
        return self


class OrderItemRead(ReadModel):
    name: str
    unit: str
    price: int
    quantity: int


class OrderRead(ReadModel):
    id: int
    created_at: datetime
    method: DeliveryMethod
    subtotal: int
    delivery_fee: int
    total: int
    items: list[OrderItemRead]

    @field_validator("created_at")
    @classmethod
    def add_timezone(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
