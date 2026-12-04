// ===========================================================================
// common.scad - shared parts for the magnetometer station enclosures
//
// Units are millimetres.  Everything here is printable without supports on a
// standard FDM machine if you keep the stated orientations.
// ===========================================================================

$fa = 2;
$fs = 0.4;

EPS = 0.01;      // nudge for clean CSG differences
NOZZLE = 0.4;    // used to size press fits

// --- print-fit allowances --------------------------------------------------
FIT_SLIP   = 0.35;   // part should slide together
FIT_SNUG   = 0.15;   // part should need a push
FIT_SCREW  = 0.3;    // clearance hole oversize over nominal screw diameter


// ---------------------------------------------------------------------------
// Rounded rectangular prism, corners rounded in plan only (flat top/bottom so
// it prints without support).
// ---------------------------------------------------------------------------
module rbox(w, d, h, r = 3, center = false) {
    translate(center ? [-w / 2, -d / 2, -h / 2] : [0, 0, 0])
    hull() {
        for (x = [r, w - r], y = [r, d - r])
            translate([x, y, 0]) cylinder(h = h, r = r);
    }
}

// ---------------------------------------------------------------------------
// Open-top tray: outer shell with a cavity of the given wall and floor.
// Origin at the outside front-left-bottom corner.
// ---------------------------------------------------------------------------
module tray(w, d, h, wall = 3, floor_t = 3, r = 4) {
    difference() {
        rbox(w, d, h, r);
        translate([wall, wall, floor_t])
            rbox(w - 2 * wall, d - 2 * wall, h, max(r - wall, 0.6));
    }
}

// ---------------------------------------------------------------------------
// Lid that drops into the tray mouth with a locating lip.
//   w,d,h   match the tray's OUTER size
//   lip_h   how far the lip reaches down inside the tray
// ---------------------------------------------------------------------------
module lid(w, d, wall = 3, lid_t = 3, lip_h = 4, r = 4, slack = FIT_SLIP) {
    rbox(w, d, lid_t, r);
    // locating lip
    translate([wall + slack, wall + slack, lid_t - EPS])
        difference() {
            rbox(w - 2 * (wall + slack), d - 2 * (wall + slack), lip_h,
                 max(r - wall, 0.6));
            translate([2, 2, -EPS])
                rbox(w - 2 * (wall + slack) - 4, d - 2 * (wall + slack) - 4,
                     lip_h + 2 * EPS, max(r - wall - 2, 0.6));
        }
}

// ---------------------------------------------------------------------------
// Gasket groove, cut into the top rim of a tray.  Fill with 3 mm round cord or
// squeeze a bead of neutral-cure silicone into it.
// ---------------------------------------------------------------------------
module gasket_groove(w, d, wall = 3, r = 4, depth = 2.2, width = 3.2) {
    translate([0, 0, -depth])
    difference() {
        offset_rbox(w, d, depth + EPS, r, -(wall - width) / 2);
        offset_rbox(w, d, depth + 2 * EPS, r, -(wall - width) / 2 - width);
    }
}

// helper: an rbox shrunk uniformly in plan by `inset`
module offset_rbox(w, d, h, r, inset) {
    translate([-inset, -inset, 0])
        rbox(w + 2 * inset, d + 2 * inset, h, max(r + inset, 0.5));
}

// ---------------------------------------------------------------------------
// Standoff for a PCB.  Prints as a solid post with a pilot hole for an M2.5 or
// M3 self-tapping screw, or size `hole` for a heat-set insert.
// ---------------------------------------------------------------------------
module standoff(h, od = 6, hole = 2.1) {
    difference() {
        cylinder(h = h, d = od);
        translate([0, 0, -EPS]) cylinder(h = h + 2 * EPS, d = hole);
    }
}

// Four standoffs on a rectangular hole pattern, origin at pattern corner.
module standoff_grid(dx, dy, h, od = 6, hole = 2.1) {
    for (x = [0, dx], y = [0, dy]) translate([x, y, 0]) standoff(h, od, hole);
}

// ---------------------------------------------------------------------------
// Corner screw bosses for lid fixing.  Pair with lid_screw_holes().
// ---------------------------------------------------------------------------
module corner_bosses(w, d, h, inset = 7, od = 7.5, hole = 2.5) {
    for (x = [inset, w - inset], y = [inset, d - inset])
        translate([x, y, 0]) standoff(h, od, hole);
}

module lid_screw_holes(w, d, t, inset = 7, screw = 3.0, head = 6.0,
                       countersink = true) {
    for (x = [inset, w - inset], y = [inset, d - inset])
        translate([x, y, -EPS]) {
            cylinder(h = t + 2 * EPS, d = screw + FIT_SCREW);
            if (countersink)
                translate([0, 0, t - 1.8])
                    cylinder(h = 1.8 + EPS, d1 = screw + FIT_SCREW, d2 = head);
        }
}

// ---------------------------------------------------------------------------
// Cable gland hole.  Defaults suit a PG7 nylon gland (3-6.5 mm cable).
//   PG7  -> 12.5    PG9  -> 15.2    PG11 -> 18.6    PG13.5 -> 20.4
// Nylon glands only near the sensor - the usual brass ones are fine at the
// base station but have no business near a magnetometer.
// ---------------------------------------------------------------------------
module gland_hole(d = 12.5, wall = 3) {
    rotate([-90, 0, 0])
        translate([0, 0, -EPS]) cylinder(h = wall + 2 * EPS, d = d);
}

// ---------------------------------------------------------------------------
// Keystone jack cutout, for a panel-mount RJ45 coupler.
// Standard keystone opening is 14.8 x 16.0 mm.
// ---------------------------------------------------------------------------
module keystone_cutout(wall = 3, w = 14.8, h = 16.0) {
    rotate([-90, 0, 0]) translate([-w / 2, -h / 2, -EPS])
        cube([w, h, wall + 2 * EPS]);
}

// ---------------------------------------------------------------------------
// Louvred vent: slots angled so rain runs off rather than in.  Cut these into
// a side wall, never the top.
// ---------------------------------------------------------------------------
module vent_slots(n = 5, len = 24, slot_h = 2.0, pitch = 5, wall = 3) {
    for (i = [0 : n - 1])
        translate([0, 0, i * pitch])
            rotate([-90 - 25, 0, 0])
                translate([-len / 2, -slot_h / 2, -EPS])
                    cube([len, slot_h, wall / cos(25) + 2 * EPS]);
}

// ---------------------------------------------------------------------------
// Drain holes in a floor.  A box that lies on the ground will get water in it
// sooner or later; the job is to let it straight back out.
// ---------------------------------------------------------------------------
module drain_holes(w, d, floor_t, d_hole = 3.5, inset = 12) {
    for (x = [inset, w - inset], y = [inset, d - inset])
        translate([x, y, -EPS]) cylinder(h = floor_t + 2 * EPS, d = d_hole);
}

// ---------------------------------------------------------------------------
// Feet that lift the box off wet ground.
// ---------------------------------------------------------------------------
// The 1 mm overlap into the floor matters: a foot that only kisses the
// underside gives CGAL a zero-thickness contact and a non-manifold export.
module feet(w, d, h = 4, dia = 14, inset = 14) {
    for (x = [inset, w - inset], y = [inset, d - inset])
        translate([x, y, -h]) cylinder(h = h + 1, d1 = dia - 3, d2 = dia);
}

// ---------------------------------------------------------------------------
// North index: an arrow and the letter N, engraved or raised.
// Cut it into the lid AND the base so the two can never be reassembled 180
// degrees out - that mistake costs you a whole deployment.
// ---------------------------------------------------------------------------
module north_arrow(len = 22, w = 8, t = 1.0, label = true) {
    linear_extrude(height = t) {
        polygon([[0, 0], [-w / 2, -w * 0.7], [0, -w * 0.25],
                 [w / 2, -w * 0.7]]);
        translate([-0.9, -len * 0.5]) square([1.8, len * 0.5]);
    }
    if (label)
        translate([0, -len - 4.5, 0])
            linear_extrude(height = t)
                text("N", size = 6, halign = "center", valign = "center",
                     font = "Liberation Sans:style=Bold");
}

// ---------------------------------------------------------------------------
// Recess for a 12 mm round bullseye bubble level (the cheap stick-on kind).
// ---------------------------------------------------------------------------
module bubble_recess(d = 12.5, depth = 5.5) {
    translate([0, 0, -depth]) cylinder(h = depth + EPS, d = d);
}

// ---------------------------------------------------------------------------
// Engraved text helper, for labelling ports.
// ---------------------------------------------------------------------------
module engrave(txt, size = 4, depth = 0.6) {
    translate([0, 0, -depth + EPS])
        linear_extrude(height = depth)
            text(txt, size = size, halign = "center", valign = "center",
                 font = "Liberation Sans");
}
