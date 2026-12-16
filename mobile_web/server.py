from contextlib import asynccontextmanager
from datetime import datetime
import hashlib
import hmac
import logging
import os
from pathlib import Path
import sys
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import uvicorn

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DIR_STATIC = Path(__file__).resolve().parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

import base_datos

logger = logging.getLogger("celebi.web")

DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = [
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
CATEGORIAS_POR_DEFECTO = ["Examen", "Entrega", "Prácticas", "Fútbol", "Otro"]
PRIORIDADES_VALIDAS = {"Alta", "Media", "Baja"}
ASIGNATURAS_BASE = ["APMD", "BDNR", "PBDA", "PSAL", "ENGL"]

_bd_inicializada = False


def _obtener_pin_configurado() -> str:
    if "CELEBI_PIN" not in os.environ:
        return "1234"
    return os.environ["CELEBI_PIN"].strip()


def _generar_token_sesion(pin: str) -> str:
    secreto = os.environ.get("CELEBI_AUTH_SECRET", f"celebi-pin-token-v1:{base_datos.PROJECT_ID}")
    return hmac.new(secreto.encode("utf-8"), pin.encode("utf-8"), hashlib.sha256).hexdigest()


def _token_valido(authorization: Optional[str]) -> bool:
    pin = _obtener_pin_configurado()
    if not pin:
        return True
    if not authorization:
        return False
    partes = authorization.strip().split(None, 1)
    if len(partes) != 2 or partes[0].lower() != "bearer":
        return False
    token = partes[1].strip()
    if not token:
        return False
    return hmac.compare_digest(token, _generar_token_sesion(pin))


def verificar_autenticacion(authorization: Optional[str] = Header(default=None)):
    if not _token_valido(authorization):
        raise HTTPException(
            status_code=401,
            detail="Autenticación requerida. Introduce el PIN de Celebi.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _asegurar_bd_inicializada():
    global _bd_inicializada
    if _bd_inicializada:
        return
    try:
        base_datos.inicializar_bd()
        _bd_inicializada = True
    except Exception as err:
        raise HTTPException(
            status_code=503,
            detail=f"No se pudo conectar con Firestore ({err}). Verifica las credenciales del servicio.",
        ) from err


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


class PinLoginPayload(BaseModel):
    pin: str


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
    global _bd_inicializada
    _bd_inicializada = False
    try:
        base_datos.inicializar_bd()
        _bd_inicializada = True
    except Exception as err:
        logger.warning("No se pudo inicializar Firestore al arrancar: %s", err)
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


# --- RUTAS ESTÁTICAS PWA Y HEALTHCHECK PÚBLICO ---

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


@app.get("/celebi.png", include_in_schema=False)
def pwa_celebi_png():
    for ruta in (
        RAIZ_PROYECTO / "Celebi.png",
        DIR_STATIC / "celebi.png",
        RAIZ_PROYECTO / "celebi.png",
    ):
        if ruta.is_file():
            return FileResponse(ruta, media_type="image/png")
    raise HTTPException(status_code=404, detail="Icono celebi.png no encontrado")


@app.get("/celebi-192.png", include_in_schema=False)
def pwa_celebi_192():
    for ruta in (
        DIR_STATIC / "celebi-192.png",
        DIR_STATIC / "celebi.png",
    ):
        if ruta.is_file():
            return FileResponse(ruta, media_type="image/png")
    raise HTTPException(status_code=404, detail="Icono celebi-192.png no encontrado")


@app.get("/celebi-maskable.png", include_in_schema=False)
def pwa_celebi_maskable():
    for ruta in (
        DIR_STATIC / "celebi-maskable.png",
        DIR_STATIC / "celebi.png",
    ):
        if ruta.is_file():
            return FileResponse(ruta, media_type="image/png")
    raise HTTPException(status_code=404, detail="Icono celebi-maskable.png no encontrado")


@app.get("/celebi.ico", include_in_schema=False)
@app.get("/favicon.ico", include_in_schema=False)
def pwa_celebi_ico():
    for ruta in (
        RAIZ_PROYECTO / "Celebi.ico",
        DIR_STATIC / "celebi.ico",
        RAIZ_PROYECTO / "celebi.ico",
    ):
        if ruta.is_file():
            return FileResponse(ruta, media_type="image/x-icon")
    raise HTTPException(status_code=404, detail="Icono Celebi.ico no encontrado")


@app.get("/healthz", include_in_schema=False)
def cloud_run_healthz():
    return {"status": "ok"}


# --- AUTENTICACIÓN PIN PÚBLICA ---

@app.get("/api/auth/status")
def api_auth_status(authorization: Optional[str] = Header(default=None)):
    pin = _obtener_pin_configurado()
    return {
        "pin_required": bool(pin),
        "authenticated": _token_valido(authorization),
    }


@app.post("/api/auth/login")
def api_auth_login(payload: PinLoginPayload):
    pin_config = _obtener_pin_configurado()
    if not pin_config:
        return {
            "authenticated": True,
            "pin_required": False,
            "token": "",
        }
    if not hmac.compare_digest(payload.pin.strip(), pin_config):
        raise HTTPException(status_code=401, detail="PIN incorrecto.")
    return {
        "authenticated": True,
        "pin_required": True,
        "token": _generar_token_sesion(pin_config),
    }


# --- ENDPOINTS API REST PROTEGIDOS ---

api_router = APIRouter(
    prefix="/api",
    dependencies=[Depends(verificar_autenticacion), Depends(_asegurar_bd_inicializada)],
)


@api_router.get("/health")
def api_health():
    return {
        "status": "ok",
        "project": base_datos.PROJECT_ID,
        "database": base_datos.DATABASE_ID,
    }


@api_router.get("/dashboard")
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


@api_router.get("/horario")
def api_get_horario():
    return _construir_respuesta_horario()


@api_router.put("/horario/celda")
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


@api_router.put("/horario/franjas")
def api_put_franjas(payload: FranjasUpdatePayload):
    try:
        base_datos.guardar_franjas_horarias([item.model_dump() for item in payload.franjas])
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err
    return _construir_respuesta_horario()


@api_router.get("/horario/plantilla")
def api_exportar_plantilla():
    return base_datos.exportar_plantilla_horario()


@api_router.post("/horario/plantilla")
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


@api_router.get("/eventos")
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


@api_router.post("/eventos", status_code=201)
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


@api_router.put("/eventos/{id_evento}")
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


@api_router.delete("/eventos/{id_evento}")
def api_delete_evento(id_evento: str):
    base_datos.eliminar_evento(id_evento)
    return {"ok": True, "id": id_evento}


@api_router.get("/tareas")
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


@api_router.post("/tareas", status_code=201)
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


@api_router.patch("/tareas/{id_tarea}")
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


@api_router.delete("/tareas/{id_tarea}")
def api_delete_tarea(id_tarea: str):
    base_datos.eliminar_tarea(id_tarea)
    return {"ok": True, "id": id_tarea}


app.include_router(api_router)


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8080")),
    )
