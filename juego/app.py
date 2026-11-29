"""NEXUS: el juego. Mundo, personajes y estructuras de datos, juntos.

Se corre con `python main.py`.

Aquí se unieron los dos prototipos que antes iban por separado. En una misma
partida conviven:

- el **mapa** con sus colisiones y una cámara por jugador (mundo.py,
  screens/partida.py),
- la **misión** de la nave (mision.py) con su tutorial, eventos y puertas,
- el **árbol de comportamiento** de los aliens (Estructuras/arbol_comportamiento.py),
- la red social **NEXUS** y su misión del infiltrado (infiltrado.py),
- el **árbol de logros** de la partida (logros.py),
- y el **árbol binario de habilidades** de cada rol
  (Estructuras/arbol_habilidades.py), que es lo que hace que subir de nivel
  cambie las opciones que el jugador ve, no solo un número.

La ronda dura unos minutos y termina en una pantalla de resultados. Cada
jugador juega en su mitad de la pantalla con sus propias teclas, incluidas las
de navegar paneles: la partida es local y los dos comparten teclado.
"""

import gc
import math
import os
import sys

import time

import pygame

from juego.config import DEFAULT_FPS
from juego.diagnostico import Diagnostico
from juego.transition_manager import TransitionManager

from juego.fuentes import construir_fuentes
from juego import idioma
from juego.ui_components import construir_botones

from juego.mundo import Mundo
from juego import salas as salas_mapa
from juego import salas_selladas
from juego import decoracion
from juego import feria
from juego import demo as demo_feria
from juego import ranking
from juego import sprites_objetos
from entidades.jugador import Jugador, TECLAS_POR_PUESTO, NOMBRE_CONTROLES, NOMBRE_ESQUEMA
from Movimiento.Personaje import Personaje, CONTROLES_WASD, CONTROLES_FLECHAS

from Estructuras.arbol_comportamiento import ArbolComportamiento

from entidades.alien import Alien
from entidades import acciones_rol
from entidades.minijuego_latidos import MinijuegoLatidos
from misiones.mision import Mision, Equipo
from juego.ambiente import Ambiente
from misiones.ia_nave import Narrador
from juego.mandos import (Mandos, tecla_virtual, PUESTOS_CON_MANDO, nombre_boton,
                          EVENTOS_ENTRADA, EVENTOS_CONEXION)
# Dónde se anotan los cuadros que fallaron (Game._fallo).
RUTA_ERRORES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Guardado", "errores.txt")
# El nombre del equipo para el ranking (en los resultados, juego/ranking.py):
# las letras se escriben (el unicode del evento) y estas teclas hacen lo
# demás. El mando llega como flechas, Enter y Esc (_tecla_mando).
TECLAS_INICIALES = {pygame.K_UP: "arriba", pygame.K_DOWN: "abajo",
                    pygame.K_LEFT: "izquierda", pygame.K_RIGHT: "derecha",
                    pygame.K_RETURN: "ok", pygame.K_KP_ENTER: "ok",
                    pygame.K_ESCAPE: "saltar", pygame.K_BACKSPACE: "borrar", pygame.K_DELETE: "borrar"}
# Lo que cuenta como "alguien tocó algo" (la demo de la feria, juego/demo.py).
# Los ejes de los sticks no: un mando con drift sacaría de la demo solo.
EVENTOS_SALIR_DEMO = (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN, pygame.JOYHATMOTION,
                      getattr(pygame, "CONTROLLERBUTTONDOWN", -1))
EVENTOS_ACTIVIDAD = EVENTOS_SALIR_DEMO + (pygame.MOUSEMOTION,)
from juego.tutorial import Tutorial
from juego.pausa import MenuPausa, mover_en_logros
from juego.admin import MenuAdmin, INVENCIBLE_MS
from juego.audio_manager import audio_manager
from misiones.infiltrado import CasoInfiltrado
from redes.nexus import RedNexus
from redes import celular
from entidades.npcs import GestorNPCs, Apariencia, sprites_prisionero
from juego import dificultad
from juego import navegacion
from juego import vision
from entidades.alien import sprites_de, ANCHO_HITBOX as ANCHO_HITBOX_ALIEN, ALTO_HITBOX as ALTO_HITBOX_ALIEN
from juego import presentacion_aliens
from juego import historial_logros
from juego import tareas
from data.tipos_alien import TIPO_POR_DEFECTO
from Estructuras.arbol_logros import ArbolLogros
from data.logros import ARBOL_LOGROS
from juego.presentacion_aliens import PresentacionAliens
from screens.presentacion_aliens import render_presentacion
from juego.dificultad import Dificultad
from entidades.cambiaformas import Cambiaformas, cuadros_transformacion
from misiones import sala_secreta
from entidades.sombra import Sombra
from data.npcs import NPCS_POR_PARTIDA
from misiones.logros import GestorLogros
from misiones.guardia import GuardiaYPlanta
from misiones.eventos import GestorEventos, crear_cajas
from misiones import puertas
from data.roles import ROLES, MINIMO_JUGADORES
from data.comportamiento_alien import ARBOL_ALIEN
from data.escondites import ANCHO_ENTRADA, ALTO_ENTRADA
from juego import objetos_mapa
from screens.menu import render_menu, OPCIONES_MENU
from screens.partida import (render_partida, calcular_viewports, render_terminales_encima, alto_evento,
                             pantalla_secundaria)
from juego import segunda_pantalla
from screens.seleccion import render_cantidad, render_roles, render_dificultad, render_controles, OPCIONES
from data.dificultad import DIFICULTADES, POR_DEFECTO as DIFICULTAD_POR_DEFECTO
from screens.arbol_alien import render_arbol_alien
from screens.grafo_vista import render_grafo_nexus, render_grafo_nave
from screens.panel_habilidades import precargar_iconos
from screens.resultados import render_resultados, opciones_resultados
from screens.ayuda import render_ayuda
from screens.creditos import render_creditos, reiniciar_scroll
from screens.pausa import render_pausa
from screens.admin import render_admin
from screens.logros import render_aviso_logro, render_arbol_logros
from screens import logros as dibujo_logros
from juego import efectos, luces
from screens import celular as dibujo_celular


ANCHO_VENTANA, ALTO_VENTANA = 960, 600
RES_PARTIDA_MAX = (1280, 720)     # la partida con 3-4 jugadores o dos pantallas (Game._lienzo_reducido)

# El mapa ya no se fija aquí: lo dice Hitboxes/mapa_activo.json, que se cambia
# desde el editor de mapa (Editores/editor_mapa.py, tecla M).
DURACION_RONDA_S = 300  # cinco minutos, como pide el diseño

# Tutorial de 30 s al empezar (tutorial.py), en todas las dificultades. Solo en mapas con misión.
TUTORIAL_ACTIVO = True

# Teclas que suenan en los menús (menú, cantidad, roles y pausa).
TECLAS_MOVER_MENU = {pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_w, pygame.K_s}
TECLAS_OK_MENU = {pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_e}
VOLUMEN_MENU_MOVER = 0.5    # (los mismos de los otros menús)
VOLUMEN_MENU_OK = 0.6
# La música del menú suena fuera de la partida, salvo en los resultados (ahí
# van la victoria / derrota). Al entrar a la partida se apaga de a poco y entra
# la de la nave (musica_calma).
VOLUMEN_MUSICA_MENU = 0.35
SIN_MUSICA_MENU = {"resultados", "intro"}

# Lo que cuesta que te atrape un alien.
PUNTOS_POR_SER_ATRAPADO = 10

# Lo más que puede avanzar el juego en un cuadro. Si el bucle se traba (F9
# abriendo la otra ventana, arrastrar la ventana en Windows, la laptop que se
# suspende), el siguiente tick trae segundos enteros: sin este tope todo lo que
# va con `dt` (el minijuego del escondite, sustos, celdas, eventos, director)
# saltaba esos segundos de golpe.
DT_MAXIMO_MS = 100

# Controles de movimiento de cada puesto. Los puestos 3 y 4 van sin controles a
# propósito: se dibujan en el mapa y se animan, pero no caminan, porque les toca
# mando y eso todavía no está hecho.
def _controles_mando(puesto):
    return {d: (tecla_virtual(puesto, d),) for d in ("arriba", "abajo", "izquierda", "derecha")}


CONTROLES_POR_PUESTO = [CONTROLES_WASD, CONTROLES_FLECHAS,
                        _controles_mando(2), _controles_mando(3)]


def botones_menu(ancho, alto):
    """Los botones del menú van a la derecha, debajo del título NEXUS del
    fondo, para no tapar a los cuatro personajes ni el planeta."""
    chica = alto < 700          # (en ventana, 960x600: más juntos para que quepan)
    # (con "Ranking" son 8: un poco más bajos y más abajo, para no tapar el
    # lema que va debajo del logo)
    return construir_botones(OPCIONES_MENU, ancho, alto,
                             centro_x=ancho * 0.765, centro_y=alto * (0.64 if chica else 0.618),
                             ancho=min(380, int(ancho * 0.26)), alto=36 if chica else 44,
                             separacion=6 if chica else 10)


def _nombre(tecla):
    """Nombre corto de una tecla, para las pistas de la selección de rol."""
    nombres = {
        pygame.K_w: "W", pygame.K_s: "S", pygame.K_e: "E",
        pygame.K_UP: "ARRIBA", pygame.K_DOWN: "ABAJO", pygame.K_RETURN: "ENTER",
        pygame.K_i: "I", pygame.K_k: "K", pygame.K_o: "O",
        pygame.K_t: "T", pygame.K_g: "G", pygame.K_y: "Y",
    }
    return nombres.get(tecla, "?")


def mover_en_mosaico(filas, cursor, dfila, dcol):
    """Mueve el cursor en un mosaico (`filas`: listas de índices de opciones,
    cada fila puede tener distinta cantidad). Izquierda/derecha dan la vuelta
    en la fila; arriba/abajo pasan a la fila de al lado, a la columna más
    parecida (en proporción), y también dan la vuelta."""
    for f, fila in enumerate(filas):
        if cursor in fila:
            c = fila.index(cursor)
            break
    else:
        return filas[0][0] if filas and filas[0] else 0
    if dcol:
        return fila[(c + dcol) % len(fila)]
    nueva = filas[(f + dfila) % len(filas)]
    relativo = (c + 0.5) / len(fila)
    return nueva[min(len(nueva) - 1, int(relativo * len(nueva)))]



def _olvidar_partida_anterior():
    """Las cachés del dibujo que van por objeto de la partida (los cuadros de
    los personajes, cada jugador): con cada partida nueva se cargan otros, y
    las cachés seguían guardando los de todas las anteriores (y con ellos, sus
    imágenes). El ensayo de la feria (pruebas/ensayo_feria.py) lo encontró:
    ~35 MB más por partida (los contornos de 208 cuadros, los mapas de luz del
    tamaño de la vista de cada jugador...), en una feria de 100 partidas se
    acababa la memoria. Ahora, al empezar cada una, se sueltan."""
    from juego import efectos as _efectos, cache_dibujo, vision, oscuridad, luces as _luces
    from screens import flechas, foto, tutorial as dibujo_tutorial
    for cache in (_efectos._contornos, cache_dibujo._recortes, vision._recientes, vision._de_dueño,
                  oscuridad._ultimo, oscuridad._luz_vista, flechas._rutas, _luces._filtrados):
        cache.clear()
    foto.olvidar()
    dibujo_tutorial.olvidar()


def _ordenar_memoria():
    """Recoge la basura de una vez y "congela" lo que queda (mapa, sprites,
    árboles, sonidos...) para que el recolector de Python no lo vuelva a
    revisar durante la partida.

    El recolector de ciclos, cada tanto, revisa TODOS los objetos vivos (~74
    mil al empezar una partida). Esa revisión completa frenaba un cuadro
    entero (~30 ms en la nube, más en una laptop): un tirón cada minuto o
    dos sin nada en pantalla que lo explicara. Congelados, revisa solo lo
    nuevo (~1-2 ms). Se descongela primero para que lo de la partida
    anterior sí se pueda recoger. Se llama al terminar de cargar (todavía en
    la pantalla de carga, donde una pausa no se nota).
    """
    gc.unfreeze()
    gc.collect()
    gc.freeze()

class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("NEXUS")
        self.pantalla_completa = True
        self.screen = self._crear_ventana()
        self.ancho, self.alto = self.screen.get_size()
        # Modo dos pantallas (juego/segunda_pantalla.py): si hay otra pantalla
        # conectada (Windows en "Extender"), J3 y J4 juegan en ella. F9 lo
        # apaga y lo prende.
        self.segunda = None
        self.dos_pantallas = True
        self._abrir_segunda()
        # La partida con 3-4 jugadores o dos pantallas, más chica y agrandada
        # (_lienzo_reducido; reducir_partida = False para dibujar a tamaño completo).
        self.reducir_partida = True
        self._lienzo = None
        self._pantalla_real = None
        self.clock = pygame.time.Clock()

        idioma.cargar_preferencia()          # Guardado/opciones.json (español si no hay)
        efectos.cargar_preferencia()         # y si los efectos visuales van prendidos
        feria.cargar_preferencia()           # y el modo feria (Menú > Opciones)
        self.fuentes = construir_fuentes()
        self.font = self.fuentes["subtitle"]
        self.small_font = self.fuentes["small"]

        self.transitions = TransitionManager()
        self.current_screen = "menu"
        self.menu_buttons = botones_menu(self.ancho, self.alto)
        self.menu_selected = 0
        self.pantalla_anterior = "partida"

        self.mundo = None
        self.jugadores = []
        # Pasos previos a la partida.
        self.cantidad_jugadores = MINIMO_JUGADORES
        self.cantidad_seleccionada = 0   # índice en screens.seleccion.OPCIONES
        self.dificultad_seleccionada = 0  # índice en data/dificultad.DIFICULTADES
        self.seleccion_roles = []
        self.esquemas = []          # el control de cada jugador (abrir_controles)
        self.zonas = []          # zonas del mapa ya convertidas a píxeles
        self.mostrar_hitboxes = False
        # F3: FPS y cuánto tarda cada cuadro (para encontrar tirones).
        self.mostrar_fps = False
        self._tiempos_cuadro = [0.0, 0.0]     # actualizar, dibujar (ms, suavizado)
        # Con F3 además se perfila cada cuadro y los tirones se anotan en
        # Guardado/tirones.txt con su causa (juego/diagnostico.py).
        self.diagnostico = Diagnostico()
        self.cazar_tirones = False   # el segundo toque de F3
        self.aliens = []
        self.escondites = []
        self.objetos = None   # lo que está puesto en el mapa (objetos_mapa.py)
        self.mision = None    # fases, celdas y consumibles (mision.py)
        self.tutorial = None  # los primeros 30 s (tutorial.py)
        self.carga = None     # mientras se arma la partida (empezar_carga)
        # La carga ya terminada, mientras se ve el fundido a la partida: sin
        # esto, esos últimos cuadros se dibujaban sin los personajes elegidos
        # (salía el Tecnomante, el de por defecto).
        self.carga_final = None
        self.eventos = None   # apagón, alarma, compuertas (eventos.py)
        self.infiltrado = None  # misión secundaria del infiltrado de NEXUS (infiltrado.py)
        self.nexus = None       # la red social del celular (nexus.py)
        self.npcs = None        # los prisioneros que caminan (npcs.py)
        self.dificultad = None  # dificultad.Dificultad; None = números base (pruebas)
        self.tiempo_jugado_ms = 0  # cronómetro de la partida (no hay límite)
        self.cambiaformas = None  # el alien que se disfraza de ellos (cambiaformas.py)
        self.guardia_planta = None  # el Guardia de la Bahía y la planta (misiones/guardia.py)
        self.sala_secreta = None    # la sala oculta de los niños (misiones/sala_secreta.py)
        self.intro = None           # la cinemática de apertura (screens/cinematica.py)
        self.muebles = []       # la decoración del mapa (juego/decoracion.py)
        self.sombra = None        # el alien de los apagones (sombra.py); en self.aliens solo a oscuras
        self._apagon_ms = 0
        self.logros = None      # árbol de logros de la partida (logros.py)
        # Fácil: la ventana que presenta a cada tipo de alien la primera vez
        # que se ve (presentacion_aliens.py). None en las demás dificultades.
        self.presentacion = None
        # Menú > Logros (abrir_catalogo_logros).
        self.catalogo_logros, self.catalogo_nodo, self.catalogo_veces = None, None, {}
        self.catalogo_rects = {}
        self.puertas_dobles, self.compuertas = [], []   # puertas.py
        self.pausa = None     # MenuPausa mientras está abierto (Esc en la partida)
        self.opciones_menu = None   # Menú > Opciones (otro MenuPausa, solo opciones)
        self.admin = None     # MenuAdmin mientras está abierto (F1 en la partida: juego/admin.py)
        self.admin_usado = False        # (esa partida no anota logros en el historial)
        self.admin_invencible = False
        # Tareas con minijuego (juego/tareas.py) en vez de mantener la tecla.
        # En red el servidor lo apaga (todavía es mantener la tecla).
        self.minijuegos = True
        self._reiniciar_resultados()
        self.oscuridad = True # Pausa > Opciones la apaga (para probar o para quien la necesite)
        self.mandos = Mandos()  # controles de Xbox para los jugadores 3 y 4
        self.equipo = Equipo()
        self._nuevo_ambiente()
        # Lo de las habilidades de los roles (acciones_rol.py).
        self.terminales, self.paneles, self.piezas = [], [], []
        self.trampas, self.senales = [], []
        self.arbol_alien = None
        self.mostrar_arbol_alien = False
        self.vista_grafo = None      # None, "nexus" o "nave" (screens/grafo_vista.py)
        self.alien_en_vista = 0      # cuál alien muestra la vista del árbol
        self.credit_scroll = reiniciar_scroll()

        # Cuenta regresiva: solo en un mapa sin misión (el modo viejo, por
        # tiempo). Con misión es None: no se pierde por tiempo.
        self.tiempo_restante_ms = None

        # La feria: la pantalla de atracción (juego/demo.py: el menú quieto un
        # rato -> el juego se juega solo), las iniciales del ranking en los
        # resultados (juego/ranking.py) y lo que la blinda (_cuadro).
        self.modo_feria = False          # esta partida va en modo feria (juego/feria.py)
        self.demo = None
        self.demo_permitida = os.environ.get("SDL_VIDEODRIVER") != "dummy"
        self._menu_quieto_ms = 0
        self.iniciales = None            # ranking.Iniciales en los resultados
        self.ranking_entradas = []       # lo que muestra la pantalla del ranking
        self.ranking_resaltar = None
        self.aviso_menu = None           # (texto, hasta qué tick) encima del menú
        self._errores = []               # cuándo fallaron los últimos cuadros
        self._f12 = 0                    # F12 dos veces seguidas: de vuelta al menú

        self.running = True

    # -- Ventana ---------------------------------------------------------------

    @staticmethod
    def _tamano_escritorio():
        try:
            tamanos = pygame.display.get_desktop_sizes()
            if tamanos:
                return tamanos[0]
        except (AttributeError, pygame.error):
            pass
        info = pygame.display.Info()
        return info.current_w, info.current_h

    def _crear_ventana(self):
        """Pantalla completa sin bordes, o ventana normal si se alterna con F11.

        Se usa NOFRAME y no pygame.FULLSCREEN a propósito: la pantalla completa
        exclusiva cambia el modo de video del monitor y Windows reacomoda las
        ventanas de las demás aplicaciones, dejándolas descolocadas al salir.
        """
        if self.pantalla_completa:
            return pygame.display.set_mode(self._tamano_escritorio(), pygame.NOFRAME)
        return pygame.display.set_mode((ANCHO_VENTANA, ALTO_VENTANA))

    # -- Resolución reducida en la partida --------------------------------------

    def _lienzo_reducido(self):
        """¿La partida se dibuja más chica y se agranda? Con 3 o 4 jugadores, o
        con la otra pantalla prendida, la pantalla principal se dibuja a lo sumo
        a RES_PARTIDA_MAX y se agranda al mostrarla (Diego, nov 26: tirones con
        pantallas divididas y 4 jugadores). Dibujar es casi todo copiar
        píxeles; a 1280x720 son 2.25 veces menos que a 1920x1080 y agrandar
        cuesta mucho menos que eso. En los menús, la intro y los resultados,
        tamaño completo."""
        if self.current_screen != "partida" or not self.reducir_partida:
            return None
        if len(self.jugadores) < 3 and self.segunda is None:
            return None
        real = self._pantalla_real or self.screen
        w, h = real.get_size()
        k = min(1.0, RES_PARTIDA_MAX[0] / w, RES_PARTIDA_MAX[1] / h)
        if k > 0.8:
            # (a 1366x768 y así, achicar un poquito no ahorra casi nada y
            # agrandar de a 1.07 deja los píxeles disparejos)
            return None
        tam = (max(1, int(w * k)), max(1, int(h * k)))
        if self._lienzo is None or self._lienzo.get_size() != tam:
            self._lienzo = pygame.Surface(tam).convert()
        return self._lienzo

    def _usar_lienzo(self, lienzo):
        """Dibujar en `lienzo` (o, con None, en la pantalla de verdad)."""
        if lienzo is None:
            if self._pantalla_real is not None:
                self.screen, self._pantalla_real = self._pantalla_real, None
                self._aplicar_tamano()
            return
        if self._pantalla_real is None:
            self._pantalla_real = self.screen
        if self.screen is not lienzo:
            self.screen = lienzo
            self._aplicar_tamano()

    def _presentar_lienzo(self):
        """El lienzo chico, agrandado a la pantalla (sin suavizar: es pixel art
        y suavizar costaba ~4 veces más)."""
        if self._pantalla_real is not None:
            pygame.transform.scale(self.screen, self._pantalla_real.get_size(), self._pantalla_real)

    def _a_lienzo(self, pos):
        """Un punto del mouse en la pantalla de verdad, en el lienzo chico."""
        if self._pantalla_real is None:
            return pos
        rw, rh = self._pantalla_real.get_size()
        lw, lh = self.screen.get_size()
        return (int(pos[0] * lw / rw), int(pos[1] * lh / rh))

    # -- Segunda pantalla -------------------------------------------------------

    def _abrir_segunda(self):
        if self.segunda is not None or not self.dos_pantallas:
            return
        if len(segunda_pantalla.pantallas()) < 2:
            return
        try:
            self.segunda = segunda_pantalla.SegundaPantalla(1)
            print(f"[PANTALLAS] segunda pantalla de {self.segunda.ancho}x{self.segunda.alto}")
        except Exception as error:         # (pygame sin ventanas extra, etc.)
            print(f"[PANTALLAS] no se pudo abrir la segunda pantalla: {error}")
            self.segunda = None

    def _cerrar_segunda(self):
        if self.segunda is not None:
            self.segunda.cerrar()
            self.segunda = None

    def alternar_dos_pantallas(self):
        """F9: J3 y J4 en la otra pantalla, o todos en esta."""
        self.dos_pantallas = not self.dos_pantallas
        if self.dos_pantallas:
            self._abrir_segunda()
            if self.segunda is None:
                self.dos_pantallas = False
        else:
            self._cerrar_segunda()
        print(f"[PANTALLAS] dos pantallas: {'sí' if self.segunda is not None else 'no'}")

    def _reparto_pantallas(self):
        """(vistas de la pantalla principal, vistas de la segunda). Con 3 o 4
        jugadores y otra pantalla, J1 y J2 aquí y el resto allá; si no, todos
        aquí."""
        if self.segunda is not None and len(self.jugadores) >= 3:
            return list(self.jugadores[:2]), list(self.jugadores[2:])
        return list(self.jugadores), []

    def vista_de(self, jugador):
        """El rect de la vista de `jugador`, en la pantalla donde esté."""
        principal, segunda = self._reparto_pantallas()
        if jugador in principal:
            return calcular_viewports(self.ancho, self.alto, len(principal))[principal.index(jugador)]
        if jugador in segunda:
            with pantalla_secundaria():
                return calcular_viewports(self.segunda.ancho, self.segunda.alto,
                                          len(segunda))[segunda.index(jugador)]
        return None

    def _dibujar_partida_en(self, screen, dueños, extras):
        """Las vistas de `dueños` en `screen`, con su barra, cartel de la IA,
        terminales NEXUS y la presentación de aliens."""
        render_partida(screen, self.mundo, self.jugadores, self.zonas,
                       None if self.tiempo_restante_ms is None else self.tiempo_restante_ms / 1000.0,
                       self.mostrar_hitboxes,
                       [a for a in self.aliens if not getattr(a, "oculta", False)],
                       self.escondites, extras, dueños=dueños)
        # El cartel de la IA va con lo global: debajo de la barra de
        # confianza y del aviso del evento (o en el panel del equipo).
        centro_x, arriba, ancho_max = dibujo_celular.columna_avisos(screen, len(dueños), self.nexus)
        arriba += alto_evento(self.eventos, ancho_max)
        # La alarma de la sala oculta (el contador de la votación), y la IA debajo.
        from screens import sala_secreta as dibujo_sala
        caja = dibujo_sala.render_alarma(screen, self.sala_secreta, centro_x, arriba, ancho_max)
        if caja is not None:
            arriba = caja.bottom + 40
        self.narrador.dibujar(screen, centro_x, arriba, ancho_max)
        render_terminales_encima(screen, self.jugadores, dueños)
        if self.pausa is None and self.presentacion is not None and self.presentacion.abierta:
            render_presentacion(screen, self, dueños)

    def _dibujar_segunda(self):
        """La otra pantalla: en partida, las vistas de J3 (y J4); si no (menús,
        resultados, o jugando de a 2), lo mismo que la principal."""
        if self.segunda is None:
            return
        principal, segunda = self._reparto_pantallas()
        tela = self.segunda.surface
        if self.current_screen == "partida" and segunda and self.mundo is not None:
            with pantalla_secundaria():
                self._dibujar_partida_en(tela, segunda, self._extras_segunda)
            if self.pausa is not None:
                velo = pygame.Surface(tela.get_size(), pygame.SRCALPHA)
                velo.fill((8, 8, 16, 170))
                tela.blit(velo, (0, 0))
                texto = self.font.render("PAUSA", True, (240, 242, 252))
                tela.blit(texto, texto.get_rect(center=tela.get_rect().center))
            self.transitions.draw(tela)
        else:
            self.segunda.espejo(self.screen)

    def _aplicar_tamano(self):
        self.ancho, self.alto = self.screen.get_size()
        self.menu_buttons = botones_menu(self.ancho, self.alto)
        self.menu_selected = min(self.menu_selected, len(self.menu_buttons) - 1)

    def alternar_pantalla_completa(self):
        self.pantalla_completa = not self.pantalla_completa
        self._pantalla_real = None
        self.screen = self._crear_ventana()
        self._aplicar_tamano()

    # -- Estructuras de datos ---------------------------------------------------

    # -- Partida ----------------------------------------------------------------

    # -- Paso 1: cuántos juegan --------------------------------------------------

    def abrir_cantidad(self):
        self.cantidad_seleccionada = 0
        self.transitions.request(self, "cantidad")

    def confirmar_cantidad(self):
        self.cantidad_jugadores = OPCIONES[self.cantidad_seleccionada]
        self.abrir_seleccion_roles(ir=False)
        self.abrir_dificultad()

    # -- Paso 1.5: la dificultad (dificultad.py) -----------------------------------

    def abrir_dificultad(self):
        claves = [d["clave"] for d in DIFICULTADES]
        actual = self.dificultad.clave if self.dificultad is not None else DIFICULTAD_POR_DEFECTO
        self.dificultad_seleccionada = claves.index(actual)
        self.transitions.request(self, "dificultad")

    def confirmar_dificultad(self):
        self.dificultad = Dificultad(DIFICULTADES[self.dificultad_seleccionada]["clave"])
        self.abrir_controles()

    # -- Paso 1.7: con qué control juega cada uno ------------------------------------

    def abrir_controles(self):
        """Cada jugador escoge su control (WASD, flechas, mando 1 o 2)
        presionando su botón de aceptar: el primero que lo presiona es el
        jugador 1, el siguiente el 2... Dos no pueden tener el mismo (un
        control ya tomado no hace nada). Si no hay mandos conectados no hay
        nada que escoger: cada uno juega con el de su puesto, como siempre."""
        n = self.cantidad_jugadores
        self.esquemas = list(range(n))
        if not self.mandos.por_puesto:
            self.abrir_seleccion_roles()
            return
        self.esquemas = [None] * n
        self.transitions.request(self, "controles")

    def esquemas_libres(self):
        """Los esquemas que se pueden escoger: WASD, flechas y los mandos conectados."""
        return [e for e in range(len(NOMBRE_ESQUEMA))
                if e not in PUESTOS_CON_MANDO or self.mandos.hay_mando(e)]

    def tomar_esquema(self, esquema):
        """Alguien presionó aceptar en `esquema`: si ya era de alguien, lo
        suelta (por si se equivocó); si no, se lo da al primer jugador sin
        control. Con todos listos, a escoger rol."""
        if self.transitions.active or esquema not in self.esquemas_libres():
            return
        if esquema in self.esquemas:
            self.esquemas[self.esquemas.index(esquema)] = None
            self.sonar("menu_mover", 0.5)
            return
        if None not in self.esquemas:
            return
        self.esquemas[self.esquemas.index(None)] = esquema
        self.sonar("menu_ok", 0.6)
        if None not in self.esquemas:
            self.abrir_seleccion_roles()

    def _tecla_en_controles(self, key):
        if key == pygame.K_ESCAPE:
            self.abrir_dificultad()
            return
        for esquema in (0, 1):
            if key in TECLAS_POR_PUESTO[esquema]["interactuar"]:
                self.tomar_esquema(esquema)
                return

    # -- Paso 2: qué rol juega cada uno ------------------------------------------

    def abrir_seleccion_roles(self, ir=True):
        """Prepara el estado de la selección, uno por jugador (y, si `ir`, pasa
        a esa pantalla)."""
        self.seleccion_roles = []
        esquemas = getattr(self, "esquemas", None)
        if not esquemas or len(esquemas) != self.cantidad_jugadores or None in esquemas:
            self.esquemas = esquemas = list(range(self.cantidad_jugadores))
        for puesto in range(self.cantidad_jugadores):
            esquema = esquemas[puesto]
            teclas = TECLAS_POR_PUESTO[esquema]
            self.seleccion_roles.append({
                "cursor": puesto % len(ROLES),
                "listo": False,
                "rol": None,
                "esquema": esquema,
                "controles": (f"Mando {esquema - 1}" if self.mandos.hay_mando(esquema)
                              else NOMBRE_CONTROLES[esquema]),
                # "Flechas" en vez de "ARRIBA/ABAJO": más corto y es como la
                # gente llama a esas teclas.
                "tecla_mover": ("Stick" if self.mandos.hay_mando(esquema)
                                else "Flechas" if pygame.K_UP in teclas["arriba"]
                                else f"{_nombre(teclas['arriba'][0])}/{_nombre(teclas['abajo'][0])}"),
                "tecla_ok": (nombre_boton("interactuar", self.mandos.tipo(esquema))
                             if self.mandos.hay_mando(esquema) else _nombre(teclas["interactuar"][0])),
            })
        if ir:
            self.transitions.request(self, "roles")

    def _tecla_en_seleccion(self, key):
        """Reparte la tecla entre los jugadores que están escogiendo rol."""
        for puesto, estado in enumerate(self.seleccion_roles):
            teclas = TECLAS_POR_PUESTO[estado.get("esquema", puesto)]
            if key in teclas["interactuar"]:
                self._confirmar_rol(puesto, estado)
                return
            if estado["listo"]:
                continue
            if key in teclas["arriba"]:
                estado["cursor"] = (estado["cursor"] - 1) % len(ROLES)
                return
            if key in teclas["abajo"]:
                estado["cursor"] = (estado["cursor"] + 1) % len(ROLES)
                return

    def _confirmar_rol(self, puesto, estado):
        if estado["listo"]:
            # Volver a pulsar deshace la elección, por si se equivocó.
            estado["listo"] = False
            estado["rol"] = None
            return
        elegido = ROLES[estado["cursor"]]["nombre"]
        if any(otro["listo"] and otro["rol"] == elegido
               for i, otro in enumerate(self.seleccion_roles) if i != puesto):
            return  # ese rol ya lo tomaron
        estado["listo"] = True
        estado["rol"] = elegido
        if all(e["listo"] for e in self.seleccion_roles):
            self.empezar_carga()

    # -- Paso 3: la partida ------------------------------------------------------

    # -- La pantalla de carga (screens/carga.py) ----------------------------------

    MIN_CARGA_MS = 2000     # aunque cargue antes, la animación dura al menos esto

    def empezar_carga(self):
        """Pasa a la pantalla de carga y arma la partida en otro hilo, para que
        la animación siga corriendo mientras tanto (antes la pantalla se
        quedaba congelada ~1 s). Sin ventana (las pruebas) carga de una."""
        if os.environ.get("SDL_VIDEODRIVER") == "dummy":
            self.iniciar_partida()
            return
        if self.carga is not None:
            return
        import random
        import threading
        from data.consejos_carga import CONSEJOS
        from screens import carga as pantalla_carga
        roles = [e["rol"] for e in self.seleccion_roles[:self.cantidad_jugadores] if e.get("rol")]
        pantalla_carga.precargar(self.alto, roles)
        self.carga = {"ms": 0, "listo": False, "error": None,
                      "consejo": random.choice(CONSEJOS), "roles": roles}

        carga = self.carga

        def cargar():
            try:
                self._preparar_partida()
            except Exception as error:          # se relanza en el hilo principal
                carga["error"] = error
            carga["listo"] = True

        # Si una carga anterior se abandonó (salir de la demo, F12, un error),
        # su hilo puede seguir armando cosas: que termine antes de empezar otra.
        anterior = getattr(self, "_hilo_carga", None)
        if anterior is not None and anterior.is_alive():
            anterior.join(15)
        if self.demo is None:
            # La cinemática de la historia va al empezar cada partida (Diego,
            # nov 24): mientras se ve, la partida se arma en el otro hilo.
            # Cualquier tecla la salta; al terminar se pasa directo a jugar
            # (o a la pantalla de carga, si todavía no está lista).
            from screens.cinematica import Cinematica
            self.intro = Cinematica(sonar=self.sonar)
            self._intro_antes_de_partida = True
            self.transitions.request(self, "intro")
        else:
            self.transitions.request(self, "cargando")
        self._hilo_carga = threading.Thread(target=cargar, daemon=True)
        self._hilo_carga.start()

    def _actualizar_carga(self, dt):
        carga = self.carga
        if carga is None and self.carga_final is not None and self.current_screen == "cargando":
            self.carga_final["ms"] += dt         # que la animación siga durante el fundido
        if carga is None or self.current_screen != "cargando":
            return
        carga["ms"] += dt
        if carga["error"] is not None:
            self.carga = None
            raise carga["error"]
        if carga["listo"] and carga["ms"] >= self.MIN_CARGA_MS and self.transitions.is_idle():
            self.carga, self.carga_final = None, carga
            # Si un mando se conectó o desconectó mientras el otro hilo creaba
            # a los jugadores, alguno pudo quedar con el dato viejo.
            self._sincronizar_mandos()
            self.transitions.request(self, "partida", estilo="glitch")

    def _progreso_carga(self):
        """La barra va por tiempo (la carga no avisa cuánto le falta): llega
        al 90 % a los MIN_CARGA_MS y se completa cuando de verdad terminó."""
        carga = self.carga
        if carga is None:
            return 1.0
        por_tiempo = 0.9 * min(1.0, carga["ms"] / self.MIN_CARGA_MS)
        return 1.0 if carga["listo"] and carga["ms"] >= self.MIN_CARGA_MS else por_tiempo

    def iniciar_partida(self):
        """Arma la partida de una (sin pantalla de carga) y pasa a jugar."""
        self._preparar_partida()
        self.transitions.request(self, "partida", estilo="glitch")

    def _preparar_partida(self):
        """Carga el mapa, arma los árboles y crea a los jugadores."""
        _olvidar_partida_anterior()
        # Los minijuegos que alguien dejó a medias (juego/tareas.py): al volver
        # a la misma tarea siguen como estaban. Cada partida empieza sin ninguno.
        self.minis_guardados = {}
        # (lo que diga Menú > Opciones al empezar; en red lo dice quien creó la
        # partida: el servidor y el espejo del cliente lo fuerzan)
        forzado = getattr(self, "modo_feria_forzado", None)
        self.modo_feria = feria.ACTIVO if forzado is None else bool(forzado)
        self.pausa = None
        self.admin = None
        self.admin_usado = self.admin_invencible = False
        if self.dificultad is not None:
            self.dificultad = Dificultad(self.dificultad.clave)    # el director arranca de cero
        nombre_mapa = objetos_mapa.mapa_activo()
        if self.mundo is None or self.mundo.nombre_mapa != nombre_mapa:
            self.mundo = Mundo(nombre_mapa)
        # Si se reutiliza el mundo de la ronda anterior, se quita lo que esa
        # ronda le agregó (la puerta de la prisión): si no, quedaba una puerta
        # invisible que no se abría con el código.
        self.mundo.reiniciar_paredes()
        # Luces del mapa (lámparas, reactor, ventanales: juego/luces.py) y nada
        # de partículas ni huellas de la ronda anterior (juego/efectos.py).
        efectos.limpiar()
        luces.preparar(self.mundo)
        # Dónde va cada cosa del mapa: lo que se puso con el editor de mapa, y
        # lo que no, de data/ (ver objetos_mapa.py).
        self.objetos = objetos_mapa.cargar(nombre_mapa)
        # La Feria (juego/feria.py): una consola, sin el Guardia ni la puerta
        # para dos... fuera del mapa antes de armar nada.
        feria.recortar_objetos(self, self.objetos, self.mundo)
        # La sala oculta de los niños (si este mapa tiene): su hueco se talla
        # en las paredes antes de los muebles y de la navegación.
        sala_secreta.tallar(self.mundo)
        sala_secreta.apartar_decoracion(self.objetos, self.mundo)
        self.salas = salas_mapa.preparar(self.objetos, self.mundo)
        # Los muebles de la decoración: sus hitboxes pasan a ser parte del mapa
        # ANTES de armar nada más (rutas, puntos de paseo, navegación).
        self.muebles = decoracion.crear(self.objetos, self.mundo)
        # Menos jugadores, menos salas: las que sobran se sellan y lo que había
        # adentro se quita de self.objetos antes de armar nada (salas_selladas.py).
        self.sellado = salas_selladas.aplicar(self.objetos, self.mundo, self.salas,
                                              len(self.seleccion_roles),
                                              minimos=feria.minimos_sellado(self, len(self.seleccion_roles)))
        # La Feria: de las consolas que quedaron (ya ordenadas por distancia),
        # las que tocan con esta cantidad de jugadores.
        feria.recortar_consolas(self, self.objetos, len(self.seleccion_roles))
        self._preparar_zonas()

        self.tiempo_restante_ms = DURACION_RONDA_S * 1000

        self.jugadores = []
        centro = (self.mundo.ancho // 2, self.mundo.alto // 2)
        if self.objetos.get("spawn"):
            centro = (int(self.objetos["spawn"][0] * self.mundo.ancho),
                      int(self.objetos["spawn"][1] * self.mundo.alto))
        for puesto, estado in enumerate(self.seleccion_roles):
            nombre_personaje = estado["rol"]     # sprites en Imagenes/Personajes/<Rol>/
            ruta = os.path.join("Imagenes", "Personajes", nombre_personaje)
            esquema = estado.get("esquema", puesto)
            personaje = Personaje(0, 0, ruta, velocidad=4,
                                  controles=CONTROLES_POR_PUESTO[esquema])
            personaje.rol = estado["rol"]

            # Se reparten alrededor del centro para que no salgan encimados.
            angulo = puesto * 2 * math.pi / max(1, len(self.seleccion_roles))
            preferido = (centro[0] + math.cos(angulo) * 130,
                         centro[1] + math.sin(angulo) * 90)
            x, y = self.mundo.punto_libre(preferido, personaje.hitbox_w, personaje.hitbox_h)
            personaje.hitbox.topleft = (int(x), int(y))
            personaje.sync_sprite_from_hitbox()

            jugador = Jugador(personaje, estado["rol"], puesto,
                              con_mando=self.mandos.hay_mando(esquema), esquema=esquema)
            jugador.spawn = personaje.hitbox.topleft
            jugador.nombre_personaje = nombre_personaje
            personaje.controles_nombre = jugador.controles_nombre
            self.jugadores.append(jugador)

        # Los iconos de las habilidades se dejan listos aquí, mientras el
        # jugador todavía está viendo cargar, y no la primera vez que abre el
        # panel a mitad de la ronda.
        precargar_iconos([j.rol for j in self.jugadores])

        self._preparar_escondites()
        self.terminales, self.paneles, self.piezas = acciones_rol.preparar_estaciones(self.mundo, self.objetos)
        self.trampas, self.senales = [], []
        self._crear_aliens()
        # Las hojas de sprites de los aliens se cargan aquí, mientras carga el
        # mapa: antes se cargaban la primera vez que uno salía en pantalla y
        # el juego se congelaba ~0.3 s a mitad de partida.
        for alien in self.aliens:
            sprites_de(alien.tipo)
        audio_manager.precargar()

        self.equipo = Equipo()
        for jugador in self.jugadores:
            jugador.equipo = self.equipo
        self.mision = Mision(self, self.objetos)
        self.puertas_dobles = puertas.crear_puertas_dobles(self.objetos, self.mundo)
        # Mientras estén cerradas, los aliens tampoco pasan (mundo.colisiona_alien).
        self.mundo.puertas_alien = [p["rect"] for p in self.puertas_dobles if not p["abierta"]]
        self.compuertas = puertas.crear_compuertas(self.objetos, self.mundo)
        # El Guardia de la cápsula (entra a self.aliens) y la planta de la Biosfera.
        self.guardia_planta = GuardiaYPlanta(self, self.objetos)
        # La sala oculta: se abre con la cápsula lista (y las pistas del camino).
        self.sala_secreta = sala_secreta.SalaSecreta(self, self.objetos)
        if self.sala_secreta.activa:
            from screens import sala_secreta as dibujo_sala
            dibujo_sala.precalentar(self.sala_secreta)
            # La navegación del tamaño de un jugador (los que caminan solos a
            # la cápsula o a romper los vidrios): armarla tardaba ~0.3 s y se
            # notaba como un tirón justo al acabar la votación.
            from juego import demo
            navegacion.de_mundo(self.mundo, *demo.TAMANO_NAV)._vecinos()
        self._nuevo_ambiente()
        self.tutorial, self.eventos = None, None
        self.nexus = RedNexus(self) if self.mision.activa else None
        self._crear_prisioneros()
        # La Sombra: existe desde el principio pero solo entra a self.aliens
        # en los apagones (_actualizar_sombra).
        self.sombra = Sombra(self, len(self.aliens) + 1) if self.mision.activa else None
        if self.sombra is not None:
            sprites_de("sombra")           # (sus hojas y sus ojos, ya cargados)
        self._apagon_ms = 0
        self._sombra_alcanzo = False
        self.sombra_al_volver_la_luz = None
        self.logros = GestorLogros(self)     # uno nuevo cada partida: se reinician solos
        self.presentacion = (PresentacionAliens(self) if presentacion_aliens.activa_en(self.dificultad)
                             else None)
        if self.mision.activa:
            self.tiempo_restante_ms = None      # sin límite: se pierde sin vidas o todos presos
        self.tiempo_jugado_ms = 0
        # La dificultad (dificultad.py): más vidas en los fáciles.
        if self.dificultad is not None:
            for jugador in self.jugadores:
                jugador.vidas = jugador.vidas_max = self.dificultad.vidas
                jugador.vidas_infinitas = self.dificultad.vidas_infinitas
            if self.nexus is not None:
                self.nexus.umbral_planos = self.dificultad.umbral_planos
        feria.aplicar(self)              # (las piezas, el primer rumor, el reloj)
        if self.mision.activa:
            self.eventos = GestorEventos(self, cajas=crear_cajas(self.objetos, self.mundo))
            # Los pasos del principio salen en todas las dificultades.
            if TUTORIAL_ACTIVO:
                self.tutorial = Tutorial(self.jugadores, self)
                for alien in self.aliens:
                    alien.accion, alien.aturdido = "DESCANSAR", True
                self.decir("tutorial", forzar=True)
            else:
                self.decir("inicio", forzar=True)
        self._avisar_zonas_inalcanzables()
        # Los degradados de todas las luces que pueden salir (la compuerta roja,
        # la caja de fusibles en un apagón...): hechos ahora, en la pantalla de
        # carga, y no la primera vez que aparecen (un tirón en medio del juego).
        luces.precalentar(self._extras_dibujo(), getattr(self, "zonas", ()), self.mundo)
        efectos.precalentar_contornos(self.jugadores)
        self._precargar_imagenes()
        self._preparar_demo()            # (si es la pantalla de atracción)
        _ordenar_memoria()

    def _precargar_imagenes(self):
        """Lo que antes se leía del disco la primera vez que salía (un tirón de
        15-30 ms en ese cuadro): el marco del celular ya escalado a cada vista,
        las fotos de perfil y los logos de NEXUS, la planta de la Biosfera."""
        from screens import celular as dibujo_celular
        from misiones import guardia
        from juego import perfiles
        perfiles.precargar()
        guardia.imagenes_planta()
        # Las hojas de TODOS los aliens (el Guardia, la Sombra...): antes se
        # cargaban y escalaban la primera vez que uno salía en pantalla, un
        # tirón de ~0.3 s en medio de la partida (medido nov 24).
        from entidades.alien import SPRITES_ALIEN, sprites_de
        for tipo in SPRITES_ALIEN:
            sprites_de(tipo)
        try:
            principal, _ = self._reparto_pantallas()
            dibujo_celular.precalentar(self.screen.get_size(), len(principal), principal,
                                       getattr(self, "nexus", None))
        except (pygame.error, AttributeError, TypeError):
            pass

    def _crear_aliens(self):
        """Un alien por ruta del mapa (las que se trazan en el editor de mapa).

        Una ruta de un solo punto es un guardia: se queda ahí, mirando.

        Todos comparten el mismo árbol de comportamiento: es contenido
        (data/comportamiento_alien.py). Lo que cambia entre aliens es la ruta
        y su tipo (data/tipos_alien.py: velocidad, vista y oído).
        """
        self.arbol_alien = ArbolComportamiento(ARBOL_ALIEN)
        self.aliens = []
        tipos = self.objetos.get("tipos_aliens") or []
        rutas = [(ruta, tipos[i] if i < len(tipos) else TIPO_POR_DEFECTO)
                 for i, ruta in enumerate(self.objetos["rutas_aliens"]) if len(ruta) >= 1]
        for numero, (ruta, tipo) in enumerate(rutas, start=1):
            puntos = [(int(rx * self.mundo.ancho), int(ry * self.mundo.alto)) for rx, ry in ruta]
            alien = Alien(numero, puntos, self.arbol_alien, tipo)
            for i, j in self.mundo.tramos_bloqueados(puntos, alien.hitbox.width,
                                                     alien.hitbox.height):
                print(f"[AVISO] La ruta del {alien.nombre} choca con una pared entre los "
                      f"puntos {i} y {j}. Muévela con el editor de mapa.")
            self.aliens.append(alien)
        self.alien_en_vista = 0
        self.mostrar_arbol_alien = False
        # La vista del grafo (Pausa > Opciones) tampoco pasa a la partida
        # siguiente: si no, la nueva arrancaba tapada por el grafo.
        self.vista_grafo = None

    def _crear_prisioneros(self):
        """Los prisioneros que caminan (cuentas de NEXUS), el caso del
        Cambiaformas y el Cambiaformas, que se hace pasar por uno de ellos.

        Se escogen NPCS_POR_PARTIDA cuentas de NEXUS. Los sospechosos del caso
        salen de ellas; la identidad del culpable no camina por su cuenta: es el
        Cambiaformas disfrazado.
        """
        import random
        self.npcs, self.cambiaformas = None, None
        if self.nexus is None:
            self.infiltrado = CasoInfiltrado(self, self.objetos) if self.mision.activa else None
            return
        presos = self.nexus._presos()
        elegidos = random.sample(presos, min(NPCS_POR_PARTIDA, len(presos)))
        cuentas = [(n, self.nexus.grafo.datos[n]) for n in elegidos]
        self.infiltrado = CasoInfiltrado(self, self.objetos,
                                         cuentas=[d["nombre"] for _, d in cuentas])
        culpable = self.infiltrado.infiltrado["nombre"]
        self.npcs = GestorNPCs(self, cuentas)
        apariencias = {n.usuario: Apariencia(n.apariencia.estilo, n.usuario, n.apariencia.numero,
                                             n.apariencia.sprite)
                       for n in self.npcs.npcs}
        for n in self.npcs.npcs:          # su foto de perfil en NEXUS (juego/perfiles.py)
            self.nexus.grafo.datos[n.nodo]["sprite"] = n.apariencia.sprite
        identidad = next(d["usuario"] for _, d in cuentas if d["nombre"] == culpable)
        doble = next(n for n in self.npcs.npcs if n.usuario == identidad)
        self.npcs.npcs.remove(doble)      # esa persona ES el Cambiaformas
        self.cambiaformas = Cambiaformas(self, len(self.aliens) + 1, apariencias, identidad,
                                         self._inicio_cambiaformas(doble.centro))
        self.aliens.append(self.cambiaformas)
        # Sus hojas se cargan ya, como las de los demás aliens (si no, el
        # juego se congela un instante la primera vez que aparecen).
        sprites_de(self.cambiaformas.tipo)
        cuadros_transformacion()
        for apariencia in apariencias.values():
            sprites_prisionero(apariencia.sprite)

    def _inicio_cambiaformas(self, punto):
        """Aparece donde habría aparecido el prisionero que imita, salvo que
        ese lugar quede detrás de una puerta cerrada (con la cápsula detrás de
        una puerta para dos, podía quedar encerrado en el Laboratorio casi toda
        la partida): entonces, donde pasea la mayoría de los prisioneros."""
        puntos = self.npcs.puntos if self.npcs is not None else []
        if len(puntos) < 2:
            return punto
        nav = navegacion.de_mundo(self.mundo, ANCHO_HITBOX_ALIEN, ALTO_HITBOX_ALIEN)
        def juntos(p):
            return sum(1 for q in puntos if nav.conectados(p, q))
        if juntos(punto) * 2 >= len(puntos):
            return punto
        mejor = max(puntos, key=juntos)
        return mejor

    # -- La Sombra (sombra.py) ---------------------------------------------------------

    RETRASO_SOMBRA_MS = 3000     # aparece este rato después de que se va la luz
    SIN_LINTERNA_HASTA_LA_LUZ = 10 ** 9   # (Pesadilla) no se acaba solo: lo corta la luz

    def _actualizar_sombra(self, dt):
        """Aparece en los apagones y se disuelve al volver la luz."""
        for jugador in self.jugadores:
            jugador.sin_linterna_ms = max(0, getattr(jugador, "sin_linterna_ms", 0) - dt)
        sombra = self.sombra
        if sombra is None:
            return
        apagon = self.eventos is not None and self.eventos.apagon and not self.en_tutorial
        if not apagon:
            self._apagon_ms = 0
            if sombra in self.aliens:
                self.aliens.remove(sombra)
                self._logros_sombra_al_volver_la_luz(sombra)
            for jugador in self.jugadores:
                jugador.sin_linterna_ms = 0          # con luz, la linterna da igual
            return
        self._apagon_ms += dt
        self._sombra_reintento_ms = getattr(self, "_sombra_reintento_ms", 0) - dt
        if (sombra not in self.aliens and self._apagon_ms >= self.RETRASO_SOMBRA_MS
                and self._sombra_reintento_ms <= 0):
            punto = self._punto_para_sombra()
            # Si no hay dónde (todos juntos, todo a la vista), se vuelve a
            # probar en un rato: antes se buscaba cada cuadro (~15 ms cada vez
            # en MapaFinal: el bajón de FPS de los apagones).
            self._sombra_reintento_ms = 600
            if punto is not None:
                sombra.aparecer(punto)
                self.aliens.append(sombra)
                self._sombra_alcanzo = False
                self.decir("sombra", forzar=True)

    def _punto_para_sombra(self, minimo=650, maximo=1700, a_oscuras=True):
        """Dónde aparece la Sombra: un lugar caminable, a oscuras (fuera del
        campo de visión de todos), ni muy cerca ni muy lejos del jugador libre
        más cercano y conectado con él. None si no hay."""
        import random
        libres = [j for j in self.jugadores if j.puede_moverse and j.preso is None
                  and not getattr(j, "eliminado", False)]
        if not libres:
            return None
        candidatos = list(self.npcs.puntos) if self.npcs is not None else []
        candidatos += [p for a in self.aliens if a is not self.sombra for p in a.ruta]
        candidatos += [e["rect"].midbottom for e in self.escondites]
        nav = navegacion.de_mundo(self.mundo, ANCHO_HITBOX_ALIEN, ALTO_HITBOX_ALIEN)
        obstaculos = vision.obstaculos(self.mundo, self.puertas_dobles, self.compuertas)
        campos = [vision.campo_de(j.hitbox.center, obstaculos) for j in libres]
        # Revueltos y solo hasta tener unos cuantos buenos: en un mapa con
        # muchas rutas y escondites revisarlos todos trababa un cuadro.
        random.shuffle(candidatos)
        buenos = []
        for punto in candidatos:
            if len(buenos) >= 6:
                break
            rect = pygame.Rect(0, 0, ANCHO_HITBOX_ALIEN, ALTO_HITBOX_ALIEN)
            rect.center = (int(punto[0]), int(punto[1]))
            if self.mundo.colisiona_alien(rect):
                continue
            cerca = min(math.dist(punto, j.hitbox.center) for j in libres)
            if not minimo <= cerca <= maximo or (a_oscuras and any(c.ve_a(rect) for c in campos)):
                continue
            if any(nav.conectados(punto, j.hitbox.center) for j in libres):
                buenos.append(rect.center)
        return random.choice(buenos) if buenos else None

    def _logros_sombra_al_volver_la_luz(self, sombra):
        """Anota cómo estaba la Sombra cuando volvió la luz, para los logros
        "Luz salvadora" (quien prendió la caja la tenía cerca) y "Sin miedo a
        la oscuridad" (no alcanzó a nadie): los da logros.py, después de
        "Hágase la luz"."""
        quien = getattr(self.eventos, "restauro", None) if self.eventos is not None else None
        self.sombra_al_volver_la_luz = {
            "cerca": (quien is not None and not sombra.oculta
                      and math.dist(quien.hitbox.center, sombra.centro) <= self.DISTANCIA_LUZ_SALVADORA),
            "alcanzo": getattr(self, "_sombra_alcanzo", False),
        }

    DISTANCIA_LUZ_SALVADORA = 500

    def _sombra_alcanza(self, jugador, sombra):
        """La Sombra alcanzó a alguien: susto y le apaga la linterna. Nunca lo
        atrapa. En Pesadilla (Inteligente) la linterna no vuelve hasta que alguien prenda la
        caja de fusibles; si no, solo un rato (data/dificultad.py:
        sombra_hasta_luz, sombra_apaga_ms). Al volver la luz,
        _actualizar_sombra se la devuelve a todos."""
        self._sombra_alcanzo = True
        self.ambiente.susto(jugador, "sombra")
        jugador.pulso = max(jugador.pulso, 85.0)
        if dificultad.valor(self, "sombra_hasta_luz", 1) >= 0.5:
            jugador.sin_linterna_ms = self.SIN_LINTERNA_HASTA_LA_LUZ
            jugador.avisar("¡La Sombra me apagó la linterna hasta que vuelva la luz!", (176, 150, 236))
        else:
            jugador.sin_linterna_ms = int(dificultad.valor(self, "sombra_apaga_ms", 10000))
            jugador.avisar("¡La Sombra me apagó la linterna!", (176, 150, 236))
        self.decir("sombra_linterna", jugador.rol, forzar=True)

    def quitar_cambiaformas(self):
        """Saca al Cambiaformas de la partida. Para las pruebas que miden otra
        cosa (los aliens de ruta, la misión...): él va por su cuenta."""
        if self.cambiaformas in self.aliens:
            self.aliens.remove(self.cambiaformas)
        self.cambiaformas = None

    def _preparar_escondites(self):
        """Pasa los escondites de data/escondites.py a rects en píxeles."""
        self.escondites = []
        for datos in self.objetos["escondites"]:
            escondite = dict(datos)
            escondite["rect"] = pygame.Rect(0, 0, ANCHO_ENTRADA, ALTO_ENTRADA)
            escondite["rect"].center = (int(datos["rx"] * self.mundo.ancho),
                                        int(datos["ry"] * self.mundo.alto))
            # Las patas del casillero (se chocan; ya están en el mundo, con
            # los muebles): el jugador entra parado en la mitad de abajo.
            escondite["solido"] = sprites_objetos.hitbox("escondite", escondite["rect"])
            escondite["ocupante"] = None       # el jugador que está adentro
            escondite["revisado_por"] = None   # el alien que lo está revisando
            escondite["enfriamiento_ms"] = 0   # tiempo en que los aliens lo ignoran
            self.escondites.append(escondite)

    def escondite_bajo(self, jugador):
        """Escondite libre frente al que está parado el jugador, o None."""
        for escondite in self.escondites:
            if (escondite["ocupante"] is None and escondite.get("npc") is None
                    and escondite["rect"].colliderect(jugador.hitbox)):
                return escondite
        return None

    def escondite_con_prisionero(self, jugador):
        """El casillero frente al jugador en el que se metió un prisionero (rumor
        viral de los casilleros, redes/nexus.py), o None."""
        for escondite in self.escondites:
            if escondite.get("npc") is not None and escondite["rect"].colliderect(jugador.hitbox):
                return escondite
        return None

    # -- Que se sienta: sonido, susto y la IA de la nave -------------------------

    def _nuevo_ambiente(self):
        self.ambiente = Ambiente()
        self.narrador = Narrador(al_hablar=lambda: self.ambiente.sonar("ia_voz", 0.7))
        # NEILA no pisa a quien habla con voz grabada, y con los niños solo
        # dice lo de la sala (misiones/ia_nave.py, juego/voces.py).
        self.narrador._espera = lambda: any(j.mensaje_voz and j.mensaje_ms > 0 for j in self.jugadores)
        self.narrador._solo_sala = lambda: (self.sala_secreta is not None and self.sala_secreta.activa
                                            and self.sala_secreta.en_secuencia)
        self._aviso_pulso_ms = 0

    def sonar(self, nombre, volumen=1.0):
        self.ambiente.sonar(nombre, volumen)

    def decir(self, evento, rol=None, forzar=False):
        return self.narrador.decir(evento, rol, forzar)

    def _actualizar_ambiente(self, dt):
        # Durante el tutorial los aliens duermen: no se oyen sus pasos.
        self.ambiente.actualizar(dt, self.jugadores,
                                 [] if self.en_tutorial else self._aliens_a_la_vista())
        self.narrador.actualizar(dt)
        self._aviso_pulso_ms = max(0, self._aviso_pulso_ms - dt)
        asustados = [j for j in self.jugadores if j.pulso > 85 and j.preso is None]
        if asustados and self._aviso_pulso_ms == 0:
            if self.decir("pulso_alto", asustados[0].rol):
                self._aviso_pulso_ms = 25000

    @property
    def sin_luz(self):
        """Hay un apagón: no funciona nada eléctrico (terminales, NEXUS,
        teclado de la prisión, consolas, sellos, puertas para dos, escaneo)."""
        return self.eventos is not None and self.eventos.apagon

    @property
    def en_tutorial(self):
        return self.tutorial is not None and self.tutorial.activo

    def saltar_tutorial(self):
        """Termina los pasos del principio de una (si los hay)."""
        if self.tutorial is not None and self.tutorial.activo:
            self.tutorial.activo = False
            self._terminar_tutorial()

    def _terminar_tutorial(self):
        """Los aliens despiertan y empieza a correr el reloj."""
        for alien in self.aliens:
            alien.aturdido = False
            alien.descanso_ms = 0
            alien.accion = "PATRULLAR"
        self.sonar("susto", 0.6)
        self.decir("despertar", forzar=True)

    def _colisiona_jugador(self, rect):
        """Las paredes, y además lo que solo frena a los jugadores (puertas.py)."""
        return (self.mundo.colisiona(rect)
                or puertas.bloquea(self.puertas_dobles, self.compuertas, rect))

    def _colisiona_para(self, jugador):
        """Lo de arriba, más el cuerpo del Guardia (guardia.py), que es sólido.
        Si el Guardia se le vino encima, no lo bloquea: así puede salir."""
        guardia = self.guardia_planta.guardia if self.guardia_planta is not None else None
        if guardia is None:
            return self._colisiona_jugador
        cuerpo = guardia.cuerpo
        if jugador.hitbox.colliderect(cuerpo):
            return self._colisiona_jugador
        return lambda rect: self._colisiona_jugador(rect) or rect.colliderect(cuerpo)

    def _puerta_doble_abierta(self, puerta):
        if puerta["rect"] in self.mundo.puertas_alien:
            self.mundo.puertas_alien.remove(puerta["rect"])
        if self.logros is not None:
            self.logros.conseguir("trabajo_en_equipo")
        self.sonar("puerta")
        self.decir("puerta_doble")

    def _alien_revisa(self, jugador, alien, escondite):
        """Un alien llegó a revisar un escondite: arranca el minijuego."""
        if jugador is None:
            return
        if (jugador.panel or {}).get("tipo") == "celular":
            jugador.cerrar_panel()      # ¡a calmar el pulso, no a mirar NEXUS!
        jugador.minijuego = MinijuegoLatidos(jugador.pulso, alien, escondite,
                                             ajustes=feria.ajustes_escondite(self))
        self.decir("escondite_revisado", jugador.rol)
        jugador.avisar(f"¡El {alien.nombre} está revisando mi escondite!", (236, 70, 60))

    def _actualizar_minijuegos(self, dt):
        for jugador in self.jugadores:
            juego = jugador.minijuego
            if juego is None:
                continue
            alien = juego.alien
            if alien.escondite_objetivo is not juego.escondite:
                # El alien dejó de revisar (lo hackearon): se acabó el peligro.
                jugador.minijuego = None
                jugador.avisar("El alien se fue de mi escondite.", (96, 200, 120))
                continue
            juego.actualizar(dt, jugador)
            if not juego.terminado:
                continue
            if juego.resultado == "calmado":
                jugador.minijuego = None
                alien.rendirse()
                self.decir("escondite_calmado", jugador.rol)
                if self.logros is not None:
                    self.logros.conseguir("fantasma", jugador)
                jugador.sumar_puntos(5)
                jugador.avisar("Me calmé y el alien se fue. +5", (96, 200, 120))
            else:
                alien.entrar_al_escondite()
                self._atrapar(jugador, alien)

    def _atrapar(self, jugador, alien):
        """Lo llama un alien cuando su árbol llega a la hoja ATRAPAR."""
        if jugador is None:
            return
        sala = self.sala_secreta
        if sala is not None and sala.activa and sala.en_secuencia:
            # Desde que ven a los niños nadie atrapa a nadie (ni el Guardia ni
            # la Sombra): el final lo decide la votación y nadie se queda en
            # una celda mientras los demás se van.
            return
        donde = jugador.hitbox.center
        if self.logros is not None:
            self.logros.al_atrapar(jugador)
        if self.dificultad is not None:
            self.dificultad.al_atrapar()
        jugador.atrapado()
        # Cada tipo de alien tiene su propio susto (ambiente.py).
        tipo = getattr(alien, "tipo", "")
        self.ambiente.susto(jugador, "cf_captura" if tipo == "cambiaformas" else tipo)
        if jugador.vidas <= 0:
            # Última vida: queda fuera de la partida, y suelta lo que llevaba
            # (y las herramientas de su rol) donde lo atraparon.
            jugador.eliminar()
            # Primero las pruebas del infiltrado: soltar_al_morir vacía el inventario.
            if self.infiltrado is not None:
                self.infiltrado.soltar(jugador, donde)
            if self.mision is not None:
                self.mision.soltar_al_morir(jugador, donde)
            self.decir("eliminado", jugador.rol, forzar=True)
            self.sonar("eliminado", 0.8)
            veces = jugador.vidas_max
            jugador.avisar(f"Me atraparon {veces} {'vez' if veces == 1 else 'veces'}. Estoy fuera.",
                           (236, 70, 60))
            for otro in self.jugadores:
                if otro is not jugador:
                    otro.avisar(f"¡Perdimos al {jugador.rol}!", (236, 70, 60))
            return
        self.decir("atrapado", jugador.rol, forzar=True)
        if self.mision is not None and self.mision.encarcelar(jugador):
            vidas = jugador.vidas
            if jugador.vidas_infinitas:
                jugador.avisar("¡Me encerraron! En Fácil no pierdo vidas.", (236, 70, 60))
            else:
                jugador.avisar(f"¡Me encerraron! Me queda{'n' if vidas > 1 else ''} {vidas} "
                               f"vida{'s' if vidas > 1 else ''}.", (236, 70, 60))
            return
        jugador.sumar_puntos(-PUNTOS_POR_SER_ATRAPADO)
        jugador.avisar(f"¡Me atrapó el {alien.nombre}! -{PUNTOS_POR_SER_ATRAPADO}",
                       (236, 70, 60))

    def _avisar_zonas_inalcanzables(self):
        """Avisa por consola si alguna zona quedó encerrada tras una pared.

        Una terminal metida en un cuarto cerrado se dibuja en el mapa pero no
        hay forma de llegar. Es el tipo de error que solo se nota jugando, así
        que mejor que el juego lo diga al arrancar.
        """
        if not self.jugadores or self.mundo is None:
            return
        referencia = self.jugadores[0]
        # Con las puertas con código cerradas casi nada se alcanza: se revisa
        # como si estuvieran abiertas, que es como se juega después.
        puertas = [p["rect"] for p in getattr(self.mision, "puertas", ())
                   if p["rect"] in self.mundo.paredes]
        for puerta in puertas:
            self.mundo.paredes.remove(puerta)
        try:
            malas = self.mundo.zonas_inalcanzables(
                self.zonas, referencia.hitbox.topleft,
                referencia.personaje.hitbox_w, referencia.personaje.hitbox_h)
        finally:
            self.mundo.paredes.extend(puertas)
        for zona in malas:
            print(f"[AVISO] La zona '{zona['clave']}' ({zona['nombre']}) no se puede "
                  f"alcanzar caminando. Muévela con el editor de mapa.")

    def _preparar_zonas(self):
        """Las zonas donde se interactúa con algo del mapa: las Terminales
        NEXUS (centrales de ayuda, celular.panel_ayuda)."""
        self.zonas = []
        for i, (rx, ry) in enumerate(self.objetos.get("nexus", []), start=1):
            radio = int(0.02 * self.mundo.ancho)
            self.zonas.append({
                "clave": f"nexus_{i}", "nombre": "Terminal NEXUS",
                "pista": "Central de ayuda de NEXUS.", "tipo": "nexus",
                "roles": [], "color": (90, 220, 230),
                "rect": pygame.Rect(int(rx * self.mundo.ancho) - radio,
                                    int(ry * self.mundo.alto) - radio, radio * 2, radio * 2),
            })

    def zona_bajo(self, jugador):
        """Zona utilizable por ese jugador sobre la que está parado, o None."""
        for zona in self.zonas:
            if zona["roles"] and jugador.rol not in zona["roles"]:
                continue
            if zona["rect"].colliderect(jugador.hitbox):
                return zona
        return None

    def _actualizar_partida(self, dt=0):
        if not self.jugadores or self.mundo is None:
            return
        if self.presentacion is not None and self.presentacion.abierta:
            # Fácil: la ventana que presenta a un alien nuevo pausa todo.
            self.presentacion.actualizar(dt)
            return
        if self.admin_invencible:
            # Menú de admin: nadie los caza (aunque salgan de una celda).
            for jugador in self.jugadores:
                jugador.invulnerable_ms = max(jugador.invulnerable_ms, INVENCIBLE_MS)
        if self.demo is not None and self.demo.parte == "partida":
            teclas = self.demo.teclas(self, dt)     # el piloto automático (juego/demo.py)
        else:
            teclas = self.mandos.envolver(pygame.key.get_pressed())
        auto = None
        if self.sala_secreta is not None:
            # Ganó escapar en la sala de los niños: caminan solos a la cápsula.
            auto = self.sala_secreta.teclas_escape(dt)
            if auto is not None:
                teclas = auto
        en_tutorial = self.en_tutorial
        if en_tutorial:
            self.tutorial.actualizar(dt)
            if not self.tutorial.activo:
                self._terminar_tutorial()
        for jugador in self.jugadores:
            if jugador.panel is not None and jugador.panel.get("tipo") == "emision":
                # Sus teclas de moverse mueven el cursor del mapa de la Emisión.
                dx, dy = jugador.personaje.leer_movimiento(teclas)
                acciones_rol.mover_cursor_emision(self, jugador, dx, dy, dt or 16)
            # (caminando solos a la cápsula los mueve la sala; las teclas solo animan)
            # (que no se mueva de donde lo puso: "choca" en cualquier otro lugar)
            jugador.actualizar(teclas, colisiona=(lambda r, aqui=jugador.hitbox.center: r.center != aqui)
                               if auto is not None else self._colisiona_para(jugador))
            jugador.zona_cerca = self.zona_bajo(jugador)
            jugador.actualizar_mensaje(dt)
            jugador.info = acciones_rol.linea_de_estado(jugador)

        # Tecla de interactuar mantenida: apagar consolas, reparar la cápsula
        # y los paneles de las puertas para dos.
        sosteniendo = []
        for jugador in self.jugadores:
            mantiene = any(teclas[k] for k in jugador.teclas.get("interactuar", ()))
            jugador.progreso = None
            if mantiene and not jugador.ocupado and not jugador.escondido and not jugador.preso:
                sosteniendo.append(jugador)
                # (con minijuegos, estas tareas se hacen con su minijuego: tareas.py)
                if self.mision is not None and not self.minijuegos:
                    self.mision.mantener(jugador, dt)
                if self.eventos is not None and not self.minijuegos:
                    self.eventos.mantener(jugador, dt)
                if self.guardia_planta is not None and not self.minijuegos:
                    self.guardia_planta.mantener(jugador, dt)
            if self.mision is not None and self.mision.activa:
                jugador.objetivo = self.mision.objetivo()
                jugador.pista_mision = self.mision.pista(jugador)
            if self.sala_secreta is not None and not jugador.pista_mision:
                pista_sala = self.sala_secreta.pista(jugador)
                if pista_sala:
                    jugador.pista_mision = pista_sala
            if self.guardia_planta is not None and not jugador.preso:
                pista_guardia = self.guardia_planta.pista(jugador)
                if pista_guardia:
                    jugador.pista_mision = pista_guardia
            if self.infiltrado is not None and not jugador.pista_mision:
                jugador.pista_mision = self.infiltrado.pista(jugador)
            if self.npcs is not None and not jugador.pista_mision and not jugador.preso:
                jugador.pista_mision = self.npcs.pista(jugador)
            pista_puerta = puertas.pista(self.puertas_dobles, jugador)
            if pista_puerta and not jugador.preso:
                cerca = puertas.panel_cerca(self.puertas_dobles, jugador)
                sin_corriente = cerca is not None and cerca[0].get("sin_corriente")
                jugador.pista_mision = ("Puerta sin energía" if self.sin_luz or sin_corriente
                                        else pista_puerta)
            pista_caja = self.eventos.pista(jugador) if self.eventos is not None else None
            if pista_caja and not jugador.preso:
                jugador.pista_mision = pista_caja
            if self.nexus is not None and not jugador.preso and hasattr(self.nexus, "pista"):
                pista_noticia = self.nexus.pista(jugador)
                if pista_noticia:
                    jugador.pista_mision = pista_noticia
            if not jugador.pista_mision and not jugador.preso:
                candado = next((e for e in self.escondites
                                if e.get("candado") and e["rect"].colliderect(jugador.hitbox)), None)
                if candado is not None:
                    jugador.pista_mision = "Forzar el candado del casillero"
            # Con minijuegos ya no se mantiene la tecla: "Mantener: reparar la
            # cápsula" -> "Reparar la cápsula" (menos la puerta para dos).
            pista = jugador.pista_mision
            if (self.minijuegos and pista and pista.startswith("Mantener: ")
                    and "panel (se necesitan dos)" not in pista):
                resto = pista[len("Mantener: "):]
                jugador.pista_mision = resto[:1].upper() + resto[1:]
        # Las puertas para dos son eléctricas: en un apagón no abren.
        puertas.actualizar(self.puertas_dobles, [] if self.sin_luz else sosteniendo, dt,
                           self._puerta_doble_abierta)
        # La barra de progreso (mision_dibujo.render_progreso) es para lo que
        # se hace manteniendo la tecla o esperando: con minijuegos, lo único que
        # se mantiene es la puerta para dos (la barra la pone puertas.py: "Abriendo
        # la puerta" / "Esperando al otro panel..."; Diego la quiere ver); las
        # consolas, la cápsula, los fusibles y la planta ya no la ponen porque
        # su `mantener` no corre. Y el encerrado que sale solo (dificultades
        # fáciles) ve cuánto le falta para forzar la reja.
        for jugador in self.jugadores:
            celda = jugador.preso
            if (isinstance(celda, dict) and celda.get("fuga_ms") is not None
                    and celda.get("fuga_total")):
                hecho = 1 - max(0.0, celda["fuga_ms"]) / celda["fuga_total"]
                jugador.progreso = ("Forzando la reja", max(0.0, min(1.0, hecho)))

        acciones_rol.actualizar(self, dt)
        if self.guardia_planta is not None:
            self.guardia_planta.actualizar(dt)
        for jugador in self.jugadores:
            zona = jugador.zona_cerca
            if (zona is not None and zona.get("desconectada") and not jugador.pista_mision
                    and not jugador.preso):
                jugador.pista_mision = "Terminal NEXUS desconectada (rumor viral)"
        if self.sin_luz:
            for jugador in self.jugadores:
                if jugador.pista_mision or jugador.preso:
                    continue
                estacion = getattr(jugador, "estacion_cerca", None)
                if jugador.zona_cerca is not None and jugador.zona_cerca["tipo"] == "nexus":
                    jugador.pista_mision = "Terminal NEXUS sin energía"
                elif estacion is not None and estacion["tipo"] == "terminal":
                    jugador.pista_mision = "Terminal sin energía"
        for jugador in self.jugadores:
            jugador.escondite_cerca = (None if jugador.escondido or jugador.zona_cerca
                                       or jugador.estacion_cerca
                                       else self.escondite_bajo(jugador))
        for escondite in self.escondites:
            escondite["enfriamiento_ms"] = max(0, escondite["enfriamiento_ms"] - dt)

        navegacion.siguiente_cuadro()
        self._actualizar_sombra(dt)
        if not en_tutorial:
            if self.dificultad is not None:
                self.dificultad.actualizar(dt, self)
            vel = dificultad.valor(self, "vel_aliens", 1.0)
            vision = dificultad.valor(self, "vision_aliens", 1.0)
            oido = dificultad.valor(self, "oido_aliens", 1.0)
            for alien in self.aliens:
                alien.ajuste_vel, alien.ajuste_vision, alien.ajuste_oido = vel, vision, oido
            sala = self.sala_secreta
            for alien in self.aliens:
                if sala is not None and sala.conduce(alien):
                    continue         # (los niños: los mueve la sala oculta)
                alien.actualizar(dt, self.mundo, self.jugadores, self._atrapar,
                                 self.escondites, self._alien_revisa)
            if self.eventos is not None and not (sala is not None and sala.en_secuencia):
                self.eventos.actualizar(dt)
        if self.npcs is not None:
            self.npcs.actualizar(dt)
        historia = self.sala_secreta is not None and self.sala_secreta.en_secuencia
        if self.nexus is not None and not historia:
            # (con los niños NEXUS se queda quieto: nada de "se volvió viral"
            # ni "me llegó algo" en medio del diálogo; Diego, nov 24)
            self.nexus.actualizar(dt)
            for jugador in self.jugadores:
                panel = jugador.panel or {}
                if panel.get("tipo") == "celular" and panel.get("vista") == "feed":
                    # Lo nuevo que llega aparece aunque tenga el celular abierto;
                    # el cursor se queda sobre la misma publicación.
                    antes = panel["opciones"]
                    elegida = antes[jugador.cursor] if jugador.cursor < len(antes) else None
                    panel["opciones"] = celular.opciones_feed(self, jugador)
                    if elegida in panel["opciones"]:
                        jugador.cursor = panel["opciones"].index(elegida)
        self._actualizar_minijuegos(dt)
        tareas.actualizar(self, dt)
        self._actualizar_pulsos(dt)
        self._actualizar_salas(dt)
        self._actualizar_ambiente(dt)
        if self.logros is not None:
            self.logros.actualizar(dt)
        secuencia = self.sala_secreta is not None and self.sala_secreta.en_secuencia
        if self.presentacion is not None and not secuencia:
            self.presentacion.revisar()
        if self.sala_secreta is not None:
            self.sala_secreta.actualizar(dt)
            secuencia = self.sala_secreta.bloquea_fin()

        if self.mision is not None:
            self.mision.actualizar(dt)
            if self.mision.resultado is not None:
                self.terminar_ronda()
                return

        if not en_tutorial and not secuencia:
            # (con los niños el reloj de la Feria se detiene: el final no se corta)
            self.tiempo_jugado_ms += dt
            if self.tiempo_restante_ms is not None:
                self.tiempo_restante_ms -= dt
        sala = self.sala_secreta
        if sala is not None and sala.activa and self.tiempo_restante_ms is not None:
            if sala.estado == "votacion":
                # Si al reloj de la partida le queda menos que a la votación, se
                # alarga: los dos llegan a 0 juntos (Diego, nov 24).
                if self.tiempo_restante_ms <= sala.total_ms:
                    self.tiempo_restante_ms = sala.quedan_ms
            elif sala.estado == "espera" and self.tiempo_restante_ms <= 0:
                # Se acabó el tiempo con ellos en la sala, sin haber revisado el
                # celular: la nave los descubre igual (no se corta la historia).
                sala.empezar_votacion()
                self.tiempo_restante_ms = sala.quedan_ms
        # En la Feria hay reloj: avisa y, al llegar a 0, se pierde por tiempo
        # (no con los niños: ahí el final lo decide la votación).
        if not (sala is not None and sala.bloquea_fin()):
            feria.actualizar(self)
        # Solo en un mapa sin misión (o en la Feria) se acaba la ronda por tiempo.
        if (self.tiempo_restante_ms is not None and self.tiempo_restante_ms <= 0
                and not (sala is not None and sala.bloquea_fin())):
            self.tiempo_restante_ms = 0
            self.terminar_ronda()

    def _extras_dibujo(self):
        """Lo del mapa que dibujan las habilidades (screens/roles.py)."""
        return {
            "terminales": self.terminales, "paneles": self.paneles, "piezas": self.piezas,
            "trampas": self.trampas, "senales": self.senales, "mision": self.mision,
            "puertas_dobles": self.puertas_dobles, "compuertas": self.compuertas,
            "eventos": self.eventos, "tutorial": self.tutorial, "infiltrado": self.infiltrado,
            "guardia_planta": self.guardia_planta,
            "sala_secreta": self.sala_secreta,
            "muebles": getattr(self, "muebles", ()),
            # Campo de visión siempre; la oscuridad de la linterna, solo en un apagón.
            "vision": self.oscuridad,
            "oscuridad": self.oscuridad and self.eventos is not None and self.eventos.apagon,
            "sin_luz": self.sin_luz,
            "nexus": self.nexus,
            "npcs": self.npcs.npcs if self.npcs is not None else (),
            "escolta": self.npcs.escoltado if self.npcs is not None else None,
            "dificultad": self.dificultad,
        }

    def _actualizar_pulsos(self, dt):
        """Cada jugador ajusta su pulso según el alien más cercano."""
        for jugador in self.jugadores:
            centro = jugador.hitbox.center
            if self.en_tutorial:
                jugador.actualizar_pulso(dt, None, False)
                continue
            # El Cambiaformas disfrazado no asusta: nadie sabe que es un alien.
            distancia = min((math.hypot(a.centro[0] - centro[0], a.centro[1] - centro[1])
                             for a in self._aliens_a_la_vista()), default=None)
            if not jugador.cazable:
                distancia = None
            visto = any(a.objetivo is jugador for a in self.aliens)
            jugador.actualizar_pulso(dt, distancia, visto)

    def _actualizar_salas(self, dt):
        """En qué sala está cada uno (para el HUD). Entre dos salas, o en un
        hueco sin sala, se queda con la última."""
        for jugador in self.jugadores:
            jugador.sala_cambio_ms = max(0, jugador.sala_cambio_ms - dt)
            nombre = salas_mapa.sala_en(getattr(self, "salas", ()), jugador.hitbox.center)
            if nombre and nombre != jugador.sala:
                # Al entrar a una sala nueva, el nombre se resalta un momento.
                jugador.sala_cambio_ms = 1800 if jugador.sala is not None else 0
                jugador.sala = nombre

    def _aliens_a_la_vista(self):
        """Los aliens que se notan como aliens (sin el Cambiaformas disfrazado
        ni la Sombra cuando se esfumó)."""
        return [a for a in self.aliens
                if not getattr(a, "disfrazado", False) and not getattr(a, "oculta", False)]

    def terminar_ronda(self):
        if self.demo is not None:
            self._demo_al_ranking()      # la demo no tiene resultados: al ranking
            return
        if self.mision is not None:
            self.mision.terminar_sin_escapar()   # si nadie ganó todavía (Terminar partida)
        if self.logros is not None:
            self.logros.al_terminar()
            # Para Menú > Logros: los que salieron en esta partida (si no se
            # usó el menú de admin: ahí se lanzan cosas a mano).
            if not self.admin_usado:
                historial_logros.agregar(n.clave for n in self.logros.arbol.preorden() if n.obtenido)
        if self.mision is not None and self.mision.activa:
            self.sonar("victoria" if self.mision.resultado == "victoria" else "derrota", 0.8)
            if self.mision.resultado == "victoria":
                self.sonar("cohete", 0.9)      # la cápsula despega con todos adentro
        for jugador in self.jugadores:
            jugador.cerrar_panel()
        self._reiniciar_resultados()
        # Las iniciales para el ranking (solo en modo feria y si no se usó el menú de admin).
        self.iniciales = (ranking.Iniciales(self) if self.modo_feria and self.mision is not None
                          and self.mision.activa and self.mision.resultado is not None
                          and not self.admin_usado else None)
        # Al escapar, un destello blanco; si no, un círculo que se cierra
        # (juego/transition_manager.py). Sin misión, el fundido de siempre.
        estilo = None
        if self.mision is not None and self.mision.activa and self.mision.resultado is not None:
            estilo = "destello" if self.mision.resultado == "victoria" else "iris"
        self.transitions.request(self, "resultados", estilo=estilo)

    # -- Abrir zonas ------------------------------------------------------------

    def interactuar(self, jugador):
        """El jugador presionó su tecla de interacción sobre una zona."""
        zona = self.zona_bajo(jugador)
        if zona is None:
            return
        if zona["tipo"] == "nexus":
            self._abrir_nexus(jugador, zona)

    def _abrir_nexus(self, jugador, zona):
        """Terminal NEXUS: central de ayuda (celular.panel_ayuda). Cómo va la
        confianza, temas de uso sano de NEXUS, repasar el tutorial y, mientras
        exista, el caso del infiltrado (infiltrado.py)."""
        if self.sin_luz:
            jugador.avisar("La terminal NEXUS está apagada: no hay luz.", (245, 130, 120))
            return
        if zona.get("desconectada"):
            jugador.avisar("Los prisioneros desconectaron esta terminal por el rumor de las cámaras. "
                           "Si desmiento el rumor en NEXUS, la vuelven a conectar.", (245, 130, 120))
            return
        if self.logros is not None:
            self.logros.conseguir("conectado", jugador)
        jugador.abrir_panel(celular.panel_ayuda(self, jugador, zona))

    # -- Resolver la opción elegida ---------------------------------------------

    def confirmar(self, jugador):
        """El jugador confirmó la opción sobre la que tiene el cursor."""
        panel = jugador.panel
        if panel is None:
            return

        tipo = panel.get("tipo")
        if tipo in ("aviso", "resultado"):
            jugador.cerrar_panel()
            return
        if tipo == "habilidades":
            self._confirmar_habilidad(jugador)
            return
        if tipo == "emision":
            acciones_rol.poner_emision(self, jugador)
            return
        if tipo == "celular":
            celular.confirmar(self, jugador)
            return

        accion = panel.get("accion")
        indice = jugador.cursor
        if accion == "soltar":
            tipos = panel.get("tipos", [])
            jugador.cerrar_panel()
            if indice < len(tipos):
                self._soltar_objeto(jugador, tipos[indice])
            return
        if accion == "escapar":
            jugador.cerrar_panel()
            if indice == 0 and self.mision is not None:
                self.mision.confirmar_escape(jugador)
            return
        if accion == "codigo" and self.mision is not None:
            self.mision.resolver_codigo(jugador, indice)
        elif accion == "codigo_baul" and self.sala_secreta is not None:
            # El baúl de la prisión (misiones/sala_secreta.py).
            self.sala_secreta.resolver_baul(jugador, indice)
        elif accion in ("infiltrado_menu", "infiltrado_acusar"):
            self._resolver_infiltrado(jugador, panel, indice)
        elif accion in ("ayuda_menu", "ayuda_tema"):
            celular.confirmar_ayuda(self, jugador)

    # -- Soltar objetos del inventario -------------------------------------------------

    def _inventario(self, jugador):
        """[(tipo, cantidad)] de lo que lleva, en el orden del cuadro de inventario."""
        objetos = [("pieza", jugador.piezas)] if getattr(jugador, "piezas", 0) > 0 else []
        for tipo in ("decodificador", "kit", "fruta", "abono",
                     "prueba_audio", "prueba_expediente", "prueba_captura"):
            if jugador.objetos.get(tipo, 0) > 0:
                objetos.append((tipo, jugador.objetos[tipo]))
        return objetos

    def soltar(self, jugador):
        """Tecla de soltar: si lleva una sola clase de cosa, la suelta; si no,
        un panel para escoger cuál."""
        from screens.paneles import NOMBRE_OBJETO
        objetos = self._inventario(jugador)
        if not objetos:
            jugador.avisar("No llevo nada que soltar.", (210, 210, 220))
            return
        if len(objetos) == 1:
            self._soltar_objeto(jugador, objetos[0][0])
            return
        jugador.abrir_panel({
            "tipo": "opciones", "accion": "soltar", "tipos": [t for t, _ in objetos],
            "titulo": "Soltar",
            "cuerpo": ["¿Qué dejas en el piso? Cualquiera de ustedes lo puede recoger."],
            "opciones": [{"texto": f"{NOMBRE_OBJETO[t][0]}" + (f"  (llevas {n})" if n > 1 else "")}
                         for t, n in objetos],
            "pie": (f"[{jugador.pista_mover()}] elegir   [{jugador.nombre_tecla('interactuar')}] "
                    f"soltar   [{jugador.nombre_tecla('soltar')}] cerrar"),
        })

    def _soltar_objeto(self, jugador, tipo):
        """Deja uno de `tipo` a sus pies: una pieza vuelve a las piezas del mapa
        (la ve el Forjador o quien lleve el kit), un decodificador o kit a los
        consumibles de la misión y una prueba del infiltrado a sus pruebas."""
        from screens.paneles import NOMBRE_OBJETO
        from misiones.mision import TAMANO_CONSUMIBLE
        from misiones.infiltrado import TAMANO_PRUEBA
        tamano = {"pieza": (34, 34)}.get(tipo, TAMANO_PRUEBA if tipo.startswith("prueba") else TAMANO_CONSUMIBLE)
        pie = jugador.hitbox.midbottom
        x, y = self.mundo.punto_libre((pie[0] - tamano[0] // 2, pie[1] - tamano[1] // 2), *tamano)
        rect = pygame.Rect(x, y, *tamano)
        if tipo == "pieza":
            if jugador.piezas <= 0:
                return
            jugador.piezas -= 1
            # `solto`: no la vuelve a recoger hasta que se mueva de encima.
            self.piezas.append({"rect": rect, "recogida": False, "solto": jugador})
        elif tipo.startswith("prueba"):
            if self.infiltrado is None or tipo not in jugador.objetos:
                return
            jugador.objetos.discard(tipo)
            self.infiltrado.pruebas.append({"rect": rect, "tipo": tipo, "tomada": False})
        else:
            if self.mision is None or tipo not in jugador.objetos:
                return
            jugador.objetos.discard(tipo)
            self.mision.consumibles.append({"rect": rect, "tipo": tipo, "tomado": False})
        jugador.avisar(f"Solté: {NOMBRE_OBJETO[tipo][0]}", (210, 210, 220))
        self.sonar("recoger", 0.4)

    def _resolver_infiltrado(self, jugador, panel, indice):
        """Menú de la terminal durante el caso del infiltrado (infiltrado.py)."""
        caso = self.infiltrado
        if caso is None:
            jugador.cerrar_panel()
            return
        if panel["accion"] == "infiltrado_acusar":
            candidatos = panel["candidatos"]
            if indice >= len(candidatos) or not caso.activo:
                jugador.cerrar_panel()      # "Mejor no"
                return
            texto, puntos = caso.acusar(jugador, candidatos[indice])
            jugador.tareas_hechas += 1
            self._panel_resultado(jugador, texto, puntos, terminal=True)
            return
        acciones = panel["acciones"]
        if indice >= len(acciones):
            return
        eleccion = acciones[indice]
        if eleccion == "subir" and caso.activo:
            texto, puntos = caso.subir(jugador)
            jugador.tareas_hechas += 1
            self._panel_resultado(jugador, texto, puntos, terminal=True)
        elif eleccion == "acusar" and caso.activo:
            jugador.abrir_panel(caso.panel_acusar(jugador))
        else:
            jugador.cerrar_panel()

    def _panel_resultado(self, jugador, texto, puntos, terminal=False):
        if puntos > 0:
            resumen, color = f"+{puntos} puntos", (120, 230, 150)
        elif puntos < 0:
            resumen, color = f"{puntos} puntos", (245, 130, 120)
        else:
            resumen, color = "sin puntos", (220, 220, 220)
        jugador.avisar(resumen, color)
        jugador.abrir_panel({
            "tipo": "resultado",
            "titulo": resumen,
            "cuerpo": [texto],
            "pie": f"[{jugador.nombre_tecla('interactuar')}] seguir",
            "nexus_terminal": terminal,
        })

    # -- Habilidades -------------------------------------------------------------

    def alternar_habilidades(self, jugador):
        if jugador.panel is not None and jugador.panel.get("tipo") == "habilidades":
            jugador.cerrar_panel()
        elif jugador.panel is None:
            jugador.abrir_panel({"tipo": "habilidades"})

    def _confirmar_habilidad(self, jugador):
        opciones = jugador.arbol.opciones()
        if not opciones:
            jugador.cerrar_panel()
            return
        indice = min(jugador.cursor, len(opciones) - 1)
        # Las habilidades se pagan con los puntos del EQUIPO (ver mision.Equipo).
        ok, mensaje, costo = jugador.arbol.desbloquear(opciones[indice].clave,
                                                       jugador.puntos_para_habilidades)
        if ok:
            if jugador.equipo is not None:
                jugador.equipo.gastar(costo)
            else:
                jugador.sumar_puntos(-costo)
            jugador.avisar(mensaje, (255, 214, 64))
            self.sonar("acierto", 0.7)
            jugador.cursor = 0
        else:
            jugador.avisar(mensaje, (245, 130, 120))

    # -- Entrada ------------------------------------------------------------------

    def _tecla_en_partida(self, key):
        """Reparte la tecla al jugador dueño de esa tecla.

        Cada rama sale con `return` SOLO si la tecla era de ese jugador. Antes,
        la rama del jugador con un panel abierto terminaba en un `return` suelto
        que se ejecutaba siempre, incluso cuando la tecla no era suya: mientras
        el jugador 1 tenía algo abierto se tragaba todas las teclas y el
        jugador 2 no podía abrir nada. Al revés no pasaba, porque el jugador 1
        se revisa primero y su rama sí hacía `continue`.
        """
        for jugador in self.jugadores:
            # La votación de la sala oculta va antes que todo (también vota el
            # que está en una celda): misiones/sala_secreta.py.
            if self.sala_secreta is not None and self.sala_secreta.tecla(jugador, key):
                return
            # Escondido manda sobre todo lo demás: la tecla de interactuar es
            # la del minijuego si un alien lo está revisando, y si no, la de
            # salir. Mientras está metido no abre habilidades ni zonas (el celular sí).
            # Encerrado en una celda: no puede hacer nada hasta que lo saquen.
            if jugador.preso is not None or jugador.eliminado:
                if any(jugador.es_tecla(key, a) for a in jugador.teclas):
                    return
                continue

            # Jugando el minijuego de una tarea (juego/tareas.py): las flechas y
            # la tecla de interactuar van al minijuego; las demás lo cierran.
            if tareas.de(jugador) is not None:
                for accion in ("arriba", "abajo", "izquierda", "derecha"):
                    if jugador.es_tecla(key, accion):
                        tareas.tecla(self, jugador, accion)
                        return
                if jugador.es_tecla(key, "interactuar"):
                    tareas.tecla(self, jugador, "ok")
                    return
                if any(jugador.es_tecla(key, a) for a in ("habilidades", "habilidad", "celular", "soltar")):
                    jugador.cerrar_panel()
                    self.sonar("menu_mover", 0.4)
                    return
                if any(jugador.es_tecla(key, a) for a in jugador.teclas):
                    return
                continue

            # En el casillero también se puede sacar el celular (Diego), mientras
            # ningún alien lo esté revisando: con el celular abierto, sus teclas
            # funcionan como afuera (más abajo); al cerrarlo, la tecla de
            # interactuar vuelve a ser la de salir.
            celular_escondido = (jugador.escondido and jugador.minijuego is None
                                 and ((jugador.panel or {}).get("tipo") == "celular"
                                      or (jugador.panel is None and jugador.es_tecla(key, "celular"))))
            if jugador.escondido and not celular_escondido:
                if jugador.es_tecla(key, "interactuar"):
                    if jugador.minijuego is not None:
                        acierto = jugador.minijuego.presionar(jugador)
                        self.sonar("acierto" if acierto else "fallo", 0.6)
                    else:
                        jugador.salir_del_escondite()
                    return
                if any(jugador.es_tecla(key, a) for a in ("habilidades", "habilidad", "celular")):
                    return
                continue

            # Con el celular en el inicio, izquierda/derecha cambian de pestaña.
            if (jugador.panel is not None and jugador.panel.get("tipo") == "celular"
                    and (jugador.es_tecla(key, "izquierda") or jugador.es_tecla(key, "derecha"))):
                if celular.cambiar_pestana(self, jugador, -1 if jugador.es_tecla(key, "izquierda") else 1):
                    jugador.cursor = 0
                    self.sonar("menu_mover", 0.35)
                return

            # El celular (NEXUS): abre, va atrás o cierra. Con otra ventana
            # abierta (una Terminal NEXUS, el teclado de una puerta o del baúl,
            # una nota...), la cierra sin abrir el celular: así quien la abrió
            # sin querer no queda obligado a poner un código (Diego, nov 25).
            # La votación de la sala no se cierra (la maneja sala_secreta.tecla).
            if jugador.es_tecla(key, "celular"):
                if (jugador.panel is not None and jugador.panel.get("tipo") not in ("celular", "votacion")):
                    jugador.cerrar_panel()
                    self.sonar("menu_mover", 0.4)
                elif jugador.panel is not None and jugador.panel.get("tipo") == "celular":
                    celular.volver(self, jugador)
                elif jugador.panel is None:
                    celular.abrir(self, jugador)
                    self.sonar("menu_mover", 0.4)
                return

            # El mapa de la Emisión abierto: la tecla de habilidad o la del
            # árbol lo cierran sin gastar la habilidad.
            if (jugador.panel is not None and jugador.panel.get("tipo") == "emision"
                    and (jugador.es_tecla(key, "habilidad") or jugador.es_tecla(key, "habilidades"))):
                jugador.cerrar_panel()
                return

            if jugador.es_tecla(key, "habilidades"):
                self.alternar_habilidades(jugador)
                return

            if jugador.es_tecla(key, "soltar"):
                if jugador.panel is not None and jugador.panel.get("accion") == "soltar":
                    jugador.cerrar_panel()
                elif not jugador.ocupado:
                    self.soltar(jugador)
                return

            if jugador.es_tecla(key, "habilidad"):
                if (self.en_tutorial and not jugador.ocupado
                        and not self.tutorial.esta_listo(jugador)):
                    # En el tutorial, la tecla de habilidad pasa de paso.
                    self.tutorial.siguiente(jugador)
                    self.sonar("menu_ok", 0.5)
                    if not self.tutorial.activo:
                        self._terminar_tutorial()
                    return
                if not jugador.ocupado:
                    acciones_rol.usar_habilidad(self, jugador)
                return

            if not jugador.ocupado:
                if jugador.es_tecla(key, "interactuar"):
                    # Una tarea con minijuego (fusibles, consola, cápsula,
                    # planta, lo de una noticia de NEXUS): tareas.py.
                    if tareas.intentar(self, jugador):
                        return
                    # Lo de la misión (celdas, puerta, notas, cápsula...) va
                    # primero; después zona, estación de su rol y escondite.
                    if self.eventos is not None and self.eventos.caja_cerca(jugador):
                        jugador.avisar("Tengo que mantener la tecla para cambiar los fusibles.", (255, 214, 64))
                        return
                    if self.eventos is not None and self.eventos.caja_falsa_cerca(jugador):
                        jugador.avisar("Esta caja está bien. Hay que buscar la que parpadea en rojo.",
                                       (245, 130, 120))
                        return
                    if puertas.panel_cerca(self.puertas_dobles, jugador) is not None:
                        jugador.avisar("Tengo que mantener la tecla aquí mientras otro mantiene el otro panel.",
                                       (255, 214, 64))
                        return
                    if self.guardia_planta is not None and self.guardia_planta.interactuar(jugador):
                        return
                    if self.sala_secreta is not None and self.sala_secreta.interactuar(jugador):
                        return
                    if self.mision is not None and self.mision.interactuar(jugador):
                        return
                    if self.infiltrado is not None and self.infiltrado.interactuar(jugador):
                        return
                    estacion = (None if self.zona_bajo(jugador)
                                else acciones_rol.estacion_bajo(self, jugador))
                    escondite = (None if self.zona_bajo(jugador) or estacion
                                 else self.escondite_bajo(jugador))
                    ocupado = (None if escondite or estacion or self.zona_bajo(jugador)
                               else self.escondite_con_prisionero(jugador))
                    if estacion is not None:
                        acciones_rol.usar_estacion(self, jugador, estacion)
                    elif escondite is not None and escondite.get("candado"):
                        jugador.avisar("El casillero tiene candado.", (245, 130, 120))
                    elif escondite is not None:
                        jugador.esconderse(escondite)
                    elif ocupado is not None:
                        jugador.avisar(f"Ocupado: {ocupado['npc'].usuario} se metió aquí por el rumor "
                                       "de los casilleros. Tengo que desmentirlo en NEXUS.", (245, 130, 120))
                    elif self.zona_bajo(jugador) is None and self.npcs is not None:
                        self.npcs.hablar(jugador)     # "¿vienes conmigo?" (npcs.py)
                    else:
                        self.interactuar(jugador)
                    return
                continue  # no era suya: que la vea el siguiente

            # Un mosaico (la Terminal NEXUS): se recorre en dos dimensiones.
            filas = (jugador.panel or {}).get("filas")
            if filas:
                for nombre, dfila, dcol in (("arriba", -1, 0), ("abajo", 1, 0),
                                            ("izquierda", 0, -1), ("derecha", 0, 1)):
                    if jugador.es_tecla(key, nombre):
                        jugador.cursor = mover_en_mosaico(filas, jugador.cursor, dfila, dcol)
                        self.sonar("menu_mover", 0.35)
                        return
            total = self._total_opciones(jugador)
            if jugador.es_tecla(key, "arriba"):
                jugador.mover_cursor(-1, total)
                self.sonar("menu_mover", 0.35)
                return
            if jugador.es_tecla(key, "abajo"):
                jugador.mover_cursor(1, total)
                self.sonar("menu_mover", 0.35)
                return
            if jugador.es_tecla(key, "interactuar"):
                self.sonar("menu_ok", 0.4)
                self.confirmar(jugador)
                return
            # Tampoco era suya aunque tenga un panel abierto: se sigue buscando.

    def _total_opciones(self, jugador):
        panel = jugador.panel or {}
        if panel.get("tipo") == "habilidades":
            return len(jugador.arbol.opciones())
        return len(panel.get("opciones", []))

    # -- Loop principal -------------------------------------------------------------

    def run(self):
        while self.running:
            dt = min(self.clock.tick(DEFAULT_FPS), DT_MAXIMO_MS)
            self._cuadro_seguro(dt)
        pygame.quit()
        sys.exit()

    def _cuadro_seguro(self, dt):
        """Blindaje para la feria: un error raro ya no cierra el juego (y deja
        a la fila esperando); se anota y se vuelve al menú."""
        try:
            self._cuadro(dt)
        except Exception as error:
            self._fallo(error)

    def _cuadro(self, dt):
        """Un cuadro del juego: eventos, actualizar, dibujar y mostrar."""
        if self.mostrar_fps and self.cazar_tirones:
            self.diagnostico.empezar()
        t_eventos = time.perf_counter()
        self.mandos.muestrear()          # centro del stick de los mandos recién conectados
        self._manejar_eventos()
        self._sonido_de_fondo()
        t0 = time.perf_counter()
        if self.current_screen == "partida" and self.transitions.is_idle():
            if self.pausa is not None:
                self.pausa.actualizar(dt)   # el juego queda congelado
            elif self.admin is not None:
                pass                        # menú de admin: también congelado
            else:
                self._actualizar_partida(dt)
        self._actualizar_carga(dt)
        self._actualizar_intro(dt)
        self._actualizar_demo(dt)
        self.transitions.update(self, dt)
        t1 = time.perf_counter()
        self._usar_lienzo(self._lienzo_reducido())
        self._dibujar()
        t2 = time.perf_counter()
        if self.mostrar_fps:
            self._medir_cuadro(dt, (t1 - t0) * 1000, (t2 - t1) * 1000)
        self._presentar_lienzo()
        pygame.display.flip()
        if self.segunda is not None:
            self.segunda.mostrar()
        # (sin F3 no hay perfil y esto no hace nada)
        self.diagnostico.terminar(self, {"eventos": (t0 - t_eventos) * 1000,
                                         "actualizar": (t1 - t0) * 1000,
                                         "dibujar": (t2 - t1) * 1000,
                                         "flip": (time.perf_counter() - t2) * 1000})

    # -- La cinemática de apertura (screens/cinematica.py) -----------------------------------

    def abrir_intro(self):
        """La historia de los niños con [H] desde el menú (al empezar cada
        partida la abre empezar_carga)."""
        from screens.cinematica import Cinematica
        self.intro = Cinematica(sonar=self.sonar)
        self._intro_antes_de_partida = False
        self.current_screen = "intro"

    def _actualizar_intro(self, dt):
        if self.current_screen != "intro":
            return
        if self.intro is None or self.intro.terminada:
            self.intro = None
            if not self.transitions.is_idle():
                return
            if getattr(self, "_intro_antes_de_partida", False):
                self._intro_antes_de_partida = False
                carga = self.carga
                if carga is not None and carga["listo"] and carga["error"] is None:
                    # Ya está armada: a jugar.
                    self.carga, self.carga_final = None, None
                    self._sincronizar_mandos()
                    self.transitions.request(self, "partida", estilo="glitch")
                else:
                    # Todavía no (o falló): la pantalla de carga se encarga, sin
                    # volver a esperar su tiempo mínimo.
                    if carga is not None:
                        carga["ms"] = max(carga["ms"], self.MIN_CARGA_MS)
                    self.transitions.request(self, "cargando")
            else:
                self.transitions.request(self, "menu")
            return
        self.intro.actualizar(dt)

    # -- La pantalla de atracción (juego/demo.py) ------------------------------------------

    def _actualizar_demo(self, dt):
        """El menú quieto un rato -> la demo; y la demo: partida -> ranking -> menú."""
        if self.demo is None:
            if (self.demo_permitida and feria.ACTIVO and self.current_screen == "menu"
                    and self.opciones_menu is None
                    and self.carga is None and self.transitions.is_idle()):
                self._menu_quieto_ms += dt
                if self._menu_quieto_ms >= demo_feria.ESPERA_MENU_S * 1000:
                    self._entrar_demo()
            else:
                self._menu_quieto_ms = 0
            return
        d = self.demo
        d.ms += dt
        if d.salir and self.carga is None:
            self.salir_demo()             # (tocaron algo mientras cargaba)
            return
        if d.parte == "partida" and self.current_screen == "partida" and self.transitions.is_idle():
            if d.ms >= demo_feria.PARTIDA_S * 1000:
                self._demo_al_ranking()
        elif d.parte == "ranking" and self.current_screen == "ranking" and self.transitions.is_idle():
            if d.ms >= demo_feria.RANKING_S * 1000:
                self.salir_demo()

    def _entrar_demo(self):
        import random
        guardado = {"cantidad_jugadores": self.cantidad_jugadores, "dificultad": self.dificultad,
                    "esquemas": list(self.esquemas), "minijuegos": self.minijuegos}
        self.demo = demo_feria.Demo(guardado)
        self.cantidad_jugadores = demo_feria.JUGADORES
        self.esquemas = list(range(demo_feria.JUGADORES))
        self.abrir_seleccion_roles(ir=False)
        for estado, rol in zip(self.seleccion_roles,
                               random.sample([r["nombre"] for r in ROLES], demo_feria.JUGADORES)):
            estado["rol"], estado["listo"] = rol, True
        self.dificultad = Dificultad("facil")
        self.minijuegos = False          # (el piloto mantiene la tecla: no juega minijuegos)
        self.empezar_carga()

    def _preparar_demo(self):
        """Al final de armar una partida de demo (en el hilo de la carga)."""
        if self.demo is None:
            return
        self.admin_usado = True           # no anota logros
        # Nadie los atrapa: en la demo los aliens persiguen igual, pero si
        # caían a la celda se pasaban la demo en la Prisión.
        self.admin_invencible = True
        if self.tutorial is not None:
            self.saltar_tutorial()
        self.presentacion = None
        self.demo.empezar_partida(self)

    def _demo_al_ranking(self):
        self.demo.parte, self.demo.ms = "ranking", 0
        for jugador in self.jugadores:
            jugador.cerrar_panel()
        self.abrir_ranking(anterior="menu")

    def salir_demo(self):
        """Alguien tocó algo: al menú. Si todavía estaba cargando, en cuanto termine."""
        if self.demo is None:
            return
        if self.carga is not None:
            self.demo.salir = True
            return
        self._restaurar_demo()
        self.transitions = TransitionManager()
        self.current_screen = "menu"
        self._menu_quieto_ms = 0

    def _restaurar_demo(self):
        g = self.demo.guardado
        self.demo = None
        self.cantidad_jugadores = g["cantidad_jugadores"]
        self.dificultad = g["dificultad"]
        self.esquemas = g["esquemas"]
        self.minijuegos = g["minijuegos"]
        for jugador in self.jugadores:
            jugador.cerrar_panel()

    # -- El ranking (juego/ranking.py, screens/ranking.py) ---------------------------------

    def abrir_ranking(self, anterior="menu"):
        self.ranking_entradas = ranking.cargar()
        ultima = ranking.agregar.ultima
        self.ranking_resaltar = ultima.get("id") if ultima else None
        self.pantalla_anterior = anterior
        self.transitions.request(self, "ranking")

    # -- Blindaje (la feria) -------------------------------------------------------------

    MAX_FALLOS = 8              # tantos en FALLOS_EN_S segundos: ya no tiene arreglo, se cierra
    FALLOS_EN_S = 10

    def _fallo(self, error):
        """Un cuadro se cayó: se anota en Guardado/errores.txt y se vuelve al
        menú con un aviso. Si sigue fallando una y otra vez (también en el
        menú), se deja caer: así no se queda en un bucle de errores."""
        import traceback
        ahora = time.time()
        self._errores = [t for t in self._errores if ahora - t < self.FALLOS_EN_S] + [ahora]
        texto = traceback.format_exc()
        print(texto, file=sys.stderr)
        try:
            ruta = RUTA_ERRORES
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "a", encoding="utf-8") as fh:
                fh.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} · pantalla {self.current_screen}"
                         f" · dificultad {getattr(self.dificultad, 'clave', None)}\n{texto}")
        except OSError:
            pass
        if len(self._errores) >= self.MAX_FALLOS:
            raise error
        self.volver_al_menu("Algo falló y volvimos al menú (quedó anotado en Guardado/errores.txt).")

    def volver_al_menu(self, aviso=None):
        """De donde sea, al menú, sin resultados ni logros (el error de arriba,
        F12 dos veces, salir de la demo)."""
        if self.demo is not None:
            self._restaurar_demo()
        self.pausa = self.admin = None
        self.opciones_menu = None
        self.iniciales = None
        self.presentacion = None
        if self.carga is not None:
            # (el otro hilo sigue armando la partida: cuando termine, nadie la usa)
            self.carga["abandonada"] = True
            self.carga = None
        self.transitions = TransitionManager()
        self.current_screen = "menu"
        self._menu_quieto_ms = 0
        self.aviso_menu = (aviso, pygame.time.get_ticks() + 6000) if aviso else None
        try:
            audio_manager.parar_bucle()
            audio_manager.parar_musica()
        except Exception:
            pass

    def _medir_cuadro(self, dt, ms_actualizar, ms_dibujar):
        """F3: FPS y milisegundos de actualizar/dibujar arriba a la derecha.
        Los tirones (cuadros de más de 40 ms) los anota juego/diagnostico.py
        en la consola y en Guardado/tirones.txt, con lo que los causó."""
        suave = self._tiempos_cuadro
        suave[0] += (ms_actualizar - suave[0]) * 0.1
        suave[1] += (ms_dibujar - suave[1]) * 0.1
        texto = (f"{self.clock.get_fps():.0f} FPS  ·  actualizar {suave[0]:.1f} ms  ·  "
                 f"dibujar {suave[1]:.1f} ms")
        if self.cazar_tirones:
            texto += (f"  ·  tirones: {self.diagnostico.tirones}  ·  cuadro típico "
                      f"{self.diagnostico.tipico:.0f} ms (perfilando)")
        imagen = self.small_font.render(texto, True, (240, 240, 240))
        fondo = pygame.Rect(0, 0, imagen.get_width() + 12, imagen.get_height() + 6)
        fondo.topright = (self.ancho - 6, 6)
        pygame.draw.rect(self.screen, (10, 12, 20), fondo)
        self.screen.blit(imagen, (fondo.x + 6, fondo.y + 3))

    def _sonido_de_fondo(self):
        """El zumbido de la nave suena durante la partida; se calla en los
        apagones (las máquinas se apagan) y baja en la pausa."""
        audio_manager.sonando_voz        # (al terminar una voz, la música vuelve a su volumen)
        if self.current_screen == "partida" and self.mundo is not None:
            if audio_manager.sonando_cancion:
                audio_manager.parar_cancion()
            if self.eventos is not None and self.eventos.apagon:
                volumen = 0.0
            else:
                volumen = 0.12 if self.pausa is not None else 0.35
            audio_manager.bucle("ambiente", volumen)
            # Encima, la música: de tensión si un alien persigue a alguien, en
            # un apagón o en la huida a la cápsula; si no, la tranquila.
            sala = self.sala_secreta
            if sala is not None and sala.estado in ("dialogo", "espera"):
                # Al ver a los niños: la música tranquila, bajita.
                audio_manager.musica("musica_calma", 0.08 if self.pausa is not None else 0.2)
            else:
                audio_manager.musica("musica_tension" if self._hay_tension() else "musica_calma",
                                     0.1 if self.pausa is not None else 0.3)
        else:
            if audio_manager.sonando_bucle:
                audio_manager.parar_bucle()
            # En los resultados, la música de ese final (juego/musica_final.py).
            from juego import musica_final
            if self.current_screen == "resultados":
                musica_final.actualizar(self.mision)
            else:
                musica_final.parar()
            if self.current_screen in SIN_MUSICA_MENU:
                if audio_manager.sonando_musica:
                    audio_manager.parar_musica()
            else:
                # Menú, Opciones, cuántos juegan, dificultad, roles, ranking,
                # logros, ayuda, créditos y la carga: la música del menú
                # (Audio/SFX/musica_menu.ogg/.wav/.mp3; sin el archivo, nada).
                audio_manager.musica("musica_menu", VOLUMEN_MUSICA_MENU)

    def _hay_tension(self):
        """¿Toca la música de tensión? Se queda unos segundos después de que
        pasa el peligro, para no cambiar de música a cada rato."""
        ahora = pygame.time.get_ticks()
        peligro = False
        if not self.en_tutorial:
            peligro = (self.sin_luz
                       or getattr(self.mision, "fase", None) == "huida"
                       or any(a.accion in ("PERSEGUIR", "ATRAPAR", "REVISAR_ESCONDITE")
                              for a in self._aliens_a_la_vista()))
        if peligro:
            self._tension_hasta = ahora + 6000
        return ahora < getattr(self, "_tension_hasta", 0)

    def _manejar_eventos(self):
        for evento in pygame.event.get():
            if self._pantalla_real is not None and hasattr(evento, "pos"):
                # (dibujando en el lienzo chico: el mouse, a sus coordenadas)
                datos = dict(evento.dict)
                datos["pos"] = self._a_lienzo(evento.pos)
                evento = pygame.event.Event(evento.type, datos)
            if evento.type in EVENTOS_ACTIVIDAD:
                self._menu_quieto_ms = 0        # (alguien está ahí: nada de demo)
            if evento.type == pygame.QUIT:
                self.running = False
            elif self.current_screen == "intro" and self.intro is not None:
                # La cinemática de apertura: solo Esc la salta (o, en un mando,
                # el botón que hace de Esc: B o START). Antes cualquier tecla,
                # botón o clic, y se saltaba sin querer (Diego, nov 25).
                if evento.type == pygame.KEYDOWN and evento.key == pygame.K_ESCAPE:
                    self.intro.saltar()
                elif evento.type in EVENTOS_CONEXION:
                    self.mandos.evento(evento)
                    self._sincronizar_mandos()
                elif evento.type in EVENTOS_ENTRADA:
                    if any(accion in ("volver", "pausa") for _, accion in self.mandos.evento(evento)):
                        self.intro.saltar()
            elif self.demo is not None and evento.type in EVENTOS_SALIR_DEMO:
                # Cualquier tecla, botón o clic: de la demo al menú, a jugar.
                self.salir_demo()
            elif self.segunda is not None and evento.type == getattr(pygame, "WINDOWCLOSE", -1):
                # Con dos ventanas, cerrar la principal (Alt+F4) ya no manda
                # QUIT (queda la otra abierta): se sale igual.
                if not self.segunda.es_suyo(evento):
                    self.running = False
            elif (self.segunda is not None and self.segunda.es_suyo(evento)
                  and evento.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)):
                continue        # el mouse en la otra pantalla no cuenta
            elif evento.type in EVENTOS_CONEXION:
                # Conectar o desconectar un mando se anota siempre, también
                # mientras carga: antes ahí se tiraba el evento, el mando que se
                # desconectaba seguía ocupando su lugar y, al reconectarlo, ya
                # no había lugar para él (el jugador quedaba sin control).
                self.mandos.evento(evento)
                self._sincronizar_mandos()
            elif self.carga is not None:
                continue        # cargando: no se toca nada mientras el otro hilo arma la partida
            elif evento.type == pygame.KEYDOWN:
                self.texto_tecla = getattr(evento, "unicode", "") or ""   # (lo que escribe: el nombre del ranking)
                try:
                    self._manejar_tecla(evento.key)
                finally:
                    self.texto_tecla = ""
            elif evento.type == pygame.MOUSEBUTTONDOWN and evento.button == 1:
                self._manejar_click(evento.pos)
            elif evento.type == pygame.MOUSEMOTION and self.current_screen == "menu":
                self._mouse_en_menu(evento.pos)
            elif evento.type == getattr(pygame, "MOUSEWHEEL", -1):
                if self._viendo_logros():
                    dibujo_logros.rueda(evento.y)       # desplaza el árbol de logros
            elif evento.type == pygame.MOUSEMOTION and self._viendo_logros() and self.pausa is None:
                # Menú > Logros y "Ver logros" de los resultados: el mouse encima selecciona
                # (en la pausa lo hace MenuPausa.mover_mouse, abajo).
                rects = (self.catalogo_rects if self.current_screen == "logros"
                         else self.resultados_rects_logros)
                for nodo, rect in rects.items():
                    if rect.collidepoint(evento.pos):
                        if self.current_screen == "logros":
                            self.catalogo_nodo = nodo
                        else:
                            self.resultados_nodo = nodo
            elif evento.type == pygame.MOUSEMOTION and self.current_screen == "partida":
                if self.admin is not None:
                    i = self.admin.opcion_en(evento.pos)
                    if i is not None:
                        self.admin.cursor = i
                elif self.pausa is not None:
                    self.pausa.mover_mouse(evento.pos)
                else:
                    self._mouse_en_mapa(evento.pos)
            elif evento.type in EVENTOS_ENTRADA:
                # JOY* y CONTROLLER* (mandos.py decide cuál cuenta de cada mando).
                for puesto, accion in self.mandos.evento(evento):
                    self._tecla_mando(puesto, accion)

    def _viendo_logros(self):
        """¿Está abierto el árbol de logros (pausa, menú o resultados)?"""
        if self.current_screen == "logros":
            return self.catalogo_logros is not None and not self.transitions.active
        if self.current_screen == "resultados":
            return self.resultados_vista == "logros"
        return (self.current_screen == "partida" and self.pausa is not None
                and self.pausa.vista == "logros")

    def _tecla_mando(self, puesto, accion):
        """Un botón del mando: en partida y en la selección de rol es la tecla
        virtual de ese jugador; en los menús hace de flechas, Enter y Esc."""
        if self.admin is not None:
            return          # el menú de admin se maneja con el teclado y el mouse
        if self.current_screen == "controles":
            # Aquí el mando es suyo: A lo toma (o lo suelta), B vuelve.
            if accion in ("interactuar", "pausa"):
                self.tomar_esquema(puesto)
            elif accion == "volver":
                if puesto in self.esquemas:
                    self.tomar_esquema(puesto)
                elif not self.transitions.active:
                    self.abrir_dificultad()
            return
        if (self.current_screen == "partida" and self.pausa is None and self.presentacion is not None
                and self.presentacion.abierta):
            if accion in ("interactuar", "habilidad", "volver", "pausa"):
                self.presentacion.cerrar()
            return
        if (self.current_screen == "partida" and (self.pausa is not None or accion == "pausa")
                or self.current_screen == "resultados"):
            # START abre la pausa; con la pausa abierta el mando la maneja
            # como en los menús (cruceta, A para aceptar, B o START para volver).
            tecla = {"arriba": pygame.K_UP, "abajo": pygame.K_DOWN,
                     "izquierda": pygame.K_LEFT, "derecha": pygame.K_RIGHT,
                     "interactuar": pygame.K_RETURN, "volver": pygame.K_ESCAPE,
                     "pausa": pygame.K_ESCAPE}.get(accion)
            if tecla is not None:
                self._manejar_tecla(tecla)
            return
        if accion in ("izquierda", "derecha"):
            # Fuera del árbol de logros solo sirven para las pestañas del celular
            # (y para el minijuego de una tarea, tareas.py).
            jugador = next((j for j in self.jugadores if j.esquema == puesto), None)
            if self.current_screen == "partida" and jugador is not None and tareas.de(jugador) is not None:
                self._manejar_tecla(tecla_virtual(puesto, accion))
                return
            if (self.current_screen == "partida" and jugador is not None and jugador.panel
                    and jugador.panel.get("tipo") == "votacion"):
                # La votación de la sala oculta (misiones/sala_secreta.py): con
                # el mando también se escoge con izquierda/derecha. Antes aquí
                # se perdía y con mando no se podía cambiar el voto (Joseph, nov 24).
                self._manejar_tecla(tecla_virtual(puesto, accion))
                return
            if (self.current_screen == "partida" and jugador is not None and jugador.panel
                    and jugador.panel.get("tipo") == "celular"):
                if celular.cambiar_pestana(self, jugador, -1 if accion == "izquierda" else 1):
                    jugador.cursor = 0
                    self.sonar("menu_mover", 0.35)
            return
        if accion == "pausa":
            accion = "volver" if self.current_screen == "roles" else "interactuar"
        if self.current_screen in ("partida", "roles"):
            if accion == "volver":
                jugador = next((j for j in self.jugadores if j.esquema == puesto), None)
                if self.current_screen == "partida" and jugador is not None and jugador.ocupado:
                    if jugador.panel is not None and jugador.panel.get("tipo") == "celular":
                        celular.volver(self, jugador)      # B en el celular: atrás
                    else:
                        jugador.cerrar_panel()
                elif self.current_screen == "partida" and jugador is not None:
                    # Caminando, B suelta algo del inventario.
                    self._manejar_tecla(tecla_virtual(puesto, "soltar"))
                return
            self._manejar_tecla(tecla_virtual(puesto, accion))
            return
        tecla = {"arriba": pygame.K_UP, "abajo": pygame.K_DOWN,
                 "interactuar": pygame.K_RETURN}.get(accion)
        if accion == "volver" and self.current_screen != "menu":
            tecla = pygame.K_ESCAPE   # en el menú, Esc cierra el juego: ahí B no hace nada
        if tecla is not None:
            self._manejar_tecla(tecla)

    def _sincronizar_mandos(self):
        """Se conectó o desconectó un mando con la partida andando."""
        if self.current_screen == "controles":
            # El mando que alguien ya había tomado y se desconectó queda libre:
            # si no, ese jugador entraba a la partida con un mando que no está
            # (y desde el teclado no había cómo soltarlo).
            self.esquemas = [None if e in PUESTOS_CON_MANDO and not self.mandos.hay_mando(e) else e
                             for e in self.esquemas]
        for jugador in self.jugadores:
            if jugador.esquema in PUESTOS_CON_MANDO:
                tenia = jugador.con_mando
                jugador.con_mando = self.mandos.hay_mando(jugador.esquema)
                # Se le desconectó el que tenía (y no ha vuelto): mientras
                # tanto la misión no da la partida por perdida (mision.actualizar).
                jugador.mando_desconectado = not jugador.con_mando and (
                    tenia or getattr(jugador, "mando_desconectado", False))
                jugador.puede_moverse = jugador.con_mando and not jugador.eliminado
                jugador.controles_nombre = (f"Mando {jugador.esquema - 1}" if jugador.con_mando
                                            else NOMBRE_CONTROLES[jugador.esquema])

    def _manejar_tecla(self, key):
        if key == pygame.K_F12:
            # La tecla escondida de la feria: F12 dos veces seguidas vuelve al
            # menú desde donde sea (sin resultados ni logros).
            ahora = pygame.time.get_ticks()
            if ahora - self._f12 < 1500:
                self._f12 = 0
                self.volver_al_menu("Reiniciado (F12 F12).")
            else:
                self._f12 = ahora
            return
        if key == pygame.K_F11:
            self.alternar_pantalla_completa()
            return
        if key == pygame.K_F9:
            self.alternar_dos_pantallas()
            return
        if key == pygame.K_F1:
            self.alternar_admin()
            return
        if self.admin is not None:
            self._tecla_admin(key)
            return
        if key == pygame.K_F3:
            # Tres pasos: FPS solo (lo que de verdad va el juego) -> FPS y
            # cazador de tirones (perfila cada cuadro: todo va un poco más
            # lento) -> apagado.
            if not self.mostrar_fps:
                self.mostrar_fps, self.cazar_tirones = True, False
            elif not self.cazar_tirones:
                self.cazar_tirones = True
            else:
                self.mostrar_fps = self.cazar_tirones = False
            return
        if self.transitions.active:
            return
        menu_principal = self.current_screen == "menu" and self.opciones_menu is None
        if menu_principal:
            pass                # (el menú principal suena abajo, solo si algo cambia)
        elif self.current_screen in ("menu", "cantidad", "dificultad", "roles", "resultados") or (
                self.current_screen == "partida" and self.pausa is not None):
            if key in TECLAS_MOVER_MENU:
                self.sonar("menu_mover", 0.5)
            elif key in TECLAS_OK_MENU:
                self.sonar("menu_ok", 0.6)

        if self.current_screen == "menu" and self.opciones_menu is not None:
            self._accion_pausa(self.opciones_menu.tecla(pygame.K_RETURN if key == pygame.K_e else key))
        elif self.current_screen == "menu":
            if key in (pygame.K_UP, pygame.K_w):
                self.menu_selected = (self.menu_selected - 1) % len(self.menu_buttons)
                self.sonar("menu_mover", VOLUMEN_MENU_MOVER)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.menu_selected = (self.menu_selected + 1) % len(self.menu_buttons)
                self.sonar("menu_mover", VOLUMEN_MENU_MOVER)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.sonar("menu_ok", VOLUMEN_MENU_OK)
                self._activar_opcion_menu(self.menu_buttons[self.menu_selected].action)
            elif key == pygame.K_h:
                self.abrir_intro()          # la cinemática de la historia otra vez
            elif key == pygame.K_ESCAPE:
                self.running = False

        elif self.current_screen == "cantidad":
            if key in (pygame.K_UP, pygame.K_w):
                self.cantidad_seleccionada = (self.cantidad_seleccionada - 1) % len(OPCIONES)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.cantidad_seleccionada = (self.cantidad_seleccionada + 1) % len(OPCIONES)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.confirmar_cantidad()
            elif key == pygame.K_ESCAPE:
                self.transitions.request(self, "menu")

        elif self.current_screen == "dificultad":
            if key in (pygame.K_UP, pygame.K_w):
                self.dificultad_seleccionada = (self.dificultad_seleccionada - 1) % len(DIFICULTADES)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.dificultad_seleccionada = (self.dificultad_seleccionada + 1) % len(DIFICULTADES)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.confirmar_dificultad()
            elif key == pygame.K_ESCAPE:
                self.transitions.request(self, "cantidad")

        elif self.current_screen == "controles":
            self._tecla_en_controles(key)

        elif self.current_screen == "roles":
            if key == pygame.K_ESCAPE:
                # Con mandos, atrás es escoger controles; sin mandos, la dificultad.
                if self.mandos.por_puesto:
                    self.abrir_controles()
                else:
                    self.abrir_dificultad()
            else:
                self._tecla_en_seleccion(key)

        elif self.current_screen == "partida" and self.pausa is not None:
            self._accion_pausa(self.pausa.tecla(key))

        elif self.current_screen == "partida" and self.presentacion is not None and self.presentacion.abierta:
            # La ventana del alien nuevo (Fácil): la cierra cualquiera.
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE) or any(
                    j.es_tecla(key, accion) for j in self.jugadores for accion in ("interactuar", "habilidad")):
                self.presentacion.cerrar()

        elif self.current_screen == "partida":
            # Hitboxes, árbol del alien y campo de visión van en Pausa > Opciones.
            if key == pygame.K_ESCAPE:
                self.pausa = MenuPausa(self)
                self.sonar("pausa", 0.6)
            else:
                self._tecla_en_partida(key)

        elif self.current_screen == "resultados":
            self._tecla_resultados(key)

        elif self.current_screen == "logros":
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_BACKSPACE, pygame.K_ESCAPE):
                self.transitions.request(self, "menu")
            elif self.catalogo_logros is not None:
                self.catalogo_nodo = mover_en_logros(self.catalogo_logros, self.catalogo_nodo, key)

        elif self.current_screen in ("ayuda", "creditos"):
            if key in (pygame.K_RETURN, pygame.K_BACKSPACE, pygame.K_ESCAPE):
                self.transitions.request(self, self.pantalla_anterior)

        elif self.current_screen == "ranking":
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_BACKSPACE, pygame.K_ESCAPE, pygame.K_e):
                self.transitions.request(self, "menu")

    # -- Pantalla de resultados ------------------------------------------------------

    def _reiniciar_resultados(self):
        self.resultados_vista = "resumen"     # o "logros": el árbol completo, o "album" (screens/album.py)
        self.album_sel = 0
        self.album_rects = []
        self.resultados_sel = 0
        self.resultados_nodo = None
        self.resultados_rects = []
        self.resultados_rects_logros = {}

    def _tecla_resultados(self, key):
        # Durante la escena del final (screens/final.py), solo Esc la salta (en
        # un mando, B o START, que llegan como Esc); las demás teclas, nada.
        from screens import resultados as pantalla_resultados
        if self.resultados_vista == "resumen" and pantalla_resultados.en_intro():
            if key == pygame.K_ESCAPE:
                pantalla_resultados.saltar_intro()
            return
        if self.iniciales is not None and not self.iniciales.hecho and self.resultados_vista == "resumen":
            self.iniciales.teclear(key, getattr(self, "texto_tecla", ""), self, TECLAS_INICIALES)
            return
        if self.resultados_vista == "logros":
            if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.resultados_vista = "resumen"
            else:
                self.resultados_nodo = mover_en_logros(self.logros.arbol, self.resultados_nodo, key)
            return
        if self.resultados_vista == "album":
            from screens import album
            if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.resultados_vista = "resumen"
            else:
                self.album_sel = album.mover(self.album_sel, key, len(album.fotos_del_equipo(self.nexus)),
                                             album.columnas_para(self.screen.get_size()))
            return
        opciones = opciones_resultados(self.logros, self.nexus)
        if key in (pygame.K_LEFT, pygame.K_UP, pygame.K_a, pygame.K_w):
            self.resultados_sel = (self.resultados_sel - 1) % len(opciones)
        elif key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_d, pygame.K_s):
            self.resultados_sel = (self.resultados_sel + 1) % len(opciones)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._activar_resultados(opciones[self.resultados_sel % len(opciones)][1])
        elif key == pygame.K_ESCAPE:
            self._activar_resultados("menu")

    def _activar_resultados(self, accion):
        if accion == "logros" and self.logros is not None:
            self.resultados_vista = "logros"
            self.resultados_nodo = self.logros.arbol.raiz
        elif accion == "album":
            self.resultados_vista = "album"
            self.album_sel = 0
        elif accion == "menu":
            self.transitions.request(self, "menu")

    def _click_resultados(self, pos):
        from screens import resultados as pantalla_resultados
        if self.resultados_vista == "resumen" and pantalla_resultados.en_intro():
            return          # (un clic ya no salta la escena del final: solo Esc)
        if self.iniciales is not None and not self.iniciales.hecho:
            return          # (primero las iniciales: con el teclado o el mando)
        if self.resultados_vista == "logros":
            for nodo, rect in self.resultados_rects_logros.items():
                if rect.collidepoint(pos):
                    self.resultados_nodo = nodo
            return
        if self.resultados_vista == "album":
            for i, rect in self.album_rects:
                if rect.collidepoint(pos):
                    self.album_sel = i
            return
        for i, rect in enumerate(self.resultados_rects):
            if rect.collidepoint(pos):
                self.resultados_sel = i
                self._activar_resultados(opciones_resultados(self.logros, self.nexus)[i][1])
                return

    def cambiar_idioma(self, signo=1):
        """Español <-> inglés (Menú > Opciones y Pausa > Opciones)."""
        idioma.cambiar(idioma.siguiente(signo))

    def _accion_pausa(self, accion):
        """Lo que pidió el menú de pausa (pausa.py), o el de Menú > Opciones."""
        if accion == "cerrar":
            self.opciones_menu = None
        elif accion == "continuar":
            self.pausa = None
        elif accion == "terminar":
            self.pausa = None
            for jugador in self.jugadores:
                jugador.cerrar_panel()
            self.transitions.request(self, "menu")
        elif accion == "pantalla_completa":
            self.alternar_pantalla_completa()
        elif accion == "idioma":
            self.cambiar_idioma()

    def _jugador_con_mapa_en(self, pos):
        """(jugador, punto del mundo) si `pos` cae en el mapa de la Emisión de
        alguien, o (None, None).

        Solo los de la pantalla principal: el mouse de la otra no cuenta
        (_manejar_eventos) y el `rect_mapa` de quien juega allá está en
        coordenadas de esa pantalla. Con la ventana del alien nuevo abierta
        el juego está detenido: tampoco."""
        if self.presentacion is not None and self.presentacion.abierta:
            return None, None
        for jugador in self._reparto_pantallas()[0]:
            panel = jugador.panel
            if panel is None or panel.get("tipo") != "emision" or "rect_mapa" not in panel:
                continue
            rect, escala = panel["rect_mapa"], panel["escala_mapa"]
            if rect.collidepoint(pos):
                return jugador, ((pos[0] - rect.x) / escala, (pos[1] - rect.y) / escala)
        return None, None

    # -- Menú de admin (F1) -------------------------------------------------------------

    def alternar_admin(self):
        """F1 en la partida abre (o cierra) el menú de admin (juego/admin.py)."""
        if self.admin is not None:
            self.admin = None
            return
        if (self.current_screen == "partida" and self.mundo is not None and self.pausa is None
                and not self.transitions.active):
            self.admin = MenuAdmin(self)
            self.sonar("pausa", 0.5)

    def _tecla_admin(self, key):
        if key == pygame.K_ESCAPE:
            self.admin = None
        elif key in (pygame.K_UP, pygame.K_w):
            self.admin.mover(-1)
            self.sonar("menu_mover", 0.5)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.admin.mover(1)
            self.sonar("menu_mover", 0.5)
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_e, pygame.K_SPACE):
            self._activar_admin()

    def _activar_admin(self, i=None):
        """Hace lo escogido, cierra el menú y avisa a todos qué pasó."""
        mensaje = self.admin.activar(i)
        self.admin = None
        self.sonar("menu_ok", 0.6)
        for jugador in self.jugadores:
            jugador.avisar(f"[Admin] {mensaje}", (236, 120, 120))

    def _mouse_en_mapa(self, pos):
        jugador, punto = self._jugador_con_mapa_en(pos)
        if jugador is not None:
            jugador.panel["cursor_mapa"] = [punto[0], punto[1]]

    def _manejar_click(self, pos):
        if self.current_screen == "ranking":
            if not self.transitions.active:
                self.transitions.request(self, "menu")
            return
        if self.current_screen == "partida":
            if self.admin is not None:
                i = self.admin.opcion_en(pos)
                if i is not None:
                    self._activar_admin(i)
                return
            if self.pausa is not None:
                if not self.transitions.active:
                    self._accion_pausa(self.pausa.click(pos))
                return
            jugador, punto = self._jugador_con_mapa_en(pos)
            if jugador is not None:
                acciones_rol.poner_emision(self, jugador, punto)
            return
        if self.current_screen == "resultados" and not self.transitions.active:
            self._click_resultados(pos)
            return
        # Cuántos juegan y la dificultad también se escogen con el mouse.
        if self.current_screen in ("cantidad", "dificultad") and not self.transitions.active:
            for i, rect in enumerate(getattr(self, "rects_opciones", ())):
                if rect.collidepoint(pos):
                    self.sonar("menu_ok", 0.6)
                    if self.current_screen == "cantidad":
                        self.cantidad_seleccionada = i
                        self.confirmar_cantidad()
                    else:
                        self.dificultad_seleccionada = i
                        self.confirmar_dificultad()
                    return
            return
        if self.current_screen == "logros" and not self.transitions.active:
            for nodo, rect in self.catalogo_rects.items():
                if rect.collidepoint(pos):
                    self.catalogo_nodo = nodo
            return
        if self.current_screen != "menu" or self.transitions.active:
            return
        if self.opciones_menu is not None:
            accion = self.opciones_menu.click(pos)
            if accion is not None or any(r.collidepoint(pos) for r in self.opciones_menu.rects):
                self.sonar("menu_ok", VOLUMEN_MENU_OK)
            self._accion_pausa(accion)
            return
        for i, boton in enumerate(self.menu_buttons):
            if boton.contains(pos):
                self.menu_selected = i
                self.sonar("menu_ok", VOLUMEN_MENU_OK)
                self._activar_opcion_menu(boton.action)
                return

    def _mouse_en_menu(self, pos):
        """El mouse encima de un botón del menú principal (o de Menú > Opciones)
        lo escoge y suena "menu_mover", solo al pasar a otro (no en cada
        movimiento): igual que con las flechas."""
        if self.transitions.active:
            return
        if self.opciones_menu is not None:
            antes = (self.opciones_menu.vista, self.opciones_menu.seleccion)
            self.opciones_menu.mover_mouse(pos)
            if (self.opciones_menu.vista, self.opciones_menu.seleccion) != antes:
                self.sonar("menu_mover", VOLUMEN_MENU_MOVER)
            return
        for i, boton in enumerate(self.menu_buttons):
            if boton.contains(pos):
                if i != self.menu_selected:
                    self.menu_selected = i
                    self.sonar("menu_mover", VOLUMEN_MENU_MOVER)
                return

    def abrir_catalogo_logros(self):
        """Menú > Logros: el árbol completo, con los que salieron alguna vez
        en este computador (juego/historial_logros.py)."""
        self.catalogo_veces = historial_logros.cargar()
        self.catalogo_logros = ArbolLogros(ARBOL_LOGROS)
        for nodo in self.catalogo_logros.preorden():
            nodo.obtenido = self.catalogo_veces.get(nodo.clave, 0) > 0
        self.catalogo_nodo = self.catalogo_logros.raiz
        self.catalogo_rects = {}
        self.pantalla_anterior = "menu"
        self.transitions.request(self, "logros")

    def _activar_opcion_menu(self, accion):
        if accion == "jugar":
            self.pantalla_anterior = "partida"
            self.abrir_cantidad()
        elif accion == "salir":
            self.running = False
        elif accion == "red":
            # Menú > Jugar en red (cliente_servidor/lanzador.py): tiene su
            # propio bucle y vuelve aquí, al menú, cuando se acaba.
            from cliente_servidor import lanzador
            lanzador.abrir(self)
        elif accion == "logros":
            self.abrir_catalogo_logros()
        elif accion == "ranking":
            self.abrir_ranking()
        elif accion == "opciones":
            # Las mismas opciones de la pausa (sin las de prueba), encima del menú.
            self.opciones_menu = MenuPausa(self, desde_menu=True)
        else:
            # Los créditos siempre arrancan desde el principio: si no, entrar y
            # salir varias veces los retomaba a mitad de camino.
            if accion == "creditos":
                self.credit_scroll = reiniciar_scroll()
            self.pantalla_anterior = "menu"
            self.transitions.request(self, accion)

    # -- Dibujo -----------------------------------------------------------------

    def _dibujar(self):
        if self.current_screen == "intro":
            if self.intro is not None:
                self.intro.dibujar(self.screen)
            else:
                self.screen.fill((0, 0, 0))
        elif self.current_screen == "cargando":
            from screens.carga import render_carga
            carga = self.carga or self.carga_final or {}
            render_carga(self.screen, carga.get("ms", self.MIN_CARGA_MS), self._progreso_carga(),
                         carga.get("consejo", ""), carga.get("roles"))
        elif self.current_screen == "menu":
            render_menu(self.screen, self.menu_buttons, self.menu_selected)
            if self.opciones_menu is not None:
                render_pausa(self.screen, self.opciones_menu)
            if self.aviso_menu is not None:
                texto, hasta = self.aviso_menu
                if pygame.time.get_ticks() < hasta:
                    from screens import estilo
                    estilo.pie(self.screen, texto, 30)
                else:
                    self.aviso_menu = None
        elif self.current_screen == "ranking":
            from screens.ranking import render_ranking
            render_ranking(self.screen, self.ranking_entradas, self.ranking_resaltar,
                           pie=self.demo is None)
        elif self.current_screen == "cantidad":
            self.rects_opciones = render_cantidad(self.screen, self.cantidad_seleccionada)
        elif self.current_screen == "dificultad":
            self.rects_opciones = render_dificultad(self.screen, self.dificultad_seleccionada)
        elif self.current_screen == "controles":
            render_controles(self.screen, self.esquemas,
                             [self.mandos.nombre_esquema(e, n) for e, n in enumerate(NOMBRE_ESQUEMA)],
                             self.esquemas_libres(),
                             [self.mandos.hay_mando(e) for e in range(len(NOMBRE_ESQUEMA))])
        elif self.current_screen == "roles":
            viewports = calcular_viewports(self.ancho, self.alto, self.cantidad_jugadores)
            render_roles(self.screen, viewports, self.seleccion_roles)
        elif self.current_screen == "partida":
            principal, _ = self._reparto_pantallas()
            extras = self._extras_dibujo()
            self._extras_segunda = extras         # (la otra pantalla usa los mismos)
            self._dibujar_partida_en(self.screen, principal, extras)
            if self.mostrar_arbol_alien and self.aliens:
                # (la Sombra entra y sale de la lista: que el índice no se pase)
                self.alien_en_vista = min(self.alien_en_vista, len(self.aliens) - 1)
                alien = self.aliens[self.alien_en_vista]
                render_arbol_alien(self.screen, alien, alien.arbol,
                                   self.alien_en_vista + 1, len(self.aliens))
            if self.vista_grafo == "nexus":
                render_grafo_nexus(self.screen, self.nexus)
            elif self.vista_grafo == "nave":
                render_grafo_nave(self.screen, self.mundo, self.aliens,
                                  self.npcs.npcs if self.npcs is not None else (), self.jugadores)
            if self.pausa is None:
                if self.presentacion is None or not self.presentacion.abierta:
                    render_aviso_logro(self.screen, self.logros)   # (con la presentación, espera)
            else:
                render_pausa(self.screen, self.pausa)
            if self.admin is not None:
                render_admin(self.screen, self.admin)
        elif self.current_screen == "resultados":
            if self.resultados_vista == "logros" and self.logros is not None:
                self.resultados_rects_logros = render_arbol_logros(
                    self.screen, self.logros.arbol, self.resultados_nodo)
            elif self.resultados_vista == "album":
                from screens.album import render_album
                self.album_rects = render_album(self.screen, self.nexus, self.album_sel)
            else:
                self.resultados_rects = render_resultados(
                    self.screen, self.jugadores, self.font, self.small_font, self.mision,
                    self.equipo, self.infiltrado, self.logros, self.resultados_sel,
                    self.nexus, self.cambiaformas, self.npcs, self.dificultad,
                    self.tiempo_jugado_ms)
                from screens import resultados as pantalla_resultados
                if self.iniciales is not None and not pantalla_resultados.en_intro():
                    from screens.ranking import render_iniciales
                    render_iniciales(self.screen, self.iniciales)
        elif self.current_screen == "logros" and self.catalogo_logros is not None:
            self.catalogo_rects = render_arbol_logros(self.screen, self.catalogo_logros,
                                                      self.catalogo_nodo, self.catalogo_veces)
        elif self.current_screen == "ayuda":
            render_ayuda(self.screen, self.small_font)
        elif self.current_screen == "creditos":
            self.credit_scroll = render_creditos(self.screen, self.small_font, self.credit_scroll)

        if self.demo is not None and self.current_screen in ("partida", "ranking", "cargando"):
            demo_feria.letrero(self.screen, pygame.time.get_ticks())
        self.transitions.draw(self.screen)
        self._dibujar_segunda()


if __name__ == "__main__":
    juego = Game()
    juego.run()
