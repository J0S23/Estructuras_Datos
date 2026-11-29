"""Prueba de la partida dibujada más chica con 3-4 jugadores o dos pantallas.

    python pruebas/prueba_lienzo_partida.py

Con 3 o 4 jugadores (o con la otra pantalla prendida), en una pantalla grande
la partida se dibuja a lo sumo a 1280x720 y se agranda al mostrarla
(juego/app.py, Game._lienzo_reducido): menos píxeles que copiar en cada
cuadro. Se revisa que la ventana de verdad no cambie, que el mouse caiga
donde se ve, que con 2 jugadores, en pantallas chicas y fuera de la partida
se dibuje a tamaño completo, y que agrandar llene la ventana.
"""

import os, sys
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)
src = open(os.path.join(RAIZ, "pruebas", "prueba_sala_secreta.py"), encoding="utf-8").read()
exec(src.split("# == 1. Cerrada")[0])
import pygame

fallos = []


def revisar(cond, texto):
    print(("OK   " if cond else "FALLA") + " " + texto)
    if not cond:
        fallos.append(texto)


def cuadro(g):
    g._usar_lienzo(g._lienzo_reducido())
    g._dibujar()
    g._presentar_lienzo()


class OtraPantalla:
    def __init__(self, tam):
        self.surface = pygame.Surface(tam)
    ancho = property(lambda self: self.surface.get_width())
    alto = property(lambda self: self.surface.get_height())
    def es_suyo(self, evento): return False
    def espejo(self, origen): pass
    def mostrar(self): pass
    def cerrar(self): pass


real = pygame.display.set_mode((1920, 1080))
g.screen = real
g._aplicar_tamano()

# == 1. 4 jugadores en 1920x1080: se dibuja a 1280x720 ==========================
partida(g, 4)
cuadro(g)
revisar(g.screen.get_size() == (1280, 720), "con 4 jugadores se dibuja a 1280x720 (%s)" % (g.screen.get_size(),))
revisar((g.ancho, g.alto) == (1280, 720), "ancho/alto del juego, los del lienzo")
revisar(g._pantalla_real is real and real.get_size() == (1920, 1080), "la ventana sigue siendo de 1920x1080")
revisar(pygame.display.get_surface().get_size() == (1920, 1080), "la superficie de la ventana no cambió")
# Lo dibujado llega a la ventana: una esquina del lienzo pintada, agrandada.
g.screen.fill((10, 200, 30), pygame.Rect(0, 0, 40, 40))
g._presentar_lienzo()
revisar(tuple(real.get_at((50, 50)))[:3] == (10, 200, 30), "agrandar llena la ventana (40 px -> 60 px)")
revisar(tuple(real.get_at((1919, 1079)))[:3] == tuple(g.screen.get_at((1279, 719)))[:3], "hasta la esquina de abajo")

# == 2. El mouse, en coordenadas del lienzo ====================================
pygame.event.clear()
pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(960, 540), button=1))
pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(1917, 3), rel=(0, 0), buttons=(0, 0, 0)))
eventos_reales = pygame.event.get()
revisar(g._a_lienzo((960, 540)) == (640, 360), "el centro de la ventana es el centro del lienzo")
revisar(g._a_lienzo((1917, 3)) == (1278, 2), "una esquina, en la esquina del lienzo")
# _manejar_eventos convierte la posición antes de pasarle el evento al juego:
# se espían los eventos que arma.
orig_get, original = pygame.event.get, pygame.event.Event
convertidos = []
def Event(tipo, datos=None, **k):
    ev = original(tipo, datos or {}, **k)
    convertidos.append(ev)
    return ev
pygame.event.get = lambda *a, **k: eventos_reales
pygame.event.Event = Event
try:
    g._manejar_eventos()
finally:
    pygame.event.get, pygame.event.Event = orig_get, original
pos = [ev.pos for ev in convertidos if hasattr(ev, "pos")]
revisar((640, 360) in pos and (1278, 2) in pos, "_manejar_eventos le pasa al juego el mouse ya convertido (%s)" % pos)

# == 3. Fuera de la partida, tamaño completo ====================================
g.current_screen = "menu"
cuadro(g)
revisar(g.screen is real and (g.ancho, g.alto) == (1920, 1080), "en el menú se dibuja a 1920x1080")
revisar(g._a_lienzo((960, 540)) == (960, 540), "y el mouse queda igual")
g.current_screen = "partida"
cuadro(g)
revisar(g.screen.get_size() == (1280, 720), "de vuelta en la partida, otra vez el lienzo")
g.reducir_partida = False
cuadro(g)
revisar(g.screen is real, "con reducir_partida = False, tamaño completo")
g.reducir_partida = True

# == 4. 2 jugadores: tamaño completo; con la otra pantalla, lienzo ==============
partida(g, 2)
cuadro(g)
revisar(g.screen is real, "con 2 jugadores, tamaño completo")
g.segunda = OtraPantalla((1280, 720))
cuadro(g)
revisar(g.screen.get_size() == (1280, 720), "con 2 jugadores y la otra pantalla, lienzo")
g.segunda = None
cuadro(g)
revisar(g.screen is real, "sin la otra pantalla, tamaño completo otra vez")

# == 5. Pantalla chica: no se achica ============================================
real = pygame.display.set_mode((1366, 768))
g._usar_lienzo(None)
g.screen = real
g._aplicar_tamano()
partida(g, 4)
cuadro(g)
revisar(g.screen is real and (g.ancho, g.alto) == (1366, 768), "en 1366x768 con 4 jugadores, tamaño completo")

# == 6. Muchos cuadros con 4 jugadores en 1920x1080, sin errores =================
real = pygame.display.set_mode((1920, 1080))
g._usar_lienzo(None)
g.screen = real
g._aplicar_tamano()
partida(g, 4)
for j in g.jugadores:
    j.con_mando = j.puede_moverse = True
for _ in range(60):
    g._actualizar_partida(DT)
    cuadro(g)
revisar(g.screen.get_size() == (1280, 720), "60 cuadros con 4 jugadores sin errores")

print()
print("TODO OK" if not fallos else "FALLAS: %d" % len(fallos))
sys.exit(1 if fallos else 0)
