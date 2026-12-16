"""Exact finite checks for BEP 52 file trees and BEP 3 values."""
import argparse
import hashlib
import json
from pathlib import Path

CERT = Path(__file__).with_name("BEP52_CANONICAL_BENCODE_CERT.json")
BLOCK = 1 << 14
ZERO = bytes(32)


def digest(data):
    return hashlib.sha256(data).digest()


def layers(leaves):
    width = 1 << (len(leaves) - 1).bit_length()
    rows = [leaves + [ZERO] * (width - len(leaves))]
    while len(rows[-1]) > 1:
        row = rows[-1]
        rows.append([digest(a + b) for a, b in zip(row[::2], row[1::2], strict=True)])
    return rows


def sparse_root(data):
    # Carry a missing right sibling at the current height.
    row = [digest(data[i:i + BLOCK]) for i in range(0, len(data), BLOCK)]
    zero = ZERO
    while len(row) > 1:
        if len(row) % 2:
            row.append(zero)
        row = [digest(row[i] + row[i + 1]) for i in range(0, len(row), 2)]
        zero = digest(zero + zero)
    return row[0]


def proof(rows, index):
    return [row[(index >> level) ^ 1] for level, row in enumerate(rows[:-1])]


def verify(root, height, index, leaf, path):
    if len(path) != height or not 0 <= index < 1 << height or len(leaf) != 32:
        return False
    for sibling in path:
        if len(sibling) != 32:
            return False
        leaf = digest(sibling + leaf if index & 1 else leaf + sibling)
        index >>= 1
    return leaf == root


def flip(data):
    return bytes([data[0] ^ 1]) + data[1:]


def encode(value):
    if type(value) is int:
        return b'i' + str(value).encode() + b'e'
    if isinstance(value, bytes):
        return str(len(value)).encode() + b':' + value
    if isinstance(value, list):
        return b'l' + b''.join(map(encode, value)) + b'e'
    if isinstance(value, dict) and all(isinstance(k, bytes) for k in value):
        return b'd' + b''.join(encode(k) + encode(value[k]) for k in sorted(value)) + b'e'
    raise TypeError("unsupported value")


def decode(data, limit=32):
    def decimal(start, marker):
        end = data.index(marker, start)
        digits = data[start:end]
        if not digits.isdigit() or (len(digits) > 1 and digits.startswith(b'0')):
            raise ValueError("invalid decimal")
        return int(digits), end + 1

    def string(start):
        size, pos = decimal(start, b':')
        if size > len(data) - pos:
            raise ValueError("short string")
        return data[pos:pos + size], pos + size

    def parse(pos, depth):
        if depth > limit or pos >= len(data):
            raise ValueError("depth or end of input")
        tag = data[pos:pos + 1]
        if tag == b'i':
            neg = data[pos + 1:pos + 2] == b'-'
            n, end = decimal(pos + 1 + neg, b'e')
            if neg and n == 0:
                raise ValueError("negative zero")
            return (-n if neg else n), end
        if tag not in (b'l', b'd'):
            return string(pos)
        pos += 1
        result = [] if tag == b'l' else {}
        last = None
        while data[pos:pos + 1] != b'e':
            if tag == b'd':
                key, pos = string(pos)
                if last is not None and key <= last:
                    raise ValueError("key order")
                last = key
            value, pos = parse(pos, depth + 1)
            if tag == b'd':
                result[key] = value
            else:
                result.append(value)
        return result, pos + 1

    value, end = parse(0, 0)
    if end != len(data):
        raise ValueError("trailing input")
    return value


def study():
    counts = {}

    def check(kind, condition):
        if not condition:
            raise RuntimeError(f"{kind} failed after {counts.get(kind, 0)} successes")
        counts[kind] = counts.get(kind, 0) + 1

    roots = []
    blocks = [i.to_bytes(2, "big") * (BLOCK // 2) for i in range(1, 66)]
    for n in range(1, 66):
        # A short final block must be hashed at its actual length.
        parts = blocks[:n - 1] + [blocks[n - 1][:n * 17]]
        rows = layers(list(map(digest, parts)))
        height = len(rows) - 1
        root = rows[-1][0]
        roots.append(root.hex())
        check("root", root == sparse_root(b''.join(parts)))
        check("width", n <= 1 << height < 2 * n)
        zero = ZERO
        for level, row in enumerate(rows):
            start = (n + (1 << level) - 1) >> level
            for node in row[start:]:
                check("zero_subtree", node == zero)
            zero = digest(zero + zero)
        for index, leaf in enumerate(rows[0]):
            path = proof(rows, index)
            check("complete", verify(root, height, index, leaf, path))
            check("forged_leaf", not verify(root, height, index, flip(leaf), path))
            check("extended", not verify(root, height, index, leaf, path + [ZERO]))
            check("outside", not verify(root, height, 1 << height, leaf, path))
            if height:
                check("short", not verify(root, height, index, leaf, path[:-1]))
            for j, sibling in enumerate(path):
                bad = path.copy()
                bad[j] = flip(sibling)
                check("forged_uncle", not verify(root, height, index, leaf, bad))

    def reject(raw, limit=32):
        try:
            decode(raw, limit)
        except ValueError:
            check("rejected", True)
            return
        raise RuntimeError(f"accepted malformed input {raw!r}")

    values = [*range(-1000, 1001), 10**120, -(10**120), b'', bytes(range(256)), [], {},
              {b'z': [0, {}, [b'e']], b'': -1, b'zz': b':', b'\xff': [42]}]
    for value in values:
        raw = encode(value)
        check("round_trip", decode(raw) == value and encode(decode(raw)) == raw)
        reject(raw + b'e')
    for raw in (b'', b'i-0e', b'i00e', b'i01e', b'i-01e', b'i+1e', b'ie', b'i1',
                b'01:x', b'-1:', b'2:x', b'd1:bi1e1:ai2ee', b'd1:ai1e1:ai2ee',
                b'di1ei1ee', b'd1:ae', b'l', b'e', b'le0:', b'i1e!'):
        reject(raw)
    for d in range(66):
        for start in (b'l', b'd0:'):
            outer = start * d
            end = b'e' * d
            for inner in (b'le', b'de', b'i0e', b'0:'):
                raw = outer + inner + end
                check("boundary", encode(decode(raw, d)) == raw)
                reject(start + raw + b'e', d)
    return {"checks": sum(counts.values()), "counts": counts, "failures": 0,
            "sha256_roots_by_leaf_count_1_to_65": roots}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = json.dumps(study(), indent=2, sort_keys=True) + "\n"
    if args.check and CERT.read_bytes() != result.encode():
        raise SystemExit("certificate mismatch")
    if args.write:
        CERT.write_bytes(result.encode())
    print(result, end="")
