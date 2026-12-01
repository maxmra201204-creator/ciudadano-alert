"""prueba_pantalla.py - ejecuta Ciudadano Alert en emu8086 y compara el bufer de video
con el modelo en cada tick, los 4,000 bytes completos."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu8086 import CPU
import modelo, pantalla

imagen = open(sys.argv[1] if len(sys.argv) > 1 else 'alerta.img', 'rb').read()
total = fallas = 0

def revisar(nombre, ok, detalle=''):
    global total, fallas
    total += 1
    if not ok:
        fallas += 1
        if fallas <= 10:
            print('FALLA', nombre, detalle)

# 1. Firma de arranque y tamano de la imagen
revisar('firma 0xAA55', imagen[510:512] == b'\x55\xaa')
revisar('imagen de 1.44 MB', len(imagen) == 1474560)

# 2. Tick por tick durante 30 segundos (ticks 1 a 546): pantalla completa contra el modelo
cpu = CPU(imagen)
cpu.m[0x46C:0x470] = (0x0001F000).to_bytes(4, 'little')   # el contador no empieza en 0
cambios = 0
anterior = None
# El emulador se detiene justo cuando HLT recibe un tick. En ese momento la pantalla
# todavia muestra el tick anterior: tras k interrupciones se ve el estado del tick k - 1.
for k in range(1, 548):
    cpu.ejecutar_hasta_tick(1)
    if k == 1:
        continue                       # antes del primer tick el ciclo aun no dibuja
    t = k - 1
    vram = cpu.video()
    esperado = modelo.pantalla(t)
    if vram != esperado:
        diferentes = [i // 2 for i in range(4000) if vram[i] != esperado[i]]
        f, c = divmod(diferentes[0], 80)
        revisar(f'tick {t}', False, f'{len(diferentes)} bytes distintos; primero en fila {f}, columna {c}')
    else:
        revisar(f'tick {t}', True)
    if anterior is not None and vram != anterior:
        cambios += 1
    anterior = vram

# 3. La pantalla cambia en los mismos ticks que el modelo (cinta cada 3, indicador cada 9,
#    reloj cada segundo, avisos a los 1, 2, 3 y 4 s)
esperados = sum(modelo.pantalla(t) != modelo.pantalla(t - 1) for t in range(2, 547))
revisar('la pantalla se actualiza en tiempo real', cambios == esperados and cambios > 150,
        f'{cambios} cambios, se esperaban {esperados}')

# 4. El contador del BIOS da la vuelta de 0xFFFF a 0x0000 en la palabra baja
cpu = CPU(imagen)
cpu.m[0x46C:0x470] = (0x0000FFF0).to_bytes(4, 'little')
cpu.ejecutar_hasta_tick(100)
revisar('vuelta del contador', cpu.video() == modelo.pantalla(99), 'tras 0xFFFF')

# 5. Posiciones y colores especificos (lo que pide el criterio de exito)
v = modelo.pantalla(100)
revisar('etiqueta CRITICA en (4,5) blanco/rojo con parpadeo', pantalla.atributos_en(cpu.video(), 4, 5, 11) == {0xCF})
revisar('ALERTA negro sobre cafe', pantalla.atributos_en(cpu.video(), 7, 5, 11) == {0x60})
revisar('barra de titulo azul', pantalla.atributos_en(cpu.video(), 0, 0, 80) == {0x1F})

# 6. El cursor se oculta escribiendo directo al controlador CRT (0x3D4/0x3D5), sin BIOS
revisar('cursor oculto por puertos', cpu.puertos[:2] == [(0x3D4, 0x0A), (0x3D5, 0x20)], str(cpu.puertos[:2]))

print(f'cambios de pantalla en 30 s: {cambios}')
print(f'{total:,} verificaciones del bufer de video ({cpu.instrucciones:,} instrucciones en la ultima corrida), {fallas} fallas')
sys.exit(1 if fallas else 0)
