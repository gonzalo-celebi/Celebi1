import sqlite3
from datetime import datetime, timedelta

def conectar():
    return sqlite3.connect("celebi.db")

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
    cursor.execute("SELECT id, titulo, hora, categoria FROM eventos WHERE fecha = ?", (fecha,))
    eventos = cursor.fetchall()
    conexion.close()
    return eventos

def obtener_todos_los_eventos():
    conexion = conectar()
    cursor = conexion.cursor()
    cursor.execute("SELECT fecha, categoria FROM eventos")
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


# --- FUNCIONES DEL HORARIO ---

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