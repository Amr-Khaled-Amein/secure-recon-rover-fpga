"""
demo.py : term-1 demo, laptop side (single board design, project brief §13).

You type a message. It goes over USB to the Cmod A7, the FPGA encrypts it
with AES-128-GCM using a key that never leaves the chip, and sends back a
real rover packet (header | ciphertext | tag). The laptop then checks the tag
and only if it is right decrypts the packet back to your message.

  python demo.py                 find the Cmod A7 automatically
  python demo.py --port COM5     use a given port
  python demo.py --explain       also show the GCM internals for each message

Commands at the prompt: /help  /explain  /session  /quit
"""
import argparse
import os
import struct
import sys
import time

import gcm
from protocol import (DEMO_KEY, MAX_LEN, CMD_SESSION, CMD_ENCRYPT, CMD_ECB,
                      RSP_SESSION, RSP_ENCRYPT, RSP_ECB, RSP_ERR, ERRORS,
                      frame, parse_header, packet_iv, split_packet)

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    sys.exit('pyserial is missing. Install it with:  python -m pip install pyserial')

BAUD = 115200

# ------------------------------------------------------------------ colours
USE_COLOR = True
C = dict(reset='\033[0m', bold='\033[1m', dim='\033[2m', red='\033[91m',
         green='\033[92m', yellow='\033[93m', blue='\033[94m', magenta='\033[95m',
         cyan='\033[96m', grey='\033[90m', white='\033[97m')


def c(text, *styles):
    if not USE_COLOR:
        return str(text)
    return ''.join(C[s] for s in styles) + str(text) + C['reset']


def hexs(b, color=None, group=1):
    s = ' '.join(b[i:i + group].hex() for i in range(0, len(b), group))
    return c(s, color) if color else s


def wrap_hex(b, color, width=16, indent='      '):
    lines = [indent + hexs(b[i:i + width], color) for i in range(0, len(b), width)]
    return '\n'.join(lines) if lines else indent + c('(empty)', 'grey')


def printable(b):
    return ''.join(chr(x) if 32 <= x < 127 else '·' for x in b)


def rule(title='', color='grey'):
    w = 78
    if title:
        t = f' {title} '
        print(c('─' * 3 + t + '─' * (w - 3 - len(t)), color))
    else:
        print(c('─' * w, color))


# ---------------------------------------------------------------- the link
class LinkError(Exception):
    pass


class Fpga:
    def __init__(self, port):
        self.ser = serial.Serial(port, BAUD, timeout=1.0)
        self.port = port
        time.sleep(0.05)
        self.ser.reset_input_buffer()

    def _read(self, n):
        b = self.ser.read(n)
        if len(b) != n:
            raise LinkError(f'FPGA did not answer (got {len(b)} of {n} bytes). '
                            'Is the bitstream loaded? Press BTN0 and try again.')
        return b

    def request(self, cmd, payload=b''):
        """Send one frame, return (rsp, payload, raw_out, raw_in, seconds)."""
        out = frame(cmd, payload)
        self.ser.reset_input_buffer()
        t0 = time.perf_counter()
        self.ser.write(out)
        head = self._read(4)
        if head[0] != 0x5A:
            raise LinkError(f'bad reply start byte {head[0]:02x}')
        n = struct.unpack('>H', head[2:4])[0]
        body = self._read(n)
        dt = time.perf_counter() - t0
        return head[1], body, out, head + body, dt


def find_fpga(port_arg):
    """Return an open Fpga. Tries every FTDI port (or the one given) with
    the FIPS-197 self-test and keeps the one that answers correctly."""
    if port_arg:
        candidates = [port_arg]
    else:
        ports = list(serial.tools.list_ports.comports())
        candidates = [p.device for p in ports if p.vid == 0x0403] or [p.device for p in ports]
    if not candidates:
        raise LinkError('no serial ports found. Is the Cmod A7 plugged in?')
    errors = []
    for dev in candidates:
        try:
            f = Fpga(dev)
            f.ser.timeout = 0.5
            rsp, body, *_ = f.request(CMD_ECB, FIPS_PT)
            f.ser.timeout = 1.0
            if rsp == RSP_ECB and body == FIPS_CT:
                return f
            f.ser.close()
            errors.append(f'{dev}: wrong self-test answer')
        except (serial.SerialException, LinkError, OSError) as e:
            errors.append(f'{dev}: {e}')
    raise LinkError('no FPGA answered on ' + ', '.join(candidates) + '\n  ' + '\n  '.join(errors))


FIPS_PT = bytes.fromhex('00112233445566778899aabbccddeeff')
FIPS_CT = bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a')


# ------------------------------------------------------------------ screens
def banner():
    B = lambda s: c(s, 'cyan')
    Y = lambda s: c(s, 'yellow')
    print()
    print(c('  SECURE RECONNAISSANCE ROVER  ·  term-1 demo  ·  AES-128-GCM on an FPGA', 'bold', 'white'))
    print()
    print('  ' + B('┌──────── LAPTOP (base station) ───────┐') + '               ' + Y('┌──────── Cmod A7-35T FPGA (rover) ──────┐'))
    print('  ' + B('│') + ' 1. you type a message                ' + B('│') + ' ─plaintext──> ' + Y('│') + ' 2. AES-128-GCM core encrypts it        ' + Y('│'))
    print('  ' + B('│') + ' 4. check the tag, then decrypt       ' + B('│') + ' <──packet──── ' + Y('│') + ' 3. builds header | ciphertext | tag    ' + Y('│'))
    print('  ' + B('│') + '    (pure Python, no crypto library)  ' + B('│') + '   USB-UART    ' + Y('│') + '    key K never leaves the chip         ' + Y('│'))
    print('  ' + B('└──────────────────────────────────────┘') + '               ' + Y('└────────────────────────────────────────┘'))
    print()
    print(c('  In the real rover the plaintext comes from the camera inside the FPGA, and the', 'grey'))
    print(c('  packet goes out over the ESP32-S3 Wi-Fi link instead of this USB cable.', 'grey'))
    print()


def show_selftest(f):
    rule('connection check: FIPS-197 known-answer test', 'grey')
    print(f'  port {c(f.port, "bold")}, {BAUD} baud')
    print(f'  sent      AES_K({hexs(FIPS_PT)})')
    print(f'  FPGA says {hexs(FIPS_CT, "green")}  {c("✔ matches FIPS-197 Appendix C.1", "green")}')


def new_session(f):
    sid = os.urandom(3)
    rsp, body, *_ = f.request(CMD_SESSION, sid)
    if rsp != RSP_SESSION:
        raise LinkError(f'SESSION refused (reply {rsp:02x})')
    rule('new session', 'grey')
    print(f'  session_id = {hexs(sid, "magenta")} (random, from the laptop)   packet counter = 0')
    print(c('  Every packet uses IV = 01 | session_id | counter, and the FPGA adds 1 to the counter', 'grey'))
    print(c('  after each packet, so no IV is ever used twice under this key.', 'grey'))
    return sid


def show_packet(hdr, ct, tag):
    h = parse_header(hdr)
    print('  ' + c('header (18 B, readable, but authenticated as AAD)', 'bold'))
    fields = [('magic', hdr[0:2], 'grey', '"RV"'), ('kind', hdr[2:3], 'blue', 'DATA'),
              ('session_id', hdr[3:6], 'magenta', ''), ('frame_no', hdr[6:8], 'grey', '0 (real one is encrypted)'),
              ('chunk_no', hdr[8:10], 'grey', '0'), ('counter', hdr[10:18], 'cyan', f'= {h["counter"]}')]
    for name, val, col, note in fields:
        print(f'      {name:<11}{hexs(val, col):<40}{c(note, "grey")}')
    print('  ' + c(f'ciphertext ({len(ct)} B, encrypted)', 'bold'))
    print(wrap_hex(ct, 'red'))
    print('  ' + c('tag (16 B, the authentication code)', 'bold'))
    print(wrap_hex(tag, 'yellow'))
    print('  ' + c('what an eavesdropper sees as text: ', 'grey') + c(printable(ct), 'red'))


def show_explain(msg, hdr, ct, tag, det, iv):
    rule('inside AES-GCM (computed again on the laptop)', 'blue')
    print(f'  H      = AES_K(0^128)            {hexs(det["H"], "blue")}')
    print(f'  J0     = IV | 00000001           {hexs(det["J0"])}')
    print(f'  E_K(J0)                          {hexs(det["EJ0"], "blue")}')
    print(c('  Encryption = counter mode: ciphertext = plaintext XOR AES_K(IV | counter)', 'grey'))
    for k, (cb, ks) in enumerate(det['keystream']):
        p = msg[16 * k:16 * k + 16]
        cc = ct[16 * k:16 * k + 16]
        print(f'  block {k}: counter block {hexs(cb[12:])}  keystream {hexs(ks[:len(p)], "blue")}')
        if k == 0:
            print(f'      P  {hexs(p, "green")}')
            print(f'    ⊕ KS {hexs(ks[:len(p)], "blue")}')
            print(f'    = C  {hexs(cc, "red")}')
    if len(det['keystream']) > 1:
        print(c(f'  ({len(det["keystream"])} blocks; only block 0 is drawn out)', 'grey'))
    print(c('  Authentication = GHASH: X_i = (X_(i-1) XOR block_i) · H in GF(2^128)', 'grey'))
    for k, (blk, y) in enumerate(det['ghash']):
        kind = 'AAD ' if k < 2 else ('len ' if k == len(det['ghash']) - 1 else 'C   ')
        print(f'      {kind}{hexs(blk)}  →  X{k + 1} = {hexs(y, "blue")}')
    print(f'  tag = X_last XOR E_K(J0)         {hexs(det["tag_calc"], "yellow")}')


def run_message(f, sid, msg, explain):
    rsp, body, raw_out, raw_in, dt = f.request(CMD_ENCRYPT, msg)
    if rsp == RSP_ERR:
        code = body[0] if body else 0
        raise LinkError(f'FPGA refused: {ERRORS.get(code, hex(code))}', code)
    if rsp != RSP_ENCRYPT:
        raise LinkError(f'unexpected reply {rsp:02x}')

    rule('1 · laptop → FPGA (USB)', 'cyan')
    print(f'  frame  {hexs(raw_out[:4], "grey")} {c("| A5=start, 02=ENCRYPT, length", "grey")}')
    print(wrap_hex(msg, 'green'))
    print(f'  text   {c(printable(msg), "green")}')

    hdr, ct, tag = split_packet(body)
    rule('2 · FPGA → laptop: the encrypted packet', 'yellow')
    show_packet(hdr, ct, tag)

    h = parse_header(hdr)
    iv = packet_iv(h['session_id'], h['counter'])
    rule('3 · laptop checks the tag BEFORE decrypting', 'magenta')
    print(f'  IV rebuilt from the header: 01 | {hexs(h["session_id"])} | {hexs(hdr[10:18])}')
    pt, det = gcm.gcm_decrypt(DEMO_KEY, iv, ct, hdr, tag)
    print(f'  tag received   {hexs(tag, "yellow")}')
    print(f'  tag computed   {hexs(det["tag_calc"], "yellow")}')
    if pt is None:
        print('  ' + c(' ✘ TAG MISMATCH: packet rejected, nothing is decrypted ', 'bold', 'red'))
        return
    print('  ' + c(' ✔ AUTHENTIC: header and ciphertext were not changed ', 'bold', 'green'))

    rule('4 · decrypted on the laptop', 'green')
    print(f'  plaintext  {c(pt.decode("utf-8", "replace"), "bold", "green")}')
    same = pt == msg
    print('  ' + (c('✔ identical to what you typed', 'green') if same else c('✘ DIFFERENT from what you typed', 'red')))
    if explain:
        show_explain(msg, hdr, ct, tag, det, iv)
    rule()
    fpga_us = (24 + 2 * 129 + ((len(msg) + 15) // 16) * 143 + 129) / 12.0   # cycles / 12 MHz
    print(c(f'  round trip {dt * 1000:.1f} ms over USB at {BAUD} baud '
            f'({len(raw_out)} B out, {len(raw_in)} B back); '
            f'AES-GCM itself ~{fpga_us:.0f} µs in the FPGA', 'grey'))
    print()


HELP = """
  type any text and press Enter to send it to the FPGA (max 256 bytes)
  /explain   show or hide the GCM internals (keystream, GHASH, tag)
  /session   start a new session (new random session_id, counter back to 0)
  /quit      leave
  Try: the same message twice (different ciphertext, because the counter changed),
       press BTN0 on the Cmod (the FPGA forgets the session and refuses to encrypt).
"""


def main():
    global USE_COLOR
    ap = argparse.ArgumentParser(description='Term-1 AES-GCM FPGA demo (laptop side)')
    ap.add_argument('--port', help='serial port, e.g. COM5 (default: find it)')
    ap.add_argument('--explain', action='store_true', help='show GCM internals')
    ap.add_argument('--no-color', action='store_true')
    a = ap.parse_args()
    USE_COLOR = not a.no_color
    if os.name == 'nt':
        os.system('')                          # turn on ANSI colours in the Windows console
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass

    gcm.selftest()
    banner()
    try:
        f = find_fpga(a.port)
    except LinkError as e:
        sys.exit(c(f'  ✘ {e}', 'red'))
    show_selftest(f)
    sid = new_session(f)
    explain = a.explain
    print(c(HELP, 'grey'))

    while True:
        try:
            line = input(c('plaintext ▶ ', 'bold', 'green'))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        cmd = line.strip().lower()
        if cmd in ('/quit', '/exit', '/q'):
            break
        if cmd == '/help':
            print(c(HELP, 'grey')); continue
        if cmd == '/explain':
            explain = not explain
            print(c(f'  explain mode {"on" if explain else "off"}', 'grey')); continue
        if cmd == '/session':
            sid = new_session(f); continue
        msg = line.encode('utf-8')
        if not msg:
            continue
        if len(msg) > MAX_LEN:
            print(c(f'  too long: {len(msg)} bytes, the FPGA buffer holds {MAX_LEN}', 'red')); continue
        try:
            run_message(f, sid, msg, explain)
        except LinkError as e:
            print(c(f'  ✘ {e.args[0]}', 'red'))
            if len(e.args) > 1 and e.args[1] == 0x02:
                print(c('  The FPGA was reset, so it forgot its counter. Restarting at counter 0 with the', 'grey'))
                print(c('  old session_id would reuse IVs, so it refuses until a new session starts.', 'grey'))
                sid = new_session(f)
                run_message(f, sid, msg, explain)
        except serial.SerialException as e:
            print(c(f'  ✘ USB error: {e}', 'red'))
            break
    f.ser.close()


if __name__ == '__main__':
    main()
