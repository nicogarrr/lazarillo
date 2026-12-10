// Dock de carga pogo + imanes. Referencia, no probada.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

module dock() {
    difference() {
        rounded_box([dock[0], dock[1], dock[2]], 4);
        // Cavidad para el tag.
        translate([0, 0, dock[2] - 3])
            rounded_box([tag_slim[0] + clearance, tag_slim[1] + clearance, 6], 2);
        // Cuatro pogo pads (2 de carga, 2 de deteccion).
        for (x = [-pogo_pitch / 2, pogo_pitch / 2])
            for (y = [-pogo_pitch / 2, pogo_pitch / 2])
                translate([x, y, dock[2] - 4])
                    cylinder(d=2.2, h=8);
        // Imanes de alineacion.
        for (x = [-18, 18])
            translate([x, 0, -eps])
                cylinder(d=magnet_d, h=magnet_h + 2 * eps);
        // Pasacables USB-C.
        translate([dock[0] / 2 - 4, 0, 2])
            cube([8, 12, 6], center=true);
    }
}

dock();
