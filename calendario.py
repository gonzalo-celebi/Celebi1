import base_datos
from datetime import date as dt_date
from PyQt6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel,
                             QCalendarWidget, QLineEdit, QComboBox, QPushButton,
                             QInputDialog, QCheckBox, QScrollArea, QSizePolicy)
from PyQt6.QtGui import QPainter, QColor, QTextCharFormat, QFont, QPen
from PyQt6.QtCore import Qt, QDate, QPointF, QRectF

COLORES_CATEGORIAS = {
    "Examen": QColor("#FF6B6B"),  # Rojo
    "Entrega": QColor("#4D96FF"),  # Azul
    "Prácticas": QColor("#FFD93D"),  # Amarillo
    "Fútbol": QColor("#FF9F43"),  # Naranja
    "Otro": QColor("#A3E487")  # Verde suave
}

ORDEN_CATEGORIAS = ["Examen", "Entrega", "Prácticas", "Fútbol", "Otro"]


class ItemEvento(QWidget):
    def __init__(self, id_ev, titulo, hora, categoria, color, vista_padre):
        super().__init__()
        self.id_ev = id_ev
        self.vista_padre = vista_padre

        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 4, 5, 4)

        lbl_punto = QLabel("●")
        lbl_punto.setStyleSheet(f"color: {color}; font-size: 18px; margin-right: 4px;")

        texto_hora = f"<b>[{hora}]</b> " if hora else ""
        lbl_texto = QLabel(f"{texto_hora}{titulo} <span style='color: #888888; font-size: 12px;'>({categoria})</span>")
        lbl_texto.setStyleSheet("font-size: 14px; color: #E0E0E0;")
        lbl_texto.setTextFormat(Qt.TextFormat.RichText)
        lbl_texto.setWordWrap(True)

        btn_borrar = QPushButton("🗑️")
        btn_borrar.setFixedSize(26, 26)
        btn_borrar.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_borrar.setToolTip("Eliminar evento")
        btn_borrar.setStyleSheet("""
            QPushButton {
                background-color: #242824;
                border: 1px solid #FF6B6B;
                border-radius: 4px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #3B2424;
            }
        """)
        btn_borrar.clicked.connect(self.eliminar)

        layout.addWidget(lbl_punto)
        layout.addWidget(lbl_texto, stretch=1)
        layout.addWidget(btn_borrar)

    def eliminar(self):
        base_datos.eliminar_evento(self.id_ev)
        self.vista_padre.actualizar_fecha_panel()


class CalendarioMarcadores(QCalendarWidget):
    def __init__(self):
        super().__init__()
        self.eventos_db = []
        self.categorias_activas = []
        self.eventos_por_fecha = {}

    def cargar_datos(self, eventos_db, categorias_activas):
        self.eventos_db = eventos_db
        self.categorias_activas = list(categorias_activas)
        activas_set = set(self.categorias_activas)

        agrupados = {}
        for fecha_str, cat in eventos_db:
            if cat in activas_set:
                agrupados.setdefault(fecha_str, []).append(cat)

        orden_mapa = {cat: idx for idx, cat in enumerate(ORDEN_CATEGORIAS)}
        for fecha_str, lista_cats in agrupados.items():
            lista_cats.sort(key=lambda c: (orden_mapa.get(c, len(ORDEN_CATEGORIAS)), c))

        self.eventos_por_fecha = agrupados
        self.updateCells()

    def obtener_categorias_dia(self, fecha_str):
        return list(self.eventos_por_fecha.get(fecha_str, []))

    def calcular_layout_puntos(self, rect, total_puntos):
        radio = max(2.5, min(4.2, min(rect.width(), rect.height()) * 0.045))
        if total_puntos <= 0:
            return radio, [], 0

        paso_x = (radio * 2.0) + max(3.0, radio)
        paso_y = (radio * 2.0) + max(3.0, radio * 0.9)
        margen_x = 6.0

        y_top = rect.top() + max(24.0, rect.height() * 0.36)
        y_bottom = max(y_top + (2.0 * radio), rect.bottom() - 5.0)

        ancho_disp = max(radio * 2.0, rect.width() - (2.0 * margen_x))
        alto_disp = max(radio * 2.0, y_bottom - y_top)

        max_por_fila = max(1, int((ancho_disp - (2.0 * radio)) // paso_x) + 1)
        max_filas = max(1, min(3, int((alto_disp - (2.0 * radio)) // paso_y) + 1))
        capacidad = max_por_fila * max_filas

        if total_puntos > capacidad:
            visibles = max(1, capacidad - 1)
            extra_ocultos = total_puntos - visibles
        else:
            visibles = total_puntos
            extra_ocultos = 0

        filas = []
        restantes = visibles
        while restantes > 0:
            en_fila = min(max_por_fila, restantes)
            filas.append(en_fila)
            restantes -= en_fila

        num_filas = len(filas)
        alto_bloque = (2.0 * radio) + ((num_filas - 1) * paso_y)
        y_inicio = y_top + max(0.0, (alto_disp - alto_bloque) / 2.0) + radio
        centro_x = rect.left() + (rect.width() / 2.0)

        posiciones = []
        for idx_fila, cantidad in enumerate(filas):
            slots_fila = cantidad + (1 if extra_ocultos > 0 and idx_fila == num_filas - 1 and max_por_fila > 1 else 0)
            ancho_fila = (slots_fila - 1) * paso_x
            x_inicio = centro_x - (ancho_fila / 2.0)
            cy = y_inicio + (idx_fila * paso_y)
            cy = max(rect.top() + radio, min(rect.bottom() - radio, cy))
            for col in range(cantidad):
                cx = x_inicio + (col * paso_x)
                cx = max(rect.left() + radio, min(rect.right() - radio, cx))
                posiciones.append((cx, cy))

        return radio, posiciones, extra_ocultos

    def paintCell(self, painter, rect, date):
        dia_sem = date.dayOfWeek()
        lunes_semana = date.addDays(-(dia_sem - 1))
        mes_activo = self.monthShown()

        # Comprobar si la semana contiene al menos un día del mes activo
        tiene_dias_del_mes = False
        for i in range(7):
            if lunes_semana.addDays(i).month() == mes_activo:
                tiene_dias_del_mes = True
                break

        # Si toda la semana es de otro mes, se camufla con el fondo del calendario (#1A1D1A)
        if not tiene_dias_del_mes:
            painter.fillRect(rect, QColor("#1A1D1A"))
            return

        painter.save()

        es_hoy = (date == QDate.currentDate())
        es_seleccionado = (date == self.selectedDate())

        # 1. Relleno de casillas
        if es_hoy:
            painter.fillRect(rect, QColor("#355E3B"))  # Verde bosque Hoy
            painter.setPen(QColor("#FFFFFF"))
        else:
            if date.dayOfWeek() in (6, 7):
                painter.fillRect(rect, QColor("#2A3A2A"))  # Fines de semana musgo
                painter.setPen(QColor("#A3E487"))
            else:
                painter.fillRect(rect, QColor("#1A1D1A"))  # Diario fondo base
                painter.setPen(QColor("#E0E0E0"))

        # 2. Cristal tintado para días colindantes
        if date.month() != mes_activo:
            painter.fillRect(rect, QColor(0, 0, 0, 80))
            if not es_hoy:
                painter.setPen(QColor("#666666"))

        # 3. Recuadro fosforito para la fecha seleccionada
        if es_seleccionado:
            pen_sel = QPen(QColor("#39FF14"), 2)
            painter.setPen(pen_sel)
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
            painter.setPen(QColor("#39FF14"))

        # 4. Número del día
        painter.drawText(rect.adjusted(0, 8, 0, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter,
                         str(date.day()))

        # 5. Puntos de eventos (múltiples eventos lado a lado sin colapsar duplicados)
        fecha_str = date.toString("yyyy-MM-dd")
        categorias_hoy = self.obtener_categorias_dia(fecha_str)

        if categorias_hoy:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            radio, posiciones, extra_ocultos = self.calcular_layout_puntos(rect, len(categorias_hoy))

            painter.setPen(Qt.PenStyle.NoPen)
            for (cx, cy), cat in zip(posiciones, categorias_hoy):
                color = COLORES_CATEGORIAS.get(cat, QColor("#8BD468"))
                painter.setBrush(color)
                painter.drawEllipse(QPointF(cx, cy), radio, radio)

            if extra_ocultos > 0 and posiciones:
                ultimo_x, ultimo_y = posiciones[-1]
                fuente_extra = painter.font()
                fuente_extra.setPointSize(7)
                fuente_extra.setBold(True)
                painter.setFont(fuente_extra)
                painter.setPen(QColor("#A3E487"))
                x_texto = ultimo_x + radio + 3.0
                ancho_texto = max(14.0, rect.right() - x_texto - 2.0)
                rect_extra = QRectF(x_texto, ultimo_y - radio - 3.0, ancho_texto, (radio * 2.0) + 6.0)
                painter.drawText(rect_extra, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                                 f"+{extra_ocultos}")

        painter.restore()


class VistaCalendario(QWidget):
    def __init__(self):
        super().__init__()
        layout_cal_principal = QHBoxLayout(self)
        layout_cal_principal.setContentsMargins(20, 20, 20, 20)
        layout_cal_principal.setSpacing(20)

        self.calendario = CalendarioMarcadores()
        self.calendario.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendario.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        formato_cabecera = QTextCharFormat()
        formato_cabecera.setForeground(QColor("#8BD468"))
        formato_cabecera.setFontWeight(QFont.Weight.Bold)
        self.calendario.setHeaderTextFormat(formato_cabecera)

        formato_finde = QTextCharFormat()
        formato_finde.setForeground(QColor("#FF9F43"))
        formato_finde.setFontWeight(QFont.Weight.Bold)
        self.calendario.setWeekdayTextFormat(Qt.DayOfWeek.Saturday, formato_finde)
        self.calendario.setWeekdayTextFormat(Qt.DayOfWeek.Sunday, formato_finde)

        self.calendario.setStyleSheet("""
            QCalendarWidget QWidget#qt_calendar_navigationbar { background-color: #242824; }
            QCalendarWidget QToolButton { color: #8BD468; font-size: 14px; font-weight: bold; background-color: transparent; }
            QCalendarWidget QToolButton:hover { background-color: #2D332D; }
            QCalendarWidget QTableView { background-color: #1A1D1A; border: none; }
            QHeaderView::section { background-color: #2A332A; font-weight: bold; border: none; border-bottom: 2px solid #1A1D1A; padding: 5px; }
            QCalendarWidget QMenu { background-color: #242824; color: #E0E0E0; }
            QCalendarWidget QSpinBox { background-color: #242824; color: #E0E0E0; }
        """)

        panel_eventos = QWidget()
        panel_eventos.setMinimumWidth(310)
        panel_eventos.setMaximumWidth(440)
        layout_eventos = QVBoxLayout(panel_eventos)

        self.lbl_fecha_seleccionada = QLabel("Selecciona un día")
        self.lbl_fecha_seleccionada.setStyleSheet("font-size: 20px; font-weight: bold; color: #8BD468;")

        self.btn_toggle_formulario = QPushButton("+ Añadir nuevo evento")
        self.btn_toggle_formulario.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_formulario.clicked.connect(self.alternar_formulario)
        self.alternar_formulario(forzar_cierre=True)

        self.contenedor_formulario = QWidget()
        layout_formulario = QVBoxLayout(self.contenedor_formulario)
        layout_formulario.setContentsMargins(0, 10, 0, 10)

        self.input_evento = QLineEdit()
        self.input_evento.setPlaceholderText("Título del evento...")
        self.input_evento.setStyleSheet(
            "padding: 10px; background-color: #242824; color: white; border: 1px solid #555; border-radius: 5px; font-size: 14px;")

        self.input_hora = QLineEdit()
        self.input_hora.setPlaceholderText("Hora (opcional, ej: 10:00)")
        self.input_hora.setStyleSheet(
            "padding: 10px; background-color: #242824; color: white; border: 1px solid #555; border-radius: 5px; font-size: 14px;")

        layout_categoria = QHBoxLayout()
        self.combo_categoria = QComboBox()
        self.combo_categoria.setStyleSheet(
            "padding: 10px; background-color: #242824; color: white; border: 1px solid #555; border-radius: 5px; font-size: 14px;")

        self.btn_nueva_cat = QPushButton("+")
        self.btn_nueva_cat.setFixedSize(40, 40)
        self.btn_nueva_cat.setStyleSheet(
            "background-color: #242824; color: #8BD468; border: 1px solid #555; border-radius: 5px; font-weight: bold; font-size: 18px;")
        self.btn_nueva_cat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_nueva_cat.clicked.connect(self.agregar_categoria)

        layout_categoria.addWidget(self.combo_categoria)
        layout_categoria.addWidget(self.btn_nueva_cat)

        self.btn_guardar_evento = QPushButton("Guardar Evento")
        self.btn_guardar_evento.setStyleSheet(
            "padding: 12px; background-color: #8BD468; color: black; font-weight: bold; font-size: 15px; border-radius: 5px;")
        self.btn_guardar_evento.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_guardar_evento.clicked.connect(self.guardar_nuevo_evento)

        layout_formulario.addWidget(self.input_evento)
        layout_formulario.addWidget(self.input_hora)
        layout_formulario.addLayout(layout_categoria)
        layout_formulario.addWidget(self.btn_guardar_evento)
        self.contenedor_formulario.hide()

        scroll_eventos = QScrollArea()
        scroll_eventos.setWidgetResizable(True)
        scroll_eventos.setStyleSheet("""
            QScrollArea { border: none; background-color: transparent; }
            QScrollArea > QWidget > QWidget { background: transparent; }
        """)

        self.contenedor_lista = QWidget()
        self.contenedor_lista.setStyleSheet("background-color: transparent;")
        self.layout_lista_eventos = QVBoxLayout(self.contenedor_lista)
        self.layout_lista_eventos.setContentsMargins(0, 0, 0, 0)
        self.layout_lista_eventos.setSpacing(6)
        self.layout_lista_eventos.addStretch()

        scroll_eventos.setWidget(self.contenedor_lista)

        self.lbl_filtros = QLabel("Filtros de Visibilidad:")
        self.lbl_filtros.setStyleSheet("color: #8BD468; font-weight: bold; margin-top: 15px; font-size: 14px;")

        self.layout_filtros = QVBoxLayout()
        self.checkboxes_filtros = []

        categorias_iniciales = list(ORDEN_CATEGORIAS)
        categorias_conocidas = set(categorias_iniciales)
        for cat in categorias_iniciales:
            self.combo_categoria.addItem(cat)
            self.crear_checkbox_filtro(cat)

        for _, cat_guardada in base_datos.obtener_todos_los_eventos():
            if cat_guardada and cat_guardada not in categorias_conocidas:
                categorias_conocidas.add(cat_guardada)
                self.combo_categoria.addItem(cat_guardada)
                self.crear_checkbox_filtro(cat_guardada)

        layout_eventos.addWidget(self.lbl_fecha_seleccionada)
        layout_eventos.addWidget(self.btn_toggle_formulario)
        layout_eventos.addWidget(self.contenedor_formulario)
        layout_eventos.addWidget(scroll_eventos, stretch=1)
        layout_eventos.addWidget(self.lbl_filtros)
        layout_eventos.addLayout(self.layout_filtros)

        layout_cal_principal.addWidget(self.calendario, stretch=3)
        layout_cal_principal.addWidget(panel_eventos, stretch=1)

        self.calendario.selectionChanged.connect(self.actualizar_fecha_panel)
        self.actualizar_fecha_panel()

    def alternar_formulario(self, forzar_cierre=False):
        if hasattr(self, 'contenedor_formulario') and self.contenedor_formulario.isVisible() and not forzar_cierre:
            self.contenedor_formulario.hide()
            self.btn_toggle_formulario.setText("+ Añadir nuevo evento")
            self.btn_toggle_formulario.setStyleSheet("""
                QPushButton { background-color: #242824; color: #8BD468; font-weight: bold; font-size: 14px; border: 1px solid #8BD468; border-radius: 5px; padding: 8px; }
                QPushButton:hover { background-color: #2D332D; }
            """)
        else:
            if hasattr(self, 'contenedor_formulario'):
                self.contenedor_formulario.show()
                self.btn_toggle_formulario.setText("− Cancelar")
                self.btn_toggle_formulario.setStyleSheet("""
                    QPushButton { background-color: #242824; color: #FF6B6B; font-weight: bold; font-size: 14px; border: 1px solid #FF6B6B; border-radius: 5px; padding: 8px; }
                    QPushButton:hover { background-color: #332D2D; }
                """)
            else:
                self.btn_toggle_formulario.setStyleSheet("""
                    QPushButton { background-color: #242824; color: #8BD468; font-weight: bold; font-size: 14px; border: 1px solid #8BD468; border-radius: 5px; padding: 8px; }
                    QPushButton:hover { background-color: #2D332D; }
                """)

    def crear_checkbox_filtro(self, categoria):
        fila = QWidget()
        layout_fila = QHBoxLayout(fila)
        layout_fila.setContentsMargins(0, 0, 0, 0)

        color = COLORES_CATEGORIAS.get(categoria, QColor("#8BD468")).name()

        lbl_punto = QLabel("●")
        lbl_punto.setStyleSheet(f"color: {color}; font-size: 16px; margin-right: 5px;")

        chk = QCheckBox(categoria)
        chk.setChecked(True)
        chk.setStyleSheet("color: #E0E0E0; font-size: 14px;")
        chk.setCursor(Qt.CursorShape.PointingHandCursor)
        chk.stateChanged.connect(self.actualizar_fecha_panel)

        layout_fila.addWidget(lbl_punto)
        layout_fila.addWidget(chk)
        layout_fila.addStretch()

        self.layout_filtros.addWidget(fila)
        self.checkboxes_filtros.append(chk)

    def agregar_categoria(self):
        nueva_cat, ok = QInputDialog.getText(self, "Nueva Categoría", "Nombre de la nueva categoría:")
        if ok and nueva_cat:
            nueva_cat = nueva_cat.strip()
            if not nueva_cat:
                return
            existentes = [self.combo_categoria.itemText(i) for i in range(self.combo_categoria.count())]
            if nueva_cat not in existentes:
                self.combo_categoria.addItem(nueva_cat)
                self.crear_checkbox_filtro(nueva_cat)
            self.combo_categoria.setCurrentText(nueva_cat)

    def guardar_nuevo_evento(self):
        titulo = self.input_evento.text().strip()
        if not titulo: return

        hora = self.input_hora.text().strip()
        categoria = self.combo_categoria.currentText()
        fecha_db = self.calendario.selectedDate().toString("yyyy-MM-dd")

        base_datos.guardar_evento(fecha_db, titulo, hora, categoria)

        self.input_evento.clear()
        self.input_hora.clear()
        self.alternar_formulario()
        self.actualizar_fecha_panel()

    def actualizar_fecha_panel(self):
        fecha_qt = self.calendario.selectedDate()
        meses = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio",
                 "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

        self.lbl_fecha_seleccionada.setText(f"{fecha_qt.day()} de {meses[fecha_qt.month()]}, {fecha_qt.year()}")

        categorias_activas = [chk.text() for chk in self.checkboxes_filtros if chk.isChecked()]

        todos_los_eventos = base_datos.obtener_todos_los_eventos()
        self.calendario.cargar_datos(todos_los_eventos, categorias_activas)

        while self.layout_lista_eventos.count() > 1:
            item = self.layout_lista_eventos.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        fecha_db = fecha_qt.toString("yyyy-MM-dd")
        eventos_hoy = base_datos.obtener_eventos_por_fecha(fecha_db)

        hay_visibles = False
        for id_ev, titulo, hora, categoria in eventos_hoy:
            if categoria in categorias_activas:
                hay_visibles = True
                color_hex = COLORES_CATEGORIAS.get(categoria, QColor("#8BD468")).name()
                fila = ItemEvento(id_ev, titulo, hora, categoria, color_hex, self)
                self.layout_lista_eventos.insertWidget(self.layout_lista_eventos.count() - 1, fila)

        if not hay_visibles:
            lbl_vacio = QLabel("No hay eventos visibles para este día.")
            lbl_vacio.setStyleSheet("color: #888888; font-size: 14px; margin-top: 10px;")
            self.layout_lista_eventos.insertWidget(0, lbl_vacio)