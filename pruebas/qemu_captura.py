"""qemu_captura.py - arranca la imagen en QEMU (BIOS real), espera unos segundos y
toma una foto del bufer de video (pmemsave 0xB8000) y de la pantalla (screendump).

    python3 pruebas/qemu_captura.py alerta.img 8 salida/

Despues compara el bufer con el modelo: todo debe coincidir salvo lo que depende del
momento exacto (digitos del reloj, cinta de mensajes e indicador), que se revisa aparte.
"""
import os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelo, pantalla

imagen, espera, carpeta = sys.argv[1], float(sys.argv[2]), os.path.abspath(sys.argv[3])
os.makedirs(carpeta, exist_ok=True)
# QEMU escribe primero en /tmp (dentro del contenedor) y despues se copian los archivos a la
# carpeta de salida, que en GitHub Actions es un volumen montado desde el anfitrion.
vram_ruta = '/tmp/vram_qemu.bin'
ppm = '/tmp/pantalla_qemu.ppm'

# El monitor de QEMU se maneja por la entrada y salida estandar del proceso (-monitor stdio):
# cada comando es una linea de texto y las respuestas quedan en el registro para diagnosticar.
vm = subprocess.Popen(['qemu-system-i386', '-drive', f'file={os.path.abspath(imagen)},format=raw,if=floppy',
                       '-boot', 'a', '-display', 'none', '-no-reboot', '-monitor', 'stdio'],
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

def comando(c):
    vm.stdin.write(c + '\n')
    vm.stdin.flush()

def foto():
    """Pide a QEMU el bufer de video y espera a que el archivo este completo."""
    if os.path.exists(vram_ruta):
        os.remove(vram_ruta)
    comando(f'pmemsave 0xb8000 4000 "{vram_ruta}"')
    for _ in range(50):
        if os.path.exists(vram_ruta) and os.path.getsize(vram_ruta) == 4000:
            return open(vram_ruta, 'rb').read()
        time.sleep(0.1)
    return None

def avisos_publicados(v):
    return all(pantalla.celda(v, a[1], 5)[1] == a[2] for a in modelo.ALERTAS)

# Espera inicial y despues una foto cada 2 s hasta ver los 4 avisos (o 60 s como maximo):
# el tiempo de arranque del BIOS cambia segun la maquina que ejecuta QEMU.
time.sleep(espera)
inicio = time.time()
vram = foto()
while (vram is None or not avisos_publicados(vram)) and time.time() - inicio < 60 and vm.poll() is None:
    time.sleep(2)
    vram = foto()
comando(f'screendump "{ppm}"')
time.sleep(2)
comando('quit')
try:
    salida_monitor, _ = vm.communicate(timeout=20)
except subprocess.TimeoutExpired:
    vm.kill()
    salida_monitor, _ = vm.communicate()
if vram is None:
    print('Respuestas del monitor de QEMU:')
    print(salida_monitor)
    print('FALLA: QEMU no guardo el bufer de video')
    sys.exit(1)

open(os.path.join(carpeta, 'vram_qemu.bin'), 'wb').write(vram)
print(pantalla.a_texto(vram))
pantalla.a_png(vram, os.path.join(carpeta, 'vram_qemu.png'), escala=2)
if os.path.exists(ppm):                       # la imagen que genero la tarjeta VGA emulada
    from PIL import Image
    Image.open(ppm).save(os.path.join(carpeta, 'pantalla_qemu.png'))

fallas = []
reloj = pantalla.texto_en(vram, 0, 66, 9)
segundos = int(reloj[3:7]) if reloj[3:7].isdigit() else -1
if not (reloj.startswith('T+ ') and reloj.endswith(' s') and segundos >= 4):
    fallas.append(f'reloj: {reloj!r} (se esperaban 4 s o mas)')
# Cinta: debe ser un tramo continuo del mensaje (alguna rotacion)
cinta = bytes(pantalla.celda(vram, 21, 2 + k)[0] for k in range(76))
rotaciones = {bytes(modelo.CINTA[(i + k) % len(modelo.CINTA)] for k in range(76)) for i in range(len(modelo.CINTA))}
if cinta not in rotaciones:
    fallas.append('cinta: no es una rotacion del mensaje')
if pantalla.celda(vram, 24, 78) not in ((0xFE, 0x7C), (0xFE, 0x70)):
    fallas.append(f'indicador: {pantalla.celda(vram, 24, 78)}')
# Todo lo demas, contra el modelo con los 4 avisos publicados
esperado = modelo.pantalla(546)
dinamicas = {(0, c) for c in range(69, 73)} | {(21, c) for c in range(2, 78)} | {(24, 78)}
distintas = [(f, c) for f in range(25) for c in range(80) if (f, c) not in dinamicas
             and pantalla.celda(vram, f, c) != pantalla.celda(esperado, f, c)]
if distintas:
    fallas.append(f'{len(distintas)} celdas distintas del modelo, la primera en {distintas[0]}')
print(f'QEMU: reloj {reloj!r}; {2000 - len(dinamicas) - len(distintas)} de {2000 - len(dinamicas)} celdas fijas iguales al modelo')
for f in fallas:
    print('FALLA', f)
sys.exit(1 if fallas else 0)
