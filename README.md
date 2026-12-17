# Muro de mensajes

Semana 1 de Python (2.º DAM). Una web con FastAPI y Jinja2 donde se escribe un nombre y un mensaje y todos los mensajes
salen en la portada.

> Rellena este README a lo largo de la semana: qué hace el muro, cómo se arranca, qué has ampliado y quién puede borrar.
SOINU EQUIPO 4

## Cómo se arranca

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Abre <http://127.0.0.1:8000/> y, para probar la API, <http://127.0.0.1:8000/docs>.

## Qué he ampliado

(Bloque 5.)


# Entradas

### Datos de cada tipo

- Abono general: id, nombre, descripcion, precio, plazas_totales, plazas_libres, max_por_compra, fecha_inicio, fecha_fin, zonas_acceso, estado
- Day Pass: id, nombre, descripcion, precio, plazas_totales, plazas_libres, max_por_compra, fecha_validez, zonas_acceso, estado
- VIP: id, nombre, descripcion, precio, plazas_totales, plazas_libres, max_por_compra, fecha_inicio, fecha_fin, zonas_acceso, estado
- Abono + parcela: id, nombre, descripcion, precio, plazas_totales, plazas_libres, max_por_compra, fecha_inicio, fecha_fin, zonas_acceso, estado

Campos añadidos y por qué:

- fecha_inicio / fecha_fin / fecha_validez: los abonos valen varios días y el Day Pass solo uno.
- zonas_acceso: el VIP y la parcela dan acceso a zonas distintas.
- estado (disponible / agotado): permite mostrar "Agotada" en la portada y bloquear la compra.
- max_por_compra: evita que una sola persona acapare las plazas.

### Datos de cada compra

- Compra: id, tipo_id, cantidad, total, fecha, nombre, apellido, correo
- No se pide DNI: no es necesario para vender la entrada.

### Reglas

- Mínimo 1 entrada y máximo 6 por compra (o el max_por_compra del tipo, si es menor).
- Si un usuario pide más entradas que plazas libres, no se procesa la compra: error 409 en la API y mensaje en pantalla en la web. No se descuenta nada.
- Si se agotan las plazas de un tipo, su estado cambia a agotado.
- Correo: se aplica .strip().lower() antes de validar y guardar, para eliminar espacios accidentales al copiar y pegar. Debe tener un único @ y un dominio con punto (por ejemplo a@b.com); si no, se rechaza.
- Nombre y apellido: obligatorios, entre 2 y 80 caracteres.
- El total lo calcula siempre el servidor (precio × cantidad), nunca con el precio que llega del formulario.
- El formulario de compra solo envía el id del tipo, la cantidad y los datos del comprador.

# Usuarios

### Datos de cada usuarío

- id, nombre, apellidos, correo, documento (DNI o NIE) y fecha de alta.

### Qué no se puede repetir

- El correo y el documento. Si alguien intenta registrar uno que ya existe, la web le avisa con un código 400.
- El correo se guarda en minúsculas y el documento en mayúsculas.

### Qué se puede modificar

- Nombre, apellidos, correo y documento (sin repetir los de otro usuario).
- La fecha de alta no se cambia nunca.

### Qué es una baja

- Borrar la fila del usuario. Se hace con un botón (POST), no con un enlace.