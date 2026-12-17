import json
import os
import sqlite3
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

try:
    from google.cloud.firestore_v1.base_query import FieldFilter as _FirestoreFieldFilter
except ImportError:
    class _FirestoreFieldFilter:
        def __init__(self, field_path, op_string, value):
            self.field_path = field_path
            self.op_string = op_string
            self.value = value


DB_PATH = "celebi.db"
PROJECT_ID = os.environ.get("CELEBI_FIRESTORE_PROJECT", "celebi-517922")
DATABASE_ID = os.environ.get("CELEBI_FIRESTORE_DATABASE", "(default)")
FIREBASE_KEY_PATH = os.environ.get(
    "CELEBI_FIREBASE_KEY",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "firebase_key.json"),
)

DIAS_SEMANA_HORARIO = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"]

FRANJAS_POR_DEFECTO = [
    ("09:00-10:10", 0),
    ("10:10-11:20", 0),
    ("11:20-12:30", 0),
    ("12:30-13:40", 0),
    ("13:40-15:00", 1),
    ("15:00-16:10", 0),
    ("16:10-17:20", 0),
    ("17:20-18:30", 0),
    ("18:30-19:40", 0),
]

_TAMANO_LOTE_FIRESTORE = 400
_cliente_firestore = None


def establecer_cliente_firestore(cliente):
    """Permite inyectar un cliente Firestore (útil para pruebas automatizadas)."""
    global _cliente_firestore
    _cliente_firestore = cliente


def reiniciar_cliente_firestore():
    """Limpia el cliente Firestore en caché para forzar una nueva conexión."""
    global _cliente_firestore
    _cliente_firestore = None


def _ahora_iso():
    return datetime.now(timezone.utc).isoformat()


def _clave_doc(*partes):
    return "__".join(urllib.parse.quote(str(parte), safe="") for parte in partes)


def _aplicar_filtro(query, campo, operador, valor):
    return query.where(filter=_FirestoreFieldFilter(campo, operador, valor))


def _ejecutar_lote(db, operaciones):
    if not operaciones:
        return
    for inicio in range(0, len(operaciones), _TAMANO_LOTE_FIRESTORE):
        lote = db.batch()
        for operacion in operaciones[inicio:inicio + _TAMANO_LOTE_FIRESTORE]:
            tipo = operacion[0]
            if tipo == "set":
                lote.set(operacion[1], operacion[2])
            elif tipo == "update":
                lote.update(operacion[1], operacion[2])
            elif tipo == "delete":
                lote.delete(operacion[1])
        lote.commit()


def conectar():
    """Conecta a Google Cloud Firestore (proyecto celebi-517922, base (default))."""
    global _cliente_firestore
    if _cliente_firestore is not None:
        return _cliente_firestore

    from google.cloud import firestore

    error_adc = None
    try:
        cliente = firestore.Client(project=PROJECT_ID, database=DATABASE_ID)
        _cliente_firestore = cliente
        return cliente
    except Exception as err:
        error_adc = err

    rutas_candidatas = []
    posibles = [
        FIREBASE_KEY_PATH,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "firebase_key.json"),
        os.path.abspath("firebase_key.json"),
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        posibles.append(os.path.join(meipass, "firebase_key.json"))
    if getattr(sys, "frozen", False):
        posibles.append(
            os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "firebase_key.json")
        )
    for ruta in posibles:
        if ruta and ruta not in rutas_candidatas:
            rutas_candidatas.append(ruta)

    for ruta in rutas_candidatas:
        if os.path.isfile(ruta):
            try:
                from google.oauth2 import service_account
                credenciales = service_account.Credentials.from_service_account_file(ruta)
                cliente = firestore.Client(
                    project=PROJECT_ID,
                    database=DATABASE_ID,
                    credentials=credenciales,
                )
                _cliente_firestore = cliente
                return cliente
            except Exception as err_clave:
                raise RuntimeError(
                    f"No se pudo conectar a Firestore con ADC ({error_adc}) ni con '{ruta}' ({err_clave})."
                ) from err_clave

    raise RuntimeError(
        "No se encontraron credenciales de Google Cloud Firestore. "
        "Ejecuta 'gcloud auth application-default login' o coloca 'firebase_key.json' en la raíz del proyecto."
    ) from error_adc


obtener_db = conectar


def _coleccion_tiene_datos(db, nombre_coleccion):
    return any(True for _ in db.collection(nombre_coleccion).limit(1).stream())


def migrate_local_to_firestore(sqlite_path=None, json_path=None):
    """
    Migra una sola vez los datos locales (SQLite celebi.db y/o plantilla JSON)
    a Firestore cuando las colecciones en la nube están vacías.
    """
    db = conectar()
    conteos = {
        "eventos": 0,
        "tareas": 0,
        "horario": 0,
        "franjas_horarias": 0,
        "configuracion": 0,
    }

    for col in ("eventos", "tareas", "horario", "franjas_horarias"):
        if _coleccion_tiene_datos(db, col):
            return {
                "migrated": False,
                "reason": "cloud_not_empty",
                "counts": conteos,
            }

    ruta_sqlite = sqlite_path
    if ruta_sqlite is None:
        for candidata in [
            DB_PATH,
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "celebi.db"),
        ]:
            if candidata and os.path.isfile(candidata):
                ruta_sqlite = candidata
                break

    operaciones = []
    claves_config_migradas = set()

    if ruta_sqlite and os.path.isfile(ruta_sqlite):
        conexion = sqlite3.connect(ruta_sqlite)
        try:
            cursor = conexion.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tablas = {fila[0] for fila in cursor.fetchall()}

            if "eventos" in tablas:
                cursor.execute("SELECT fecha, titulo, hora, categoria FROM eventos ORDER BY id ASC")
                for fecha, titulo, hora, categoria in cursor.fetchall():
                    ref = db.collection("eventos").document()
                    operaciones.append(("set", ref, {
                        "fecha": str(fecha or ""),
                        "titulo": str(titulo or ""),
                        "hora": str(hora or ""),
                        "categoria": str(categoria or "Otro"),
                        "creado_en": _ahora_iso(),
                    }))
                    conteos["eventos"] += 1

            if "tareas" in tablas:
                cursor.execute(
                    "SELECT texto, prioridad, fecha_limite, tachada, archivada, fecha_archivada FROM tareas ORDER BY id ASC"
                )
                for texto, prioridad, fecha_limite, tachada, archivada, fecha_archivada in cursor.fetchall():
                    ref = db.collection("tareas").document()
                    operaciones.append(("set", ref, {
                        "texto": str(texto or ""),
                        "prioridad": str(prioridad or "Media"),
                        "fecha_limite": str(fecha_limite or ""),
                        "tachada": 1 if tachada else 0,
                        "archivada": 1 if archivada else 0,
                        "fecha_archivada": str(fecha_archivada or ""),
                        "creado_en": _ahora_iso(),
                    }))
                    conteos["tareas"] += 1

            if "franjas_horarias" in tablas:
                cursor.execute("SELECT etiqueta, orden, es_descanso FROM franjas_horarias ORDER BY orden ASC, id ASC")
                for idx, (etiqueta, orden, es_descanso) in enumerate(cursor.fetchall()):
                    etiqueta_limpia = str(etiqueta or "").strip()
                    if not etiqueta_limpia:
                        continue
                    orden_val = int(orden) if orden is not None else idx
                    ref = db.collection("franjas_horarias").document(f"franja_{idx:03d}")
                    operaciones.append(("set", ref, {
                        "etiqueta": etiqueta_limpia,
                        "orden": orden_val,
                        "es_descanso": 1 if es_descanso else 0,
                    }))
                    conteos["franjas_horarias"] += 1

            if "horario" in tablas:
                cursor.execute("SELECT dia, hora, asignatura FROM horario")
                for dia, hora, asignatura in cursor.fetchall():
                    if dia and hora and asignatura and str(asignatura).strip():
                        ref = db.collection("horario").document(_clave_doc(dia, hora))
                        operaciones.append(("set", ref, {
                            "dia": str(dia),
                            "hora": str(hora),
                            "asignatura": str(asignatura).strip(),
                        }))
                        conteos["horario"] += 1

            if "configuracion" in tablas:
                cursor.execute("SELECT clave, valor FROM configuracion")
                for clave, valor in cursor.fetchall():
                    if clave:
                        ref = db.collection("configuracion").document(_clave_doc(clave))
                        operaciones.append(("set", ref, {
                            "valor": "" if valor is None else str(valor),
                        }))
                        claves_config_migradas.add(str(clave))
                        conteos["configuracion"] += 1
        finally:
            conexion.close()

    ruta_json = json_path
    if ruta_json is None and conteos["franjas_horarias"] == 0 and conteos["horario"] == 0:
        for candidata in [
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "plantilla_horario_celebi.json"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "horario.json"),
            os.path.abspath("plantilla_horario_celebi.json"),
            os.path.abspath("horario.json"),
        ]:
            if os.path.isfile(candidata):
                ruta_json = candidata
                break

    if ruta_json and os.path.isfile(ruta_json):
        with open(ruta_json, "r", encoding="utf-8") as archivo:
            datos_json = json.load(archivo)
        if isinstance(datos_json, dict):
            if "franjas" in datos_json and conteos["franjas_horarias"] == 0:
                franjas_val, clases_val = validar_plantilla_horario(datos_json)
                for idx, item in enumerate(franjas_val):
                    ref = db.collection("franjas_horarias").document(f"franja_{idx:03d}")
                    operaciones.append(("set", ref, {
                        "etiqueta": item["etiqueta"],
                        "orden": idx,
                        "es_descanso": item["es_descanso"],
                    }))
                    conteos["franjas_horarias"] += 1
                if conteos["horario"] == 0:
                    for dia, hora, asignatura in clases_val:
                        ref = db.collection("horario").document(_clave_doc(dia, hora))
                        operaciones.append(("set", ref, {
                            "dia": dia,
                            "hora": hora,
                            "asignatura": asignatura,
                        }))
                        conteos["horario"] += 1

            if isinstance(datos_json.get("eventos"), list) and conteos["eventos"] == 0:
                for ev in datos_json["eventos"]:
                    if isinstance(ev, dict) and ev.get("fecha") and ev.get("titulo"):
                        ref = db.collection("eventos").document()
                        operaciones.append(("set", ref, {
                            "fecha": str(ev["fecha"]),
                            "titulo": str(ev["titulo"]),
                            "hora": str(ev.get("hora", "") or ""),
                            "categoria": str(ev.get("categoria", "Otro") or "Otro"),
                            "creado_en": _ahora_iso(),
                        }))
                        conteos["eventos"] += 1

            if isinstance(datos_json.get("tareas"), list) and conteos["tareas"] == 0:
                for tarea in datos_json["tareas"]:
                    if isinstance(tarea, dict) and tarea.get("texto"):
                        ref = db.collection("tareas").document()
                        operaciones.append(("set", ref, {
                            "texto": str(tarea["texto"]),
                            "prioridad": str(tarea.get("prioridad", "Media") or "Media"),
                            "fecha_limite": str(tarea.get("fecha_limite", "") or ""),
                            "tachada": 1 if tarea.get("tachada") else 0,
                            "archivada": 1 if tarea.get("archivada") else 0,
                            "fecha_archivada": str(tarea.get("fecha_archivada", "") or ""),
                            "creado_en": _ahora_iso(),
                        }))
                        conteos["tareas"] += 1

    total_migrado = sum(conteos.values())
    if total_migrado == 0:
        return {
            "migrated": False,
            "reason": "no_local_data",
            "counts": conteos,
        }

    if conteos["horario"] > 0 and "horario_inicializado" not in claves_config_migradas:
        ref_init = db.collection("configuracion").document(_clave_doc("horario_inicializado"))
        operaciones.append(("set", ref_init, {"valor": "1"}))
        conteos["configuracion"] += 1

    if "migracion_local_completada" not in claves_config_migradas:
        ref_mig = db.collection("configuracion").document(_clave_doc("migracion_local_completada"))
        operaciones.append(("set", ref_mig, {"valor": "1"}))
        conteos["configuracion"] += 1

    _ejecutar_lote(db, operaciones)
    return {
        "migrated": True,
        "counts": conteos,
    }


def inicializar_bd():
    """Inicializa Firestore, ejecuta la migración local única si aplica y siembra franjas por defecto."""
    db = conectar()

    if obtener_config("migracion_local_completada") != "1":
        migrate_local_to_firestore()

    if not _coleccion_tiene_datos(db, "franjas_horarias"):
        operaciones = []
        etiquetas_insertadas = set()
        orden = 0
        for etiqueta, es_descanso in FRANJAS_POR_DEFECTO:
            ref = db.collection("franjas_horarias").document(f"franja_{orden:03d}")
            operaciones.append(("set", ref, {
                "etiqueta": etiqueta,
                "orden": orden,
                "es_descanso": es_descanso,
            }))
            etiquetas_insertadas.add(etiqueta)
            orden += 1

        horas_existentes = sorted({
            str((doc.to_dict() or {}).get("hora", "")).strip()
            for doc in db.collection("horario").stream()
            if str((doc.to_dict() or {}).get("hora", "")).strip()
        })
        for hora_limpia in horas_existentes:
            if hora_limpia not in etiquetas_insertadas:
                ref = db.collection("franjas_horarias").document(f"franja_{orden:03d}")
                operaciones.append(("set", ref, {
                    "etiqueta": hora_limpia,
                    "orden": orden,
                    "es_descanso": 0,
                }))
                etiquetas_insertadas.add(hora_limpia)
                orden += 1

        _ejecutar_lote(db, operaciones)

    if obtener_config("horario_inicializado") is None and _coleccion_tiene_datos(db, "horario"):
        guardar_config("horario_inicializado", "1")


# --- FUNCIONES DE CONFIGURACIÓN ---

def obtener_config(clave, defecto=None):
    db = conectar()
    doc = db.collection("configuracion").document(_clave_doc(clave)).get()
    if doc.exists:
        return (doc.to_dict() or {}).get("valor", defecto)
    return defecto


def guardar_config(clave, valor):
    db = conectar()
    db.collection("configuracion").document(_clave_doc(clave)).set({"valor": str(valor)})


# --- FUNCIONES DEL CALENDARIO ---

def guardar_evento(fecha, titulo, hora, categoria):
    db = conectar()
    ref = db.collection("eventos").document()
    ref.set({
        "fecha": str(fecha),
        "titulo": str(titulo),
        "hora": str(hora or ""),
        "categoria": str(categoria),
        "creado_en": _ahora_iso(),
    })
    return ref.id


def obtener_eventos_por_fecha(fecha):
    db = conectar()
    consulta = _aplicar_filtro(db.collection("eventos"), "fecha", "==", str(fecha))
    registros = []
    for doc in consulta.stream():
        datos = doc.to_dict() or {}
        hora = str(datos.get("hora", "") or "")
        registros.append((
            0 if hora.strip() else 1,
            hora,
            str(datos.get("creado_en", "")),
            doc.id,
            str(datos.get("titulo", "")),
            hora,
            str(datos.get("categoria", "")),
        ))
    registros.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    return [(r[3], r[4], r[5], r[6]) for r in registros]


def obtener_todos_los_eventos():
    db = conectar()
    registros = []
    for doc in db.collection("eventos").stream():
        datos = doc.to_dict() or {}
        registros.append((
            str(datos.get("fecha", "")),
            str(datos.get("creado_en", "")),
            doc.id,
            str(datos.get("categoria", "")),
        ))
    registros.sort(key=lambda r: (r[0], r[1], r[2]))
    return [(r[0], r[3]) for r in registros]


def obtener_eventos_detallados(fecha=None, mes=None):
    """Devuelve eventos completos como diccionarios (usado por la API móvil)."""
    db = conectar()
    if fecha:
        docs = _aplicar_filtro(db.collection("eventos"), "fecha", "==", str(fecha)).stream()
    else:
        docs = db.collection("eventos").stream()

    registros = []
    for doc in docs:
        datos = doc.to_dict() or {}
        fecha_doc = str(datos.get("fecha", ""))
        if mes and not fecha_doc.startswith(str(mes)):
            continue
        hora = str(datos.get("hora", "") or "")
        registros.append((
            fecha_doc,
            0 if hora.strip() else 1,
            hora,
            str(datos.get("creado_en", "")),
            doc.id,
            {
                "id": doc.id,
                "fecha": fecha_doc,
                "titulo": str(datos.get("titulo", "")),
                "hora": hora,
                "categoria": str(datos.get("categoria", "")),
            },
        ))
    registros.sort(key=lambda r: (r[0], r[1], r[2], r[3], r[4]))
    return [r[5] for r in registros]


def eliminar_evento(id_evento):
    db = conectar()
    db.collection("eventos").document(str(id_evento)).delete()


def actualizar_evento(id_evento, titulo, hora, categoria, fecha=None):
    db = conectar()
    ref = db.collection("eventos").document(str(id_evento))
    if not ref.get().exists:
        return False
    campos = {
        "titulo": str(titulo),
        "hora": str(hora or ""),
        "categoria": str(categoria),
    }
    if fecha is not None:
        campos["fecha"] = str(fecha)
    ref.update(campos)
    return True


# --- FUNCIONES DE LA TO-DO LIST ---

def guardar_tarea(texto, prioridad, fecha_limite=""):
    db = conectar()
    ref = db.collection("tareas").document()
    ref.set({
        "texto": str(texto),
        "prioridad": str(prioridad),
        "fecha_limite": str(fecha_limite or ""),
        "tachada": 0,
        "archivada": 0,
        "fecha_archivada": "",
        "creado_en": _ahora_iso(),
    })
    return ref.id


def _obtener_tareas_por_estado(archivada_valor):
    db = conectar()
    consulta = _aplicar_filtro(db.collection("tareas"), "archivada", "==", archivada_valor)
    registros = []
    for doc in consulta.stream():
        datos = doc.to_dict() or {}
        registros.append((
            str(datos.get("creado_en", "")),
            doc.id,
            str(datos.get("texto", "")),
            str(datos.get("prioridad", "")),
            str(datos.get("fecha_limite", "") or ""),
            1 if datos.get("tachada", 0) else 0,
        ))
    registros.sort(key=lambda r: (r[0], r[1]))
    return [(r[1], r[2], r[3], r[4], r[5]) for r in registros]


def obtener_tareas_activas():
    return _obtener_tareas_por_estado(0)


def obtener_tareas_archivadas():
    return _obtener_tareas_por_estado(1)


def alternar_tachado(id_tarea, estado_tachado):
    db = conectar()
    ref = db.collection("tareas").document(str(id_tarea))
    if not ref.get().exists:
        return False
    ref.update({"tachada": 1 if estado_tachado else 0})
    return True


def archivar_tarea(id_tarea):
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")
    db = conectar()
    ref = db.collection("tareas").document(str(id_tarea))
    if not ref.get().exists:
        return False
    ref.update({"archivada": 1, "fecha_archivada": fecha_hoy})
    return True


def actualizar_tarea(id_tarea, tachada=None, archivada=None):
    db = conectar()
    ref = db.collection("tareas").document(str(id_tarea))
    if not ref.get().exists:
        return False
    campos = {}
    if tachada is not None:
        campos["tachada"] = 1 if tachada else 0
    if archivada is not None:
        campos["archivada"] = 1 if archivada else 0
        campos["fecha_archivada"] = datetime.now().strftime("%Y-%m-%d") if archivada else ""
    if campos:
        ref.update(campos)
    return True


def eliminar_tarea(id_tarea):
    db = conectar()
    db.collection("tareas").document(str(id_tarea)).delete()


def purgar_tareas_viejas():
    hace_una_semana = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    db = conectar()
    consulta = _aplicar_filtro(db.collection("tareas"), "archivada", "==", 1)
    operaciones = []
    for doc in consulta.stream():
        datos = doc.to_dict() or {}
        fecha_arch = str(datos.get("fecha_archivada", "") or "")
        if fecha_arch and fecha_arch <= hace_una_semana:
            operaciones.append(("delete", doc.reference))
    _ejecutar_lote(db, operaciones)


# --- FUNCIONES DEL HORARIO Y FRANJAS HORARIAS ---

def obtener_franjas_horarias():
    db = conectar()
    registros = []
    for doc in db.collection("franjas_horarias").stream():
        datos = doc.to_dict() or {}
        orden = int(datos.get("orden", 0))
        registros.append((
            orden,
            doc.id,
            str(datos.get("etiqueta", "")),
            1 if datos.get("es_descanso", 0) else 0,
        ))
    registros.sort(key=lambda r: (r[0], r[1]))
    return [(r[1], r[2], r[0], r[3]) for r in registros]


def contar_clases_en_franjas(etiquetas):
    if not etiquetas:
        return 0
    etiquetas_set = {str(e) for e in etiquetas if e}
    if not etiquetas_set:
        return 0
    db = conectar()
    total = 0
    for doc in db.collection("horario").stream():
        datos = doc.to_dict() or {}
        if str(datos.get("hora", "")) in etiquetas_set:
            total += 1
    return total


def guardar_franjas_horarias(franjas):
    """
    Reemplaza las franjas horarias manteniendo orden, descansos y asignaturas asignadas.
    Cada elemento de `franjas` es un dict:
      {"etiqueta": str, "es_descanso": bool/int, "etiqueta_anterior": Optional[str]}
    """
    if not franjas:
        raise ValueError("Debe existir al menos una franja horaria.")

    franjas_limpias = []
    etiquetas_vistas = set()
    mapa_renombres = {}

    for item in franjas:
        etiqueta = str(item.get("etiqueta", "")).strip()
        if not etiqueta:
            raise ValueError("Ninguna franja horaria puede estar vacía.")
        if etiqueta in etiquetas_vistas:
            raise ValueError(f"La franja horaria '{etiqueta}' está duplicada.")
        etiquetas_vistas.add(etiqueta)

        es_descanso = 1 if item.get("es_descanso") else 0
        etiqueta_anterior = item.get("etiqueta_anterior")
        if isinstance(etiqueta_anterior, str):
            etiqueta_anterior = etiqueta_anterior.strip()
        if etiqueta_anterior:
            mapa_renombres[etiqueta_anterior] = etiqueta

        franjas_limpias.append({
            "etiqueta": etiqueta,
            "es_descanso": es_descanso,
        })

    db = conectar()
    operaciones = []

    docs_horario = list(db.collection("horario").stream())
    nuevas_clases = {}
    for doc in docs_horario:
        datos = doc.to_dict() or {}
        dia = str(datos.get("dia", ""))
        hora_antigua = str(datos.get("hora", ""))
        asignatura = str(datos.get("asignatura", ""))
        if hora_antigua in mapa_renombres and dia and asignatura:
            nueva_hora = mapa_renombres[hora_antigua]
            doc_id = _clave_doc(dia, nueva_hora)
            nuevas_clases[doc_id] = {
                "dia": dia,
                "hora": nueva_hora,
                "asignatura": asignatura,
            }

    for doc in docs_horario:
        if doc.id not in nuevas_clases:
            operaciones.append(("delete", doc.reference))
    for doc_id, datos_clase in nuevas_clases.items():
        operaciones.append(("set", db.collection("horario").document(doc_id), datos_clase))

    docs_franjas = list(db.collection("franjas_horarias").stream())
    nuevas_franjas = {}
    for orden, item in enumerate(franjas_limpias):
        doc_id = f"franja_{orden:03d}"
        nuevas_franjas[doc_id] = {
            "etiqueta": item["etiqueta"],
            "orden": orden,
            "es_descanso": item["es_descanso"],
        }

    for doc in docs_franjas:
        if doc.id not in nuevas_franjas:
            operaciones.append(("delete", doc.reference))
    for doc_id, datos_franja in nuevas_franjas.items():
        operaciones.append(("set", db.collection("franjas_horarias").document(doc_id), datos_franja))

    _ejecutar_lote(db, operaciones)


def obtener_horario():
    db = conectar()
    filas = []
    for doc in db.collection("horario").stream():
        datos = doc.to_dict() or {}
        dia = str(datos.get("dia", ""))
        hora = str(datos.get("hora", ""))
        asignatura = str(datos.get("asignatura", ""))
        if dia and hora and asignatura:
            filas.append((dia, hora, asignatura))
    return filas


def guardar_clase_horario(dia, hora, asignatura):
    db = conectar()
    db.collection("horario").document(_clave_doc(dia, hora)).set({
        "dia": str(dia),
        "hora": str(hora),
        "asignatura": str(asignatura),
    })


def borrar_clase_horario(dia, hora):
    db = conectar()
    db.collection("horario").document(_clave_doc(dia, hora)).delete()


def exportar_plantilla_horario():
    """Exporta únicamente la estructura de franjas y clases semanales (sin exámenes ni tareas)."""
    franjas = obtener_franjas_horarias()
    clases = obtener_horario()

    franjas_no_descanso = {etiqueta for _, etiqueta, _, es_descanso in franjas if not es_descanso}
    clases_por_dia = {dia: {} for dia in DIAS_SEMANA_HORARIO}

    for dia, hora, asignatura in clases:
        if dia in clases_por_dia and hora in franjas_no_descanso and asignatura and str(asignatura).strip():
            clases_por_dia[dia][hora] = str(asignatura).strip()

    clases_limpias = {dia: franjas_dia for dia, franjas_dia in clases_por_dia.items() if franjas_dia}

    return {
        "app": "Celebi",
        "tipo": "plantilla_horario",
        "version": 1,
        "dias": list(DIAS_SEMANA_HORARIO),
        "franjas": [
            {"etiqueta": etiqueta, "es_descanso": bool(es_descanso)}
            for _, etiqueta, _, es_descanso in franjas
        ],
        "clases": clases_limpias,
    }


def validar_plantilla_horario(datos):
    """Valida una plantilla de horario JSON y devuelve (franjas_validadas, clases_validadas)."""
    if not isinstance(datos, dict):
        raise ValueError("El archivo de plantilla debe contener un objeto JSON válido.")

    franjas_brutas = datos.get("franjas")
    if not isinstance(franjas_brutas, list) or len(franjas_brutas) == 0:
        raise ValueError("La plantilla debe incluir una lista no vacía en 'franjas'.")

    franjas_validadas = []
    etiquetas_vistas = set()
    etiquetas_clase = set()

    for elemento in franjas_brutas:
        if isinstance(elemento, dict):
            etiqueta = str(elemento.get("etiqueta", "")).strip()
            es_descanso = bool(elemento.get("es_descanso", False))
        elif isinstance(elemento, str):
            etiqueta = elemento.strip()
            es_descanso = False
        else:
            raise ValueError("Cada elemento de 'franjas' debe ser un objeto o un texto.")

        if not etiqueta:
            raise ValueError("La plantilla contiene una franja horaria vacía.")
        if etiqueta in etiquetas_vistas:
            raise ValueError(f"La plantilla contiene la franja horaria duplicada '{etiqueta}'.")

        etiquetas_vistas.add(etiqueta)
        if not es_descanso:
            etiquetas_clase.add(etiqueta)

        franjas_validadas.append({
            "etiqueta": etiqueta,
            "es_descanso": 1 if es_descanso else 0,
        })

    clases_brutas = datos.get("clases", {})
    if clases_brutas is None:
        clases_brutas = {}
    if not isinstance(clases_brutas, dict):
        raise ValueError("El campo 'clases' de la plantilla debe ser un objeto JSON.")

    clases_validadas = []
    for dia, mapa_horas in clases_brutas.items():
        if not isinstance(mapa_horas, dict):
            raise ValueError(f"Las clases del día '{dia}' deben ser un objeto JSON.")
        if dia not in DIAS_SEMANA_HORARIO:
            continue
        for hora, asignatura in mapa_horas.items():
            hora_limpia = str(hora).strip()
            asig_limpia = str(asignatura).strip() if asignatura is not None else ""
            if hora_limpia in etiquetas_clase and asig_limpia:
                clases_validadas.append((dia, hora_limpia, asig_limpia))

    return franjas_validadas, clases_validadas


def importar_plantilla_horario(datos):
    """Importa franjas y clases semanales desde una plantilla sin tocar eventos ni tareas."""
    franjas_validadas, clases_validadas = validar_plantilla_horario(datos)

    db = conectar()
    operaciones = []

    docs_franjas = list(db.collection("franjas_horarias").stream())
    nuevas_franjas = {}
    for orden, item in enumerate(franjas_validadas):
        doc_id = f"franja_{orden:03d}"
        nuevas_franjas[doc_id] = {
            "etiqueta": item["etiqueta"],
            "orden": orden,
            "es_descanso": item["es_descanso"],
        }

    for doc in docs_franjas:
        if doc.id not in nuevas_franjas:
            operaciones.append(("delete", doc.reference))
    for doc_id, datos_franja in nuevas_franjas.items():
        operaciones.append(("set", db.collection("franjas_horarias").document(doc_id), datos_franja))

    docs_horario = list(db.collection("horario").stream())
    nuevas_clases = {}
    for dia, hora, asignatura in clases_validadas:
        doc_id = _clave_doc(dia, hora)
        nuevas_clases[doc_id] = {
            "dia": dia,
            "hora": hora,
            "asignatura": asignatura,
        }

    for doc in docs_horario:
        if doc.id not in nuevas_clases:
            operaciones.append(("delete", doc.reference))
    for doc_id, datos_clase in nuevas_clases.items():
        operaciones.append(("set", db.collection("horario").document(doc_id), datos_clase))

    operaciones.append((
        "set",
        db.collection("configuracion").document(_clave_doc("horario_inicializado")),
        {"valor": "1"},
    ))

    _ejecutar_lote(db, operaciones)
    return len(franjas_validadas), len(clases_validadas)


# --- CONSULTAS PARA EL DASHBOARD / RESUMEN 7 DÍAS ---

def obtener_eventos_proximos_7_dias():
    """Devuelve los eventos comprendidos entre hoy y los próximos 7 días."""
    hoy = datetime.now().date()
    limite = hoy + timedelta(days=7)

    hoy_str = hoy.strftime("%Y-%m-%d")
    limite_str = limite.strftime("%Y-%m-%d")

    db = conectar()
    consulta = _aplicar_filtro(db.collection("eventos"), "fecha", ">=", hoy_str)
    consulta = _aplicar_filtro(consulta, "fecha", "<=", limite_str)

    registros = []
    for doc in consulta.stream():
        datos = doc.to_dict() or {}
        fecha = str(datos.get("fecha", ""))
        hora = str(datos.get("hora", "") or "")
        registros.append((
            fecha,
            hora,
            str(datos.get("creado_en", "")),
            doc.id,
            str(datos.get("titulo", "")),
            str(datos.get("categoria", "")),
        ))
    registros.sort(key=lambda r: (r[0], r[1], r[2], r[3]))
    return [(r[3], r[0], r[4], r[1], r[5]) for r in registros]


def obtener_tareas_proximas_7_dias():
    """Devuelve tareas activas y no tachadas con fecha límite en los próximos 7 días."""
    hoy = datetime.now().date()
    limite = hoy + timedelta(days=7)

    hoy_str = hoy.strftime("%Y-%m-%d")
    limite_str = limite.strftime("%Y-%m-%d")

    db = conectar()
    consulta = _aplicar_filtro(db.collection("tareas"), "archivada", "==", 0)

    registros = []
    for doc in consulta.stream():
        datos = doc.to_dict() or {}
        if datos.get("tachada", 0):
            continue
        fecha_limite = str(datos.get("fecha_limite", "") or "")
        if not fecha_limite or fecha_limite < hoy_str or fecha_limite > limite_str:
            continue
        registros.append((
            fecha_limite,
            str(datos.get("creado_en", "")),
            doc.id,
            str(datos.get("texto", "")),
            str(datos.get("prioridad", "")),
        ))
    registros.sort(key=lambda r: (r[0], r[1], r[2]))
    return [(r[2], r[3], r[4], r[0]) for r in registros]