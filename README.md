# ciudadano-alert

Programa de arranque en ensamblador x86 de 16 bits (NASM) que escribe **directamente en el
búfer de video de modo texto** (0xB8000) para mostrar avisos de **Ciudadano Alert** en
posiciones fijas y con colores distintos, actualizando la pantalla en tiempo real.
No usa los servicios de video del BIOS.

| Archivo | Contenido |
|---|---|
| `src/arranque.asm` | Sector de arranque (512 bytes): pila, segmentos, carga del programa con INT 13h |
| `src/alerta.asm` | Programa: procedimientos de video, tabla de avisos y ciclo en tiempo real |
| `pruebas/emu8086.py` | Emulador mínimo de x86 en modo real para las pruebas |
| `pruebas/modelo.py` | Lo que debe mostrar la pantalla en cada tick |
| `pruebas/prueba_pantalla.py` | Compara los 4,000 bytes del búfer contra el modelo, tick por tick |
| `pruebas/qemu_captura.py` | Arranca la imagen en QEMU (BIOS real) y compara el búfer |
| `pruebas/pantalla.py` | Convierte el búfer en texto o en imagen PNG (paleta VGA, página 437) |

## Pantalla

- Fila 0: barra de título (blanco sobre azul) con un reloj `T+ ssss s`.
- Filas 2 a 17: marco doble con 4 avisos que aparecen a los 1, 2, 3 y 4 segundos:
  CRÍTICA (blanco sobre rojo, parpadeante), ALERTA (negro sobre café), AVISO (blanco sobre verde), INFO (blanco sobre azul).
- Fila 19: barra de avance de avisos publicados.
- Fila 21: cinta de mensajes que avanza una letra cada 3 ticks.
- Fila 24: barra de estado con un indicador que cambia de color cada 9 ticks.

## Uso

```sh
make            # alerta.img (disquete de 1.44 MB)
make test       # emulador: 546 ticks comparados contra el modelo
make fotos      # fotos/tick_XXX.png en varios momentos
make qemu       # QEMU con BIOS real: foto del búfer y comparación
make ver        # abrir en una ventana de QEMU
```

## Docker

```sh
docker build -t ciudadano/alert .                                      # ensambla y prueba
docker run --rm -v "$PWD/salida:/src/salida_qemu" ciudadano/alert      # QEMU + capturas en salida/
```

GitHub Actions guarda las capturas (`pantalla_qemu.png`, `vram_qemu.png` y las fotos del
emulador) como artefacto `capturas-ciudadano-alert` en cada ejecución.
