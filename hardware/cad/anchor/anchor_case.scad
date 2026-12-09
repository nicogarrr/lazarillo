// Caja del ancla UWB (MaUWB/Makerfabs 73x33x12 mm). Referencia, no probada.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

part = "case";
size = anchor_case;

module body() {
    difference() {
        rounded_box(size, 2);
        translate([anchor_wall, anchor_wall, anchor_wall])
            rounded_box([size[0] - 2 * anchor_wall,
                         size[1] - 2 * anchor_wall,
                         size[2] - lid_t], 1.5);
        // Ventana de antena en el lado -X.
        translate([-eps, size[1] / 2 - 10, size[2] / 2 - 6])
            cube([anchor_wall + 2 * eps, 20, 12]);
        // Pasacables USB-C en el lado +X.
        translate([size[0] - anchor_wall - eps, size[1] / 2 - 5, 2])
            cube([anchor_wall + 2 * eps, 10, 6]);
        // Dos tornillos de montaje.
        for (y = [7, size[1] - 7])
            translate([size[0] / 2, y, -eps])
                cylinder(d=3.4, h=3 * anchor_wall);
    }
}

module lid() {
    rounded_box([size[0], size[1], lid_t], 2);
    translate([anchor_wall, anchor_wall, -lid_t + eps])
        rounded_box([size[0] - 2 * anchor_wall,
                     size[1] - 2 * anchor_wall, lid_t], 1.5);
}

if (part == "case") body();
else if (part == "lid") lid();
else { body(); translate([0, size[1] + 5, 0]) lid(); }
