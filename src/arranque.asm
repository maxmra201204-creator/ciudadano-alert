; =============================================================================
; arranque.asm - Sector de arranque (512 bytes) de Ciudadano Alert
; NASM, modo real de 16 bits.  nasm -f bin src/arranque.asm -o arranque.bin
;
; El BIOS copia este sector a 0000:7C00 y salta aqui con DL = unidad de arranque.
; El sector solo prepara la pila y los segmentos, carga el programa principal
; (src/alerta.asm) desde los sectores siguientes del disco con INT 13h y le
; cede el control en 0000:7E00.
; =============================================================================

cpu 286
bits 16
org 0x7C00

%ifndef SECTORES
%define SECTORES 8                      ; sectores del programa principal (4 KiB)
%endif

inicio:
        cli
        xor     ax, ax
        mov     ds, ax                  ; DS = 0: los datos usan direcciones absolutas
        mov     es, ax
        mov     ss, ax
        mov     sp, 0x7C00              ; la pila crece hacia abajo desde el sector
        sti
        cld

        ; INT 13h, AH = 02h: leer sectores por cilindro/cabeza/sector (CHS)
        mov     ah, 0x02
        mov     al, SECTORES            ; cuantos sectores
        mov     ch, 0                   ; cilindro 0
        mov     cl, 2                   ; desde el sector 2 (el 1 es este)
        mov     dh, 0                   ; cabeza 0
                                        ; DL: la unidad que dejo el BIOS
        mov     bx, 0x7E00              ; destino ES:BX = 0000:7E00
        int     0x13
        jc      .error
        jmp     0x0000:0x7E00           ; al programa principal

.error:                                 ; escribe "ERROR DE LECTURA" en rojo, directo al bufer
        mov     ax, 0xB800
        mov     es, ax
        xor     di, di
        mov     si, msg_error
        mov     ah, 0x4F                ; blanco sobre rojo
.letra: lodsb
        test    al, al
        jz      .alto
        stosw
        jmp     .letra
.alto:  hlt
        jmp     .alto

msg_error:  db "ERROR DE LECTURA DEL DISCO", 0

        times 510 - ($ - $$) db 0
        dw      0xAA55                  ; firma que el BIOS busca para arrancar
