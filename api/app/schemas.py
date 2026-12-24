from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Register(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=128)


class ChangePassword(BaseModel):
    current: str = Field(max_length=128)
    new: str = Field(min_length=10, max_length=128)


class Settings(BaseModel):
    allowed_origins: list[str] = Field(max_length=20)

    @field_validator("allowed_origins")
    @classmethod
    def clean(cls, values):
        out = []
        for v in values:
            v = v.strip().rstrip("/").lower()
            if not v:
                continue
            if not v.startswith(("http://", "https://")) or v.count("/") != 2:
                raise ValueError(f"Use o formato https://sualoja.com.br (recebido: {v})")
            out.append(v)
        return out


class Size(BaseModel):
    label: str = Field(min_length=1, max_length=12)
    chest: tuple[float, float] | None = None
    waist: tuple[float, float] | None = None
    hips: tuple[float, float] | None = None

    @model_validator(mode="after")
    def check(self):
        ranges = [r for r in (self.chest, self.waist, self.hips) if r]
        if not ranges:
            raise ValueError("Informe ao menos uma medida para o tamanho.")
        if any(not (20 <= low <= high <= 250) for low, high in ranges):
            raise ValueError("Faixas em centímetros, do menor para o maior (20 a 250).")
        return self


class ProductIn(BaseModel):
    external_id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=200)
    category: Literal["top", "bottom", "one-piece"]
    fit: Literal["slim", "regular", "loose"] = "regular"
    sex: Literal["female", "male", "unisex"] = "unisex"
    sizes: list[Size] = Field(min_length=1, max_length=20)


class Credits(BaseModel):
    amount: int = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(default="compra de pacote", max_length=60)


class NewOrder(BaseModel):
    credits: int = Field(gt=0)


class Forgot(BaseModel):
    email: str = Field(max_length=200)


class Reset(BaseModel):
    token: str = Field(max_length=500)
    password: str = Field(min_length=10, max_length=128)
