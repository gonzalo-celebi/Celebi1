import sqlite3
from datetime import datetime, timedelta

DB_PATH = "celebi.db"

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


def conectar():
    return sqlite3.connect(DB_PATH)


def inicializar_bd():
    conexion = conectar()
    cursor = conexion.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS eventos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            titulo TEXT NOT NULL,
            hora TEXT,
            categoria TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tareas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texto TEXT NOT NULL,
            prioridad TEXT NOT NULL,
            fecha_limite TEXT,
            tachada INTEGER DEFAULT 0,
            archivada INTEGER DEFAULT 0,
            fecha_archivada TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS horario (
            dia TEXT,
            hora TEXT,
            asignatura TEXT,
            PRIMARY KEY (dia, hora)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS franjas_horarias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            etiqueta TEXT NOT NULL UNIQUE,
            orden INTEGER NOT NULL,
            es_descanso INTEGER NOT NULL DEFAULT 0
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS configuracion (
            clave TEXT PRIMARY KEY,
            valor TEXT
        )
    """)

    # Migración compatible hacia atrás: sembrar franjas por defecto si la tabla está vacía
    cursor.execute("SELECT COUNT(*) FROM franjas_horarias")
    total_franjas = cursor.fetchone()[0]
    if total_franjas == 0:
        etiquetas_insertadas = set()
        orden = 0
        for etiqueta, es_descanso in FRANJAS_POR_DEFECTO:
            cursor.execute(
                "INSERT INTO franjas_horarias (etiqueta, orden, es_descanso) VALUES (?, ?, ?)",
                (etiqueta, orden, es_descanso),
            )
            etiquetas_insertadas.add(etiqueta)
            orden += 1

        # Conservar franjas personalizadas que ya existieran en la tabla horario
        cursor.execute(
            "SELECT DISTINCT hora FROM horario WHERE hora IS NOT NULL AND TRIM(hora) != '' ORDER BY hora ASC"
        )
        for (hora_existente,) in cursor.fetchall():
            hora_limpia = hora_existente.strip()
            if hora_limpia and hora_limpia not in etiquetas_insertadas:
                cursor.execute(
                    "INSERT INTO franjas_horarias (etiqueta, orden, es_descanso) VALUES (?, ?, 0)",
                    (hora_limpia, orden),
                )
                etiquetas_insertadas.add(hora_limpia)
                orden += 1

    # Si ya existía un horario guardado en una BD heredada, marcarlo como inicializado
    cursor.execute("SELECT valor FROM configuracion WHERE clave = 'horario_inicializado'")
    if cursor.fetchone() is None:
        cursor.execute("SELECT COUNT(*) FROM horario")
        if cursor.fetchone()[0] > 0:
            cursor.execute(
                "INSERT INTO configuracion (clave, valor) VALUES ('horario_inicializado', '1')"
            )

    conexion.commit()
    conexion.close()


# --- FUNCIONES DE CONFIGURACIÓN ---

def obtener_config(clave, defecto=None):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT valor FROM configuracion WHERE clave = ?", (clave,))
    fila = cursor.fetchone()
    conexion.close()
    return fila[0] if fila is not None else defecto


def guardar_config(clave, valor):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute(
        "REPLACE INTO configuracion (clave, valor) VALUES (?, ?)",
        (clave, str(valor)),
    )
    conexion.commit()
    conexion.close()


# --- FUNCIONES DEL CALENDARIO ---

def guardar_evento(fecha, titulo, hora, categoria):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO eventos (fecha, titulo, hora, categoria) VALUES (?, ?, ?, ?)",
        (fecha, titulo, hora, categoria)
    )
    conexion.commit()
    conexion.close()


def obtener_eventos_por_fecha(fecha):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute(
        """
        SELECT id, titulo, hora, categoria
        FROM eventos
        WHERE fecha = ?
        ORDER BY CASE WHEN hora IS NULL OR TRIM(hora) = '' THEN 1 ELSE 0 END, hora ASC, id ASC
        """,
        (fecha,)
    )
    eventos = cursor.fetchall()
    conexion.close()
    return eventos


def obtener_todos_los_eventos():
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT fecha, categoria FROM eventos ORDER BY fecha ASC, id ASC")
    eventos = cursor.fetchall()
    conexion.close()
    return eventos


def eliminar_evento(id_evento):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM eventos WHERE id = ?", (id_evento,))
    conexion.commit()
    conexion.close()


def actualizar_evento(id_evento, titulo, hora, categoria):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute(
        "UPDATE eventos SET titulo = ?, hora = ?, categoria = ? WHERE id = ?",
        (titulo, hora, categoria, id_evento)
    )
    conexion.commit()
    conexion.close()


# --- FUNCIONES DE LA TO-DO LIST ---

def guardar_tarea(texto, prioridad, fecha_limite=""):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO tareas (texto, prioridad, fecha_limite) VALUES (?, ?, ?)",
        (texto, prioridad, fecha_limite)
    )
    conexion.commit()
    conexion.close()


def obtener_tareas_activas():
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT id, texto, prioridad, fecha_limite, tachada FROM tareas WHERE archivada = 0")
    tareas = cursor.fetchall()
    conexion.close()
    return tareas


def obtener_tareas_archivadas():
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT id, texto, prioridad, fecha_limite, tachada FROM tareas WHERE archivada = 1")
    tareas = cursor.fetchall()
    conexion.close()
    return tareas


def alternar_tachado(id_tarea, estado_tachado):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("UPDATE tareas SET tachada = ? WHERE id = ?", (estado_tachado, id_tarea))
    conexion.commit()
    conexion.close()


def archivar_tarea(id_tarea):
    fecha_hoy = datetime.now().strftime("%Y-%m-%d")
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("UPDATE tareas SET archivada = 1, fecha_archivada = ? WHERE id = ?", (fecha_hoy, id_tarea))
    conexion.commit()
    conexion.close()


def purgar_tareas_viejas():
    hace_una_semana = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM tareas WHERE archivada = 1 AND fecha_archivada <= ?", (hace_una_semana,))
    conexion.commit()
    conexion.close()


# --- FUNCIONES DEL HORARIO Y FRANJAS HORARIAS ---

def obtener_franjas_horarias():
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT id, etiqueta, orden, es_descanso FROM franjas_horarias ORDER BY orden ASC, id ASC")
    franjas = cursor.fetchall()
    conexion.close()
    return franjas


def contar_clases_en_franjas(etiquetas):
    if not etiquetas:
        return 0
    etiquetas_lista = [e for e in etiquetas if e]
    if not etiquetas_lista:
        return 0
    placeholders = ",".join("?" for _ in etiquetas_lista)
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM horario WHERE hora IN ({placeholders})", tuple(etiquetas_lista))
    total = cursor.fetchone()[0]
    conexion.close()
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

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("SELECT dia, hora, asignatura FROM horario")
        clases_actuales = cursor.fetchall()

        cursor.execute("DELETE FROM horario")
        for dia, hora_antigua, asignatura in clases_actuales:
            if hora_antigua in mapa_renombres:
                cursor.execute(
                    "REPLACE INTO horario (dia, hora, asignatura) VALUES (?, ?, ?)",
                    (dia, mapa_renombres[hora_antigua], asignatura),
                )

        cursor.execute("DELETE FROM franjas_horarias")
        for orden, item in enumerate(franjas_limpias):
            cursor.execute(
                "INSERT INTO franjas_horarias (etiqueta, orden, es_descanso) VALUES (?, ?, ?)",
                (item["etiqueta"], orden, item["es_descanso"]),
            )

        conexion.commit()
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


def obtener_horario():
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT dia, hora, asignatura FROM horario")
    filas = cursor.fetchall()
    conexion.close()
    return filas


def guardar_clase_horario(dia, hora, asignatura):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("REPLACE INTO horario (dia, hora, asignatura) VALUES (?, ?, ?)", (dia, hora, asignatura))
    conexion.commit()
    conexion.close()


def borrar_clase_horario(dia, hora):
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM horario WHERE dia = ? AND hora = ?", (dia, hora))
    conexion.commit()
    conexion.close()


def exportar_plantilla_horario():
    """Exporta únicamente la estructura de franjas y clases semanales (sin exámenes ni tareas)."""
    franjas = obtener_franjas_horarias()
    clases = obtener_horario()

    franjas_no_descanso = {etiqueta for _, etiqueta, _, es_descanso in franjas if not es_descanso}
    clases_por_dia = {}
    for dia in DIAS_SEMANA_HORARIO:
        clases_por_dia[dia] = {}

    for dia, hora, asignatura in clases:
        if dia in clases_por_dia and hora in franjas_no_descanso and asignatura and str(asignatura).strip():
            clases_por_dia[dia][hora] = str(asignatura).strip()

    # Eliminar días sin clases para dejar el JSON limpio (opcional o mantener solo los que tienen clases)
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

    conexion = conectar()
    try:
        cursor = conexion.cursor()
        cursor.execute("DELETE FROM franjas_horarias")
        for orden, item in enumerate(franjas_validadas):
            cursor.execute(
                "INSERT INTO franjas_horarias (etiqueta, orden, es_descanso) VALUES (?, ?, ?)",
                (item["etiqueta"], orden, item["es_descanso"]),
            )

        cursor.execute("DELETE FROM horario")
        for dia, hora, asignatura in clases_validadas:
            cursor.execute(
                "REPLACE INTO horario (dia, hora, asignatura) VALUES (?, ?, ?)",
                (dia, hora, asignatura),
            )

        cursor.execute(
            "REPLACE INTO configuracion (clave, valor) VALUES ('horario_inicializado', '1')"
        )
        conexion.commit()
        return len(franjas_validadas), len(clases_validadas)
    except Exception:
        conexion.rollback()
        raise
    finally:
        conexion.close()


# --- CONSULTAS PARA EL DASHBOARD / RESUMEN 7 DÍAS ---

def obtener_eventos_proximos_7_dias():
    """Devuelve los eventos comprendidos entre hoy y los próximos 7 días."""
    hoy = datetime.now().date()
    limite = hoy + timedelta(days=7)

    hoy_str = hoy.strftime("%Y-%m-%d")
    limite_str = limite.strftime("%Y-%m-%d")

    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("""
        SELECT id, fecha, titulo, hora, categoria
        FROM eventos
        WHERE fecha >= ? AND fecha <= ?
        ORDER BY fecha ASC, hora ASC
    """, (hoy_str, limite_str))
    filas = cursor.fetchall()
    conexion.close()
    return filas


def obtener_tareas_proximas_7_dias():
    """Devuelve tareas activas y no tachadas con fecha límite en los próximos 7 días."""
    hoy = datetime.now().date()
    limite = hoy + timedelta(days=7)

    hoy_str = hoy.strftime("%Y-%m-%d")
    limite_str = limite.strftime("%Y-%m-%d")

    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("""
        SELECT id, texto, prioridad, fecha_limite
        FROM tareas
        WHERE archivada = 0
          AND tachada = 0
          AND fecha_limite IS NOT NULL
          AND fecha_limite != ''
          AND fecha_limite >= ?
          AND fecha_limite <= ?
        ORDER BY fecha_limite ASC
    """, (hoy_str, limite_str))
    filas = cursor.fetchall()
    conexion.close()
    return filas