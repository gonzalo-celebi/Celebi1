import ctypes
import os
import subprocess
import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QLabel, QStackedWidget,
                             QSizePolicy)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QEvent

# IMPORTAR TUS PESTAÑAS EXTERNAS
from dashboard import VistaDashboard
from horario import VistaHorario
from calendario import VistaCalendario
from todo_list import VistaToDo
import base_datos


def resource_path(relative_path):
    """Devuelve la ruta absoluta de un recurso compatible con PyInstaller --onefile."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def _iterar_rutas_recurso(nombres_relativos):
    rutas_vistas = set()
    candidatas = [resource_path(nombre) for nombre in nombres_relativos]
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


def cargar_icono_app():
    """Carga el icono de Celebi compatible con ejecución normal y PyInstaller --onefile."""
    for ruta in _iterar_rutas_recurso((
        "Celebi.ico",
        "Celebi.png",
        os.path.join("mobile_web", "celebi.png"),
    )):
        icono = QIcon(ruta)
        if not icono.isNull():
            return icono
    return QIcon()


def configurar_app_id_windows(app_id="gonzalo.celebi.app"):
    """Asigna el AppUserModelID en Windows para mostrar correctamente el icono en la barra de tareas."""
    if sys.platform != "win32":
        return False
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        return True
    except Exception:
        return False


def configurar_subprocess_sin_ventana():
    """Evita que llamadas a subprocess (como gcloud) abran consolas en Windows."""
    if sys.platform != "win32":
        return False
    create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if not create_no_window:
        return False
    if getattr(subprocess.Popen, "_celebi_no_window", False):
        return True

    _PopenOriginal = subprocess.Popen
    _banderas_exclusivas = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)

    class _PopenSinVentana(_PopenOriginal):
        _celebi_no_window = True

        def __init__(self, *args, **kwargs):
            if len(args) > 13:
                args_lista = list(args)
                banderas = args_lista[13] or 0
                if not (banderas & _banderas_exclusivas):
                    args_lista[13] = banderas | create_no_window
                args = tuple(args_lista)
            else:
                banderas = kwargs.get("creationflags", 0) or 0
                if not (banderas & _banderas_exclusivas):
                    kwargs["creationflags"] = banderas | create_no_window
            super().__init__(*args, **kwargs)

    subprocess.Popen = _PopenSinVentana
    return True


class CelebiApp(QMainWindow):
    def __init__(self):
        super().__init__()
        configurar_subprocess_sin_ventana()
        base_datos.inicializar_bd()

        self.setWindowTitle("Celebi")
        icono = cargar_icono_app()
        if not icono.isNull():
            self.setWindowIcon(icono)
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
        self.pantalla_dashboard = VistaDashboard(resource_path_fn=resource_path)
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


def main():
    configurar_subprocess_sin_ventana()
    configurar_app_id_windows()
    app = QApplication(sys.argv)
    icono = cargar_icono_app()
    if not icono.isNull():
        app.setWindowIcon(icono)
    app.setStyleSheet("QMainWindow { background-color: #1A1D1A; }")
    ventana = CelebiApp()
    ventana.mostrar_maximizado()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())