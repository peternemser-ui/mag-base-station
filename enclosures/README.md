# Enclosures

Parametric OpenSCAD. Two housings: a base station box for the Pi, display and
GPS, and a remote sensor housing in two flavours — a free-standing ground pod
and a sled for the standard buried PVC install.

Preview renders of every part are in `preview/`. STLs are **not** committed —
they are generated output, and the defaults are estimates you are going to
change. Fill in [docs/04-measurements.md](../docs/04-measurements.md) first,
then render what you need:

```bash
openscad -o stl/base_station_tray.stl -D 'PART="tray"' base_station.scad
```

or all of them at once:

```bash
for p in tray lid gps_cradle panel battery_tray; do
    openscad -o "stl/base_station_$p.stl" -D "PART=\"$p\"" base_station.scad
done
for p in pod pod_lid card pvc_sled pvc_cap; do
    openscad -o "stl/remote_sensor_$p.stl" -D "PART=\"$p\"" remote_sensor.scad
done
```

Every part has been rendered and checked for manifoldness at the default
parameters. Open any `.scad` with no `-D` and you get all its parts laid out
together.

---

## Parts

### `base_station.scad`

| `PART` | Print time ≈ | Notes |
|---|---|---|
| `tray` | 10–14 h | The main box. Prints open-side-up, no supports. |
| `lid` | 3–4 h | Display bezel, GPS radome window. Flat side down. |
| `gps_cradle` | 25 min | Holds the BE-280 flat under the radome. |
| `panel` | 10 min | Blank cover, in case you later want a Pi port brought out. |
| `battery_tray` | 6–8 h | Bolts underneath; holds the power bank and lifts the box off wet ground. |

Only two cables leave the box: Cat6 through an RJ45 keystone coupler on one
side, USB-C power through a PG7 gland on the other. There are no Pi port
cutouts on purpose — port positions depend on how the display kit's standoffs
land, which you cannot know until it is assembled, and a box with no holes is
a box that stays dry.

The display is captured between the lid bezel and four posts rising from the
floor, so you do not need to match its mounting-hole pattern. The GPS sits
under a 1.2 mm window recessed from the inside, which keeps the outer surface
flat and sheds water; thin PETG is effectively transparent at L-band.

### `remote_sensor.scad`

| `PART` | Print time ≈ | Notes |
|---|---|---|
| `card` | 20–30 min | PCB carrier. **Print this first** and check it against the board. |
| `pod` | 6–9 h | Ground pod body. Levelling feet, stake ears, gland. |
| `pod_lid` | 1.5 h | North arrow, bubble-level recess, domed to shed rain. |
| `pvc_sled` | 3–4 h | Carries the card inside 2" SCH40 PVC for a buried install. |
| `pvc_cap` | 1.5 h | Pipe cap with gland, north index fin, bubble seat. |

The card bolts down with the same two screws and the same hole spacing in both
the pod and the sled, holding the board in an identical attitude. That means
the axis map you calibrate once stays valid if you move from a portable
surface setup to a permanent buried one.

The card has a 6 mm index hole near the top of its backbone. Line it up with
the housing's N mark every time you reassemble — the whole point is that the
board goes back exactly as it came out.

---

## Materials and hardware

**Filament: PETG or ASA.** Not PLA. A box in direct sun reaches 60 °C+ and PLA
sags. ASA is better outdoors if your printer can manage it; PETG is the
practical choice and is fine for a season.

**No metal-filled or carbon-filled filament anywhere near the sensor.**

| | Base station | Sensor pod |
|---|---|---|
| Screws | M3 stainless or nylon, 10–16 mm | **Nylon only**, M3 × 12 and M5 × 25 for the feet |
| Gland | PG7 (power), any material | PG9 **nylon** |
| RJ45 | Keystone coupler, panel mount | — |
| Gasket | 3 mm silicone cord, or a bead of neutral-cure silicone in the groove | same |
| Level | 12 mm stick-on bullseye | 12 mm stick-on bullseye |
| Stakes | — | nylon or fibreglass, 8 mm |

A single steel M3 screw 30 mm from the RM3100 is worth hundreds of nanotesla —
more than the geomagnetic storm you are trying to record. Brass is not
ferromagnetic and is electrically fine, but nylon removes the question
entirely, and nylon screws self-tap into printed bosses perfectly well.

## Print settings

| Setting | Value | Why |
|---|---|---|
| Layer height | 0.2 mm | |
| Walls | 4 perimeters | Water resistance comes from wall count, not infill |
| Top/bottom | 5 layers | Same reason |
| Infill | 20–25 % gyroid | |
| Supports | None needed | Everything is designed to print flat-side-down |
| Seam | Random or rear | A seam line in a gasket groove is a leak path |

Print the gasket-groove faces slowly. If your first layer squish is heavy the
groove comes out shallow, and the lid will not seal.

## Assembly order

**Base station**

1. Fit the keystone coupler and the gland into the tray walls.
2. Screw the GPS cradle to the four posts in the bay; clip the BE-280 in,
   antenna face up, cable out of the side slot.
3. Cable-tie the FT232RL to the accessory posts.
4. Assemble display + Pi + HAT as one stack, outside the box.
5. Lower the stack in, display face up, resting on the four posts.
6. Cord or silicone into the gasket groove.
7. Lid on, six M3 screws, display aperture over the panel.

**Sensor pod**

1. Slide the board down into the card's groove, tall components facing out.
2. Two nylon M3 through the card's base into the pod floor.
3. Nylon gland into the pod wall, Cat6 through it, plug into the board's RJ45,
   leave a drip loop inside.
4. Gasket cord into the rim groove.
5. Lid on, three nylon M3, arrow aligned with the N on the pod body.
6. Three M5 nylon levelling screws into the feet.
7. Stick the bubble level into the lid recess.

## Changing the design

Most of what you will want to change is in the parameter block at the top of
each file. A few things worth knowing if you go further:

- Posts that rise from a floor overlap it by 0.8 mm deliberately. A post that
  only touches the surface gives CGAL a zero-thickness contact and the export
  comes out non-manifold.
- Same reason the pod's lid bosses sink 0.7 mm into the wall instead of
  sitting tangent to it, and why the sled uses a part-cylindrical shell rather
  than radial ribs meeting at the axis.
- `common.scad` holds the shared modules — rounded boxes, gasket grooves,
  glands, vents, drains, the north arrow. Change a fit allowance there
  (`FIT_SLIP`, `FIT_SNUG`, `FIT_SCREW`) and every part follows.
