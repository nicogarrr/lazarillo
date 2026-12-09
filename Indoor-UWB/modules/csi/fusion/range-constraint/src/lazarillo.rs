//! Lazarillo integration boundary. Simulated host use; no radio driver.
use crate::{RangeConstraint,RangeConstraintFusion,RefineResult};
#[derive(Clone,Copy,Debug)]
pub struct FrameKey { pub tag_id:u32, pub boot_id:u64, pub frame_id:u32 }
#[derive(Clone,Copy,Debug)]
pub struct UwbObservation { pub key:FrameKey, pub range:RangeConstraint }
#[derive(Clone,Copy,Debug)]
pub struct AssociatedPrior { pub key:FrameKey, pub at_ns:u64, pub position_m:[f64;3] }
#[derive(Debug,PartialEq)]
pub enum InputError { Empty, Identity, Clock, Invalid, Insufficient }
fn same(a:FrameKey,b:FrameKey)->bool {a.tag_id==b.tag_id&&a.boot_id==b.boot_id&&a.frame_id==b.frame_id}
/// Frame IDs identify externally surveyed metre frames, not inferred CSI identity.
/// Requires explicit track association. CSI absence never inhibits alarm output.
/// IMU deliberately is not accepted until an independently tested contract exists.
pub fn refine_associated(key:FrameKey,now_ns:u64,max_age_ns:u64,prior:AssociatedPrior,uwb:&[UwbObservation])->Result<RefineResult,InputError>{
 if uwb.is_empty(){return Err(InputError::Empty)}
 if !same(key,prior.key){return Err(InputError::Identity)}
 if max_age_ns==0||prior.at_ns>now_ns||now_ns-prior.at_ns>max_age_ns{return Err(InputError::Clock)}
 if !prior.position_m.iter().all(|v|v.is_finite()){return Err(InputError::Invalid)}
 let mut ranges=Vec::new();let mut ids=std::collections::HashSet::new();
 for o in uwb {let r=o.range;
  if !same(key,o.key)||r.tag_id!=key.tag_id{return Err(InputError::Identity)}
  if r.at_ns>now_ns||now_ns-r.at_ns>max_age_ns{return Err(InputError::Clock)}
  if !ids.insert(r.anchor_id)||!r.anchor_pos.iter().all(|v|v.is_finite())||!r.measured_range_m.is_finite()||r.measured_range_m<0.0||!r.uncertainty_m.is_finite()||r.uncertainty_m<=0.0||!r.signal_quality.is_finite()||r.signal_quality<=0.0||r.signal_quality>1.0{return Err(InputError::Invalid)}
  ranges.push(r);
 }
 if ranges.len()<4{return Err(InputError::Insufficient)}
 // Uses the actual extracted upstream solver. Geometry remains caller-validated.
 let fusion=RangeConstraintFusion::default();
 let res=fusion.refine_with_staleness(prior.position_m,&ranges,now_ns,max_age_ns);
 if res.is_finite(){
  Ok(res)
 }else{
  // Bad prior or all ranges gated: do NOT keep the prior and do NOT fail the
  // person pipeline. Fall back to UWB-only multilateration. CSI is advisory
  // and never suppresses or closes an alarm; this path only changes the fix.
  Ok(fusion.multilaterate(&ranges))
 }
}
#[cfg(test)] mod tests {
 use super::*;
 fn fixture()->(FrameKey,AssociatedPrior,Vec<UwbObservation>){
 let k=FrameKey{tag_id:7,boot_id:3,frame_id:1};let p=[2.0_f64,2.0,1.0];
 let a=[[0.0,0.0,0.0],[4.0,0.0,0.0],[0.0,4.0,0.0],[0.0,0.0,3.0]];
 (k,AssociatedPrior{key:k,at_ns:100,position_m:p},a.iter().enumerate().map(|(i,a)|UwbObservation{key:k,range:RangeConstraint{tag_id:7,anchor_id:i as u32,anchor_pos:*a,measured_range_m:(0..3).map(|j|(p[j]-a[j]).powi(2)).sum::<f64>().sqrt(),uncertainty_m:0.1,signal_quality:1.0,at_ns:100}}).collect())}
 #[test]fn synthetic_uwb_to_actual_constraint_solver(){let(k,p,u)=fixture();let r=refine_associated(k,100,20,p,&u).unwrap();assert!(r.rms_residual_sigma<1e-6);assert!(r.rejected_anchors.is_empty());}
 #[test]fn wrong_tag_boot_frame_fail(){for field in 0..3{let(k,p,mut u)=fixture();match field{0=>u[0].key.tag_id=8,1=>u[0].key.boot_id=4,_=>u[0].key.frame_id=2};assert_eq!(refine_associated(k,100,20,p,&u).unwrap_err(),InputError::Identity);}}
 #[test]fn stale_future_duplicate_nan_fail(){for field in 0..4{let(k,p,mut u)=fixture();match field{0=>u[0].range.at_ns=0,1=>u[0].range.at_ns=101,2=>u[1].range.anchor_id=0,_=>u[0].range.measured_range_m=f64::NAN};assert!(refine_associated(k,100,20,p,&u).is_err());}}
 #[test]fn missing_csi_or_ranges_not_zero_motion(){let(k,p,u)=fixture();assert_eq!(refine_associated(k,100,20,p,&[]).unwrap_err(),InputError::Empty);assert_eq!(refine_associated(k,100,20,p,&u[..3]).unwrap_err(),InputError::Insufficient);let mut stale=p;stale.at_ns=0;assert_eq!(refine_associated(k,100,20,stale,&u).unwrap_err(),InputError::Clock);}
 #[test]fn all_ranges_gated_falls_back_to_uwb_only(){
  // Prior ~2.9 m off with sigma 0.1 (gate 0.3 m): plain refine rejects every
  // range and returns the prior with rms=inf. refine_associated must instead
  // return a finite UWB-only multilateration near the true position.
  let(k,mut p,u)=fixture();p.position_m=[0.0,0.0,0.0];
  let res=refine_associated(k,100,20,p,&u).unwrap();
  assert!(res.rms_residual_sigma.is_finite());
  assert!(res.position.iter().all(|v|v.is_finite()));
  assert!(res.position.iter().zip([2.0,2.0,1.0]).all(|(a,b)|(a-b).abs()<0.15));
  assert!(res.rejected_anchors.is_empty()); // fallback uses all UWB ranges
 }
 #[test]fn nonfinite_solver_output_is_fatal_marker(){
  // The host binary checks RefineResult::is_finite(); a non-finite solve must
  // never be presented as a valid refined fix.
  let r=RefineResult{position:[f64::NAN,0.0,0.0],rms_residual_sigma:1.0,
   rejected_anchors:Vec::new(),stale_dropped:Vec::new(),iterations:0};
  assert!(!r.is_finite());
  let r2=RefineResult{position:[0.0;3],rms_residual_sigma:f64::INFINITY,..r};
  assert!(!r2.is_finite());
 }
}
