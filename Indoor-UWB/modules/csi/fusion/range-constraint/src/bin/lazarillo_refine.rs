// Host IPC, not linked into GPL DW3000 firmware. One whitespace-delimited request.
use ruview_lite_range_constraint::{RangeConstraint,lazarillo::*};
use std::io::{self,Read};
fn run()->Result<(),Box<dyn std::error::Error>>{
 let mut s=String::new();io::stdin().read_to_string(&mut s)?;let mut it=s.split_whitespace();
 macro_rules! n {($t:ty)=>{it.next().ok_or("missing field")?.parse::<$t>()?}}
 let key=FrameKey{tag_id:n!(u32),boot_id:n!(u64),frame_id:n!(u32)};let now=n!(u64);let age=n!(u64);
 let p=AssociatedPrior{key,at_ns:now,position_m:[n!(f64),n!(f64),n!(f64)]};let count=n!(usize);
 if count>64{return Err("too many anchors".into())}let mut u=Vec::new();
 for _ in 0..count{u.push(UwbObservation{key,range:RangeConstraint{tag_id:key.tag_id,anchor_id:n!(u32),anchor_pos:[n!(f64),n!(f64),n!(f64)],measured_range_m:n!(f64),uncertainty_m:n!(f64),signal_quality:n!(f32),at_ns:now}})}
 if it.next().is_some(){return Err("trailing input".into())}
 let r=refine_associated(key,now,age,p,&u).map_err(|e|format!("{:?}",e))?;
 // Fallback already ran inside refine_associated; if even that is non-finite
 // there is no usable fix and the host must not treat it as refined.
 if !r.is_finite(){return Err("nonfinite result".into())}
 print!("{} {} {} {} {}",r.position[0],r.position[1],r.position[2],r.rms_residual_sigma,r.rejected_anchors.len());
 for id in &r.rejected_anchors{print!(" {}",id)}
 println!();Ok(())
}
fn main(){if let Err(e)=run(){eprintln!("rejected: {}",e);std::process::exit(2)}}
