"""
gcm.py : AES-128 and AES-128-GCM in plain Python, written out step by step.

The laptop uses this to check and decrypt what the FPGA sends. It is written
for reading, not speed, and it can return the intermediate values (H, J0,
keystream blocks, GHASH steps) so the demo can show them.

Run `python gcm.py` to check it against FIPS-197 and the GCM test cases 1-4.
"""

# ------------------------------------------------------------ GF(2^8) / AES
def xtime(a):
    a <<= 1
    return (a ^ 0x11B) & 0xFF if a & 0x100 else a


def gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = xtime(a)
        b >>= 1
    return r


def _sbox():
    inv = [0] * 256
    for a in range(1, 256):
        for b in range(1, 256):
            if gmul(a, b) == 1:
                inv[a] = b
                break
    box = []
    for x in range(256):
        b, out = inv[x], 0
        for i in range(8):
            bit = ((b >> i) ^ (b >> ((i + 4) % 8)) ^ (b >> ((i + 5) % 8)) ^
                   (b >> ((i + 6) % 8)) ^ (b >> ((i + 7) % 8)) ^ (0x63 >> i)) & 1
            out |= bit << i
        box.append(out)
    return box


SBOX = _sbox()
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def key_expansion(key):
    w = [list(key[4 * i:4 * i + 4]) for i in range(4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [SBOX[x] for x in t]
            t[0] ^= RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(11)]


def aes_encrypt(key, block):
    rks = key_expansion(key)
    s = [b ^ k for b, k in zip(block, rks[0])]
    for rnd in range(1, 11):
        s = [SBOX[x] for x in s]                                 # SubBytes
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]       # ShiftRows
        if rnd != 10:                                            # MixColumns
            m = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                m += [gmul(a[0], 2) ^ gmul(a[1], 3) ^ a[2] ^ a[3],
                      a[0] ^ gmul(a[1], 2) ^ gmul(a[2], 3) ^ a[3],
                      a[0] ^ a[1] ^ gmul(a[2], 2) ^ gmul(a[3], 3),
                      gmul(a[0], 3) ^ a[1] ^ a[2] ^ gmul(a[3], 2)]
            s = m
        s = [b ^ k for b, k in zip(s, rks[rnd])]                 # AddRoundKey
    return bytes(s)


# ------------------------------------------------------------------- GCM
def _b2i(b):
    return int.from_bytes(b, 'big')


def _i2b(i, n=16):
    return i.to_bytes(n, 'big')


def gf128_mul(x, y):
    """Multiplication in GF(2^128) as GCM defines it (SP 800-38D Alg. 1)."""
    z, v = 0, y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        v = (v >> 1) ^ (0xE1 << 120) if v & 1 else v >> 1
    return z


def _blocks(b):
    b = b + bytes((-len(b)) % 16)
    return [b[i:i + 16] for i in range(0, len(b), 16)]


def ghash(h, aad, ct):
    steps = []
    y = 0
    for blk in _blocks(aad) + _blocks(ct) + [_i2b(len(aad) * 8, 8) + _i2b(len(ct) * 8, 8)]:
        y = gf128_mul(y ^ _b2i(blk), _b2i(h))
        steps.append((blk, _i2b(y)))
    return _i2b(y), steps


def _ctr_blocks(key, iv, n):
    out = []
    for i in range(n):
        cb = iv + _i2b(2 + i, 4)               # counter starts at 2 (1 is J0)
        out.append((cb, aes_encrypt(key, cb)))
    return out


def gcm_encrypt(key, iv, pt, aad=b''):
    ks = _ctr_blocks(key, iv, (len(pt) + 15) // 16)
    stream = b''.join(k for _, k in ks)
    ct = bytes(a ^ b for a, b in zip(pt, stream))
    return ct, compute_tag(key, iv, aad, ct)[0]


def compute_tag(key, iv, aad, ct):
    """Returns (tag, details). details has H, J0, E_K(J0), S and GHASH steps."""
    h = aes_encrypt(key, bytes(16))
    j0 = iv + b'\x00\x00\x00\x01'
    ej0 = aes_encrypt(key, j0)
    s, steps = ghash(h, aad, ct)
    tag = bytes(a ^ b for a, b in zip(s, ej0))
    return tag, dict(H=h, J0=j0, EJ0=ej0, S=s, ghash=steps)


def gcm_decrypt(key, iv, ct, aad, tag):
    """Returns (plaintext or None, details). The tag is checked FIRST; on a
    bad tag no plaintext is produced at all (project brief §5.1)."""
    calc, det = compute_tag(key, iv, aad, ct)
    det['tag_calc'] = calc
    diff = 0
    for a, b in zip(calc, tag):                # compare every byte
        diff |= a ^ b
    if diff or len(tag) != 16:
        return None, det
    ks = _ctr_blocks(key, iv, (len(ct) + 15) // 16)
    det['keystream'] = ks
    stream = b''.join(k for _, k in ks)
    return bytes(a ^ b for a, b in zip(ct, stream)), det


# -------------------------------------------------------------- self-test
def selftest():
    k = bytes.fromhex('000102030405060708090a0b0c0d0e0f')
    assert aes_encrypt(k, bytes.fromhex('00112233445566778899aabbccddeeff')).hex() == \
        '69c4e0d86a7b0430d8cdb78070b4c55a'
    z = bytes(16)
    assert gcm_encrypt(z, bytes(12), b'')[1].hex() == '58e2fccefa7e3061367f1d57a4e7455a'
    c, t = gcm_encrypt(z, bytes(12), bytes(16))
    assert (c.hex(), t.hex()) == ('0388dace60b6a392f328c2b971b2fe78',
                                  'ab6e47d42cec13bdf53a67b21257bddf')
    k3 = bytes.fromhex('feffe9928665731c6d6a8f9467308308')
    iv3 = bytes.fromhex('cafebabefacedbaddecaf888')
    p3 = bytes.fromhex('d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72'
                       '1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255')
    c3, t3 = gcm_encrypt(k3, iv3, p3)
    assert t3.hex() == '4d5c2af327cd64a62cf35abd2ba6fab4'
    a4 = bytes.fromhex('feedfacedeadbeeffeedfacedeadbeefabaddad2')
    c4, t4 = gcm_encrypt(k3, iv3, p3[:60], a4)
    assert c4 == c3[:60] and t4.hex() == '5bc94fbc3221a5db94fae95ae7121a47'
    pt, _ = gcm_decrypt(k3, iv3, c4, a4, t4)
    assert pt == p3[:60]
    bad = bytes([t4[0] ^ 1]) + t4[1:]
    assert gcm_decrypt(k3, iv3, c4, a4, bad)[0] is None
    return True


if __name__ == '__main__':
    selftest()
    print('gcm.py self-test passed (FIPS-197 C.1, GCM test cases 1-4, bad tag rejected)')
