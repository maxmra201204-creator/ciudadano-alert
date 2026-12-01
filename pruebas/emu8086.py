"""emu8086.py - Emulador minimo de x86 en modo real (16 bits) para probar Ciudadano Alert.

No es un emulador completo: implementa las instrucciones que usan arranque.asm y
alerta.asm (y algunas mas), 1 MiB de memoria, un "BIOS" de juguete con INT 13h
(leer sectores de la imagen de disco) y el contador de ticks en 0000:046C.
Cada HLT se interpreta como "llego la interrupcion del reloj": suma 1 al contador.

Sirve para ejecutar el programa en las pruebas sin hardware ni QEMU, y para tomar
"fotos" del bufer de video (0xB8000) en cualquier tick. La prueba definitiva corre
en QEMU con un BIOS real (ver pruebas/qemu_captura.py y el flujo de GitHub Actions).
"""

MEM = 1 << 20
REG16 = ['ax', 'cx', 'dx', 'bx', 'sp', 'bp', 'si', 'di']
SEGS = ['es', 'cs', 'ss', 'ds']


class Alto(Exception):
    pass


class CPU:
    def __init__(self, imagen: bytes):
        self.m = bytearray(MEM)
        self.disco = imagen
        self.r = dict.fromkeys(REG16, 0)
        self.s = dict.fromkeys(SEGS, 0)
        self.ip = 0x7C00
        self.cf = self.zf = self.sf = self.of = self.df = 0
        self.ifl = 0
        self.instrucciones = 0
        self.puertos = []                 # escrituras a puertos de E/S: (puerto, valor)
        # el BIOS copia el primer sector a 0000:7C00 y deja DL = 0 (disquete A:)
        self.m[0x7C00:0x7E00] = imagen[:512]
        self.r['dx'] = 0

    # ---- registros de 8 bits -------------------------------------------------
    def get8(self, i):
        reg = REG16[i & 3]
        return (self.r[reg] >> 8) & 0xFF if i >= 4 else self.r[reg] & 0xFF

    def set8(self, i, v):
        reg = REG16[i & 3]
        if i >= 4:
            self.r[reg] = (self.r[reg] & 0x00FF) | ((v & 0xFF) << 8)
        else:
            self.r[reg] = (self.r[reg] & 0xFF00) | (v & 0xFF)

    # ---- memoria -----------------------------------------------------------
    def lin(self, seg, off):
        return ((self.s[seg] << 4) + (off & 0xFFFF)) & (MEM - 1)

    def rb(self, seg, off):
        return self.m[self.lin(seg, off)]

    def rw(self, seg, off):
        return self.rb(seg, off) | (self.rb(seg, off + 1) << 8)

    def wb(self, seg, off, v):
        self.m[self.lin(seg, off)] = v & 0xFF

    def ww(self, seg, off, v):
        self.wb(seg, off, v)
        self.wb(seg, off + 1, v >> 8)

    def fetch8(self):
        v = self.rb('cs', self.ip)
        self.ip = (self.ip + 1) & 0xFFFF
        return v

    def fetch16(self):
        return self.fetch8() | (self.fetch8() << 8)

    def push(self, v):
        self.r['sp'] = (self.r['sp'] - 2) & 0xFFFF
        self.ww('ss', self.r['sp'], v)

    def pop(self):
        v = self.rw('ss', self.r['sp'])
        self.r['sp'] = (self.r['sp'] + 2) & 0xFFFF
        return v

    # ---- ModR/M de 16 bits ----------------------------------------------------
    def modrm(self):
        b = self.fetch8()
        mod, reg, rm = b >> 6, (b >> 3) & 7, b & 7
        if mod == 3:
            return mod, reg, rm, None, None
        r = self.r
        bases = [r['bx'] + r['si'], r['bx'] + r['di'], r['bp'] + r['si'], r['bp'] + r['di'],
                 r['si'], r['di'], r['bp'], r['bx']]
        seg = 'ss' if rm in (2, 3, 6) else 'ds'
        if mod == 0 and rm == 6:
            off, seg = self.fetch16(), 'ds'
        else:
            off = bases[rm]
            if mod == 1:
                d = self.fetch8()
                off += d - 256 if d > 127 else d
            elif mod == 2:
                off += self.fetch16()
        if self.seg_override:
            seg = self.seg_override
        return mod, reg, rm, seg, off & 0xFFFF

    def leer_rm(self, ancho, mod, rm, seg, off):
        if mod == 3:
            return self.r[REG16[rm]] if ancho == 16 else self.get8(rm)
        return self.rw(seg, off) if ancho == 16 else self.rb(seg, off)

    def escribir_rm(self, ancho, mod, rm, seg, off, v):
        if mod == 3:
            if ancho == 16:
                self.r[REG16[rm]] = v & 0xFFFF
            else:
                self.set8(rm, v)
        elif ancho == 16:
            self.ww(seg, off, v)
        else:
            self.wb(seg, off, v)

    # ---- banderas ---------------------------------------------------------------
    def flags_logica(self, v, ancho):
        mascara = (1 << ancho) - 1
        v &= mascara
        self.zf = int(v == 0)
        self.sf = (v >> (ancho - 1)) & 1
        self.cf = self.of = 0
        return v

    def alu(self, op, a, b, ancho):
        """op: 0 add 1 or 2 adc 3 sbb 4 and 5 sub 6 xor 7 cmp. Devuelve (resultado, escribir?)."""
        mascara = (1 << ancho) - 1
        signo = 1 << (ancho - 1)
        if op in (0, 2):
            c = self.cf if op == 2 else 0
            r = a + b + c
            self.cf = int(r > mascara)
            r &= mascara
            self.of = int(((a ^ r) & (b ^ r) & signo) != 0)
        elif op in (3, 5, 7):
            c = self.cf if op == 3 else 0
            r = (a - b - c) & mascara
            self.cf = int(a < b + c)
            self.of = int(((a ^ b) & (a ^ r) & signo) != 0)
        else:
            r = {1: a | b, 4: a & b, 6: a ^ b}[op]
            r = self.flags_logica(r, ancho)
            return r, True
        self.zf = int(r == 0)
        self.sf = int((r & signo) != 0)
        return r, op != 7

    def condicion(self, cc):
        z, c, s, o = self.zf, self.cf, self.sf, self.of
        t = [o, c, z, c or z, s, None, s != o, z or (s != o)][cc >> 1]
        if t is None:
            raise NotImplementedError('JP/JNP')
        t = bool(t)
        return not t if cc & 1 else t

    # ---- BIOS de juguete ---------------------------------------------------------
    def interrupcion(self, n):
        if n == 0x13 and (self.r['ax'] >> 8) == 0x02:
            cuantos, sector = self.r['ax'] & 0xFF, self.r['cx'] & 0x3F
            cil, cabeza = self.r['cx'] >> 8, self.r['dx'] >> 8
            lba = (cil * 2 + cabeza) * 18 + sector - 1   # disquete de 1.44 MB
            datos = self.disco[lba * 512:(lba + cuantos) * 512]
            destino = self.lin('es', self.r['bx'])
            self.m[destino:destino + len(datos)] = datos
            self.r['ax'] = cuantos
            self.cf = 0
        else:
            raise NotImplementedError(f'INT {n:02X}h AX={self.r["ax"]:04X}')

    # ---- ejecucion ------------------------------------------------------------------
    def paso(self):
        self.seg_override = None
        rep = None
        while True:
            op = self.fetch8()
            if op in (0x26, 0x2E, 0x36, 0x3E):
                self.seg_override = SEGS[(op >> 3) & 3]
            elif op in (0xF2, 0xF3):
                rep = op
            else:
                break
        self.instrucciones += 1
        r = self.r

        if op < 0x40 and (op & 7) < 6:                     # ALU: add/or/adc/sbb/and/sub/xor/cmp
            alu, forma = op >> 3, op & 7
            if forma < 4:
                ancho = 16 if forma & 1 else 8
                mod, reg, rm, seg, off = self.modrm()
                a = self.leer_rm(ancho, mod, rm, seg, off)
                b = r[REG16[reg]] if ancho == 16 else self.get8(reg)
                if forma & 2:                                # reg, r/m
                    v, w = self.alu(alu, b, a, ancho)
                    if w:
                        if ancho == 16:
                            r[REG16[reg]] = v
                        else:
                            self.set8(reg, v)
                else:
                    v, w = self.alu(alu, a, b, ancho)
                    if w:
                        self.escribir_rm(ancho, mod, rm, seg, off, v)
            elif forma == 4:
                v, w = self.alu(alu, self.get8(0), self.fetch8(), 8)
                if w:
                    self.set8(0, v)
            else:
                v, w = self.alu(alu, r['ax'], self.fetch16(), 16)
                if w:
                    r['ax'] = v
        elif 0x40 <= op <= 0x4F:                             # inc/dec r16 (CF no cambia)
            reg = REG16[op & 7]
            cf = self.cf
            r[reg], _ = self.alu(0 if op < 0x48 else 5, r[reg], 1, 16)
            self.cf = cf
        elif 0x50 <= op <= 0x57:
            self.push(r[REG16[op & 7]])
        elif 0x58 <= op <= 0x5F:
            r[REG16[op & 7]] = self.pop()
        elif 0x70 <= op <= 0x7F:
            d = self.fetch8()
            if self.condicion(op & 0xF):
                self.ip = (self.ip + (d - 256 if d > 127 else d)) & 0xFFFF
        elif op in (0x80, 0x81, 0x83):
            ancho = 8 if op == 0x80 else 16
            mod, reg, rm, seg, off = self.modrm()
            a = self.leer_rm(ancho, mod, rm, seg, off)
            if op == 0x81:
                b = self.fetch16()
            else:
                b = self.fetch8()
                if op == 0x83 and b > 127:
                    b = (b - 256) & 0xFFFF
            v, w = self.alu(reg, a, b, ancho)
            if w:
                self.escribir_rm(ancho, mod, rm, seg, off, v)
        elif op in (0x84, 0x85):                             # test r/m, reg
            ancho = 16 if op & 1 else 8
            mod, reg, rm, seg, off = self.modrm()
            b = r[REG16[reg]] if ancho == 16 else self.get8(reg)
            self.flags_logica(self.leer_rm(ancho, mod, rm, seg, off) & b, ancho)
        elif 0x88 <= op <= 0x8B:                             # mov
            ancho = 16 if op & 1 else 8
            mod, reg, rm, seg, off = self.modrm()
            if op & 2:
                v = self.leer_rm(ancho, mod, rm, seg, off)
                if ancho == 16:
                    r[REG16[reg]] = v
                else:
                    self.set8(reg, v)
            else:
                v = r[REG16[reg]] if ancho == 16 else self.get8(reg)
                self.escribir_rm(ancho, mod, rm, seg, off, v)
        elif op == 0x8C:
            mod, reg, rm, seg, off = self.modrm()
            self.escribir_rm(16, mod, rm, seg, off, self.s[SEGS[reg]])
        elif op == 0x8E:
            mod, reg, rm, seg, off = self.modrm()
            self.s[SEGS[reg]] = self.leer_rm(16, mod, rm, seg, off)
        elif op == 0x90:
            pass
        elif op in (0xA0, 0xA1, 0xA2, 0xA3):                 # mov acumulador <-> [moffs]
            off = self.fetch16()
            seg = self.seg_override or 'ds'
            if op == 0xA0:
                self.set8(0, self.rb(seg, off))
            elif op == 0xA1:
                r['ax'] = self.rw(seg, off)
            elif op == 0xA2:
                self.wb(seg, off, r['ax'])
            else:
                self.ww(seg, off, r['ax'])
        elif op in (0xAA, 0xAB, 0xAC, 0xAD):                 # stos / lods
            ancho = 2 if op & 1 else 1
            paso = -ancho if self.df else ancho
            veces = r['cx'] if rep else 1
            for _ in range(veces):
                if op in (0xAA, 0xAB):
                    if ancho == 2:
                        self.ww('es', r['di'], r['ax'])
                    else:
                        self.wb('es', r['di'], r['ax'])
                    r['di'] = (r['di'] + paso) & 0xFFFF
                else:
                    seg = self.seg_override or 'ds'
                    if ancho == 2:
                        r['ax'] = self.rw(seg, r['si'])
                    else:
                        self.set8(0, self.rb(seg, r['si']))
                    r['si'] = (r['si'] + paso) & 0xFFFF
            if rep:
                r['cx'] = 0
        elif op in (0xA8, 0xA9):
            if op == 0xA8:
                self.flags_logica(self.get8(0) & self.fetch8(), 8)
            else:
                self.flags_logica(r['ax'] & self.fetch16(), 16)
        elif 0xB0 <= op <= 0xB7:
            self.set8(op & 7, self.fetch8())
        elif 0xB8 <= op <= 0xBF:
            r[REG16[op & 7]] = self.fetch16()
        elif op in (0xC0, 0xC1, 0xD0, 0xD1, 0xD2, 0xD3):     # shl / shr / sar
            ancho = 16 if op & 1 else 8
            mod, reg, rm, seg, off = self.modrm()
            n = self.fetch8() if op in (0xC0, 0xC1) else (1 if op in (0xD0, 0xD1) else self.get8(1))
            n &= 0x1F
            v = self.leer_rm(ancho, mod, rm, seg, off)
            mascara = (1 << ancho) - 1
            if n:
                if reg == 4:                                 # shl
                    self.cf = (v >> (ancho - n)) & 1 if n <= ancho else 0
                    v = (v << n) & mascara
                elif reg == 5:                               # shr
                    self.cf = (v >> (n - 1)) & 1
                    v >>= n
                elif reg == 7:                               # sar
                    s = v - (1 << ancho) if v >> (ancho - 1) else v
                    self.cf = (s >> (n - 1)) & 1
                    v = (s >> n) & mascara
                else:
                    raise NotImplementedError(f'rotacion /{reg}')
                self.zf = int(v == 0)
                self.sf = (v >> (ancho - 1)) & 1
                self.escribir_rm(ancho, mod, rm, seg, off, v)
        elif op == 0xC3:
            self.ip = self.pop()
        elif op in (0xC6, 0xC7):
            ancho = 16 if op & 1 else 8
            mod, reg, rm, seg, off = self.modrm()
            v = self.fetch16() if ancho == 16 else self.fetch8()
            self.escribir_rm(ancho, mod, rm, seg, off, v)
        elif op == 0xCD:
            self.interrupcion(self.fetch8())
        elif op == 0xE2:                                     # loop
            d = self.fetch8()
            r['cx'] = (r['cx'] - 1) & 0xFFFF
            if r['cx']:
                self.ip = (self.ip + (d - 256 if d > 127 else d)) & 0xFFFF
        elif op == 0xE8:
            d = self.fetch16()
            self.push(self.ip)
            self.ip = (self.ip + d) & 0xFFFF
        elif op == 0xE9:
            self.ip = (self.ip + self.fetch16()) & 0xFFFF
        elif op == 0xEA:
            ip, cs = self.fetch16(), self.fetch16()
            self.ip, self.s['cs'] = ip, cs
        elif op == 0xEB:
            d = self.fetch8()
            self.ip = (self.ip + (d - 256 if d > 127 else d)) & 0xFFFF
        elif op in (0xE6, 0xE7, 0xEE, 0xEF):                 # out: se registra el puerto y el valor
            puerto = self.fetch8() if op in (0xE6, 0xE7) else r['dx']
            self.puertos.append((puerto, r['ax'] & (0xFF if op in (0xE6, 0xEE) else 0xFFFF)))
        elif op == 0xF4:                                     # hlt: llega el tick del reloj
            if not self.ifl:
                raise Alto('HLT con interrupciones desactivadas')
            tick = int.from_bytes(self.m[0x46C:0x470], 'little') + 1
            self.m[0x46C:0x470] = (tick & 0xFFFFFFFF).to_bytes(4, 'little')
            self.ticks_avanzados += 1
        elif op in (0xF6, 0xF7):
            ancho = 16 if op & 1 else 8
            mod, reg, rm, seg, off = self.modrm()
            v = self.leer_rm(ancho, mod, rm, seg, off)
            if reg == 0:                                     # test r/m, imm
                imm = self.fetch16() if ancho == 16 else self.fetch8()
                self.flags_logica(v & imm, ancho)
            elif reg == 4:                                   # mul
                if ancho == 16:
                    p = r['ax'] * v
                    r['ax'], r['dx'] = p & 0xFFFF, p >> 16
                    self.cf = self.of = int(r['dx'] != 0)
                else:
                    p = self.get8(0) * v
                    r['ax'] = p & 0xFFFF
                    self.cf = self.of = int(p > 0xFF)
            elif reg == 6:                                   # div
                if v == 0:
                    raise ZeroDivisionError('DIV entre 0')
                if ancho == 16:
                    n = (r['dx'] << 16) | r['ax']
                    q, m = divmod(n, v)
                    if q > 0xFFFF:
                        raise OverflowError('DIV: cociente mayor que 16 bits')
                    r['ax'], r['dx'] = q, m
                else:
                    q, m = divmod(r['ax'], v)
                    if q > 0xFF:
                        raise OverflowError('DIV: cociente mayor que 8 bits')
                    r['ax'] = (m << 8) | q
            else:
                raise NotImplementedError(f'F6/F7 /{reg}')
        elif op == 0xFA:
            self.ifl = 0
        elif op == 0xFB:
            self.ifl = 1
        elif op == 0xFC:
            self.df = 0
        elif op == 0xFD:
            self.df = 1
        elif op in (0xFE, 0xFF):
            ancho = 16 if op & 1 else 8
            mod, reg, rm, seg, off = self.modrm()
            if reg in (0, 1):                                # inc / dec (CF no cambia)
                cf = self.cf
                v, _ = self.alu(0 if reg == 0 else 5, self.leer_rm(ancho, mod, rm, seg, off), 1, ancho)
                self.cf = cf
                self.escribir_rm(ancho, mod, rm, seg, off, v)
            elif reg == 6 and ancho == 16:
                self.push(self.leer_rm(16, mod, rm, seg, off))
            else:
                raise NotImplementedError(f'FE/FF /{reg}')
        else:
            raise NotImplementedError(f'opcode {op:02X} en {self.s["cs"]:04X}:{(self.ip - 1) & 0xFFFF:04X}')

    def ejecutar_hasta_tick(self, ticks, limite=50_000_000):
        """Ejecuta hasta que el programa haya consumido 'ticks' interrupciones del reloj."""
        objetivo = self.ticks_avanzados + ticks
        while self.ticks_avanzados < objetivo:
            self.paso()
            if self.instrucciones > limite:
                raise RuntimeError('demasiadas instrucciones: posible ciclo infinito')

    ticks_avanzados = 0

    def video(self):
        """Copia de los 4,000 bytes del bufer de video (80 x 25 celdas de 2 bytes)."""
        return bytes(self.m[0xB8000:0xB8000 + 4000])
