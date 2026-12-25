"""Reference arithmetic for the lecture notes.

Every worked example in the notes is computed here, and the implementation is
checked against FIPS-197 and the McGrew-Viega GCM test cases before any value
is used (run this file directly to see the self-test).
"""
from math import comb

# ---------------------------------------------------------------- GF(2^8)
AES_POLY = 0x11B  # x^8 + x^4 + x^3 + x + 1


def xtime(a):
    a <<= 1
    if a & 0x100:
        a ^= AES_POLY
    return a & 0xFF


def gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = xtime(a)
        b >>= 1
    return r


def gmul_trace(a, b):
    """Steps of the shift-and-add multiplication a*b (for the notes)."""
    steps = []
    powers = [a]
    for _ in range(7):
        powers.append(xtime(powers[-1]))
    r = 0
    for i in range(8):
        if (b >> i) & 1:
            r ^= powers[i]
            steps.append((i, powers[i]))
    return powers, steps, r


def ginv(a):
    if a == 0:
        return 0
    for b in range(1, 256):
        if gmul(a, b) == 1:
            return b
    raise ValueError


def affine(b):
    c = 0x63
    out = 0
    for i in range(8):
        bit = ((b >> i) ^ (b >> ((i + 4) % 8)) ^ (b >> ((i + 5) % 8)) ^
               (b >> ((i + 6) % 8)) ^ (b >> ((i + 7) % 8)) ^ (c >> i)) & 1
        out |= bit << i
    return out


SBOX = [affine(ginv(x)) for x in range(256)]

# ------------------------------------------------------------------- AES
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]


def to_state(b16):
    """bytes -> 4x4 list s[row][col] (column-major, as FIPS-197)."""
    return [[b16[r + 4 * c] for c in range(4)] for r in range(4)]


def from_state(s):
    return bytes(s[r][c] for c in range(4) for r in range(4))


def sub_bytes(s):
    return [[SBOX[x] for x in row] for row in s]


def shift_rows(s):
    return [s[r][r:] + s[r][:r] for r in range(4)]


def mix_column(col):
    a0, a1, a2, a3 = col
    return [gmul(a0, 2) ^ gmul(a1, 3) ^ a2 ^ a3,
            a0 ^ gmul(a1, 2) ^ gmul(a2, 3) ^ a3,
            a0 ^ a1 ^ gmul(a2, 2) ^ gmul(a3, 3),
            gmul(a0, 3) ^ a1 ^ a2 ^ gmul(a3, 2)]


def mix_columns(s):
    cols = [mix_column([s[r][c] for r in range(4)]) for c in range(4)]
    return [[cols[c][r] for c in range(4)] for r in range(4)]


def add_round_key(s, k):
    return [[s[r][c] ^ k[r][c] for c in range(4)] for r in range(4)]


def key_expansion(key, trace=False):
    w = [list(key[4 * i:4 * i + 4]) for i in range(4)]
    steps = []
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            rot = t[1:] + t[:1]
            sub = [SBOX[x] for x in rot]
            rc = RCON[i // 4 - 1]
            t = [sub[0] ^ rc] + sub[1:]
            if trace and i == 4:
                steps.append(dict(prev=list(w[i - 1]), rot=rot, sub=sub, rcon=rc,
                                  after_rcon=list(t), w_im4=list(w[i - 4])))
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    rks = [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(11)]
    return (rks, steps) if trace else rks


def aes_encrypt(key, pt, trace=False):
    rks = key_expansion(key)
    s = add_round_key(to_state(pt), to_state(rks[0]))
    tr = [dict(round=0, start=to_state(pt), key=to_state(rks[0]), out=s)]
    for rnd in range(1, 11):
        d = dict(round=rnd, start=s)
        s = sub_bytes(s); d['sb'] = s
        s = shift_rows(s); d['sr'] = s
        if rnd != 10:
            s = mix_columns(s); d['mc'] = s
        d['key'] = to_state(rks[rnd])
        s = add_round_key(s, d['key']); d['out'] = s
        tr.append(d)
    out = from_state(s)
    return (out, tr) if trace else out


# ------------------------------------------------------------- GF(2^128)
R128 = 0xE1 << 120


def gf128_mul(x, y):
    """GCM multiplication (bit-reflected, SP 800-38D Algorithm 1)."""
    z, v = 0, y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        v = (v >> 1) ^ R128 if v & 1 else v >> 1
    return z


def b2i(b):
    return int.from_bytes(b, 'big')


def i2b(i, n=16):
    return i.to_bytes(n, 'big')


def pad16(b):
    return b + bytes((-len(b)) % 16)


def ghash(h, aad, ct, trace=False):
    blocks = [pad16(aad)[i:i + 16] for i in range(0, len(pad16(aad)), 16)] if aad else []
    blocks += [pad16(ct)[i:i + 16] for i in range(0, len(pad16(ct)), 16)] if ct else []
    blocks.append(i2b(len(aad) * 8, 8) + i2b(len(ct) * 8, 8))
    y = 0
    steps = []
    for blk in blocks:
        y = gf128_mul(y ^ b2i(blk), h)
        steps.append((blk, y))
    return (i2b(y), steps) if trace else i2b(y)


def inc32(cb):
    return cb[:12] + i2b((b2i(cb[12:]) + 1) & 0xFFFFFFFF, 4)


def gcm_encrypt(key, iv, pt, aad=b'', trace=False):
    h = b2i(aes_encrypt(key, bytes(16)))
    j0 = iv + b'\x00\x00\x00\x01'
    cb = j0
    ct = b''
    ks_list = []
    for i in range(0, len(pt), 16):
        cb = inc32(cb)
        ks = aes_encrypt(key, cb)
        ks_list.append((cb, ks))
        blk = pt[i:i + 16]
        ct += bytes(a ^ b for a, b in zip(blk, ks))
    s, steps = ghash(h, aad, ct, trace=True)
    ej0 = aes_encrypt(key, j0)
    tag = bytes(a ^ b for a, b in zip(s, ej0))
    if trace:
        return ct, tag, dict(H=i2b(h), J0=j0, EJ0=ej0, S=s, ks=ks_list, gh=steps)
    return ct, tag


# -------------------------------------------------------- small helpers
def binom_tail(n, p, kmin):
    return sum(comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(kmin, n + 1))


def hx(b):
    return b.hex()


# -------------------------------------------------------------- self-test
def selftest():
    k = bytes.fromhex('000102030405060708090a0b0c0d0e0f')
    p = bytes.fromhex('00112233445566778899aabbccddeeff')
    assert hx(aes_encrypt(k, p)) == '69c4e0d86a7b0430d8cdb78070b4c55a'
    assert SBOX[0x53] == 0xED and SBOX[0x00] == 0x63
    assert gmul(0x57, 0x83) == 0xC1 and gmul(0x57, 0x13) == 0xFE
    assert mix_column([0xdb, 0x13, 0x53, 0x45]) == [0x8e, 0x4d, 0xa1, 0xbc]
    z = bytes(16)
    _, t = gcm_encrypt(z, bytes(12), b'')
    assert hx(t) == '58e2fccefa7e3061367f1d57a4e7455a'
    c, t = gcm_encrypt(z, bytes(12), bytes(16))
    assert hx(c) == '0388dace60b6a392f328c2b971b2fe78'
    assert hx(t) == 'ab6e47d42cec13bdf53a67b21257bddf'
    k3 = bytes.fromhex('feffe9928665731c6d6a8f9467308308')
    iv3 = bytes.fromhex('cafebabefacedbaddecaf888')
    p3 = bytes.fromhex('d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72'
                       '1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255')
    c3, t3 = gcm_encrypt(k3, iv3, p3)
    assert hx(c3) == ('42831ec2217774244b7221b784d0d49ce3aa212f2c02a4e035c17e2329aca12e'
                      '21d514b25466931c7d8f6a5aac84aa051ba30b396a0aac973d58e091473f5985')
    assert hx(t3) == '4d5c2af327cd64a62cf35abd2ba6fab4'
    a4 = bytes.fromhex('feedfacedeadbeeffeedfacedeadbeefabaddad2')
    c4, t4 = gcm_encrypt(k3, iv3, p3[:60], a4)
    assert hx(c4) == hx(c3)[:120]
    assert hx(t4) == '5bc94fbc3221a5db94fae95ae7121a47'
    return True


if __name__ == '__main__':
    print('self-test passed' if selftest() else 'FAIL')
