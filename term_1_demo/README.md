# Term-1 demo: AES-128-GCM on the Cmod A7

You type a message on the laptop. It goes over USB to the Cmod A7-35T. The FPGA
encrypts it with AES-128-GCM, using a key that never leaves the chip, and sends
back a real rover packet: header | ciphertext | tag. The laptop checks the tag,
and only if the tag is right does it decrypt the packet back to your message.

This follows the single board design (project brief §13): the rover is the
Cmod A7 and the base is a laptop running Python. The FPGA runs the project's own
`aes_gcm` core from `rtl/common`, the same code that passed the Phase 0 tests.

```
laptop (demo.py) --USB--> FT2232 --UART--> uart_rx -> demo_ctrl -> aes_gcm -> demo_ctrl -> uart_tx --> laptop
   you type text                                    header+counter   K inside the chip          verify tag -> decrypt
```

## Folder

| Path | What it is |
|---|---|
| `rtl/demo_top_cmod_a7.v` | Board top: 12 MHz clock, reset button, LEDs |
| `rtl/demo_uart_aes.v` | UART receiver + controller + UART transmitter |
| `rtl/demo_ctrl.v` | Frame parser, 256 B message buffer, packet header and counter, drives `aes_gcm` |
| `rtl/uart_rx.v`, `rtl/uart_tx.v` | 115,200 baud, 8N1 serial port |
| `rtl/led_stretch.v` | Keeps short events visible on an LED |
| `constraints/cmod_a7_demo.xdc` | Pins and the 12 MHz clock |
| `tb/tb_demo_uart_aes.sv` | Self-checking testbench for the whole board top |
| `tb/demo_vectors.txt` | Expected bytes for the testbench (made by `host/gen_tb_vectors.py`) |
| `scripts/demo.bat`, `scripts/demo.tcl` | Simulate, build the bitstream, program the board |
| `host/demo.py` | **The demo program** (laptop side) |
| `host/gcm.py` | AES-128 and AES-GCM in plain Python, used to check the FPGA |
| `host/protocol.py` | Byte format between the laptop and the FPGA |
| `visuals/demo_slides.html` | Slides to explain the demo (open in a browser) |
| `PRESENTER_NOTES.md` | What to show and say, step by step |

## One-time setup

1. Install Python 3 (any version from 3.8 up).
2. Open a terminal in `term_1_demo\host` and run:
   ```
   python -m pip install -r requirements.txt
   ```
   This installs `pyserial`, the only extra package. The cryptography is written out in `gcm.py`.
3. Check the laptop side on its own:
   ```
   python gcm.py
   ```
   It must print `gcm.py self-test passed`.

## Build and load the FPGA (command line)

From the project folder, in a Windows terminal:

```
term_1_demo\scripts\demo.bat sim       (simulation: must end with "demo.bat sim OK")
term_1_demo\scripts\demo.bat bit       (bitstream: term_1_demo\build\demo_cmod_a7.bit)
term_1_demo\scripts\demo.bat program   (Cmod A7 plugged in by USB)
```

`demo.bat all` runs all three. If Vivado is not in `C:\AMDDesignTools\2026.1\Vivado\bin`,
first run `set VIVADO_BIN=<your Vivado\bin folder>`.

The bitstream is loaded into the FPGA's RAM, so it is lost at power-off: run
`demo.bat program` again after you unplug the board.

## Load the FPGA from the Vivado GUI instead

1. Plug the Cmod A7 into the laptop with its micro-USB cable.
2. Start Vivado. On the start page click **Open Hardware Manager** (or menu **Flow → Open Hardware Manager**).
3. In the green bar at the top click **Open target → Auto Connect**. `xc7a35t_0` appears in the **Hardware** window.
4. Right-click `xc7a35t_0` → **Program Device…**
5. In **Bitstream file** click **…** and select `term_1_demo\build\demo_cmod_a7.bit`. Leave **Debug probes file** empty.
6. Click **Program**. When it finishes, nothing lights yet; LED1 comes on when `demo.py` starts a session.

## Run the demo

1. Load the bitstream (see above).
2. In `term_1_demo\host` run:
   ```
   python demo.py
   ```
   It finds the board's COM port, runs the FIPS-197 check on the FPGA and starts a session.
   If it can't find the port, look in **Device Manager → Ports (COM & LPT)** for
   **USB Serial Port (COMx)** and run `python demo.py --port COMx`.
3. Type a message and press Enter.
4. At the prompt:
   - `/explain` shows the GCM internals for each message (keystream, XOR, GHASH chain, tag).
   - `/session` starts a new session.
   - `/quit` leaves.
5. Open `visuals\demo_slides.html` in a browser for the slides. Use the arrow keys to move and press F for full screen.

## LEDs on the Cmod A7

| LED | Meaning |
|---|---|
| LED1 | Session active |
| LED2 | AES-GCM core running (held 0.2 s so you can see it) |
| RGB blue | Byte received from the laptop |
| RGB green | Byte sent to the laptop |
| BTN0 | Reset: the FPGA forgets the session and refuses to encrypt until a new one starts |

## Protocol (laptop ↔ FPGA)

```
laptop -> FPGA : A5 | cmd | len_hi | len_lo | payload
FPGA -> laptop : 5A | rsp | len_hi | len_lo | payload

01 SESSION  payload = session_id (3 B)        -> 81, counter := 0
02 ENCRYPT  payload = plaintext (1..256 B)    -> 82, header (18 B) | ciphertext | tag (16 B)
03 ECB      payload = one 16 B block          -> 83, AES_K(block)   (FIPS-197 self-test)
error                                          -> EE, code: 01 bad frame, 02 no session
```

- The packet header is the rover's header (project brief §5.1): magic `5256`,
  kind `01`, session_id, frame_no = chunk_no = 0, and a 64-bit counter. The
  whole header is the GCM AAD.
- IV = `01 | session_id | counter` (project brief §5.2). The FPGA adds 1 to the
  counter after each packet.
- A frame that stops half way is dropped after 50 ms, so the link recovers by itself.

## Results so far (2026-12-24)

- `gcm.py` self-test: FIPS-197 C.1 and GCM test cases 1–4 pass, and a bad tag is rejected.
- `demo.bat sim`: **TEST PASSED**. The testbench drives the real board top at 12 MHz and
  115,200 baud with 23 frames. They cover messages of 1, 15, 16, 17 and 256 bytes and random
  lengths, the same text twice, bad frames, ENCRYPT before SESSION, a frame cut off half way
  and the reset button. Every byte the FPGA sends is compared with `gcm.py`.
- Planted-error check: one changed byte in the expected values is caught.
- `demo.py` was run against a software stand-in for the FPGA. Not yet run on the board.
- **Bitstream not built yet:** on this PC Vivado stopped with "A valid license was not
  found for feature 'Synthesis' and/or device 'xc7a35t'". `docs/progress.md` notes that the
  Enterprise license expired on 22 Dec 2026. The xc7a35t is covered by the free
  Vivado ML Standard edition. Install that edition or its free license (Vivado License
  Manager), then run `demo.bat bit`.

## Demo shortcuts (say these if asked)

- The key is a fixed public test key, the FIPS-197 key `000102…0f`, so the
  self-test can show the standard answer. In the rover, K comes from the PUF at
  power-up and is never stored (project brief §5.3).
- The laptop picks the session_id. In the rover, it comes from the authenticated
  HELLO exchange with TRNG nonces from both sides, and each session uses its own
  key K_s (project brief §5.2).
- The plaintext travels over the USB cable. In the rover it comes from the camera
  inside the FPGA and never leaves the chip unencrypted.
- Packets have the length of the message. The video packets will have one fixed size and rate
  (project brief §5.9, §13.4).
