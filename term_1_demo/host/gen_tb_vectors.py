"""
gen_tb_vectors.py : writes tb/demo_vectors.txt for tb/tb_demo_uart_aes.sv.

Each line is one step of a conversation with the FPGA:
  SEND <hex>     bytes the laptop sends
  EXPECT <hex>   bytes the FPGA must send back (compared byte by byte)
  WAIT <us>      silence on the line (tests the 50 ms resync timeout)
The expected bytes come from gcm.py, so the simulation checks the hardware
against an independent implementation.
"""
import os
import random

import gcm
from protocol import (DEMO_KEY, MAX_LEN, CMD_SESSION, CMD_ENCRYPT, CMD_ECB,
                      RSP_SESSION, RSP_ENCRYPT, RSP_ECB, RSP_ERR,
                      frame, reply, make_header, packet_iv)

OUT = os.path.join(os.path.dirname(__file__), '..', 'tb', 'demo_vectors.txt')


def main():
    rng = random.Random(2026)
    lines = []

    def send(b):
        lines.append('SEND ' + b.hex())

    def expect(b):
        lines.append('EXPECT ' + b.hex())

    def encrypt(sid, ctr, msg):
        send(frame(CMD_ENCRYPT, msg))
        hdr = make_header(sid, ctr)
        ct, tag = gcm.gcm_encrypt(DEMO_KEY, packet_iv(sid, ctr), msg, hdr)
        expect(reply(RSP_ENCRYPT, hdr + ct + tag))

    # 1. self-test: FIPS-197 C.1 through the ECB command
    send(frame(CMD_ECB, bytes.fromhex('00112233445566778899aabbccddeeff')))
    expect(reply(RSP_ECB, bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a')))
    # 2. ENCRYPT before any SESSION is refused
    send(frame(CMD_ENCRYPT, b'hello'))
    expect(reply(RSP_ERR, b'\x02'))
    # 3. bad frames
    send(frame(0x7F, b''))
    expect(reply(RSP_ERR, b'\x01'))
    send(bytes([0xA5, CMD_ENCRYPT, 0x01, 0x01]))            # 257 bytes: too long
    expect(reply(RSP_ERR, b'\x01'))
    send(frame(CMD_SESSION, b'\x01\x02'))                   # wrong length
    expect(reply(RSP_ERR, b'\x01'))
    # 4. a session and messages of every awkward length
    sid = bytes.fromhex('c0ffee')
    send(frame(CMD_SESSION, sid))
    expect(reply(RSP_SESSION))
    ctr = 0
    for msg in [b'Hello professors!', b'A', b'0123456789abcde', b'0123456789abcdef',
                b'0123456789abcdefg', b'Hello professors!',   # same text, new counter
                bytes(rng.randrange(256) for _ in range(MAX_LEN))]:
        encrypt(sid, ctr, msg)
        ctr += 1
    # 5. a frame cut off half way, then silence: the FPGA must resync
    send(bytes([0xA5, CMD_ENCRYPT, 0x00, 0x10]) + b'cut')
    lines.append('WAIT 60000')
    encrypt(sid, ctr, b'after resync')
    ctr += 1
    # 6. a new session restarts the counter
    sid2 = bytes.fromhex('123456')
    send(frame(CMD_SESSION, sid2))
    expect(reply(RSP_SESSION))
    encrypt(sid2, 0, b'new session, counter 0 again')
    # 7. random lengths
    for i in range(6):
        n = rng.randint(1, MAX_LEN)
        encrypt(sid2, 1 + i, bytes(rng.randrange(256) for _ in range(n)))

    with open(OUT, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'wrote {len(lines)} lines to {os.path.normpath(OUT)}')


if __name__ == '__main__':
    gcm.selftest()
    main()
