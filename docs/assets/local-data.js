'use strict';
// Static GitHub Pages preview of the original Phase 2 recommendation baseline.
// Source of truth: StudySpot_Phase2_Rev/app/recommend.py. No trained model.
const StudySpotPreview = (() => {
  let catalog=null;
  const textOrder=(a,b)=>{a=a.toLowerCase();b=b.toLowerCase();return a<b?-1:a>b?1:0};
  const abort=options=>{if(options?.signal?.aborted)throw new DOMException('Aborted','AbortError')};
  async function places(options={}) {
    abort(options);
    if(!catalog){
      const res=await fetch(new URL('places.json',document.baseURI),{cache:'no-store',signal:options.signal});
      if(!res.ok)throw Error('Dataset unavailable');
      catalog=(await res.json()).sort((a,b)=>textOrder(a.name,b.name));
    }
    abort(options);return catalog;
  }
  function round(n,d=1){const m=10**d,t=n*m,base=Math.floor(t);if(Number.isInteger(n*2**(d+1))&&t-base===.5)return (base+(base%2))/m;return Number(n.toFixed(d))}
  function haversine(a,b,c,d){const rad=x=>x*Math.PI/180;const z=Math.sin(rad(c-a)/2)**2+Math.cos(rad(a))*Math.cos(rad(c))*Math.sin(rad(d-b)/2)**2;return 6371*2*Math.asin(Math.min(1,Math.sqrt(z)))}
  function fit(p,key){
    const maps={wifi:{Good:1,Fair:.65,'Available (quality unknown)':.5,Unavailable:0},outlets:{Many:1,Moderate:.75,Few:.35,'Available (quantity unknown)':.5,Unavailable:0},ac:{AC:1,'AC and fan':1,Fan:0,'No cooling':0}};
    return maps[key]?.[p[key==='ac'?'cooling':key]]??null;
  }
  function rank(records,prefs={}){
    const p={budget:50000,radius:5,mode:'any',seating:'any',facilities:['wifi','outlets'],...prefs};
    const out=[];
    for(const place of records){
      const components=[];
      const add=(criterion,weight,fit,reason)=>components.push({criterion,weight,fit,reason});
      const lo=place.price_min,hi=place.price_max;
      if(lo==null||hi==null)add('Budget',25,null,'Price range not reported.');
      else if(p.budget<lo)add('Budget',25,0,'Reported minimum exceeds your budget.');
      else if(p.budget>=hi)add('Budget',25,1,'Reported price range fits your budget.');
      else add('Budget',25,.5,'Part of the reported range fits; check menu prices.');
      let dist=null, distance_basis=null;
      if(p.origin_lat==null&&p.origin_lon==null){
        if(place.campus_distance_km!=null){dist=Number(place.campus_distance_km);distance_basis='reported_from_campus';}
      }else if(p.origin_lat!=null&&p.origin_lon!=null&&place.latitude!=null&&place.longitude!=null){
        dist=haversine(p.origin_lat,p.origin_lon,place.latitude,place.longitude);
        distance_basis='calculated_from_reported_coordinates';
      }
      if(dist!=null){
        if(dist>p.radius)continue;
        const reason=distance_basis==='reported_from_campus'?'Research-sheet straight-line distance from BINUS Anggrek; coordinates not independently verified.':'Straight-line distance from supplied origin, using map-reported coordinates.';
        add('Distance',20,Math.max(0,1-dist/p.radius),dist.toFixed(2)+' km. '+reason);
      }else add('Distance',20,null,'No sourced distance for selected origin; radius not applied to this location.');
      const facilities=[...new Set(p.facilities)];
      for(const key of facilities){const v=fit(place,key);add(({wifi:'Wi-Fi',outlets:'Power outlets',ac:'Air conditioning'})[key],30/facilities.length,v,v==null?'Source has no clear observation.':'Based on reported facilities; not measured independently.')}
      const study=[];
      if(p.mode==='individual'){const v=({Quiet:1,Moderate:.5,Noisy:0})[place.noise]??null;study.push(['Quiet study',v,v==null?'Noise level not measured.':'Reported noise level.'])}
      else if(p.mode==='group'){const v=place.group_friendly==null?null:Number(place.group_friendly);study.push(['Group study',v,v==null?'Group suitability not confirmed.':'Reported group suitability.'])}
      if(p.seating!=='any'){const v=place.seating==null?null:Number((p.seating==='indoor'?['Indoor','Indoor and outdoor']:['Outdoor','Indoor and outdoor','Rooftop']).includes(place.seating));study.push(['Seating',v,v==null?'Seating not reported.':('Reported seating: '+place.seating+'.')])}
      for(const [name,value,reason] of study)add(name,25/study.length,value,reason);
      const total=components.reduce((s,c)=>s+c.weight,0), known=components.reduce((s,c)=>s+(c.fit==null?0:c.weight),0), pts=components.reduce((s,c)=>s+(c.fit==null?0:c.weight*c.fit),0);
      out.push({...place,score:round(100*pts/total),coverage:round(100*known/total),distance_km:dist==null?null:round(dist,2),distance_basis,criteria:components});
    }
    return out.sort((a,b)=>b.score-a.score||b.coverage-a.coverage||textOrder(a.name,b.name));
  }
  async function json(url,options={}){
    const rows=await places(options);
    if(url==='/api/places')return {count:rows.length,places:rows};
    if(url==='/api/recommendations'){const ranked=rank(rows,JSON.parse(options.body||'{}'));return {method:'weighted_content_based_baseline',count:ranked.length,places:ranked,ml_trained:false,radius_checked:ranked.filter(x=>x.distance_basis!=null).length,radius_verified:0,radius_reported_from_sheet:ranked.filter(x=>x.distance_basis==='reported_from_campus').length,warnings:[...(JSON.parse(options.body||'{}').mode==='individual'||JSON.parse(options.body||'{}').mode==='group'?['Noise and group-study suitability have not been independently observed; study-mode ranking is limited.']:[]),'Distance is straight-line based on research-sheet coordinates, not travel time or independently verified access.']}}
    const found=rows.find(x=>('/api/places/'+x.id)===url);if(!found)throw Error('Place not found');return found;
  }
  return {json,rank};
})();