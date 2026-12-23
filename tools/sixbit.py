"""Encode 8085 bytes for TextSweeper's printable BASIC DATA strings."""
import sys

BIAS = 35  # '#' through 'b', avoiding quotes, spaces and control characters.


def encode(data):
    """Pack the high two bits first. Short groups precede complete groups."""
    result = bytearray()
    pos = 0
    while pos < len(data):
        size = (len(data) - pos) % 3 or 3
        group = data[pos:pos+size]
        high = sum((value >> 6) << (4 - 2*i) for i, value in enumerate(group))
        result.append(BIAS + high)
        result.extend(BIAS + (value & 63) for value in group)
        pos += size
    return result.decode('ascii')


def decode(text):
    """Reference decoder for tools and ROM fixtures."""
    symbols = [ord(c) - BIAS for c in text]
    if len(symbols) % 4 == 1 or any(v < 0 or v > 63 for v in symbols):
        raise ValueError('Invalid six-bit string')
    result = bytearray()
    pos = 0
    while pos < len(symbols):
        size = (len(symbols) - pos) % 4 or 4
        high = symbols[pos]
        for i, low in enumerate(symbols[pos+1:pos+size]):
            result.append(low | (((high >> (4 - 2*i)) & 3) << 6))
        pos += size
    return result


if __name__ == '__main__':
    data = bytes.fromhex(sys.stdin.read())
    for pos in range(0, len(data), 120):
        print(f'DATA "{encode(data[pos:pos+120])}"')
