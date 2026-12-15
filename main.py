from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator, model_validator

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="SOINU Equipo 4")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

ENTRADAS = [
    {"id": 1, "nombre": "Abono general", "descripcion": "Acceso a todos los días del festival.", "precio": 80.0, "plazas_totales": 500, "max_por_compra": 6, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General"},
    {"id": 2, "nombre": "Day Pass", "descripcion": "Acceso a un único día del festival.", "precio": 35.0, "plazas_totales": 300, "max_por_compra": 6, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General"},
    {"id": 3, "nombre": "VIP", "descripcion": "Acceso a todos los días con zona VIP y barra propia.", "precio": 150.0, "plazas_totales": 100, "max_por_compra": 4, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General y VIP"},
    {"id": 4, "nombre": "Abono + parcela", "descripcion": "Abono general más parcela en la zona de acampada.", "precio": 110.0, "plazas_totales": 80, "max_por_compra": 4, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General y Acampada"},
]

COMPRAS = []


def buscar_tipo(tipo_id):
    return next((e for e in ENTRADAS if e["id"] == tipo_id), None)


def buscar_compra(compra_id):
    return next((c for c in COMPRAS if c["id"] == compra_id), None)


def siguiente_id(compras):
    return max((c["id"] for c in compras), default=0) + 1


def plazas_libres(entrada):
    return entrada["plazas_totales"] - sum(c["cantidad"] for c in COMPRAS if c["tipo_id"] == entrada["id"])


def estado_entrada(entrada):
    return "agotado" if plazas_libres(entrada) <= 0 else "disponible"


def con_plazas(entrada):
    return {**entrada, "plazas_libres": plazas_libres(entrada), "estado": estado_entrada(entrada)}


def calcular_total(entrada, cantidad):
    return round(entrada["precio"] * cantidad, 2)


class CompraNueva(BaseModel):
    tipo_id: int = Field(ge=1)
    fecha: date | None = None
    cantidad: int = Field(ge=1, le=6)
    nombre: str = Field(min_length=2, max_length=50)
    apellido: str = Field(min_length=2, max_length=50)
    correo: str = Field(max_length=100, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    @field_validator("nombre", "apellido", mode="before")
    @classmethod
    def quitar_espacios(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("correo", mode="before")
    @classmethod
    def correo_en_minusculas(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @model_validator(mode="after")
    def comprobar_tipo_y_fecha(self):
        entrada = buscar_tipo(self.tipo_id)
        if entrada is None:
            raise ValueError("Tipo de entrada no válido")
        if self.cantidad > entrada["max_por_compra"]:
            raise ValueError(f"Máximo {entrada['max_por_compra']} entradas por compra para este tipo")
        if entrada["nombre"] == "Day Pass":
            if self.fecha is None:
                raise ValueError("Elige el día para el Day Pass")
            if not date.fromisoformat(entrada["fecha_inicio"]) <= self.fecha <= date.fromisoformat(entrada["fecha_fin"]):
                raise ValueError("El día elegido debe estar dentro del festival")
        return self


@app.get("/api/entradas")
def api_listar_entradas():
    return [con_plazas(e) for e in ENTRADAS]


@app.get("/api/entradas/{entrada_id}")
def api_obtener_entrada(entrada_id: int):
    entrada = buscar_tipo(entrada_id)
    if entrada is None:
        raise HTTPException(status_code=404, detail="Entrada no encontrada")
    return con_plazas(entrada)


@app.post("/api/compras", status_code=201)
def api_crear_compra(datos: CompraNueva):
    entrada = buscar_tipo(datos.tipo_id)
    if datos.cantidad > plazas_libres(entrada):
        raise HTTPException(status_code=409, detail="No quedan plazas suficientes")
    compra = {
        "id": siguiente_id(COMPRAS),
        "tipo_id": entrada["id"],
        "nombre_entrada": entrada["nombre"],
        "fecha": datos.fecha.isoformat() if datos.fecha else None,
        "cantidad": datos.cantidad,
        "total": calcular_total(entrada, datos.cantidad),
        "nombre": datos.nombre,
        "apellido": datos.apellido,
        "correo": datos.correo,
        "fecha_compra": datetime.now().isoformat(timespec="seconds"),
    }
    COMPRAS.append(compra)
    return compra


@app.get("/api/compras/{compra_id}")
def api_obtener_compra(compra_id: int):
    compra = buscar_compra(compra_id)
    if compra is None:
        raise HTTPException(status_code=404, detail="Compra no encontrada")
    return compra


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    return templates.TemplateResponse(request, "index.html")


if __name__ == "__main__":
    from aula import Cliente
    c = Cliente(app)
    print(c.get("/salud").json())