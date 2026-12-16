import base_datos
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QInputDialog, QPushButton
from PyQt6.QtCore import Qt


class CeldaHorario(QLabel):
    def __init__(self, dia, hora, asignatura, vista_padre):
        super().__init__(asignatura)
        self.dia = dia
        self.hora = hora
        self.asignatura = asignatura
        self.vista_padre = vista_padre

        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

        colores_asignaturas = {
            "APMD": "#4D96FF", "BDNR": "#D4AC0D", "PBDA": "#FF6B6B",
            "PSAL": "#8BD468", "ENGL": "#9B59B6"
        }

        if asignatura:
            self.color_base = colores_asignaturas.get(asignatura, "#555555")
            self.estilo_normal = f"QLabel {{ background-color: {self.color_base}; color: #FFFFFF; font-weight: bold; font-size: 13px; border-radius: 8px; margin: 4px; }}"
            self.estilo_hover = f"QLabel {{ background-color: {self.color_base}; color: #FFFFFF; font-weight: bold; font-size: 15px; border: 2px solid #FFFFFF; border-radius: 8px; margin: 0px; }}"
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


class VistaHorario(QWidget):
    def __init__(self):
        super().__init__()
        self.modo_edicion = False

        self.layout_principal = QVBoxLayout(self)
        self.layout_principal.setContentsMargins(30, 30, 30, 30)

        # --- CABECERA Y BOTÓN DE EDICIÓN ---
        layout_cabecera = QHBoxLayout()
        titulo = QLabel("Horario Semestral")
        titulo.setStyleSheet("font-size: 24px; font-weight: bold; color: #8BD468;")

        self.btn_editar = QPushButton("✏️ Editar")
        self.btn_editar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_editar.setStyleSheet(
            "padding: 8px 15px; background-color: #242824; color: #E0E0E0; font-weight: bold; font-size: 14px; border: 1px solid #555; border-radius: 5px;")
        self.btn_editar.clicked.connect(self.toggle_edicion)

        layout_cabecera.addWidget(titulo)
        layout_cabecera.addStretch()
        layout_cabecera.addWidget(self.btn_editar)

        self.layout_principal.addLayout(layout_cabecera)
        self.layout_principal.addSpacing(10)

        # --- CUADRÍCULA ---
        self.contenedor_grid = QWidget()
        self.contenedor_grid.setStyleSheet("background-color: #1A1D1A; border-radius: 10px; padding: 10px;")
        self.grid = QGridLayout(self.contenedor_grid)
        self.grid.setSpacing(5)

        self.layout_principal.addWidget(self.contenedor_grid)
        self.layout_principal.addStretch()

        self.dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes"]
        self.horas = [
            "09:00-10:10", "10:10-11:20", "11:20-12:30", "12:30-13:40",
            "13:40-15:00",
            "15:00-16:10", "16:10-17:20", "17:20-18:30", "18:30-19:40"
        ]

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
        datos = base_datos.obtener_horario()
        if not datos:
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
                    base_datos.guardar_clase_horario(dia, hora, asignatura)

    def dibujar_cuadricula(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for col, dia in enumerate(["Hora"] + self.dias):
            lbl = QLabel(dia)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(
                "font-size: 16px; font-weight: bold; color: #E0E0E0; background-color: #242824; padding: 10px; border-radius: 5px;")
            self.grid.addWidget(lbl, 0, col)

        datos_bd = base_datos.obtener_horario()
        mapa_clases = {(d, h): asig for d, h, asig in datos_bd}

        for fila, franja in enumerate(self.horas, start=1):
            lbl_hora = QLabel(franja)
            lbl_hora.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_hora.setStyleSheet(
                "font-size: 14px; font-weight: bold; color: #A3E487; background-color: #242824; border-radius: 5px;")
            self.grid.addWidget(lbl_hora, fila, 0)

            if franja == "13:40-15:00":
                lbl_descanso = QLabel("DESCANSO")
                lbl_descanso.setAlignment(Qt.AlignmentFlag.AlignCenter)
                lbl_descanso.setStyleSheet(
                    "font-size: 14px; font-weight: bold; color: #666666; background-color: #1A1D1A; letter-spacing: 5px;")
                self.grid.addWidget(lbl_descanso, fila, 1, 1, 5)
                continue

            for col, dia in enumerate(self.dias, start=1):
                asignatura = mapa_clases.get((dia, franja), "")
                celda = CeldaHorario(dia, franja, asignatura, self)
                self.grid.addWidget(celda, fila, col)

        for i in range(1, 6):
            self.grid.setColumnStretch(i, 1)

    def editar_celda(self, dia, hora, asignatura_actual):
        opciones = ["APMD", "BDNR", "PBDA", "PSAL", "ENGL", "- Libre (Borrar) -"]

        dialogo = QInputDialog(self)
        dialogo.setStyleSheet(
            "QDialog { background-color: #1A1D1A; color: white; } QLabel { color: #E0E0E0; font-size: 14px; }")
        asignatura_seleccionada, ok = dialogo.getItem(self, "Editar Horario", f"Asignatura para {dia} a las {hora}:",
                                                      opciones, 0, True)

        if ok and asignatura_seleccionada:
            if asignatura_seleccionada == "- Libre (Borrar) -" or asignatura_seleccionada.strip() == "":
                base_datos.borrar_clase_horario(dia, hora)
            else:
                base_datos.guardar_clase_horario(dia, hora, asignatura_seleccionada.strip().upper())

            self.dibujar_cuadricula()