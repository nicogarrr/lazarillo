import csv, glob, os
import numpy as np

def load(path):
    amps, ts = [], []
    with open(path) as f:
        for row in csv.DictReader(f):
            d = eval(row['data'])
            re_, im_ = np.array(d[0::2]), np.array(d[1::2])
            amps.append(np.sqrt(re_**2 + im_**2))
            ts.append(int(row['local_timestamp']))
    return np.array(amps), np.array(ts)

# --- puertos fieles de tests/csi_sim/csi_channel.py a matrices de amplitud reales ---
def motion_series(A, fs, win_s=2.0, smooth_s=0.5):
    sm = max(1, int(smooth_s*fs))
    if sm > 1:
        k = np.ones(sm)/sm
        A = np.apply_along_axis(lambda x: np.convolve(x, k, mode="valid"), 0, A)
    w = max(2, int(win_s*fs)); n = max(1, len(A)-w+1)
    return np.array([A[i:i+w].var(axis=0).mean() for i in range(n)])

def motion_series_coherent(A, fs, win_s=0.4):
    m = A.mean(axis=1)
    w = max(1, int(win_s*fs)); k = np.ones(w)/w
    mu = np.convolve(m, k, mode="valid"); mu2 = np.convolve(m*m, k, mode="valid")
    return np.maximum(mu2-mu*mu, 0.0)

def detect_fall_real(A, fs, spike=8.0, quiet=0.75, post_s=3.0):
    v = motion_series_coherent(A, fs, 0.4)
    mcoh = A.mean(axis=1)
    base = np.median(v[:int(3*fs)]) + 1e-12
    def fast_ratio(x):
        n = len(x)
        if n < 20: return 0.0
        f = np.fft.rfftfreq(n, d=1.0/fs)
        S = np.abs(np.fft.rfft((x-x.mean())*np.hanning(n)))**2
        return S[(f>=4)&(f<=24)].sum() / (S[(f>=0.3)&(f<2)].sum()+1e-18)
    gate_ref = fast_ratio(mcoh[:int(3*fs)])
    for i in range(len(v)):
        if v[i] > spike*base:
            w0, w1 = max(0,i-int(0.5*fs)), min(len(mcoh), i+int(0.5*fs))
            if fast_ratio(mcoh[w0:w1]) < 1.5*max(gate_ref, 0.5): continue
            j = i + int(post_s*fs)
            if j < len(v) and np.median(v[j:j+int(1.5*fs)]) < quiet*base:
                pre = mcoh[max(0,i-int(3*fs)):i]; post = mcoh[j:j+int(3*fs)]
                if len(pre)>50 and len(post)>50:
                    if abs(post.mean()-pre.mean())/(mcoh.mean()+1e-18) >= 0.02:
                        return True
    return False

def breathing_rate_real(A, fs, band=(0.15,0.45)):
    A = A - A.mean(axis=0, keepdims=True); n = len(A)
    freqs = np.fft.rfftfreq(n, d=1.0/fs)
    m = (freqs>=band[0])&(freqs<=band[1])
    S = np.abs(np.fft.rfft(A*np.hanning(n)[:,None], axis=0))**2
    k = int(np.argmax(S[m].sum(axis=0))); Sk = S[:,k]
    if Sk[m].max() < 1e-12: return None, 0.0
    return freqs[m][np.argmax(Sk[m])], Sk[m].max()/(np.median(Sk[m])+1e-18)

base = os.environ.get('WIFALL_DIR', '/tmp/WiFall/WiFall')
print("== Caída: puerto fiel de detect_fall (spike8/quiet0.75/Doppler/shift) ==")
for label in ['fall','stand','sit','walk','Jump']:
    files = sorted(glob.glob(f'{base}/*/{label}/*.csv'))[:15]
    det = 0; short = 0
    for fp in files:
        A, t = load(fp)
        fs = 1.0/(np.median(np.diff(t))/1e6)
        if len(A) < 6*fs: short += 1
        if detect_fall_real(A, fs): det += 1
    print(f"  {label:6s} n={len(files)} detectadas={det}")
print("== Respiración (archivos 'sit', persona quieta sentada) ==")
for fp in sorted(glob.glob(f'{base}/*/sit/*.csv'))[:8]:
    A, t = load(fp)
    fs = 1.0/(np.median(np.diff(t))/1e6)
    f0, snr = breathing_rate_real(A, fs)
    print(f"  {fp.split('/')[-3]}/{os.path.basename(fp)[:20]} fs={fs:.0f}Hz f0={f0 and round(f0*60,1)}rpm snr={snr:.1f}")
