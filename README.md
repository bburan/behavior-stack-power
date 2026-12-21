# Stack power box (REV A)

Takes one 12, 24 or 28 V DC supply and feeds a stack of strobe and relay boxes through the 2x20 stacking header.

| Header pins | Net | What it is |
|---|---|---|
| 3-4 | STB_BUS | strobe clock, driven by this box |
| 7-16, 25-32 | GND | signal ground |
| 19-22 | +5V | isolated, filtered, 2 A |
| 33-34, 37-38 | GNDPWR | load ground, isolated from GND |
| 35-36 (AUX1) | +12V | light and solenoid, 2 A |
| 39-40 (AUX2) | VIN | the input voltage, for the pellet dispenser (28 V supply only) |

| Supply | 12 V rail | Dispenser |
|---|---|---|
| 28 V | 12.1 V | works |
| 24 V | 12.1 V | gets only 24 V |
| 12 V | about 11.5 V at 1 A | gets only 12 V |

Board: 72 x 62 mm, 4 layers, same outline and header as the strobe box. Four M3 holes at
(13.3, 55.5), (67.5, 58.5), (61.6, 19.0) and (13.3, 13.3) mm from the back-left corner, shared with the relay box.
The two right-hand holes also match the first strobe boards (REV F); the left ones do not. Signal ground and load ground are
separate copper areas on every layer, at least 0.5 mm apart (3 mm over most of the board). Not ordered or tested yet.

Rules for use
- 30 V maximum, centre positive. A reversed supply trips the fuse F1, but may still destroy U1.
- Do not plug a 5 V adapter into a strobe box in the same stack: two 5 V sources and two strobe drivers would fight.
- Power off before stacking.
- The total input current is limited by the jack and fuse to 3 A, less when warm.

## Simulation

`python sim/run_all.py` (needs numpy and KiCad). The circuit is read from the schematic. It covers plugging in a live
supply, 12 V ripple and dropout, the 5 V rail under pulsed strobe load, the strobe source, and a reversed supply.

`python sim/loadstep.py`: the 12 V rail when loads switch. TI has no SPICE model of U1, so this uses an averaged model fitted
to the measured load step in the datasheet, then varied (loop gain x0.5 to x3, capacitor tolerance). Worst dip for a 1 A step
is 0.29 V, with no ringing.

`python sim/full_stack.py` (about 3 minutes): this box plus three real strobe boxes, read from both schematics. A covered
sensor reads 3.1 mV when the other three sensors of its box are lit (0.15 mV when they are dark), against about 1380 mV lit. With
a 5 V adapter instead of this box the figures are 3.3-3.7 mV and up to 0.8 mV, so the power box adds no error.

Not covered: noise through the isolation barrier (1 nF in U2), fast switching effects in U1 that an averaged model
cannot show, and heat.

U1 is expected to carry about 1 A (light 0.73 A, solenoid 0.23 A). Check its temperature on the first board before
running it near 2 A.

## Ideas for a future revision

- **Remove the strobe circuit** (U3, U4, D4, J2 and the parts around them). It is here only because strobe box REV F
  makes the strobe only when its own 5 V adapter is plugged in. If a later strobe box gets a jumper or switch to
  make it the master, this box no longer needs it. Do not mix: two masters would fight over STB_BUS.
