"""modelo.py - lo que DEBE mostrar la pantalla en el tick t, construido en Python.

Es una descripcion independiente del diseno (posiciones, colores y textos); las pruebas
comparan contra este modelo los 4,000 bytes del bufer que produce el programa.
"""
COL, FIL = 80, 25

ALERTAS = [  # tick, fila, atributo de la etiqueta, etiqueta, mensaje, detalle
    (18, 4, 0xCF, '  CRITICA  ', 'Sismo M6.2: evacue los edificios de la zona centro',
     'Fuente: Sistema Sismologico | Vigente hasta nuevo aviso'),
    (36, 7, 0x60, '  ALERTA   ', 'Lluvia intensa: cierre en Av. Insurgentes Sur',
     'Horario: 18:00 a 22:00 | Use rutas alternas'),
    (55, 10, 0x2F, '  AVISO    ', 'Simulacro de evacuación hoy a las 11:00 en escuelas',
     'Participan 1,240 planteles | Duración: 15 minutos'),
    (73, 13, 0x1F, '  INFO     ', 'Vacunación gratuita en centros de salud',
     'Lunes a viernes de 8:00 a 14:00 | Lleve su CURP'),
]
CINTA = ('*** Ciudadano Alert: mantenga la calma y siga las indicaciones '
         'de Protección Civil ***      ').encode('cp437')


def pantalla(t):
    v = bytearray(b' \x07' * (COL * FIL))

    def poner(f, c, texto, atr):
        datos = texto.encode('cp437') if isinstance(texto, str) else texto
        for k, b in enumerate(datos):
            i = (f * COL + c + k) * 2
            v[i], v[i + 1] = b, atr

    poner(0, 0, ' ' * 80, 0x1F)
    poner(0, 1, 'CIUDADANO ALERT  |  Centro de avisos a la población', 0x1F)
    poner(0, 66, f'T+ {t * 10 // 182:04d} s', 0x1F)
    # marco doble: filas 2-17, columnas 2-77
    poner(2, 2, '╔' + '═' * 74 + '╗', 0x03)
    for f in range(3, 17):
        poner(f, 2, '║', 0x03)
        poner(f, 77, '║', 0x03)
    poner(17, 2, '╚' + '═' * 74 + '╝', 0x03)
    poner(2, 6, ' AVISOS ACTIVOS ', 0x0E)
    publicadas = [a for a in ALERTAS if t >= a[0]]
    if not publicadas:
        poner(9, 5, 'Esperando avisos...', 0x07)
    for _, fila, atr, et, msg, det in publicadas:
        poner(fila, 5, et, atr)
        poner(fila, 17, msg, 0x0F)
        poner(fila + 1, 17, det, 0x07)
    n = len(publicadas)
    poner(19, 3, 'Avisos publicados: 0 de 4', 0x07)
    if n:
        poner(19, 22, str(n), 0x0F)
    poner(19, 30, b'\xdb' * (10 * n), 0x0A)
    poner(19, 30 + 10 * n, b'\xb0' * (40 - 10 * n), 0x08)
    ini = (t // 3) % len(CINTA)
    poner(21, 2, bytes(CINTA[(ini + k) % len(CINTA)] for k in range(76)), 0x0E)
    poner(24, 0, ' ' * 80, 0x70)
    poner(24, 1, 'Modo texto 80x25 | B800:0000 | 4,000 bytes | sin BIOS de video', 0x70)
    poner(24, 78, b'\xfe', 0x7C if (t // 9) % 2 == 0 else 0x70)
    return bytes(v)
