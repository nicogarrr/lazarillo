// GENERADO por tests/host/extract_core.py desde firmware/tag/uwb_tag/uwb_tag.ino
// NO EDITAR A MANO: regenerar con run_all.sh.
// Todo el codigo dentro de namespace tag es texto VERBATIM del sketch
// (funciones completas + estado global + anchorsPos + constantes).
#include <cmath>
#include <math.h>
#include <cstdint>
#include <cstring>

namespace tag {
using std::fabs; using std::pow; using std::sqrt;
using std::isnan; using std::isinf;

#define HOST_HAS_TDMA_NUM_TAGS 1

#define NUM_ANCHORS 6

#define TAG_ID 1

#define TDMA_NUM_TAGS 2

const unsigned long TDMA_SLOT_DURATION_MS = 33;

const unsigned long TDMA_CYCLE_MS = TDMA_NUM_TAGS * TDMA_SLOT_DURATION_MS;

#define TDMA_NUM_TAGS 2

static_assert(TAG_ID >= 1 && TAG_ID <= TDMA_NUM_TAGS, "TAG_ID must be in 1..TDMA_NUM_TAGS");

const float anchorsPos[NUM_ANCHORS][3] = {
  {0.0,  0.0,  1.8},   // Anchor 1
  {0.0,  6.35, 0.8},   // Anchor 2 (10cm from wall)
  {4.0,  6.35, 1.8},   // Anchor 3 (10cm from wall)
  {10.6, 6.35, 0.8},   // Anchor 4 (10cm from wall)
  {10.6, 0.0,  1.8},   // Anchor 5
  {5.5,  0.0,  0.8}    // Anchor 6
};

float kalman_dist[NUM_ANCHORS][2] = { {0} };

float kalman_dist_q = 0.06;

float kalman_dist_r = 0.06;

float kalman_x = 0.0;

float kalman_y = 0.0;

float kalman_z = 0.0;

float kalman_p_x = 1.0;

float kalman_p_y = 1.0;

float kalman_p_z = 1.0;

float kalman_r = 0.05;

unsigned long last_wlsq_time = 0;

float last_valid_position_3d[3] = {0.0, 0.0, 0.0};

const int MEDIAN_WINDOW_SIZE = 5;

float median_buffer[NUM_ANCHORS][MEDIAN_WINDOW_SIZE] = {0};

int median_idx[NUM_ANCHORS] = {0};

bool median_init[NUM_ANCHORS] = {false};

bool anchor_is_active[NUM_ANCHORS] = {true, true, true, true, true, true};

int anchor_fail_count[NUM_ANCHORS] = {0};

unsigned long anchor_inactive_ts[NUM_ANCHORS] = {0};

const int MAX_FAILURES = 2;

const unsigned long RETRY_INTERVAL = 2000; // cap del backoff de sonda (2 s)

const unsigned long RETRY_BASE_MS = 250;    // primera sonda tras desactivar

unsigned long anchor_backoff_ms[NUM_ANCHORS] = {0};

static const float ANCHOR_BIAS_M[12] = {0,0,0,0,0,0,0,0,0,0,0,0};  // AJUSTAR POR DESPLIEGUE

constexpr float SOFT_LIMIT_MARGIN_Y = 0.05f;

constexpr float SOFT_LIMIT_Z_MIN = 0.0f;

constexpr float SOFT_LIMIT_Z_MAX = 2.5f;

constexpr float SOFT_LIMIT_DAMP = 0.1f;

constexpr float FLOOR_FIX_Z_MIN = 0.0f;

constexpr float FLOOR_FIX_Z_MAX = 2.5f;

constexpr float FLOOR_FIX_PZ_GROW = 0.005f;

bool invertMatrix4x4(float A[4][4], float A_inv[4][4]) {
  // Partial pivoting + threshold relative to the largest diagonal: a
  // degenerate anchor set (e.g. 4 coplanar anchors) makes H_T_W_H singular
  // and the old fixed 1e-6 test "inverted" it into garbage/NaN positions.
  float max_diag = 0.0f;
  for (int i = 0; i < 4; i++) {
    if (fabs(A[i][i]) > max_diag) max_diag = fabs(A[i][i]);
  }
  const float eps = max_diag * 1e-5f;
  for (int i = 0; i < 4; i++) {
    for (int j = 0; j < 4; j++) {
      A_inv[i][j] = (i == j) ? 1.0f : 0.0f;
    }
  }
  for (int i = 0; i < 4; i++) {
    int piv = i;
    for (int r = i + 1; r < 4; r++) {
      if (fabs(A[r][i]) > fabs(A[piv][i])) piv = r;
    }
    if (piv != i) {
      for (int j = 0; j < 4; j++) {
        float t = A[i][j]; A[i][j] = A[piv][j]; A[piv][j] = t;
        t = A_inv[i][j]; A_inv[i][j] = A_inv[piv][j]; A_inv[piv][j] = t;
      }
    }
    float pivot = A[i][i];
    if (fabs(pivot) < eps) return false;
    for (int j = 0; j < 4; j++) {
      A[i][j] /= pivot;
      A_inv[i][j] /= pivot;
    }
    for (int k = 0; k < 4; k++) {
      if (k != i) {
        float factor = A[k][i];
        for (int j = 0; j < 4; j++) {
          A[k][j] -= factor * A[i][j];
          A_inv[k][j] -= factor * A_inv[i][j];
        }
      }
    }
  }
  return true;
}

bool calculateWLSQPosition(int* available_anchors, int count, float* x, float* y, float* z, float* local_anchor_dist, float* local_pot_sig, const float* local_quality) {
  if (count < 4) return false; 
  float H_T_W_H[4][4] = {0};
  float H_T_W_Y[4] = {0};

  for (int i = 0; i < count; i++) {
    int anchor_idx = available_anchors[i];
    float ax = anchorsPos[anchor_idx][0];
    float ay = anchorsPos[anchor_idx][1];
    float az = anchorsPos[anchor_idx][2];
    float d = local_anchor_dist[anchor_idx];

    // Uniform noise per anchor is what the captures show: residual sigma has
    // no measurable correlation with RSSI (corr -0.17, R2=0.04 over 24
    // series) or distance (+0.06), so the statistically justified weight is
    // 1/sigma^2 = constant. The old 10^((rssi+90)/20)/(d^2+0.1) form
    // down-weighted far anchors - the ones that carry the z information.
    float weight = 1.0f;
    weight *= local_quality[anchor_idx];
    if (weight < 0.001f) weight = 0.001f;

    float h_row[4] = { -2.0f * ax, -2.0f * ay, -2.0f * az, 1.0f };
    float k_i = ax*ax + ay*ay + az*az;
    float y_val = d*d - k_i;

    for (int r = 0; r < 4; r++) {
      for (int c = 0; c < 4; c++) {
        H_T_W_H[r][c] += h_row[r] * weight * h_row[c];
      }
    }
    for (int r = 0; r < 4; r++) {
      H_T_W_Y[r] += h_row[r] * weight * y_val;
    }
  }

  float H_T_W_H_inv[4][4];
  if (!invertMatrix4x4(H_T_W_H, H_T_W_H_inv)) return false;

  float theta[4] = {0};
  for (int r = 0; r < 4; r++) {
    for (int c = 0; c < 4; c++) {
      theta[r] += H_T_W_H_inv[r][c] * H_T_W_Y[c];
    }
  }
  // A near-singular geometry can still "invert" numerically and return
  // inf/NaN or a point absurdly far outside the anchor volume. Reject it
  // here: a NaN accepted once poisons the Kalman state (and the 2 s
  // last-position fallback) until reboot.
  if (isnan(theta[0]) || isinf(theta[0]) ||
      isnan(theta[1]) || isinf(theta[1]) ||
      isnan(theta[2]) || isinf(theta[2]) ||
      isnan(theta[3]) || isinf(theta[3])) return false;
  if (fabs(theta[0]) > 50.0f || fabs(theta[1]) > 50.0f || fabs(theta[2]) > 50.0f) return false;
  *x = theta[0]; *y = theta[1]; *z = theta[2];
  return true;
}

bool refineGaussNewton(int* available_anchors, int count, float* x, float* y, float* z, float* local_anchor_dist, float* local_pot_sig, const float* local_quality, int iterations) {
  for (int it = 0; it < iterations; it++) {
    float HtH[3][3] = {{0}};
    float Htr[3] = {0};
    for (int i = 0; i < count; i++) {
      int idx = available_anchors[i];
      float dx = *x - anchorsPos[idx][0];
      float dy = *y - anchorsPos[idx][1];
      float dz = *z - anchorsPos[idx][2];
      float rng = sqrtf(dx*dx + dy*dy + dz*dz);
      if (!(rng > 1e-4f) || isnan(rng) || isinf(rng)) return false;
      // Same weight model as the WLSQ: RSSI, distance and per-anchor quality.
      // Same model as the WLSQ: uniform per-anchor noise (measured), so the
      // only weight left is the per-anchor NLOS quality.
      float weight = 1.0f;
      weight *= local_quality[idx];
      if (weight < 0.001f) weight = 0.001f;
      float residual = rng - local_anchor_dist[idx];
      float h0 = dx / rng, h1 = dy / rng, h2 = dz / rng;
      HtH[0][0] += weight * h0 * h0; HtH[0][1] += weight * h0 * h1; HtH[0][2] += weight * h0 * h2;
      HtH[1][0] += weight * h1 * h0; HtH[1][1] += weight * h1 * h1; HtH[1][2] += weight * h1 * h2;
      HtH[2][0] += weight * h2 * h0; HtH[2][1] += weight * h2 * h1; HtH[2][2] += weight * h2 * h2;
      Htr[0] += weight * h0 * residual;
      Htr[1] += weight * h1 * residual;
      Htr[2] += weight * h2 * residual;
    }
    // Solve the 3x3 normal equations with partial pivoting.
    float m[3][4];
    for (int r = 0; r < 3; r++) { for (int c = 0; c < 3; c++) m[r][c] = HtH[r][c]; m[r][3] = Htr[r]; }
    for (int col = 0; col < 3; col++) {
      int piv = col;
      for (int r = col + 1; r < 3; r++) if (fabs(m[r][col]) > fabs(m[piv][col])) piv = r;
      if (fabs(m[piv][col]) < 1e-12f) return false;
      if (piv != col) { for (int c = col; c < 4; c++) { float t = m[col][c]; m[col][c] = m[piv][c]; m[piv][c] = t; } }
      for (int r = col + 1; r < 3; r++) {
        float f = m[r][col] / m[col][col];
        for (int c = col; c < 4; c++) m[r][c] -= f * m[col][c];
      }
    }
    float delta[3];
    for (int r = 2; r >= 0; r--) {
      delta[r] = m[r][3];
      for (int c = r + 1; c < 3; c++) delta[r] -= m[r][c] * delta[c];
      delta[r] /= m[r][r];
    }
    if (isnan(delta[0]) || isinf(delta[0]) || isnan(delta[1]) || isinf(delta[1]) || isnan(delta[2]) || isinf(delta[2])) return false;
    // Damped step (0.7): full GN removes more bias but amplifies the z
    // variance on noisy static ranges (measured in sim: std z 0.155 ->
    // 0.216 undamped vs 0.163 damped, with nearly the same motion gain).
    *x -= delta[0] * 0.7f; *y -= delta[1] * 0.7f; *z -= delta[2] * 0.7f;
  }
  // Same guardrail as the WLSQ |theta|>50 rejection, re-checked AFTER the
  // refinement: GN can legitimately start inside the guard (WLSQ |x|<50)
  // and walk far past it on adversarial ranges (measured in the T8 fuzz:
  // fixes at x~122 m, compressed by the soft limits to 21.8 m and accepted
  // into the Kalman). Out -> false: the caller keeps the WLSQ point.
  if (fabs(*x) > 50.0f || fabs(*y) > 50.0f || fabs(*z) > 50.0f) return false;
  return true;
}

float kalmanFilterDistance(float measurement, int anchor_id) {
    // Correccion de sesgo por ancla [medido CSV: +-0.10..0.45 m; proyecta ~4.5x
    // mas en z que en xy]. ANCHOR_BIAS_M a cero = sin correccion. Constante, da
    // igual antes o despues de la mediana; aqui cubre pipeline y emulador.
    measurement -= ANCHOR_BIAS_M[anchor_id];
    if (measurement < 0.2f) measurement = 0.2f;
  // Innovation-scaled process noise (same idea as kalmanFilterPosition3D):
  // a fast tag (futsal sprint) changes ranges ~0.3 m between cycles and the
  // fixed q lagged ~2 updates behind; static tags keep the smooth q=0.06.
  float innov_d = measurement - kalman_dist[anchor_id][0];
  float q_eff = kalman_dist_q + 2.0f * innov_d * innov_d;
  if (q_eff > 1.0f) q_eff = 1.0f;
  kalman_dist[anchor_id][1] = kalman_dist[anchor_id][1] + q_eff;
  float k = kalman_dist[anchor_id][1] / (kalman_dist[anchor_id][1] + kalman_dist_r);
  kalman_dist[anchor_id][0] = kalman_dist[anchor_id][0] + k * (measurement - kalman_dist[anchor_id][0]);
  kalman_dist[anchor_id][1] = (1 - k) * kalman_dist[anchor_id][1];
  return kalman_dist[anchor_id][0];
}

void kalmanFilterPosition3D(float measured_x, float measured_y, float measured_z) {
  // Continuous innovation-scaled process noise, PER AXIS: the stepped Q
  // lagged ~1 m behind a 4.5 m/s futsal sprint (emulator A/B: CEP95 1.11 m
  // with the steps), but the shared 3D dist_moved let the noisy z
  // measurement (~6.7x the x/y noise) blow the q of x and y open when
  // static. Q ~ innov_axis^2 tracks velocity smoothly per axis; the cap
  // keeps a garbage fix from blowing the covariance open.
  float inx = measured_x - kalman_x, iny = measured_y - kalman_y, inz = measured_z - kalman_z;
  float q_x = 0.005f + 4.0f * inx * inx;
  float q_y = 0.005f + 4.0f * iny * iny;
  float q_z = 0.005f + 4.0f * inz * inz;
  if (q_x > 0.5f) q_x = 0.5f;
  if (q_y > 0.5f) q_y = 0.5f;
  if (q_z > 0.5f) q_z = 0.5f;
  
  kalman_p_x += q_x; kalman_p_y += q_y; kalman_p_z += q_z;
  float k_x = kalman_p_x / (kalman_p_x + kalman_r);
  float k_y = kalman_p_y / (kalman_p_y + kalman_r);
  float k_z = kalman_p_z / (kalman_p_z + kalman_r);
  
  kalman_x += k_x * (measured_x - kalman_x);
  kalman_y += k_y * (measured_y - kalman_y);
  kalman_z += k_z * (measured_z - kalman_z);
  
  kalman_p_x *= (1 - k_x); kalman_p_y *= (1 - k_y); kalman_p_z *= (1 - k_z);
}

float calculateMedian(float new_val, int anchor_idx) {
    // Initialize buffer if first run
    if (!median_init[anchor_idx]) {
        for(int i=0; i<MEDIAN_WINDOW_SIZE; i++) median_buffer[anchor_idx][i] = new_val;
        median_init[anchor_idx] = true;
    }

    // Add new value to circular buffer
    median_buffer[anchor_idx][median_idx[anchor_idx]] = new_val;
    median_idx[anchor_idx] = (median_idx[anchor_idx] + 1) % MEDIAN_WINDOW_SIZE;

    // Create a temporary array for sorting
    float sorted[MEDIAN_WINDOW_SIZE];
    for (int i = 0; i < MEDIAN_WINDOW_SIZE; i++) {
        sorted[i] = median_buffer[anchor_idx][i];
    }

    // Bubble Sort (Efficient for small N=5)
    for (int i = 0; i < MEDIAN_WINDOW_SIZE - 1; i++) {
        for (int j = 0; j < MEDIAN_WINDOW_SIZE - i - 1; j++) {
            if (sorted[j] > sorted[j + 1]) {
                float temp = sorted[j];
                sorted[j] = sorted[j + 1];
                sorted[j + 1] = temp;
            }
        }
    }

    // Return Median
    return sorted[MEDIAN_WINDOW_SIZE / 2];
}

static bool isPlausibleDistance(float d) {
    return d > 0.2f && d < 60.0f;  // [medido] 30 m rechazaba rangings VALIDOS en
    // campo 40x20 (esquina-ancla ~45 m). 60 m sigue rechazando basura.
}

static void registerAnchorFailure(int anchor_idx) {
    anchor_fail_count[anchor_idx]++;
    if (anchor_fail_count[anchor_idx] >= MAX_FAILURES) {
        anchor_is_active[anchor_idx] = false;
        anchor_inactive_ts[anchor_idx] = millis();
        anchor_fail_count[anchor_idx] = 0;
        anchor_backoff_ms[anchor_idx] = anchor_backoff_ms[anchor_idx]
            ? (anchor_backoff_ms[anchor_idx] * 2 > RETRY_INTERVAL ? RETRY_INTERVAL : anchor_backoff_ms[anchor_idx] * 2)
            : RETRY_BASE_MS;
    }
}

void applySoftLimits(float &x, float &y, float &z) {
  float xmin = anchorsPos[0][0], xmax = anchorsPos[0][0];
  float ymin = anchorsPos[0][1], ymax = anchorsPos[0][1];
  for (int i = 1; i < NUM_ANCHORS; i++) {
    if (anchorsPos[i][0] < xmin) xmin = anchorsPos[i][0];
    if (anchorsPos[i][0] > xmax) xmax = anchorsPos[i][0];
    if (anchorsPos[i][1] < ymin) ymin = anchorsPos[i][1];
    if (anchorsPos[i][1] > ymax) ymax = anchorsPos[i][1];
  }
  ymax += SOFT_LIMIT_MARGIN_Y;
  if (x < xmin) x = xmin + (x - xmin) * SOFT_LIMIT_DAMP;
  else if (x > xmax) x = xmax + (x - xmax) * SOFT_LIMIT_DAMP;
  if (y < ymin) y = ymin + (y - ymin) * SOFT_LIMIT_DAMP;
  else if (y > ymax) y = ymax + (y - ymax) * SOFT_LIMIT_DAMP;
  if (z < SOFT_LIMIT_Z_MIN) z = SOFT_LIMIT_Z_MIN + (z - SOFT_LIMIT_Z_MIN) * SOFT_LIMIT_DAMP;
  else if (z > SOFT_LIMIT_Z_MAX) z = SOFT_LIMIT_Z_MAX + (z - SOFT_LIMIT_Z_MAX) * SOFT_LIMIT_DAMP;
}

float selectKalmanZInput(float z_measured, bool &z_clamped) {
  if (z_measured < FLOOR_FIX_Z_MIN || z_measured > FLOOR_FIX_Z_MAX) { z_clamped = true; return kalman_z; }
  return z_measured;
}

void floorFixRestorePz(float p_z_before) {
  kalman_p_z = p_z_before + FLOOR_FIX_PZ_GROW;
}

// Reinicia TODO el estado extraido no-const a sus valores de boot.
// GENERADO desde los inicializadores verbatim del propio sketch:
// si el sketch cambia un valor inicial, reset_state() lo refleja solo.
void reset_state() {
  {
    const float kalman_dist__init[NUM_ANCHORS][2] = { {0} };
    std::memcpy(kalman_dist, kalman_dist__init, sizeof kalman_dist);
  }
  kalman_dist_q = 0.06;
  kalman_dist_r = 0.06;
  kalman_x = 0.0;
  kalman_y = 0.0;
  kalman_z = 0.0;
  kalman_p_x = 1.0;
  kalman_p_y = 1.0;
  kalman_p_z = 1.0;
  kalman_r = 0.05;
  last_wlsq_time = 0;
  {
    const float last_valid_position_3d__init[3] = {0.0, 0.0, 0.0};
    std::memcpy(last_valid_position_3d, last_valid_position_3d__init, sizeof last_valid_position_3d);
  }
  {
    const float median_buffer__init[NUM_ANCHORS][MEDIAN_WINDOW_SIZE] = {0};
    std::memcpy(median_buffer, median_buffer__init, sizeof median_buffer);
  }
  {
    const int median_idx__init[NUM_ANCHORS] = {0};
    std::memcpy(median_idx, median_idx__init, sizeof median_idx);
  }
  {
    const bool median_init__init[NUM_ANCHORS] = {false};
    std::memcpy(median_init, median_init__init, sizeof median_init);
  }
  {
    const bool anchor_is_active__init[NUM_ANCHORS] = {true, true, true, true, true, true};
    std::memcpy(anchor_is_active, anchor_is_active__init, sizeof anchor_is_active);
  }
  {
    const int anchor_fail_count__init[NUM_ANCHORS] = {0};
    std::memcpy(anchor_fail_count, anchor_fail_count__init, sizeof anchor_fail_count);
  }
  {
    const unsigned long anchor_inactive_ts__init[NUM_ANCHORS] = {0};
    std::memcpy(anchor_inactive_ts, anchor_inactive_ts__init, sizeof anchor_inactive_ts);
  }
  {
    const unsigned long anchor_backoff_ms__init[NUM_ANCHORS] = {0};
    std::memcpy(anchor_backoff_ms, anchor_backoff_ms__init, sizeof anchor_backoff_ms);
  }
}
}  // namespace tag
