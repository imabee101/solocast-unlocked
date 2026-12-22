"""A small 8051 assembler: just the instructions and directives firmware/patches.asm needs.

Two passes. The result is a list of sections; build.py decides where and whether they may be written.
To use another instruction, add a line to ENCODE and one to the simulator in tests/cpu8051.py.
"""
import re
from dataclasses import dataclass, field

# operand kinds: a = 16-bit address, i = 8-bit value, r = relative jump target
ENCODE = {
    "nop": (0x00, ""), "ret": (0x22, ""), "clr a": (0xE4, ""), "inc a": (0x04, ""), "inc dptr": (0xA3, ""),
    "movx a,@dptr": (0xE0, ""), "movx @dptr,a": (0xF0, ""),
    "ljmp": (0x02, "a"), "lcall": (0x12, "a"), "mov dptr,#": (0x90, "a"),
    "mov a,#": (0x74, "i"), "orl a,#": (0x44, "i"), "anl a,#": (0x54, "i"), "xrl a,#": (0x64, "i"),
    "sjmp": (0x80, "r"), "jz": (0x60, "r"), "jnz": (0x70, "r"),
}  # fmt: skip
SIZE = {"": 1, "i": 2, "r": 2, "a": 3}


class AsmError(ValueError):
    pass


@dataclass
class Section:
    address: int
    expect: bytes | None  # None: unused flash, FF
    line: int
    code: bytearray = field(default_factory=bytearray)


def number(text: str, symbols: dict[str, int], line: int) -> int:
    text = text.strip()
    if re.fullmatch(r"[0-9][0-9a-fA-F]*h", text):
        return int(text[:-1], 16)
    if text.isdigit():
        return int(text)
    if text in symbols:
        return symbols[text]
    raise AsmError(f"line {line}: unknown value {text!r}")


def _match(text: str):
    """Split an instruction into its table entry and operand."""
    flat = re.sub(r"\s*,\s*", ",", re.sub(r"\s+", " ", text))
    bit = re.fullmatch(r"(jn?b) acc\.([0-7]),(\S+)", flat)
    if bit:
        return ({"jnb": 0x30, "jb": 0x20}[bit[1]], 0xE0 + int(bit[2])), "b", bit[3]
    if flat in ENCODE and not ENCODE[flat][1]:
        return (ENCODE[flat][0],), "", ""
    for key, (op, kind) in ENCODE.items():
        if not kind:
            continue
        prefix = key if key.endswith("#") else key + " "
        if flat.startswith(prefix) and len(flat) > len(prefix):
            return (op,), kind, flat[len(prefix) :]
    return None, None, None


def assemble(source: str, symbols: dict[str, int]) -> list[Section]:
    symbols = dict(symbols)
    sections: list[Section] = []
    items = []  # (line number, section, address, opcode bytes, kind, operand)
    address = None
    for n, raw in enumerate(source.splitlines(), 1):
        text = raw.split(";")[0].strip()
        if not text:
            continue
        if text.startswith(".equ"):
            _, name, value = text.split(None, 2)
            symbols[name] = number(value, symbols, n)
            continue
        if text.startswith((".patch", ".free")):
            m = re.fullmatch(r'\.patch\s+(\S+)\s+"([0-9A-Fa-f ]+)"', text) or re.fullmatch(r"\.free\s+(\S+)", text)
            if not m:
                raise AsmError(f"line {n}: bad directive")
            address = number(m[1], symbols, n)
            expect = bytes.fromhex(m[2]) if text.startswith(".patch") else None
            sections.append(Section(address, expect, n))
            continue
        label = re.match(r"([A-Za-z_]\w*):\s*", text)
        if label:
            if label[1] in symbols:
                raise AsmError(f"line {n}: {label[1]} is defined twice")
            symbols[label[1]] = address if address is not None else 0
            text = text[label.end() :]
            if not text:
                continue
        if address is None:
            raise AsmError(f"line {n}: code outside a section")
        if text.startswith(".byte"):
            for value in text[5:].split(","):
                items.append((n, sections[-1], address, (), "v", value))
                address += 1
            continue
        opcode, kind, operand = _match(text)
        if opcode is None:
            raise AsmError(f"line {n}: unknown instruction {text!r}")
        items.append((n, sections[-1], address, opcode, kind, operand))
        address += 3 if kind == "b" else SIZE[kind]

    for n, section, at, opcode, kind, operand in items:
        out = bytes(opcode)
        if kind:
            value = number(operand, symbols, n)
            if kind in "iv":
                if value > 0xFF:
                    raise AsmError(f"line {n}: {operand.strip()} does not fit in one byte")
                out += bytes([value])
            elif kind == "a":
                out += value.to_bytes(2, "big")
            else:  # relative
                jump = value - (at + len(out) + 1)
                if not -128 <= jump <= 127:
                    raise AsmError(f"line {n}: {operand} is too far away")
                out += bytes([jump & 0xFF])
        section.code += out

    for s in sections:
        if s.expect is not None:
            if len(s.code) > len(s.expect):
                raise AsmError(f"line {s.line}: patch is longer than the code it replaces")
            s.code += bytes(len(s.expect) - len(s.code))  # 00 = NOP
        s.code = bytes(s.code)
    return sections
