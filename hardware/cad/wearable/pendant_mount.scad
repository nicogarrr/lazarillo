// Colgante con argolla y cierre de seguridad COTS. Referencia, no probada.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

module pendant_mount() {
    difference() {
        rounded_box([pendant_case[0], pendant_case[1], 6], 5);
        translate([0, 0, 1.5])
            rounded_box([tag_slim[0] + clearance, tag_slim[1] + clearance, 7], 2);
        // Argolla para cordon de 3 mm.
        translate([0, pendant_case[1] / 2 - 3, 0])
            rotate([90, 0, 0])
                cylinder(d=lanyard_hole_d, h=10, center=true);
        // Alojamiento para cierre de seguridad (no incluido).
        translate([0, -pendant_case[1] / 2 + 4, 0])
            cube([10, 4, 8], center=true);
    }
}

pendant_mount();
