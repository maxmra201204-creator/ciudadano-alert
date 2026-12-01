"""qemu_captura.py - arranca la imagen en QEMU (BIOS real), espera unos segundos y
toma una foto del bufer de video (pmemsave 0xB8000) y de la pantalla (screendump).

    python3 pruebas/qemu_captura.py alerta.img 8 salida/

Despues compara el bufer con el modelo: todo debe coincidir salvo lo que depende del
momento exacto (digitos del reloj, cinta de mensajes e indicador), que se revisa aparte.
"""
import os, socket, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modelo, pantalla

imagen, espera, carpeta = sys.argv[1], float(sys.argv[2]), os.path.abspath(sys.argv[3])
os.makedirs(carpeta, exist_ok=True)
sock = '/tmp/ciudadano-alert-monitor.sock'
if os.path.exists(sock):
    os.remove(sock)
vm = subprocess.Popen(['qemu-system-i386', '-drive', f'file={imagen},format=raw,if=floppy', '-boot', 'a',
                       '-display', 'none', '-no-reboot', '-monitor', f'unix:{sock},server,nowait'])
for _ in range(100):
    if os.path.exists(sock):
        break
    time.sleep(0.1)
time.sleep(espera)
mon = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
mon.connect(sock)
mon.settimeout(2)

def comando(c):
    mon.sendall((c + '\n').encode())
    time.sleep(1.5)
    try:
        return mon.recv(65536).decode(errors='replace')
    except socket.timeout:
        return ''

comando('')
vram_ruta = os.path.join(carpeta, 'vram_qemu.bin')
comando(f'pmemsave 0xb8000 4000 {vram_ruta}')
comando(f'screendump {os.path.join(carpeta, "pantalla_qemu.ppm")}')
comando('quit')
vm.wait(timeout=20)

vram = open(vram_ruta, 'rb').read()
print(pantalla.a_texto(vram))
pantalla.a_png(vram, os.path.join(carpeta, 'vram_qemu.png'), escala=2)
ppm = os.path.join(carpeta, 'pantalla_qemu.ppm')
if os.path.exists(ppm):                       # la imagen que genero la tarjeta VGA emulada
    from PIL import Image
    Image.open(ppm).save(os.path.join(carpeta, 'pantalla_qemu.png'))

fallas = []
reloj = pantalla.texto_en(vram, 0, 66, 9)
segundos = int(reloj[3:7]) if reloj[3:7].isdigit() else -1
if not (reloj.startswith('T+ ') and reloj.endswith(' s') and segundos >= 5):
    fallas.append(f'reloj: {reloj!r} (se esperaban 5 s o mas)')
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
