//! ADR-144 — UWB range-constraint fusion.
//!
//! A [`RangeConstraint`] is one UWB anchor↔tag range measurement. It does NOT
//! replace CSI/CIR localisation — it *constrains* a person-track estimate toward
//! the sphere of points at the measured range from a surveyed anchor, with
//! Mahalanobis gating so an inconsistent (multipath/NLOS) range is rejected
//! rather than corrupting the estimate. Anchors map to ADR-139
//! `WorldNode::ObjectAnchor` (`anchor_kind = UwbBeacon`).
//!
//! Forward-looking: no UWB hardware ships in the current device table, so this
//! module owns the domain model + the constraint-aware refinement; the UART
//! driver/parser (ADR-144 §2) lands when hardware is added.

/// One UWB range measurement from a surveyed anchor to a tag (ADR-144 §2.1).
///
/// Lazarillo fix 1: `tag_id` added. Without it a multi-tag deployment cannot
/// route a range to the track it constrains (upstream ignored the field).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct RangeConstraint {
    /// Tag that produced this range (Lazarillo addition).
    pub tag_id: u32,
    /// Surveyed anchor identifier (→ ADR-139 ObjectAnchor / WorldId).
    pub anchor_id: u32,
    /// Anchor position (east, north, up) in metres.
    pub anchor_pos: [f64; 3],
    /// Measured range tag↔anchor (m).
    pub measured_range_m: f64,
    /// 1σ range uncertainty (m).
    pub uncertainty_m: f64,
    /// Link quality in [0, 1] (low ⇒ likely NLOS/multipath).
    pub signal_quality: f32,
    /// Capture-clock time (ns).
    pub at_ns: u64,
}

impl RangeConstraint {
    /// Euclidean distance from a candidate position to the anchor.
    #[must_use]
    pub fn predicted_range(&self, p: [f64; 3]) -> f64 {
        (0..3).map(|a| (p[a] - self.anchor_pos[a]).powi(2)).sum::<f64>().sqrt()
    }

    /// Signed range residual `predicted - measured` (m).
    #[must_use]
    pub fn residual(&self, p: [f64; 3]) -> f64 {
        self.predicted_range(p) - self.measured_range_m
    }

    /// Effective 1σ uncertainty (m). Lazarillo fix 2a: upstream declared
    /// `signal_quality` but never used it — a 0.1-quality NLOS range gated and
    /// weighted exactly like a 1.0 LOS range. We scale σ by 1/quality, so
    /// degraded links count less both in the gate and in the WLS step.
    #[must_use]
    pub fn effective_uncertainty(&self) -> f64 {
        let sq = (self.signal_quality as f64).clamp(0.05, 1.0);
        self.uncertainty_m.max(1e-6) / sq
    }

    /// Mahalanobis distance `|residual| / effective_uncertainty` (σ units).
    #[must_use]
    pub fn mahalanobis(&self, p: [f64; 3]) -> f64 {
        self.residual(p).abs() / self.effective_uncertainty()
    }

    /// Down-weight factor for stale ranges (Lazarillo fix 2b): upstream
    /// declared `at_ns` but never used it, so a 5 s old range of a moving tag
    /// fused with full weight. Returns 1.0 when fresh, 0.5 when older than
    /// `max_age_ns`, 0.0 (drop) when older than 4× `max_age_ns`.
    #[must_use]
    pub fn staleness_weight(&self, now_ns: u64, max_age_ns: u64) -> f64 {
        let age = now_ns.saturating_sub(self.at_ns);
        if age <= max_age_ns { 1.0 } else if age <= max_age_ns.saturating_mul(4) { 0.5 } else { 0.0 }
    }

    /// Whether a candidate position is consistent with this constraint within
    /// `gate_sigma` σ.
    #[must_use]
    pub fn is_consistent(&self, p: [f64; 3], gate_sigma: f64) -> bool {
        self.mahalanobis(p) <= gate_sigma
    }
}

/// Outcome of a constraint-aware refinement (ADR-144 §2.3).
#[derive(Debug, Clone)]
pub struct RefineResult {
    /// Refined position estimate (east, north, up) in metres.
    pub position: [f64; 3],
    /// RMS Mahalanobis residual over the *admitted* constraints after refining.
    pub rms_residual_sigma: f64,
    /// Anchor ids gated out as inconsistent: at the prior up front, and again
    /// at the refined estimate (Lazarillo fix 4: upstream documented this
    /// field as "at the final estimate" but only ever gated at the prior, so
    /// a range consistent at the prior but contradicted by the converged
    /// solution stayed admitted and silently biased it).
    pub rejected_anchors: Vec<u32>,
    /// Anchor ids dropped as stale before refining (Lazarillo fix 2b
    /// completion: `staleness_weight` existed but was never applied, so a
    /// 5 s old range of a moving tag fused with full weight — exactly the
    /// upstream defect fix 2a corrected for `signal_quality`). Empty unless
    /// refining via [`RangeConstraintFusion::refine_with_staleness`].
    pub stale_dropped: Vec<u32>,
    /// Number of gradient iterations performed.
    pub iterations: usize,
}

impl RefineResult {
    /// True when the result is usable: finite position and finite RMS.
    /// `rms_residual_sigma` is infinite when every range was gated out, and
    /// the host binary treats that as fatal unless the UWB-only fallback ran.
    #[must_use]
    pub fn is_finite(&self) -> bool {
        self.position.iter().all(|v| v.is_finite()) && self.rms_residual_sigma.is_finite()
    }
}

/// Constraint-aware position refiner (ADR-144 §2.3).
///
/// Minimises `Σ ((|p - aᵢ| - rᵢ) / σᵢ)²` over admitted constraints by gradient
/// descent from the CSI/CIR prior, gating out constraints beyond `gate_sigma`.
/// One-step weighting by `1/σ²` makes precise ranges dominate.
#[derive(Debug, Clone)]
pub struct RangeConstraintFusion {
    /// Mahalanobis gate (σ) for admitting a constraint.
    pub gate_sigma: f64,
    /// Gradient step size (m per unit gradient).
    pub step: f64,
    /// Maximum iterations.
    pub max_iters: usize,
    /// Convergence threshold on the position update norm (m).
    pub tol_m: f64,
}

impl Default for RangeConstraintFusion {
    fn default() -> Self {
        Self { gate_sigma: 3.0, step: 1.0, max_iters: 200, tol_m: 1e-4 }
    }
}

impl RangeConstraintFusion {
    /// Refine `prior` (the CSI/CIR estimate) against the range constraints.
    /// Constraints inconsistent at the *prior* are gated out up front so a
    /// gross outlier cannot drag the solution; after convergence the admitted
    /// set is re-gated at each refined estimate and the solution recomputed
    /// without newly inconsistent ranges until the admitted set is stable (Lazarillo fix 4).
    #[must_use]
    pub fn refine(&self, prior: [f64; 3], constraints: &[RangeConstraint]) -> RefineResult {
        self.refine_impl(prior, constraints, None)
    }

    /// [`refine`](Self::refine) with the staleness model of fix 2b actually
    /// applied: ranges older than 4x `max_age_ns` are dropped (reported in
    /// `stale_dropped`), ranges older than `max_age_ns` fuse at half weight.
    #[must_use]
    pub fn refine_with_staleness(
        &self,
        prior: [f64; 3],
        constraints: &[RangeConstraint],
        now_ns: u64,
        max_age_ns: u64,
    ) -> RefineResult {
        self.refine_impl(prior, constraints, Some((now_ns, max_age_ns)))
    }

    fn refine_impl(
        &self,
        prior: [f64; 3],
        constraints: &[RangeConstraint],
        staleness: Option<(u64, u64)>,
    ) -> RefineResult {
        // Staleness pre-filter (fix 2b): drop fully stale ranges, halve the
        // weight of aged ones via an extra factor on top of 1/sigma^2.
        let mut stale_dropped = Vec::new();
        let mut live: Vec<(&RangeConstraint, f64)> = Vec::new();
        for c in constraints {
            let sw = match staleness {
                Some((now, max_age)) => c.staleness_weight(now, max_age),
                None => 1.0,
            };
            if sw == 0.0 {
                stale_dropped.push(c.anchor_id);
            } else {
                live.push((c, sw));
            }
        }

        // Admit constraints consistent at the prior; record the rest.
        let mut admitted: Vec<(&RangeConstraint, f64)> = Vec::new();
        let mut rejected_anchors = Vec::new();
        for (c, sw) in live {
            if c.is_consistent(prior, self.gate_sigma) {
                admitted.push((c, sw));
            } else {
                rejected_anchors.push(c.anchor_id);
            }
        }

        let solve = |admitted: &[(&RangeConstraint, f64)], p0: [f64; 3]| -> ([f64; 3], usize) {
            let mut p = p0;
            let mut iterations = 0;
            for _ in 0..self.max_iters {
                iterations += 1;
                // Gradient of sum w*(d - r)^2 w.r.t. p, with
                // w = staleness/sigma^2. Normalising by the total weight
                // (approx the Hessian's dominant eigenvalue / 2) turns the
                // descent into a Newton-like step that is invariant to the
                // absolute weight scale - otherwise a small sigma (large w)
                // makes a plain gradient step overshoot and diverge.
                let mut grad = [0.0f64; 3];
                let mut sum_w = 0.0f64;
                for (c, sw) in admitted {
                    let d = c.predicted_range(p).max(1e-9);
                    let w = sw / c.effective_uncertainty().powi(2);
                    sum_w += w;
                    let coeff = 2.0 * w * (d - c.measured_range_m) / d;
                    for a in 0..3 {
                        grad[a] += coeff * (p[a] - c.anchor_pos[a]);
                    }
                }
                let scale = self.step / (2.0 * sum_w.max(1e-12));
                let mut upd_norm = 0.0;
                for a in 0..3 {
                    let delta = scale * grad[a];
                    p[a] -= delta;
                    upd_norm += delta * delta;
                }
                if upd_norm.sqrt() < self.tol_m {
                    break;
                }
            }
            (p, iterations)
        };

        let mut p = prior;
        let mut iterations = 0;
        if !admitted.is_empty() {
            let (p1, it1) = solve(&admitted, p);
            p = p1;
            iterations += it1;
            // Lazarillo fix 4: re-gate at the refined estimate. A range that
            // looked fine at the prior but is contradicted by the converged
            // solution is ejected and the solution recomputed until membership is stable.
            loop {
            let now_bad: Vec<u32> = admitted
                .iter()
                .filter(|(c, _)| !c.is_consistent(p, self.gate_sigma))
                .map(|(c, _)| c.anchor_id)
                .collect();
            if now_bad.is_empty() { break; }
            {
                rejected_anchors.extend(now_bad);
                admitted.retain(|(c, _)| !rejected_anchors.contains(&c.anchor_id));
                if !admitted.is_empty() {
                    let (p2, it2) = solve(&admitted, p);
                    p = p2;
                    iterations += it2;
                } else {
                    p = prior; // no surviving evidence: do not retain a rejected solution
                    break;
                }
            }
            }
        }

        // RMS Mahalanobis residual over admitted constraints at the solution.
        let rms_residual_sigma = if admitted.is_empty() {
            f64::INFINITY
        } else {
            let ss: f64 = admitted.iter().map(|(c, _)| c.mahalanobis(p).powi(2)).sum();
            (ss / admitted.len() as f64).sqrt()
        };

        RefineResult { position: p, rms_residual_sigma, rejected_anchors, stale_dropped, iterations }
    }

    /// Lazarillo fix 3a: refine when the CSI prior is weak. Upstream gated
    /// every constraint against the prior at a fixed 3σ: with a bad prior
    /// (exactly when UWB would help most) ALL ranges were rejected and the
    /// bad prior was returned unchanged — the fusion silently did nothing.
    /// Here the gate widens as `prior_trust` → 0, and if nothing is admitted
    /// we fall back to UWB-only multilateration instead of keeping the prior.
    #[must_use]
    pub fn refine_weak_prior(
        &self,
        prior: [f64; 3],
        prior_trust: f64,
        constraints: &[RangeConstraint],
    ) -> RefineResult {
        let trust = prior_trust.clamp(0.0, 1.0);
        let gate_eff = self.gate_sigma * (1.0 + 2.0 * (1.0 - trust));
        let widened = Self { gate_sigma: gate_eff, ..self.clone() };
        let res = widened.refine(prior, constraints);
        if res.rms_residual_sigma.is_finite() {
            return res;
        }
        // All gated out: ignore the prior and multilaterate from UWB alone.
        widened.multilaterate(constraints)
    }

    /// UWB-only fallback: gradient descent from the quality-weighted anchor
    /// centroid over all constraints, no prior gating (Lazarillo fix 3b).
    #[must_use]
    pub fn multilaterate(&self, constraints: &[RangeConstraint]) -> RefineResult {
        if constraints.is_empty() {
            return RefineResult {
                position: [0.0; 3],
                rms_residual_sigma: f64::INFINITY,
                rejected_anchors: Vec::new(),
                stale_dropped: Vec::new(),
                iterations: 0,
            };
        }
        let mut sw = 0.0;
        let mut p = [0.0f64; 3];
        for c in constraints {
            let w = (c.signal_quality as f64).max(0.05) / c.effective_uncertainty().powi(2);
            sw += w;
            for a in 0..3 { p[a] += w * c.anchor_pos[a]; }
        }
        for a in 0..3 { p[a] /= sw.max(1e-12); }
        let mut iterations = 0;
        for _ in 0..self.max_iters {
            iterations += 1;
            let mut grad = [0.0f64; 3];
            let mut sum_w = 0.0f64;
            for c in constraints {
                let d = c.predicted_range(p).max(1e-9);
                let w = 1.0 / c.effective_uncertainty().powi(2);
                sum_w += w;
                let coeff = 2.0 * w * (d - c.measured_range_m) / d;
                for a in 0..3 { grad[a] += coeff * (p[a] - c.anchor_pos[a]); }
            }
            let scale = self.step / (2.0 * sum_w.max(1e-12));
            let mut upd = 0.0;
            for a in 0..3 { let dl = scale * grad[a]; p[a] -= dl; upd += dl * dl; }
            if upd.sqrt() < self.tol_m { break; }
        }
        let ss: f64 = constraints.iter().map(|c| c.mahalanobis(p).powi(2)).sum();
        RefineResult {
            position: p,
            rms_residual_sigma: (ss / constraints.len() as f64).sqrt(),
            rejected_anchors: Vec::new(),
            stale_dropped: Vec::new(),
            iterations,
        }
    }

    /// Associate a constraint to the most consistent of several candidate track
    /// positions (ADR-144 §2 — disambiguate which track a range belongs to).
    /// Returns the index of the track with the smallest Mahalanobis distance
    /// that is also within the gate, or `None` if none qualify.
    #[must_use]
    pub fn associate(&self, tracks: &[[f64; 3]], c: &RangeConstraint) -> Option<usize> {
        // NaN-safe: a NaN coordinate in a track would panic partial_cmp's
        // unwrap; total_cmp orders NaN above every number, so a NaN track
        // simply never wins the minimum.
        tracks
            .iter()
            .enumerate()
            .map(|(i, &t)| (i, c.mahalanobis(t)))
            .filter(|(_, m)| *m <= self.gate_sigma)
            .min_by(|a, b| a.1.total_cmp(&b.1))
            .map(|(i, _)| i)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rc(id: u32, pos: [f64; 3], range: f64) -> RangeConstraint {
        RangeConstraint {
            tag_id: 1,
            anchor_id: id,
            anchor_pos: pos,
            measured_range_m: range,
            uncertainty_m: 0.1,
            signal_quality: 0.9,
            at_ns: 0,
        }
    }

    #[test]
    fn refine_converges_to_true_point() {
        // True tag at (2, 2, 0); 3 anchors with exact ranges.
        let truth: [f64; 3] = [2.0, 2.0, 0.0];
        let anchors: [[f64; 3]; 3] = [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [0.0, 4.0, 0.0]];
        // UWB σ = 0.3 m (gate 0.9 m): the CSI prior must already be roughly in
        // the right place — UWB refines it, it does not localise from scratch.
        let constraints: Vec<RangeConstraint> = anchors
            .iter()
            .enumerate()
            .map(|(i, &a)| {
                let r = ((truth[0] - a[0]).powi(2) + (truth[1] - a[1]).powi(2) + (truth[2] - a[2]).powi(2)).sqrt();
                RangeConstraint { uncertainty_m: 0.3, ..rc(i as u32, a, r) }
            })
            .collect();

        let fusion = RangeConstraintFusion::default();
        // Biased CSI prior 0.7 m off-truth, within the 0.9 m gate.
        let res = fusion.refine([1.5, 1.5, 0.0], &constraints);
        let err = ((res.position[0] - 2.0).powi(2) + (res.position[1] - 2.0).powi(2)).sqrt();
        assert!(err < 0.05, "refined within 5 cm of truth, got err={err}");
        assert!(res.rejected_anchors.is_empty());
        assert!(res.rms_residual_sigma < 1.0);
    }

    #[test]
    fn inconsistent_constraint_is_gated_out() {
        // Prior near truth (2,2); a bogus 100 m range from anchor 9 is rejected.
        let mut constraints = vec![
            rc(0, [0.0, 0.0, 0.0], 2.83),
            rc(1, [4.0, 0.0, 0.0], 2.83),
        ];
        constraints.push(rc(9, [0.0, 4.0, 0.0], 100.0)); // absurd
        let fusion = RangeConstraintFusion::default();
        let res = fusion.refine([2.0, 2.0, 0.0], &constraints);
        assert!(res.rejected_anchors.contains(&9), "absurd range gated out");
    }

    #[test]
    fn consistency_gate_and_residual() {
        let c = rc(0, [0.0, 0.0, 0.0], 5.0);
        // Point at distance 5.0 → zero residual, consistent.
        assert!(c.residual([5.0, 0.0, 0.0]).abs() < 1e-9);
        assert!(c.is_consistent([5.0, 0.0, 0.0], 3.0));
        // Point at distance 5.5 → 0.5 m / σ_eff; σ_eff = 0.1 / 0.9 (quality 0.9)
        // → 4.5σ → inconsistent at 3σ gate. (Updated for Lazarillo fix 2a:
        // upstream asserted exactly 5.0σ because quality was ignored.)
        assert!(!c.is_consistent([5.5, 0.0, 0.0], 3.0));
        assert!((c.mahalanobis([5.5, 0.0, 0.0]) - 4.5).abs() < 1e-6);
    }

    #[test]
    fn lazarillo_bad_prior_rejects_everything_with_plain_refine() {
        // Upstream failure mode, kept visible: prior 2 m off, σ=0.3 → gate 0.9 m.
        let truth = [2.0, 2.0, 0.0];
        let anchors: [[f64; 3]; 3] = [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [0.0, 4.0, 0.0]];
        let constraints: Vec<RangeConstraint> = anchors.iter().enumerate().map(|(i, &a)| {
            let r = ((truth[0]-a[0]).powi(2)+(truth[1]-a[1]).powi(2)+(truth[2]-a[2]).powi(2)).sqrt();
            RangeConstraint { uncertainty_m: 0.3, ..rc(i as u32, a, r) }
        }).collect();
        let fusion = RangeConstraintFusion::default();
        let res = fusion.refine([0.0, 0.0, 0.0], &constraints);
        assert_eq!(res.rejected_anchors.len(), 3, "all good ranges gated out by bad prior");
        assert!(res.rms_residual_sigma.is_infinite());
    }

    #[test]
    fn lazarillo_weak_prior_recovers_via_widened_gate_or_fallback() {
        let truth = [2.0, 2.0, 0.0];
        let anchors: [[f64; 3]; 3] = [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [0.0, 4.0, 0.0]];
        let constraints: Vec<RangeConstraint> = anchors.iter().enumerate().map(|(i, &a)| {
            let r = ((truth[0]-a[0]).powi(2)+(truth[1]-a[1]).powi(2)+(truth[2]-a[2]).powi(2)).sqrt();
            RangeConstraint { uncertainty_m: 0.3, ..rc(i as u32, a, r) }
        }).collect();
        let fusion = RangeConstraintFusion::default();
        let res = fusion.refine_weak_prior([0.0, 0.0, 0.0], 0.0, &constraints);
        let err = ((res.position[0]-truth[0]).powi(2)+(res.position[1]-truth[1]).powi(2)).sqrt();
        assert!(err < 0.10, "recovered within 10 cm from a 2.8 m-off prior, err={err}");
    }

    #[test]
    fn lazarillo_signal_quality_changes_the_answer() {
        // Two anchors disagree by 2 m with equal σ; the high-quality one must win.
        let good = RangeConstraint { signal_quality: 1.0, ..rc(0, [0.0, 0.0, 0.0], 3.0) };
        let bad = RangeConstraint { signal_quality: 0.1, ..rc(1, [4.0, 0.0, 0.0], 3.0) };
        let fusion = RangeConstraintFusion { gate_sigma: 30.0, ..Default::default() };
        let res = fusion.refine([1.5, 0.0, 0.0], &[good, bad]);
        // good anchor says x=3-4 on the axis... solution must lean to the good anchor's sphere
        let d_good = good.predicted_range(res.position);
        assert!((d_good - 3.0).abs() < 0.5, "solution tracks high-quality range, d={d_good}");
    }

    #[test]
    fn lazarillo_staleness_weight() {
        let c = RangeConstraint { at_ns: 1_000_000_000, ..rc(0, [0.0; 3], 1.0) };
        assert_eq!(c.staleness_weight(2_000_000_000, 2_000_000_000), 1.0);
        assert_eq!(c.staleness_weight(5_000_000_000, 2_000_000_000), 0.5);
        assert_eq!(c.staleness_weight(20_000_000_000, 2_000_000_000), 0.0);
    }

    #[test]
    fn lazarillo_tag_id_is_carried() {
        let c = RangeConstraint { tag_id: 7, ..rc(0, [0.0; 3], 1.0) };
        assert_eq!(c.tag_id, 7);
    }

    #[test]
    fn huge_max_age_does_not_overflow() {
        let c = rc(1, [0.0,0.0,0.0], 1.0);
        assert_eq!(c.staleness_weight(u64::MAX, u64::MAX / 2), 0.5);
    }

    #[test]
    fn lazarillo_stale_range_is_dropped_not_fused() {
        // Truth at (2,2,0): two fresh exact ranges + one absurd range from a
        // tag position measured 10 s ago (stale). Without fix 2b completion
        // the stale range gated out at the prior or dragged the solution.
        let truth = [2.0, 2.0, 0.0];
        let anchors: [[f64; 3]; 2] = [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0]];
        let now = 20_000_000_000u64;
        let mut constraints: Vec<RangeConstraint> = anchors.iter().enumerate().map(|(i, &a)| {
            let r = ((truth[0]-a[0]).powi(2)+(truth[1]-a[1]).powi(2)+(truth[2]-a[2]).powi(2)).sqrt();
            RangeConstraint { uncertainty_m: 0.3, at_ns: now - 1_000_000_000, ..rc(i as u32, a, r) }
        }).collect();
        // Stale absurd range: 100 m, captured 10 s ago, max_age 2 s -> weight 0.
        constraints.push(RangeConstraint { at_ns: now - 10_000_000_000, ..rc(9, [0.0, 4.0, 0.0], 100.0) });
        let fusion = RangeConstraintFusion::default();
        let res = fusion.refine_with_staleness([1.8, 1.8, 0.0], &constraints, now, 2_000_000_000);
        assert_eq!(res.stale_dropped, vec![9], "stale range reported as dropped");
        assert!(res.rejected_anchors.is_empty(), "stale range never reaches the gate");
        let err = ((res.position[0]-truth[0]).powi(2)+(res.position[1]-truth[1]).powi(2)).sqrt();
        assert!(err < 0.05, "solution not dragged by stale range, err={err}");
    }

    #[test]
    fn lazarillo_aged_range_fuses_at_half_weight() {
        // Two anchors disagree by 2 m on the x axis with equal sigma and
        // quality; the aged one (weight 0.5) must lose to the fresh one.
        let now = 20_000_000_000u64;
        let fresh = RangeConstraint { at_ns: now, ..rc(0, [0.0, 0.0, 0.0], 3.0) };
        let aged = RangeConstraint { at_ns: now - 3_000_000_000, ..rc(1, [4.0, 0.0, 0.0], 3.0) };
        let fusion = RangeConstraintFusion { gate_sigma: 30.0, ..Default::default() };
        let res = fusion.refine_with_staleness([1.5, 0.0, 0.0], &[fresh, aged], now, 2_000_000_000);
        assert!(res.stale_dropped.is_empty());
        // weights 1 : 0.5 -> solution splits 2:1 toward the fresh anchor's
        // sphere (residuals equal-weighted): x_fresh_side residual 2*d = d_aged
        let d_fresh = (fresh.predicted_range(res.position) - 3.0).abs();
        let d_aged = (aged.predicted_range(res.position) - 3.0).abs();
        assert!(d_aged > 1.5 * d_fresh, "fresh range dominates, d_fresh={d_fresh} d_aged={d_aged}");
    }

    #[test]
    fn lazarillo_regate_at_final_ejects_prior_consistent_outlier() {
        // Bogus anchor whose range is consistent at the prior (2.6 sigma)
        // but contradicted by the converged solution (~3.3 sigma): fix 4 must
        // eject it at the re-gate and re-solve, ending on the good anchors.
        let truth = [2.0, 2.0, 0.0];
        let good: [[f64; 3]; 3] = [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [0.0, 4.0, 0.0]];
        let mut constraints: Vec<RangeConstraint> = good.iter().enumerate().map(|(i, &a)| {
            let r = ((truth[0]-a[0]).powi(2)+(truth[1]-a[1]).powi(2)+(truth[2]-a[2]).powi(2)).sqrt();
            RangeConstraint { uncertainty_m: 0.1, ..rc(i as u32, a, r) }
        }).collect();
        // Bogus: anchor (2, 0.8, 0), range 0.05 m, sigma 0.3 -> sigma_eff 0.333.
        // At prior (2, 1.7, 0): predicted 0.9, residual 0.85 -> 2.6 sigma, admitted.
        // At truth (2, 2, 0): predicted 1.2, residual 1.15 -> 3.5 sigma, ejected.
        // Its weight (9) is far below the good anchors' (81 each), so the
        // converged solution stays near truth and the re-gate fires.
        constraints.push(RangeConstraint { uncertainty_m: 0.3, ..rc(9, [2.0, 0.8, 0.0], 0.05) });
        let fusion = RangeConstraintFusion::default();
        let res = fusion.refine([2.0, 1.7, 0.0], &constraints);
        assert!(res.rejected_anchors.contains(&9), "outlier ejected at the final re-gate");
        let err = ((res.position[0]-truth[0]).powi(2)+(res.position[1]-truth[1]).powi(2)).sqrt();
        assert!(err < 0.05, "re-solved on good anchors, err={err}");
    }

    #[test]
    fn lazarillo_nonfinite_result_is_detected() {
        let base = RefineResult {
            position: [0.0; 3],
            rms_residual_sigma: 0.0,
            rejected_anchors: Vec::new(),
            stale_dropped: Vec::new(),
            iterations: 0,
        };
        assert!(base.is_finite());
        assert!(!RefineResult { position: [f64::NAN, 0.0, 0.0], ..base.clone() }.is_finite());
        assert!(!RefineResult { rms_residual_sigma: f64::INFINITY, ..base }.is_finite());
    }

    #[test]
    fn lazarillo_multilaterate_is_uwb_only_fallback() {
        // All-gated prior case: multilateration ignores the bad prior and
        // localises from UWB ranges alone (CSI never suppresses alarms).
        let truth = [2.0, 2.0, 0.0];
        let anchors: [[f64; 3]; 3] = [[0.0, 0.0, 0.0], [4.0, 0.0, 0.0], [0.0, 4.0, 0.0]];
        let constraints: Vec<RangeConstraint> = anchors.iter().enumerate().map(|(i, &a)| {
            let r = ((truth[0]-a[0]).powi(2)+(truth[1]-a[1]).powi(2)+(truth[2]-a[2]).powi(2)).sqrt();
            RangeConstraint { uncertainty_m: 0.3, ..rc(i as u32, a, r) }
        }).collect();
        let res = RangeConstraintFusion::default().multilaterate(&constraints);
        assert!(res.is_finite());
        let err = ((res.position[0]-truth[0]).powi(2)+(res.position[1]-truth[1]).powi(2)).sqrt();
        assert!(err < 0.10, "UWB-only fallback localises near truth, err={err}");
    }

    #[test]
    fn lazarillo_associate_nan_track_does_not_panic() {
        let c = rc(0, [0.0, 0.0, 0.0], 3.0);
        let fusion = RangeConstraintFusion::default();
        let tracks = [[f64::NAN, 0.0, 0.0], [3.0, 0.0, 0.0]];
        assert_eq!(fusion.associate(&tracks, &c), Some(1));
    }

    #[test]
    fn associate_picks_nearest_consistent_track() {
        let c = rc(0, [0.0, 0.0, 0.0], 3.0); // anchor at origin, range 3
        let fusion = RangeConstraintFusion::default();
        // Track A at distance 3 (consistent), B at distance 8 (way off).
        let tracks = [[3.0, 0.0, 0.0], [8.0, 0.0, 0.0]];
        assert_eq!(fusion.associate(&tracks, &c), Some(0));
        // If no track is within gate, None.
        let far = [[20.0, 0.0, 0.0], [25.0, 0.0, 0.0]];
        assert_eq!(fusion.associate(&far, &c), None);
    }
}

pub mod lazarillo;
