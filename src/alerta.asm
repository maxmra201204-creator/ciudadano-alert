; =============================================================================
; alerta.asm - Ciudadano Alert: avisos a la poblacion en una terminal de texto
; NASM, modo real de 16 bits (80286 o posterior).  Lo carga arranque.asm en 0000:7E00.
;
; El programa NO usa servicios de video del BIOS: escribe directamente en el
; bufer de video de modo texto, que empieza en la direccion fisica 0xB8000
; (segmento 0xB800). La pantalla tiene 80 x 25 celdas de 2 bytes:
;
;     byte par   = codigo del caracter (pagina de codigos 437)
;     byte impar = atributo: bit 7 parpadeo | bits 6-4 fondo | bits 3-0 texto
;
;     desplazamiento de la celda (fila, columna) = (fila * 80 + columna) * 2
;
; Registros por convencion en todo el programa:
;     DS = 0       datos del programa y contador del BIOS (0040:006C = 0000:046C)
;     ES = 0xB800  bufer de video
; =============================================================================

cpu 286
bits 16
org 0x7E00

%define VIDEO        0xB800
%define COLUMNAS     80
%define TICKS        0x046C            ; contador del reloj del BIOS (18.2 por segundo)

; ---- Atributos (fondo << 4 | texto); bit 7 = parpadeo ------------------------
%define A_TITULO     0x1F              ; blanco brillante sobre azul
%define A_NORMAL     0x07              ; gris claro sobre negro
%define A_BRILLANTE  0x0F              ; blanco brillante sobre negro
%define A_MARCO      0x03              ; cian sobre negro
%define A_ENCABEZADO 0x0E              ; amarillo sobre negro
%define A_CRITICA    0xCF              ; parpadeo + blanco brillante sobre rojo
%define A_ALERTA     0x60              ; negro sobre cafe (amarillo oscuro)
%define A_AVISO      0x2F              ; blanco brillante sobre verde
%define A_INFO       0x1F              ; blanco brillante sobre azul
%define A_BARRA_LLENA 0x0A             ; verde brillante sobre negro
%define A_BARRA_VACIA 0x08             ; gris oscuro sobre negro
%define A_ESTADO     0x70              ; negro sobre gris claro
%define A_LED        0x7C              ; rojo brillante sobre gris claro

; ---- Caracteres de la pagina de codigos 437 -----------------------------------
%define ESQ_SI       0xC9              ; esquina superior izquierda doble
%define ESQ_SD       0xBB
%define ESQ_II       0xC8
%define ESQ_ID       0xBC
%define HORIZONTAL   0xCD
%define VERTICAL     0xBA
%define BLOQUE       0xDB              ; bloque lleno
%define SOMBRA       0xB0              ; bloque claro
%define CUADRO       0xFE              ; cuadro pequeno (indicador)

; ---- Geometria de la pantalla ---------------------------------------------------
%define FILA_BARRA   19
%define COL_BARRA    30
%define ANCHO_BARRA  40
%define FILA_CINTA   21
%define COL_CINTA    2
%define ANCHO_CINTA  76
%define N_ALERTAS    4

inicio:
        mov     ax, VIDEO
        mov     es, ax                  ; ES apunta al bufer de video desde aqui

        ; Ocultar el cursor programando el controlador CRT de la tarjeta (sin BIOS):
        ; registro 0Ah (inicio del cursor), bit 5 = cursor apagado
        mov     dx, 0x3D4               ; puerto de indice del CRTC
        mov     al, 0x0A
        out     dx, al
        inc     dx                      ; 0x3D5: puerto de datos
        mov     al, 0x20
        out     dx, al

        call    pantalla_base
        mov     ax, [TICKS]
        mov     [tick_inicial], ax

; =============================================================================
; Ciclo en tiempo real. HLT detiene el procesador hasta la siguiente interrupcion;
; la del reloj (IRQ 0) llega 18.2 veces por segundo y el BIOS incrementa el
; contador en 0000:046C. Cada vez que despierta, el programa calcula cuantos
; ticks pasaron desde el inicio y actualiza solo lo que cambio.
; =============================================================================
ciclo:
        sti
        hlt
        mov     ax, [TICKS]
        sub     ax, [tick_inicial]      ; ticks transcurridos (la resta es modular)
        cmp     ax, [tick_previo]
        je      ciclo                   ; despierta por otra interrupcion: nada que hacer
        mov     [tick_previo], ax

        call    actualizar_reloj
        call    publicar_alertas
        call    actualizar_cinta
        call    actualizar_indicador
        jmp     ciclo

; =============================================================================
; Procedimientos de video
; =============================================================================

; -----------------------------------------------------------------------------
; posicion: DH = fila, DL = columna  ->  DI = (fila * 80 + columna) * 2
; Multiplica por 80 con desplazamientos: fila*80 = fila*64 + fila*16.
; Conserva todos los registros excepto DI.
; -----------------------------------------------------------------------------
posicion:
        push    ax
        mov     al, dh
        xor     ah, ah                  ; AX = fila
        mov     di, ax
        shl     di, 6                   ; fila * 64
        shl     ax, 4                   ; fila * 16
        add     di, ax                  ; fila * 80
        mov     al, dl
        xor     ah, ah
        add     di, ax                  ; + columna
        shl     di, 1                   ; * 2 bytes por celda
        pop     ax
        ret

; -----------------------------------------------------------------------------
; escribir: DH = fila, DL = columna, BL = atributo, SI = cadena terminada en 0
; Cada STOSW guarda AL (caracter) y AH (atributo) en ES:DI y avanza DI en 2.
; -----------------------------------------------------------------------------
escribir:
        push    ax
        push    si
        push    di
        call    posicion
        mov     ah, bl
.letra: lodsb                           ; AL = siguiente caracter de DS:SI
        test    al, al
        jz      .fin
        stosw
        jmp     .letra
.fin:   pop     di
        pop     si
        pop     ax
        ret

; -----------------------------------------------------------------------------
; rellenar: DH = fila, DL = columna, CH = alto, CL = ancho, AL = caracter, AH = atributo
; Llena un rectangulo con REP STOSW, una fila a la vez.
; -----------------------------------------------------------------------------
rellenar:
        push    bx
        push    cx
        push    dx
        push    di
        mov     bl, ch                  ; filas por llenar
.fila:  call    posicion
        push    cx
        xor     ch, ch                  ; CX = ancho
        rep     stosw
        pop     cx
        inc     dh
        dec     bl
        jnz     .fila
        pop     di
        pop     dx
        pop     cx
        pop     bx
        ret

; -----------------------------------------------------------------------------
; marco: DH = fila, DL = columna, CH = alto, CL = ancho, AH = atributo
; Dibuja un marco de linea doble.
; -----------------------------------------------------------------------------
marco:
        push    ax
        push    cx
        push    dx
        push    di
        ; linea superior
        call    posicion
        mov     al, ESQ_SI
        stosw
        mov     al, HORIZONTAL
        push    cx
        xor     ch, ch
        sub     cx, 2
        rep     stosw
        pop     cx
        mov     al, ESQ_SD
        stosw
        ; lados
        push    dx
        mov     bl, ch
        sub     bl, 2                   ; filas intermedias
.lado:  inc     dh
        call    posicion
        mov     al, VERTICAL
        mov     [es:di], ax             ; lado izquierdo
        push    cx
        xor     ch, ch
        dec     cx
        shl     cx, 1
        add     di, cx                  ; salta al lado derecho
        pop     cx
        mov     [es:di], ax
        dec     bl
        jnz     .lado
        ; linea inferior
        inc     dh
        call    posicion
        mov     al, ESQ_II
        stosw
        mov     al, HORIZONTAL
        push    cx
        xor     ch, ch
        sub     cx, 2
        rep     stosw
        pop     cx
        mov     al, ESQ_ID
        stosw
        pop     dx
        pop     di
        pop     dx
        pop     cx
        pop     ax
        ret

; -----------------------------------------------------------------------------
; numero: AX = valor (0-65535), DI = celda del ultimo digito, BL = atributo,
;         CX = digitos (con ceros a la izquierda). Escribe de derecha a izquierda.
; -----------------------------------------------------------------------------
numero:
        push    ax
        push    cx
        push    dx
        push    si
        push    di
        mov     si, 10
.digito:
        xor     dx, dx
        div     si                      ; AX = cociente, DX = residuo (0-9)
        add     dl, '0'
        mov     dh, bl
        mov     [es:di], dx             ; caracter + atributo en una sola escritura
        sub     di, 2                   ; celda anterior
        loop    .digito
        pop     di
        pop     si
        pop     dx
        pop     cx
        pop     ax
        ret

; =============================================================================
; Pantalla inicial: se dibuja una sola vez
; =============================================================================
pantalla_base:
        ; toda la pantalla en negro
        mov     dx, 0x0000
        mov     cx, 25 * 256 + COLUMNAS ; CH = 25 filas, CL = 80 columnas
        mov     ax, (A_NORMAL << 8) | ' '
        call    rellenar
        ; barra de titulo (fila 0)
        mov     cx, 1 * 256 + COLUMNAS
        mov     ax, (A_TITULO << 8) | ' '
        call    rellenar
        mov     dx, 0x0001
        mov     bl, A_TITULO
        mov     si, txt_titulo
        call    escribir
        mov     dx, 0x0042              ; fila 0, columna 66
        mov     si, txt_reloj
        call    escribir
        ; marco de avisos (filas 2 a 17, columnas 2 a 77)
        mov     dx, 0x0202
        mov     cx, 16 * 256 + 76
        mov     ah, A_MARCO
        call    marco
        mov     dx, 0x0206
        mov     bl, A_ENCABEZADO
        mov     si, txt_encabezado
        call    escribir
        mov     dx, 0x0905              ; fila 9, columna 5
        mov     bl, A_NORMAL
        mov     si, txt_esperando
        call    escribir
        ; barra de avance (fila 19)
        mov     dx, (FILA_BARRA << 8) | 3
        mov     si, txt_publicados
        call    escribir
        mov     dx, (FILA_BARRA << 8) | COL_BARRA
        mov     cx, 1 * 256 + ANCHO_BARRA
        mov     ax, (A_BARRA_VACIA << 8) | SOMBRA
        call    rellenar
        ; barra de estado (fila 24)
        mov     dx, 0x1800
        mov     cx, 1 * 256 + COLUMNAS
        mov     ax, (A_ESTADO << 8) | ' '
        call    rellenar
        mov     dx, 0x1801
        mov     bl, A_ESTADO
        mov     si, txt_estado
        call    escribir
        ret

; =============================================================================
; Actualizaciones en cada tick
; =============================================================================

; Reloj "T+ssss s" en la barra de titulo: segundos = ticks * 10 / 182
actualizar_reloj:
        mov     ax, [tick_previo]
        mov     cx, 10
        mul     cx                      ; DX:AX = ticks * 10
        mov     cx, 182
        div     cx                      ; AX = segundos (18.2 ticks por segundo)
        mov     dx, 0x0048              ; fila 0, columna 72: ultimo digito de "T+ 0000 s"
        call    posicion
        mov     bl, A_TITULO
        mov     cx, 4
        call    numero
        ret

; Publica cada aviso cuando llega su tick, una sola vez
publicar_alertas:
        mov     si, alertas
        mov     cx, N_ALERTAS
.revisar:
        mov     ax, [si]                ; tick de aparicion
        cmp     [tick_previo], ax
        jb      .siguiente              ; todavia no le toca
        cmp     byte [si + 2], 0
        jne     .siguiente              ; ya se mostro
        mov     byte [si + 2], 1
        call    dibujar_alerta
        inc     byte [publicadas]
        call    actualizar_barra
.siguiente:
        add     si, TAM_ALERTA
        loop    .revisar
        ret

; dibujar_alerta: SI = registro de la tabla de alertas
;   +0 tick, +2 mostrada, +3 fila, +4 atributo de la etiqueta,
;   +5 etiqueta, +7 mensaje, +9 detalle  (punteros de 16 bits)
dibujar_alerta:
        push    cx
        push    si
        cmp     byte [publicadas], 0
        jne     .sin_borrar
        push    si                      ; primera alerta: borrar "Esperando avisos..."
        mov     dx, 0x0905
        mov     cx, 1 * 256 + 60
        mov     ax, (A_NORMAL << 8) | ' '
        call    rellenar
        pop     si
.sin_borrar:
        mov     dh, [si + 3]
        mov     dl, 5
        mov     bl, [si + 4]
        push    si
        mov     si, [si + 5]
        call    escribir                ; etiqueta de color en la columna 5
        pop     si
        mov     dl, 17
        mov     bl, A_BRILLANTE
        push    si
        mov     si, [si + 7]
        call    escribir                ; mensaje en la columna 17
        pop     si
        inc     dh
        mov     bl, A_NORMAL
        mov     si, [si + 9]
        call    escribir                ; detalle en la fila siguiente
        pop     si
        pop     cx
        ret

; Barra de avance: 10 celdas llenas por aviso publicado
actualizar_barra:
        push    cx
        push    si
        mov     al, [publicadas]
        xor     ah, ah
        mov     cx, ax
        shl     cx, 3                   ; publicadas * 8
        shl     ax, 1                   ; publicadas * 2
        add     cx, ax                  ; publicadas * 10
        mov     dx, (FILA_BARRA << 8) | COL_BARRA
        call    posicion
        mov     ax, (A_BARRA_LLENA << 8) | BLOQUE
        rep     stosw
        mov     al, [publicadas]
        xor     ah, ah
        mov     dx, (FILA_BARRA << 8) | 22
        call    posicion
        mov     bl, A_BRILLANTE
        mov     cx, 1
        call    numero                  ; "n" de "Avisos publicados: n de 4"
        pop     si
        pop     cx
        ret

; Cinta de mensajes: avanza una letra cada 3 ticks (unas 6 por segundo)
actualizar_cinta:
        mov     ax, [tick_previo]
        xor     dx, dx
        mov     cx, 3
        div     cx                      ; AX = pasos
        xor     dx, dx
        mov     cx, LARGO_CINTA
        div     cx                      ; DX = primera letra visible (pasos mod largo)
        mov     si, txt_cinta
        add     si, dx
        mov     dx, (FILA_CINTA << 8) | COL_CINTA
        call    posicion
        mov     ah, A_ENCABEZADO
        mov     cx, ANCHO_CINTA
.letra: cmp     si, txt_cinta + LARGO_CINTA
        jb      .tomar
        mov     si, txt_cinta           ; al final del texto, vuelve al principio
.tomar: lodsb
        stosw
        loop    .letra
        ret

; Indicador de actividad: alterna su color cada 9 ticks (cerca de medio segundo)
actualizar_indicador:
        mov     ax, [tick_previo]
        xor     dx, dx
        mov     cx, 9
        div     cx
        mov     ah, A_LED
        test    al, 1
        jz      .poner
        mov     ah, A_ESTADO
.poner: mov     al, CUADRO
        mov     [es:24 * 160 + 78 * 2], ax
        ret

; =============================================================================
; Datos
; =============================================================================
tick_inicial:   dw 0
tick_previo:    dw 0xFFFF               ; distinto de 0: el primer tick siempre dibuja
publicadas:     db 0

; Tabla de alertas: el programa no cambia si se agregan o reordenan avisos
TAM_ALERTA      equ 11
alertas:
        dw 18                           ; 1 s
        db 0, 4, A_CRITICA
        dw et_critica, msg_1, det_1
        dw 36                           ; 2 s
        db 0, 7, A_ALERTA
        dw et_alerta, msg_2, det_2
        dw 55                           ; 3 s
        db 0, 10, A_AVISO
        dw et_aviso, msg_3, det_3
        dw 73                           ; 4 s
        db 0, 13, A_INFO
        dw et_info, msg_4, det_4

et_critica:     db "  CRITICA  ", 0
et_alerta:      db "  ALERTA   ", 0
et_aviso:       db "  AVISO    ", 0
et_info:        db "  INFO     ", 0

msg_1:  db "Sismo M6.2: evacue los edificios de la zona centro", 0
det_1:  db "Fuente: Sistema Sismologico | Vigente hasta nuevo aviso", 0
msg_2:  db "Lluvia intensa: cierre en Av. Insurgentes Sur", 0
det_2:  db "Horario: 18:00 a 22:00 | Use rutas alternas", 0
msg_3:  db "Simulacro de evacuaci", 0xA2, "n hoy a las 11:00 en escuelas", 0
det_3:  db "Participan 1,240 planteles | Duraci", 0xA2, "n: 15 minutos", 0
msg_4:  db "Vacunaci", 0xA2, "n gratuita en centros de salud", 0
det_4:  db "Lunes a viernes de 8:00 a 14:00 | Lleve su CURP", 0

txt_titulo:     db "CIUDADANO ALERT  |  Centro de avisos a la poblaci", 0xA2, "n", 0
txt_reloj:      db "T+ 0000 s", 0
txt_encabezado: db " AVISOS ACTIVOS ", 0
txt_esperando:  db "Esperando avisos...", 0
txt_publicados: db "Avisos publicados: 0 de 4", 0
txt_estado:     db "Modo texto 80x25 | B800:0000 | 4,000 bytes | sin BIOS de video", 0

txt_cinta:      db "*** Ciudadano Alert: mantenga la calma y siga las indicaciones "
                db "de Protecci", 0xA2, "n Civil ***      "
LARGO_CINTA     equ $ - txt_cinta
