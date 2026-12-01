"""pantalla.py - convierte el bufer de video (4,000 bytes) en texto o en una imagen PNG.

Usa la paleta estandar de 16 colores de VGA y la pagina de codigos 437, que es como
el hardware de modo texto interpreta cada celda: caracter + atributo.
"""
from PIL import Image, ImageDraw, ImageFont

COLUMNAS, FILAS = 80, 25
# Paleta VGA de modo texto (indices 0-15)
PALETA = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170), (170, 0, 0), (170, 0, 170),
          (170, 85, 0), (170, 170, 170), (85, 85, 85), (85, 85, 255), (85, 255, 85),
          (85, 255, 255), (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255)]
FUENTE = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'


def celda(vram, fila, col):
    i = (fila * COLUMNAS + col) * 2
    return vram[i], vram[i + 1]


def a_texto(vram):
    """Texto de la pantalla, una linea por fila (caracteres traducidos de CP437)."""
    filas = []
    for f in range(FILAS):
        filas.append(bytes(vram[(f * COLUMNAS + c) * 2] for c in range(COLUMNAS)).decode('cp437').rstrip())
    return '\n'.join(filas)


def texto_en(vram, fila, col, largo):
    return bytes(celda(vram, fila, col + k)[0] for k in range(largo)).decode('cp437')


def atributos_en(vram, fila, col, largo):
    return {celda(vram, fila, col + k)[1] for k in range(largo)}


def a_png(vram, ruta, parpadeo_visible=True, escala=1):
    """Dibuja la pantalla como la muestra una tarjeta VGA (celdas de 9 x 16 pixeles).
    Con el bit 7 activo el texto parpadea; en la imagen se muestra encendido."""
    cw, ch = 9 * escala, 16 * escala
    img = Image.new('RGB', (COLUMNAS * cw, FILAS * ch))
    d = ImageDraw.Draw(img)
    fuente = ImageFont.truetype(FUENTE, 14 * escala)
    for f in range(FILAS):
        for c in range(COLUMNAS):
            car, atr = celda(vram, f, c)
            fondo, texto = (atr >> 4) & 7, atr & 15      # bit 7 = parpadeo (no fondo brillante)
            x, y = c * cw, f * ch
            d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=PALETA[fondo])
            letra = bytes([car]).decode('cp437')
            if letra.strip() and (parpadeo_visible or not atr & 0x80):
                if car in (0xDB, 0xB0, 0xB1, 0xB2):             # bloques: rellenar la celda completa
                    if car == 0xDB:
                        d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=PALETA[texto])
                    else:
                        paso = {0xB0: 3, 0xB1: 2, 0xB2: 1}[car] * escala
                        for yy in range(y, y + ch, paso):
                            for xx in range(x + (yy // paso) % 2 * (paso // 2), x + cw, paso):
                                d.point((xx, yy), fill=PALETA[texto])
                else:
                    d.text((x + cw / 2, y + ch / 2), letra, font=fuente, fill=PALETA[texto], anchor='mm')
    img.save(ruta)
    return img
