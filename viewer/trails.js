// Travel time from archived OpenFOAM samples. No synthetic wind or extrapolated wake.
export function travel(a){
  const times=new Float64Array(a.length/4);
  for(let i=1;i<times.length;i++){
    const j=i*4;
    const ds=Math.hypot(a[j]-a[j-4],a[j+1]-a[j-3],a[j+2]-a[j-2]);
    times[i]=times[i-1]+ds/Math.max(.1,(a[j+3]+a[j-1])*.5);
  }
  return times
}
