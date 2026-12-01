# Entorno de desarrollo de Ciudadano Alert: NASM + Python (emulador y pruebas) + QEMU (BIOS real)
FROM ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        nasm make python3 python3-pil fonts-dejavu-core qemu-system-x86 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . .
# Ensambla la imagen y la prueba en el emulador; si algo falla, la imagen no se construye
RUN make test && make fotos
# Por omision: arrancar en QEMU, tomar la foto del bufer y compararla con el modelo
CMD ["make", "qemu"]
