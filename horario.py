import json
import base_datos
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QLabel, QInputDialog, QPushButton, QDialog,
                             QLineEdit, QCheckBox, QScrollArea, QMessageBox,
                             QFileDialog, QSizePolicy, QFrame)
from PyQt6.QtCore import Qt, QTimer


ESTILO_MSGBOX_CELEBI = """
    QMessageBox {
        background-color: #1A1D1A;
        color: #E0E0E0;
    }
    QMessageBox QLabel {
        color: #E0E0E0;
        font-size: 13px;
    }
    QMessageBox QPushButton {
        background-color: #242824;
        color: #E0E0E0;
        border: 1px solid #8BD468;
        border-radius: 5px;
        padding: 6px 16px;
        font-weight: bold;
        min-width: 75px;
    }
    QMessageBox QPushButton:hover {
        background-color: #2D332D;
        color: #8BD468;
    }
"""


def _crear_msgbox(parent, icono, titulo, texto, botones=QMessageBox.StandardButton.Ok):
    caja = QMessageBox(parent)
    caja.setIcon(icono)
    caja.setWindowTitle(titulo)
    caja.setText(texto)
    caja.setStandardButtons(botones)
    caja.setStyleSheet(ESTILO_MSGBOX_CELEBI)
    return caja


class CeldaHorario(QLabel):
    def __init__(self, dia, hora, asignatura, vista_padre):
        super().__init__(asignatura)
        self.dia = dia
        self.hora = hora
        self.asignatura = asignatura
        self.vista_padre = vista_padre

        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMinimumHeight(44)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        colores_asignaturas = {
            "APMD": "#4D96FF", "BDNR": "#D4AC0D", "PBDA": "#FF6B6B",
            "PSAL": "#8BD468", "ENGL": "#9B59B6"
        }

        if asignatura:
            self.color_base = colores_asignaturas.get(asignatura, "#555555")
            self.estilo_normal = f"QLabel {{ background-color: {self.color_base}; color: #FFFFFF; font-weight: bold; font-size: 13px; border-radius: 8px; margin: 4px; padding: 4px; }}"
            self.estilo_hover = f"QLabel {{ background-color: {self.color_base}; color: #FFFFFF; font-weight: bold; font-size: 15px; border: 2px solid #FFFFFF; border-radius: 8px; margin: 0px; padding: 4px; }}"
        else:
            self.estilo_normal = "QLabel { background-color: #242824; border-radius: 8px; margin: 4px; }"
            self.estilo_hover = "QLabel { background-color: #2D332D; border: 2px dashed #8BD468; border-radius: 8px; margin: 0px; }"

        self.setStyleSheet(self.estilo_normal)

    def enterEvent(self, event):
        if self.vista_padre.modo_edicion:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setStyleSheet(self.estilo_hover)
            self.setToolTip("Clic para editar" if self.asignatura else "Clic para añadir clase")
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            # El efecto zoom se aplica siempre a las asignaturas, aunque no estés editando
            if self.asignatura:
                self.setStyleSheet(self.estilo_hover)
            self.setToolTip(f"{self.asignatura} | {self.hora}" if self.asignatura else "")
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self.estilo_normal)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.vista_padre.modo_edicion:
            self.vista_padre.editar_celda(self.dia, self.hora, self.asignatura)


class FilaFranjaEditor(QWidget):
    def __init__(self, etiqueta="", es_descanso=False, etiqueta_anterior=None, dialogo_padre=None):
        super().__init__()
        self.etiqueta_anterior = etiqueta_anterior
        self.dialogo_padre = dialogo_padre

        self.setStyleSheet("""
            FilaFranjaEditor {
                background-color: #242824;
                border-radius: 6px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)

        self.input_etiqueta = QLineEdit(etiqueta)
        self.input_etiqueta.setPlaceholderText("Ej: 09:00-10:10")
        self.input_etiqueta.setStyleSheet("""
            QLineEdit {
                background-color: #1A1D1A;
                color: #FFFFFF;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 7px 10px;
                font-size: 13px;
                font-weight: bold;
            }
            QLineEdit:focus {
                border: 1px solid #8BD468;
            }
        """)

        self.chk_descanso = QCheckBox("Descanso")
        self.chk_descanso.setChecked(bool(es_descanso))
        self.chk_descanso.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_descanso.setStyleSheet("""
            QCheckBox {
                color: #E0E0E0;
                font-size: 13px;
                spacing: 6px;
                background: transparent;
            }
        """)

        estilo_btn_orden = """
            QPushButton {
                background-color: #1A1D1A;
                color: #8BD468;
                border: 1px solid #555;
                border-radius: 5px;
                font-weight: bold;
                font-size: 13px;
            }
            QPushButton:hover:enabled {
                background-color: #2D332D;
                border: 1px solid #8BD468;
            }
            QPushButton:disabled {
                color: #555555;
                border: 1px solid #333333;
            }
        """

        self.btn_subir = QPushButton("↑")
        self.btn_subir.setFixedSize(30, 30)
        self.btn_subir.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_subir.setToolTip("Subir franja")
        self.btn_subir.setStyleSheet(estilo_btn_orden)
        self.btn_subir.clicked.connect(lambda: self.dialogo_padre.mover_fila(self, -1))

        self.btn_bajar = QPushButton("↓")
        self.btn_bajar.setFixedSize(30, 30)
        self.btn_bajar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bajar.setToolTip("Bajar franja")
        self.btn_bajar.setStyleSheet(estilo_btn_orden)
        self.btn_bajar.clicked.connect(lambda: self.dialogo_padre.mover_fila(self, 1))

        self.btn_eliminar = QPushButton("🗑️")
        self.btn_eliminar.setFixedSize(30, 30)
        self.btn_eliminar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_eliminar.setToolTip("Eliminar franja")
        self.btn_eliminar.setStyleSheet("""
            QPushButton {
                background-color: #1A1D1A;
                color: #FF6B6B;
                border: 1px solid #FF6B6B;
                border-radius: 5px;
                font-size: 12px;
            }
            QPushButton:hover:enabled {
                background-color: #3B2424;
            }
            QPushButton:disabled {
                color: #555555;
                border: 1px solid #333333;
            }
        """)
        self.btn_eliminar.clicked.connect(lambda: self.dialogo_padre.eliminar_fila(self))

        layout.addWidget(self.input_etiqueta, stretch=1)
        layout.addWidget(self.chk_descanso)
        layout.addWidget(self.btn_subir)
        layout.addWidget(self.btn_bajar)
        layout.addWidget(self.btn_eliminar)


class DialogoFranjasHorarias(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Editar franjas horarias")
        self.setMinimumSize(560, 460)
        self.resize(600, 520)
        self.setStyleSheet("""
            QDialog {
                background-color: #1A1D1A;
                color: #E0E0E0;
            }
        """)

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(20, 20, 20, 20)
        layout_principal.setSpacing(12)

        lbl_titulo = QLabel("Configurar franjas horarias")
        lbl_titulo.setStyleSheet("font-size: 18px; font-weight: bold; color: #8BD468;")
        layout_principal.addWidget(lbl_titulo)

        lbl_sub = QLabel(
            "Añade, renombra, reordena o elimina franjas. Al renombrar o reordenar una franja se conservan las asignaturas asignadas."
        )
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet("font-size: 12px; color: #A0A0A0;")
        layout_principal.addWidget(lbl_sub)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("""
            QScrollArea { border: none; background-color: transparent; }
            QScrollArea > QWidget > QWidget { background-color: transparent; }
        """)

        self.contenedor_filas = QWidget()
        self.layout_filas = QVBoxLayout(self.contenedor_filas)
        self.layout_filas.setContentsMargins(0, 0, 4, 0)
        self.layout_filas.setSpacing(8)
        self.layout_filas.addStretch()

        self.scroll.setWidget(self.contenedor_filas)
        layout_principal.addWidget(self.scroll, stretch=1)

        self.filas = []
        self.etiquetas_originales = set()

        for _, etiqueta, _, es_descanso in base_datos.obtener_franjas_horarias():
            self.etiquetas_originales.add(etiqueta)
            self._agregar_widget_fila(etiqueta, bool(es_descanso), etiqueta)

        self.actualizar_botones_orden()

        layout_pie = QHBoxLayout()
        layout_pie.setSpacing(10)

        self.btn_anadir = QPushButton("+ Añadir franja")
        self.btn_anadir.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_anadir.setStyleSheet("""
            QPushButton {
                padding: 8px 14px;
                background-color: #242824;
                color: #8BD468;
                font-weight: bold;
                font-size: 13px;
                border: 1px solid #8BD468;
                border-radius: 5px;
            }
            QPushButton:hover { background-color: #2D332D; }
        """)
        self.btn_anadir.clicked.connect(self.anadir_fila)

        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancelar.setStyleSheet("""
            QPushButton {
                padding: 8px 14px;
                background-color: #242824;
                color: #E0E0E0;
                font-weight: bold;
                font-size: 13px;
                border: 1px solid #555;
                border-radius: 5px;
            }
            QPushButton:hover { background-color: #2D332D; }
        """)
        self.btn_cancelar.clicked.connect(self.reject)

        self.btn_guardar = QPushButton("Guardar cambios")
        self.btn_guardar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_guardar.setStyleSheet("""
            QPushButton {
                padding: 8px 16px;
                background-color: #8BD468;
                color: #000000;
                font-weight: bold;
                font-size: 13px;
                border: none;
                border-radius: 5px;
            }
            QPushButton:hover { background-color: #A3E487; }
        """)
        self.btn_guardar.clicked.connect(self.guardar)

        layout_pie.addWidget(self.btn_anadir)
        layout_pie.addStretch()
        layout_pie.addWidget(self.btn_cancelar)
        layout_pie.addWidget(self.btn_guardar)

        layout_principal.addLayout(layout_pie)

    def _agregar_widget_fila(self, etiqueta="", es_descanso=False, etiqueta_anterior=None):
        fila = FilaFranjaEditor(etiqueta, es_descanso, etiqueta_anterior, self)
        self.filas.append(fila)
        # Insertar justo antes del stretch final
        self.layout_filas.insertWidget(self.layout_filas.count() - 1, fila)
        return fila

    def anadir_fila(self):
        fila = self._agregar_widget_fila("", False, None)
        self.actualizar_botones_orden()
        fila.input_etiqueta.setFocus()
        QTimer.singleShot(
            0,
            lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())
        )

    def mover_fila(self, fila, desplazamiento):
        idx = self.filas.index(fila)
        nuevo_idx = idx + desplazamiento
        if nuevo_idx < 0 or nuevo_idx >= len(self.filas):
            return

        self.filas[idx], self.filas[nuevo_idx] = self.filas[nuevo_idx], self.filas[idx]
        self.layout_filas.removeWidget(fila)
        self.layout_filas.insertWidget(nuevo_idx, fila)
        self.actualizar_botones_orden()

    def eliminar_fila(self, fila):
        if len(self.filas) <= 1:
            return
        self.filas.remove(fila)
        self.layout_filas.removeWidget(fila)
        fila.deleteLater()
        self.actualizar_botones_orden()

    def actualizar_botones_orden(self):
        total = len(self.filas)
        for idx, fila in enumerate(self.filas):
            fila.btn_subir.setEnabled(idx > 0)
            fila.btn_bajar.setEnabled(idx < total - 1)
            fila.btn_eliminar.setEnabled(total > 1)

    def recopilar_franjas(self):
        franjas = []
        for fila in self.filas:
            franjas.append({
                "etiqueta": fila.input_etiqueta.text().strip(),
                "es_descanso": fila.chk_descanso.isChecked(),
                "etiqueta_anterior": fila.etiqueta_anterior,
            })
        return franjas

    def guardar(self):
        franjas_editadas = self.recopilar_franjas()
        if not franjas_editadas:
            _crear_msgbox(
                self,
                QMessageBox.Icon.Warning,
                "Franjas inválidas",
                "Debe existir al menos una franja horaria."
            ).exec()
            return

        etiquetas_vistas = set()
        for item in franjas_editadas:
            etiqueta = item["etiqueta"]
            if not etiqueta:
                _crear_msgbox(
                    self,
                    QMessageBox.Icon.Warning,
                    "Franja vacía",
                    "Ninguna franja horaria puede quedar vacía."
                ).exec()
                return
            if etiqueta in etiquetas_vistas:
                _crear_msgbox(
                    self,
                    QMessageBox.Icon.Warning,
                    "Franja duplicada",
                    f"La franja horaria '{etiqueta}' está repetida."
                ).exec()
                return
            etiquetas_vistas.add(etiqueta)

        etiquetas_sobrevivientes = {
            item["etiqueta_anterior"]
            for item in franjas_editadas
            if item.get("etiqueta_anterior")
        }
        etiquetas_eliminadas = sorted(self.etiquetas_originales - etiquetas_sobrevivientes)
        clases_afectadas = base_datos.contar_clases_en_franjas(etiquetas_eliminadas)

        if clases_afectadas > 0:
            lista_elim = ", ".join(etiquetas_eliminadas)
            confirmacion = _crear_msgbox(
                self,
                QMessageBox.Icon.Question,
                "Confirmar eliminación de franjas",
                f"Las franjas eliminadas ({lista_elim}) tienen {clases_afectadas} clase(s) asignada(s) que también se eliminarán.\n\n¿Deseas continuar?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirmacion.exec() != QMessageBox.StandardButton.Yes:
                return

        try:
            base_datos.guardar_franjas_horarias(franjas_editadas)
        except ValueError as err:
            _crear_msgbox(self, QMessageBox.Icon.Warning, "Error al guardar", str(err)).exec()
            return

        self.accept()


class VistaHorario(QWidget):
    def __init__(self):
        super().__init__()
        self.modo_edicion = False
        self.dias = list(base_datos.DIAS_SEMANA_HORARIO)
        self.franjas = []

        self.layout_principal = QVBoxLayout(self)
        self.layout_principal.setContentsMargins(30, 30, 30, 30)

        # --- CABECERA Y BOTONES ---
        layout_cabecera = QHBoxLayout()
        layout_cabecera.setSpacing(8)
        titulo = QLabel("Horario Semestral")
        titulo.setStyleSheet("font-size: 24px; font-weight: bold; color: #8BD468;")

        estilo_btn_secundario = """
            QPushButton {
                padding: 8px 14px;
                background-color: #242824;
                color: #E0E0E0;
                font-weight: bold;
                font-size: 13px;
                border: 1px solid #555;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #2D332D;
                border: 1px solid #8BD468;
                color: #8BD468;
            }
        """

        self.btn_franjas = QPushButton("⏰ Editar franjas horarias")
        self.btn_franjas.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_franjas.setStyleSheet(estilo_btn_secundario)
        self.btn_franjas.clicked.connect(self.abrir_editor_franjas)

        self.btn_exportar = QPushButton("📤 Exportar")
        self.btn_exportar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_exportar.setToolTip("Exportar plantilla del horario (.json) sin exámenes ni tareas")
        self.btn_exportar.setStyleSheet(estilo_btn_secundario)
        self.btn_exportar.clicked.connect(self.exportar_plantilla)

        self.btn_importar = QPushButton("📥 Importar")
        self.btn_importar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_importar.setToolTip("Importar plantilla del horario (.json)")
        self.btn_importar.setStyleSheet(estilo_btn_secundario)
        self.btn_importar.clicked.connect(self.importar_plantilla)

        self.btn_editar = QPushButton("✏️ Editar")
        self.btn_editar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_editar.setStyleSheet(
            "padding: 8px 15px; background-color: #242824; color: #E0E0E0; font-weight: bold; font-size: 14px; border: 1px solid #555; border-radius: 5px;")
        self.btn_editar.clicked.connect(self.toggle_edicion)

        layout_cabecera.addWidget(titulo)
        layout_cabecera.addStretch()
        layout_cabecera.addWidget(self.btn_franjas)
        layout_cabecera.addWidget(self.btn_exportar)
        layout_cabecera.addWidget(self.btn_importar)
        layout_cabecera.addWidget(self.btn_editar)

        self.layout_principal.addLayout(layout_cabecera)
        self.layout_principal.addSpacing(10)

        # --- CUADRÍCULA RESPONSIVA CON SCROLL ---
        self.scroll_horario = QScrollArea()
        self.scroll_horario.setWidgetResizable(True)
        self.scroll_horario.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_horario.setStyleSheet("""
            QScrollArea { border: none; background-color: transparent; }
            QScrollArea > QWidget > QWidget { background-color: transparent; }
        """)

        self.contenedor_grid = QWidget()
        self.contenedor_grid.setStyleSheet("background-color: #1A1D1A; border-radius: 10px; padding: 10px;")
        self.grid = QGridLayout(self.contenedor_grid)
        self.grid.setSpacing(5)

        self.scroll_horario.setWidget(self.contenedor_grid)
        self.layout_principal.addWidget(self.scroll_horario, stretch=1)

        self.verificar_datos_iniciales()
        self.dibujar_cuadricula()

    def toggle_edicion(self):
        self.modo_edicion = not self.modo_edicion
        if self.modo_edicion:
            self.btn_editar.setText("✅ Terminar")
            self.btn_editar.setStyleSheet(
                "padding: 8px 15px; background-color: #8BD468; color: black; font-weight: bold; font-size: 14px; border: 1px solid #8BD468; border-radius: 5px;")
        else:
            self.btn_editar.setText("✏️ Editar")
            self.btn_editar.setStyleSheet(
                "padding: 8px 15px; background-color: #242824; color: #E0E0E0; font-weight: bold; font-size: 14px; border: 1px solid #555; border-radius: 5px;")

        self.dibujar_cuadricula()

    def verificar_datos_iniciales(self):
        if base_datos.obtener_config("horario_inicializado") == "1":
            return

        datos = base_datos.obtener_horario()
        if not datos:
            franjas_activas = {
                etiqueta
                for _, etiqueta, _, es_descanso in base_datos.obtener_franjas_horarias()
                if not es_descanso
            }
            clases_iniciales = {
                "Lunes": {"11:20-12:30": "APMD", "12:30-13:40": "APMD", "17:20-18:30": "PSAL", "18:30-19:40": "PSAL"},
                "Martes": {"15:00-16:10": "BDNR", "16:10-17:20": "BDNR", "17:20-18:30": "ENGL", "18:30-19:40": "ENGL"},
                "Miércoles": {"15:00-16:10": "PBDA", "16:10-17:20": "PBDA"},
                "Jueves": {"09:00-10:10": "APMD", "10:10-11:20": "APMD", "15:00-16:10": "PSAL", "16:10-17:20": "PSAL",
                           "17:20-18:30": "PBDA", "18:30-19:40": "PBDA"},
                "Viernes": {"15:00-16:10": "BDNR", "16:10-17:20": "BDNR", "17:20-18:30": "ENGL", "18:30-19:40": "ENGL"}
            }
            for dia, franjas in clases_iniciales.items():
                for hora, asignatura in franjas.items():
                    if hora in franjas_activas:
                        base_datos.guardar_clase_horario(dia, hora, asignatura)

        base_datos.guardar_config("horario_inicializado", "1")

    def dibujar_cuadricula(self):
        for r in range(self.grid.rowCount()):
            self.grid.setRowStretch(r, 0)

        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.franjas = base_datos.obtener_franjas_horarias()

        for col, dia in enumerate(["Hora"] + self.dias):
            lbl = QLabel(dia)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setMinimumHeight(40)
            lbl.setStyleSheet(
                "font-size: 16px; font-weight: bold; color: #E0E0E0; background-color: #242824; padding: 10px; border-radius: 5px;")
            self.grid.addWidget(lbl, 0, col)
        self.grid.setRowStretch(0, 0)

        datos_bd = base_datos.obtener_horario()
        mapa_clases = {(d, h): asig for d, h, asig in datos_bd}

        for fila, (_, franja, _, es_descanso) in enumerate(self.franjas, start=1):
            lbl_hora = QLabel(franja)
            lbl_hora.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_hora.setMinimumWidth(115)
            lbl_hora.setMinimumHeight(44)
            lbl_hora.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
            lbl_hora.setStyleSheet(
                "font-size: 14px; font-weight: bold; color: #A3E487; background-color: #242824; border-radius: 5px; padding: 4px 8px;")
            self.grid.addWidget(lbl_hora, fila, 0)
            self.grid.setRowStretch(fila, 1)

            if es_descanso:
                lbl_descanso = QLabel("DESCANSO")
                lbl_descanso.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_descanso.setMinimumHeight(44)
                lbl_descanso.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
                lbl_descanso.setStyleSheet(
                    "font-size: 14px; font-weight: bold; color: #666666; background-color: #1A1D1A; letter-spacing: 5px;")
                self.grid.addWidget(lbl_descanso, fila, 1, 1, 5)
                continue

            for col, dia in enumerate(self.dias, start=1):
                asignatura = mapa_clases.get((dia, franja), "")
                celda = CeldaHorario(dia, franja, asignatura, self)
                self.grid.addWidget(celda, fila, col)

        self.grid.setColumnStretch(0, 0)
        for i in range(1, 6):
            self.grid.setColumnStretch(i, 1)

    def editar_celda(self, dia, hora, asignatura_actual):
        base_opciones = ["APMD", "BDNR", "PBDA", "PSAL", "ENGL"]
        asignaturas_bd = sorted({
            str(asig).strip()
            for _, _, asig in base_datos.obtener_horario()
            if asig and str(asig).strip() and str(asig).strip() not in base_opciones
        })
        opciones = base_opciones + asignaturas_bd + ["- Libre (Borrar) -"]

        indice_inicial = 0
        if asignatura_actual and asignatura_actual in opciones:
            indice_inicial = opciones.index(asignatura_actual)

        dialogo = QInputDialog(self)
        dialogo.setStyleSheet(
            "QDialog { background-color: #1A1D1A; color: white; } QLabel { color: #E0E0E0; font-size: 14px; }")
        asignatura_seleccionada, ok = dialogo.getItem(
            self,
            "Editar Horario",
            f"Asignatura para {dia} a las {hora}:",
            opciones,
            indice_inicial,
            True,
        )

        if ok and asignatura_seleccionada:
            if asignatura_seleccionada == "- Libre (Borrar) -" or asignatura_seleccionada.strip() == "":
                base_datos.borrar_clase_horario(dia, hora)
            else:
                base_datos.guardar_clase_horario(dia, hora, asignatura_seleccionada.strip().upper())

            self.dibujar_cuadricula()

    def abrir_editor_franjas(self):
        dialogo = DialogoFranjasHorarias(self)
        if dialogo.exec() == QDialog.DialogCode.Accepted:
            self.dibujar_cuadricula()

    def exportar_plantilla(self):
        ruta, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar plantilla de horario",
            "plantilla_horario_celebi.json",
            "Archivos JSON (*.json)",
        )
        if not ruta:
            return
        if not ruta.lower().endswith(".json"):
            ruta += ".json"

        plantilla = base_datos.exportar_plantilla_horario()
        try:
            with open(ruta, "w", encoding="utf-8") as archivo:
                json.dump(plantilla, archivo, indent=2, ensure_ascii=False)
        except OSError as err:
            _crear_msgbox(
                self,
                QMessageBox.Icon.Critical,
                "Error al exportar",
                f"No se pudo guardar el archivo:\n{err}"
            ).exec()
            return

        _crear_msgbox(
            self,
            QMessageBox.Icon.Information,
            "Plantilla exportada",
            f"Se exportó la plantilla de horario correctamente (sin exámenes ni tareas personales):\n{ruta}"
        ).exec()

    def importar_plantilla(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self,
            "Importar plantilla de horario",
            "",
            "Archivos JSON (*.json);;Todos los archivos (*)",
        )
        if not ruta:
            return

        try:
            with open(ruta, "r", encoding="utf-8") as archivo:
                datos = json.load(archivo)
            franjas_validadas, clases_validadas = base_datos.validar_plantilla_horario(datos)
        except (OSError, json.JSONDecodeError, ValueError) as err:
            _crear_msgbox(
                self,
                QMessageBox.Icon.Warning,
                "Plantilla inválida",
                f"No se pudo leer o validar la plantilla:\n{err}"
            ).exec()
            return

        confirmacion = _crear_msgbox(
            self,
            QMessageBox.Icon.Question,
            "Confirmar importación",
            f"Se reemplazarán tus franjas y clases actuales por:\n"
            f"• {len(franjas_validadas)} franja(s) horaria(s)\n"
            f"• {len(clases_validadas)} clase(s) semanal(es)\n\n"
            f"Tus exámenes, eventos y tareas personales no se modificarán.\n¿Deseas continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirmacion.exec() != QMessageBox.StandardButton.Yes:
            return

        try:
            base_datos.importar_plantilla_horario(datos)
        except ValueError as err:
            _crear_msgbox(self, QMessageBox.Icon.Warning, "Error al importar", str(err)).exec()
            return

        self.dibujar_cuadricula()
        _crear_msgbox(
            self,
            QMessageBox.Icon.Information,
            "Plantilla importada",
            "El horario se importó correctamente."
        ).exec()