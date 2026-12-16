import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QLabel, QStackedWidget,
                             QSizePolicy)
from PyQt6.QtCore import Qt, QEvent

# IMPORTAR TUS PESTAÑAS EXTERNAS
from dashboard import VistaDashboard
from horario import VistaHorario
from calendario import VistaCalendario
from todo_list import VistaToDo
import base_datos


class CelebiApp(QMainWindow):
    def __init__(self):
        super().__init__()
        base_datos.inicializar_bd()

        self.setWindowTitle("Celebi")
        # Mantener el marco estándar del sistema operativo (sin modo sin bordes ni pantalla completa)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.FramelessWindowHint)
        self.setMinimumSize(820, 540)

        pantalla = QApplication.primaryScreen()
        if pantalla is not None:
            area_util = pantalla.availableGeometry()
            ancho = min(1100, max(820, int(area_util.width() * 0.85)))
            alto = min(700, max(540, int(area_util.height() * 0.85)))
            self.resize(ancho, alto)
            self.move(
                area_util.x() + max(0, (area_util.width() - ancho) // 2),
                area_util.y() + max(0, (area_util.height() - alto) // 2),
            )
        else:
            self.resize(1000, 650)

        widget_central = QWidget()
        self.setCentralWidget(widget_central)
        layout_principal = QVBoxLayout(widget_central)
        layout_principal.setContentsMargins(0, 0, 0, 0)
        layout_principal.setSpacing(0)

        # --- BARRA SUPERIOR ---
        barra_superior = QWidget()
        barra_superior.setFixedHeight(56)
        barra_superior.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        barra_superior.setStyleSheet("background-color: #242824; border-bottom: 1px solid #8BD468;")
        layout_barra = QHBoxLayout(barra_superior)
        layout_barra.setContentsMargins(10, 0, 16, 0)

        self.btn_menu = QPushButton("☰")
        self.btn_menu.setFixedSize(40, 40)
        self.btn_menu.setStyleSheet(
            "font-size: 24px; border: none; font-weight: bold; color: #8BD468; background: transparent;")
        self.btn_menu.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_menu.clicked.connect(self.alternar_menu)

        titulo = QLabel("Celebi")
        titulo.setStyleSheet("font-size: 20px; font-weight: bold; color: #E0E0E0; border: none;")

        layout_barra.addWidget(self.btn_menu)
        layout_barra.addWidget(titulo)
        layout_barra.addStretch()

        # --- ÁREA CENTRAL ---
        area_central = QWidget()
        layout_area_central = QHBoxLayout(area_central)
        layout_area_central.setContentsMargins(0, 0, 0, 0)
        layout_area_central.setSpacing(0)

        self.menu_lateral = QWidget()
        self.menu_lateral.setFixedWidth(200)
        self.menu_lateral.setStyleSheet("background-color: #242824; border-right: 1px solid #8BD468;")
        self.menu_lateral.hide()

        layout_menu = QVBoxLayout(self.menu_lateral)
        layout_menu.setContentsMargins(0, 20, 0, 0)

        self.btn_dashboard = QPushButton("Resumen (7 Días)")
        self.btn_horario = QPushButton("Horario de Clases")
        self.btn_calendario = QPushButton("Calendario")
        self.btn_todo = QPushButton("To-Do List")

        estilo_botones = """
            QPushButton { text-align: left; padding: 15px; font-size: 14px; border: none; color: #E0E0E0; background-color: transparent; }
            QPushButton:hover { background-color: #2D332D; color: #8BD468; border-left: 4px solid #8BD468; }
        """

        for btn in [self.btn_dashboard, self.btn_horario, self.btn_calendario, self.btn_todo]:
            btn.setStyleSheet(estilo_botones)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            layout_menu.addWidget(btn)

        layout_menu.addStretch()

        self.pantallas = QStackedWidget()
        self.pantallas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # INCRUSTAR LAS PESTAÑAS EXTERNAS
        self.pantalla_dashboard = VistaDashboard()
        self.pantalla_horario = VistaHorario()
        self.pantalla_calendario = VistaCalendario()
        self.pantalla_todo = VistaToDo()

        self.pantallas.addWidget(self.pantalla_dashboard)
        self.pantallas.addWidget(self.pantalla_horario)
        self.pantallas.addWidget(self.pantalla_calendario)
        self.pantallas.addWidget(self.pantalla_todo)

        self.btn_dashboard.clicked.connect(lambda: self.cambiar_pantalla(0))
        self.btn_horario.clicked.connect(lambda: self.cambiar_pantalla(1))
        self.btn_calendario.clicked.connect(lambda: self.cambiar_pantalla(2))
        self.btn_todo.clicked.connect(lambda: self.cambiar_pantalla(3))

        layout_area_central.addWidget(self.menu_lateral)
        layout_area_central.addWidget(self.pantallas, stretch=1)

        layout_principal.addWidget(barra_superior)
        layout_principal.addWidget(area_central, stretch=1)

        self.overlay = QPushButton(self.pantallas)
        self.overlay.setStyleSheet("background-color: transparent; border: none;")
        self.overlay.clicked.connect(self.ocultar_menu)
        self.overlay.hide()
        self.pantallas.installEventFilter(self)

    def mostrar_maximizado(self):
        """Maximiza respetando la barra de tareas del sistema (equivalente a zoomed)."""
        self.showMaximized()

    def eventFilter(self, obj, event):
        if obj is self.pantallas and event.type() == QEvent.Type.Resize and hasattr(self, 'overlay'):
            self.overlay.setGeometry(self.pantallas.rect())
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'overlay'):
            self.overlay.setGeometry(self.pantallas.rect())

    def alternar_menu(self):
        if self.menu_lateral.isVisible():
            self.ocultar_menu()
        else:
            self.menu_lateral.show()
            self.overlay.setGeometry(self.pantallas.rect())
            self.overlay.show()
            self.overlay.raise_()

    def ocultar_menu(self):
        self.menu_lateral.hide()
        self.overlay.hide()

    def cambiar_pantalla(self, indice):
        # Si cambiamos a la pestaña de inicio, actualizamos los datos en tiempo real
        if indice == 0:
            self.pantalla_dashboard.actualizar_resumen()
        self.pantallas.setCurrentIndex(indice)
        self.ocultar_menu()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet("QMainWindow { background-color: #1A1D1A; }")
    ventana = CelebiApp()
    ventana.mostrar_maximizado()
    sys.exit(app.exec())