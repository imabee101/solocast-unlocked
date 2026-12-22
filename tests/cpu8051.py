"""Runs the few 8051 instructions the patches use, on a dictionary of registers."""


def run(code: dict[int, int], start: int, xdata: dict[int, int], a=0xAA, dptr=0, limit=200):
    """Execute from `start` until the matching RET. Returns (A, DPTR). `code` maps address to byte."""
    pc, stack = start, []
    for _ in range(limit):
        op, b1, b2 = code[pc], code.get(pc + 1, 0), code.get(pc + 2, 0)
        relative = lambda size, value: pc + size + (value - 256 if value > 127 else value)  # noqa: B023, E731
        if op == 0x00:
            pc += 1
        elif op == 0x22:
            if not stack:
                return a, dptr
            pc = stack.pop()
        elif op == 0x02:
            pc = b1 << 8 | b2
        elif op == 0x12:
            stack.append(pc + 3)
            pc = b1 << 8 | b2
        elif op == 0x90:
            dptr, pc = b1 << 8 | b2, pc + 3
        elif op == 0xA3:
            dptr, pc = dptr + 1, pc + 1
        elif op == 0x74:
            a, pc = b1, pc + 2
        elif op == 0x44:
            a, pc = a | b1, pc + 2
        elif op == 0x54:
            a, pc = a & b1, pc + 2
        elif op == 0x64:
            a, pc = a ^ b1, pc + 2
        elif op == 0xE4:
            a, pc = 0, pc + 1
        elif op == 0x04:
            a, pc = (a + 1) & 0xFF, pc + 1
        elif op == 0xE0:
            a, pc = xdata.get(dptr, 0), pc + 1
        elif op == 0xF0:
            xdata[dptr], pc = a, pc + 1
        elif op == 0x80:
            pc = relative(2, b1)
        elif op == 0x60:
            pc = relative(2, b1) if a == 0 else pc + 2
        elif op == 0x70:
            pc = relative(2, b1) if a else pc + 2
        elif op in (0x20, 0x30) and b1 >= 0xE0 and b1 < 0xE8:
            bit = a >> (b1 & 7) & 1
            pc = relative(3, b2) if bit == (op == 0x20) else pc + 3
        else:
            raise AssertionError(f"instruction {op:02X} at {pc:04X} is not simulated")
    raise AssertionError("did not return")
