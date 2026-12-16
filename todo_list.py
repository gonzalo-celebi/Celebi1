import base_datos
from datetime import datetime
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QComboBox, QScrollArea,
                             QCheckBox, QSizePolicy)
from PyQt6.QtCore import Qt


def normalizar_fecha(texto_fecha):
    """Convierte formatos comunes a YYYY-MM-DD para la base de datos."""
    texto_fecha = texto_fecha.strip()
    if not texto_fecha:
        return ""

    formatos = [
        "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d",
        "%d/%m/%y", "%d-%m-%y", "%d/%m", "%d-%m"
    ]
    anio_actual = datetime.now().year

    for fmt in formatos:
        try:
            dt = datetime.strptime(texto_fecha, fmt)
            if fmt in ["%d/%m", "%d-%m"]:
                dt = dt.replace(year=anio_actual)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    return texto_fecha


def a_formato_europeo(fecha_iso):
    """Muestra YYYY-MM-DD como DD/MM/YYYY en pantalla."""
    if not fecha_iso:
        return ""
    try:
        dt = datetime.strptime(fecha_iso, "%Y-%m-%d")
        return dt.strftime("%d/%m/%Y")
    except Exception:
        return fecha_iso


class ItemTarea(QWidget):
    def __init__(self, id_tarea, texto, prioridad, fecha, tachada, archivada, vista_padre):
        super().__init__()
        self.id_tarea = id_tarea
        self.vista_padre = vista_padre

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self.checkbox = QCheckBox(texto)
        self.checkbox.setCursor(Qt.CursorShape.PointingHandCursor)
        self.checkbox.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.checkbox.setChecked(bool(tachada))
        self.checkbox.stateChanged.connect(self.cambiar_estado)

        fecha_visual = a_formato_europeo(fecha)
        self.lbl_fecha = QLabel(fecha_visual)
        self.lbl_fecha.setStyleSheet("color: #A3E487; font-size: 15px; font-weight: bold; margin-right: 15px;")
        self.lbl_fecha.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.btn_archivar = QPushButton("↓")
        self.btn_archivar.setFixedSize(30, 30)
        self.btn_archivar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_archivar.setStyleSheet("""
            QPushButton { background-color: #242824; color: #8BD468; border: 1px solid #555; border-radius: 5px; font-weight: bold; }
            QPushButton:hover { background-color: #2D332D; border: 1px solid #8BD468; }
        """)
        self.btn_archivar.clicked.connect(self.archivar)
        self.btn_archivar.setVisible(bool(tachada))

        self.aplicar_estilo_tachado(bool(tachada))

        if archivada:
            self.checkbox.setEnabled(False)
            self.btn_archivar.hide()
            self.aplicar_estilo_tachado(True)

        layout.addWidget(self.checkbox)
        layout.addStretch()
        if fecha:
            layout.addWidget(self.lbl_fecha)
        layout.addWidget(self.btn_archivar)

    def aplicar_estilo_tachado(self, tachada):
        fuente = self.checkbox.font()
        fuente.setStrikeOut(tachada)
        self.checkbox.setFont(fuente)
        color = "#888888" if tachada else "#E0E0E0"
        self.checkbox.setStyleSheet(f"color: {color}; font-size: 16px;")

    def cambiar_estado(self, state):
        tachada = (state == 2)
        self.aplicar_estilo_tachado(tachada)
        self.btn_archivar.setVisible(tachada)
        base_datos.alternar_tachado(self.id_tarea, 1 if tachada else 0)

    def archivar(self):
        base_datos.archivar_tarea(self.id_tarea)
        self.vista_padre.cargar_tareas()


class VistaToDo(QWidget):
    def __init__(self):
        super().__init__()
        base_datos.purgar_tareas_viejas()

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(20)

        self.btn_toggle_formulario = QPushButton("+ Añadir nueva tarea")
        self.btn_toggle_formulario.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_formulario.clicked.connect(self.alternar_formulario)
        self.alternar_formulario(forzar_cierre=True)

        self.contenedor_formulario = QWidget()
        self.contenedor_formulario.setStyleSheet("background-color: #242824; border-radius: 10px;")
        layout_form = QHBoxLayout(self.contenedor_formulario)
        layout_form.setContentsMargins(15, 15, 15, 15)

        self.input_texto = QLineEdit()
        self.input_texto.setPlaceholderText("Nueva tarea...")
        self.input_texto.setStyleSheet(
            "padding: 10px; background-color: #1A1D1A; color: white; border: 1px solid #555; border-radius: 5px; font-size: 15px;")

        self.input_fecha = QLineEdit()
        self.input_fecha.setPlaceholderText("Fecha (ej: 18/09/2026)")
        self.input_fecha.setMinimumWidth(160)
        self.input_fecha.setMaximumWidth(220)
        self.input_fecha.setStyleSheet(
            "padding: 10px; background-color: #1A1D1A; color: white; border: 1px solid #555; border-radius: 5px; font-size: 15px;")

        self.combo_prioridad = QComboBox()
        self.combo_prioridad.addItems(["Alta", "Media", "Baja"])
        self.combo_prioridad.setStyleSheet(
            "padding: 10px; background-color: #1A1D1A; color: white; border: 1px solid #555; border-radius: 5px; font-size: 15px;")

        btn_add = QPushButton("Guardar")
        btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_add.setStyleSheet(
            "padding: 10px 20px; background-color: #8BD468; color: black; font-weight: bold; border-radius: 5px; font-size: 15px;")
        btn_add.clicked.connect(self.agregar_tarea)

        layout_form.addWidget(self.input_texto, stretch=1)
        layout_form.addWidget(self.input_fecha)
        layout_form.addWidget(self.combo_prioridad)
        layout_form.addWidget(btn_add)

        self.contenedor_formulario.hide()

        zona_scroll = QScrollArea()
        zona_scroll.setWidgetResizable(True)
        zona_scroll.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")

        contenedor_listas = QWidget()
        contenedor_listas.setStyleSheet("background-color: transparent;")
        self.layout_listas = QVBoxLayout(contenedor_listas)
        self.layout_listas.setContentsMargins(0, 0, 0, 0)
        self.layout_listas.setSpacing(20)

        self.contenedores = {}
        for prio, color in [("Alta", "#FF6B6B"), ("Media", "#FFD93D"), ("Baja", "#4D96FF"), ("Completadas", "#888888")]:
            caja = QWidget()
            caja.setStyleSheet(f"background-color: #242824; border-left: 4px solid {color}; border-radius: 5px;")
            lay_caja = QVBoxLayout(caja)

            lbl_titulo = QLabel(f"Prioridad {prio}" if prio != "Completadas" else prio)
            lbl_titulo.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 16px; margin: 5px;")
            lay_caja.addWidget(lbl_titulo)

            lay_tareas = QVBoxLayout()
            lay_tareas.setSpacing(0)
            lay_caja.addLayout(lay_tareas)

            self.contenedores[prio] = {"widget": caja, "layout": lay_tareas}
            self.layout_listas.addWidget(caja)

        self.layout_listas.addStretch()
        zona_scroll.setWidget(contenedor_listas)

        layout_principal.addWidget(self.btn_toggle_formulario)
        layout_principal.addWidget(self.contenedor_formulario)
        layout_principal.addWidget(zona_scroll, stretch=1)

        self.cargar_tareas()

    def alternar_formulario(self, forzar_cierre=False):
        if hasattr(self, 'contenedor_formulario') and self.contenedor_formulario.isVisible() and not forzar_cierre:
            self.contenedor_formulario.hide()
            self.btn_toggle_formulario.setText("+ Añadir nueva tarea")
            self.btn_toggle_formulario.setStyleSheet("""
                QPushButton { background-color: #242824; color: #8BD468; font-weight: bold; font-size: 14px; border: 1px solid #8BD468; border-radius: 5px; padding: 8px; text-align: left;}
                QPushButton:hover { background-color: #2D332D; }
            """)
        else:
            if hasattr(self, 'contenedor_formulario'):
                self.contenedor_formulario.show()
                self.btn_toggle_formulario.setText("− Cancelar")
                self.btn_toggle_formulario.setStyleSheet("""
                    QPushButton { background-color: #242824; color: #FF6B6B; font-weight: bold; font-size: 14px; border: 1px solid #FF6B6B; border-radius: 5px; padding: 8px; text-align: left;}
                    QPushButton:hover { background-color: #332D2D; }
                """)
            else:
                self.btn_toggle_formulario.setStyleSheet("""
                    QPushButton { background-color: #242824; color: #8BD468; font-weight: bold; font-size: 14px; border: 1px solid #8BD468; border-radius: 5px; padding: 8px; text-align: left;}
                    QPushButton:hover { background-color: #2D332D; }
                """)

    def agregar_tarea(self):
        texto = self.input_texto.text().strip()
        if not texto: return

        fecha_cruda = self.input_fecha.text().strip()
        fecha = normalizar_fecha(fecha_cruda)
        prioridad = self.combo_prioridad.currentText()

        base_datos.guardar_tarea(texto, prioridad, fecha)
        self.input_texto.clear()
        self.input_fecha.clear()
        self.alternar_formulario()
        self.cargar_tareas()

    def limpiar_layouts(self):
        for data in self.contenedores.values():
            lay = data["layout"]
            while lay.count():
                item = lay.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

    def cargar_tareas(self):
        self.limpiar_layouts()

        tareas_activas = base_datos.obtener_tareas_activas()
        tareas_archivadas = base_datos.obtener_tareas_archivadas()

        for id_t, texto, prio, fecha, tachada in tareas_activas:
            if prio in self.contenedores:
                item = ItemTarea(id_t, texto, prio, fecha, tachada, archivada=0, vista_padre=self)
                self.contenedores[prio]["layout"].addWidget(item)

        for id_t, texto, prio, fecha, tachada in tareas_archivadas:
            item = ItemTarea(id_t, texto, prio, fecha, tachada, archivada=1, vista_padre=self)
            self.contenedores["Completadas"]["layout"].addWidget(item)

        for prio, data in self.contenedores.items():
            data["widget"].setVisible(data["layout"].count() > 0)