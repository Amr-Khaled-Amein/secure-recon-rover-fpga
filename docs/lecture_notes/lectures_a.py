"""Lectures 1-5: the project, digital logic, the FPGA, the design flow, the hardware."""
from html_kit import *


def lec(n, title, sub, body):
    return (f'<section class="lecture" id="lec{n}"><div class="kicker">LECTURE {n}</div>'
            f'<h1>{title}</h1><p class="lead">{sub}</p>{body}</section>')


# =====================================================================
def l1():
    sysfig = svg(
        760, 330,
        text(150, 20, 'ROVER  (Cmod A7-35T FPGA)', 13, bold=True),
        text(610, 20, 'BASE  (Basys 3 FPGA)', 13, bold=True),
        line(380, 30, 380, 320, '#999', 1, dash=True),
        text(380, 325, 'Wi-Fi (untrusted)', 11, color='#777'),
        rect(10, 40, 80, 40, 'Camera\nOV7670', 'y', 11),
        rect(105, 40, 75, 40, 'Motion\ndetect', 'b', 11),
        rect(195, 40, 70, 40, 'AES-GCM\nencrypt', 'r', 11, bold=True),
        rect(280, 40, 65, 40, 'ESP32-S3', 'k', 11),
        arrow(90, 60, 105, 60), arrow(180, 60, 195, 60), arrow(265, 60, 280, 60),
        arrow(345, 60, 415, 60, 'ciphertext', '#b00', ly=52),
        rect(415, 40, 65, 40, 'ESP32-S3', 'k', 11),
        rect(495, 40, 70, 40, 'AES-GCM\ndecrypt', 'r', 11, bold=True),
        rect(580, 40, 70, 40, 'Tag OK?\nbuffer', 'g', 11),
        rect(665, 40, 85, 40, 'VGA\nmonitor', 'y', 11),
        arrow(480, 60, 495, 60), arrow(565, 60, 580, 60), arrow(650, 60, 665, 60),
        rect(10, 130, 80, 40, 'Motors\nservos', 'y', 11),
        rect(105, 130, 75, 40, 'Failsafe\n500 ms', 'b', 11),
        rect(195, 130, 70, 40, 'AES-GCM\nverify', 'r', 11, bold=True),
        rect(280, 130, 65, 40, 'ESP32-S3', 'k', 11),
        arrow(105, 150, 90, 150), arrow(195, 150, 180, 150), arrow(280, 150, 265, 150),
        arrow(415, 150, 345, 150, 'commands', '#b00', ly=142),
        rect(415, 130, 65, 40, 'ESP32-S3', 'k', 11),
        rect(495, 130, 70, 40, 'AES-GCM\nencrypt', 'r', 11, bold=True),
        rect(580, 130, 170, 40, 'Buttons (every 50 ms)', 'y', 11),
        arrow(495, 150, 480, 150), arrow(580, 150, 565, 150),
        rect(10, 220, 120, 44, 'Ring-oscillator\nPUF', 'p', 11),
        rect(150, 220, 100, 44, 'Fuzzy extractor\n+ hash', 'p', 11),
        rect(270, 220, 80, 44, 'Key K\n(never stored)', 'g', 11, bold=True),
        arrow(130, 242, 150, 242), arrow(250, 242, 270, 242),
        rect(600, 220, 150, 44, 'Key K\n(copied once, in the lab)', 'g', 11, bold=True),
        rect(10, 280, 120, 34, 'TRNG  -> N_rover', 'o', 11),
        rect(600, 280, 150, 34, 'TRNG  -> N_base', 'o', 11),
        arrow(130, 297, 600, 297, 'HELLO exchange  ->  both compute K_s = AES_K(N_rover || N_base)', '#333', ly=290),
    )
    threats = table(
        ['Threat', 'What protects against it', 'Lecture'],
        [['Someone listens to the radio', 'AES-128-GCM encryption of all video', '7–10'],
         ['Someone sends fake commands / hijacks the rover', 'GCM tag on every command + replay counter', '10, 11'],
         ['Someone replays recorded traffic after a reboot', 'Fresh session key from random nonces each boot', '12'],
         ['Someone fakes the session set-up', 'HELLO messages authenticated under K', '12'],
         ['Rover captured, attacker looks for the key', 'Key made by a PUF from the chip itself, never stored', '14'],
         ['Rover captured, attacker loads own FPGA design', 'Known limitation (Option B)', '15'],
         ['Rover software hacked', 'No CPU on the rover ever sees plaintext; crypto is hardware', '3, 10'],
         ['Radio link lost', 'Motors stop after ~500 ms without a valid command', '18'],
         ['Traffic analysis (sizes, timing)', 'All packets same size, constant rate, encrypted padding', '11']])
    body = f"""
<p>Imagine a small robot car that drives into a building and sends live video back to an operator.
Anyone with a radio receiver nearby could watch the video, send their own steering commands, or
grab the robot and try to pull the secret key out of it. This project builds a rover where none of
that works. The protection is not written as software on a processor: it is built as
<b>digital circuits</b> inside an <b>FPGA</b>, a chip whose circuits we can design ourselves.</p>

<h2>1.1 The goal in one sentence</h2>
<p><i>A rover streams live video from places where it might be intercepted, hijacked or captured.
Nobody can watch the feed, take control of the rover, or extract its keys.</i></p>

<h2>1.2 The system at a glance</h2>
{fig(sysfig, 'Figure 1.1 – The main design: two FPGA boards linked by two ESP32-S3 Wi-Fi modules. Red blocks are the cryptography.')}
<p>Follow the video from left to right:</p>
<ol>
<li>The <b>camera</b> (OV7670) produces pixels. We use 320×240 pixels, 8-bit grayscale.</li>
<li>The <b>motion detector</b> compares each frame with the previous one and sets a "motion" flag.</li>
<li><b>AES-GCM</b> encrypts each chunk of 2 image lines and adds a 16-byte <i>tag</i>, a cryptographic
checksum that proves nobody changed the data.</li>
<li>The <b>ESP32-S3</b> modules carry the encrypted bytes over Wi-Fi. They are treated as
<b>untrusted</b>: even if someone hacks them, they only ever saw ciphertext.</li>
<li>The base FPGA checks the tag, decrypts, and only then shows the image on a VGA monitor.</li>
</ol>
<p>Commands go the other way: the base reads its buttons every 50 ms, encrypts the state and sends
it. The rover executes a command only if its tag is correct and it is newer than the last one.</p>

<h2>1.3 Where the key comes from</h2>
<p>Encryption is only as safe as its key. The rover's long-term key <b>K</b> is not stored anywhere.
At each power-up it is <b>re-created</b> from tiny manufacturing differences in the chip itself, using a
<b>Physically Unclonable Function (PUF)</b>. At every boot, the two boards also pick fresh random numbers
and derive a new <b>session key K<sub>s</sub></b>, so recordings from yesterday are useless today.</p>

<h2>1.4 The threat model</h2>
<p>Security engineering starts by writing down <i>who</i> the attacker is and <i>what</i> they can do.
Every feature in this project exists to stop one row of this table:</p>
{threats}
<p><b>Out of scope</b> (stated honestly in the thesis): radio jamming, finding where the transmitter is,
seeing <i>when</i> a session starts, power/EM side-channel and fault attacks on a captured board,
manipulation of the PUF helper data, and an attacker loading their own FPGA design on a captured rover.</p>

{key('Security is a chain. AES itself is practically unbreakable, so real attacks go after the weak links: '
     'a reused nonce, a stored key, a bug, the power line, the radio timing. Most of these lectures explain '
     'one link, the maths behind it, and what still attacks it.')}

<h2>1.5 How these notes are organised</h2>
{table(['Part', 'Lectures', 'Content'],
       [['I. Foundations', '2–5', 'Bits and logic, what an FPGA is, how a design becomes a chip configuration, the real chips on the boards'],
        ['II. Cryptography', '6–10', 'Finite fields, AES, block-cipher modes, GHASH, GCM — all with worked numbers'],
        ['III. Our protocol', '11–13', 'Packet format, nonces and replay protection, session setup, random numbers'],
        ['IV. Keys from silicon', '14–15', 'The PUF, error correction, bitstream security'],
        ['V. The rest of the rover', '16–19', 'Motion detection, camera and VGA, SPI link, motors and failsafe, single-board variant'],
        ['VI. Putting it together', '20–22', 'Attack catalogue, how we test, glossary']])}
<p>Every arithmetic step in the crypto lectures uses real numbers from the official test vectors
(FIPS-197 for AES, McGrew &amp; Viega for GCM). They were recomputed by a small program and checked against the
published results, so you can redo every example with pen and paper.</p>
"""
    return lec(1, 'The project: a secure reconnaissance rover',
               'What we are building, why, and what it must resist.', body)


# =====================================================================
def l2():
    xor_t = table(['A', 'B', 'A AND B', 'A OR B', 'A XOR B', 'NOT A'],
                  [['0', '0', '0', '0', '0', '1'], ['0', '1', '0', '1', '1', '1'],
                   ['1', '0', '0', '1', '1', '0'], ['1', '1', '1', '1', '0', '0']], 'narrow')
    hexrow = table(['Decimal'] + [str(i) for i in range(16)],
                   [['Binary'] + [format(i, '04b') for i in range(16)],
                    ['Hex'] + [format(i, 'X') for i in range(16)]], 'tiny')
    p = 0x57
    k = 0xA3
    gates = svg(
        700, 110,
        # AND
        '<path d="M20,20 h30 a25,25 0 0 1 0,50 h-30 z" fill="#dbe8f7" stroke="#333"/>',
        line(0, 32, 20, 32), line(0, 58, 20, 58), line(75, 45, 95, 45),
        text(48, 95, 'AND', 12, bold=True),
        # OR
        '<path d="M150,20 q20,25 0,50 q45,0 60,-25 q-15,-25 -60,-25 z" fill="#dbe8f7" stroke="#333"/>',
        line(130, 32, 156, 32), line(130, 58, 156, 58), line(210, 45, 230, 45),
        text(180, 95, 'OR', 12, bold=True),
        # XOR
        '<path d="M290,20 q20,25 0,50 q45,0 60,-25 q-15,-25 -60,-25 z" fill="#fbf0c9" stroke="#333"/>',
        '<path d="M282,20 q20,25 0,50" fill="none" stroke="#333"/>',
        line(265, 32, 292, 32), line(265, 58, 292, 58), line(350, 45, 370, 45),
        text(318, 95, 'XOR (⊕)', 12, bold=True),
        # NOT
        '<path d="M430,22 l40,23 l-40,23 z" fill="#dbe8f7" stroke="#333"/>',
        circle(474, 45, 4), line(410, 45, 430, 45), line(478, 45, 498, 45),
        text(452, 95, 'NOT', 12, bold=True),
        # DFF
        rect(560, 15, 70, 60, 'D    Q\n\n', 'g', 12),
        '<path d="M560,62 l8,6 l-8,6" fill="none" stroke="#333"/>',
        line(535, 30, 560, 30), line(630, 30, 655, 30), line(535, 68, 560, 68),
        text(530, 72, 'clk', 11, anchor='end'), text(595, 95, 'D flip-flop', 12, bold=True),
    )
    ffwave = svg(
        640, 130,
        wave(70, 10, '0101010101010101', 35, 14, '#555', 'clk'),
        wave(70, 50, '0011111111000000', 35, 14, '#b05000', 'D'),
        wave(70, 90, '0001111111100000', 35, 14, '#1a56a6', 'Q'),
        *[line(70 + 35 * i, 5, 70 + 35 * i, 125, '#bbb', 0.8, True) for i in range(1, 16, 2)],
    )
    body = f"""
<p>An FPGA is a chip full of switches that we wire up to form circuits. Before we can talk about it,
we need the language of digital circuits: bits, a few logic gates, and memory elements called flip-flops.
If you already know this, skim to Lecture 3.</p>

<h2>2.1 Bits, bytes and hexadecimal</h2>
<p>A <b>bit</b> is 0 or 1: in a circuit, a wire at 0 V or at 3.3 V (on our boards, logic runs at 3.3 V
outside the chip and 1.0 V inside). Eight bits form a <b>byte</b>. A byte can hold 2<sup>8</sup> = 256 values,
0 to 255. Writing 8 binary digits is tiring, so we write bytes in <b>hexadecimal</b> (base 16), where each
group of 4 bits is one hex digit:</p>
{hexrow}
<p>Example: the byte <code>0101 0111</code> = <code>0x57</code> = 5·16 + 7 = 87. In these notes, hex
values are written either with <code>0x</code> or, in crypto, in braces like {{57}}. A 128-bit AES block is
16 bytes = 32 hex digits, e.g. <code>00112233445566778899aabbccddeeff</code>.</p>
<p><b>Bit numbering:</b> in a byte, bit 7 is the leftmost (most significant, worth 128) and bit 0 the
rightmost (worth 1). In Verilog a 128-bit signal is written <code>[127:0]</code>; in this project bit 127 is the
first bit of byte 0, so test vectors can be pasted exactly as the standards print them.</p>

<h2>2.2 Logic gates</h2>
{fig(gates, 'Figure 2.1 – The basic gates and a D flip-flop.')}
{xor_t}
<p><b>XOR</b> ("exclusive or", written ⊕) is the most important operation in this whole project.
It outputs 1 when its inputs differ. Applied to bytes, it works bit by bit:</p>
<pre>  {bits(p)}   (0x57)
⊕ {bits(k)}   (0xA3)
= {bits(p ^ k)}   (0x{p ^ k:02X})</pre>
<p>Three properties make XOR the backbone of encryption:</p>
<ul>
<li><b>Self-inverse:</b> (P ⊕ K) ⊕ K = P. XOR the key in to encrypt, XOR it in again to decrypt:
0x{p ^ k:02X} ⊕ 0xA3 = 0x57.</li>
<li><b>Perfect hiding:</b> if K is uniformly random and secret, P ⊕ K is uniformly random too: every
ciphertext is equally likely, whatever P was. This is the "one-time pad".</li>
<li><b>It is addition without carries.</b> 1 ⊕ 1 = 0, just as 1 + 1 = 2 = 0 (mod 2). This is why, in
Lecture 6, XOR becomes "addition" in a finite field.</li>
</ul>

<h2>2.3 Combinational logic</h2>
<p>A circuit made only of gates is <b>combinational</b>: its output depends only on its inputs right now.
Any truth table can be built this way. Example: a 3-input <b>majority</b> gate outputs 1 when at least two
inputs are 1. We use this exact function to vote on noisy PUF bits (Lecture 14).</p>
{table(['a', 'b', 'c', 'majority'], [[str(i >> 2 & 1), str(i >> 1 & 1), str(i & 1), str(int(bin(i).count('1') >= 2))] for i in range(8)], 'narrow')}
<p>As a formula: maj = (a AND b) OR (a AND c) OR (b AND c). Signals take time to travel through gates
(around 0.1–0.5 ns per stage in our chip). The longest such chain decides how fast the circuit can run (Lecture 4).</p>

<h2>2.4 Memory: the flip-flop and the clock</h2>
<p>To remember anything, a circuit needs <b>state</b>. The basic memory element is the <b>D flip-flop</b>:
on each <b>rising edge</b> of the clock signal, it copies its input D to its output Q, and holds Q until the
next edge. A <b>clock</b> is a square wave; ours ticks 100 million times per second (100 MHz, so one tick every
10 ns).</p>
{fig(ffwave, 'Figure 2.2 – Q follows D only at rising clock edges (dashed lines). Between edges Q is frozen.')}
<p>A group of flip-flops is a <b>register</b>. The AES core, for example, keeps the 128-bit "state" in 128
flip-flops; on each clock edge it replaces the state with the result of one AES round.</p>
<p><b>Sequential logic</b> = combinational logic + flip-flops + a clock. Everything in this project is built
this way: on every clock tick, every register in the chip updates at once, using values computed by gates
from the previous tick.</p>

<h2>2.5 State machines</h2>
<p>A <b>finite state machine (FSM)</b> is a register holding "which step am I on" plus logic deciding the
next step. For example, the session-setup block on the rover goes through steps such as
<i>get random number → compute HELLO tag → send HELLO → wait for reply → check reply → derive key →
session running</i>. In hardware each step is one value of a small state register, and the transitions are
gates. Most modules in this project are FSMs.</p>

{key('A processor runs one instruction after another. Hardware does everything at once: every gate is always '
     'computing, every flip-flop updates on every clock edge. Designing an FPGA means describing these parallel '
     'circuits, not writing a program.')}
"""
    return lec(2, 'Bits, logic gates and flip-flops',
               'The vocabulary of digital hardware, from a single wire to a state machine.', body)


# =====================================================================
def l3():
    lut = svg(
        700, 220,
        rect(20, 20, 150, 180, '', 'w', rx=4),
        text(95, 40, '64-bit memory', 12, bold=True),
        *[text(40 + 16 * (i % 8), 62 + 18 * (i // 8), str((0xE8 >> (i % 8)) & 1 if i < 8 else 0), 11)
          for i in range(64)],
        rect(200, 70, 60, 80, 'MUX\n64:1', 'y', 12),
        arrow(170, 110, 200, 110),
        line(230, 150, 230, 185), text(230, 200, 'inputs I0..I5 select one bit', 11),
        arrow(260, 110, 300, 110, 'out', ly=104),
        text(500, 40, 'Example: 3-input majority in a LUT', 12, bold=True),
        text(500, 62, 'I2 I1 I0 = 000 → bit0 = 0', 11),
        text(500, 80, '011 → bit3 = 1', 11),
        text(500, 98, '101 → bit5 = 1', 11),
        text(500, 116, '110 → bit6 = 1', 11),
        text(500, 134, '111 → bit7 = 1', 11),
        text(500, 160, 'contents (bits 7..0) = 1110 1000 = 0xE8', 11, bold=True),
        text(500, 180, 'Any 6-input function = just different contents', 11, italic=True),
    )
    fabric = svg(
        720, 300,
        *[rect(20 + 70 * c, 20 + 55 * r, 55, 40, 'CLB', 'b', 10) for r in range(5) for c in range(6) if not (c == 2)],
        *[rect(160, 20 + 110 * r, 55, 95, 'BRAM\n36 Kb', 'g', 10) for r in range(2)],
        rect(160, 240, 55, 40, 'DSP', 'o', 10),
        rect(450, 20, 110, 60, 'MMCM\n(clock\nsynthesis)', 'p', 10),
        rect(450, 100, 110, 50, 'IOB + ODDR\n(pins)', 'y', 10),
        rect(450, 170, 110, 50, 'Config logic\n(JTAG, eFUSE)', 'k', 10),
        rect(450, 240, 110, 40, 'XADC (temp,\nvoltage ADC)', 'r', 10),
        rect(590, 20, 120, 260, 'Programmable\nrouting\n(switch\nmatrices\neverywhere)', 'w', 11),
    )
    slice_ = svg(
        700, 200,
        rect(10, 10, 680, 180, '', '#f8f8f8', rx=8),
        text(350, 30, 'One SLICE (a CLB has two)', 13, bold=True),
        *[rect(40, 45 + 35 * i, 90, 28, f'LUT6 #{i + 1}', 'y', 11) for i in range(4)],
        *[rect(240, 45 + 35 * i, 60, 28, 'FF', 'g', 11) for i in range(4)],
        *[rect(320, 45 + 35 * i, 60, 28, 'FF', 'g', 11) for i in range(4)],
        *[arrow(130, 59 + 35 * i, 240, 59 + 35 * i) for i in range(4)],
        rect(160, 45, 50, 133, 'carry\nchain', 'o', 10),
        text(530, 70, '4 LUTs, 8 flip-flops,', 12),
        text(530, 90, 'a fast carry chain for adders,', 12),
        text(530, 110, 'multiplexers. Some slices', 12),
        text(530, 130, '(SLICEM) can also use their', 12),
        text(530, 150, 'LUTs as small RAMs or shift', 12),
        text(530, 170, 'registers ("distributed RAM").', 12),
    )
    res = table(['Resource (XC7A35T)', 'Amount', 'What it is', 'Used in our rover for'],
                [['LUT6', '20,800', '6-input look-up table = any 6-input logic function', 'All logic, AES S-boxes, ring oscillators'],
                 ['Flip-flop', '41,600', '1-bit register', 'AES state, counters, FSM states'],
                 ['Slice / CLB', '5,200 / 2,600', 'Group of 4 LUTs + 8 FFs / 2 slices', 'Placement unit for the PUF cells'],
                 ['Block RAM (BRAM36)', '50 × 36 Kbit = 1.8 Mbit (225 KB)', 'Dual-port memory block', 'Motion-detect frame buffer (19 blocks)'],
                 ['DSP48E1', '90', 'Hard 25×18 multiplier + adder', 'Not needed (AES/GHASH use XOR, not integer multiply)'],
                 ['CMT (MMCM + PLL)', '5', 'Clock synthesizer', '12 MHz → 100 MHz system clock, 24 MHz camera clock'],
                 ['User I/O pins', '106 in this package', 'Configurable 3.3 V pins', 'Camera, SPI, motors, SRAM'],
                 ['XADC', '1', '12-bit ADC with on-die temperature sensor', 'Measuring the PUF over temperature (test)'],
                 ['eFUSE / BBRAM', '256-bit key + control bits', 'One-time-programmable fuses', 'Option A bitstream encryption (not used on main boards)']])
    body = f"""
<p>A <b>Field-Programmable Gate Array</b> is a chip that contains thousands of small, identical logic
blocks and a huge network of programmable wires between them. Loading a configuration file (the
<b>bitstream</b>) sets every switch, and the chip <i>becomes</i> the circuit we designed. Load another
bitstream and it becomes a different circuit. Both of our boards carry the same FPGA: the
<b>Xilinx (AMD) Artix-7 XC7A35T</b>, in a 236-ball package (<code>xc7a35tcpg236-1</code>).</p>

<h2>3.1 FPGA vs processor vs ASIC</h2>
{table(['', 'Microcontroller / CPU', 'FPGA', 'ASIC (custom chip)'],
       [['How it works', 'Runs instructions one by one', 'Configured into parallel circuits', 'Circuits fixed at the factory'],
        ['Change design', 'Upload new software', 'Load a new bitstream (seconds)', 'Impossible (new chip, months, $$$)'],
        ['Speed for crypto', 'Slow-ish, one step at a time', 'Fast, many steps in parallel', 'Fastest'],
        ['Attack surface', 'OS, software bugs, plaintext in RAM', 'No software; only the configured circuit', 'Same as FPGA'],
        ['Why for us', '—', 'Inline crypto with no CPU seeing plaintext; ring oscillators for PUF/TRNG', 'Too expensive']])}

<h2>3.2 The look-up table (LUT): the universal logic block</h2>
<p>Inside an FPGA there are no AND or OR gates you can see. Instead, every piece of logic is a
<b>LUT6</b>: a tiny 64-bit memory whose address is 6 input signals. Since 6 inputs have 2<sup>6</sup> = 64 combinations,
writing the right 64 bits into the memory implements <i>any</i> function of 6 inputs. The "gates" are simply
the truth table, stored.</p>
{fig(lut, 'Figure 3.1 – A LUT is a memory plus a multiplexer. Here the first 8 bits implement the 3-input majority function from Lecture 2.')}
<p>For example, the majority function's truth table (outputs for inputs 111 down to 000) is 1,1,1,0,1,0,0,0 =
<code>0xE8</code>. Store <code>0xE8</code> in the LUT and it <i>is</i> a majority gate. Bigger functions use several
LUTs chained together. Our AES S-box (a function of 8 input bits → 8 output bits) needs about 32 LUTs per copy.</p>

<h2>3.3 Slices and CLBs</h2>
{fig(slice_, 'Figure 3.2 – A slice: 4 LUTs, 8 flip-flops and a carry chain.')}
<p>LUTs are grouped with flip-flops into <b>slices</b>; two slices form a <b>Configurable Logic Block (CLB)</b>.
The CLBs sit in a grid of columns, and the routing network connects any CLB to any other.</p>

<h2>3.4 The other building blocks</h2>
{fig(fabric, 'Figure 3.3 – Simplified floor plan: columns of CLBs, block RAM and DSP, plus clocking, I/O, configuration and ADC blocks.')}
<ul>
<li><b>Block RAM (BRAM):</b> dedicated memory blocks of 36 Kbit each (or two 18 Kbit halves). They are much denser
than building memory from LUTs. A 320×240 grayscale frame = 76,800 bytes = 614,400 bits needs ≈ 17 BRAMs in theory;
in practice we use 19 banks of 4,096 bytes (Lecture 16).</li>
<li><b>DSP slices:</b> hard multipliers for signal processing. AES and GCM use XOR-based arithmetic, so we don't need them.</li>
<li><b>Clock management (MMCM/PLL):</b> analogue circuits that multiply and divide clock frequencies. The Cmod A7 board
only has a 12 MHz crystal; the MMCM multiplies it by 50 to a 600 MHz internal oscillator (the "VCO") and divides
by 6 to get our 100 MHz system clock and by 25 for the camera's 24 MHz clock.</li>
<li><b>I/O blocks (IOB):</b> drive and read the pins. An <b>ODDR</b> (output double-data-rate register) is used to send a
clean clock out of the chip to the camera.</li>
<li><b>Configuration logic:</b> loads the bitstream at power-up from an external flash chip or from the USB/JTAG
port. It also holds the <b>eFUSE</b> bits used for bitstream encryption (Lecture 15) and can <i>read back</i> the
configuration — a security issue we discuss in Lecture 20.</li>
<li><b>XADC:</b> an on-chip analogue-to-digital converter with a temperature sensor, useful for testing the PUF hot and cold.</li>
</ul>
{res}

<h2>3.5 The FPGA is volatile: SRAM configuration</h2>
<p>The 7-series stores its configuration in <b>SRAM cells</b>, which forget everything when power is removed.
At every power-up, the configuration logic reads the bitstream (about 2.2 MB for this chip) from a flash memory chip
on the board, which takes a fraction of a second. Two security consequences follow:</p>
<ul>
<li>The bitstream sits in an external flash chip that anybody holding the board can read or replace.
That is why "attacker loads their own bitstream" is in the threat model (Lecture 15).</li>
<li>Our key is <b>not</b> in the bitstream. The PUF regenerates it from the silicon each time (Lecture 14).</li>
</ul>

<h2>3.6 Why ring oscillators work on an FPGA</h2>
<p>Normally a combinational loop (a gate output feeding back to its own input) is a design error. But an odd number
of inverters in a loop oscillates: the signal chases itself around the ring forever. Its frequency depends on
the exact delay of those particular LUTs and wires, which differ slightly from chip to chip and wobble randomly
from moment to moment. We use the <i>fixed</i> differences for the PUF (a fingerprint) and the <i>random wobble</i>
for the TRNG (random numbers). These are the only places in the design where loops are allowed.</p>

{key('An FPGA is a grid of identical LUT+flip-flop cells, memory blocks and clock generators, all connected by '
     'programmable wires. A bitstream sets every LUT\'s contents and every wire switch. The same physical chip '
     'is our crypto engine, our camera interface and our key generator, all running at the same time.')}
"""
    return lec(3, 'What is inside an FPGA',
               'LUTs, flip-flops, block RAM, clocks and pins — the physical blocks of the XC7A35T.', body)


# =====================================================================
def l4():
    timing = svg(
        700, 150,
        rect(20, 40, 70, 50, 'FF A', 'g'),
        rect(140, 30, 260, 70, 'combinational logic\n(e.g. one AES round: S-box, MixColumns, XOR)', 'y', 11),
        rect(450, 40, 70, 50, 'FF B', 'g'),
        arrow(90, 65, 140, 65), arrow(400, 65, 450, 65),
        text(270, 125, 'data must arrive at FF B before the next clock edge: delay < 10 ns (100 MHz)', 12),
        text(620, 55, 'slack = 10 ns − delay', 12, bold=True),
        text(620, 75, 'AES core: slack +3.4 ns', 12),
        text(620, 95, '→ max ≈ 151 MHz', 12),
    )
    flow = svg(
        720, 90,
        rect(5, 20, 105, 50, 'Verilog\n(.v files)', 'y', 11),
        rect(135, 20, 105, 50, 'Synthesis\n→ netlist', 'b', 11),
        rect(265, 20, 105, 50, 'Place\n(choose cells)', 'b', 11),
        rect(395, 20, 105, 50, 'Route\n(choose wires)', 'b', 11),
        rect(525, 20, 90, 50, 'Bitstream\n(.bit)', 'g', 11),
        rect(635, 20, 80, 50, 'FPGA /\nflash', 'p', 11),
        arrow(110, 45, 135, 45), arrow(240, 45, 265, 45), arrow(370, 45, 395, 45),
        arrow(500, 45, 525, 45), arrow(615, 45, 635, 45),
        text(325, 85, 'simulation (XSim) checks the Verilog against expected values before any of this', 11, italic=True),
    )
    gray = table(['Count', 'Binary', 'Gray code'],
                 [[str(i), format(i, '03b'), format(i ^ (i >> 1), '03b')] for i in range(8)], 'narrow')
    sync = svg(
        620, 110,
        rect(10, 35, 110, 40, 'Camera clock\ndomain (PCLK)', 'o', 11),
        arrow(120, 55, 200, 55, 'async signal', ly=48),
        rect(200, 35, 60, 40, 'FF 1', 'g'), rect(300, 35, 60, 40, 'FF 2', 'g'),
        arrow(260, 55, 300, 55), arrow(360, 55, 430, 55, 'safe', ly=48),
        rect(430, 35, 170, 40, '100 MHz system\nclock domain', 'b', 11),
        text(260, 100, 'FF 1 may go metastable; it has a full clock period to settle before FF 2 samples it', 11, italic=True),
    )
    body = f"""
<p>We never draw gates by hand. We <b>describe</b> the circuit in a hardware description language, and tools
turn the description into a bitstream. This lecture explains that flow, the one rule that decides how fast
a circuit can run (timing), and the danger of signals crossing between clocks.</p>

<h2>4.1 Verilog in one page</h2>
<p>All design code in this project is <b>Verilog-2001</b>. A <code>module</code> is a block with input and output
pins. Two kinds of code describe the two kinds of logic from Lecture 2:</p>
{pre('''// combinational: output is a function of the inputs right now
assign tag_match = (tag == tag_in);

// sequential: flip-flops that update on the rising clock edge
always @(posedge clk) begin
    if (rst) count <= 17'd0;          // synchronous reset
    else     count <= count + 17'd1;  // new value appears after the edge
end''')}
<p>Every line describes hardware that exists all the time and works in parallel. A <code>for</code> loop inside
a <code>generate</code> block does not run in time: it <i>copies hardware</i>. Our PUF uses one to build 1,280 identical
ring oscillators. The file <code>docs/code_guide.md</code> walks through every module line by line.</p>

<h2>4.2 From Verilog to bitstream</h2>
{fig(flow, 'Figure 4.1 – The Vivado design flow. Our scripts run all of it with one command (scripts\\run_all.bat).')}
<ol>
<li><b>Simulation (XSim):</b> a <i>testbench</i> feeds inputs to the design and compares outputs with values computed by
a trusted Python model. If anything differs, the test stops with an error. Every module has one.</li>
<li><b>Synthesis:</b> Vivado translates the Verilog into LUTs, flip-flops and RAM blocks (a <i>netlist</i>).</li>
<li><b>Place and route:</b> picks a physical location for every LUT on the chip and a path through the routing switches
for every wire.</li>
<li><b>Bitstream:</b> the final configuration file. It is loaded through USB (JTAG) for testing or written to the
board's flash memory so the FPGA loads it at every power-up.</li>
</ol>
<p>The project's numbers after place and route are in <code>docs/utilization.md</code>; for example the AES core uses
1,284 LUTs (6% of the chip) and 286 flip-flops.</p>

<h2>4.3 Timing: why a circuit has a maximum speed</h2>
{fig(timing, 'Figure 4.2 – A signal leaves flip-flop A at a clock edge and must reach flip-flop B before the next one.')}
<p>Between two flip-flops, the signal must travel through the logic and wires in less than one clock period
(10 ns at 100 MHz), minus a small <i>setup time</i>. Vivado computes the worst path and reports the
<b>Worst Negative Slack (WNS)</b>: the margin left. Positive WNS means the design is fast enough.</p>
<p class="formula">f<sub>max</sub> ≈ 1 / (T<sub>clk</sub> − WNS) = 1 / (10 ns − 3.385 ns) ≈ 151 MHz &nbsp;&nbsp; (AES core)</p>
<p>This is the main trade-off in hardware design: doing more work per clock (a full AES round every cycle) makes the path longer;
splitting work across cycles (<i>pipelining</i>) shortens it. Our motion detector first failed timing at 78 MHz
and was fixed with a 4-stage pipeline (Lecture 16).</p>

<h2>4.4 Clock domains and metastability</h2>
<p>The camera sends pixels with its own clock (PCLK), unrelated to our 100 MHz clock. If a flip-flop samples a signal
exactly while it changes, its output can hang between 0 and 1 for a short, unpredictable time: <b>metastability</b>.
The probability that it lasts longer than a time t falls exponentially, roughly as e<sup>−t/τ</sup> with τ of tens of picoseconds.</p>
{fig(sync, 'Figure 4.3 – A 2-flop synchronizer. Used for the ESP32 "ready" signal and inside the TRNG.')}
<p><b>Single bits</b> cross through two flip-flops in a row: the first may go metastable, the second gets a whole clock period
for it to settle. <b>Multi-bit values</b> (like the write pointer of a buffer) can't be synchronized bit by bit, because
the bits might be caught at different times and form a value that never existed. The solution is <b>Gray code</b>, where
consecutive numbers differ in exactly one bit, so a mis-timed sample is either the old or the new value, never garbage:</p>
{gray}
<p>The camera-to-system crossing uses an <b>asynchronous FIFO</b> (a small dual-clock memory) with Gray-coded pointers.</p>

<h2>4.5 Project coding rules (and why)</h2>
{table(['Rule', 'Why'],
       [['<code>`default_nettype none</code> at the top of every file', 'A misspelled signal name becomes an error instead of a silent new wire'],
        ['Every constant has a width (<code>8\'d0</code>)', 'Width mismatches silently cut or extend values'],
        ['Combinational blocks assign defaults first', 'Otherwise the tool creates "latches" — unintended memory'],
        ['Synchronous, active-high reset', 'Predictable behaviour; the standard Xilinx style'],
        ['No vendor IP in cores (only MMCM/ODDR at top level)', 'Cores stay portable to other FPGA vendors'],
        ['Self-checking testbench for every module', 'A test that needs a human to read waveforms is not a test']])}
"""
    return lec(4, 'From Verilog to a configured chip',
               'Hardware description, the Vivado flow, timing, and crossing between clocks.', body)


# =====================================================================
def l5():
    cmod = svg(
        720, 250,
        rect(10, 10, 700, 230, '', '#f4f8f4', rx=10),
        text(360, 30, 'Digilent Cmod A7-35T (rover) — a 48-pin DIP-sized module', 13, bold=True),
        rect(270, 70, 160, 110, 'XC7A35T\nArtix-7 FPGA', 'b', 13, bold=True, sub='20,800 LUTs · 225 KB BRAM'),
        rect(30, 60, 150, 50, '12 MHz oscillator', 'y', 11),
        rect(30, 125, 150, 50, '4 MB Quad-SPI flash\n(holds the bitstream)', 'o', 11),
        rect(30, 185, 150, 45, 'FTDI FT2232H\nUSB → JTAG + UART', 'k', 11),
        rect(520, 60, 170, 55, '512 KB SRAM\n(8-bit, 10 ns, IS61WV5128)', 'g', 11),
        rect(520, 130, 170, 45, '44 digital I/O pins\n(48-pin DIP header)', 'y', 11),
        rect(520, 185, 170, 45, 'LEDs, RGB LED,\n2 buttons, Pmod', 'k', 11),
        arrow(180, 85, 270, 100), arrow(180, 150, 270, 130), arrow(180, 207, 270, 165),
        arrow(430, 100, 520, 88), arrow(430, 140, 520, 152),
    )
    ov = svg(
        700, 150,
        rect(10, 30, 140, 90, 'OV7670\nCMOS camera', 'y', 12, bold=True),
        rect(540, 30, 150, 90, 'FPGA', 'b', 13, bold=True),
        arrow(540, 45, 150, 45, 'XCLK 24 MHz (from FPGA)'),
        arrow(150, 65, 540, 65, 'PCLK (pixel clock)'),
        arrow(150, 85, 540, 85, 'D[7:0], HREF, VSYNC'),
        line(150, 108, 540, 108, '#7a3'), text(345, 103, 'SCCB (I²C-like): SIOC, SIOD — register setup', 11, color='#363'),
        text(345, 140, 'pixel bytes are sampled on PCLK edges; HREF = "line valid", VSYNC = "new frame"', 11, italic=True),
    )
    body = f"""
<p>This lecture is a tour of the real components: what each chip is, what it does in our system, and the
numbers that matter. Nothing has been bought yet (status in the project brief §4); all cores so far run in simulation
and synthesis.</p>

<h2>5.1 The rover FPGA board: Digilent Cmod A7-35T</h2>
{fig(cmod, 'Figure 5.1 – Main chips on the Cmod A7-35T.')}
{table(['Chip', 'Role in our design'],
       [['Xilinx Artix-7 XC7A35T', 'All of the rover logic: camera, motion detect, AES-GCM, PUF, TRNG, session setup, SPI, motor PWM'],
        ['12 MHz crystal oscillator', 'Clock input; multiplied to 100 MHz by the MMCM'],
        ['Quad-SPI flash (4 MB)', 'Stores the bitstream (and the public PUF helper data). Readable by anyone with the board'],
        ['512 KB asynchronous SRAM', 'TX buffer: one full 76.8 KB video frame waits here before encryption'],
        ['FTDI FT2232H', 'USB bridge: JTAG (programming, debugging) + serial UART (used only by the enrollment bitstream)'],
        ['44 GPIO pins', '~31 used: camera (≈12), SPI to ESP32 (5), motor driver (6), servos (2), extras']])}

<h2>5.2 The base FPGA board: Digilent Basys 3</h2>
<p>Same FPGA chip (so the crypto cores are written once), on a larger training board with a <b>100 MHz oscillator</b>,
16 switches, 5 push-buttons (our driving controls), 16 LEDs, a 4-digit 7-segment display, a <b>12-bit VGA port</b>
(4 bits per colour through resistor networks — so the monitor shows 16 gray levels), 32 Mbit configuration flash,
the same FTDI USB bridge and four Pmod expansion headers (one connects the base ESP32-S3).</p>

<h2>5.3 The camera: OmniVision OV7670 (without FIFO)</h2>
{fig(ov, 'Figure 5.2 – Camera interface signals.')}
<ul>
<li>A 640×480 CMOS image sensor with an on-chip image processor. We configure it (through <b>SCCB</b>, a two-wire bus almost identical to I²C) for
<b>QVGA 320×240</b> in <b>YUV 4:2:2</b> format. In YUV, Y is brightness (luma) and U, V are colour; the bytes arrive interleaved
(for example U Y V Y …, depending on register settings), so every second byte is a Y value — that is our grayscale image.</li>
<li>It needs a clock from us (<b>XCLK = 24 MHz</b>) and returns a <b>pixel clock PCLK</b> with each byte. PCLK must enter the FPGA on a
<i>clock-capable</i> pin, and its data crosses into the 100 MHz domain through an async FIFO (Lecture 4).</li>
<li>"Without FIFO" means the camera has no frame memory: pixels stream out at the camera's pace, and we must take them in real time.</li>
<li>We lock auto-exposure and auto-gain after start-up, otherwise lighting changes would look like motion.</li>
<li>SIOC/SIOD need 4.7 kΩ pull-up resistors to 3.3 V.</li>
</ul>

<h2>5.4 The radios: Espressif ESP32-S3-WROOM-1U (×2)</h2>
<ul>
<li>A Wi-Fi + Bluetooth microcontroller module: dual-core 240 MHz processor, 2.4 GHz 802.11 b/g/n Wi-Fi. The "-1U"
variant has a U.FL connector for an <b>external antenna</b>, for range.</li>
<li>Connected to the FPGA by <b>SPI</b> (Lecture 18): the FPGA is the master, the ESP32-S3 the slave, plus a "ready" GPIO line.
The S3 is used, not the classic ESP32, because its SPI slave is rated up to 60 MHz (classic: 10 MHz).</li>
<li>Base ESP32 = Wi-Fi access point, rover ESP32 = station. Each packet from the FPGA is forwarded as exactly one UDP datagram.</li>
<li><b>Trust:</b> none. The ESP32 runs complex firmware and a Wi-Fi stack — a large attack surface. Our design assumes it may be
compromised; it only ever handles ciphertext. WPA3 is enabled as a free extra layer, but nothing relies on it.</li>
</ul>

<h2>5.5 Drive: motor driver, motors and servos</h2>
<ul>
<li><b>TB6612FNG</b> dual H-bridge motor driver (preferred over the older L298N: MOSFETs instead of bipolar transistors, far less heat loss).
Each channel takes two direction inputs (IN1, IN2) and a <b>PWM</b> speed input from the FPGA; about 1.2 A continuous per channel.</li>
<li>2WD/4WD chassis with DC gear motors.</li>
<li>Optional pan-tilt head with two <b>SG90</b> micro-servos, positioned by the width of a pulse sent every 20 ms.</li>
<li>Separate batteries for logic and motors (motors cause voltage dips and noise), with a common ground.</li>
</ul>

<h2>5.6 Pins and voltages</h2>
<p>All signals between chips are 3.3 V CMOS logic. Inside the FPGA the core runs at 1.0 V. The motors run from their own battery
through the motor driver; the FPGA only sends logic-level control signals to it, never motor current.</p>

{note('The proposed single-board design (Lecture 19) removes the Basys 3, the base ESP32-S3 and the monitor, and uses a laptop as the base.')}
"""
    return lec(5, 'The physical hardware',
               'The boards, chips and modules, and what each one does in the system.', body)


LECTURES = [l1, l2, l3, l4, l5]
