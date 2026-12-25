"""
protocol.py : the byte format between the laptop and the FPGA (see
rtl/demo_ctrl.v for the FPGA side).

  laptop -> FPGA : A5 | cmd | len_hi | len_lo | payload
  FPGA -> laptop : 5A | rsp | len_hi | len_lo | payload

The encrypted packet the FPGA returns uses the project's real packet header
(project brief §5.1) and IV rule (§5.2).
"""
import struct

DEMO_KEY = bytes.fromhex('000102030405060708090a0b0c0d0e0f')   # = KEY in demo_ctrl.v
MAGIC = 0x5256                                                 # "RV"
MAX_LEN = 256

CMD_SESSION, CMD_ENCRYPT, CMD_ECB = 0x01, 0x02, 0x03
RSP_SESSION, RSP_ENCRYPT, RSP_ECB, RSP_ERR = 0x81, 0x82, 0x83, 0xEE
ERRORS = {0x01: 'bad command or length', 0x02: 'no session (FPGA was reset)'}


def frame(cmd, payload=b''):
    return bytes([0xA5, cmd]) + struct.pack('>H', len(payload)) + payload


def reply(rsp, payload=b''):
    return bytes([0x5A, rsp]) + struct.pack('>H', len(payload)) + payload


def make_header(session_id, counter):
    """18-byte header: magic | kind | session_id | frame_no | chunk_no | counter."""
    return struct.pack('>HB', MAGIC, 0x01) + session_id + bytes(4) + struct.pack('>Q', counter)


def parse_header(h):
    magic, kind = struct.unpack('>HB', h[:3])
    return dict(magic=magic, kind=kind, session_id=h[3:6],
                frame_no=h[6:8], chunk_no=h[8:10],
                counter=struct.unpack('>Q', h[10:18])[0])


def packet_iv(session_id, counter):
    """IV = direction (0x01 rover->base) | session_id | counter."""
    return b'\x01' + session_id + struct.pack('>Q', counter)


def split_packet(p):
    """FPGA ENCRYPT reply payload -> (header, ciphertext, tag)."""
    return p[:18], p[18:-16], p[-16:]
