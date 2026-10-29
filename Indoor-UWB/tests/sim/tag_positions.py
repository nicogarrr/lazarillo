#!/usr/bin/env python3
"""Posicion del tag por escenario (lote 34): sombra de cuerpo, z, caida.

SIM geometrico: persona = cilindro torso r=0.18 m (z 0.3-1.6 m), habitacion
8x6 m, 6 anclas a 2.4 m en esquinas/puntos medios. Tag en la superficie del
cuerpo segun posicion. Para 4000 poses (posicion+orientacion aleatorias):
  - fraccion de anclas en LOS (linea tag->ancla no cruza el torso)
  - error z estimado: bias NLOS +0.30 m por ancla bloqueada [leido UWB NLOS],
    propagado con sensibilidad z~4.5x [medido real lote calibracion]
  - amplitud de bajada de z en caida por posicion -> tasa de deteccion con
    el SISTEMA vigente: regla rapida lote 36 (vz<-0.65 y z_post<0.35 m) +
    regla lenta lote 36b (z<0.35 sostenido >=5 s). OJO: la regla lenta exige
    tag en torso; en tobillo (z normal 0.15<0.35) seria FP permanente.
  - IMU muneca: FP al agitar el brazo [sim parametrico]
"""
import numpy as np

ANCH = np.array([[0.3,0.3,2.4],[7.7,0.3,2.4],[0.3,5.7,2.4],[7.7,5.7,2.4],
                 [4.0,0.3,2.4],[4.0,5.7,2.4]])
R_TORSO, Z_TORO, Z_TORT = 0.18, 0.30, 1.60

# (z media de pie, z en caida, azimut tag relativo cuerpo, radio offset)
POS = {
  'cintura (clip)':      dict(z=1.00, zfall=0.25, ang=0.0,   r=R_TORSO+0.02),
  'muneca (pulsera)':    dict(z=0.75, zfall=None,ang=np.pi/2,r=R_TORSO+0.30),  # brazo: variable
  'pecho (arnes)':       dict(z=1.25, zfall=0.30, ang=0.0,   r=R_TORSO+0.02),
  'espalda alta (chaleco)': dict(z=1.35, zfall=0.30, ang=np.pi, r=R_TORSO+0.02),
  'tobillo/espinillera': dict(z=0.15, zfall=0.10, ang=0.0,   r=0.06),
  'cuello (colgante)':   dict(z=1.40, zfall=0.34, ang=0.0,   r=R_TORSO+0.10),
  'bolsillo (muslo)':    dict(z=0.90, zfall=0.20, ang=np.pi/2,r=R_TORSO+0.05),
}

def los_frac(body_xy, facing, p):
    """Fraccion de anclas con LOS para tag en posicion p."""
    d = np.array([np.cos(facing+p['ang']), np.sin(facing+p['ang'])])
    txy = body_xy + d * p['r']
    tz = p['z']
    n = 0
    for a in ANCH:
        # cruza el cilindro del torso entre tag y ancla (2D + altura)?
        seg = a[:2] - txy; L = np.hypot(*seg)
        if L < 1e-6: n += 1; continue
        u = seg / L
        # distancia del centro del torso a la linea
        oc = body_xy - txy
        proj = np.dot(oc, u)
        if 0 < proj < L:
            dist = abs(oc[0]*u[1] - oc[1]*u[0])
            if dist < R_TORSO:
                # altura en el punto mas cercano al centro del torso
                h = tz + (a[2]-tz) * proj / L
                if Z_TORO < h < Z_TORT:
                    continue  # bloqueada por el torso
        n += 1
    return n / len(ANCH)

def main():
    rng = np.random.default_rng(7)
    N = 4000
    print('%-22s %8s %12s %14s' % ('posicion', 'LOS ancl', 'z err (m)', 'detec caida'))
    for name, p in POS.items():
        fr = []
        for _ in range(N):
            bxy = rng.uniform([0.8,0.8],[7.2,5.2])
            fr.append(los_frac(bxy, rng.uniform(0,2*np.pi), p))
        fr = np.array(fr)
        nlos = (1-fr.mean())*6
        zerr = 0.30 * (nlos/6.0) / np.sqrt(6) * 4.5  # bias medio propagado a z
        # deteccion de caida por z: rapida (Dz>0.6 y z_post<0.35) + lenta
        # (z_post<0.35 sostenida, solo torso) [sistema lotes 36/36b]
        if name.startswith('muneca'):
            # brazo: zfall aleatoria 0.1 (brazo abajo) a 1.6 (brazo arriba)
            zf = rng.uniform(0.1, 1.6, N)
            rap = ((p['z'] - zf) > 0.6) & (zf < 0.35)
            det = rap | (zf < 0.35)  # lenta: brazo apoyado en el suelo
        elif name.startswith('tobillo'):
            det = np.zeros(N, bool)  # z_post 0.10<0.35 pero Dz~0 -> vz nunca
            # y la regla lenta NO vale: z normal 0.15 < 0.35 = FP permanente
        else:
            dz = p['z'] - p['zfall']
            rap = np.full(N, dz > 0.6 and p['zfall'] < 0.35)
            det = rap | np.full(N, p['zfall'] < 0.35)  # lenta la cubre entera
        print('%-22s %7.0f%% %12.3f %13.0f%%' % (name, 100*fr.mean(), zerr, 100*det.mean()))

    # IMU muneca: agitar brazo vs caida (sim parametrico, 100 Hz)
    print()
    print('== IMU muneca: FP al agitar el brazo [sim parametrico] ==')
    fs=100.0
    def sacudida(seed, kind):
        r=np.random.default_rng(seed)
        t=np.arange(0,4,1/fs)
        if kind=='agitar':   # sacudida fuerte de brazo 3 Hz
            a = 30*np.sin(2*np.pi*3*t)*np.exp(-((t-2)/0.5)**2) + r.normal(0,1,t.shape)
        elif kind=='caida':  # free-fall + impacto (como lote 32)
            a = np.full(t.shape, 9.81)
            f=(t>=2.0)&(t<2.45); a[f]=1.0
            im=(t>=2.45)&(t<2.53); a[im]=70.0
            a+=r.normal(0,0.6,t.shape)
        elif kind=='apoyarse': # sentarse apoyando la mano
            a=np.full(t.shape,9.81)+r.normal(0,0.6,t.shape)
            i0=int(2.0*fs); a[i0:i0+int(0.05*fs)]+=25.0
        return t,a
    import sensor_fusion_value as sfv
    res={k:[0,0] for k in ('agitar','apoyarse','caida')}
    for s in range(12):
        for k in res:
            t,a=sacudida(100+s,k)
            d=sfv.detect_imu(t,a)
            res[k][0]+= d is not None; res[k][1]+=1
    for k,(d,n) in res.items():
        tag = 'detecciones' if k=='caida' else 'FALSOS POSITIVOS'
        print('  %-10s %s %d/%d' % (k, tag, d, n))

if __name__=='__main__':
    main()
