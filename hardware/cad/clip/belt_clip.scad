// Clip de cinturon para el tag. Referencia, no probada.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

module belt_clip() {
    difference() {
        union() {
            rounded_box([44, 34, 5], 3);
            translate([0, -18, 2])
                rounded_box([44, 6, 12], 3);
        }
        // Hueco para cinturon de 40x4 mm.
        translate([0, -18, 8])
            cube([belt_w + 0.6, belt_t + 0.6, 14], center=true);
        // Cavidad para el tag.
        translate([0, 2, 1.5])
            rounded_box([tag_slim[0] + clearance, tag_slim[1] + clearance, 6], 2);
        // Dos taladros M3.
        for (x = [-14, 14])
            translate([x, 2, -1])
                cylinder(d=3.4, h=8);
    }
}

belt_clip();
