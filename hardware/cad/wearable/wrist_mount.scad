// Soporte de pulsera para el tag slim. Referencia, no probada.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

module wrist_mount() {
    difference() {
        rounded_box([wrist_case[0], wrist_case[1], 5], 6);
        // Cavidad para el tag.
        translate([0, 0, 1.5])
            rounded_box([tag_slim[0] + clearance, tag_slim[1] + clearance, 6], 2);
        // Ranuras para correa de 20/22 mm.
        for (x = [-wrist_case[0] / 2 + 5, wrist_case[0] / 2 - 5])
            translate([x, 0, 0])
                cube([strap_w, wrist_case[1] + 4, 12], center=true);
        // Pasadores de correa.
        for (x = [-lug_gap / 2, lug_gap / 2])
            translate([x, 0, -1])
                cylinder(d=spring_bar_d + 0.4, h=8, center=true);
    }
}

wrist_mount();
