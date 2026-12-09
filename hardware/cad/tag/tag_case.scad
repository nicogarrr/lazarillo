// Caja del tag Lazarillo. Referencia parametrica, NO probada en impresion.
// part = "case" | "lid" | "both"; rugged = true para junta/pogo.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

part = "case";
rugged = false;
size = rugged ? tag_rugged : tag_slim;

module case_body() {
    difference() {
        rounded_box(size, fillet);
        translate([wall, wall, wall])
            rounded_box([size[0] - 2 * wall, size[1] - 2 * wall, size[2] - lid_t], fillet);
        // Ventana/keepout de antena en el lado -X.
        translate([-eps, size[1] / 2 - antenna_window[1] / 2,
                   size[2] / 2 - antenna_window[0] / 2])
            cube([wall + 2 * eps, antenna_window[1], antenna_window[0]]);
        // Boton SOS, LED y venteo del barometro en la tapa superior.
        translate([size[0] / 2, size[1] / 2, size[2] - eps])
            cylinder(d=button_d, h=wall + 2 * eps);
        translate([size[0] * 0.28, size[1] / 2, size[2] - eps])
            cylinder(d=led_d, h=wall + 2 * eps);
        translate([size[0] * 0.72, size[1] / 2, size[2] - eps])
            cylinder(d=vent_d, h=wall + 2 * eps);
        // Pogo de carga en la cara inferior.
        translate([size[0] / 2, size[1] / 2, -eps])
            cylinder(d=pogo_d, h=wall + 2 * eps);
    }
    // Bosses M2 para inserts.
    for (x = [wall + 3, size[0] - wall - 3])
        for (y = [wall + 3, size[1] - wall - 3])
            translate([x, y, wall])
                cylinder(d=boss_d, h=boss_h);
    if (rugged) {
        // Ranura de junta: placeholder, ajustar a la junta real.
        translate([wall, wall, size[2] - lid_t])
            difference() {
                rounded_box([size[0] - 2 * wall, size[1] - 2 * wall, gasket_t], fillet / 2);
                rounded_box([size[0] - 2 * wall - 2 * gasket_w,
                             size[1] - 2 * wall - 2 * gasket_w,
                             gasket_t + 2 * eps], fillet / 2);
            }
    }
}

module lid() {
    rounded_box([size[0], size[1], lid_t], fillet);
    translate([wall, wall, -lid_t + eps])
        rounded_box([size[0] - 2 * wall, size[1] - 2 * wall, lid_t], fillet);
}

if (part == "case") {
    case_body();
} else if (part == "lid") {
    lid();
} else {
    case_body();
    translate([0, size[1] + 5, 0]) lid();
}
