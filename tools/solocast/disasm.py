"""8051 disassembler, for studying an image you read from your own microphone.

  ./solocast disasm IMAGE 4B80 4BA0
"""

_SFR = {0x80: "P0", 0x81: "SP", 0x82: "DPL", 0x83: "DPH", 0x87: "PCON", 0x88: "TCON", 0x89: "TMOD", 0x90: "P1", 0x98: "SCON",
        0xA0: "P2", 0xA8: "IE", 0xB0: "P3", 0xB8: "IP", 0xD0: "PSW", 0xE0: "A", 0xF0: "B"}  # fmt: skip

# length, text. Operands: a16/a11 = address, r = relative, w = 16-bit value, i = 8-bit value, d = direct, b = bit
_PLAIN = """
00 1 NOP|02 3 LJMP a16|03 1 RR A|04 1 INC A|05 2 INC d|10 3 JBC b,r|12 3 LCALL a16|13 1 RRC A|14 1 DEC A|15 2 DEC d
20 3 JB b,r|22 1 RET|23 1 RL A|30 3 JNB b,r|32 1 RETI|33 1 RLC A|40 2 JC r|50 2 JNC r|60 2 JZ r|70 2 JNZ r
72 2 ORL C,b|73 1 JMP @A+DPTR|74 2 MOV A,#i|75 3 MOV d,#i|80 2 SJMP r|82 2 ANL C,b|83 1 MOVC A,@A+PC|84 1 DIV AB
85 3 MOV d,d|90 3 MOV DPTR,#w|92 2 MOV b,C|93 1 MOVC A,@A+DPTR|A0 2 ORL C,/b|A2 2 MOV C,b|A3 1 INC DPTR|A4 1 MUL AB
A5 1 DB A5|B0 2 ANL C,/b|B2 2 CPL b|B3 1 CPL C|B4 3 CJNE A,#i,r|B5 3 CJNE A,d,r|C0 2 PUSH d|C2 2 CLR b|C3 1 CLR C
C4 1 SWAP A|C5 2 XCH A,d|D0 2 POP d|D2 2 SETB b|D3 1 SETB C|D4 1 DA A|D5 3 DJNZ d,r|E0 1 MOVX A,@DPTR|E4 1 CLR A
E5 2 MOV A,d|F0 1 MOVX @DPTR,A|F4 1 CPL A|F5 2 MOV d,A
"""
_BY_REGISTER = {
    0: "1 INC %s", 1: "1 DEC %s", 2: "1 ADD A,%s", 3: "1 ADDC A,%s", 4: "1 ORL A,%s", 5: "1 ANL A,%s", 6: "1 XRL A,%s", 7: "2 MOV %s,#i",
    8: "2 MOV d,%s", 9: "1 SUBB A,%s", 10: "2 MOV %s,d", 11: "3 CJNE %s,#i,r", 12: "1 XCH A,%s", 14: "1 MOV A,%s", 15: "1 MOV %s,A",
}  # fmt: skip


def _table():
    t = {}
    for item in _PLAIN.replace("\n", "|").strip("|").split("|"):
        op, size, text = item.split(" ", 2)
        t[int(op, 16)] = int(size), text
    for i in range(8):
        t[i * 0x20 + 0x01], t[i * 0x20 + 0x11] = (2, "AJMP a11"), (2, "ACALL a11")
    for h, name in ((4, "ORL"), (5, "ANL"), (6, "XRL")):
        t[h * 16 + 2], t[h * 16 + 3] = (2, f"{name} d,A"), (3, f"{name} d,#i")
    for h, name in ((2, "ADD"), (3, "ADDC"), (4, "ORL"), (5, "ANL"), (6, "XRL"), (9, "SUBB")):
        t[h * 16 + 4], t[h * 16 + 5] = (2, f"{name} A,#i"), (2, f"{name} A,d")
    for k in range(10):
        r = f"@R{k}" if k < 2 else f"R{k - 2}"
        for h, item in _BY_REGISTER.items():
            size, text = item.split(" ", 1)
            t[h * 16 + 6 + k] = int(size), text % r
        if k < 2:
            t[0xD6 + k], t[0xE2 + k], t[0xF2 + k] = (1, f"XCHD A,{r}"), (1, f"MOVX A,{r}"), (1, f"MOVX {r},A")
        else:
            t[0xD6 + k] = 2, f"DJNZ {r},r"
    return t


_TABLE = _table()


def _direct(x: int) -> str:
    return _SFR.get(x, f"{x:02X}h")


def _bit(x: int) -> str:
    return f"{0x20 + x // 8:02X}h.{x % 8}" if x < 128 else f"{_direct(x & 0xF8)}.{x & 7}"


def decode(data: bytes, at: int) -> tuple[int, str]:
    size, text = _TABLE[data[at]]
    b = data[at + 1 : at + size]
    if len(b) < size - 1:
        return size, "??"
    if data[at] == 0x85:  # the only instruction that stores the source first
        return size, f"MOV {_direct(b[1])},{_direct(b[0])}"
    name, _, operands = text.partition(" ")
    out, i = [], 0
    for o in operands.split(",") if operands else []:
        if o == "a16":
            o = f"{b[0] << 8 | b[1]:04X}"
        elif o == "a11":
            o = f"{(at + 2) & 0xF800 | (data[at] >> 5) << 8 | b[0]:04X}"
        elif o == "r":
            o = f"{(at + size + (b[-1] ^ 128) - 128) & 0xFFFF:04X}"
        elif o == "#w":
            o = f"#{b[0] << 8 | b[1]:04X}"
        elif o in ("#i", "d", "b", "/b"):
            o = {"#i": f"#{b[i]:02X}", "d": _direct(b[i]), "b": _bit(b[i]), "/b": "/" + _bit(b[i])}[o]
            i += 1
        out.append(o)
    return size, (name + " " + ",".join(out)).strip()


def listing(data: bytes, start: int, end: int | None = None):
    at, end = start, len(data) if end is None else end
    while at < end:
        size, text = decode(data, at)
        yield at, data[at : at + size], text
        at += size
