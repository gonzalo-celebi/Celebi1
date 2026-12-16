from contextlib import asynccontextmanager
from datetime import datetime
import os
from pathlib import Path
import sys
from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import uvicorn

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DIR_STATIC = Path(__file__).resolve().parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

import base_datos

DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
CATEGORIAS_POR_DEFECTO = ["Examen", "Entrega", "Prácticas", "Fútbol", "Otro"]
PRIORIDADES_VALIDAS = {"Alta", "Media", "Baja"}
ASIGNATURAS_BASE = ["APMD", "BDNR", "PBDA", "PSAL", "ENGL"]


def _formatear_fecha_con_dia(fecha_str: str) -> str:
    try:
        dt = datetime.strptime(fecha_str, "%Y-%m-%d")
        return f"{DIAS_SEMANA[dt.weekday()]} {dt.strftime('%d/%m/%Y')}"
    except ValueError:
        return fecha_str


def _normalizar_fecha_tarea(texto_fecha: str) -> str:
    texto = (texto_fecha or "").strip()
    if not texto:
        return ""
    formatos = [
        "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y",
        "%d/%m/%y", "%d-%m-%y", "%d/%m", "%d-%m",
    ]
    anio_actual = datetime.now().year
    for fmt in formatos:
        try:
            dt = datetime.strptime(texto, fmt)
            if fmt in ("%d/%m", "%d-%m"):
                dt = dt.replace(year=anio_actual)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError("Formato de fecha no válido. Usa YYYY-MM-DD o DD/MM/YYYY.")


def _a_formato_europeo(fecha_iso: str) -> str:
    if not fecha_iso:
        return ""
    try:
        return datetime.strptime(fecha_iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return fecha_iso


def _validar_fecha_iso(fecha: str) -> str:
    texto = (fecha or "").strip()
    try:
        datetime.strptime(texto, "%Y-%m-%d")
    except ValueError as err:
        raise HTTPException(status_code=400, detail="La fecha debe tener el formato YYYY-MM-DD.") from err
    return texto


def _generar_mensaje_celebi(examenes: int, entregas: int, practicas: int, tareas: int) -> str:
    if examenes + entregas + practicas == 0 and tareas == 0:
        return "¡Todo despejado! El flujo temporal está en calma absoluta. Ni un solo examen ni entrega a la vista."
    if examenes > 0:
        return (
            f"¡Ojo avizor! En los próximos 7 días tienes {examenes} examen(es), "
            f"{entregas} entrega(s) y {practicas} práctica(s). Hora de concentrarse a tope."
        )
    return (
        f"Sin exámenes en el radar, pero tocan {entregas} entrega(s), "
        f"{practicas} práctica(s) y {tareas} tarea(s) pendiente(s)."
    )


class CeldaHorarioPayload(BaseModel):
    dia: str
    hora: str
    asignatura: str = ""


class FranjaItemPayload(BaseModel):
    etiqueta: str
    es_descanso: bool = False
    etiqueta_anterior: Optional[str] = None


class FranjasUpdatePayload(BaseModel):
    franjas: list[FranjaItemPayload] = Field(min_length=1)


class EventoCreatePayload(BaseModel):
    fecha: str
    titulo: str
    hora: str = ""
    categoria: str = "Otro"


class EventoUpdatePayload(BaseModel):
    titulo: str
    hora: str = ""
    categoria: str = "Otro"
    fecha: Optional[str] = None


class TareaCreatePayload(BaseModel):
    texto: str
    prioridad: str = "Media"
    fecha_limite: str = ""


class TareaPatchPayload(BaseModel):
    tachada: Optional[bool] = None
    archivada: Optional[bool] = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    base_datos.inicializar_bd()
    yield


app = FastAPI(title="Celebi Cloud API & PWA", lifespan=lifespan)

origenes_env = os.environ.get("CELEBI_CORS_ORIGINS", "*").strip()
origenes_cors = [o.strip() for o in origenes_env.split(",") if o.strip()] if origenes_env else ["*"]
usar_credenciales = "*" not in origenes_cors

app.add_middleware(
    CORSMiddleware,
    allow_origins=origenes_cors,
    allow_credentials=usar_credenciales,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _archivo_pwa(nombre: str, media_type: Optional[str] = None, headers: Optional[dict[str, str]] = None):
    ruta = DIR_STATIC / nombre
    if not ruta.is_file():
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    return FileResponse(ruta, media_type=media_type, headers=headers)


# --- RUTAS ESTÁTICAS PWA (EXPLÍCITAS PARA NO EXPONER EL REPOSITORIO) ---

@app.get("/", include_in_schema=False)
def pwa_index():
    return _archivo_pwa("index.html", media_type="text/html", headers={"Cache-Control": "no-cache"})


@app.get("/styles.css", include_in_schema=False)
def pwa_styles():
    return _archivo_pwa("styles.css", media_type="text/css")


@app.get("/app.js", include_in_schema=False)
def pwa_js():
    return _archivo_pwa("app.js", media_type="application/javascript")


@app.get("/manifest.json", include_in_schema=False)
def pwa_manifest():
    return _archivo_pwa("manifest.json", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def pwa_sw():
    return _archivo_pwa(
        "sw.js",
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


@app.get("/icon.svg", include_in_schema=False)
def pwa_icon():
    return _archivo_pwa("icon.svg", media_type="image/svg+xml")


# --- ENDPOINTS API REST ---

@app.get("/api/health")
def api_health():
    return {
        "status": "ok",
        "project": base_datos.PROJECT_ID,
        "database": base_datos.DATABASE_ID,
    }


@app.get("/api/dashboard")
def api_dashboard():
    hoy = datetime.now()
    dia_semana_hoy = DIAS_SEMANA[hoy.weekday()].lower()
    fecha_hoy = f"Hoy es {dia_semana_hoy}, {hoy.day} de {MESES[hoy.month]} de {hoy.year}"

    eventos_raw = base_datos.obtener_eventos_proximos_7_dias()
    tareas_raw = base_datos.obtener_tareas_proximas_7_dias()

    examenes, entregas, practicas, otros = [], [], [], []
    for id_ev, fecha, titulo, hora, categoria in eventos_raw:
        fecha_fmt = _formatear_fecha_con_dia(fecha)
        info_tiempo = fecha_fmt if not hora else f"{fecha_fmt} a las {hora}"
        item = {
            "id": id_ev,
            "fecha": fecha,
            "titulo": titulo,
            "hora": hora,
            "categoria": categoria,
            "info_tiempo": info_tiempo,
        }
        if categoria == "Examen":
            examenes.append(item)
        elif categoria == "Entrega":
            entregas.append(item)
        elif categoria in ("Prácticas", "Práctica"):
            practicas.append(item)
        else:
            otros.append(item)

    tareas = [
        {
            "id": id_t,
            "texto": texto,
            "prioridad": prioridad,
            "fecha_limite": fecha_lim,
            "fecha_formateada": _formatear_fecha_con_dia(fecha_lim),
        }
        for id_t, texto, prioridad, fecha_lim in tareas_raw
    ]

    conteos = {
        "examenes": len(examenes),
        "entregas": len(entregas),
        "practicas": len(practicas),
        "tareas": len(tareas),
    }

    return {
        "fecha_hoy": fecha_hoy,
        "mensaje": _generar_mensaje_celebi(
            conteos["examenes"], conteos["entregas"], conteos["practicas"], conteos["tareas"]
        ),
        "conteos": conteos,
        "examenes": examenes,
        "entregas": entregas,
        "practicas": practicas,
        "otros": otros,
        "tareas": tareas,
    }


def _construir_respuesta_horario():
    franjas_raw = base_datos.obtener_franjas_horarias()
    clases_raw = base_datos.obtener_horario()

    clases_mapa: dict[str, dict[str, str]] = {dia: {} for dia in base_datos.DIAS_SEMANA_HORARIO}
    extras = set()
    for dia, hora, asignatura in clases_raw:
        if dia in clases_mapa and hora and asignatura:
            clases_mapa[dia][hora] = asignatura
            if asignatura not in ASIGNATURAS_BASE:
                extras.add(asignatura)

    return {
        "dias": list(base_datos.DIAS_SEMANA_HORARIO),
        "franjas": [
            {
                "id": id_f,
                "etiqueta": etiqueta,
                "orden": orden,
                "es_descanso": bool(es_descanso),
            }
            for id_f, etiqueta, orden, es_descanso in franjas_raw
        ],
        "clases": clases_mapa,
        "asignaturas_sugeridas": ASIGNATURAS_BASE + sorted(extras),
    }


@app.get("/api/horario")
def api_get_horario():
    return _construir_respuesta_horario()


@app.put("/api/horario/celda")
def api_put_celda_horario(payload: CeldaHorarioPayload):
    dia = payload.dia.strip()
    hora = payload.hora.strip()
    asignatura = payload.asignatura.strip().upper()

    if dia not in base_datos.DIAS_SEMANA_HORARIO:
        raise HTTPException(status_code=400, detail=f"Día inválido: '{dia}'.")
    if not hora:
        raise HTTPException(status_code=400, detail="La franja horaria es obligatoria.")

    if not asignatura:
        base_datos.borrar_clase_horario(dia, hora)
        return {"ok": True, "deleted": True, "dia": dia, "hora": hora, "asignatura": ""}

    base_datos.guardar_clase_horario(dia, hora, asignatura)
    return {"ok": True, "deleted": False, "dia": dia, "hora": hora, "asignatura": asignatura}


@app.put("/api/horario/franjas")
def api_put_franjas(payload: FranjasUpdatePayload):
    try:
        base_datos.guardar_franjas_horarias([item.model_dump() for item in payload.franjas])
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    return _construir_respuesta_horario()


@app.get("/api/horario/plantilla")
def api_exportar_plantilla():
    return base_datos.exportar_plantilla_horario()


@app.post("/api/horario/plantilla")
def api_importar_plantilla(datos: dict[str, Any] = Body(...)):
    try:
        n_franjas, n_clases = base_datos.importar_plantilla_horario(datos)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    return {
        "ok": True,
        "franjas": n_franjas,
        "clases": n_clases,
    }


@app.get("/api/eventos")
def api_get_eventos(
    fecha: Optional[str] = Query(default=None),
    mes: Optional[str] = Query(default=None),
):
    if fecha is not None:
        fecha = _validar_fecha_iso(fecha)
    eventos = base_datos.obtener_eventos_detallados(fecha=fecha, mes=mes)

    categorias = list(CATEGORIAS_POR_DEFECTO)
    conocidas = set(categorias)
    for _, cat in base_datos.obtener_todos_los_eventos():
        if cat and cat not in conocidas:
            conocidas.add(cat)
            categorias.append(cat)

    return {
        "eventos": eventos,
        "categorias": categorias,
    }


@app.post("/api/eventos", status_code=201)
def api_post_evento(payload: EventoCreatePayload):
    fecha = _validar_fecha_iso(payload.fecha)
    titulo = payload.titulo.strip()
    hora = payload.hora.strip()
    categoria = payload.categoria.strip()

    if not titulo:
        raise HTTPException(status_code=400, detail="El título del evento es obligatorio.")
    if not categoria:
        raise HTTPException(status_code=400, detail="La categoría del evento es obligatoria.")

    id_evento = base_datos.guardar_evento(fecha, titulo, hora, categoria)
    return {
        "id": id_evento,
        "fecha": fecha,
        "titulo": titulo,
        "hora": hora,
        "categoria": categoria,
    }


@app.put("/api/eventos/{id_evento}")
def api_put_evento(id_evento: str, payload: EventoUpdatePayload):
    titulo = payload.titulo.strip()
    hora = payload.hora.strip()
    categoria = payload.categoria.strip()
    fecha = _validar_fecha_iso(payload.fecha) if payload.fecha is not None else None

    if not titulo:
        raise HTTPException(status_code=400, detail="El título del evento es obligatorio.")
    if not categoria:
        raise HTTPException(status_code=400, detail="La categoría del evento es obligatoria.")

    actualizado = base_datos.actualizar_evento(id_evento, titulo, hora, categoria, fecha=fecha)
    if not actualizado:
        raise HTTPException(status_code=404, detail="Evento no encontrado.")

    return {
        "id": id_evento,
        "fecha": fecha,
        "titulo": titulo,
        "hora": hora,
        "categoria": categoria,
    }


@app.delete("/api/eventos/{id_evento}")
def api_delete_evento(id_evento: str):
    base_datos.eliminar_evento(id_evento)
    return {"ok": True, "id": id_evento}


@app.get("/api/tareas")
def api_get_tareas():
    base_datos.purgar_tareas_viejas()
    activas = [
        {
            "id": id_t,
            "texto": texto,
            "prioridad": prio,
            "fecha_limite": fecha_lim,
            "fecha_visual": _a_formato_europeo(fecha_lim),
            "tachada": bool(tachada),
        }
        for id_t, texto, prio, fecha_lim, tachada in base_datos.obtener_tareas_activas()
    ]
    archivadas = [
        {
            "id": id_t,
            "texto": texto,
            "prioridad": prio,
            "fecha_limite": fecha_lim,
            "fecha_visual": _a_formato_europeo(fecha_lim),
            "tachada": bool(tachada),
        }
        for id_t, texto, prio, fecha_lim, tachada in base_datos.obtener_tareas_archivadas()
    ]
    return {"activas": activas, "archivadas": archivadas}


@app.post("/api/tareas", status_code=201)
def api_post_tarea(payload: TareaCreatePayload):
    texto = payload.texto.strip()
    prioridad = payload.prioridad.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="El texto de la tarea es obligatorio.")
    if prioridad not in PRIORIDADES_VALIDAS:
        raise HTTPException(status_code=400, detail="La prioridad debe ser Alta, Media o Baja.")

    try:
        fecha_lim = _normalizar_fecha_tarea(payload.fecha_limite)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err

    id_tarea = base_datos.guardar_tarea(texto, prioridad, fecha_lim)
    return {
        "id": id_tarea,
        "texto": texto,
        "prioridad": prioridad,
        "fecha_limite": fecha_lim,
        "fecha_visual": _a_formato_europeo(fecha_lim),
        "tachada": False,
    }


@app.patch("/api/tareas/{id_tarea}")
def api_patch_tarea(id_tarea: str, payload: TareaPatchPayload):
    if payload.tachada is None and payload.archivada is None:
        raise HTTPException(status_code=400, detail="Debes indicar 'tachada' o 'archivada'.")

    actualizado = base_datos.actualizar_tarea(
        id_tarea,
        tachada=payload.tachada,
        archivada=payload.archivada,
    )
    if not actualizado:
        raise HTTPException(status_code=404, detail="Tarea no encontrada.")

    return {"ok": True, "id": id_tarea}


@app.delete("/api/tareas/{id_tarea}")
def api_delete_tarea(id_tarea: str):
    base_datos.eliminar_tarea(id_tarea)
    return {"ok": True, "id": id_tarea}


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8000")),
    )
