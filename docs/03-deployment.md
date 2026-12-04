# Deployment: siting, orientation, calibration

## Choosing the spot

The sensor measures everything, which means everything you put near it becomes
part of your data. In rough order of how much trouble they cause:

| Keep away from | Suggested distance |
|---|---|
| Parked or moving vehicles | 30 m+ |
| Buildings with rebar or steel frame | 30 m+ (the manual says 100 ft of cable minimum) |
| Buried water, gas, or electrical service | 10 m+ |
| Chain-link or wire fencing, gates, posts | 10 m+ |
| Overhead power, transformers, solar inverters | as far as you can manage |
| Your own base station, power bank, and phone | the full 50 ft — that is what the cable is for |

Sloped ground, somewhere that does not pond after rain, and shade if you can
get it. Shade matters more than it sounds: see the temperature note below.

## Setting up the ground pod

1. **Level it.** Three nylon screws in the pod's feet. Use the bubble level in
   the lid recess. Vertical here means pointing at the centre of the Earth,
   and a degree of tilt mixes Z into H.
2. **Point it north.** Rotate the pod until the lid's arrow points at
   *geomagnetic* north by compass — not true north, and not grid north. The
   compass needle already points at geomagnetic north, so just use it directly.
3. **Let it settle.** Thirty minutes minimum before you trust a reading. The
   sensor, the board, and the air inside the pod all need to reach the same
   temperature.
4. **Fine-align.** Start the logger and watch the dashboard. Rotate the pod
   slowly: **H reaches a maximum and E passes through zero** at the correct
   alignment. Rotating a few degrees either way should move E visibly. Lock it
   there and note the orientation.
5. **Repeat step 4 on a different day**, ideally during a geomagnetically
   disturbed period. A single quiet-day alignment can be a degree or two off.

Run the Cat6 away from the pod in a straight line, not a coil, and lay the
excess in a long flat S well away from the sensor.

## Checking the axis map

`config.toml` ships with `h_from = "-z"`, `e_from = "+y"`, `z_from = "+x"`,
which is what the PSWS install manual gives for the standard board
orientation. The printed card holds the board the same way in both the pod and
the PVC sled, so once you have confirmed the mapping it stays valid.

Confirm it like this, at a site you have aligned:

- **H** should be large and positive. At mid-northern latitudes, roughly
  18,000–22,000 nT.
- **E** should be near zero — within a few hundred nT when aligned.
- **Z** should be large and positive (downward) in the northern hemisphere,
  roughly 40,000–50,000 nT at mid-latitudes. South of the magnetic equator it
  is negative.
- **F** should match IGRF for your coordinates to within a percent or so.

If H and E look swapped, swap `h_from` and `e_from`. If a component has the
right magnitude and the wrong sign, flip its sign. If F is right but the
components are nonsense, the problem is the map, not the sensor — the total
field is map-independent, which is what makes it the useful check.

## Checking against IGRF

Put your latitude, longitude, and altitude into the
[IGRF calculator](https://wdc.kugi.kyoto-u.ac.jp/igrf/point/index.html).
It returns the model field for your location: compare its **F** against your
measured F.

- Within ~1%: good.
- Off by a few percent: likely a nearby iron object, or the cycle count in
  `config.toml` not matching what the sensor is actually set to.
- Off by tens of percent: check the gain. `f_nt` scales directly with the
  cycle-count gain, so a 400-vs-200 mismatch shows up as a clean factor of two.

IGRF is a smooth global model and does not know about local crustal anomalies,
so a stable few-hundred-nT offset at a given site is normal and harmless. It is
the *variation* you are recording, not the absolute value.

## What the data should look like

- **Quiet day:** a smooth diurnal variation of roughly 20–50 nT, largest around
  local noon. This is the Sq current system and it is real signal.
- **Geomagnetic storm:** sudden commencement as a sharp step, then hundreds of
  nT of excursion over hours to days, mostly in H.
- **A car arriving:** tens to hundreds of nT, over seconds, then it stays.
- **You walking up to check on it:** a spike that resolves the moment you
  leave. Learn to recognise it so you do not report it as a substorm.
- **A daily cycle that tracks `temp_remote_c`:** that is the pod warming in the
  sun, not the ionosphere. This is why you log remote temperature.

## Temperature, and why burial wins

Surface deployment is the right call for portable work, but be clear about the
cost: the RM3100 and its support electronics drift with temperature, and a pod
on the ground swings 20 °C or more between dawn and mid-afternoon. That drift
lands in the same frequency band as the diurnal geomagnetic variation you came
to measure, and no amount of post-processing fully separates them.

The PSWS standard install buries the sensor in 2" SCH40 PVC with about 10
inches proud of the surface, which puts the sensor in soil that moves a degree
or two a day instead of twenty. `remote_sensor.scad` has a `pvc_sled` and
`pvc_cap` for exactly that, and the card is shared between both housings so
switching does not change your axis map.

If you stay on the surface: shade the pod, use a light colour, and keep
`temp_remote_c` next to your field data in every plot you make.

## Field checklist

- [ ] Pod level, bubble centred
- [ ] Arrow on geomagnetic north, fine-aligned for max H / zero E
- [ ] Cat6 run straight away from the pod, slack laid flat and far
- [ ] Base station at the far end, 50 ft away
- [ ] Nothing ferrous within 10 m that was not there yesterday
- [ ] `clock_offset_s` small and stable on the dashboard
- [ ] GPS fix 3D, satellites in double figures
- [ ] Thirty minutes of thermal settling before the data counts
- [ ] F compared against IGRF, written down with the date
