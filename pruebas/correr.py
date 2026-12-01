"""correr.py - ejecuta la imagen de disco en emu8086 y guarda fotos del bufer de video.

    python3 pruebas/correr.py alerta.img 1 18 36 55 73 120   -> fotos/tick_XXX.png y .txt

Cada foto muestra la pantalla ya dibujada para ese tick (18.2 ticks = 1 segundo).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu8086 import CPU
import pantalla

imagen = open(sys.argv[1], 'rb').read()
cpu = CPU(imagen)
os.makedirs('fotos', exist_ok=True)
anterior = 0
for t in map(int, sys.argv[2:]):
    # el programa dibuja el tick t al despertar del HLT numero t + 1
    cpu.ejecutar_hasta_tick(t + 1 - anterior)
    anterior = t + 1
    vram = cpu.video()
    pantalla.a_png(vram, f'fotos/tick_{t:03d}.png', escala=2)
    open(f'fotos/tick_{t:03d}.txt', 'w').write(pantalla.a_texto(vram) + '\n')
    print(f'tick {t:3d}: {cpu.instrucciones:,} instrucciones ejecutadas')
