"""Modo dos pantallas: una segunda ventana en la otra pantalla (TV o monitor).

En la feria se juega con la laptop y un monitor: en la laptop los dos de
teclado (WASD y flechas) y en la otra pantalla los dos de mando. Con 3 o 4
jugadores, J1 y J2 van en la ventana de siempre y J3 (y J4) en esta; con 3,
al lado de J3 va el panel del equipo (screens/partida.py, `pantalla_secundaria`).
Con 2 jugadores, y en los menús, esta pantalla muestra lo mismo que la laptop
(sirve para que el público vea).

Se adapta a cualquier pantalla: la ventana es sin bordes y mide lo que mide
el escritorio de esa pantalla (lo que diga Windows, con su escala). Se
dibuja a lo sumo a TAMANO_MAX (1280x720) y la tarjeta de video lo agranda a
la pantalla; las vistas se reparten según ese tamaño. Para que funcione, Windows tiene que
estar en "Extender" (Win + P), no en "Duplicar", y la laptop tiene que ser la
pantalla principal (si no, J1 y J2 quedarían en la TV).

Va con `pygame._sdl2.video` (pygame y pygame-ce): se sube la imagen como
textura en cada cuadro y el Renderer la agranda. Solo con pygame-ce y una
pantalla de hasta 1280x720 usa `pygame.Window` directo. F9 la prende y la apaga.
"""

import pygame


# SDL_WINDOWPOS_CENTERED_DISPLAY(i): "centrada en la pantalla i". Una ventana
# del tamaño de esa pantalla, centrada en ella, la llena justo.
def _centrada_en(indice):
    return 0x2FFF0000 | indice


def pantallas():
    """Tamaño de cada pantalla conectada [(ancho, alto), ...] (la 0, la principal)."""
    try:
        return list(pygame.display.get_desktop_sizes())
    except (AttributeError, pygame.error):
        return []


# La otra pantalla se dibuja a lo sumo de este tamaño y la tarjeta de video la
# agranda al de la pantalla (Renderer). Con 4 jugadores y dos pantallas de
# 1920x1080 el juego dibujaba el doble de píxeles que en una sola, y además
# subía la imagen entera como textura en cada cuadro: los tirones de las
# pantallas divididas (Diego, nov 26). A 1280x720 son 2.25 veces menos
# píxeles por dibujar y por subir; en una TV, de lejos, no se nota.
TAMANO_MAX = (1280, 720)


class SegundaPantalla:
    def __init__(self, indice=1):
        tamanos = pantallas()
        if len(tamanos) <= indice:
            raise RuntimeError("no hay otra pantalla (¿Windows está en Duplicar? Win + P -> Extender)")
        self.indice = indice
        self.size = tuple(tamanos[indice])           # lo que mide la pantalla
        pos = (_centrada_en(indice), _centrada_en(indice))
        k = min(1.0, TAMANO_MAX[0] / self.size[0], TAMANO_MAX[1] / self.size[1])
        self.interno = (max(1, int(self.size[0] * k)), max(1, int(self.size[1] * k)))
        self._renderer = None
        self._espejo = None
        self._texturas = {}
        if self.interno == self.size and hasattr(pygame, "Window") and hasattr(pygame.Window, "flip"):
            # pygame-ce con una pantalla chica: la ventana tiene su Surface, como la principal.
            self.ventana = pygame.Window("NEXUS - pantalla 2", self.size, position=pos, borderless=True)
            self.surface = self.ventana.get_surface()
        else:
            from pygame._sdl2.video import Window, Renderer
            self.ventana = Window("NEXUS - pantalla 2", size=self.size, position=pos, borderless=True)
            self._renderer = Renderer(self.ventana)
            self.surface = pygame.Surface(self.interno)
        self.surface.fill((12, 11, 23))

    @property
    def ancho(self):
        return self.surface.get_width()

    @property
    def alto(self):
        return self.surface.get_height()

    def es_suyo(self, evento):
        """¿El evento (mouse, cerrar ventana) viene de esta ventana?"""
        ventana = getattr(evento, "window", None)
        return ventana is not None and (ventana is self.ventana or ventana == self.ventana)

    def _textura(self, fuente):
        """La textura para subir `fuente`: una "streaming" por tamaño, hecha una
        vez y actualizada en cada cuadro (o una nueva por cuadro si la tarjeta
        no deja: from_surface)."""
        from pygame._sdl2.video import Texture
        tam = fuente.get_size()
        textura = self._texturas.get(tam)
        if textura is not False:
            try:
                if textura is None:
                    textura = self._texturas[tam] = Texture(self._renderer, tam, streaming=True)
                textura.update(fuente)
                return textura
            except (TypeError, AttributeError, pygame.error):
                self._texturas[tam] = False
        return Texture.from_surface(self._renderer, fuente)

    def mostrar(self):
        """Lo que se dibujó en `surface` (o la principal, si es espejo), a la
        pantalla (como el flip). La tarjeta de video lo agranda."""
        if self._renderer is None:
            self.ventana.flip()
            return
        fuente, self._espejo = (self._espejo or self.surface), None
        textura = self._textura(fuente)
        fw, fh = fuente.get_size()
        k = min(self.size[0] / fw, self.size[1] / fh)
        w, h = int(fw * k), int(fh * k)
        self._renderer.draw_color = (0, 0, 0, 255)
        self._renderer.clear()
        textura.draw(dstrect=pygame.Rect((self.size[0] - w) // 2, (self.size[1] - h) // 2, w, h))
        self._renderer.present()

    def espejo(self, origen):
        """La pantalla principal tal cual, entera y centrada (con bandas negras
        si las proporciones no coinciden). Con Renderer la sube sin achicarla
        aquí: la agranda o achica la tarjeta de video (antes un smoothscale
        de la pantalla entera en cada cuadro)."""
        if self._renderer is not None:
            self._espejo = origen
            return
        self.surface.fill((0, 0, 0))
        ow, oh = origen.get_size()
        escala = min(self.ancho / ow, self.alto / oh)
        tam = (max(1, int(ow * escala)), max(1, int(oh * escala)))
        imagen = origen if tam == (ow, oh) else pygame.transform.smoothscale(origen, tam)
        self.surface.blit(imagen, ((self.ancho - tam[0]) // 2, (self.alto - tam[1]) // 2))

    def cerrar(self):
        try:
            self.ventana.destroy()
        except (AttributeError, pygame.error):
            pass
