# Measurement worksheet

The enclosures are parametric, and the defaults are educated estimates. Two of
them — the remote board outline and the display-to-HAT stack height — I could
not find published anywhere, so they are the numbers most likely to be wrong.

Measure with calipers, write the values in the right-hand column, then edit
the parameter block at the top of the matching `.scad` file and re-render.

---

## Remote sensor board → `enclosures/remote_sensor.scad`

| Parameter | Default | What to measure | Yours |
|---|---|---|---|
| `BOARD_W` | 35.0 | PCB width, the narrow dimension. This is what has to fit the pipe. | |
| `BOARD_L` | 70.0 | PCB length. Becomes the vertical axis in both housings. | |
| `BOARD_T` | 1.6 | PCB thickness (bare laminate, not over a pad). | |
| `BOARD_CL` | 14.0 | Tallest component on the outward-facing side — the RJ45 jack. | |
| `BOARD_CL2` | 4.0 | Tallest component on the other side. | |

The card holds the board with its tall side facing out, away from the
backbone, so `BOARD_CL2` is the tight one.

**Sanity check before printing:** `BOARD_W` must be under about 44 mm for 2"
SCH40 PVC (52.5 mm ID) and under about 32 mm for 1.5" (40.9 mm ID). The sled
has an `assert()` that stops the render if the card cannot fit `PIPE_ID`,
rather than silently producing a part that will not go in the pipe.

If `BOARD_W` comes out over 44 mm, the pipe route is off the table and you
want the ground pod — increase `POD_ID` to suit.

---

## Base station → `enclosures/base_station.scad`

| Parameter | Default | What to measure | Yours |
|---|---|---|---|
| `DISP_W` | 121.1 | Display module outline, long axis. | |
| `DISP_D` | 77.9 | Display module outline, short axis. | |
| `DISP_T` | 6.0 | Glass face to back of the display PCB, excluding the Pi. | |
| `DISP_ACT_W` | 108.0 | Active (lit) area, long axis. | |
| `DISP_ACT_D` | 64.8 | Active area, short axis. | |
| `STACK_T` | 34.0 | **Assemble the stack first**, then measure: back of the display PCB to the top of the HAT, including the GPIO header. | |
| `GPS_W` / `GPS_D` / `GPS_T` | 28 / 28 / 10 | BE-280 module including its plastic shell. | |
| `BATT_W` / `BATT_D` / `BATT_T` | 160 / 82 / 25 | Anker Zolo 20000 power bank. | |

The published figures for the Hosyond 5" module are 121.1 × 77.9 mm outline
with a 108 × 64.8 mm active area, and those are the defaults. Measure anyway —
a 1 mm error on the active area is the difference between a clean bezel and a
lid edge sitting on live pixels.

`STACK_T` is the one to measure last, with everything actually bolted
together. It sets the internal height of the whole box, and the display posts
are cut to match it. Stack it up, put a straightedge across the HAT, and
measure down to the display's back face.

### Measuring the active area

Power the display, open a white full-screen window, and measure the lit
rectangle — not the glass, and not the black border. The lid aperture is cut
to the active area plus 1 mm, so the bezel lands on the border.

---

## After you have the numbers

```bash
# edit the parameter block at the top of each file, then:
cd enclosures
openscad -o stl/remote_sensor_card.stl -D 'PART="card"' remote_sensor.scad
openscad -o stl/base_station_tray.stl  -D 'PART="tray"' base_station.scad
```

Or just open the `.scad` file in the OpenSCAD GUI, change the numbers, and hit
F6. The `PART` variable at the top selects which piece you get; `"all"` lays
them all out side by side for a look.

**Print the card first.** It is a twenty-minute print and it is the one part
whose fit you can check directly against the real board. Get that right before
committing four hours to the pod.
