import os
import random
import sys
from datetime import datetime
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QScrollArea, QFrame)
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtCore import Qt

import base_datos

DIAS_SEMANA = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio",
         "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def resource_path(relative_path):
    """Devuelve la ruta absoluta de un recurso compatible con PyInstaller --onefile."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def _iterar_rutas_recurso(nombres_relativos, resolver=resource_path):
    rutas_vistas = set()
    candidatas = [resolver(nombre) for nombre in nombres_relativos]
    if getattr(sys, "frozen", False):
        dir_exe = os.path.dirname(os.path.abspath(sys.executable))
        candidatas.extend(os.path.join(dir_exe, nombre) for nombre in nombres_relativos)

    for ruta in candidatas:
        clave = os.path.normcase(os.path.abspath(ruta))
        if clave in rutas_vistas:
            continue
        rutas_vistas.add(clave)
        if os.path.isfile(ruta):
            yield ruta


def _cargar_pixmap_celebi(resolver=resource_path):
    """Carga y escala la imagen/icono de Celebi para el panel del dashboard."""
    for ruta in _iterar_rutas_recurso(
        ("Celebi.png", os.path.join("mobile_web", "celebi.png"), "Celebi.ico"),
        resolver=resolver,
    ):
        if ruta.lower().endswith(".ico"):
            pixmap = QIcon(ruta).pixmap(128, 128)
            if pixmap.isNull():
                pixmap = QPixmap(ruta)
        else:
            pixmap = QPixmap(ruta)
        if not pixmap.isNull():
            return pixmap.scaled(
                95, 95,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
    return None


def formatear_fecha_con_dia(fecha_str):
    """Convierte YYYY-MM-DD en 'DíaSemana DD/MM/YYYY' (ej: 'Miércoles 16/09/2026')."""
    try:
        dt = datetime.strptime(fecha_str, "%Y-%m-%d")
        dia_sem = DIAS_SEMANA[dt.weekday()]
        return f"{dia_sem} {dt.strftime('%d/%m/%Y')}"
    except Exception:
        return fecha_str


class TarjetaItem(QFrame):
    def __init__(self, titulo, subtexto, color_borde, tag_texto=""):
        super().__init__()
        self.setStyleSheet(f"""
            QFrame {{
                background-color: #242824;
                border-left: 5px solid {color_borde};
                border-radius: 6px;
                margin-bottom: 4px;
            }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        lbl_titulo = QLabel(titulo)
        lbl_titulo.setWordWrap(True)
        lbl_titulo.setStyleSheet(
            "color: #FFFFFF; font-size: 14px; font-weight: bold; border: none; background: transparent;")

        lbl_subtexto = QLabel(subtexto)
        lbl_subtexto.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl_subtexto.setStyleSheet("color: #A0A0A0; font-size: 12px; border: none; background: transparent;")

        layout.addWidget(lbl_titulo, stretch=1)
        layout.addWidget(lbl_subtexto)

        if tag_texto:
            lbl_tag = QLabel(f" {tag_texto} ")
            lbl_tag.setStyleSheet(f"""
                background-color: {color_borde};
                color: #1A1D1A;
                font-size: 11px;
                font-weight: bold;
                border-radius: 4px;
                padding: 2px 4px;
            """)
            layout.addWidget(lbl_tag)


class SeccionResumen(QWidget):
    def __init__(self, titulo_seccion, color_tema, mensaje_vacio):
        super().__init__()
        self.color_tema = color_tema
        self.mensaje_vacio = mensaje_vacio

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(0, 0, 0, 10)
        layout_principal.setSpacing(6)

        self.lbl_cabecera = QLabel(titulo_seccion)
        self.lbl_cabecera.setStyleSheet(f"""
            color: {color_tema};
            font-size: 15px;
            font-weight: bold;
            text-transform: uppercase;
            letter-spacing: 1px;
            border-bottom: 1px solid #2D332D;
            padding-bottom: 4px;
        """)
        layout_principal.addWidget(self.lbl_cabecera)

        self.contenedor_items = QVBoxLayout()
        self.contenedor_items.setSpacing(4)
        layout_principal.addLayout(self.contenedor_items)

    def limpiar(self):
        while self.contenedor_items.count():
            item = self.contenedor_items.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def agregar_item(self, titulo, subtexto, tag=""):
        tarjeta = TarjetaItem(titulo, subtexto, self.color_tema, tag)
        self.contenedor_items.addWidget(tarjeta)

    def mostrar_vacio(self):
        lbl = QLabel(self.mensaje_vacio)
        lbl.setStyleSheet("color: #666666; font-style: italic; font-size: 13px; padding: 6px;")
        self.contenedor_items.addWidget(lbl)


class VistaDashboard(QWidget):
    def __init__(self, resource_path_fn=None):
        super().__init__()
        layout_raiz = QVBoxLayout(self)
        layout_raiz.setContentsMargins(25, 15, 25, 20)
        layout_raiz.setSpacing(12)

        # Fecha superior con día de la semana incluido
        self.lbl_fecha_actual = QLabel()
        self.lbl_fecha_actual.setStyleSheet("color: #8BD468; font-size: 16px; font-weight: bold;")
        self.actualizar_fecha_cabecera()
        layout_raiz.addWidget(self.lbl_fecha_actual)

        layout_asistente = QHBoxLayout()
        layout_asistente.setSpacing(20)

        self.lbl_avatar = QLabel()
        self.lbl_avatar.setFixedSize(100, 100)
        self.lbl_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)

        pixmap = _cargar_pixmap_celebi(resource_path_fn or resource_path)
        if pixmap is not None:
            self.lbl_avatar.setPixmap(pixmap)
        else:
            self.lbl_avatar.setText("🌱\nCelebi")
            self.lbl_avatar.setStyleSheet(
                "color: #8BD468; font-size: 18px; font-weight: bold; border: 2px dashed #8BD468; border-radius: 50px;")

        layout_asistente.addWidget(self.lbl_avatar)

        self.bocadillo = QFrame()
        self.bocadillo.setStyleSheet("""
            QFrame {
                background-color: #242824;
                border: 2px solid #8BD468;
                border-radius: 12px;
            }
        """)
        layout_bocadillo = QVBoxLayout(self.bocadillo)
        layout_bocadillo.setContentsMargins(18, 14, 18, 14)

        self.lbl_mensaje = QLabel("Analizando tus próximos 7 días...")
        self.lbl_mensaje.setWordWrap(True)
        self.lbl_mensaje.setStyleSheet("color: #FFFFFF; font-size: 15px; border: none; background: transparent;")

        layout_bocadillo.addWidget(self.lbl_mensaje)
        layout_asistente.addWidget(self.bocadillo, stretch=1)
        layout_raiz.addLayout(layout_asistente)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")

        contenido_scroll = QWidget()
        contenido_scroll.setStyleSheet("background-color: transparent;")
        self.layout_bloques = QVBoxLayout(contenido_scroll)
        self.layout_bloques.setContentsMargins(0, 10, 10, 10)
        self.layout_bloques.setSpacing(16)

        self.sec_examenes = SeccionResumen("📕 Exámenes (Próximos 7 Días)", "#FF6B6B",
                                           "Sin exámenes en el radar para esta semana. ¡Tranquilidad!")
        self.sec_entregas = SeccionResumen("📘 Entregas (Próximos 7 Días)", "#4D96FF",
                                           "No hay entregas pendientes para los próximos días.")
        self.sec_practicas = SeccionResumen("📙 Prácticas (Próximos 7 Días)", "#FFD93D",
                                            "No hay prácticas programadas esta semana.")
        self.sec_tareas = SeccionResumen("📋 Tareas con Fecha Límite Próxima (To-Do List)", "#A3E487",
                                         "No tienes tareas pendientes que venzan pronto.")

        self.layout_bloques.addWidget(self.sec_examenes)
        self.layout_bloques.addWidget(self.sec_entregas)
        self.layout_bloques.addWidget(self.sec_practicas)
        self.layout_bloques.addWidget(self.sec_tareas)
        self.layout_bloques.addStretch()

        scroll.setWidget(contenido_scroll)
        layout_raiz.addWidget(scroll, stretch=1)

        self.actualizar_resumen()

    def actualizar_fecha_cabecera(self):
        hoy = datetime.now()
        dia_semana_hoy = DIAS_SEMANA[hoy.weekday()].lower()
        texto_fecha_hoy = f"📅 Hoy es {dia_semana_hoy}, {hoy.day} de {MESES[hoy.month]} de {hoy.year}"
        self.lbl_fecha_actual.setText(texto_fecha_hoy)

    def actualizar_resumen(self):
        self.actualizar_fecha_cabecera()
        self.sec_examenes.limpiar()
        self.sec_entregas.limpiar()
        self.sec_practicas.limpiar()
        self.sec_tareas.limpiar()

        eventos = base_datos.obtener_eventos_proximos_7_dias()
        tareas = base_datos.obtener_tareas_proximas_7_dias()

        n_examenes = 0
        n_entregas = 0
        n_practicas = 0

        for ev in eventos:
            _, fecha, titulo, hora, categoria = ev
            fecha_formateada = formatear_fecha_con_dia(fecha)
            info_tiempo = fecha_formateada if not hora else f"{fecha_formateada} a las {hora}"

            if categoria == "Examen":
                self.sec_examenes.agregar_item(titulo, info_tiempo)
                n_examenes += 1
            elif categoria == "Entrega":
                self.sec_entregas.agregar_item(titulo, info_tiempo)
                n_entregas += 1
            elif categoria in ["Prácticas", "Práctica"]:
                self.sec_practicas.agregar_item(titulo, info_tiempo)
                n_practicas += 1

        if n_examenes == 0: self.sec_examenes.mostrar_vacio()
        if n_entregas == 0: self.sec_entregas.mostrar_vacio()
        if n_practicas == 0: self.sec_practicas.mostrar_vacio()

        n_tareas = len(tareas)
        if n_tareas == 0:
            self.sec_tareas.mostrar_vacio()
        else:
            for t in tareas:
                _, texto, prioridad, fecha_limite = t
                fecha_formateada = formatear_fecha_con_dia(fecha_limite)
                # Se envía directamente la fecha formateada sin 'Vence:'
                self.sec_tareas.agregar_item(texto, fecha_formateada, tag=prioridad)

        self.generar_mensaje_celebi(n_examenes, n_entregas, n_practicas, n_tareas)

    def generar_mensaje_celebi(self, examenes, entregas, practicas, tareas):
        total_urgencias = examenes + entregas + practicas

        if total_urgencias == 0 and tareas == 0:
            frases_paz = [
                "Vaya, esto está más vacío que un bosque sin bayas... ¡Parece que no pasa nada por aquí! Aprovecha para descansar o adelantar faena.",
                "¡Todo despejado! El flujo temporal está en calma absoluta. Ni un solo examen ni entrega a la vista.",
                "¡Semana libre de agobios! Tiempo perfecto para recargar energía o pasear."
            ]
            self.lbl_mensaje.setText(random.choice(frases_paz))
            return

        if examenes > 0:
            frases_examenes = [
                f"¡Ojo avizor! En los próximos 7 días tienes {examenes} examen(es), {entregas} entrega(s) y {practicas} práctica(s). Hora de invocar el poder del tiempo y concentrarse a tope.",
                f"¡Alerta de combate! Veo {examenes} examen(es) acercándose en la línea temporal. ¡No te confíes!",
                f"Semana exigente: {examenes} examen(es) a la vista. ¡Tú puedes con ello!"
            ]
            self.lbl_mensaje.setText(random.choice(frases_examenes))
            return

        frases_curro = [
            f"Sin exámenes en el radar, pero tocan {entregas} entrega(s), {practicas} práctica(s) y {tareas} tarea(s) pendiente(s).",
            f"Radar temporal activo: {entregas + practicas} entrega(s)/práctica(s) y {tareas} tarea(s) en cola.",
            "Semana de proyectos: a picar piedra para dejar las entregas y prácticas cerradas."
        ]
        self.lbl_mensaje.setText(random.choice(frases_curro))