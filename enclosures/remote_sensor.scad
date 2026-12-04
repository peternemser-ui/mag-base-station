// ===========================================================================
// remote_sensor.scad - housings for the RM3100 remote extender board.
//
//   PART = "pod" | "pod_lid" | "card" | "pvc_sled" | "pvc_cap" | "all"
//
// Two deployment styles, both supported:
//
//   "pod"      A free-standing ground pod.  Set it on the ground, level it on
//              its three nylon feet, turn it until the arrow points at
//              geomagnetic north.  This is the portable option.
//
//   "pvc_sled" The HamSCI/PSWS standard: the board rides a sled inside a
//              2" SCH40 PVC pipe, buried vertically with ~10" proud of the
//              surface.  Better temperature stability, better long-term data.
//              Print this too - it is a two-hour print and you will want it.
//
// BOTH hold the board in the SAME attitude: standing on edge, long axis
// vertical, same face forward.  That keeps one axis map valid for either
// housing, so you are not re-deriving H/E/Z when you change deployment.
//
// NOTHING FERROUS.  Nylon or nylon-66 screws, nylon gland, nylon or
// fibreglass stakes.  No steel fasteners, no heat-set brass inserts near the
// sensor, no metal-filled or carbon-filled filament.  A single steel M3 screw
// 30 mm from an RM3100 is worth hundreds of nT.
// ===========================================================================

include <common.scad>

PART = "all";

// --- MEASURE the remote extender board before printing ---------------------
BOARD_W   = 35.0;    // across the board, the dimension that must clear the pipe
BOARD_L   = 70.0;    // along the board - becomes the vertical axis
BOARD_T   =  1.6;    // PCB thickness
BOARD_CL  = 14.0;    // component clearance needed on the tall side (RJ45 jack)
BOARD_CL2 =  4.0;    // clearance on the other side

// --- ground pod ------------------------------------------------------------
POD_ID    = 104.0;   // internal diameter
POD_WALL  =   3.0;
POD_FLOOR =   4.0;
POD_IN_H  = BOARD_L + 22;     // headroom for the cable loop above the board
POD_OD    = POD_ID + 2 * POD_WALL;

GLAND_D   =  15.2;   // PG9 nylon gland, 4-8 mm cable - fits a Cat6 jacket
FOOT_M    =   5.0;   // M5 nylon levelling screws
LEVEL_D   =  12.5;   // stick-on bullseye bubble level

// --- PVC sled --------------------------------------------------------------
PIPE_ID   =  52.5;   // 2" SCH40 PVC.  1.5" SCH40 is 40.9 - check BOARD_W fits
PIPE_OD   =  60.3;   // 2" SCH40 outside, for the cap
SLED_L    = BOARD_L + 30;


// ===========================================================================
//  CARD - the board carrier.  Shared by both housings, so the board sits the
//  same way up in either one.  Print one per housing.
// ===========================================================================
SLOT_W   = BOARD_T + 0.45;              // slide fit for the PCB edge
RAIL_T   = 4.5;                         // rail thickness
RAIL_BITE = 1.6;                        // how far the groove cuts into a rail
GAP_X    = BOARD_W + 0.4;               // clear space between the rails
CARD_W   = GAP_X + 2 * RAIL_T;
CARD_D   = 5 + BOARD_CL2 + BOARD_T + 2.5;   // backbone + back clearance + PCB
CARD_H   = BOARD_L + 10;
SLOT_Y   = 5 + BOARD_CL2;               // where the PCB plane sits

// Mount the board with its TALL components (the RJ45 jack) facing out, away
// from the backbone - BOARD_CL2 is all the room there is on the back side.
module card() {
    difference() {
        union() {
            cube([CARD_W, 5, CARD_H]);                    // backbone
            for (x = [0, CARD_W - RAIL_T])                // grooved rails
                translate([x, 0, 0]) cube([RAIL_T, CARD_D, CARD_H]);
            cube([CARD_W, CARD_D, 6]);                    // bottom stop
        }
        // the groove the PCB slides down into - it must bite into BOTH rails
        translate([RAIL_T - RAIL_BITE, SLOT_Y, 6])
            cube([GAP_X + 2 * RAIL_BITE, SLOT_W, CARD_H]);
        // lighten it and let air move around the sensor
        for (z = [18 : 16 : CARD_H - 14])
            translate([CARD_W / 2, -EPS, z])
                rotate([-90, 0, 0]) cylinder(h = 7, d = 14);
        // nylon screws down into the pod floor or the sled spine
        for (x = [RAIL_T + 2.5, CARD_W - RAIL_T - 2.5])
            translate([x, 2.5, -EPS]) cylinder(h = 8, d = 3.4);
        // Index hole: an unmistakable mark for which face is the reference
        // face.  Line it up with the housing's N mark every time, so the axis
        // map you calibrate once stays true for every later reassembly.
        translate([CARD_W / 2, -EPS, CARD_H - 7])
            rotate([-90, 0, 0]) cylinder(h = 5 + 2 * EPS, d = 6);
    }
}


// ===========================================================================
//  GROUND POD
// ===========================================================================
module pod() {
    difference() {
        union() {
            // body
            cylinder(h = POD_FLOOR + POD_IN_H, d = POD_OD);
            // three levelling feet bosses
            for (a = [0, 120, 240])
                rotate([0, 0, a]) translate([POD_OD / 2 + 4, 0, 0])
                    cylinder(h = 16, d = 15);
            // three stake ears
            for (a = [60, 180, 300])
                rotate([0, 0, a]) translate([POD_OD / 2 + 2, 0, 0])
                    hull() {
                        cylinder(h = 7, d = 10);
                        translate([-6, 0, 0]) cylinder(h = 7, d = 16);
                    }
        }
        // cavity
        translate([0, 0, POD_FLOOR]) cylinder(h = POD_IN_H + EPS, d = POD_ID);
        // levelling screw holes - tapped by the nylon screw itself
        for (a = [0, 120, 240])
            rotate([0, 0, a]) translate([POD_OD / 2 + 4, 0, -EPS])
                cylinder(h = 18, d = FOOT_M - 0.5);
        // stake holes
        for (a = [60, 180, 300])
            rotate([0, 0, a]) translate([POD_OD / 2 + 8, 0, -EPS])
                cylinder(h = 9, d = 8.5);
        // cable gland, low on the wall, pointing down-slope
        translate([0, -POD_OD / 2 - EPS, POD_FLOOR + 12])
            rotate([-90, 0, 0]) cylinder(h = POD_WALL + 2 * EPS, d = GLAND_D);
        // card mounting holes - identical pattern to the PVC sled, so the same
        // card drops into either housing the same way up
        for (x = [-CARD_W / 2 + 7, CARD_W / 2 - 7])
            translate([x, SPINE_Y + 2.5, -EPS])
                cylinder(h = POD_FLOOR + 2 * EPS, d = 3.0);
        // gasket groove in the rim
        translate([0, 0, POD_FLOOR + POD_IN_H])
            difference() {
                translate([0, 0, -2.2])
                    cylinder(h = 2.2 + EPS, d = POD_ID + 2 * POD_WALL - 1.4);
                translate([0, 0, -2.2 - EPS])
                    cylinder(h = 2.2 + 3 * EPS, d = POD_ID + 1.4);
            }
        // lid screws
        for (a = [30, 150, 270])
            rotate([0, 0, a]) translate([POD_ID / 2 - 3.8, 0, 0])
                translate([0, 0, POD_FLOOR + POD_IN_H - 12])
                    cylinder(h = 13, d = 2.6);
        // north index, engraved into the body so it survives a scuffed lid
        translate([0, POD_OD / 2 - 1.0, POD_FLOOR + POD_IN_H - 20])
            rotate([90, 0, 0]) engrave("N", 7, 1.0);
    }
    // The lid screw bosses need material to bite into.  Sink them 0.7 mm into
    // the wall rather than leaving them tangent to it - tangent surfaces are
    // what make CGAL hand back a non-manifold mesh.
    for (a = [30, 150, 270])
        rotate([0, 0, a]) translate([POD_ID / 2 - 3.8, 0, POD_FLOOR])
            difference() {
                cylinder(h = POD_IN_H, d = 9);
                translate([0, 0, POD_IN_H - 13])
                    cylinder(h = 13 + EPS, d = 2.6);
            }
}

module pod_lid() {
    difference() {
        union() {
            cylinder(h = 3, d = POD_OD);
            // locating lip
            translate([0, 0, 3 - EPS])
                difference() {
                    cylinder(h = 5, d = POD_ID - FIT_SLIP);
                    translate([0, 0, -EPS])
                        cylinder(h = 5 + 2 * EPS, d = POD_ID - FIT_SLIP - 5);
                }
            // raised north arrow on top
            translate([0, 18, 3 - EPS]) north_arrow(22, 9, 1.4, true);
        }
        // screws
        for (a = [30, 150, 270])
            rotate([0, 0, a]) translate([POD_ID / 2 - 4.5, 0, -EPS]) {
                cylinder(h = 3 + 2 * EPS, d = 3.3);
                translate([0, 0, 3 - 1.6])
                    cylinder(h = 1.6 + EPS, d1 = 3.3, d2 = 6.2);
            }
        // bubble level recess, dead centre
        translate([0, -14, 3]) bubble_recess(LEVEL_D, 2.2);
        // a shallow dish so rain runs off the top instead of pooling
        translate([0, 0, 3 - 0.8])
            cylinder(h = 0.8 + EPS, d1 = POD_OD - 30, d2 = POD_OD - 8);
    }
}


// ===========================================================================
//  PVC SLED  - for the proper buried install in 2" SCH40 pipe
// ===========================================================================
// The card bolts to the sled's base plate with the same two screws it uses in
// the pod, so the board's attitude is identical in either housing.
SPINE_Y = -CARD_D / 2;        // the card's backbone plane
SPINE_T = 4;

module pvc_sled() {
    assert(sqrt(pow(CARD_W / 2, 2) + pow(CARD_D / 2 + SPINE_T, 2))
           < PIPE_ID / 2 - 0.5,
           "card does not fit this pipe - measure BOARD_W or use larger pipe");
    r_out = PIPE_ID / 2 - 0.4;
    r_in = r_out - 2.2;
    difference() {
        union() {
            cylinder(h = 4, d = PIPE_ID - 1.2);          // base plate
            // A part-cylindrical back shell centres the sled in the pipe and
            // stiffens it.  (Radial ribs meeting at the axis share one edge,
            // which is exactly what makes a mesh non-manifold.)
            intersection() {
                difference() {
                    cylinder(h = SLED_L, r = r_out);
                    translate([0, 0, -EPS]) cylinder(h = SLED_L + 2 * EPS, r = r_in);
                }
                translate([-r_out - 1, -r_out - 1, 0])
                    cube([2 * r_out + 2, r_out + 1 + SPINE_Y, SLED_L]);
            }
            // spine behind the card's backbone, so it cannot flex
            translate([-CARD_W / 2, SPINE_Y - SPINE_T, 0])
                cube([CARD_W, SPINE_T, SLED_L]);
        }
        // the same two card screws as the pod floor
        for (x = [-CARD_W / 2 + 7, CARD_W / 2 - 7])
            translate([x, SPINE_Y + 2.5, -EPS])
                cylinder(h = 4 + 2 * EPS, d = 3.0);
        // drain and cable path straight through the base plate
        translate([0, 6, -EPS]) cylinder(h = 4 + 2 * EPS, d = 14);
        // weight saving in the spine
        for (z = [20 : 25 : SLED_L - 25])
            translate([0, SPINE_Y - SPINE_T - EPS, z])
                rotate([-90, 0, 0]) cylinder(h = SPINE_T + 2 * EPS, d = 16);
    }
}

// Cap for the top of the pipe: sheds rain, carries the gland and the north
// index mark you rotate the whole pipe against.
module pvc_cap() {
    cap_id = PIPE_OD + FIT_SLIP + 0.4;
    cap_od = cap_id + 2 * 3;
    difference() {
        union() {
            cylinder(h = 30, d = cap_od);
            translate([0, 0, 30 - EPS])
                cylinder(h = 8, d1 = cap_od, d2 = cap_od - 10);
            // index fin - line this up with geomagnetic north
            translate([0, cap_od / 2 - 1, 0])
                linear_extrude(height = 38) polygon([[-2, 0], [2, 0], [0, 5]]);
        }
        translate([0, 0, -EPS]) cylinder(h = 30 + EPS, d = cap_id);
        // gland for the Cat6, angled down so water cannot track in
        translate([0, -cap_od / 2 - EPS, 34])
            rotate([-90, 0, 0]) cylinder(h = 4 + 2 * EPS, d = GLAND_D);
        // bubble level seat on the flat top
        translate([0, 0, 38]) bubble_recess(LEVEL_D, 2.2);
        translate([0, cap_od / 2 - 1.4, 20]) rotate([90, 0, 0]) engrave("N", 7, 1.0);
    }
}


// ===========================================================================
if (PART == "pod")           pod();
else if (PART == "pod_lid")  pod_lid();
else if (PART == "card")     card();
else if (PART == "pvc_sled") pvc_sled();
else if (PART == "pvc_cap")  pvc_cap();
else {
    pod();
    translate([POD_OD + 20, 0, 0]) pod_lid();
    translate([0, POD_OD + 25, 0]) card();
    translate([POD_OD + 20, POD_OD + 25, 0]) pvc_sled();
    translate([2 * POD_OD + 50, POD_OD + 25, 0]) pvc_cap();
}
