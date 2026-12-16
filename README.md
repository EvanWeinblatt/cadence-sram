# 12-bit SRAM design and verification

A 2 × 6 SRAM array with 6T bit cells in Cadence Virtuoso using gpdk045. The design includes row and column decoders, differential bitlines, precharge and equalization, a write driver, a sense amplifier, and an output latch.

I checked bit-cell device sizing and address mapping, reviewed readbacks for three data patterns, and independently verified the marked read/write access delays. The nominal Spectre run passed 36 writes and 36 reads at 20 MHz and 1.10 V. The final Assura check reported zero DRC violations and a matching LVS result.

**Original project dates.** The saved Spectre verification results are dated November 26, 2026. The final VLSI report is dated December 1, 2026.

## Source and verification

- [design.py](design.py) generates the Spectre netlist, testbench, address sequence, and circuit data.
- [schematics.il](schematics.il) and [layout.il](layout.il) define the Cadence schematic and layout generation workflows.
- [analyze.py](analyze.py) checks a PSF-ASCII waveform against the expected transaction sequence. [verification.json](verification.json) records the nominal run results.

Run `python design.py` to regenerate the inputs. To simulate, place the licensed gpdk045 Spectre model where the circuit include can resolve it, or update the include to its installed path. Run `sram_testbench.scs` in Spectre with PSF-ASCII output, then pass the waveform to `python analyze.py path/to/tran.tran --output results.json`. Virtuoso, Spectre, Assura, and the PDK are required for the respective Cadence workflows.
