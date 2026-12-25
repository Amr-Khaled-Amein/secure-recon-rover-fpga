"""Lectures 11-15: packets, session setup, TRNG, PUF, bitstream security."""
from math import comb, ceil, log2
from html_kit import *
from crypto_calc import *
from lectures_a import lec

KEY = bytes.fromhex('000102030405060708090a0b0c0d0e0f')


# =====================================================================
def l11():
    fields = [('magic', 2, 'b', 52), ('kind', 1, 'b', 44), ('sess. id', 3, 'b', 58), ('frame=0', 2, 'k', 56), ('chunk=0', 2, 'k', 56),
              ('counter', 8, 'b', 92), ('type', 1, 'r', 44), ('flags', 1, 'r', 44), ('frame', 2, 'r', 48), ('chunk', 2, 'r', 48),
              ('640 pixel bytes', 640, 'r', 150), ('tag', 16, 'g', 70)]
    x = 10
    els = []
    xs = [10]
    for name, n, f, w in fields:
        els.append(rect(x, 30, w, 40, name, f, 10))
        els.append(text(x + w / 2, 24, f'{n} B', 9, color='#555'))
        x += w
        xs.append(x)
    hx_, cx_, tx_ = xs[5 + 1], xs[11], xs[12]
    els += [line(10, 86, hx_, 86, '#1a56a6', 2), text((10 + hx_) / 2, 102, 'header 18 B: plaintext, authenticated (AAD)', 10, color='#1a56a6'),
            line(hx_, 86, cx_, 86, '#b00', 2), text((hx_ + cx_) / 2, 102, 'ciphertext 646 B: encrypted + authenticated', 10, color='#b00'),
            line(cx_, 86, tx_, 86, '#070', 2), text((cx_ + tx_) / 2, 102, 'tag 16 B', 10, color='#070')]
    pkt = svg(x + 10, 112, *els)
    iv_ex = '01' + '012345' + '0000000000000007'
    rate = svg(
        700, 110,
        text(10, 20, 'Rover → base, FPS_TX = 8: one 680-byte packet every 1.04 ms, always', 12, anchor='start', bold=True),
        *[rect(10 + 52 * i, 35, 40, 30, 'V' if i not in (3, 7, 8, 11) else 'P', 'r' if i not in (3, 7, 8, 11) else 'k', 12, True) for i in range(13)],
        text(350, 90, 'V = video chunk, P = padding. On the air both are 680 random-looking bytes at the same instant.', 11, italic=True),
    )
    body = f"""
<p>AES-GCM gives us a secure envelope. This lecture describes what goes inside it: the packet format, how the 96-bit IV is
built so it never repeats, how replays are rejected, and how the traffic is shaped so its <i>pattern</i> reveals nothing.</p>

<h2>11.1 The packet</h2>
{fig(pkt, 'Figure 11.1 – A rover video packet: 18 + 6 + 640 + 16 = 680 bytes.')}
{table(['Field', 'Size', 'Visible?', 'Purpose'],
       [['magic', '2', 'yes', 'Marks a packet start (0x5256, "RV")'],
        ['kind', '1', 'yes', 'Only says which key to use: 0x01 DATA (K<sub>s</sub>), 0x05 HELLO (K), 0x06 HELLO_REQ'],
        ['session_id', '3', 'yes', 'First 3 bytes of N<sub>rover</sub>: rebuild the IV, ignore other sessions'],
        ['frame_no, chunk_no', '2 + 2', 'yes', 'Always 0 for DATA — the real values are inside the ciphertext'],
        ['counter', '8', 'yes', 'Packet counter: part of the IV, and the replay check'],
        ['type', '1', '<b>encrypted</b>', '0x01 video, 0x02 snapshot, 0x03 command, 0x07 padding'],
        ['flags', '1', '<b>encrypted</b>', 'bit 0 = motion detected'],
        ['frame_no, chunk_no', '2 + 2', '<b>encrypted</b>', 'Where these 2 image lines belong'],
        ['payload', '640', '<b>encrypted</b>', '2 lines × 320 pixels'],
        ['tag', '16', 'yes', 'GCM tag over header + ciphertext']])}
<p>The header is not secret but it is <b>authenticated</b>: it is the AAD of GCM. Changing even the counter breaks the tag.
A command packet from the base has the same structure with a small fixed payload (button state).</p>

<h2>11.2 The IV: never the same twice</h2>
<p class="formula">IV (96 bits) = direction (1 B) ‖ session_id (3 B) ‖ counter (8 B)</p>
<p>Example: the 8th packet (counter 7) from the rover in session <code>012345</code>: IV = <code>{iv_ex}</code>.</p>
<ul>
<li><b>direction</b>: 0x01 rover→base, 0x02 base→rover. Both directions use the same K<sub>s</sub>, so without this byte the rover's packet 7
and the base's packet 7 would share an IV — the forbidden case of Lecture 10.6. (0x03 and 0x04 are reserved for the HELLO messages under K.)</li>
<li><b>counter</b>: +1 for every packet, reset to 0 only when a new session key is made. 2<sup>64</sup> packets at 960/s would take 600 million years, so it never wraps.</li>
<li><b>session_id</b> is the same for the whole session; it is in the IV so that the receiver can rebuild the IV from the header alone.</li>
</ul>

<h2>11.3 Replay protection</h2>
<p>An attacker can record a valid "drive forward" packet and send it again later. Its tag is still valid! So the receiver also requires</p>
<p class="formula">accept only if counter &gt; last accepted counter (in this session)</p>
<p>A replayed packet has an old counter and is dropped. If the attacker edits the counter, the tag fails (the header is AAD).
Replays from an <i>earlier</i> session fail for a different reason: that session used another key (Lecture 12).</p>
{vuln('A replay check stops old packets, not <b>delayed</b> ones. An attacker who can block the radio can hold back a genuine command and '
      'release it later; as long as no newer command arrived, its counter is still "new". The 500 ms failsafe and the 2 s re-handshake limit the damage '
      '(a delayed command can act for at most ~0.5 s and only within ~2 s). This should be listed as a known limitation.', 'Remaining weakness: delay')}

<h2>11.4 Traffic analysis and the constant-rate rule</h2>
<p>Even perfectly encrypted packets leak information through their <b>size</b>, <b>timing</b> and visible <b>header fields</b>. If the rover sent
extra packets when it saw motion, or stopped sending when the camera was covered, an eavesdropper would learn exactly that. So:</p>
{fig(rate, 'Figure 11.2 – Constant-rate traffic with encrypted padding.')}
<ul>
<li>The type, flags, frame and chunk numbers are <b>inside</b> the ciphertext.</li>
<li>Every rover DATA packet is <b>680 bytes</b>; every base command packet has one fixed length.</li>
<li>The rover sends exactly FPS_TX × 120 packets per second (120 chunks per frame). When no video chunk is ready, it sends a <b>padding</b> packet
(type 0x07), encrypted with the next counter like any other.</li>
<li>The base sends one command every 50 ms even when no button is pressed.</li>
</ul>
<p><b>Data rate</b> at FPS_TX = 8: 8 × 120 = 960 packets/s × 680 B × 8 bits = <b>5.22 Mbit/s</b>, always. That is the price: the radio never rests.</p>
<p>Still visible (known limitations): that a transmitter exists and roughly where, the moments when a session starts (HELLO packets are recognisable),
and Wi-Fi retransmissions.</p>
"""
    return lec(11, 'Packets, nonces, replays and traffic shape',
               'What goes inside the GCM envelope and how the IV is built so it never repeats.', body)


# =====================================================================
def l12():
    K = KEY
    nr = bytes.fromhex('0123456789abcdef')
    nb = bytes.fromhex('fedcba9876543210')
    ks = aes_encrypt(K, nr + nb)
    hdr_r = bytes.fromhex('5256' + '05') + nr[:3] + bytes(12)
    iv_r = b'\x03' + nr + bytes(3)
    _, tag_r = gcm_encrypt(K, iv_r, b'', hdr_r + nr)
    hdr_b = hdr_r
    iv_b = b'\x04' + nb + bytes(3)
    _, tag_b = gcm_encrypt(K, iv_b, b'', hdr_b + nr + nb)
    seq = svg(
        700, 420,
        text(150, 20, 'ROVER', 14, bold=True), text(550, 20, 'BASE', 14, bold=True),
        line(150, 28, 150, 410, '#666', 1.5), line(550, 28, 550, 410, '#666', 1.5),
        rect(20, 40, 125, 46, 'K from PUF\nN_rover ← TRNG', 'p', 10),
        arrow(150, 100, 550, 120, 'HELLO( N_rover ) + GMAC_K tag, IV = 03‖N_rover‖000000', ly=100),
        rect(555, 125, 140, 58, 'check tag under K\nN_base ← TRNG', 'o', 10),
        arrow(550, 195, 150, 215, 'HELLO( N_rover, N_base ) + GMAC_K tag, IV = 04‖N_base‖000000', ly=195),
        rect(5, 220, 140, 58, 'reply echoes my\nN_rover? tag OK?', 'o', 10),
        rect(5, 290, 140, 40, 'K_s = AES_K(Nr‖Nb)', 'g', 10, True),
        rect(555, 290, 140, 40, 'K_s = AES_K(Nr‖Nb)', 'g', 10, True),
        arrow(150, 345, 550, 360, 'first video packet under K_s  → base confirms', ly=343),
        arrow(550, 380, 150, 395, 'first command under K_s → rover confirms', ly=378),
    )
    body = f"""
<p>If both boards used the long-term key K for everything, the packet counters would restart at 0 after every reboot and the
IVs would repeat under K — catastrophic (Lecture 10.6). Old recordings would also replay perfectly after a reboot. So at every
boot the two boards agree on a fresh <b>session key K<sub>s</sub></b>, and K is used only to authenticate that agreement.</p>

<h2>12.1 The handshake</h2>
{fig(seq, 'Figure 12.1 – Session setup (project brief §5.2).')}
<ol>
<li>The rover regenerates K from the PUF, draws a random 64-bit N<sub>rover</sub> and sends HELLO(N<sub>rover</sub>).</li>
<li>The base checks the HELLO's tag, draws N<sub>base</sub> and replies HELLO(N<sub>rover</sub>, N<sub>base</sub>). Echoing N<sub>rover</sub> binds the reply to this request.</li>
<li>Both HELLOs are authenticated with <b>GMAC</b> = GCM with empty plaintext; the nonces travel in the AAD (readable, but tamper-proof).</li>
<li>Both compute <b>K<sub>s</sub> = AES<sub>K</sub>(N<sub>rover</sub> ‖ N<sub>base</sub>)</b>. session_id = first 3 bytes of N<sub>rover</sub>. Counters start at 0.</li>
<li><b>Key confirmation:</b> a side treats the session as established only when the first packet under K<sub>s</sub> passes its tag check. No valid packet within 0.5 s → start again.</li>
</ol>

<h2>12.2 Worked example</h2>
<p>With K = the FIPS-197 key, N<sub>rover</sub> = <code>{nr.hex()}</code>, N<sub>base</sub> = <code>{nb.hex()}</code>:</p>
{table(['quantity', 'value'],
       [['rover HELLO header (AAD part 1)', hdr_r.hex()],
        ['rover HELLO IV', iv_r.hex()],
        ['rover HELLO tag = GMAC<sub>K</sub>(header ‖ N<sub>rover</sub>)', tag_r.hex()],
        ['base reply IV', iv_b.hex()],
        ['base reply tag = GMAC<sub>K</sub>(header ‖ N<sub>rover</sub> ‖ N<sub>base</sub>)', tag_b.hex()],
        ['<b>K<sub>s</sub> = AES<sub>K</sub>(N<sub>rover</sub> ‖ N<sub>base</sub>)</b>', f'<b>{ks.hex()}</b>'],
        ['session_id', nr[:3].hex()]], 'mono')}
<p>Both HELLOs use the same 18-byte header (magic 5256, kind 05, session_id = first 3 bytes of N<sub>rover</sub>, the rest zero); they differ in payload length and IV prefix. Exact layouts: <code>docs/session_protocol.md</code>.</p>

<h2>12.3 Why each rule exists</h2>
{table(['Rule', 'Attack it stops'],
       [['HELLOs carry a tag under K', 'Anyone could otherwise start a session with the rover and choose the nonces'],
        ['Base reply echoes N<sub>rover</sub>', 'Replaying an old (validly tagged) base reply: it carries an old N<sub>rover</sub>, so the rover drops it'],
        ['Both sides contribute a nonce', 'If only the base chose, a replayed base message could force an old K<sub>s</sub>; if only the rover chose, the same for the rover'],
        ['HELLO IV = 03/04 ‖ nonce ‖ 000000, never a counter', 'Counters restart at boot → IV reuse under the long-term K'],
        ['Different IV prefix and length for the two HELLO types', 'Reflection: sending the rover\'s own HELLO back to it as a "reply"'],
        ['Key confirmation + pending/current sessions', 'A replayed old rover HELLO makes the base derive a pending key that is never confirmed and expires; the live session keeps running'],
        ['Re-handshake after 2 s without a valid command; HELLO_REQ from a rebooted base', 'Recovers automatically after either side reboots']])}

<h2>12.4 Why K<sub>s</sub> = AES<sub>K</sub>(N<sub>r</sub> ‖ N<sub>b</sub>) is a good key</h2>
<p>AES with a secret key behaves like a random permutation (a <i>pseudo-random permutation</i>). Feeding it a never-before-seen input
gives an output that looks uniformly random to anyone without K. As long as the pair (N<sub>rover</sub>, N<sub>base</sub>) is new, K<sub>s</sub> is a fresh,
unpredictable 128-bit key. Using AES as the KDF also means no extra hash core: the shared GCM engine has an ECB mode for this.</p>
<p><b>How likely is a repeated nonce?</b> With 64-bit random nonces, the chance that any two of n sessions share an N<sub>rover</sub> is
about n<sup>2</sup> / 2<sup>65</sup> (the birthday bound). For a million boots: 10<sup>12</sup> / 3.7×10<sup>19</sup> ≈ 2.7×10<sup>−8</sup>. And K<sub>s</sub> repeats only if
<i>both</i> nonces repeat.</p>

<h2>12.5 Attacks on the session layer</h2>
{vuln('''<ul>
<li><b>No forward secrecy.</b> The nonces are sent in the clear. Anyone who records the traffic and <i>later</i> obtains K (stolen base, or the own-bitstream attack on a captured rover, Lecture 15) can compute every past K<sub>s</sub> and decrypt every recorded session. A Diffie–Hellman key exchange (e.g. X25519) would prevent this, at the cost of a large public-key core. Future work.</li>
<li><b>HELLO_REQ is unauthenticated.</b> A base that just rebooted has no key material in common with the current session, so it cannot authenticate its request. An attacker can send fake HELLO_REQs; the rover acts on at most one per second, but each one restarts the session and interrupts video. Cheap fix proposed: ignore HELLO_REQ while valid commands are still arriving — a rebooted base cannot send those.</li>
<li><b>Weak TRNG.</b> If the nonces become predictable or repeat, a HELLO IV repeats under K (exposing GHASH key material, Lecture 10.6), and an old base reply could become acceptable again, recreating an old K<sub>s</sub>. Defended by the health tests and conditioning of Lecture 13.</li>
<li><b>Visible handshakes.</b> HELLO packets have a different size and kind byte, so an observer sees when sessions start. Accepted limitation.</li></ul>''')}
{code('<code>hello_fsm.v</code> (protocol rules, one instance per board, ROLE = 0 rover / 1 base) and <code>session_kdf.v</code> '
      '(crypto services: nonce conditioning, KDF, GMAC) on top of the shared <code>aes_gcm</code>. '
      '<code>tb_hello_fsm</code> runs a rover and a base through a simulated radio that forges, drops and replays messages and reboots either side.')}
"""
    return lec(12, 'Session setup: fresh keys at every boot',
               'The authenticated HELLO exchange, the key derivation and the attacks it stops.', body)


# =====================================================================
def l13():
    eps = 0.1
    xor4 = 2 ** 3 * eps ** 4
    trng = svg(
        700, 150,
        *[rect(10, 10 + 32 * i, 90, 26, f'RO {i + 1}', 'o', 11) for i in range(4)],
        circle(150, 70, 14, '⊕', 'w', 16),
        *[arrow(100, 23 + 32 * i, 137, 70 - 6 + 4 * i) for i in range(4)],
        rect(200, 50, 60, 40, 'FF', 'g'), rect(280, 50, 60, 40, 'FF', 'g'),
        arrow(164, 70, 200, 70), arrow(260, 70, 280, 70),
        rect(370, 45, 110, 50, 'keep 1 of\nevery 64', 'y', 11),
        rect(505, 45, 90, 50, 'health\ntests', 'r', 11, True),
        rect(615, 45, 80, 50, 'CBC-MAC\ncondition', 'b', 11),
        arrow(340, 70, 370, 70), arrow(480, 70, 505, 70), arrow(595, 70, 615, 70),
        text(235, 120, '2-flop synchronizer', 10, italic=True), text(550, 120, 'block on failure', 10, italic=True),
        text(655, 120, '→ 64-bit nonce', 10, italic=True),
    )
    jit = svg(
        640, 90,
        *[poly([(40 + 70 * i + dx, 20), (40 + 70 * i + dx, 60), (75 + 70 * i + dx, 60), (75 + 70 * i + dx, 20), (110 + 70 * i + dx, 20)], '#b05000')
          for i, dx in enumerate([0, 2, -3, 4, -1, 6, -5, 3])],
        text(320, 82, 'each edge arrives a little early or late (jitter); the errors accumulate, so sampling it slowly gives unpredictable bits', 10, italic=True),
    )
    body = f"""
<p>The session protocol needs unpredictable 64-bit nonces on both boards. Computers usually produce <i>pseudo</i>-random numbers
from a seed, which are predictable if the seed is. We need <b>true</b> randomness from a physical source: the timing noise of
ring oscillators.</p>

<h2>13.1 Ring oscillators</h2>
<p>An odd number of inverters in a loop has no stable state, so it oscillates. With n stages, each with delay t<sub>d</sub>, the signal goes
around twice per period:</p>
<p class="formula">f = 1 / (2 · n · t<sub>d</sub>)</p>
<p>Our ring cell (<code>ro_cell.v</code>) has 3 stages, one LUT each (a NAND to enable/stop it, then two inverters), and runs at a few hundred MHz.
Two physical effects make each RO slightly different:</p>
<ul><li><b>Process variation</b> (fixed): each transistor and wire is manufactured slightly differently, so each RO has its own frequency. → used by the <b>PUF</b>.</li>
<li><b>Jitter</b> (random): thermal and electrical noise makes each edge arrive a few picoseconds early or late. → used by the <b>TRNG</b>.</li></ul>
{fig(jit, 'Figure 13.1 – Jitter: edges wander randomly. The wander accumulates over time.')}

<h2>13.2 Our TRNG (<code>ro_trng.v</code>)</h2>
{fig(trng, 'Figure 13.2 – From ring oscillators to nonces.')}
<ol>
<li>4 free-running ROs are XORed together.</li>
<li>The 100 MHz clock samples the result through a 2-flop synchronizer (the RO is not synchronous to our clock, Lecture 4.4).</li>
<li>Only one sample in every DECIM = 64 is kept: waiting lets more jitter accumulate between samples, so successive bits are less correlated.</li>
</ol>
<p><b>Why XOR several sources?</b> The piling-up lemma: if independent bits each have bias ε (P(1) = ½ + ε), their XOR has bias
2<sup>k−1</sup> · ε<sub>1</sub> ε<sub>2</sub> … ε<sub>k</sub>. Four sources with P(1) = 0.6 (ε = 0.1) give a combined bias of 2<sup>3</sup> × 0.1<sup>4</sup> = {xor4:.4f} —
P(1) = 0.5008.</p>

<h2>13.3 Min-entropy: how much randomness is there?</h2>
<p>For security we care about the <b>worst case</b>: how well can an attacker guess the next value? <b>Min-entropy</b>
H<sub>∞</sub> = −log<sub>2</sub>(p<sub>max</sub>), where p<sub>max</sub> is the probability of the most likely value. A fair bit has H<sub>∞</sub> = 1; a bit that is 1
with probability 0.7 has H<sub>∞</sub> = −log<sub>2</sub>(0.7) = 0.51. Our design assumes conservatively <b>H = 0.5 bits per raw sample</b> until measured on hardware.</p>

<h2>13.4 Health tests (NIST SP 800-90B)</h2>
<p>A physical source can fail: a broken RO, an attacker cooling the chip or injecting a strong signal to lock the oscillators. Two
continuous tests (<code>trng_health.v</code>) watch every bit, with a false-alarm rate α = 2<sup>−20</sup>:</p>
<ul>
<li><b>Repetition Count Test:</b> too many identical bits in a row. Cutoff C = 1 + ⌈20 / H⌉ = 1 + ⌈20/0.5⌉ = <b>41</b>. A good source produces 41 equal bits in a row with probability ≈ 2<sup>−40</sup>.</li>
<li><b>Adaptive Proportion Test:</b> in each window of 1,024 bits, count how often the first bit's value appears. Cutoff <b>793</b> = the value exceeded with probability
α by a binomial(1024, 2<sup>−H</sup>) distribution. A strongly biased source trips it.</li>
</ul>
<p>On any failure the output is <b>blocked</b> until reset. No random bits → no nonce → no HELLO is sent. Failing safe is better than running with weak nonces.</p>
<p><b>Limitation:</b> these tests catch stuck outputs and strong bias, not subtle patterns (e.g. 0101…). Offline statistical tests on captured
data (NIST SP 800-22 subset) are planned for Phase 4.</p>

<h2>13.5 Conditioning</h2>
<p>Raw bits are compressed into a nonce with an <b>AES CBC-MAC</b> over 4 blocks of 128 raw bits, with a fixed public key ("rover-trng-cond0"):</p>
<p class="formula">X<sub>1</sub> = AES(r<sub>1</sub>), &nbsp; X<sub>i</sub> = AES(X<sub>i−1</sub> ⊕ r<sub>i</sub>), &nbsp; nonce = upper 64 bits of X<sub>4</sub></p>
<p>512 raw bits × 0.5 = 256 bits of entropy go in, 64 come out: plenty of margin, so even a source somewhat worse than assumed gives full-entropy nonces.</p>
{vuln('Frequency-injection attacks (a strong signal on the power supply or nearby locks the ROs together), extreme temperature, or EM interference '
      'can reduce the entropy. The health tests catch gross failures; the conditioning absorbs moderate loss. A subtle, low-level attack on a captured board is out of scope.')}
"""
    return lec(13, 'True random numbers from jitter',
               'Ring oscillators, entropy, health tests and conditioning.', body)


# =====================================================================
def l14():
    pe = 0.03
    p_rep5 = binom_tail(5, pe, 3)
    n_blk = 24
    p_key24 = 1 - (1 - p_rep5) ** n_blk
    # repetition example
    x = [1, 0, 1, 1, 0]
    s = x[0]
    w = [xi ^ s for xi in x]
    xn = [1, 1, 1, 0, 0]  # 2 errors at positions 1,3? compute flips
    y = [a ^ b for a, b in zip(xn, w)]
    dec = int(sum(y) > 2)
    # von neumann example
    raw = [1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 1, 0, 1, 1, 0, 1]
    pairs = [(raw[i], raw[i + 1]) for i in range(0, len(raw), 2)]
    vn = [a for a, b in pairs if a != b]
    # Hamming(7,4)
    G = [[1, 0, 0, 0, 1, 1, 0], [0, 1, 0, 0, 1, 0, 1], [0, 0, 1, 0, 0, 1, 1], [0, 0, 0, 1, 1, 1, 1]]
    Hm = [[1, 1, 0, 1, 1, 0, 0], [1, 0, 1, 1, 0, 1, 0], [0, 1, 1, 1, 0, 0, 1]]
    m = [1, 0, 1, 1]
    cw = [sum(m[i] * G[i][j] for i in range(4)) % 2 for j in range(7)]
    rcv = list(cw)
    rcv[2] ^= 1
    syn = [sum(Hm[i][j] * rcv[j] for j in range(7)) % 2 for i in range(3)]
    errpos = [j for j in range(7) if [Hm[i][j] for i in range(3)] == syn][0]
    # Davies-Meyer
    h0 = bytes(16)
    mblk = bytes.fromhex('a5' * 16)
    h1 = bytes(a ^ b for a, b in zip(aes_encrypt(mblk, h0), h0))
    # min-entropy of biased rep
    def hmin_rep(n, b):
        tot = 0
        for wgt in range(n + 1):
            tot += comb(n, wgt) * max(b ** wgt * (1 - b) ** (n - wgt), b ** (n - wgt) * (1 - b) ** wgt)
        return -log2(tot / 2)
    hm = hmin_rep(5, 0.6)
    pair = svg(
        700, 170,
        rect(10, 20, 90, 30, 'RO 2p', 'o', 11), rect(10, 100, 90, 30, 'RO 2p+1', 'o', 11),
        rect(140, 20, 110, 30, 'counter A', 'g', 11), rect(140, 100, 110, 30, 'counter B', 'g', 11),
        arrow(100, 35, 140, 35), arrow(100, 115, 140, 115),
        rect(290, 55, 110, 40, 'A > B ?', 'y', 12, True),
        arrow(250, 35, 290, 65), arrow(250, 115, 290, 85),
        rect(430, 55, 120, 40, 'vote ×5\n(majority)', 'b', 11),
        arrow(400, 75, 430, 75), arrow(550, 75, 590, 75, 'bit', ly=68),
        text(350, 160, 'both ROs run for the same window of 4,096 system clocks; the faster one counts more edges', 11, italic=True),
    )
    chain = svg(
        720, 90,
        rect(5, 20, 110, 50, 'RO-PUF\n640 raw bits', 'o', 11),
        rect(135, 20, 110, 50, 'debias\n(Von Neumann)', 'y', 11),
        rect(265, 20, 130, 50, 'fuzzy extractor\n(code offset)', 'b', 11),
        rect(415, 20, 120, 50, 'hash\n(Davies–Meyer)', 'r', 11),
        rect(555, 20, 80, 50, 'K\n(128 bit)', 'g', 12, True),
        arrow(115, 45, 135, 45), arrow(245, 45, 265, 45), arrow(395, 45, 415, 45), arrow(535, 45, 555, 45),
        rect(265, 75, 130, 14, '', 'k', rx=2), text(330, 86, 'helper data (flash)', 9),
    )
    body = f"""
<p>Where does the rover keep its secret key? If it is stored in flash, anyone who captures the rover can read the flash.
A <b>Physically Unclonable Function (PUF)</b> avoids storing it: the key is <i>measured</i> from random manufacturing
differences of the chip at each power-up, used, and forgotten when the power goes off.</p>

<h2>14.1 The idea</h2>
<p>No two chips are identical at the nanometre scale. Two ring oscillators drawn identically on the same chip run at slightly different
frequencies (about 1% spread), and which one is faster is decided by the silicon, not by the design. Compare many pairs and you get
a string of bits that is:</p>
<ul><li><b>unique</b> — another chip gives a different string (ideally 50% of the bits differ);</li>
<li><b>reproducible</b> — the same chip gives almost the same string every time (a few % of bits flip because of noise);</li>
<li><b>unclonable</b> — the manufacturer cannot control these variations, so nobody can make a chip with a chosen string.</li></ul>

<h2>14.2 One PUF bit (<code>ro_puf.v</code>)</h2>
{fig(pair, 'Figure 14.1 – Comparing a pair of ring oscillators.')}
<p>The 1,280 ROs are used as 640 <b>disjoint pairs</b> (RO 0 vs 1, 2 vs 3, …), giving 640 independent raw bits. (Comparing neighbours in a chain gives more
bits but they are correlated, so they would overstate the entropy.) Each pair is measured 5 times and the majority wins (<b>temporal majority voting</b>),
and only one pair runs at a time, which limits self-heating and supply noise.</p>
<p><b>Layout matters:</b> each RO must be an identical copy, with identical routing (fixed placement, <code>DONT_TOUCH</code>). Otherwise one RO is faster
because of its wiring, which is the same on every chip — that is layout, not a fingerprint.</p>

<h2>14.3 The whole key-generation chain</h2>
{fig(chain, 'Figure 14.2 – puf_keygen: from noisy silicon to a stable 128-bit key.')}

<h2>14.4 Problem 1: bias, and Von Neumann debiasing</h2>
<p>PUF bits are often biased (e.g. 60% ones, because of a systematic gradient across the chip). Biased bits carry less than 1 bit of entropy each.
The <b>Von Neumann</b> trick: take bits in pairs; output the first bit if the two differ, drop the pair if they are equal. Since
P(01) = P(10) = p(1−p), the output is perfectly balanced. Example:</p>
{table(['raw pairs'] + [f'{a}{b}' for a, b in pairs], [['output'] + [str(a) if a != b else '—' for a, b in pairs]], 'mono tiny')}
<p>Result: {''.join(map(str, vn))}. The price: on average only p(1−p) bits are kept per raw bit (25% for unbiased input). At enrollment a <b>mask</b> records
which pairs were kept; at reconstruction the same pairs are used (the mask reveals <i>that</i> two bits differed, not which one was 1).</p>
<p>Our analysis (<code>docs/puf_entropy.md</code>) found that VN debiasing costs about 4.5× more ROs than fit on the chip for a 128-bit key. The recommended final design
drops it and accounts for the bias exactly instead — a decision for the supervisor.</p>

<h2>14.5 Problem 2: noise, and the fuzzy extractor</h2>
<p>Each power-up, a few % of the bits flip. A key must be exactly the same every time: one wrong bit = a completely different AES key.
So we use an <b>error-correcting code</b> in a construction called the <b>code-offset fuzzy extractor</b>:</p>
<ul>
<li><b>Enrollment (once, in the lab):</b> measure the PUF response x. Choose a random codeword c from an error-correcting code. Store the
<b>helper data</b> w = x ⊕ c. Helper data is public; it can sit in flash.</li>
<li><b>Reconstruction (every power-up):</b> measure x' (= x with a few errors e). Compute x' ⊕ w = c ⊕ e — a codeword with a few errors.
The decoder removes e and gives back c, hence x = c ⊕ w.</li>
</ul>
<p><b>Repetition code example</b> (our current RTL, length 5). The code has two codewords, 00000 and 11111. Our implementation uses the first bit of each block
as the secret bit s, so c = (s, s, s, s, s):</p>
{table(['', 'bits'],
       [['enrollment response x', ' '.join(map(str, x))],
        ['secret s = x<sub>0</sub>, codeword c', ' '.join([str(s)] * 5)],
        ['helper data w = x ⊕ c', ' '.join(map(str, w))],
        ['power-up response x\' (2 bits flipped)', ' '.join(map(str, xn))],
        ['x\' ⊕ w', ' '.join(map(str, y))],
        ['majority vote → s', str(dec) + ('  ✔ correct' if dec == s else ' ✘')]], 'mono narrow')}
<p>A rep(5) block survives up to 2 flipped bits out of 5. With a raw error rate p<sub>e</sub> = 3%, a block fails when 3 or more bits flip:</p>
<p class="formula">P<sub>block</sub> = Σ<sub>k=3..5</sub> C(5,k) p<sub>e</sub><sup>k</sup> (1−p<sub>e</sub>)<sup>5−k</sup> = {p_rep5:.2e}, &nbsp;&nbsp;
P<sub>key fails</sub> = 1 − (1 − P<sub>block</sub>)<sup>{n_blk}</sup> = {p_key24:.2e}</p>
<p><b>Better codes: BCH.</b> A repetition code wastes many bits. Linear block codes correct more errors per bit. The idea, shown with the small
<b>Hamming(7,4)</b> code (4 data bits → 7 code bits, corrects 1 error), uses a generator matrix G to encode and a parity-check matrix H to find errors:</p>
{eq(mat([m], str, label='data m'), '·', mat(G, str, label='G (4×7)'), '=', mat([cw], str, label='codeword c'))}
<p>Flip bit 2 (counting from 0 on the left) during transmission: received r = {''.join(map(str, rcv))}. The <b>syndrome</b> s = H · r tells where the error is:</p>
{eq(mat(Hm, str, label='H (3×7)'), '·', col(rcv, str, label='r'), '=', col(syn, str, label='syndrome'))}
<p>The syndrome ({''.join(map(str, syn))}) equals column {errpos} of H, so bit {errpos} is wrong: flip it back. BCH codes generalise this to correct t errors in
blocks of 127 or 255 bits, using arithmetic in GF(2<sup>7</sup>) or GF(2<sup>8</sup>) — the same kind of field as AES. The final design is expected to use
BCH(127,64,10) or BCH(255,91,25), chosen after measuring p<sub>e</sub> on real boards.</p>

<h2>14.6 Problem 3: helper data leaks entropy</h2>
<p>w = x ⊕ c is public. For an [n, k] code, it reveals n − k bits of information about x (only k bits remain secret). For rep(5): 5 bits in, 1 bit of secret out.
With <b>biased</b> bits it is worse: if most bits are 1, w gives strong hints about s. Koeberl et al. (2014) computed the exact loss ("the repetition code pitfall"):
at bias 0.6, a rep(5) block keeps only <b>{hm:.2f}</b> bits of min-entropy instead of 1. The design rule is</p>
<p class="formula">(min-entropy of the response) − (leakage through helper data) ≥ 128 bits</p>
<p>and the current Phase-0 parameters reach only 24 bits: they demonstrate the pipeline, not a full-strength key.</p>

<h2>14.7 Privacy amplification: the hash</h2>
<p>The corrected bits are not uniformly random (bias, leakage), so they are compressed into a 128-bit key with a hash built from AES in
<b>Davies–Meyer</b> mode — the corrected bits are used as the AES <i>key</i>, 128 at a time:</p>
<p class="formula">H<sub>0</sub> = 0, &nbsp;&nbsp; H<sub>i</sub> = AES<sub>m<sub>i</sub></sub>(H<sub>i−1</sub>) ⊕ H<sub>i−1</sub>, &nbsp;&nbsp; K = H<sub>last</sub></p>
<p>Example with one block m<sub>1</sub> = a5a5…a5: H<sub>1</sub> = AES<sub>m<sub>1</sub></sub>(0) ⊕ 0 = <code>{h1.hex()}</code>. The XOR with H<sub>i−1</sub> makes the step one-way
(without it, AES could be inverted to go back). Reusing the AES core avoids a separate hash circuit.</p>

<h2>14.8 Enrollment: getting K to the base</h2>
<p>The base needs a copy of K. Once, in the lab, a <b>separate enrollment bitstream</b> is loaded on the rover: it measures the PUF, writes the helper data,
computes K and sends it to the base over a wired UART. Then the normal bitstream is loaded. The deployed bitstream has <b>no</b> enrollment mode,
no jumper and no path from K or K<sub>s</sub> to any pin, debug core or UART (<code>puf_keygen</code> is built with <code>ENROLL = 0</code>).</p>

<h2>14.9 Attacks on the PUF</h2>
{vuln('''<ul>
<li><b>Own-bitstream attack (the big one):</b> the RO layout is public (it is in the thesis). An attacker with a captured rover builds a bitstream containing the same PUF, reads the helper data from flash, loads it through JTAG and recovers K. <b>Known limitation</b>, Lecture 15.</li>
<li><b>Configuration readback:</b> the 7-series can read back its configuration and flip-flop contents through JTAG unless that is disabled in the bitstream. Setting <code>BITSTREAM.READBACK.SECURITY</code> blocks it for free — recommended.</li>
<li><b>Helper-data manipulation:</b> the helper data is not authenticated. An attacker who changes some helper bits and watches whether the rover still connects learns key bits one at a time (Delvaux &amp; Verbauwhede). <b>Out of scope</b>, listed as a limitation.</li>
<li><b>Environment:</b> temperature and voltage change RO frequencies; if the error rate gets above what the code corrects, the rover simply fails to generate its key (safe failure, not a leak). Tested hot and cold in Phase 4.</li>
<li><b>Side channels</b> while the PUF is measured or the key is hashed: out of scope.</li>
<li><b>Modelling attacks</b> (machine learning that predicts responses) matter for "strong" PUFs with many challenges. Ours is a "weak" PUF used only to make one key, and its responses never leave the chip.</li></ul>''')}
"""
    return lec(14, 'Keys from silicon: the ring-oscillator PUF',
               'Process variation, debiasing, error correction with matrices, and privacy amplification.', body)


# =====================================================================
def l15():
    body = f"""
<p>The PUF keeps the key out of storage. But the FPGA's behaviour comes from the bitstream, and the bitstream sits in an ordinary flash chip.
Who controls the bitstream controls what the chip does with its PUF.</p>

<h2>15.1 The own-bitstream attack</h2>
<ol>
<li>The attacker captures a rover and reads the flash: they now have our bitstream and the public helper data.</li>
<li>They don't even need our bitstream: the PUF layout is described in the thesis. They build their own design with the same RO placement plus a UART that prints the key.</li>
<li>They load it through the JTAG/USB port. The PUF measures the <i>same silicon</i>, so it produces the same response; with the helper data, their design outputs K.</li>
</ol>
<p>With K and recorded traffic (the HELLO nonces are in the clear), they can decrypt past sessions (no forward secrecy, Lecture 12.5).</p>

<h2>15.2 Option A: bitstream encryption and authentication</h2>
<p>Artix-7 can decrypt bitstreams on the fly with <b>AES-256</b> and check them with <b>HMAC</b> (SHA-256). The 256-bit key is burned into <b>eFUSEs</b>
(one-time-programmable fuses) inside the FPGA. Two things are needed:</p>
<ul><li>the eFUSE key, and</li>
<li>the <b>CFG_AES_Only</b> eFUSE, which makes the chip <i>refuse</i> any unencrypted bitstream. Without it, the attacker simply loads a plaintext bitstream and the encryption protects nothing.</li></ul>
<p>Consequences: permanent (that board will only ever run bitstreams encrypted with that key), needs supervisor approval, and once done the eFUSE key protects
everything — the PUF then adds little. (The Cmod has no battery for the alternative battery-backed key RAM.)</p>

<h2>15.3 Option B: documented limitation (chosen)</h2>
<p><b>Decision (2026-10-28):</b> main boards keep unencrypted bitstreams; the thesis explains the attack and how Option A would stop it. An optional
Option A demo may be done on a spare Cmod at the end of Phase 6 with supervisor approval.</p>
{defend('<ul><li>Set <code>BITSTREAM.READBACK.SECURITY Level2</code> in the deployed bitstream: blocks reading the running configuration and flip-flop values back over JTAG. Free, reversible on a new bitstream, no eFUSE.</li>'
        '<li>Enrollment bitstream is kept off the rover and out of the repository releases.</li>'
        '<li>The deployed design has no path from K to any pin (checked by review and in Phase 4).</li></ul>', 'Cheap measures that still help')}
{key('A PUF protects a key against someone who reads memory. It does not protect against someone who can change the circuit that reads the PUF. '
     'Only bitstream authentication (Option A) closes that door.')}
"""
    return lec(15, 'Bitstream security',
               'Why the PUF depends on who controls the FPGA configuration, and the two options.', body)


LECTURES = [l11, l12, l13, l14, l15]
