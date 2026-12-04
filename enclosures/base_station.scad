// ===========================================================================
// base_station.scad - housing for the Pi 4 + local extender HAT + 5" DSI
// touchscreen + BE-280 GPS, sized to lie flat on the ground with the screen up.
//
//   PART = "tray" | "lid" | "panel" | "gps_cradle" | "battery_tray" | "all"
//
// Design intent
//   * Only two cables leave the box: Cat6 to the remote sensor (through an
//     RJ45 keystone coupler) and USB-C power (through a nylon gland).  No Pi
//     port cutouts, so nothing has to line up with ports you cannot measure
//     until the display is mounted.
//   * The display is captured between the lid bezel and four floor posts, so
//     you do not depend on its mounting-hole pattern.
//   * The GPS sits in its own bay under a 1.2 mm radome window - thin PETG is
//     effectively transparent at L-band, and the module keeps sky view with
//     the lid closed.
//   * It lies on the ground: lid overhangs, gasket groove, drain holes,
//     feet, and vents that face down-and-out rather than up.
//
// MEASURE THESE BEFORE PRINTING - the defaults are good estimates, not gospel.
// ===========================================================================

include <common.scad>

PART = "all";          // <<< set this, or use the command line: -D PART='"lid"'

// --- measured parts --------------------------------------------------------
DISP_W      = 121.1;   // Hosyond 5" DSI module outline, long axis
DISP_D      =  77.9;   // ... short axis
DISP_T      =   6.0;   // glass face to back of PCB, not counting the Pi
DISP_ACT_W  = 108.0;   // active area
DISP_ACT_D  =  64.8;
STACK_T     =  34.0;   // display back -> top of the HAT, measure your stack
                       //   display PCB + kit standoffs (~5) + Pi (1.4) +
                       //   GPIO header (8.5) + HAT (1.6) + clearance

GPS_W       =  28.0;   // BE-280 module footprint (with its plastic shell)
GPS_D       =  28.0;
GPS_T       =  10.0;

// --- enclosure -------------------------------------------------------------
WALL        =   3.0;
FLOOR       =   3.0;
LID_T       =   3.0;
RADIUS      =   5.0;
BEZEL       =   5.0;   // how far the lid overlaps the display edge

BAY_W       =  48.0;   // width of the GPS / accessory bay beside the display
GAP         =   3.0;   // clearance around the display module

IN_W = DISP_W + 2 * GAP + BAY_W;          // internal width
IN_D = DISP_D + 2 * GAP;                  // internal depth
IN_H = max(STACK_T + DISP_T + 4, 44);     // internal height

W = IN_W + 2 * WALL;
D = IN_D + 2 * WALL;
H = IN_H + FLOOR;

LIP_H       =   5.0;
SCREW       =   3.0;   // M3 lid screws into printed bosses
BOSS_INSET  =   7.5;

GLAND_D     =  12.5;   // PG7 nylon gland for the USB-C lead
USE_VENTS   = true;    // louvres on the low side; turn off for wetter sites
USE_FEET    = true;    // skip the feet if you are bolting on the battery tray

// --- battery tray ----------------------------------------------------------
BATT_W      = 160.0;   // MEASURE your Anker Zolo 20000 - this is an estimate
BATT_D      =  82.0;
BATT_T      =  25.0;

// positions -----------------------------------------------------------------
DISP_X = WALL + GAP;                 // display origin inside the box
DISP_Y = WALL + GAP;
BAY_X  = DISP_X + DISP_W + GAP;      // equipment bay origin


// ===========================================================================
//  TRAY
// ===========================================================================
module bs_tray() {
    difference() {
        union() {
            tray(W, D, H, WALL, FLOOR, RADIUS);
            // lid screw bosses
            corner_bosses(W, D, H - LID_T, BOSS_INSET, 8.0, 2.5);
            // mid-span bosses: a 190 mm lid will bow without them
            for (x = [W / 2]) for (y = [BOSS_INSET, D - BOSS_INSET])
                translate([x, y, 0]) standoff(H - LID_T, 8.0, 2.5);

            // four posts that press the display up into the lid bezel
            disp_post_h = H - LID_T - DISP_T - 0.4;
            for (x = [DISP_X + 9, DISP_X + DISP_W - 9])
                for (y = [DISP_Y + 9, DISP_Y + DISP_D - 9])
                    translate([x, y, FLOOR - 0.8])
                        cylinder(h = disp_post_h - FLOOR + 0.8, d1 = 9, d2 = 7);

            // GPS cradle floor boss + accessory posts in the bay
            translate([BAY_X + BAY_W / 2 - 9, D / 2 - 9, FLOOR - 0.8])
                for (x = [0, 18], y = [0, 18])
                    translate([x, y, 0]) standoff(6.8, 5.5, 2.1);

            // accessory rail for the FT232RL adapter and cable ties
            for (y = [WALL + 10, D - WALL - 10])
                translate([BAY_X + 8, y, FLOOR - 0.8]) standoff(6.8, 5.5, 2.1);
        }

        // --- openings ---
        // Cat6 in, through an RJ45 keystone coupler, low on the left wall
        translate([0, D / 2, FLOOR + 13]) rotate([0, 0, 0])
            translate([0, -EPS, 0]) rotate([0, 90, 0])
                translate([0, 0, -EPS])
                    linear_extrude(WALL + 2 * EPS)
                        square([16.0, 14.8], center = true);

        // USB-C power gland on the right wall
        translate([W - WALL - EPS, D / 2, FLOOR + 13])
            rotate([0, 90, 0]) cylinder(h = WALL + 2 * EPS, d = GLAND_D);

        // louvres on the back wall
        if (USE_VENTS)
            translate([W * 0.33, D - WALL - EPS, FLOOR + 6])
                vent_slots(4, 26, 2.0, 5, WALL + 2 * EPS);

        // drains and the gasket groove
        drain_holes(W, D, FLOOR, 3.5, 16);
        translate([0, 0, H]) gasket_groove(W, D, WALL, RADIUS, 2.2, 3.2);

        // labels
        translate([W / 2, 6.0, FLOOR - EPS]) rotate([0, 0, 0])
            translate([0, 0, 0]) engrave("MAGSTATION", 5, 0.6);
    }

    if (USE_FEET) feet(W, D, 4, 14, 16);
}


// ===========================================================================
//  LID  - display window, GPS radome, bezel
// ===========================================================================
module bs_lid() {
    difference() {
        lid(W, D, WALL, LID_T, LIP_H, RADIUS);

        // display aperture: active area plus a hair, so the bezel lands on the
        // black border of the panel and not on pixels
        translate([DISP_X + (DISP_W - DISP_ACT_W) / 2 - 0.5,
                   DISP_Y + (DISP_D - DISP_ACT_D) / 2 - 0.5, -EPS])
            rbox(DISP_ACT_W + 1, DISP_ACT_D + 1, LID_T + 2 * EPS, 2);

        // Thin the lid over the GPS bay to make a radome window.  Recess it
        // from the INSIDE so the outer face stays flat and sheds water.
        translate([BAY_X + 2, D / 2 - 22, -EPS])
            rbox(BAY_W - 4, 44, LID_T - 1.2 + EPS, 3);

        lid_screw_holes(W, D, LID_T, BOSS_INSET, SCREW, 6.2, true);
        translate([W / 2, BOSS_INSET, -EPS])
            cylinder(h = LID_T + 2 * EPS, d = SCREW + FIT_SCREW);
        translate([W / 2, D - BOSS_INSET, -EPS])
            cylinder(h = LID_T + 2 * EPS, d = SCREW + FIT_SCREW);

        // label the radome so nobody puts a sticker over it
        translate([BAY_X + BAY_W / 2, D / 2 + 26, LID_T])
            engrave("GPS", 4.5, 0.5);
    }

    // a shallow ridge around the display aperture keeps water off the glass
    translate([DISP_X + (DISP_W - DISP_ACT_W) / 2 - 3.5,
               DISP_Y + (DISP_D - DISP_ACT_D) / 2 - 3.5, LID_T - EPS])
        difference() {
            rbox(DISP_ACT_W + 7, DISP_ACT_D + 7, 1.2, 3);
            translate([1.5, 1.5, -EPS])
                rbox(DISP_ACT_W + 4, DISP_ACT_D + 4, 1.2 + 2 * EPS, 2);
        }
}


// ===========================================================================
//  GPS CRADLE - holds the BE-280 flat, antenna up, under the radome
// ===========================================================================
module gps_cradle() {
    base_w = GPS_W + 6;
    base_d = GPS_D + 6;
    difference() {
        union() {
            rbox(base_w, base_d, 3, 2);
            // walls that capture the module
            difference() {
                translate([0, 0, 3 - EPS]) rbox(base_w, base_d, GPS_T + 2, 2);
                translate([3, 3, 3 - EPS])
                    rbox(GPS_W + FIT_SLIP, GPS_D + FIT_SLIP, GPS_T + 3, 1);
                // cable exit
                translate([-EPS, base_d / 2 - 4, 3 + 2])
                    cube([base_w + 2 * EPS, 8, GPS_T]);
            }
        }
        // mounting holes matching the posts in the tray bay (18 mm square)
        translate([base_w / 2 - 9, base_d / 2 - 9, -EPS])
            for (x = [0, 18], y = [0, 18])
                translate([x, y, 0]) cylinder(h = 3 + 2 * EPS, d = 3.3);
    }
}


// ===========================================================================
//  PORT PANEL - optional blank you can drill to suit, if you later decide you
//  do want a Pi port brought out.  Screws over a cut-out you make yourself.
// ===========================================================================
module port_panel() {
    difference() {
        rbox(60, 26, 3, 3);
        for (x = [5, 55]) translate([x, 13, -EPS])
            cylinder(h = 3 + 2 * EPS, d = 3.3);
    }
}


// ===========================================================================
//  BATTERY TRAY - bolts under the box, holds the power bank, raises the whole
//  station off wet ground.
// ===========================================================================
module battery_tray() {
    tw = BATT_W + 2 * WALL + 1;
    td = BATT_D + 2 * WALL + 1;
    th = BATT_T * 0.6 + FLOOR;   // open cradle, a strap holds the bank in
    difference() {
        union() {
            tray(tw, td, th, WALL, FLOOR, RADIUS);
            feet(tw, td, 5, 16, 16);
            // bosses that the box bolts down onto
            for (x = [16, tw - 16], y = [16, td - 16])
                translate([x, y, FLOOR - 0.8]) standoff(6.8, 9, 2.5);
        }
        // strap slots through the floor - run a hook-and-loop strap under the
        // bank and back over the top
        for (x = [tw * 0.28, tw * 0.72])
            for (y = [WALL + 5, td - WALL - 5])
                translate([x, y, -EPS])
                    hull() for (dx = [-9, 9])
                        translate([dx, 0, 0])
                            cylinder(h = FLOOR + 2 * EPS, d = 4);
        // ventilation / drainage - a power bank in a sealed box is a bad idea
        for (x = [tw * 0.3, tw * 0.5, tw * 0.7])
            for (y = [td * 0.3, td * 0.5, td * 0.7])
                translate([x, y, -EPS]) cylinder(h = FLOOR + 2 * EPS, d = 6);
        // cable exit for the USB-C lead
        translate([tw - WALL - EPS, td / 2, FLOOR + 7])
            rotate([0, 90, 0]) cylinder(h = WALL + 2 * EPS, d = 12);
    }
}


// ===========================================================================
//  layout
// ===========================================================================
if (PART == "tray")              bs_tray();
else if (PART == "lid")          bs_lid();
else if (PART == "gps_cradle")   gps_cradle();
else if (PART == "panel")        port_panel();
else if (PART == "battery_tray") battery_tray();
else {
    bs_tray();
    translate([0, D + 15, 0]) bs_lid();
    translate([W + 15, 0, 0]) gps_cradle();
    translate([W + 15, 60, 0]) port_panel();
    translate([0, -(BATT_D + 2 * WALL + 1) - 15, 0]) battery_tray();
}
