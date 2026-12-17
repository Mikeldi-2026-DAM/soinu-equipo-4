import re
import sqlite3
from threading import Lock
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from db import conectar, crear_tablas

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="SOINU Equipo 4")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

crear_tablas()


def formato_fecha(texto):
    return datetime.fromisoformat(texto).strftime("%d/%m/%Y %H:%M")


templates.env.filters["fecha"] = formato_fecha

ENTRADAS = [
    {"id": 1, "nombre": "Abono general", "descripcion": "Acceso a todos los días del festival.", "precio": 80.0, "plazas_totales": 500, "max_por_compra": 6, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General"},
    {"id": 2, "nombre": "Day Pass", "descripcion": "Acceso a un único día del festival.", "precio": 35.0, "plazas_totales": 300, "max_por_compra": 6, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General"},
    {"id": 3, "nombre": "VIP", "descripcion": "Acceso a todos los días con zona VIP y barra propia.", "precio": 150.0, "plazas_totales": 100, "max_por_compra": 4, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General y VIP"},
    {"id": 4, "nombre": "Abono + parcela", "descripcion": "Abono general más parcela en la zona de acampada.", "precio": 110.0, "plazas_totales": 80, "max_por_compra": 4, "fecha_inicio": "2026-09-01", "fecha_fin": "2026-09-15", "zonas_acceso": "General y Acampada"},
]

COMPRAS = []
CERROJO = Lock()  # comprobar plazas y guardar la compra va junto: dos compras a la vez no pueden vender de más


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


def crear_compra(entrada, fecha, cantidad, nombre, apellido, correo):
    compra = {
        "id": siguiente_id(COMPRAS),
        "tipo_id": entrada["id"],
        "nombre_entrada": entrada["nombre"],
        "fecha": fecha,
        "cantidad": cantidad,
        "total": calcular_total(entrada, cantidad),
        "nombre": nombre,
        "apellido": apellido,
        "correo": correo,
        "fecha_compra": datetime.now().isoformat(timespec="seconds"),
    }
    COMPRAS.append(compra)
    return compra


def comprobar_compra(entrada, cantidad, fecha, nombre, apellido, correo):
    if not 2 <= len(nombre) <= 50 or not 2 <= len(apellido) <= 50:
        return "El nombre y el apellido deben tener entre 2 y 50 caracteres."
    if len(correo) > 100 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", correo):
        return "El correo no es válido."
    if not (cantidad.isascii() and cantidad.isdigit()) or not 1 <= int(cantidad) <= entrada["max_por_compra"]:
        return f"La cantidad debe ser un número entre 1 y {entrada['max_por_compra']}."
    if entrada["nombre"] == "Day Pass":
        try:
            dia = date.fromisoformat(fecha)
        except ValueError:
            return "Elige el día para el Day Pass."
        if not date.fromisoformat(entrada["fecha_inicio"]) <= dia <= date.fromisoformat(entrada["fecha_fin"]):
            return "El día elegido debe estar dentro del festival."
    if int(cantidad) > plazas_libres(entrada):
        return "No quedan plazas suficientes."
    return None


def documento_valido(documento):
    doc = documento.strip().upper()
    if re.fullmatch(r"\d{8}[A-Z]", doc):
        numero = int(doc[:8])
    elif re.fullmatch(r"[XYZ]\d{7}[A-Z]", doc):
        numero = int("XYZ".index(doc[0]) * 10**7 + int(doc[1:8]))
    else:
        return False
    return doc[8] == LETRAS[numero % 23]


LETRAS = "TRWAGMYFPDXBNJZSQVHLCKE"

def pagina_error(request, codigo, mensaje):
    return templates.TemplateResponse(request, "error.html", {"codigo": codigo, "mensaje": mensaje}, status_code=codigo)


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
    fecha = datos.fecha.isoformat() if datos.fecha and entrada["nombre"] == "Day Pass" else None
    with CERROJO:
        if datos.cantidad > plazas_libres(entrada):
            raise HTTPException(status_code=409, detail="No quedan plazas suficientes")
        return crear_compra(entrada, fecha, datos.cantidad, datos.nombre, datos.apellido, datos.correo)


@app.get("/api/compras/{compra_id}")
def api_obtener_compra(compra_id: int):
    compra = buscar_compra(compra_id)
    if compra is None:
        raise HTTPException(status_code=404, detail="Compra no encontrada")
    return compra


@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    return templates.TemplateResponse(request, "index.html", {"entradas": [con_plazas(e) for e in ENTRADAS]})


@app.get("/entradas/{entrada_id}", response_class=HTMLResponse)
def pagina_entrada(request: Request, entrada_id: int):
    entrada = buscar_tipo(entrada_id)
    if entrada is None:
        return pagina_error(request, 404, "Esa entrada no existe")
    return templates.TemplateResponse(request, "entrada.html", {"entrada": con_plazas(entrada)})


@app.get("/entradas/{entrada_id}/comprar", response_class=HTMLResponse)
def formulario_compra(request: Request, entrada_id: int):
    entrada = buscar_tipo(entrada_id)
    if entrada is None:
        return pagina_error(request, 404, "Esa entrada no existe")
    return templates.TemplateResponse(request, "comprar.html", {"entrada": con_plazas(entrada), "valores": {}})


@app.post("/comprar")
def comprar(request: Request, tipo_id: int = Form(0), fecha: str = Form(""), cantidad: str = Form(""), nombre: str = Form(""), apellido: str = Form(""), correo: str = Form("")):
    entrada = buscar_tipo(tipo_id)
    if entrada is None:
        return pagina_error(request, 404, "Esa entrada no existe")
    nombre, apellido, correo, cantidad = nombre.strip(), apellido.strip(), correo.strip().lower(), cantidad.strip()
    with CERROJO:
        error = comprobar_compra(entrada, cantidad, fecha, nombre, apellido, correo)
        if not error:
            compra = crear_compra(entrada, fecha if entrada["nombre"] == "Day Pass" else None, int(cantidad), nombre, apellido, correo)
    if error:
        valores = {"fecha": fecha, "cantidad": cantidad, "nombre": nombre, "apellido": apellido, "correo": correo}
        return templates.TemplateResponse(request, "comprar.html", {"entrada": con_plazas(entrada), "valores": valores, "error": error}, status_code=400)
    return RedirectResponse(f"/compra/{compra['id']}", status_code=303)


@app.get("/compra/{compra_id}", response_class=HTMLResponse)
def pagina_compra(request: Request, compra_id: int):
    compra = buscar_compra(compra_id)
    if compra is None:
        return pagina_error(request, 404, "Esa compra no existe")
    return templates.TemplateResponse(request, "compra.html", {"compra": compra})

@app.get("/usuarios", response_class=HTMLResponse)
def listar_usuarios(request: Request):
    # TODO: sustituye esto por tu consulta a la BD
    # Cada usuario con: id, nombre, apellidos, correo, documento
    usuarios = []
    return templates.TemplateResponse(request, "usuarios.html", {"usuarios": usuarios})

@app.get("/usuarios", response_class=HTMLResponse)
def lista_usuarios(request: Request):
    with conectar() as con:
        usuarios = con.execute("SELECT * FROM usuarios").fetchall()
    return templates.TemplateResponse(request, "usuarios.html", {"usuarios": usuarios})


def comprobar_usuario(nombre, apellidos, correo, documento):
    if not nombre or not apellidos:
        return "El nombre y los apellidos son obligatorios."
    if len(correo) > 100 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", correo):
        return "El correo no es válido."
    if not documento_valido(documento):
        return "El DNI o NIE no es válido."
    return None


@app.get("/usuarios/nuevo", response_class=HTMLResponse)
def formulario_alta(request: Request):
    return templates.TemplateResponse(request, "usuario_form.html", {"usuario": {}, "titulo": "Alta de usuario", "accion": "/usuarios/nuevo"})


@app.post("/usuarios/nuevo")
def alta_usuario(request: Request, nombre: str = Form(""), apellidos: str = Form(""), correo: str = Form(""), documento: str = Form("")):
    nombre, apellidos = nombre.strip(), apellidos.strip()
    correo, documento = correo.strip().lower(), documento.strip().upper()
    error = comprobar_usuario(nombre, apellidos, correo, documento)
    if not error:
        try:
            with conectar() as con:
                cur = con.execute(
                    "INSERT INTO usuarios (nombre, apellidos, correo, documento, fecha_alta) VALUES (?, ?, ?, ?, ?)",
                    (nombre, apellidos, correo, documento, datetime.now().isoformat(timespec="seconds")),
                )
            return RedirectResponse(f"/usuarios/{cur.lastrowid}", status_code=303)
        except sqlite3.IntegrityError:
            error = "Ya existe un usuario con ese correo o documento."
    usuario = {"nombre": nombre, "apellidos": apellidos, "correo": correo, "documento": documento}
    return templates.TemplateResponse(request, "usuario_form.html", {"usuario": usuario, "error": error, "titulo": "Alta de usuario", "accion": "/usuarios/nuevo"}, status_code=400)



@app.get("/usuarios/{usuario_id}", response_class=HTMLResponse)
def ficha_usuario(request: Request, usuario_id: int):
    with conectar() as con:
        usuario = con.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    if usuario is None:
        return pagina_error(request, 404, "Usuario no encontrado")
    return templates.TemplateResponse(request, "usuario.html", {"usuario": usuario})


@app.get("/salud")
def salud():
    return {"ok": True}

def buscar_usuario(usuario_id):
    with conectar() as con:
        return con.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()


def formulario_edicion(request, usuario, usuario_id, error=None, codigo=200):
    contexto = {"usuario": usuario, "titulo": "Modificar usuario", "accion": f"/usuarios/{usuario_id}/editar"}
    if error:
        contexto["error"] = error
    return templates.TemplateResponse(request, "usuario_form.html", contexto, status_code=codigo)


@app.get("/usuarios/{usuario_id}/editar", response_class=HTMLResponse)
def formulario_editar(request: Request, usuario_id: int):
    usuario = buscar_usuario(usuario_id)
    if usuario is None:
        return pagina_error(request, 404, "Usuario no encontrado")
    return formulario_edicion(request, usuario, usuario_id)


@app.post("/usuarios/{usuario_id}/editar")
def editar_usuario(request: Request, usuario_id: int, nombre: str = Form(""), apellidos: str = Form(""), correo: str = Form(""), documento: str = Form("")):
    if buscar_usuario(usuario_id) is None:
        return pagina_error(request, 404, "Usuario no encontrado")
    nombre, apellidos = nombre.strip(), apellidos.strip()
    correo, documento = correo.strip().lower(), documento.strip().upper()
    error = comprobar_usuario(nombre, apellidos, correo, documento)
    if not error:
        try:
            with conectar() as con:
                # la fecha de alta no se toca nunca
                cur = con.execute(
                    "UPDATE usuarios SET nombre = ?, apellidos = ?, correo = ?, documento = ? WHERE id = ?",
                    (nombre, apellidos, correo, documento, usuario_id),
                )
            if cur.rowcount == 0:
                return pagina_error(request, 404, "Usuario no encontrado")
            return RedirectResponse(f"/usuarios/{usuario_id}", status_code=303)
        except sqlite3.IntegrityError:
            error = "Ya existe otro usuario con ese correo o documento."
    usuario = {"nombre": nombre, "apellidos": apellidos, "correo": correo, "documento": documento}
    return formulario_edicion(request, usuario, usuario_id, error, 400)


@app.post("/usuarios/{usuario_id}/borrar")
def borrar_usuario(request: Request, usuario_id: int):
    with conectar() as con:
        cur = con.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
    if cur.rowcount == 0:
        return pagina_error(request, 404, "Usuario no encontrado")
    return RedirectResponse("/usuarios", status_code=303)

@app.exception_handler(StarletteHTTPException)
async def error_http(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    mensajes = {404: "Esa página no existe", 405: "Método no permitido"}
    return pagina_error(request, exc.status_code, mensajes.get(exc.status_code, "Algo ha salido mal"))


@app.exception_handler(RequestValidationError)
async def error_validacion(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": jsonable_encoder(exc.errors())}, status_code=422)
    return pagina_error(request, 400, "Los datos enviados no son válidos")


if __name__ == "__main__":
    from aula import Cliente
    c = Cliente(app)
    print(c.get("/salud").json())