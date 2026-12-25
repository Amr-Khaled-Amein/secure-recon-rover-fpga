# Presenter notes: term-1 demo (about 10 minutes)

Before the session:
- Load the bitstream (`term_1_demo\scripts\demo.bat program`).
- Start `python demo.py` once to check it connects, then `/quit`.
- Open `visuals\demo_slides.html` in full screen (F) on a second screen or window.
- Use a large terminal font and a dark background. The demo prints in colour.

## 1. The problem (slides 1–2, ~2 min)

- The rover streams video over a radio link that anyone can listen to.
- We need **confidentiality** (nobody can read it) and **authenticity** (nobody can change or fake it).
- AES-128-GCM gives both in one pass, and we built it as hardware in the FPGA fabric. No CPU on the rover ever sees the plaintext.
- Slide 2: the yellow blocks are what runs today. The USB cable stands in for the camera (input) and the Wi-Fi link (output).

## 2. The data path (slide 3, ~1 min)

- Walk through it from left to right: laptop, USB-UART chip, `uart_rx`, `demo_ctrl`, `aes_gcm`, back out.
- The key is a constant inside the chip and is never sent over the cable.

## 3. Live demo (~4 min)

Start `python demo.py`.

1. **Connection check.** The FPGA encrypts the FIPS-197 test block and gets
   `69c4e0d8…`, the answer printed in the official standard.
   *"The hardware is correct, not just similar."*
2. Type **`Hello professors!`**. Go through the four coloured steps:
   - green = what we sent
   - the packet: header (blue / magenta / cyan), **red ciphertext**, **yellow tag**
   - the "eavesdropper sees" line, which is unreadable
   - the tag recomputed on the laptop: ✔ AUTHENTIC, then the decrypted text
3. Type **`Hello professors!` again.** The ciphertext and tag are completely different.
   Point at the counter: 0 → 1. *"A new IV every packet, so equal messages don't look equal."* (slide 6)
4. Type **`/explain`**, then a short message. Show:
   - keystream ⊕ plaintext = ciphertext, byte by byte
   - the GHASH chain over the header, the ciphertext and the length block
   - tag = last GHASH value ⊕ E_K(J0)  (slide 5)
5. **Press BTN0 on the board**, then type a message. The FPGA refuses ("no session").
   demo.py starts a new session and retries.
   *"After a reset the counter would restart at 0. Reusing an IV under the same
   key breaks GCM, so the hardware refuses to do it."*
6. Point at the LEDs while you type: blue = receiving, LED2 = AES running, green = sending.

## 4. Correctness and limits (slides 7–8, ~2 min)

- Two independent implementations (Verilog in the FPGA, Python on the laptop with no crypto library) agree byte for byte.
- Phase 0 test vectors: GCM test cases, random vectors and Wycheproof.
- Be open about the demo shortcuts on slide 8 (fixed test key, laptop picks the session_id), and say which later phase replaces each.

## Likely questions

| Question | Answer |
|---|---|
| Why GCM and not plain AES? | AES alone encrypts one 16-byte block. GCM adds counter mode for any length and a tag that detects any change. ECB would show patterns (lecture notes L8). |
| What if someone changes one bit of the packet? | The tag no longer matches and the laptop drops the packet without decrypting it. The chance a random forgery passes is about n/2^128. |
| Why is the header not encrypted? | The receiver needs the session_id and counter to rebuild the IV. The header is still protected: it is part of the tag (AAD). |
| How fast is it? | About 143 clock cycles per 16-byte block. At 12 MHz a 256-byte message takes ~0.25 ms in the FPGA. The 115,200-baud USB link is far slower. At 100 MHz the core does ~1.1 Gbit/s of AES. |
| How big is it? | `aes_gcm` is 2,363 LUTs, about 11% of the Artix-7 35T. |
| Where does the key come from in the real rover? | A ring-oscillator PUF regenerates it from tiny manufacturing differences at every power-up. It is never stored. |
| What if the attacker captures the rover? | They can't read the key from flash, because it isn't stored. The remaining attack (loading their own bitstream to read the PUF) is a documented limitation (project brief §5.5). |
