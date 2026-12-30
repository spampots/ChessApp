"""
The game window. Everything is drawn on a canvas of fixed size, which is then
scaled to fit the window, so the rest of the code never deals with resizing.
"""
import pygame as p

BOARD_SIZE = 768
SQ_SIZE = BOARD_SIZE // 8
PANEL_WIDTH = 288
WIDTH, HEIGHT = BOARD_SIZE + PANEL_WIDTH, BOARD_SIZE
MAX_FPS = 60
BACKGROUND = (30, 34, 44)


def openWindow():
    """Opens the window, no larger than the screen. Returns the canvas to draw on."""
    p.init()
    p.display.set_caption("Chess")
    p.display.set_mode(windowSize(p.display.get_desktop_sizes()[0]), p.RESIZABLE)
    return p.Surface((WIDTH, HEIGHT)).convert()


def windowSize(desktop):
    # The 90 pixels are for the title bar and the taskbar.
    scale = min(1, desktop[0] / WIDTH, (desktop[1] - 90) / HEIGHT)
    return int(WIDTH * scale), int(HEIGHT * scale)


def canvasArea():
    """The part of the window that shows the canvas: as large as fits, and centered."""
    window = p.display.get_surface().get_rect()
    scale = min(window.width / WIDTH, window.height / HEIGHT)
    area = p.Rect(0, 0, max(1, round(WIDTH * scale)), max(1, round(HEIGHT * scale)))
    area.center = window.center
    return area


def toCanvas(pos):
    """Converts a point in the window to the matching point on the canvas."""
    area = canvasArea()
    return (pos[0] - area.x) * WIDTH // area.width, (pos[1] - area.y) * HEIGHT // area.height


def mousePos():
    return toCanvas(p.mouse.get_pos())


def events():
    """The new events, with mouse positions given on the canvas."""
    return [p.event.Event(e.type, {**e.dict, "pos": toCanvas(e.pos)}) if hasattr(e, "pos") else e
            for e in p.event.get()]


def show(canvas):
    """Puts what has been drawn on the canvas on screen."""
    window, area = p.display.get_surface(), canvasArea()
    window.fill(BACKGROUND)
    if area.size == canvas.get_size():
        window.blit(canvas, area)
    else:
        window.blit(p.transform.smoothscale(canvas, area.size), area)
    p.display.flip()
