// Caja redondeada parametrica. size=[l,w,h], r=radio de esquina.
module rounded_box(size, r=3, center=true) {
    l = max(size[0], 2 * r + eps);
    w = max(size[1], 2 * r + eps);
    h = max(size[2], 2 * r + eps);
    translate(center ? [-l / 2, -w / 2, -h / 2] : [0, 0, 0])
        minkowski() {
            translate([r, r, r])
                cube([l - 2 * r, w - 2 * r, h - 2 * r]);
            sphere(r=r);
        }
}

// Placa con agujeros pasantes en las esquinas.
module plate_with_holes(size, hole_d=3.2, inset=5, t=4) {
    difference() {
        rounded_box([size[0], size[1], t], r=2);
        for (x = [inset, size[0] - inset])
            for (y = [inset, size[1] - inset])
                translate([x - size[0] / 2, y - size[1] / 2, -t])
                    cylinder(d=hole_d, h=3 * t);
    }
}
