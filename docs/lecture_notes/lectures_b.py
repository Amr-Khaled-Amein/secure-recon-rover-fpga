"""Lectures 6-10: finite fields, AES, modes, GHASH, GCM."""
from html_kit import *
from crypto_calc import *
from lectures_a import lec

KEY = bytes.fromhex('000102030405060708090a0b0c0d0e0f')
PT = bytes.fromhex('00112233445566778899aabbccddeeff')


def clmul(a, b):
    r = 0
    i = 0
    while b >> i:
        if (b >> i) & 1:
            r ^= a << i
        i += 1
    return r


def poly_str(v):
    terms = []
    for i in range(v.bit_length() - 1, -1, -1):
        if (v >> i) & 1:
            terms.append('1' if i == 0 else ('x' if i == 1 else f'x<sup>{i}</sup>'))
    return ' + '.join(terms) if terms else '0'


# =====================================================================
def l6():
    a, b = 0x57, 0x83
    prod = clmul(a, b)
    # reduction trace
    red_rows = []
    v = prod
    red_rows.append(['product', f'<code>{bits(v, 14)}</code>', poly_str(v)])
    while v.bit_length() > 8:
        sh = v.bit_length() - 9
        m = AES_POLY << sh
        red_rows.append([f'⊕ m(x)·x<sup>{sh}</sup>', f'<code>{bits(m, 14)}</code>', ''])
        v ^= m
        red_rows.append(['=', f'<code>{bits(v, 14)}</code>', poly_str(v)])
    powers, steps, r13 = gmul_trace(0x57, 0x13)
    xt_rows = [[f'{{57}}·{{{1 << i:02x}}}', f'<code>{bits(powers[i])}</code>', f'{{{powers[i]:02x}}}',
                ('bit 7 was 1 → shift, then ⊕ 1b' if i > 0 and powers[i - 1] & 0x80 else ('shift left' if i > 0 else 'start'))]
               for i in range(8)]
    # matrix of multiplication by 02
    M = [[(xtime(1 << j) >> i) & 1 for j in range(7, -1, -1)] for i in range(7, -1, -1)]
    vin = [(0x57 >> i) & 1 for i in range(7, -1, -1)]
    vout = [(0xAE >> i) & 1 for i in range(7, -1, -1)]
    body = f"""
<p>AES and GCM do arithmetic on bytes and on 128-bit blocks. Ordinary integer arithmetic doesn't work for this:
200 + 100 overflows a byte, and there is no integer you can multiply 3 by to get 1. Cryptographers use a
<b>finite field</b> instead: a set with a finite number of elements where you can add, subtract, multiply and divide
(except by zero), and the results always stay inside the set. This lecture builds the field with 256 elements, GF(2<sup>8</sup>),
used inside AES. Lecture 9 does the same with 2<sup>128</sup> elements for GCM.</p>

<h2>6.1 Warm-up: clock arithmetic</h2>
<p>On a 7-hour clock, 5 + 4 = 9 → 2 (mod 7), and 3 × 5 = 15 → 1 (mod 7). So in "mod 7" arithmetic, 5 is the
inverse of 3 — division works! This is the field GF(7). It works because 7 is <b>prime</b>: with mod 8, 2 × anything is even,
so 2 has no inverse. We want exactly 256 elements (one per byte value), but 256 is not prime. The trick is to use
<b>polynomials</b> instead of numbers.</p>

<h2>6.2 Bytes as polynomials</h2>
<p>Read the 8 bits of a byte as the coefficients of a polynomial in x, bit 7 being the coefficient of x<sup>7</sup>:</p>
<p class="formula">{{57}} = 0101 0111 = x<sup>6</sup> + x<sup>4</sup> + x<sup>2</sup> + x + 1 &nbsp;&nbsp;&nbsp;
{{83}} = 1000 0011 = x<sup>7</sup> + x + 1</p>
<p>The coefficients live in GF(2) = {{0, 1}} with 1 + 1 = 0. So x is just a placeholder; we never evaluate it.</p>

<h2>6.3 Addition = XOR</h2>
<p>Adding polynomials adds matching coefficients, and with 1 + 1 = 0 that is exactly XOR:</p>
<p class="formula">{{57}} + {{83}} = (x<sup>6</sup>+x<sup>4</sup>+x<sup>2</sup>+x+1) + (x<sup>7</sup>+x+1) = x<sup>7</sup>+x<sup>6</sup>+x<sup>4</sup>+x<sup>2</sup> = {{{0x57 ^ 0x83:02x}}}
&nbsp; ( = 0x57 ⊕ 0x83 )</p>
<p>Subtraction is the same as addition (−1 = +1 here), and every element is its own negative: a ⊕ a = 0.</p>

<h2>6.4 Multiplication modulo m(x)</h2>
<p>Multiply the polynomials normally (with XOR for adding terms), then take the remainder after dividing by the fixed
<b>irreducible</b> polynomial of AES:</p>
<p class="formula">m(x) = x<sup>8</sup> + x<sup>4</sup> + x<sup>3</sup> + x + 1 &nbsp;=&nbsp; 1 0001 1011 = 0x11B</p>
<p>"Irreducible" means it can't be factored — the polynomial equivalent of a prime. That is what guarantees every
non-zero element has an inverse. Worked example, {{57}} · {{83}} (from FIPS-197 §4.2):</p>
<p class="formula">(x<sup>6</sup>+x<sup>4</sup>+x<sup>2</sup>+x+1)(x<sup>7</sup>+x+1) = {poly_str(prod)}</p>
<p>Now reduce: repeatedly XOR a shifted copy of m(x) to cancel the highest term until the degree is below 8
(this is long division, with XOR instead of subtraction):</p>
{table(['step', 'bits', 'polynomial'], red_rows, 'mono')}
<p class="formula">{{57}} · {{83}} = x<sup>7</sup> + x<sup>6</sup> + 1 = <b>{{{gmul(a, b):02x}}}</b></p>

<h2>6.5 The fast way: xtime</h2>
<p>Multiplying by {{02}} (= x) shifts every coefficient up one place. If bit 7 was set, the result has an x<sup>8</sup> term,
and since x<sup>8</sup> = x<sup>4</sup>+x<sup>3</sup>+x+1 (mod m), we replace it by XORing <b>0x1B</b>. This operation is called
<b>xtime</b>:</p>
{pre('xtime(a) = (a << 1) XOR (0x1B if bit 7 of a was 1, else 0x00)     -- 8 bits kept')}
<p>Any product can be built from xtime and XOR (just like long multiplication). {{57}} · {{13}}:</p>
{table(['product', 'bits', 'hex', 'how'], xt_rows, 'mono')}
<p class="formula">{{13}} = {{01}} ⊕ {{02}} ⊕ {{10}} &nbsp;⇒&nbsp; {{57}}·{{13}} = {{57}} ⊕ {{ae}} ⊕ {{07}} = <b>{{{r13:02x}}}</b></p>
{code('In <code>aes128_core.v</code>, xtime is one line: <code>xtime = {a[6:0], 1\'b0} ^ (a[7] ? 8\'h1b : 8\'h00);</code>. '
      'In hardware a shift is just wiring (no gates at all), and the conditional XOR is 3 XOR gates. That is why AES is cheap in hardware.')}

<h2>6.6 Multiplication by a constant is a matrix</h2>
<p>Because (a ⊕ b)·c = a·c ⊕ b·c, multiplying by a fixed constant is a <b>linear</b> operation on the 8 bits, so it can be written
as an 8×8 matrix over GF(2) (entries 0/1, "add" = XOR). Here is the matrix of "multiply by {{02}}" applied to {{57}}
(bits listed from bit 7 at the top to bit 0 at the bottom). Column j of the matrix is xtime of the byte with only bit j set:</p>
{eq(mat(M, str, label='×{02}'), '·', col(vin, str, label='{57}'), '=', col(vout, str, label='{ae}'))}
<p>Each output bit is the XOR of the input bits where that row has a 1. For example, row 4 (output bit 3) has 1s in the columns
of input bits 7 and 2 — that is the "⊕ 1B" feedback. This matrix view matters twice later: AES's S-box ends with a
matrix like this (Lecture 7), and GHASH multiplies by a secret constant H — a 128×128 matrix (Lecture 9).</p>

<h2>6.7 Inverses</h2>
<p>Every non-zero byte has exactly one inverse. Example: {{53}}<sup>−1</sup> = {{{ginv(0x53):02x}}}, because
{{53}} · {{ca}} = {{{gmul(0x53, 0xca):02x}}}. The inverse is the heart of the AES S-box. The map a → a<sup>−1</sup> is highly
<b>non-linear</b> (it can't be written as a matrix), and non-linearity is what stops attackers from solving AES as a big
system of linear equations.</p>

{key('GF(2<sup>8</sup>): bytes are polynomials. Add = XOR. Multiply = polynomial product reduced mod 0x11B, done in '
     'hardware with shifts and XORs. Multiplying by a constant is linear (a 0/1 matrix); inversion is not. AES needs both.')}
"""
    return lec(6, 'Finite-field arithmetic: GF(2<sup>8</sup>)',
               'The number system AES works in, with worked multiplications and matrices.', body)


# =====================================================================
def l7():
    ct, tr = aes_encrypt(KEY, PT, trace=True)
    rks, ks = key_expansion(KEY, trace=True)
    r1 = tr[1]
    s0 = tr[0]
    # S-box table
    sb_rows = ''.join('<tr><th>' + f'{r:x}' + '</th>' + ''.join(
        f'<td{" class=hl" if (r * 16 + c) == 0x53 else ""}>{SBOX[r * 16 + c]:02x}</td>' for c in range(16)) + '</tr>'
        for r in range(16))
    sbox_html = ('<table class="sbox"><tr><th></th>' + ''.join(f'<th>{c:x}</th>' for c in range(16)) + '</tr>'
                 + sb_rows + '</table>')
    # affine example
    inv = ginv(0x53)
    A = [[1 if (j - i) % 8 in (0, 4, 5, 6, 7) else 0 for j in range(8)] for i in range(8)]  # row i = output bit i, col j = input bit j
    # present with bit 0 on top (FIPS presentation)
    vb = [(inv >> i) & 1 for i in range(8)]
    prodv = [sum(A[i][j] & vb[j] for j in range(8)) & 1 for i in range(8)]
    cvec = [(0x63 >> i) & 1 for i in range(8)]
    outv = [prodv[i] ^ cvec[i] for i in range(8)]
    # mixcolumns example column 0 of round 1
    sr = r1['sr']
    c0 = [sr[r][0] for r in range(4)]
    mc0 = mix_column(c0)
    MC = [[2, 3, 1, 1], [1, 2, 3, 1], [1, 1, 2, 3], [3, 1, 1, 2]]
    t0 = [gmul(c0[0], 2), gmul(c0[1], 3), c0[2], c0[3]]
    # avalanche
    pt2 = PT[:-1] + bytes([PT[-1] ^ 1])
    ct2 = aes_encrypt(KEY, pt2)
    hd = bin(b2i(ct) ^ b2i(ct2)).count('1')
    round_rows = [[str(d['round']), f'<code>{state_str(d["start"])}</code>' if d['round'] else f'<code>{PT.hex()}</code>',
                   f'<code>{rks[d["round"]].hex()}</code>', f'<code>{state_str(d["out"])}</code>'] for d in tr]
    k0 = ks[0]
    aesround = svg(
        360, 300,
        rect(90, 5, 180, 30, 'state (16 bytes)', 'w'),
        rect(90, 55, 180, 32, 'SubBytes', 'r', bold=True, sub='non-linear, byte by byte'),
        rect(90, 105, 180, 32, 'ShiftRows', 'y', bold=True, sub='rotate rows'),
        rect(90, 155, 180, 32, 'MixColumns', 'b', bold=True, sub='matrix per column'),
        rect(90, 205, 180, 32, 'AddRoundKey', 'g', bold=True, sub='XOR round key'),
        rect(90, 260, 180, 30, 'new state', 'w'),
        arrow(180, 35, 180, 55), arrow(180, 87, 180, 105), arrow(180, 137, 180, 155),
        arrow(180, 187, 180, 205), arrow(180, 237, 180, 260),
        arrow(330, 221, 270, 221, 'K_r', ly=214),
        text(320, 170, '(skipped in', 10, color='#555'), text(320, 182, 'round 10)', 10, color='#555'),
    )
    hw = svg(
        720, 230,
        rect(20, 20, 120, 40, 'block_in ⊕ key', 'w', 11),
        rect(20, 90, 120, 50, '128-bit\nstate register', 'g', 11, bold=True),
        rect(200, 70, 120, 90, '16 S-boxes\nShiftRows (wires)\nMixColumns\n⊕ round key', 'r', 11),
        rect(380, 90, 120, 50, '128-bit\nround-key register', 'g', 11, bold=True),
        rect(560, 70, 140, 90, 'key schedule step\n4 S-boxes\nRotWord, ⊕ rcon', 'p', 11),
        arrow(80, 60, 80, 90, 'start', lx=110),
        arrow(140, 115, 200, 115), poly([(320, 115), (350, 115), (350, 185), (80, 185), (80, 140)]),
        line(80, 185, 80, 140), arrow(80, 186, 80, 141),
        arrow(500, 115, 560, 115), poly([(700, 115), (710, 115), (710, 205), (440, 205), (440, 140)]),
        arrow(440, 206, 440, 141),
        arrow(380, 100, 320, 100, 'K_r', ly=93),
        text(215, 222, 'one full round per clock edge → 10 rounds + 1 start cycle = 11 cycles per block', 11, italic=True),
    )
    body = f"""
<p>The <b>Advanced Encryption Standard</b> (FIPS-197, 2001) is the block cipher protecting most of the world's data:
HTTPS, Wi-Fi WPA2/3, disk encryption. It was designed by Joan Daemen and Vincent Rijmen ("Rijndael") and chosen by
NIST after an open competition. A <b>block cipher</b> is a keyed permutation: with key K, it maps every possible 16-byte
input block to a unique 16-byte output block, and without K the output looks completely random.</p>
{table(['Variant', 'Key', 'Block', 'Rounds'], [['AES-128 (ours)', '128 bits', '128 bits', '10'], ['AES-192', '192 bits', '128 bits', '12'], ['AES-256', '256 bits', '128 bits', '14']], 'narrow')}

<h2>7.1 The state: a 4×4 matrix of bytes</h2>
<p>AES arranges the 16 bytes of a block into a 4×4 matrix, filling it <b>column by column</b>. Our worked example
throughout is the official FIPS-197 Appendix C.1 vector:</p>
<p class="formula">key = 000102030405060708090a0b0c0d0e0f &nbsp;&nbsp; plaintext = 00112233445566778899aabbccddeeff</p>
{eq(mat(s0['start'], label='plaintext state'), '&nbsp;&nbsp;&nbsp;', mat(s0['key'], label='key (round key 0)'))}

<h2>7.2 The round</h2>
<div class="twocol"><div>{fig(aesround, 'Figure 7.1 – One AES round.')}</div>
<div><p>AES-128 first XORs the key into the state (round 0), then applies <b>10 rounds</b>. Each round has four steps.
Each step has a job:</p>
<ul><li><b>SubBytes</b> — <i>confusion</i>: a non-linear substitution so the output can't be expressed as simple equations of the key.</li>
<li><b>ShiftRows</b> and <b>MixColumns</b> — <i>diffusion</i>: spread every byte's influence over the whole block. After 2 rounds, every output byte depends on every input byte.</li>
<li><b>AddRoundKey</b> — mixes in secret key material. Without it, everything else is public and reversible.</li></ul>
<p>The last round skips MixColumns (it would add nothing to security and the design is more symmetric for decryption without it).</p></div></div>

<h2>7.3 Round 0: AddRoundKey</h2>
<p>Bitwise XOR of the state with the round key, byte by byte:</p>
{eq(mat(s0['start']), '⊕', mat(s0['key']), '=', mat(s0['out']))}
<p>For example, top-right byte: {{cc}} ⊕ {{0c}} = {{c0}}.</p>

<h2>7.4 Round 1, step 1: SubBytes</h2>
<p>Every byte is replaced using the <b>S-box</b>, a fixed 256-entry table. Look up row = first hex digit, column = second.</p>
{eq(mat(r1['start'], label='start of round 1'), '→ S-box →', mat(r1['sb'], label='after SubBytes'))}
<p>E.g. {{00}} → {{63}}, {{50}} → {{53}}, {{a0}} → {{e0}}. The full table:</p>
{sbox_html}
<p><b>Where does the table come from?</b> It is not random; it is built from GF(2<sup>8</sup>) maths in two steps:</p>
<ol><li><b>Invert</b> the byte in GF(2<sup>8</sup>) (with {{00}} mapped to {{00}}). This gives the non-linearity.</li>
<li>Apply an <b>affine transform</b>: multiply the bits by a fixed 8×8 0/1 matrix and XOR the constant {{63}}. This removes the
algebraic simplicity of pure inversion (and makes sure no byte maps to itself).</li></ol>
<p>Worked example for the highlighted entry {{53}}: the inverse is {{{inv:02x}}} = {bits(inv)}. Writing the bits with bit 0 at the top:</p>
{eq(mat(A, str, label='affine matrix'), '·', col(vb, str, label=f'{{{inv:02x}}}'), '⊕', col(cvec, str, label='{63}'), '=',
    col(outv, str, label=f'{{{SBOX[0x53]:02x}}}'))}
<p>Reading the result from bit 7 (bottom) to bit 0 (top) gives {bits(SBOX[0x53])} = {{{SBOX[0x53]:02x}}}, matching row 5, column 3 of the table.
Each row of the matrix is the previous one rotated: output bit i = b<sub>i</sub> ⊕ b<sub>i+4</sub> ⊕ b<sub>i+5</sub> ⊕ b<sub>i+6</sub> ⊕ b<sub>i+7</sub> ⊕ c<sub>i</sub> (indices mod 8).</p>
{code('<code>aes_sbox.v</code> stores the finished table as a 256-line <code>case</code> statement, built in LUTs '
      '(about 32 LUTs per S-box). The testbench <code>tb_aes_sbox</code> recomputes all 256 entries from the inverse + affine definition above and compares.')}

<h2>7.5 Round 1, step 2: ShiftRows</h2>
<p>Row r is rotated left by r positions. Row 0 stays, row 1 moves 1, row 2 moves 2, row 3 moves 3:</p>
{eq(mat(r1['sb']), '→', mat(r1['sr']))}
<p>This moves bytes between columns, so the next step (which works on columns) mixes bytes that came from different columns.
In hardware ShiftRows costs <b>nothing</b>: it is just how the wires are connected.</p>

<h2>7.6 Round 1, step 3: MixColumns</h2>
<p>Each column is multiplied by a fixed matrix in GF(2<sup>8</sup>) (multiplications use xtime; additions are XOR):</p>
{eq(mat(MC, lambda v: f'{v:02x}', label='MixColumns matrix'), '·', col(c0, label='column 0'), '=', col(mc0, label='result'))}
<p>The first output byte, step by step:</p>
<p class="formula">{{02}}·{{{c0[0]:02x}}} ⊕ {{03}}·{{{c0[1]:02x}}} ⊕ {{01}}·{{{c0[2]:02x}}} ⊕ {{01}}·{{{c0[3]:02x}}}
= {{{t0[0]:02x}}} ⊕ {{{t0[1]:02x}}} ⊕ {{{t0[2]:02x}}} ⊕ {{{t0[3]:02x}}} = <b>{{{mc0[0]:02x}}}</b></p>
<p>where {{03}}·a = xtime(a) ⊕ a. FIPS-197 gives another classic check: column (db, 13, 53, 45) → (8e, 4d, a1, bc).
All four columns of round 1:</p>
{eq(mat(r1['sr']), '→ MixColumns →', mat(r1['mc']))}
<p>The matrix is chosen so that changing 1 input byte changes all 4 output bytes (it is an "MDS" matrix: the minimum number of
active input+output bytes is 5). That is the diffusion that makes AES strong.</p>

<h2>7.7 Round 1, step 4: AddRoundKey</h2>
{eq(mat(r1['mc']), '⊕', mat(r1['key'], label='round key 1'), '=', mat(r1['out'], label='end of round 1'))}

<h2>7.8 The key schedule: where round keys come from</h2>
<p>The 16-byte key is split into 4 words of 4 bytes: w<sub>0</sub>…w<sub>3</sub>. Each new word is</p>
<p class="formula">w<sub>i</sub> = w<sub>i−4</sub> ⊕ w<sub>i−1</sub> &nbsp;&nbsp; (and when i is a multiple of 4:
w<sub>i</sub> = w<sub>i−4</sub> ⊕ SubWord(RotWord(w<sub>i−1</sub>)) ⊕ Rcon<sub>i/4</sub>)</p>
<p>Worked for w<sub>4</sub>, the first word of round key 1:</p>
{table(['step', 'value'],
       [['w<sub>3</sub>', ' '.join(f'{x:02x}' for x in k0['prev'])],
        ['RotWord (rotate bytes left)', ' '.join(f'{x:02x}' for x in k0['rot'])],
        ['SubWord (S-box each byte)', ' '.join(f'{x:02x}' for x in k0['sub'])],
        ['⊕ Rcon<sub>1</sub> = 01 00 00 00', ' '.join(f'{x:02x}' for x in k0['after_rcon'])],
        ['⊕ w<sub>0</sub> = ' + ' '.join(f'{x:02x}' for x in k0['w_im4']),
         '<b>' + ' '.join(f'{x:02x}' for x in rks[1][:4]) + '</b>']], 'mono narrow')}
<p>Rcon (01, 02, 04, 08, 10, 20, 40, 80, 1b, 36) are the powers of x in GF(2<sup>8</sup>); they make every round different, so
the rounds can't be "slid" against each other.</p>

<h2>7.9 All ten rounds</h2>
{table(['round', 'state at start', 'round key', 'state at end'], round_rows, 'mono small')}
<p>The final state <code>{ct.hex()}</code> is the official FIPS-197 ciphertext. Our hardware testbench checks exactly this.</p>

<h2>7.10 The avalanche effect</h2>
<p>Flip only the last bit of the plaintext (…ee<b>ff</b> → …ee<b>fe</b>) and encrypt again:</p>
<p class="formula">{ct.hex()}<br>{ct2.hex()}</p>
<p><b>{hd} of 128</b> ciphertext bits changed — about half, exactly what a random permutation would do. Without the key,
nothing about the input can be read from the output.</p>

<h2>7.11 Our hardware: <code>aes128_core</code></h2>
{fig(hw, 'Figure 7.2 – Iterative AES-128: one round of logic, reused 10 times.')}
<ul>
<li><b>Iterative:</b> only one round of logic exists. The state register feeds it, and its output goes back into the register at each clock edge.
An "unrolled" design with 10 copies would be ~10× larger and much faster than we need.</li>
<li><b>On-the-fly key expansion:</b> the round keys are not stored. A second register holds the current round key, and 4 extra S-boxes compute the next
one in the same clock cycle. Total: <b>20 S-boxes</b>.</li>
<li><b>Encrypt only:</b> GCM never needs AES decryption (Lecture 8), nor does the key derivation or the PUF hash. That saves the inverse S-boxes and InvMixColumns.</li>
<li><b>Numbers:</b> 11 cycles per block → 128 bits × 100 MHz / 11 ≈ <b>1.16 Gbit/s</b>. Video needs ~5 Mbit/s. Area: 1,284 LUTs, 286 FFs, WNS +3.4 ns.</li>
<li><b>Interface:</b> <code>start</code> / <code>ready</code> / <code>done</code>. Pulse <code>start</code> with key and block; 10 cycles later <code>done</code> pulses and <code>block_out</code> holds the ciphertext.</li>
</ul>

<h2>7.12 How AES is attacked</h2>
{vuln('''<ul>
<li><b>Brute force:</b> try all 2<sup>128</sup> ≈ 3.4×10<sup>38</sup> keys. At 10<sup>18</sup> keys per second (far beyond any computer) that takes ≈ 10<sup>13</sup> years, 800 times the age of the universe.</li>
<li><b>Cryptanalysis:</b> the best known attack on full AES-128 (biclique, 2011) needs about 2<sup>126.1</sup> operations — a factor 4 better than brute force, still impossible. No practical attack on full AES is known after 25 years of study.</li>
<li><b>Quantum computers:</b> Grover's algorithm would reduce the search to ~2<sup>64</sup> quantum steps, each extremely expensive. AES-128 is still in NIST's lowest post-quantum security category; AES-256 would be the conservative upgrade.</li>
<li><b>Timing side channel:</b> software AES that uses lookup tables leaks key bits through cache timing (Bernstein, 2005). Our core always takes exactly 11 cycles and uses no memory lookups that depend on caches: <b>not vulnerable</b>.</li>
<li><b>Power / EM side channel (DPA, CPA):</b> the main real threat to hardware AES. The power drawn when the state register flips depends on how many bits change. An attacker records many power traces and, for each guess g of one key byte, predicts h = HammingWeight(S(p ⊕ g)) for every trace; the correct g is the one whose predictions <i>correlate</i> with the measured power. 16 bytes × 256 guesses = 4,096 guesses instead of 2<sup>128</sup>. Unprotected FPGA AES typically falls to thousands to tens of thousands of traces. Our core has no masking: <b>vulnerable</b>, but this needs physical access and lab equipment, and is out of scope (§2).</li>
<li><b>Fault attacks (DFA):</b> glitching the clock or voltage during the last rounds produces faulty ciphertexts; comparing a few faulty and correct outputs reveals the last round key. <b>Out of scope</b>, needs physical access.</li>
<li><b>Misuse:</b> AES alone encrypts one block. Using it naively on many blocks (ECB) leaks patterns — the next lecture.</li></ul>''')}
"""
    return lec(7, 'AES-128, step by step',
               'The block cipher at the centre of the project, worked through the official test vector.', body)


# =====================================================================
def ecb_ctr_picture():
    shape = ['................',
             '......####......',
             '....########....',
             '...##########...',
             '..####....####..',
             '..###......###..',
             '..####....####..',
             '...##########...',
             '....########....',
             '......####......',
             '................']

    def color_of(b):
        return f'#{b[0]:02x}{b[1]:02x}{b[2]:02x}'
    cells_p, cells_e, cells_c = [], [], []
    sz = 12
    for r, row in enumerate(shape):
        for c, ch in enumerate(row):
            blk = (b'\xff' if ch == '#' else b'\x10') * 16
            ecb = aes_encrypt(KEY, blk)
            ctrb = aes_encrypt(KEY, bytes(12) + (r * 16 + c).to_bytes(4, 'big'))
            ctr = bytes(x ^ y for x, y in zip(blk, ctrb))
            for cells, col_ in ((cells_p, '#222' if ch == '#' else '#eee'), (cells_e, color_of(ecb)), (cells_c, color_of(ctr))):
                cells.append((c, r, col_))

    def draw(x0, cells, title):
        out = text(x0 + 96, 14, title, 12, bold=True)
        for c, r, cl in cells:
            out += f'<rect x="{x0 + c * sz}" y="{22 + r * sz}" width="{sz}" height="{sz}" fill="{cl}"/>'
        return out
    return svg(640, 160, draw(10, cells_p, 'plaintext blocks'), draw(225, cells_e, 'ECB: same block → same colour'),
               draw(440, cells_c, 'CTR: every block different'))


def l8():
    msg1 = b'ATTACK AT DAWN!!'
    msg2 = b'RETREAT AT DUSK!'
    iv = bytes.fromhex('cafebabefacedbaddecaf888')
    cb = iv + b'\x00\x00\x00\x02'
    ksb = aes_encrypt(KEY, cb)
    c1 = bytes(a ^ b for a, b in zip(msg1, ksb))
    c2 = bytes(a ^ b for a, b in zip(msg2, ksb))
    x12 = bytes(a ^ b for a, b in zip(c1, c2))
    cmd = b'MOTOR FWD 050%  '
    evil = b'MOTOR REV 100%  '
    cc = bytes(a ^ b for a, b in zip(cmd, ksb))
    delta = bytes(a ^ b for a, b in zip(cmd, evil))
    cc2 = bytes(a ^ b for a, b in zip(cc, delta))
    dec = bytes(a ^ b for a, b in zip(cc2, ksb))
    ctr = svg(
        720, 170,
        *[rect(20 + 175 * i, 10, 150, 30, f'IV ‖ counter {i + 2}', 'w', 11) for i in range(4)],
        *[rect(45 + 175 * i, 60, 100, 32, 'AES_K', 'r', 12, bold=True) for i in range(4)],
        *[arrow(95 + 175 * i, 40, 95 + 175 * i, 60) for i in range(4)],
        *[circle(95 + 175 * i, 120, 11, '⊕', 'w', 14) for i in range(4)],
        *[arrow(95 + 175 * i, 92, 95 + 175 * i, 109) for i in range(4)],
        *[arrow(30 + 175 * i, 120, 84 + 175 * i, 120, f'P{i + 1}', lx=40 + 175 * i, ly=113) for i in range(4)],
        *[arrow(95 + 175 * i, 131, 95 + 175 * i, 160) for i in range(4)],
        *[text(115 + 175 * i, 158, f'C{i + 1}', 12, bold=True) for i in range(4)],
    )

    def hexs(b):
        return ' '.join(f'{x:02x}' for x in b)
    body = f"""
<p>AES encrypts exactly one 16-byte block. A video frame is 76,800 bytes. A <b>mode of operation</b> says how to use
the block cipher on long messages. Choosing the wrong mode, or using the right one wrongly, destroys security
even though AES itself is perfect.</p>

<h2>8.1 ECB: the obvious way, and why it fails</h2>
<p><b>Electronic Code Book</b> encrypts each block independently: C<sub>i</sub> = AES<sub>K</sub>(P<sub>i</sub>). Identical plaintext
blocks give identical ciphertext blocks. For video this is fatal: large uniform areas (a wall, the sky) produce repeating
ciphertext, and the outline of the image survives encryption. The picture below was produced by real AES with our example key:</p>
{fig(ecb_ctr_picture(), 'Figure 8.1 – Each square is one 16-byte block, coloured by the first 3 bytes of its ciphertext. ECB keeps the shape; CTR does not.')}

<h2>8.2 CTR: counter mode</h2>
{fig(ctr, 'Figure 8.2 – Counter mode: AES encrypts a counter to make a keystream, which is XORed with the data.')}
<p>Instead of encrypting the data, encrypt a <b>counter</b> and XOR the result (the <b>keystream</b>) with the data:</p>
<p class="formula">C<sub>i</sub> = P<sub>i</sub> ⊕ AES<sub>K</sub>(IV ‖ counter<sub>i</sub>) &nbsp;&nbsp;&nbsp;&nbsp; P<sub>i</sub> = C<sub>i</sub> ⊕ AES<sub>K</sub>(IV ‖ counter<sub>i</sub>)</p>
<p>Properties:</p>
<ul>
<li>Every block gets a different keystream, so patterns vanish (Figure 8.1, right).</li>
<li><b>Decryption is the same operation</b> (XOR is self-inverse, Lecture 2). Only the AES <i>forward</i> direction is ever used — that is why our core is encrypt-only.</li>
<li>No padding: the last partial block just uses part of the keystream.</li>
<li>Keystream blocks are independent, so they could be computed in parallel or in advance.</li>
</ul>
<p>Example with our AES key, IV = <code>cafebabefacedbaddecaf888</code>, counter = 2:</p>
{table(['', 'bytes'], [['keystream AES<sub>K</sub>(IV‖00000002)', hexs(ksb)],
                       ['P<sub>1</sub> = "ATTACK AT DAWN!!"', hexs(msg1)],
                       ['C<sub>1</sub> = P<sub>1</sub> ⊕ keystream', hexs(c1)]], 'mono')}

<h2>8.3 Danger 1: reusing a nonce</h2>
<p>The IV ‖ counter value must <b>never repeat under the same key</b>. Suppose the sender reuses the same IV and counter for a second message
P<sub>2</sub> = "RETREAT AT DUSK!". The keystream cancels out:</p>
<p class="formula">C<sub>1</sub> ⊕ C<sub>2</sub> = (P<sub>1</sub> ⊕ KS) ⊕ (P<sub>2</sub> ⊕ KS) = P<sub>1</sub> ⊕ P<sub>2</sub></p>
{table(['', 'bytes'], [['C<sub>2</sub>', hexs(c2)], ['C<sub>1</sub> ⊕ C<sub>2</sub>', hexs(x12)],
                       ['P<sub>1</sub> ⊕ P<sub>2</sub>', hexs(bytes(a ^ b for a, b in zip(msg1, msg2)))]], 'mono')}
<p>The eavesdropper never touched the key, yet now holds P<sub>1</sub> ⊕ P<sub>2</sub>. If they know or guess one message (a video frame
of a white wall, a "no button pressed" command), they get the other one for free: P<sub>2</sub> = (C<sub>1</sub> ⊕ C<sub>2</sub>) ⊕ P<sub>1</sub>.</p>

<h2>8.4 Danger 2: malleability</h2>
<p>CTR mode hides data but does not protect it. Flipping a ciphertext bit flips the same plaintext bit after decryption. An attacker
who guesses that a command packet says <code>"MOTOR FWD 050%  "</code> can turn it into <code>"MOTOR REV 100%  "</code> without the key:</p>
{table(['', 'bytes'],
       [['intercepted C', hexs(cc)],
        ['Δ = "MOTOR FWD 050%  " ⊕ "MOTOR REV 100%  "', hexs(delta)],
        ['forged C\' = C ⊕ Δ', hexs(cc2)],
        ['receiver decrypts C\'', f'"{dec.decode()}"']], 'mono')}
{key('Encryption gives <b>confidentiality</b>, not <b>integrity</b>. We also need a way to detect any change to the ciphertext: '
     'a <b>message authentication code (MAC)</b>. GCM = CTR mode + a MAC called GHASH, designed together (Lectures 9–10).')}

<h2>8.5 Other modes, briefly</h2>
{table(['Mode', 'Idea', 'Why not for us'],
       [['CBC', 'C<sub>i</sub> = AES(P<sub>i</sub> ⊕ C<sub>i−1</sub>)', 'Needs AES decryption, padding, sequential; padding-oracle attacks; no integrity'],
        ['CTR + HMAC / CMAC', 'Encrypt, then MAC separately', 'Works (it is our fallback in the brief §9), but two passes and more logic'],
        ['CCM', 'CTR + CBC-MAC', 'Two AES passes per block'],
        ['<b>GCM</b>', 'CTR + GHASH polynomial MAC', '<b>Chosen:</b> one AES pass, cheap hardware MAC, standard (TLS, IPsec, WPA3)']])}
"""
    return lec(8, 'Modes of operation: from one block to a video stream',
               'ECB, counter mode, and two ways to break encryption without touching AES.', body)


# =====================================================================
def l9():
    z = bytes(16)
    ct, tag, t = gcm_encrypt(z, bytes(12), z, trace=True)
    H = t['H']
    gh = t['gh']
    # forgery bound
    gh_rows = [['H = AES<sub>K</sub>(0<sup>128</sup>)', '', f'<code>{H.hex()}</code>'],
               ['X<sub>1</sub> = C<sub>1</sub>', '(ciphertext block)', f'<code>{gh[0][0].hex()}</code>'],
               ['Y<sub>1</sub> = (0 ⊕ X<sub>1</sub>) · H', '', f'<code>{i2b(gh[0][1]).hex()}</code>'],
               ['X<sub>2</sub> = len(A) ‖ len(C)', '0 bits ‖ 128 bits', f'<code>{gh[1][0].hex()}</code>'],
               ['Y<sub>2</sub> = (Y<sub>1</sub> ⊕ X<sub>2</sub>) · H = S', 'GHASH result', f'<code>{i2b(gh[1][1]).hex()}</code>']]
    ghfig = svg(
        720, 140,
        *[rect(20 + 170 * i, 10, 110, 28, lab, 'w', 11) for i, lab in enumerate(['X1 (AAD)', 'X2 (AAD)', 'X3 (cipher)', 'X4 (lengths)'])],
        *[circle(75 + 170 * i, 70, 11, '⊕', 'w', 14) for i in range(4)],
        *[arrow(75 + 170 * i, 38, 75 + 170 * i, 59) for i in range(4)],
        *[rect(105 + 170 * i, 55, 50, 30, '·H', 'b', 12, bold=True) for i in range(4)],
        *[arrow(86 + 170 * i, 70, 105 + 170 * i, 70) for i in range(4)],
        *[arrow(155 + 170 * i, 70, 234 + 170 * i, 70) for i in range(3)],
        arrow(665, 70, 700, 70), text(705, 74, 'S', 13, anchor='start', bold=True),
        arrow(10, 70, 64, 70, '0', lx=20, ly=63),
        text(360, 125, 'S = X1·H⁴ ⊕ X2·H³ ⊕ X3·H² ⊕ X4·H   — a polynomial in the secret H', 12, italic=True),
    )
    body = f"""
<p>GCM's authentication part, <b>GHASH</b>, is a polynomial evaluated at a secret point. It needs multiplication of
128-bit blocks, so we build a second finite field exactly like GF(2<sup>8</sup>), but with 2<sup>128</sup> elements.</p>

<h2>9.1 The field GF(2<sup>128</sup>)</h2>
<p>A 128-bit block is a polynomial of degree ≤ 127 with 0/1 coefficients. Addition is XOR of 128-bit blocks. Multiplication is
polynomial multiplication reduced modulo</p>
<p class="formula">P(x) = x<sup>128</sup> + x<sup>7</sup> + x<sup>2</sup> + x + 1</p>
<p>Exactly the same idea as AES's x<sup>8</sup> + x<sup>4</sup> + x<sup>3</sup> + x + 1, only bigger.</p>
<p><b>The bit-order trap.</b> GCM numbers the bits the "other way round": the <i>leftmost</i> bit of a block is the coefficient of
x<sup>0</sup> and the rightmost is x<sup>127</sup>. So "multiply by x" is a <b>right</b> shift, and when a bit falls off the right end
(an x<sup>128</sup> term) we XOR the reduction constant</p>
<p class="formula">R = 1110 0001 ‖ 0<sup>120</sup> = 0xE1000000…00 &nbsp;&nbsp; (the bits 1, x, x<sup>2</sup>, x<sup>7</sup> written left to right)</p>
<p>This is the single most common source of bugs in GCM implementations. Our testbench caught a planted 1-bit error in R immediately.</p>

<h2>9.2 Multiplying in hardware: one bit per clock</h2>
<p>Schoolbook multiplication Z = X · Y: walk through the 128 bits of X; for each bit that is 1, add (XOR) the current V; then multiply V by x.
This is NIST SP 800-38D Algorithm 1, and it is exactly our Verilog:</p>
{pre('''Z = 0;  V = Y
for i = 0 .. 127:                       // leftmost bit of X first
    if bit i of X == 1:  Z = Z XOR V
    if lowest bit of V == 1:  V = (V >> 1) XOR R    // V = V·x, reduced
    else:                     V =  V >> 1

// ghash.v, one iteration per clock:
wire [127:0] z_next = a[127] ? (z ^ v) : z;
wire [127:0] v_next = v[0]   ? ((v >> 1) ^ R) : (v >> 1);''')}
<p>128 cycles per block at 100 MHz = 1.28 µs per block ≈ <b>100 Mbit/s</b>, 20× more than the video needs, using only
<b>269 LUTs</b>. A fully parallel multiplier would finish in 1 cycle but needs ~16,000 XOR/AND gates.</p>
<p>Like {{02}} in Lecture 6, multiplication by a fixed H is linear: it is a 128×128 binary matrix M<sub>H</sub>. The GHASH key H fixes that matrix.</p>

<h2>9.3 GHASH</h2>
{fig(ghfig, 'Figure 9.1 – GHASH: XOR in each block, multiply by H, repeat. Shown for 2 AAD blocks, 1 ciphertext block and the length block.')}
<p>Given the <b>hash key</b> H = AES<sub>K</sub>(0<sup>128</sup>) and blocks X<sub>1</sub> … X<sub>m</sub> (the padded AAD, then the padded ciphertext,
then one block holding the two lengths in bits):</p>
<p class="formula">Y<sub>0</sub> = 0, &nbsp;&nbsp; Y<sub>i</sub> = (Y<sub>i−1</sub> ⊕ X<sub>i</sub>) · H, &nbsp;&nbsp; GHASH = Y<sub>m</sub></p>
<p>Unrolling the loop shows what it really is:</p>
<p class="formula">S = X<sub>1</sub>·H<sup>m</sup> ⊕ X<sub>2</sub>·H<sup>m−1</sup> ⊕ … ⊕ X<sub>m</sub>·H</p>
<p>The message blocks are the <b>coefficients of a polynomial</b>, and GHASH evaluates it at the secret point H.</p>

<h2>9.4 Why a polynomial makes a good MAC</h2>
<p>Suppose an attacker changes the message from X to X' (≠ X), keeping the same tag. That only works if
S(X) = S(X'), i.e. if H is a root of the difference polynomial D(h) = Σ (X<sub>i</sub> ⊕ X'<sub>i</sub>) h<sup>m−i+1</sup>.
A non-zero polynomial of degree m has <b>at most m roots</b>, and H is uniformly random among 2<sup>128</sup> values and unknown to the attacker, so</p>
<p class="formula">Pr[forgery succeeds] ≤ m / 2<sup>128</sup></p>
<p>For one of our video packets (m = 44 blocks): 44 / 2<sup>128</sup> ≈ 1.3 × 10<sup>−37</sup> per attempt. (In GCM the tag is also masked with a fresh
AES output, Lecture 10, which keeps H hidden.)</p>

<h2>9.5 Worked example (GCM test case 2)</h2>
<p>All-zero key, all-zero 96-bit IV, plaintext = 16 zero bytes, no AAD. The ciphertext is one block, so GHASH processes 2 blocks:</p>
{table(['quantity', 'meaning', 'value'], gh_rows, 'mono')}
{code('<code>ghash.v</code> holds Y, V and a bit counter; <code>aes_gcm.v</code> feeds it each AAD block, each ciphertext block (always the <i>ciphertext</i>, also when decrypting) and the length block. '
      '<code>tb_ghash</code> compares against a Python GHASH, which is itself checked against the <code>cryptography</code> library.')}
"""
    return lec(9, 'GF(2<sup>128</sup>) and GHASH',
               'The authentication half of GCM: polynomial evaluation at a secret point.', body)


# =====================================================================
def l10():
    z = bytes(16)
    ct, tag, t = gcm_encrypt(z, bytes(12), z, trace=True)
    k3 = bytes.fromhex('feffe9928665731c6d6a8f9467308308')
    iv3 = bytes.fromhex('cafebabefacedbaddecaf888')
    p3 = bytes.fromhex('d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72'
                       '1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255')[:60]
    a4 = bytes.fromhex('feedfacedeadbeeffeedfacedeadbeefabaddad2')
    c4, t4, tr4 = gcm_encrypt(k3, iv3, p3, a4, trace=True)
    # forbidden attack toy in GF(2^8)
    Hs, E, L = 0x3A, 0x9C, 0x08
    H2 = gmul(Hs, Hs)
    C1, C2, C3 = 0x41, 0x6F, 0x52
    T1 = gmul(C1, H2) ^ gmul(L, Hs) ^ E
    T2 = gmul(C2, H2) ^ gmul(L, Hs) ^ E
    H2r = gmul(T1 ^ T2, ginv(C1 ^ C2))
    sq = H2r
    for _ in range(7):
        sq = gmul(sq, sq)  # y^(2^7) = sqrt(y)
    T3 = T1 ^ gmul(C1 ^ C3, H2r)
    T3true = gmul(C3, H2) ^ gmul(L, Hs) ^ E
    assert H2r == H2 and sq == Hs and T3 == T3true
    gcmfig = svg(
        720, 270,
        rect(10, 10, 150, 30, 'J0 = IV ‖ 00000001', 'w', 11),
        rect(200, 10, 150, 30, 'J0+1', 'w', 11), rect(380, 10, 150, 30, 'J0+2  …', 'w', 11),
        rect(25, 60, 120, 30, 'AES_K', 'r', 12, True), rect(215, 60, 120, 30, 'AES_K', 'r', 12, True),
        rect(395, 60, 120, 30, 'AES_K', 'r', 12, True),
        arrow(85, 40, 85, 60), arrow(275, 40, 275, 60), arrow(455, 40, 455, 60),
        circle(275, 125, 11, '⊕', 'w', 14), circle(455, 125, 11, '⊕', 'w', 14),
        arrow(275, 90, 275, 114), arrow(455, 90, 455, 114),
        arrow(205, 125, 264, 125, 'P1', lx=215, ly=118), arrow(385, 125, 444, 125, 'P2', lx=395, ly=118),
        arrow(275, 136, 275, 175), arrow(455, 136, 455, 175),
        text(300, 160, 'C1', 12, bold=True), text(480, 160, 'C2', 12, bold=True),
        rect(560, 60, 150, 30, 'H = AES_K(0)', 'p', 11),
        rect(200, 175, 400, 34, 'GHASH_H( AAD blocks, C1, C2, …, length block )', 'b', 12, True),
        arrow(635, 90, 600, 175),
        arrow(40, 192, 200, 192, 'AAD = 18-byte header', lx=110, ly=185),
        circle(400, 240, 11, '⊕', 'w', 14), arrow(400, 209, 400, 229),
        poly([(85, 90), (85, 240), (389, 240)]), arrow(380, 240, 389, 240),
        arrow(411, 240, 520, 240, 'TAG (16 B)', lx=470, ly=233),
        text(150, 255, 'E_K(J0) masks the tag', 10, italic=True),
    )
    body = f"""
<p><b>Galois/Counter Mode</b> (NIST SP 800-38D) combines CTR encryption (Lecture 8) with GHASH (Lecture 9) into
<b>authenticated encryption with associated data (AEAD)</b>. One call gives the ciphertext and a 16-byte tag that
protects both the ciphertext and a plaintext header.</p>

<h2>10.1 The algorithm</h2>
{fig(gcmfig, 'Figure 10.1 – AES-GCM encryption.')}
<p>Inputs: key K, 96-bit IV, plaintext P, associated data A (our 18-byte packet header). Steps:</p>
<ol>
<li><b>Hash key:</b> H = AES<sub>K</sub>(0<sup>128</sup>).</li>
<li><b>Pre-counter block:</b> J<sub>0</sub> = IV ‖ 00000001 (12 + 4 bytes).</li>
<li><b>Encrypt:</b> C<sub>i</sub> = P<sub>i</sub> ⊕ AES<sub>K</sub>(J<sub>0</sub> + i), where "+ i" increments only the last 32 bits (inc32). The last block may be partial.</li>
<li><b>Hash:</b> S = GHASH<sub>H</sub>(A padded to 16 B ‖ C padded to 16 B ‖ [len(A)]<sub>64</sub> ‖ [len(C)]<sub>64</sub>).</li>
<li><b>Tag:</b> T = S ⊕ AES<sub>K</sub>(J<sub>0</sub>).</li>
</ol>
<p><b>Decryption</b> recomputes the keystream and S from the <i>received</i> ciphertext, recomputes the tag, and compares. If the tags differ
the whole packet is rejected. Step 5 matters: XORing S with a fresh, secret AES output means the tag reveals nothing about H.</p>

<h2>10.2 Worked example: test case 2 end to end</h2>
{table(['quantity', 'value'],
       [['H = AES<sub>0</sub>(0)', t['H'].hex()], ['J<sub>0</sub>', t['J0'].hex()],
        ['counter block J<sub>0</sub>+1', t['ks'][0][0].hex()], ['keystream AES<sub>0</sub>(J<sub>0</sub>+1)', t['ks'][0][1].hex()],
        ['C = 0<sup>128</sup> ⊕ keystream', ct.hex()],
        ['S = GHASH (Lecture 9.5)', t['S'].hex()], ['E<sub>K</sub>(J<sub>0</sub>)', t['EJ0'].hex()],
        ['<b>T = S ⊕ E<sub>K</sub>(J<sub>0</sub>)</b>', f'<b>{tag.hex()}</b>']], 'mono')}
<p>These match the published values (ciphertext <code>0388dace…</code>, tag <code>ab6e47d4…</code>). Notice that E<sub>K</sub>(J<sub>0</sub>) is
<code>58e2fcce…</code> — the tag of test case 1 (empty message, so S = 0 and T = E<sub>K</sub>(J<sub>0</sub>)).</p>

<h2>10.3 Partial blocks and AAD padding (test case 4)</h2>
<p>Test case 4 has a 20-byte AAD and a 60-byte plaintext: neither is a multiple of 16. The AAD becomes 2 blocks (16 + 4 bytes, padded with 12 zero bytes);
the plaintext is 3 full blocks + 12 bytes, so the last keystream block is only partly used. The length block is</p>
<p class="formula">[20·8]<sub>64</sub> ‖ [60·8]<sub>64</sub> = {tr4['gh'][-1][0].hex()}</p>
<p>and the tag is <code>{t4.hex()}</code>. This case matters because our header is 18 bytes — also not a multiple of 16.</p>

<h2>10.4 One of our video packets</h2>
{table(['item', 'bytes', 'blocks'],
       [['AAD = header', '18', '2 (16 + 2, zero-padded)'],
        ['plaintext = 6-byte inner header + 640 pixels', '646', '41 (40 full + 6 bytes)'],
        ['length block', '16', '1'],
        ['<b>GHASH blocks</b>', '', '<b>44</b>'],
        ['AES calls: H, E<sub>K</sub>(J<sub>0</sub>), 41 keystream', '', '43'],
        ['on air: 18 + 646 + 16 (tag)', '<b>680</b>', '']])}
<p>In simulation a 674-byte packet took 6,179 cycles = 61.8 µs (the GHASH, at 128 cycles per block, dominates). At 960 packets per second that keeps
the engine busy about 6% of the time.</p>

<h2>10.5 Our hardware: <code>aes_gcm</code></h2>
<p>A state machine around one <code>aes128_core</code> and one <code>ghash</code>:</p>
{table(['State', 'Work'],
       [['S_H', 'AES(0) → H'], ['S_J0', 'AES(IV‖1) → E<sub>K</sub>(J<sub>0</sub>), kept for the end'],
        ['S_AAD / S_AAD_GH', 'feed each header block to GHASH'],
        ['S_TXT_AES / S_TXT_GH / S_TXT_OUT', 'keystream block, XOR, GHASH the ciphertext, hand the block out'],
        ['S_LEN_GH', 'GHASH the length block, then tag = S ⊕ E<sub>K</sub>(J<sub>0</sub>), compare if decrypting'],
        ['S_ECB', 'extra mode: one raw AES block, reused for the session KDF, TRNG conditioning and PUF hash']])}
<p>2,363 LUTs including the AES core and GHASH; one shared engine per board saves a second AES core.</p>
{defend('<b>Never release unverified plaintext.</b> When decrypting, the output bytes appear <i>before</i> the tag has been checked '
        '(the tag needs the whole packet). The base writes them into a chunk buffer and copies them to the frame buffer only if '
        '<code>tag_match</code> = 1. The rover executes a command only after its tag passes. This defeats the malleability attack of Lecture 8.4.',
        'Rule: verify, then use')}

<h2>10.6 How GCM is attacked</h2>
<h3>(a) Nonce reuse: the "forbidden attack"</h3>
<p>If two messages are ever encrypted with the same key <i>and</i> IV, two things break:</p>
<ol><li>The keystream repeats, so C<sub>1</sub> ⊕ C<sub>2</sub> = P<sub>1</sub> ⊕ P<sub>2</sub> (Lecture 8.3).</li>
<li>Both tags use the same mask E<sub>K</sub>(J<sub>0</sub>). XORing the tags cancels the mask and leaves a polynomial equation in H.
The attacker solves for H and can then forge tags for <i>any</i> message under that IV (Joux, 2006).</li></ol>
<p><b>Toy example in GF(2<sup>8</sup>)</b> (same structure, 8-bit numbers so you can check by hand). A one-block message gives
T = C·H<sup>2</sup> ⊕ L·H ⊕ E, with secret H = {{{Hs:02x}}}, secret mask E = {{{E:02x}}}, length L = {{{L:02x}}}:</p>
{table(['', 'value'],
       [['message 1: C<sub>1</sub> = {' + f'{C1:02x}' + '} → T<sub>1</sub>', f'{{{T1:02x}}}'],
        ['message 2 (same IV!): C<sub>2</sub> = {' + f'{C2:02x}' + '} → T<sub>2</sub>', f'{{{T2:02x}}}'],
        ['attacker: T<sub>1</sub> ⊕ T<sub>2</sub> = (C<sub>1</sub> ⊕ C<sub>2</sub>)·H<sup>2</sup>', f'{{{T1 ^ T2:02x}}} = {{{C1 ^ C2:02x}}}·H<sup>2</sup>'],
        ['H<sup>2</sup> = (T<sub>1</sub> ⊕ T<sub>2</sub>) · (C<sub>1</sub> ⊕ C<sub>2</sub>)<sup>−1</sup>', f'{{{H2r:02x}}}'],
        ['H = √(H<sup>2</sup>) = (H<sup>2</sup>)<sup>128</sup> (squaring is a bijection in GF(2<sup>8</sup>))', f'{{{sq:02x}}} ✔ secret recovered'],
        ['forge C<sub>3</sub> = {' + f'{C3:02x}' + '}: T<sub>3</sub> = T<sub>1</sub> ⊕ (C<sub>1</sub> ⊕ C<sub>3</sub>)·H<sup>2</sup>', f'{{{T3:02x}}} — accepted as genuine']], 'mono')}
<p>With 128-bit blocks and longer messages the equation has higher degree, but finding its roots is still fast for a computer.</p>
{defend('IV = direction ‖ session_id ‖ 64-bit counter. The counter increases for every packet and never repeats under one session key; '
        'the direction byte keeps rover→base and base→rover apart; a new session key is used after every reboot (Lectures 11–12). '
        'In simulation, a monitor (<code>tb/common/gcm_iv_monitor.sv</code>) records every (key, IV) pair the GCM engine encrypts with, and stops the test if one ever repeats.')}
<h3>(b) Other weaknesses</h3>
{table(['Attack', 'Status in our design'],
       [['Truncated tags (e.g. 32-bit): forgeries get much easier for GCM (Ferguson, 2005)', 'Full 128-bit tag'],
        ['Using plaintext before the tag is checked', 'Chunk buffer, verify-then-use'],
        ['Random 96-bit IVs collide after ~2<sup>48</sup> messages (birthday bound)', 'Deterministic counter IVs, no collisions'],
        ['Message too long: inc32 wraps after 2<sup>32</sup> blocks (64 GB)', 'Packets are 41 blocks'],
        ['Timing leak in the tag comparison', 'Hardware compares all 128 bits in one cycle'],
        ['Side-channel attack on the AES core / GHASH multiplier', 'Out of scope (physical access)']])}
"""
    return lec(10, 'AES-GCM: authenticated encryption',
               'Putting CTR and GHASH together, with full worked test vectors and the attack on nonce reuse.', body)


LECTURES = [l6, l7, l8, l9, l10]
