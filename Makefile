# Makefile - Ciudadano Alert (modo texto, 16 bits)
IMAGEN = alerta.img

all: $(IMAGEN)

alerta.bin: src/alerta.asm
	nasm -f bin $< -o $@ -l alerta.lst

# El sector de arranque carga exactamente los sectores que ocupa alerta.bin
arranque.bin: src/arranque.asm alerta.bin
	nasm -f bin -DSECTORES=$$(( ($$(stat -c%s alerta.bin) + 511) / 512 )) $< -o $@ -l arranque.lst

# Imagen de disquete de 1.44 MB: sector 1 = arranque, sectores 2.. = programa
$(IMAGEN): arranque.bin alerta.bin
	cat arranque.bin alerta.bin > $@
	truncate -s 1474560 $@

clean:
	rm -f *.bin *.lst $(IMAGEN)
	rm -rf fotos salida_qemu pruebas/__pycache__

.PHONY: all clean

# Pruebas: el programa en el emulador de 16 bits contra el modelo de la pantalla, tick por tick
test: $(IMAGEN)
	python3 pruebas/prueba_pantalla.py $(IMAGEN)

# Fotos de la pantalla en varios momentos (emulador): fotos/tick_XXX.png y .txt
fotos: $(IMAGEN)
	python3 pruebas/correr.py $(IMAGEN) 1 18 36 55 73 120

# Prueba con un BIOS real: QEMU arranca la imagen y se compara el bufer de video
qemu: $(IMAGEN)
	python3 pruebas/qemu_captura.py $(IMAGEN) 8 salida_qemu

# Ver el programa en una ventana (requiere QEMU con interfaz grafica)
ver: $(IMAGEN)
	qemu-system-i386 -drive file=$(IMAGEN),format=raw,if=floppy -boot a

.PHONY: test fotos qemu ver
