"""Lectures 16-22: motion, camera/VGA, link and motors, single board, attacks, testing, glossary."""
from html_kit import *
from crypto_calc import *
from lectures_a import lec


# =====================================================================
def l16():
    prev = [[52, 55, 61, 66], [70, 61, 64, 73], [63, 59, 55, 90], [67, 61, 68, 104]]
    cur = [[54, 53, 60, 120], [71, 62, 118, 125], [62, 58, 121, 130], [69, 60, 66, 103]]
    diff = [[abs(cur[r][c] - prev[r][c]) for c in range(4)] for r in range(4)]
    T = 20
    hl = {(r, c) for r in range(4) for c in range(4) if diff[r][c] > T}
    cnt = len(hl)
    pipe = svg(
        720, 110,
        rect(10, 30, 90, 46, 'pixel in\n(addr, value)', 'w', 11),
        rect(125, 30, 115, 46, 'stage 1\nread old pixel', 'b', 11),
        rect(260, 30, 115, 46, 'stage 2\nselect bank', 'b', 11),
        rect(395, 30, 140, 46, 'stage 3\n|new − old| > 20 ?', 'y', 11),
        rect(555, 30, 150, 46, 'stage 4\ncount += 1', 'g', 11),
        arrow(100, 53, 125, 53), arrow(240, 53, 260, 53), arrow(375, 53, 395, 53), arrow(535, 53, 555, 53),
        text(360, 100, 'one new pixel enters every clock; four pixels are in flight at once (pipelining)', 11, italic=True),
    )
    body = f"""
<p>The rover tells the operator when something moves in front of a parked camera. The detection is done in hardware on every pixel,
and its result travels as an encrypted flag inside the video packets.</p>

<h2>16.1 The algorithm: frame differencing</h2>
<p>Keep the previous frame. For each new pixel at position (x, y):</p>
<p class="formula">d = |cur(x, y) − prev(x, y)|; &nbsp; if d &gt; PIX_THRESH then count = count + 1; &nbsp; prev(x, y) ← cur(x, y)</p>
<p>At the end of the frame: <b>motion = (count &gt; AREA_THRESH)</b>. Defaults: PIX_THRESH = 20 (out of 255), AREA_THRESH = 400 pixels (0.5% of the image).</p>
<p>Worked 4×4 example (a bright object enters the right side):</p>
{eq(mat(prev, str, label='previous'), '&nbsp;', mat(cur, str, label='current'), '→', mat(diff, str, hl, label='|difference|'))}
<p>{cnt} of 16 differences are above 20 (highlighted): those pixels changed. Small changes (1–2 levels) are sensor noise and are ignored by PIX_THRESH;
a handful of changed pixels (a fly, noise burst) is ignored by AREA_THRESH.</p>

<h2>16.2 Why two thresholds</h2>
<ul><li>PIX_THRESH rejects <b>noise</b>: each pixel jitters by a few levels from frame to frame.</li>
<li>AREA_THRESH rejects <b>tiny</b> changes and makes the decision about the scene, not individual pixels.</li>
<li>Motion is <b>suppressed while the motors run</b> (and for one frame after): when the rover moves, the whole image changes.</li>
<li>The camera's auto-exposure and auto-gain are locked after start-up so a light being switched on doesn't change every pixel.</li></ul>

<h2>16.3 Hardware: memory and pipeline (<code>motion_detect.v</code>)</h2>
<p>The previous frame is 320 × 240 = 76,800 bytes. It is held in block RAM split into <b>19 banks of 4,096 bytes</b>
(76,800 / 4,096 = 18.75 → 19): the upper bits of the pixel address choose the bank, the lower 12 bits the byte inside it. Each bank maps onto exactly
one BRAM36. (One 76,800-deep array made Vivado use 24 BRAMs and miss timing at 78 MHz.)</p>
{fig(pipe, 'Figure 16.1 – The 4-stage pipeline. Each RAM read and the comparison get a full clock cycle.')}
<p>Reading the old value and writing the new one happen in the same BRAM (dual-port), so the frame buffer updates itself as pixels stream through.
Result: 192 LUTs, 19 BRAM36, +3.0 ns slack at 100 MHz.</p>
{defend('An observer must not learn that motion happened. The motion bit travels <b>encrypted</b> in the inner header; motion never changes packet size or rate '
        '(Lecture 11.4). A "send a snapshot only on motion" mode was rejected because its timing would reveal motion.', 'Security link')}
"""
    return lec(16, 'Motion detection in hardware',
               'Frame differencing with two thresholds, block-RAM banking and pipelining.', body)


# =====================================================================
def l17():
    vga = svg(
        700, 200,
        rect(20, 20, 400, 150, 'visible area\n640 × 480\n(camera image shown 2× scaled)', 'b', 12),
        rect(420, 20, 20, 150, '', 'k', rx=0), rect(440, 20, 60, 150, 'h-sync\n96', 'r', 10, rx=0), rect(500, 20, 40, 150, '', 'k', rx=0),
        rect(20, 170, 400, 8, '', 'k', rx=0), rect(20, 178, 400, 6, '', 'r', rx=0), rect(20, 184, 400, 12, '', 'k', rx=0),
        text(430, 15, '16', 10), text(520, 15, '48', 10),
        text(620, 70, 'per line: 640 + 16 + 96 + 48', 11), text(620, 86, '= 800 pixel clocks', 11),
        text(620, 120, 'per frame: 480 + 10 + 2 + 33', 11), text(620, 136, '= 525 lines', 11),
        text(620, 170, '800 × 525 × 60 Hz ≈ 25.2 MHz', 11, bold=True),
    )
    body = f"""
<h2>17.1 Capturing the camera (<code>ov7670_capture</code>, Phase 1)</h2>
<ul>
<li>At start-up the FPGA writes the OV7670's registers over SCCB: QVGA, YUV 4:2:2, frame rate (CLKRC divider), and then locks exposure and gain.</li>
<li>Each pixel produces 2 bytes on the 8-bit bus, clocked by PCLK. VSYNC marks a new frame, HREF a valid line. The capture logic keeps every second byte (Y) and counts lines and columns.</li>
<li>Raw camera data rate: 320 × 240 pixels × 2 bytes × 30 fps = 4.6 MB/s on the bus; we keep half (the Y bytes).</li>
<li>The bytes are written into an async FIFO in the PCLK domain and read in the 100 MHz domain (Lecture 4.4).</li>
</ul>
<h2>17.2 Rate control and the TX buffer</h2>
<p>The camera delivers frames faster (up to 30 fps, in bursts) than the link carries them (7–10 fps). Two measures:</p>
<ul><li>slow the camera with its CLKRC register, and/or drop frames;</li>
<li>a TX buffer between capture and encryption, preferably in the Cmod's 512 KB SRAM, which holds a whole 76.8 KB frame.</li></ul>
<p>If the ESP32 is not ready and the buffer is full, <b>whole frames</b> are dropped, never random chunks. The packet rate does not change: padding fills the gap.</p>

<h2>17.3 Showing the image: VGA on the base</h2>
{fig(vga, 'Figure 17.1 – 640×480 @ 60 Hz VGA timing.')}
<p>A VGA monitor draws the screen line by line, left to right, top to bottom, driven by two sync pulses. For 640×480 at 60 Hz, each line takes 800
pixel clocks (640 visible plus front porch, sync pulse and back porch) and each frame 525 lines, so the pixel clock is 800 × 525 × 60 ≈ <b>25 MHz</b>
(100 MHz ÷ 4). The 320×240 image is shown <b>2× scaled</b>: each camera pixel becomes a 2×2 block, so the frame-buffer address is (y/2) × 320 + (x/2) —
just dropping the lowest bit of x and y.</p>
<p>The Basys 3 VGA port has 4 bits per colour (a resistor network converts them to analogue voltage), so the base shows the <b>upper 4 bits</b> of each pixel:
16 gray levels. The base frame buffer therefore stores only 4 bits per pixel: 76,800 × 4 = 307,200 bits ≈ 9–10 BRAM36 instead of ~19.</p>
{defend('The base frame buffer is written only from the chunk buffer, and only after the packet\'s tag passed (Lecture 10.5). '
        'A forged or corrupted packet can never put a single pixel on the screen.', 'Security link')}
"""
    return lec(17, 'Camera capture and VGA display',
               'Getting pixels in from the OV7670 and out to a monitor.', body)


# =====================================================================
def l18():
    spi = svg(
        700, 175,
        wave(80, 10, '1100000000000000000011', 28, 14, '#555', 'CS_n'),
        wave(80, 45, '0001010101010101010000', 28, 14, '#1a56a6', 'SCLK'),
        wave(80, 80, '0011001100111100001100', 28, 14, '#b05000', 'MOSI'),
        wave(80, 115, '0000110011000011110000', 28, 14, '#070', 'MISO'),
        text(350, 165, 'SPI mode 0: data changes on the falling edge, is sampled on the rising edge; one bit per SCLK cycle in each direction', 11, italic=True),
    )
    pwm = svg(
        760, 120,
        wave(80, 15, '1110 1110 1110 1110 1110 1110', 22, 22, '#b05000', '75%'),
        wave(80, 65, '1000 1000 1000 1000 1000 1000', 22, 22, '#1a56a6', '25%'),
        text(625, 30, 'average = 0.75 · V', 11, anchor='start'), text(625, 80, 'average = 0.25 · V', 11, anchor='start'),
    )
    body = f"""
<h2>18.1 The SPI link to the ESP32-S3</h2>
{fig(spi, 'Figure 18.1 – An SPI transfer.')}
<p><b>Serial Peripheral Interface</b> uses 4 wires: chip-select (CS, active low), clock (SCLK, driven by the master), MOSI (master out, slave in) and MISO
(master in, slave out). Every clock cycle moves one bit each way. The FPGA is the master; the ESP32-S3 is the slave, plus a <b>ready</b> GPIO from the ESP32
telling the FPGA it has a transaction queued (passed through a 2-flop synchronizer).</p>
<p><b>Throughput check:</b> SCLK starts at 20 MHz. One 680-byte packet = 5,440 bits = 272 µs, while packets leave every 1,042 µs (at 960/s): the link is
about 26% busy, leaving room for commands in the other direction and for transaction overhead. Several packets per SPI transaction cut the overhead,
as long as every batch has the same size and period (constant-rate rule).</p>
<p><b>Security:</b> the ESP32 is untrusted. A compromised ESP32 can drop, delay or replay packets (handled by tags, counters and the failsafe), or send malformed
data: the FPGA's depacketizer must accept only exactly-sized packets and never overrun a buffer. Its firmware should have OTA updates disabled.</p>

<h2>18.2 Commands</h2>
<p>The base sends its button state every ~50 ms as an encrypted command packet, even when nothing is pressed. There is no ACK and no retransmission: a lost
command is replaced by the next one 50 ms later. The rover executes a command only if (1) the tag is valid under the session key and (2) the counter is larger
than the last one accepted.</p>

<h2>18.3 Driving the motors: PWM and the H-bridge</h2>
{fig(pwm, 'Figure 18.2 – Pulse-width modulation: the motor sees the average voltage.')}
<p>A digital pin is either on or off. To run a motor at partial speed, switch it on and off fast (e.g. 20 kHz, above hearing): the motor's inertia and
inductance average it. With duty cycle D (fraction of time on) and battery voltage V, the average is D·V. E.g. a 7.4 V battery at 60% duty gives about 4.4 V.
In hardware PWM is a counter and a comparator: at 100 MHz, a 20 kHz period is 5,000 counts; the output is high while counter &lt; D × 5,000.</p>
<p>An <b>H-bridge</b> (four switches around the motor) reverses the current to reverse direction. TB6612FNG truth table per channel:</p>
{table(['IN1', 'IN2', 'PWM', 'Motor'], [['1', '0', 'pulses', 'forward at duty D'], ['0', '1', 'pulses', 'reverse at duty D'],
                                         ['1', '1', 'x', 'short brake'], ['0', '0', 'x', 'stop (coast)']], 'narrow')}
<p><b>Servos</b> (SG90) are positioned by a pulse every 20 ms whose width sets the angle: about 1 ms → one end, 1.5 ms → centre, 2 ms → the other end
(exact limits vary per servo). At 100 MHz: 1.5 ms = 150,000 clocks in a 2,000,000-clock period.</p>

<h2>18.4 The failsafe</h2>
<p>A counter is reset to 0 by every valid command and counts clock cycles otherwise. When it reaches 50,000,000 (500 ms at 100 MHz), the motors are stopped.
Since commands arrive every 50 ms, about ten consecutive commands must be lost or rejected before the rover stops. After 2 s without a valid command the rover also
restarts the session handshake.</p>
{key('Jamming can\'t be prevented by any radio design. The failsafe makes it <i>safe</i>: losing the link stops the rover within half a second.')}
"""
    return lec(18, 'The radio link, commands, motors and failsafe',
               'SPI, PWM, H-bridges, servo pulses and the 500 ms stop rule.', body)


# =====================================================================
def l19():
    body = f"""
<p>Project brief §13 (proposed 2026-12-14, <b>not yet adopted</b>; needs the supervisor's agreement) replaces the base FPGA with a laptop to get smoother
video over a short range.</p>
{table(['', 'Main design (§1–12)', 'Single board design (§13)'],
       [['Base', 'Basys 3 FPGA + ESP32-S3 + VGA monitor', 'Laptop with built-in Wi-Fi, Python app'],
        ['Rover', 'Cmod A7-35T + ESP32-S3 (station)', 'Same, ESP32-S3 as WPA3 access point'],
        ['Video', '8 fps target (7–10), 16 gray levels on VGA', '30 fps target, full 8-bit on screen'],
        ['Packet', '2 lines, 680 B, 960 packets/s, ~5.2 Mbit/s', '4 lines, 1,320 B, 1,800 packets/s, ~19 Mbit/s'],
        ['SPI clock', '20 MHz', '33.3 MHz (100 ÷ 3)'],
        ['Crypto on the base', 'Hardware (FPGA)', 'Software (Python <code>cryptography</code>)'],
        ['Base nonces', 'FPGA TRNG + health tests', '<code>os.urandom</code>'],
        ['Second chip for PUF tests', 'Basys 3 not usable (different role)', 'Needs a second Cmod A7']])}
<h2>19.1 Packet arithmetic at 30 fps</h2>
<p>A 1,320 B packet = 18 header + 6 inner header + 1,280 pixels (4 lines × 320) + 16 tag. 240 lines / 4 = 60 packets per frame; × 30 fps = 1,800 packets/s
→ one every 556 µs → 1,800 × 1,320 × 8 = 19 Mbit/s. GCM per packet: 2 AAD blocks + 81 data blocks + 1 length block = 84 GHASH blocks, ≈ 12,000 cycles = 120 µs,
about 22% of a slot. Over UDP/IP: 1,320 + 28 = 1,348 B, under the 1,500 B Wi-Fi MTU, so no fragmentation.</p>
<p>Main risk: the ESP32-S3 must receive 19 Mbit/s on SPI and send 1,800 datagrams/s at once — tested first in Phase 3. Fallbacks: 4-bit pixels (~10 Mbit/s), lower fps, 160×120.</p>
<h2>19.2 What changes for security</h2>
{vuln('The base is now a general-purpose computer. Malware, theft or another user can take K from disk, RAM, swap or backups; with K and recorded HELLOs every past session can be decrypted (no forward secrecy); malware can drive the rover; plaintext video is in RAM. '
      'Mitigations required: dedicated laptop, full-disk encryption, K encrypted at rest and loaded only while the app runs, swap/hibernation off. The "inline FPGA crypto" claim then covers the rover only.', 'New threat: base laptop compromise')}
"""
    return lec(19, 'The single board alternative', 'One FPGA, a laptop as the base, 30 fps.', body)


# =====================================================================
def l20():
    S = {'D': '<span class="st d">Defended</span>', 'P': '<span class="st p">Partial</span>',
         'L': '<span class="st l">Known limitation</span>', 'G': '<span class="st g">Gap (fixable)</span>'}
    rows_a = [
        ['Eavesdropping: record Wi-Fi, rebuild video', 'D', 'AES-128-GCM under K<sub>s</sub>; ESP32 and Wi-Fi only see ciphertext; WPA3 extra'],
        ['Traffic analysis: sizes, timing, headers', 'D', 'Fixed sizes, constant rate, encrypted type/flags, padding. Still visible: transmitter, direction, HELLO timing, retransmissions'],
        ['Command forgery', 'D', 'No valid 128-bit tag without K<sub>s</sub>; forgery chance ≤ m/2<sup>128</sup>'],
        ['Replay within a session', 'D', 'Strictly increasing counter'],
        ['Replay after reboot', 'D', 'New K<sub>s</sub> from fresh nonces of both sides'],
        ['Fake HELLO / man-in-the-middle at setup', 'D', 'GMAC under K; base reply bound to N<sub>rover</sub>'],
        ['Replay of an old rover HELLO', 'D', 'Base keeps live session; pending one never confirmed, expires'],
        ['Bit-flipping / truncation', 'D', 'Full tag over header and ciphertext; verify-then-use'],
        ['HELLO_REQ flooding', 'G', 'Unauthenticated; rate-limited to 1/s but each restarts the session. Fix: ignore while valid commands arrive'],
        ['Delaying (not replaying) commands', 'G', 'Counter is still "new"; limited to ~0.5 s effect within ~2 s. Document; full fix needs a freshness value'],
        ['Jamming', 'L', 'Unavoidable; failsafe stops motors in 500 ms'],
        ['Wi-Fi deauthentication', 'P', 'WPA3 requires Protected Management Frames; a WPA2 fallback without PMF would not. Set PMF = required'],
        ['Rogue access point', 'D', 'End-to-end crypto: can only drop traffic'],
    ]
    rows_b = [
        ['Compromised ESP32 reads traffic', 'D', 'Only ciphertext'],
        ['Compromised ESP32 sends malformed data over SPI', 'P', 'Depacketizer must accept only exact sizes; add negative tests'],
        ['ESP32 firmware replaced over the air', 'G', 'Disable OTA, enable secure boot if possible'],
    ]
    rows_c = [
        ['Read the key from flash', 'D', 'K never stored; helper data is public by design'],
        ['Own-bitstream attack to read the PUF', 'L', 'Option B decision; Option A (eFUSE AES + CFG_AES_Only) would stop it'],
        ['JTAG readback of running FPGA (registers holding K, K<sub>s</sub>)', 'G', 'Set BITSTREAM.READBACK.SECURITY — free'],
        ['Power / EM analysis of AES', 'L', 'Unmasked iterative core; out of scope'],
        ['Fault injection (clock, voltage, laser)', 'L', 'Out of scope'],
        ['Helper-data manipulation', 'L', 'Unauthenticated helper data; out of scope'],
        ['Attack the TRNG (cold, injection locking)', 'P', 'SP 800-90B health tests block output on gross failure; conditioning absorbs moderate loss'],
    ]
    rows_d = [
        ['Record now, steal K later', 'L', 'No forward secrecy: nonces in clear, K<sub>s</sub> = AES<sub>K</sub>(N<sub>r</sub>‖N<sub>b</sub>). Diffie–Hellman would fix (future work)'],
        ['Base compromise', 'L', 'K stored at base; much worse with a laptop base (Lecture 19)'],
        ['Brute force K or K<sub>s</sub>', 'D', '2<sup>128</sup> — provided the PUF delivers ≥ 128 bits after leakage (not yet: Phase-0 parameters give 24)'],
        ['Nonce / IV reuse', 'D', 'Counter IVs, direction byte, new key per session, simulation monitor'],
    ]

    def t(rows):
        return table(['Attack', 'Status', 'Why'], [[a, S[s], w] for a, s, w in rows], 'attack')
    body = f"""
<p>This lecture collects every attack discussed so far, sorted by what the attacker has: a radio, control of the untrusted ESP32, the captured rover,
or time. <b>Defended</b> = the design stops it. <b>Partial</b> = depends on a detail still to be done. <b>Known limitation</b> = accepted and stated in the thesis.
<b>Gap</b> = a weakness not yet in the brief, with a cheap fix.</p>
<h2>20.1 Attacker with a radio (in Wi-Fi range)</h2>{t(rows_a)}
<h2>20.2 Attacker controlling an ESP32</h2>{t(rows_b)}
<h2>20.3 Attacker holding the captured rover</h2>{t(rows_c)}
<h2>20.4 Long-term and key attacks</h2>{t(rows_d)}
<h2>20.5 How to think like an attacker</h2>
<ol><li><b>Go around the crypto, not through it.</b> Nobody breaks AES; they find a reused nonce, a stored key, an unchecked input, a debug port.</li>
<li><b>Look at every interface.</b> Radio, SPI, JTAG, UART, flash, power pins, temperature. Each one is a door.</li>
<li><b>Ask "what if it fails?"</b> Dead TRNG, noisy PUF, lost link. Good designs fail <i>safe</i>: no nonce → no session; bad PUF → no key; no commands → motors stop.</li>
<li><b>Write the limitations down.</b> An honest list of what is out of scope is part of a security design.</li></ol>
"""
    return lec(20, 'Attack catalogue', 'Every attack in one place, and where the design stands.', body)


# =====================================================================
def l21():
    body = f"""
<h2>21.1 How a self-checking testbench works</h2>
<p>A testbench (<code>tb/tb_&lt;module&gt;.sv</code>) is a SystemVerilog program, not hardware. It creates a 100 MHz clock, instantiates the module,
drives inputs, compares every output with the expected value and stops with <code>$fatal</code> on the first mismatch. It ends by printing
<code>TEST PASSED</code>. The scripts count a run as passed only if that line appears and no error does.</p>
<h2>21.2 Where expected values come from</h2>
<ul>
<li><b>Official vectors:</b> FIPS-197 for AES; McGrew–Viega test cases 1–4 for GCM (checked against a library before use).</li>
<li><b>Python golden model</b> (<code>model/</code>): the <code>cryptography</code> library, an independent implementation, generates hundreds of random vectors into files that the testbenches read.</li>
<li><b>Wycheproof:</b> Google/C2SP's collection of tricky edge cases, including invalid ones that must be rejected (67 used, 27 invalid).</li>
<li><b>Planted bugs:</b> deliberately breaking one term of MixColumns or one bit of the GHASH constant must make the tests fail — this proves the tests can catch bugs.</li>
<li><b>Assertions:</b> the IV-reuse monitor watches every GCM encryption in every test and stops the simulation if a (key, IV) pair repeats.</li>
</ul>
<h2>21.3 Phase 0 results (all passing)</h2>
{table(['Module', 'What was verified', 'LUTs', 'BRAM', 'Slack @100 MHz'],
       [['aes128_core', 'FIPS-197, SP 800-38A, 32 random, timing, reset mid-block', '1,284', '0', '+3.4 ns'],
        ['ghash', 'vs Python model', '269', '0', '+4.1 ns'],
        ['aes_gcm', 'TC 1–4, 349 random, 67 Wycheproof, 87 tampered (all rejected), stalls', '2,363', '0', '+1.5 ns'],
        ['motion_detect', 'static/noise/moving block/tiny change/motors on', '192', '19', '+3.0 ns'],
        ['puf_keygen', 'enroll, 6 power-ups same key, other chip different, biased chip stable', '5,083', '0', '+3.2 ns'],
        ['ro_trng + trng_health', 'no false alarms in 200k samples; trips on stuck/biased input', '56', '0', '+5.0 ns'],
        ['session_kdf + hello_fsm', 'same K<sub>s</sub> both sides; forged/replayed HELLO rejected; reboots recover', '1,743', '0', '+2.3 ns']])}
<p>Rover total so far ≈ 8,150 LUTs (39%) and 19 BRAM36 of 50, before camera, SPI, packetizer, SRAM controller and PWM (~1,000–1,600 LUTs more).</p>
<h2>21.4 What comes next</h2>
{table(['Phase', 'Work', 'Acceptance test'],
       [['1', 'Camera → VGA on the Basys 3', 'Live grayscale image'],
        ['2', 'AES-GCM inline in the camera pipeline', 'Encrypted frame looks like noise; loopback decrypt restores it; bad tags never reach the frame buffer'],
        ['3', 'SPI + ESP32-S3 + HELLO + constant-rate packetizer', 'Live video; Wireshark shows identical size and rate with and without motion'],
        ['4', 'PUF + TRNG on hardware, enrollment bitstream', 'Same key over 20 power cycles; different key on another board; TRNG health tests pass'],
        ['5', 'Chassis, encrypted commands, failsafe', 'Forged/replayed commands ignored; motors stop within 500 ms'],
        ['6', 'Benchmarks and security tests', 'All documented']])}
<p>Commands to rerun everything are in <code>docs/how_to_test.md</code> (<code>scripts\\run_all.bat</code>). The interactive page <code>docs/hardware-explorer.html</code>
shows every block with live demos and links to the Verilog.</p>
"""
    return lec(21, 'How we know it works', 'Testbenches, golden models, results and the road ahead.', body)


# =====================================================================
def l22():
    g = [['AAD', 'Additional authenticated data: protected by the tag but not encrypted (our packet header)'],
         ['AEAD', 'Authenticated encryption with associated data (e.g. GCM)'],
         ['AES', 'Advanced Encryption Standard, a 128-bit block cipher'],
         ['ASIC', 'Application-specific integrated circuit: a custom chip'],
         ['Bitstream', 'The file that configures an FPGA'],
         ['Block RAM (BRAM)', '36 Kbit memory block inside the FPGA'],
         ['CDC', 'Clock-domain crossing: a signal passing between unrelated clocks'],
         ['CTR', 'Counter mode: encrypt a counter, XOR with the data'],
         ['DPA / CPA', 'Differential / correlation power analysis: key extraction from power traces'],
         ['eFUSE', 'One-time-programmable fuse bits inside the FPGA'],
         ['FF', 'Flip-flop: 1-bit memory updated on a clock edge'],
         ['FIFO', 'First-in first-out buffer'],
         ['FSM', 'Finite state machine'],
         ['Fuzzy extractor', 'Turns a noisy secret (PUF response) into a stable key using public helper data'],
         ['GCM', 'Galois/Counter Mode: CTR encryption + GHASH authentication'],
         ['GF(2<sup>n</sup>)', 'Finite field with 2<sup>n</sup> elements; add = XOR'],
         ['GHASH', 'Polynomial hash over GF(2<sup>128</sup>) used for the GCM tag'],
         ['GMAC', 'GCM with no plaintext: a MAC over the AAD only'],
         ['Helper data', 'Public data that lets the PUF correct its errors'],
         ['IV / nonce', 'Number used once per encryption under a key'],
         ['JTAG', 'Debug/programming port of the FPGA'],
         ['K, K<sub>s</sub>', 'Long-term key (from the PUF) and per-boot session key'],
         ['KDF', 'Key derivation function'],
         ['LUT', 'Look-up table: the FPGA\'s basic logic cell (any 6-input function)'],
         ['MAC', 'Message authentication code: a keyed checksum'],
         ['Min-entropy', '−log<sub>2</sub> of the probability of the most likely value: worst-case unpredictability'],
         ['MMCM / PLL', 'Clock synthesizers inside the FPGA'],
         ['PUF', 'Physically unclonable function: a chip fingerprint from manufacturing variation'],
         ['PWM', 'Pulse-width modulation'],
         ['RO', 'Ring oscillator'],
         ['SCCB', 'Camera configuration bus (I²C-like)'],
         ['SPI', 'Serial Peripheral Interface (4-wire bus)'],
         ['Tag', '16-byte GCM authenticator'],
         ['TRNG', 'True random number generator'],
         ['WNS / slack', 'Timing margin after place and route; positive = fast enough']]
    refs = ['NIST FIPS-197, <i>Advanced Encryption Standard (AES)</i>, 2001 (updated 2023).',
            'NIST SP 800-38D, <i>Recommendation for Block Cipher Modes: GCM and GMAC</i>, 2007.',
            'D. McGrew, J. Viega, <i>The Galois/Counter Mode of Operation (GCM)</i>, 2004 (test cases).',
            'NIST SP 800-38A, <i>Block Cipher Modes of Operation</i>, 2001 (CTR, ECB, CBC).',
            'NIST SP 800-90B, <i>Recommendation for the Entropy Sources Used for Random Bit Generation</i>, 2018.',
            'A. Joux, <i>Authentication failures in NIST version of GCM</i>, 2006 (the forbidden attack).',
            'N. Ferguson, <i>Authentication weaknesses in GCM</i>, 2005 (short tags).',
            'A. Bogdanov, D. Khovratovich, C. Rechberger, <i>Biclique Cryptanalysis of the Full AES</i>, ASIACRYPT 2011.',
            'P. Kocher, J. Jaffe, B. Jun, <i>Differential Power Analysis</i>, CRYPTO 1999.',
            'D. J. Bernstein, <i>Cache-timing attacks on AES</i>, 2005.',
            'G. E. Suh, S. Devadas, <i>Physical Unclonable Functions for Device Authentication and Secret Key Generation</i>, DAC 2007.',
            'A. Maiti, P. Schaumont, <i>Improving the quality of a Physical Unclonable Function using configurable Ring Oscillators</i>, FPL 2009.',
            'Y. Dodis, L. Reyzin, A. Smith, <i>Fuzzy Extractors</i>, EUROCRYPT 2004.',
            'P. Koeberl, J. Li, A. Rajan, W. Wu, <i>Entropy loss in PUF-based key generation schemes: the repetition code pitfall</i>, HOST 2014.',
            'J. Delvaux, I. Verbauwhede, <i>Attacking PUF-based pattern matching key generators via helper data manipulation</i>, CT-RSA 2014.',
            'AMD/Xilinx DS180 <i>7 Series FPGAs Overview</i>; UG474 <i>CLB</i>; UG473 <i>Memory Resources</i>; UG472 <i>Clocking</i>; UG470 <i>Configuration</i> (bitstream encryption, readback).',
            'Digilent reference manuals: <i>Cmod A7</i> and <i>Basys 3</i>.']
    body = f"""
<h2>22.1 Glossary</h2>
{table(['Term', 'Meaning'], g, 'small')}
<h2>22.2 Further reading</h2>
<ol class="refs">{''.join(f'<li>{r}</li>' for r in refs)}</ol>
<h2>22.3 Where things are in the repository</h2>
{table(['Folder', 'Content'],
       [['rtl/common', 'aes_sbox, aes128_core, ghash, aes_gcm, ro_cell, ro_trng, trng_health, session_kdf, hello_fsm'],
        ['rtl/rover', 'motion_detect, ro_puf, puf_debias, fuzzy_extractor, puf_hash, puf_keygen'],
        ['tb', 'one self-checking testbench per module, plus helpers (IV monitor, RO model)'],
        ['model', 'Python golden models and vector generators'],
        ['scripts', 'run.bat, run_all.bat, sim.tcl, synth.tcl'],
        ['docs', 'code_guide (line-by-line walkthrough), progress, utilization, puf_entropy, trng, session_protocol, how_to_test, hardware-explorer.html']])}
"""
    return lec(22, 'Glossary and further reading', 'Terms, references and a map of the repository.', body)


LECTURES = [l16, l17, l18, l19, l20, l21, l22]
