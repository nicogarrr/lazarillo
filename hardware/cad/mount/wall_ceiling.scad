// Soporte de pared/techo para el ancla, con inclinacion 0-30 grados.
// Referencia parametrica, no probada en impresion.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

module bracket() {
    // Placa de pared con cuatro taladros.
    difference() {
        plate_with_holes(mount_plate, 4.2, 6, 4);
        // Ranura de nivel para marcar antes de taladrar.
        translate([-15, -1, -1]) cube([30, 2, 6]);
    }
    // Brazo inclinado que separa el ancla de la pared.
    translate([0, 0, mount_plate[2] / 2])
        rotate([0, -anchor_tilt, 0])
            difference() {
                rounded_box([mount_plate[0] * 0.75, mount_plate[1] * 0.6, 6], 2);
                translate([-10, 0, -10]) cube([20, 60, 20]);
                for (x = [-20, 20])
                    translate([x, 0, -4]) cylinder(d=3.4, h=12);
            }
    // Cuna para la caja del ancla, separada anchor_gap de la pared.
    translate([0, 0, anchor_gap])
        difference() {
            rounded_box([anchor_case[0] + 4, anchor_case[1] + 4, 8], 2);
            translate([2, 2, 2])
                rounded_box([anchor_case[0], anchor_case[1], 10], 1.5);
        }
}

bracket();
