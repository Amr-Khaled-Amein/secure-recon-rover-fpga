# Secure reconnaissance rover on an FPGA

A rover that streams live video over Wi-Fi, encrypted on the FPGA with AES-128-GCM. The
key comes from a ring-oscillator PUF, so it is regenerated at every power-up and never
stored. Written in Verilog for the Xilinx Artix-7 (XC7A35T), with Python reference models.

Team graduation project, Computer and Communications Engineering, Alexandria University.

**In progress.** The security cores are done and pass in simulation and synthesis. The
AES-GCM core also runs on a real board, a Cmod A7-35T. The camera, the Wi-Fi link and the rover
itself are not built yet (see [status](#status)).

- 14 self-checking testbenches pass, 9 cores synthesized, placed and routed one by one, all meet 100 MHz
- AES-GCM matches 349 random vectors and 67 [Wycheproof](https://github.com/C2SP/wycheproof)
  vectors, and rejects all 87 tampered messages
- a 674 byte packet takes 6,179 clocks (61.8 us), about 87 Mbit/s at 100 MHz. Video at 15 fps needs about 9.7
- the simulated PUF gives the same key over 6 power-ups, and a different key on another chip
- the PUF key only has 24 bits of entropy for now. A full 128-bit key needs a BCH code, which is planned

## how it fits together

```mermaid
flowchart LR
    subgraph R[Rover FPGA]
        CAM[camera] --> MD[motion detect] --> ENC[AES-GCM encrypt]
        PUF[RO PUF, debias,<br/>error correction, hash] -->|key K| KDF[session key]
        TRNG[RO TRNG +<br/>health tests] --> KDF
        KDF --> ENC
        DEC[check + decrypt<br/>commands] --> MOT[failsafe, motors]
    end
    ENC --> E1[ESP32-S3]
    E1 -. Wi-Fi, encrypted packets only .-> BASE[base station]
    BASE -. commands .-> E1
    E1 --> DEC
```

The ESP32 Wi-Fi modules are not trusted, they only ever see encrypted packets. When the
rover starts, both sides send each other a random number in a signed HELLO message and
derive a new session key from the two, so packets recorded before a reboot are useless.

There are two versions of the base station on paper: a second FPGA (Basys 3) with a VGA
monitor, or a laptop running Python. The term 1 demo follows the laptop one.

| threat | protection | state |
|---|---|---|
| someone listens to the Wi-Fi | AES-128-GCM on the video | core runs on the board, video path planned |
| old packets replayed after a reboot | new session key every time, from both sides | tested in simulation |
| rover captured, key searched for | key comes from the PUF, never stored | tested in simulation, 24 bits for now |
| fake or replayed commands | AES-GCM tag and a counter on every command | core tested, command path planned |
| link lost | motors stop after about 500 ms | planned |
| packet sizes and timing give away motion | same size packets at a constant rate | planned |

Jamming, side-channel attacks and an attacker loading their own bitstream are out of
scope. [`PROJECT_BRIEF.md`](PROJECT_BRIEF.md) has the full list and the reasons.

## status

| phase | what | state |
|---|---|---|
| 0 | security cores, testbenches, Python models | done in simulation and synthesis, AES-GCM also on the board |
| 1 | camera to a live picture | next |
| 2 | AES-GCM in the camera pipeline | planned |
| 3 | Wi-Fi link, HELLO exchange, constant rate packets | planned |
| 4 | PUF and TRNG measured on real boards, BCH code | planned |
| 5 | chassis, encrypted commands, failsafe | planned |
| 6 | benchmarks and security tests | planned |

[`term_1_demo/`](term_1_demo/README.md) puts the AES-GCM core behind a UART on a Cmod A7: type
a message on the laptop, the FPGA encrypts it, the laptop checks the tag and decrypts it.
It works on the board and passes in simulation. It uses a fixed test key, not the PUF.

## results

Vivado 2026.1, `xc7a35tcpg236-1`, each core on its own with a 100 MHz clock:

| core | what it does | LUT | FF | BRAM36 | Fmax (estimate) |
|---|---|---|---|---|---|
| `aes128_core` | AES-128, one round per clock | 1,284 | 286 | 0 | 151 MHz |
| `ghash` | GCM authentication, one bit per clock | 269 | 521 | 0 | 168 MHz |
| `aes_gcm` | encrypt / decrypt with tag check (AES and GHASH included) | 2,363 | 2,052 | 0 | 118 MHz |
| `motion_detect` | compares 320x240 frames | 192 | 132 | 19 | 143 MHz |
| `puf_keygen` | the whole PUF chain, 1,280 ring oscillators | 5,083 | 903 | 0 | 147 MHz |
| `ro_trng` | random bits from 4 ring oscillators | 13 | 10 | 0 | 313 MHz |
| `trng_health` | stops the output if the random bits look wrong | 43 | 38 | 0 | 199 MHz |
| `session_kdf` | session key and HELLO tags | 762 | 1,158 | 0 | 153 MHz |
| `hello_fsm` | the HELLO exchange, rover and base side | 981 | 1,829 | 0 | 129 MHz |

The first `motion_detect` failed timing at 78 MHz with 24 block RAMs, because Vivado
chained them to make one deep memory. Splitting the frame buffer into 19 banks and adding
a 4 stage pipeline got it to 143 MHz.

### the PUF key

Every ring oscillator runs at a slightly different speed on every chip. Comparing pairs
of them gives bits that belong to that chip, but a few flip from one power-up to the next,
so they need error correction before they can be a key.

[`docs/puf_entropy.md`](docs/puf_entropy.md) works out how many oscillators that takes. With
only a repetition code (what the RTL does now), a 128-bit key needs more than fits on this
FPGA next to the rest of the rover. With a BCH code it is about 500 to 1,500. The final
size depends on how the real boards behave, so it waits for phase 4.

## verification

Every core has a self-checking SystemVerilog testbench. The expected values come from
published test vectors or from the Python models.

1. AES: FIPS-197, NIST SP 800-38A and 32 random vectors
2. AES-GCM: the 4 standard GCM test cases, 349 random vectors (also with the real packet
   shape), 67 Wycheproof vectors, and changed tags, data and headers that must be rejected.
   With random gaps on the input and stalls on the output.
3. motion detection: a still scene with noise, a moving block, a change too small to count
4. PUF, on a model of the oscillators with noise: same chip, other chip, biased chip
5. TRNG health tests: stuck and biased input trips them, 200,000 good samples don't
6. HELLO exchange: forged and replayed messages, lost link, either side rebooting, wrong
   key. A monitor fails the test if an IV is ever used twice.
7. one wrong term in the AES MixColumns and one wrong bit in the GHASH constant, broken on
   purpose, are both caught

## running it

Needs Vivado 2026.1 and Python with the `cryptography` package. The setup is in
[`docs/how_to_test.md`](docs/how_to_test.md), section F. Keep the folder out of OneDrive, Vivado's
simulator fails in there.

```
scripts\run.bat aes_gcm sim       # simulate one core
scripts\run.bat aes128_core       # simulate and synthesize one core
scripts\run_all.bat               # everything: vectors, 14 testbenches, 9 syntheses
```

`run_all.bat` has to end with `*** ALL PASSED ***`.

## layout

```
rtl/common/    aes128_core, aes_sbox, ghash, aes_gcm, ro_cell, ro_trng, trng_health,
               session_kdf, hello_fsm
rtl/rover/     ro_puf, puf_debias, fuzzy_extractor, puf_hash, puf_keygen, motion_detect
tb/            testbenches, oscillator model, IV monitor
model/         python models, vector generators, vectors
constraints/   100 MHz clock for the single core builds
scripts/       simulation and synthesis
term_1_demo/   AES-GCM over UART on the Cmod A7
docs/          progress log, utilization, session protocol, PUF and TRNG notes
```

## notes

- The PUF and TRNG numbers come from a simulated oscillator model. They show that the
  logic works, not how good the real oscillators are. That gets measured in phase 4.
- The cores were built one at a time, so timing for the whole rover can still change.
- `session_kdf` and `hello_fsm` take 1,743 LUTs together, a lot more than planned (200 to 400).
  Most of it is wide registers that are kept twice. [`docs/utilization.md`](docs/utilization.md) has the
  fixes.
