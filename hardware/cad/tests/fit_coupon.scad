// Cupon de ajuste para el kit 3D de Lazarillo.
// NO IMPRESO NI PROBADO: estas cotas son de referencia y no garantizan
// encaje, estanqueidad ni IP67. Imprime el cupon antes de la caja completa,
// prueba las cuatro cavidades y registra el resultado en docs/TEST_LOG.csv.
//
// Uso:
//   1. Ajusta las medidas reales en ../lib/params.scad.
//   2. Elige part = "all" | "pcb" | "battery" | "boss" | "gasket".
//   3. Renderiza (F6) y exporta STL; imprime con el mismo material/perfil
//      que usaras en la caja.
//   4. Prueba en seco: PCB, bateria, inserto M2 y junta. Si algo no encaja,
//      cambia params.scad y repite. No fuerces el inserto en el cupon.
include <../lib/params.scad>
include <../lib/rounded_box.scad>

part = "all";                  // "all" | "pcb" | "battery" | "boss" | "gasket"
coupon = [100.0, 70.0, 6.0];   // placa base del cupon (mm)
fit_clearance = clearance;     // holgura XY para PCB y bateria
battery_swell = 0.5;           // extra por hinchazon de la bateria
pocket_extra_z = 0.6;          // profundidad extra para sacar la pieza
insert_d = 3.4;                // agujero para inserto M2 (ajustar al inserto real)
insert_h = 4.0;                // profundidad del inserto
gasket_depth = gasket_t + 0.1;

module coupon_plate() {
    rounded_box(coupon, r=3, center=false);
}

// Cavidad para la PCB con muesca de extraccion.
module pcb_pocket() {
    pw = pcb[0] + 2 * fit_clearance;
    ph = pcb[1] + 2 * fit_clearance;
    pd = pcb[2] + pocket_extra_z;
    translate([8, coupon[1] - 8 - ph, coupon[2] - pd])
        cube([pw, ph, pd + eps]);
    translate([8 + pw / 2 - 5, coupon[1] - 8 - ph - 6, coupon[2] - pd])
        cube([10, 6 + eps, pd + eps]);
}

// Cavidad para la bateria con holgura por hinchazon.
module battery_pocket() {
    bw = battery[0] + 2 * fit_clearance + battery_swell;
    bh = battery[1] + 2 * fit_clearance + battery_swell;
    bd = battery[2] + battery_swell + pocket_extra_z;
    translate([coupon[0] - 8 - bw, coupon[1] - 8 - bh, coupon[2] - bd])
        cube([bw, bh, bd + eps]);
    translate([coupon[0] - 8 - bw / 2 - 5, coupon[1] - 8 - bh - 6, coupon[2] - bd])
        cube([10, 6 + eps, bd + eps]);
}

// Boss con agujero para inserto M2 termico.
module boss_test() {
    difference() {
        translate([18, 16, coupon[2] - eps])
            cylinder(d=boss_d, h=boss_h + eps);
        translate([18, 16, coupon[2] - 1])
            cylinder(d=insert_d, h=insert_h + 2 + eps);
    }
}

// Ranura recta para probar ancho y profundidad de la junta.
module gasket_groove() {
    translate([52, 10, coupon[2] - gasket_depth])
        cube([38, gasket_w, gasket_depth + eps]);
}

module all_features() {
    difference() {
        coupon_plate();
        pcb_pocket();
        battery_pocket();
        gasket_groove();
    }
    boss_test();
}

if (part == "pcb") {
    difference() {
        coupon_plate();
        pcb_pocket();
    }
} else if (part == "battery") {
    difference() {
        coupon_plate();
        battery_pocket();
    }
} else if (part == "boss") {
    union() {
        coupon_plate();
        boss_test();
    }
} else if (part == "gasket") {
    difference() {
        coupon_plate();
        gasket_groove();
    }
} else {
    all_features();
}
