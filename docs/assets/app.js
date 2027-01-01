'use strict';
const $=id=>document.getElementById(id);
const money=n=>new Intl.NumberFormat('id-ID',{style:'currency',currency:'IDR',maximumFractionDigits:0}).format(n);
const unknown=v=>v===null||v===undefined||v===''?'Not verified':String(v);
const price=p=>p.price_min==null||p.price_max==null?'Price not verified':p.price_max===0?'Free':money(p.price_min)+'–'+money(p.price_max);
function node(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;}
function storageGet(key){try{return localStorage.getItem(key)}catch{return null}}
function storageSet(key,value){try{localStorage.setItem(key,value)}catch{}}
function theme(mode){document.documentElement.dataset.theme=mode;$('theme').setAttribute('aria-label',`Switch to ${mode==='dark'?'light':'dark'} theme`);document.querySelector('meta[name="theme-color"]').content=mode==='dark'?'#141f1a':'#f1f2ea';storageSet('studyspot-theme',mode)}
theme(storageGet('studyspot-theme')==='dark'?'dark':'light');
$('theme').addEventListener('click',()=>theme(document.documentElement.dataset.theme==='dark'?'light':'dark'));
let request=null,detailRequest=null,allPlaces=[],current=[],ranking=false,view='list',filtered=[],mapSelected=null,mapUrl='',appliedQuery='',appliedArea='';
const savedKey='studyspot-favorites-v1';
function readSaved(){try{const arr=JSON.parse(storageGet(savedKey)||'[]');return new Set(Array.isArray(arr)?arr.filter(x=>Number.isSafeInteger(x)&&x>0):[])}catch{return new Set()}}
const savedPlaces=readSaved();
const compareIds=new Set();
// Session-only results from user-confirmed venue media, never live capacity.
const venueSeatEstimates=new Map();
function seatEstimate(payload){
  if(payload?.status!=='experimental_estimate')return null;
  const empty=payload.empty_seats_estimate,occupied=payload.occupied_seats_estimate;
  if(!Number.isSafeInteger(empty)||!Number.isSafeInteger(occupied)||empty<0||occupied<0||!Number.isSafeInteger(empty+occupied))return null;
  return {empty,total:empty+occupied};
}
function seatAvailability(id){
  const estimate=venueSeatEstimates.get(id);
  if(!estimate)return 'Not measured';
  return estimate.total===0?'No chairs detected':estimate.empty+'/'+estimate.total+' detected (estimate)';
}
let savedOnly=false;
function refreshUtilities(){
  $('saved-toggle').textContent=(savedOnly?'Showing saved':'Saved places')+' ('+savedPlaces.size+')';
  $('saved-toggle').setAttribute('aria-pressed',String(savedOnly));
  $('compare-count').textContent=compareIds.size+'/3 selected'+(compareIds.size===1?'. Pick one more.':'');
  $('tray').hidden=compareIds.size===0;
  $('compare-open').disabled=compareIds.size<2;
  $('compare-clear').disabled=compareIds.size===0;
}
function toggleSaved(id){
  if(savedPlaces.has(id))savedPlaces.delete(id);else savedPlaces.add(id);
  storageSet(savedKey,JSON.stringify([...savedPlaces]));
  refreshUtilities();filter();
}
function toggleCompare(id){
  if(compareIds.has(id))compareIds.delete(id);
  else if(compareIds.size<3)compareIds.add(id);
  else { $('compare-count').textContent='Maximum 3 places. Clear a selection first.';return }
  refreshUtilities();filter();
}
function compareDialog(){
  const root=$('compare-content');
  const places=[...compareIds].map(id=>allPlaces.find(p=>p.id===id)).filter(Boolean);
  root.replaceChildren();
  if(places.length<2)return;
  const table=node('table','compare-table');
  const head=node('thead'),hrow=node('tr');
  hrow.append(node('th','', 'Feature'));
  for(const p of places){const h=node('th','',p.name);h.scope='col';hrow.append(h)}
  head.append(hrow);table.append(head);
  const body=node('tbody');
  const fields=[
    ['Area',p=>p.area],['Reported price',p=>price(p)],['Campus distance',p=>p.campus_distance_km==null?'Not verified':p.campus_distance_km+' km (straight-line)'],
    ['Wi-Fi',p=>unknown(p.wifi)],['Power outlets',p=>unknown(p.outlets)],
    ['Cooling',p=>unknown(p.cooling)],['Seating',p=>unknown(p.seating)],
    ['Available chairs',p=>seatAvailability(p.id)],['Opening hours',p=>unknown(p.hours)]
  ];
  for(const [label,fn] of fields){
    const r=node('tr'),h=node('th','',label);h.scope='row';r.append(h);
    for(const p of places)r.append(node('td','',fn(p)));
    if(new Set(places.map(fn)).size>1)r.className='differs';body.append(r);
  }
  table.append(body);
  const scroller=node('div','compare-scroll');scroller.tabIndex=0;scroller.setAttribute('aria-label','Scrollable comparison table');scroller.append(table);root.append(scroller);
  $('compare-dialog').showModal();
}
$('saved-toggle').addEventListener('click',()=>{savedOnly=!savedOnly;refreshUtilities();filter()});
$('compare-clear').addEventListener('click',()=>{compareIds.clear();refreshUtilities();filter();$('saved-toggle').focus()});
$('compare-open').addEventListener('click',compareDialog);
$('compare-close').addEventListener('click',()=>$('compare-dialog').close());
refreshUtilities();
const staticPreview=typeof StudySpotPreview!=='undefined';
async function json(url,options={}){if(staticPreview)return StudySpotPreview.json(url,options);const r=await fetch(url,{...options,cache:'no-store'});if(!r.ok)throw Error('Request failed');return r.json()}
function readPrefs(){return {budget:Number($('budget').value),radius:Number($('radius').value),mode:$('mode').value,seating:$('seating').value,facilities:[...document.querySelectorAll('[name="facility"]:checked')].map(x=>x.value)}}
function restorePrefs(){try{const p=JSON.parse(storageGet('studyspot-preferences-v2'));if(!p)return;if(Number.isInteger(p.budget)&&p.budget>=0&&p.budget<=2000000)$('budget').value=p.budget;for(const k of ['radius','mode','seating']){if([...$(k).options].some(x=>x.value===String(p[k])))$(k).value=p[k]}if(Array.isArray(p.facilities))for(const cb of document.querySelectorAll('[name="facility"]'))cb.checked=p.facilities.includes(cb.value)}catch{}}
restorePrefs();
function scoreBar(p){const row=node('span','score-row');row.append(node('span','score',`${p.score}% match`),node('span','coverage',`${p.coverage}% data coverage`));const track=node('span','score-track'),fill=node('span','score-fill');fill.style.width=`${Math.max(0,Math.min(100,p.score))}%`;track.setAttribute('aria-hidden','true');track.append(fill);row.append(track);return row}
function illustration(artName,extraClass){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),use=document.createElementNS(ns,'use');
  svg.setAttribute('class','art '+extraClass);svg.setAttribute('aria-hidden','true');use.setAttribute('href','#art-'+artName);svg.append(use);return svg;
}
// Curated public-display assets are deliberately separate from the research and AI dataset.
// Verify the branch name as well as the stable ID before showing an actual photo.
const venuePhotos=Object.freeze({
  2:Object.freeze({"name": "Tsuka Ramen • Kemanggisan", "url": "https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsEgVYkNsZ9ll1GwhrEjULf_B86MJeeunYM50rcn_veUVgZZF5ckBuqnzClbEBHxTHHsBAoQcJ157UZAxHXxPhYgdqS4nzU9XhMh3Y8VJ3WHfQUZtqBc4SoILck0LTZ4KfwvI0jB_BDQRobKBUXd4jyof8rS4jNpEmJVCcmRbnRS7KlChV4XH1wBJPGPRgedj/w486-h640/WhatsApp%20Image%202026-11-10%20at%201.03.40%20AM.jpeg", "source": "https://jakbarfoodguide.blogspot.com/2026/11/food-hunting-di-jakbar-menilik-menu.html", "alt": "Tsuka Ramen Kemanggisan counter and entrance", "credit": "Photo: Jakbar Food Guide", "provisional": true}),
  3:Object.freeze({"name": "The Cortado", "url": "https://cove-blog-id.sgp1.cdn.digitaloceanspaces.com/cove-blog-id/2022/07/The-Cortado.webp", "source": "https://blog.cove.id/tempat-makan-di-binus-kemanggisan/", "alt": "Temporary photo reference for The Cortado", "credit": "Photo: @the.cortado via Cove", "provisional": true}),
  4:Object.freeze({"name": "TOMORO Coffee • BINUS Anggrek", "url": "https://asset.kompas.com/crops/T9uhsL789ezvUI3sd815PQA9W30%3D/1x0%3A1600x1066/750x500/data/photo/2023/05/15/64624f91105fb.jpeg", "source": "https://www.kompas.com/food/read/2024/11/01/173300475/tomoro-coffee-targetkan-punya-1.000-gerai-pada-2024", "alt": "TOMORO Coffee brand example", "credit": "Photo: Kompas / TOMORO Coffee", "provisional": true, "photoType": "Brand example only — exact Binus Anggrek branch not confirmed."}),
  7:Object.freeze({"name": "+62 Coffee & Space • Tanjung Duren", "url": "https://photos.eatout.id/photos/7640.jpg", "source": "https://eatout.id/tempat/62-coffee-space-tanjung-duren-tanjung-duren", "alt": "Temporary gallery image for +62 Coffee & Space • Tanjung Duren", "credit": "Photo: +62 Coffee & Space - Tanjung Duren via EatOut", "provisional": true}),
  8:Object.freeze({"name": "Titik Koma • Kemanggisan", "url": "https://photos.eatout.id/photos/7642.jpg", "source": "https://eatout.id/tempat/titik-koma-tanjung-duren", "alt": "Titik Koma Tanjung Duren counter", "credit": "Photo: Titik Koma Tanjung Duren via EatOut", "provisional": true, "photoType": "Same-brand example: Tanjung Duren branch, not Kemanggisan."}),
  9:Object.freeze({"name": "Aming Coffee • Tanjung Duren", "url": "https://d2jgpj59n9tcev.cloudfront.net/custom-assets/1/aming-coffee-tanjung-duren-faj2PEXmGttSFqV04CMTMtQlQaHWLzjnQGoz0qIm.png", "source": "https://jendela.com/artikel/intermezzo/cafe-24-jam-tempat-nongkrong-malam-jakarta-barat", "alt": "Temporary photo reference for Aming Coffee • Tanjung Duren", "credit": "Photo: Jendela.com", "provisional": true}),
  11:Object.freeze({"name": "Kopi Noha • Kemanggisan", "url": "https://d2jgpj59n9tcev.cloudfront.net/custom-assets/1/kopi-noha-kemanggisan-kNzHYYXD2TKJrmYVflB8VneagMM8pVUnNekS7yck.png", "source": "https://jendela.com/artikel/intermezzo/cafe-24-jam-tempat-nongkrong-malam-jakarta-barat", "alt": "Temporary photo reference for Kopi Noha • Kemanggisan", "credit": "Photo: Jendela.com", "provisional": true}),
  13:Object.freeze({"name": "Chickin-san • Palmerah", "url": "https://img.caribisnis.id/biz/ch/chickin-san-palmerah-palm-imp1.jpg", "source": "https://caribisnis.id/restoran/jakarta-barat/palmerah/chickin-san-palmerah-palm-imp1", "alt": "Chickin-san Palmerah menu", "credit": "Photo: CariBisnis listing", "provisional": true, "photoType": "Menu reference only — not a venue interior."}),
  14:Object.freeze({"name": "Alana Justbaked • Kemanggisan", "url": "https://awsimages.detik.net.id/community/media/visual/2026/01/12/alana-justbaked-1768205771953.jpeg?q=90&w=700", "source": "https://food.detik.com/foto-kuliner/d-8309015/artisan-bakery-terbaru-ini-punya-kue-dan-pastry-mulai-rp-8-ribuan", "alt": "Alana Justbaked Kemanggisan bakery counter", "credit": "Photo: detikcom / Riska Fitria", "provisional": true}),
  16:Object.freeze({"name": "K3MART • Palmerah", "url": "https://hypelist.com/_next/image?url=https%3A%2F%2Fassets.hypelist.com%2Fplaces%252FChIJcZCr4qf3aS4RRWqXP-_5MyQ.png&w=1920&q=85", "source": "https://hypelist.com/public/hypelist/grub-and-chug-55fb12a1?item=b3c820eb-f059-4b94-8dc0-e5e40407e4ee", "alt": "K3MART at Tengah District Compound", "credit": "Photo: Hypelist venue listing", "provisional": true}),
  17:Object.freeze({"name": "Kopi Selamat Pagi • Bang Pitung", "url": "https://www.gudangreview.com/images/w512-h640/kopi-selamat-pagi-palmerah.webp", "source": "https://www.gudangreview.com/2024/04/kopi-selamat-pagi-palmerah/", "alt": "Kopi Selamat Pagi Palmerah counter", "credit": "Photo: @saepulhdyt via Gudangreview", "provisional": true}),
  18:Object.freeze({"name": "Toko Kopi TUKU • Kemanggisan", "url": "https://photos.eatout.id/photos/16857.jpg", "source": "https://eatout.id/tempat/toko-kopi-tuku-kemanggisan-slipi-palmerah", "alt": "Temporary gallery image for Toko Kopi TUKU • Kemanggisan", "credit": "Photo: Romi Yustira via EatOut", "provisional": true, "photoType": "Menu or product reference, not a venue interior."}),
  19:Object.freeze({"name": "Library BINUS • Anggrek", "url": "https://ugc.production.linktr.ee/c2196cda-0d6b-4908-9aa3-36d69409bded_ANGGREK-DFC3E6A9-51C8-441D-B376-E6AF3C3344C9.jpeg", "source": "https://linktr.ee/binuslibrary", "alt": "Anggrek Library and Knowledge Center reception", "credit": "Photo: BINUS Library official profile", "provisional": false}),
  21:Object.freeze({"name": "Fore Coffee Kemanggisan", "url": "https://images.bisnis.com/posts/2025/04/14/1869103/fore_1_1744096311.jpg", "source": "https://market.bisnis.com/read/20250414/192/1869103/bukan-exit-strategi-ini-alasan-fore-coffee-fore-ipo-di-tengah-gejolak-global", "alt": "Fore Coffee brand example", "credit": "Photo: Bisnis.com / Fore Coffee", "provisional": true, "photoType": "Brand example only — exact Kemanggisan branch not confirmed."}),
  22:Object.freeze({"name": "Firstly Coffee", "url": "https://nibble-images.b-cdn.net/nibble/original_images/butterscotch-coffee-jakarta-04-.jpg", "source": "https://www.nibble.id/butterscotch-coffee-jakarta/", "alt": "Firstly Coffee drinks and food", "credit": "Photo: Firstly Coffee via Nibble", "provisional": true, "photoType": "Menu/product reference only — not a venue interior."}),
  23:Object.freeze({"name": "Kopimpa Coffee", "url": "https://image.idntimes.com/post/20240706/1720233157744-b9525602b7a0cdcf30573dba18d33241-9caf2111d87f6314c89ce4102a70ca74.jpg", "source": "https://www.idntimes.com/food/dining-guide/5-tempat-nongkrong-favorit-anak-binus-kemanggisan-asyik-buat-ngumpul-01-534cy-y08lcl", "alt": "Kopimpa Coffee outdoor seating", "credit": "Photo: @kopimpacoffee via IDN Times", "provisional": true}),
  24:Object.freeze({"name": "Kedai Kopi Koeii", "url": "https://photos.eatout.id/photos/16817.jpg", "source": "https://eatout.id/tempat/kedai-kopi-koeii-slipi-palmerah", "alt": "Temporary gallery image for Kedai Kopi Koeii", "credit": "Photo: EatOut photo listing via EatOut", "provisional": true}),
  25:Object.freeze({"name": "DUE Coffee and Kitchen", "url": "https://photos.eatout.id/photos/13960.jpg", "source": "https://eatout.id/tempat/due-coffee-and-kitchen-kebon-jeruk", "alt": "Temporary gallery image for DUE Coffee and Kitchen", "credit": "Photo: Fredy Efendy via EatOut", "provisional": true}),
  26:Object.freeze({"name": "Lola Coffee", "url": "https://photos.eatout.id/photos/13968.jpg", "source": "https://eatout.id/tempat/lola-coffee-kebayoran-lama", "alt": "Temporary gallery image for Lola Coffee", "credit": "Photo: Lola Coffee via EatOut", "provisional": true}),
  27:Object.freeze({"name": "Foodsomnia", "url": "https://d39wptbp5at4nd.cloudfront.net/media/74381_original_dibutuhkan-outlet-crew-waitress-di-foodsomnia-tanjung-duren.jpg", "source": "https://www.atmago.com/loker/dibutuhkan-outlet-crew-waitress-di-foodsomnia-tanjung-duren_79a78431-7595-4f38-824a-e866fa88fa90", "alt": "Temporary photo reference for Foodsomnia", "credit": "Photo: Foodsomnia job listing via AtmaGo", "provisional": true}),
  28:Object.freeze({"name": "Upstairs Coffee Signature", "url": "https://photos.eatout.id/photos/4483.jpg", "source": "https://eatout.id/tempat/upstairs-coffee-signature-puri-indah", "alt": "Temporary gallery image for Upstairs Coffee Signature", "credit": "Photo: rony bilberry via EatOut", "provisional": true, "photoType": "Menu or product reference, not a venue interior."}),
  29:Object.freeze({"name": "Gather Coffee & Kitchen", "url": "https://photos.eatout.id/photos/13957.jpg", "source": "https://eatout.id/tempat/gather-coffee-kitchen-kebon-jeruk", "alt": "Temporary gallery image for Gather Coffee & Kitchen", "credit": "Photo: EatOut photo listing via EatOut", "provisional": true}),
  30:Object.freeze({"name": "RENZ CAFE", "url": "https://photos.eatout.id/photos/72904.jpg", "source": "https://eatout.id/tempat/renz-cafe-kebon-jeruk", "alt": "Temporary gallery image for RENZ CAFE", "credit": "Photo: EatOut photo listing via EatOut", "provisional": true}),
  31:Object.freeze({"name": "Titik Koma • Tanjung Duren", "url": "https://photos.eatout.id/photos/7642.jpg", "source": "https://eatout.id/tempat/titik-koma-tanjung-duren", "alt": "Temporary gallery image for Titik Koma • Tanjung Duren", "credit": "Photo: Titik Koma Tanjung Duren via EatOut", "provisional": true}),
  32:Object.freeze({"name": "Starbucks • Tanjung Duren Barat", "url": "https://photos.eatout.id/photos/7744.jpg", "source": "https://eatout.id/tempat/starbucks-tanjung-duren-tanjung-duren", "alt": "Temporary gallery image for Starbucks • Tanjung Duren Barat", "credit": "Photo: Jeffrey Liandi via EatOut", "provisional": true}),
  33:Object.freeze({"name": "Morning Blues • Royal Mediterania", "url": "https://d2jgpj59n9tcev.cloudfront.net/custom-assets/1/morning-blues-uhFwtDdwf7LXEZZueovu7SteVycpytT7F87WZ881.png", "source": "https://jendela.com/artikel/intermezzo/cafe-24-jam-tempat-nongkrong-malam-jakarta-barat", "alt": "Temporary photo reference for Morning Blues • Royal Mediterania", "credit": "Photo: Jendela.com", "provisional": true}),
  34:Object.freeze({"name": "Starbucks • Kemanggisan Raya", "url": "https://photos.eatout.id/photos/16861.jpg", "source": "https://eatout.id/tempat/starbucks-kemanggisan-raya-slipi-palmerah", "alt": "Temporary gallery image for Starbucks • Kemanggisan Raya", "credit": "Photo: Starbucks Kemanggisan Raya via EatOut", "provisional": true}),
  36:Object.freeze({"name": "Starbucks • Central Park L1", "url": "https://photos.eatout.id/photos/10845.jpg", "source": "https://eatout.id/tempat/starbucks-central-park-grogol", "alt": "Temporary gallery image for Starbucks • Central Park L1", "credit": "Photo: Rajawali Robert via EatOut", "provisional": true}),
  39:Object.freeze({"name": "TOMORO Coffee • Tanjung Duren", "url": "https://asset.kompas.com/crops/T9uhsL789ezvUI3sd815PQA9W30%3D/1x0%3A1600x1066/750x500/data/photo/2023/05/15/64624f91105fb.jpeg", "source": "https://www.kompas.com/food/read/2024/11/01/173300475/tomoro-coffee-targetkan-punya-1-000-gerai-pada-2024", "alt": "TOMORO Coffee brand example", "credit": "Photo: Kompas / TOMORO Coffee", "provisional": true, "photoType": "Brand example only — exact Tanjung Duren branch not confirmed."}),
  40:Object.freeze({"name": "Sudutsatu • Tanjung Duren", "url": "https://photos.eatout.id/photos/7599.jpg", "source": "https://eatout.id/tempat/sudutsatu-cafe-tanjung-duren", "alt": "Temporary gallery image for Sudutsatu • Tanjung Duren", "credit": "Photo: IM Traveller via EatOut", "provisional": true}),
  41:Object.freeze({"name": "Satu Meja • Tanjung Duren", "url": "https://cdn-strapi.prod.99iddev.net/assets/large_1_Satu_Meja_Tanjung_Duren_c3738a6fd2.jpg", "source": "https://www.rumah123.com/explore/kota-jakarta-barat/restoran-di-jakarta-barat/", "alt": "Temporary photo reference for Satu Meja • Tanjung Duren", "credit": "Photo: Pergi Kuliner via Rumah123", "provisional": true}),
  43:Object.freeze({"name": "CRAFTOTE Gallery & Coffee • Tomang", "url": "https://media.suara.com/pictures/970x544/2025/07/07/64101-bri.jpg", "source": "https://jogja.suara.com/read/2025/07/07/192939/pasangan-couplepreneur-ini-dapat-dukungan-bri-ekspansi-bisnis-sampai-amerika", "alt": "Craftote Gallery and Coffee crafts display", "credit": "Photo: Suara.com / BRI", "provisional": true, "photoType": "Gallery reference — seating or exact showroom location not confirmed."}),
  44:Object.freeze({"name": "Finka Coffee • Kelapa Dua", "url": "https://photos.eatout.id/photos/13961.jpg", "source": "https://eatout.id/tempat/finka-coffee-kebon-jeruk", "alt": "Temporary gallery image for Finka Coffee • Kelapa Dua", "credit": "Photo: EatOut photo listing via EatOut", "provisional": true}),
  45:Object.freeze({"name": "Coffee House Kahwa • Pejompongan", "url": "https://photos.eatout.id/photos/16836.jpg", "source": "https://eatout.id/tempat/coffee-house-kahwa-slipi-palmerah", "alt": "Temporary gallery image for Coffee House Kahwa • Pejompongan", "credit": "Photo: Coffee House Kahwa via EatOut", "provisional": true, "photoType": "Menu or product reference, not a venue interior."}),
  46:Object.freeze({"name": "Sohre Coffee • Bendungan Hilir", "url": "https://beritanasional.com/storage/2024/10/5-kafe-di-bendungan-hilir-yang-asyik-jadi-tempat-nongkrong-seharian-16102024-124929.jpg", "source": "https://beritanasional.com/detail/83337/5-kafe-di-bendungan-hilir-yang-asyik-jadi-tempat-nongkrong-seharian", "alt": "Temporary photo reference for Sohre Coffee • Bendungan Hilir", "credit": "Photo: Berita Nasional", "provisional": true}),
  47:Object.freeze({"name": "Fore Coffee • Green Ville", "url": "https://photos.eatout.id/photos/7649.jpg", "source": "https://eatout.id/tempat/fore-coffee-greenville-jakarta-tanjung-duren", "alt": "Temporary gallery image for Fore Coffee • Green Ville", "credit": "Photo: EatOut photo listing via EatOut", "provisional": true}),
  49:Object.freeze({"name": "ON ROOF • Bendungan Hilir", "url": "https://photos.eatout.id/photos/14446.jpg", "source": "https://eatout.id/tempat/on-roof-sudirman-benhil", "alt": "Temporary gallery image for ON ROOF • Bendungan Hilir", "credit": "Photo: zahrardine via EatOut", "provisional": true}),
  50:Object.freeze({"name": "C Code Coffee • Tomang", "url": "https://ak-d.tripcdn.com/images/1i6152224ogldemz4AFD8.jpg?proc=source%2Ftrip", "source": "https://www.trip.com/moments/detail/west-jakarta-1456608-11099644/", "alt": "C Code Coffee Tomang interior", "credit": "Photo: Trip.com contributor", "provisional": true}),
  51:Object.freeze({"name": "Senusa Kopi Indonesia", "url": "https://blue.kumparan.com/image/upload/fl_progressive%2Cfl_lossy%2Cc_fill%2Cf_auto%2Cq_auto%3Abest%2Cw_640/v1634025439/d6b4fa4bed740c8955ee09b5659e490c0c8969a77adf26f001f284b71d720707.jpg", "source": "https://kumparan.com/alfiylk27/senusa-kopi-indonesia-kedai-kopi-bernuansa-bali-di-slipi-jakarta-barat-1xqs5ywcGry", "alt": "Temporary photo reference for Senusa Kopi Indonesia", "credit": "Photo: Alfiylk27 via Kumparan", "provisional": true}),
  52:Object.freeze({"name": "Caffeine Suite • Duri Kepa", "url": "https://nibble-images.b-cdn.net/nibble/original_images/cafe_di_jakarta_barat_yang_instagramable_03_039e6fc4bc.jpg?class=large", "source": "https://www.nibble.id/cafe-di-jakarta-barat-yang-instagramable/", "alt": "Temporary photo reference for Caffeine Suite • Duri Kepa", "credit": "Photo: Nibble", "provisional": true}),
  55:Object.freeze({"name": "Wa’Nick Cafe • Palmerah", "url": "https://photos.eatout.id/photos/16845.jpg", "source": "https://eatout.id/tempat/wa-nick-cafe-slipi-palmerah", "alt": "Temporary gallery image for Wa’Nick Cafe • Palmerah", "credit": "Photo: EatOut photo listing via EatOut", "provisional": true}),
  57:Object.freeze({"name": "Arancia Cafe • Benhil", "url": "https://indonesiaexpat.id/wp-content/uploads/2026/03/Arancia-1.jpg", "source": "https://indonesiaexpat.id/lifestyle/food-drink/new-tables-in-jakarta-march-2026les/", "alt": "Arancia Cafe Benhil seating", "credit": "Photo: Indonesia Expat", "provisional": true}),
  58:Object.freeze({"name": "ARAH Coffee • Tomang", "url": "https://d2jgpj59n9tcev.cloudfront.net/custom-assets/1/arah-coffee-tomang-0pLuk3zAE0sSjSYf1R5vwMLZWfvCF6qeGEN2c6hm.png", "source": "https://jendela.com/artikel/intermezzo/cafe-24-jam-tempat-nongkrong-malam-jakarta-barat", "alt": "ARAH Coffee Tomang interior", "credit": "Photo: Jendela.com", "provisional": true}),
  59:Object.freeze({"name": "Hang Tuah • S. Parman", "url": "https://photos.eatout.id/photos/7704.jpg", "source": "https://eatout.id/tempat/hang-tuah-s-parman-grogol", "alt": "Temporary gallery image for Hang Tuah • S. Parman", "credit": "Photo: Ancilla Domini via EatOut", "provisional": true}),
  60:Object.freeze({"name": "Flash Coffee • Greenville", "url": "https://cdn.antaranews.com/cache/1200x800/2025/05/02/Flash-Coffee-new.jpg", "source": "https://www.antaranews.com/berita/4807869/flash-coffee-mendapatkan-pendanaan-baru-sebesar-us-3-juta-untuk-percepat-ekspansi-dan-luncurkan-konsep-toko-baru-di-indonesia", "alt": "Flash Coffee new store concept", "credit": "Photo: Flash Coffee press release via ANTARA", "provisional": true, "photoType": "Brand example only — exact Greenville branch not confirmed."}),
  5:Object.freeze({"name": "Kopi Kenangan • Rawa Belong", "url": "https://cdn.kopikenangan.com/public/52be89db-0ff1-e6a8-e7aa-4116e0956fff", "source": "https://kenanganglobal.com/id/outlets/jakarta-barat", "alt": "Eksterior Kopi Kenangan Rawa Belong, direktori gerai resmi", "credit": "Photo: Kopi Kenangan, official outlet directory"}),
  6:Object.freeze({"name": "Serasan Coffee Community", "url": "https://www.oiarchitect.id/assets/img/works/serasan/05.jpg", "source": "https://www.oiarchitect.id/works/serasan", "alt": "Area duduk dan rak kopi Serasan Coffee Community, portofolio arsitek", "credit": "Photo: Oi Architect, project portfolio"}),
  10:Object.freeze({"name": "DoRei Donuts & Jumbo Pizza • Palmerah", "url": "https://cdn.snappbiz.com/dw9ARG0W9HBJpM2QTuThA0in4jg5lJPt/branches/outlet-kemanggisan-clean-landscape-6a34e46b0a5c3.jpg", "source": "https://dorei.co.id/outlets", "alt": "Eksterior DoRei Palmerah pada direktori resmi", "credit": "Photo: DoRei, official outlet directory"}),
  35:Object.freeze({"name": "Kopi Kenangan • Tanjung Duren Raya", "url": "https://cdn.kopikenangan.com/ID/release/pub/b/m/97fce751-a3ad-4535-b5a1-d05c67cc7cf9", "source": "https://kenanganglobal.com/id/outlets/jakarta-barat", "alt": "Eksterior Kopi Kenangan Tanjung Duren Raya", "credit": "Photo: Kopi Kenangan, official outlet directory"}),
  38:Object.freeze({"name": "Kopi Kenangan • Ruko Bendungan Hilir", "url": "https://cdn.kopikenangan.com/public/66a49e27-5bc5-3cdb-f42b-0a68fb9473d2", "source": "https://kenanganglobal.com/id/outlets/jakarta-pusat", "alt": "Eksterior gerai Kopi Kenangan Ruko Bendungan Hilir", "credit": "Photo: Kopi Kenangan, official outlet directory"}),
  42:Object.freeze({"name": "Libero Coffee, Kitchen & Gelato • Grogol", "url": "https://images.msha.ke/46e211ee-6440-4273-8bef-b18cdd8dd1a8?auto=format%2Ccompress&cs=tinysrgb&q=30&w=828", "source": "https://msha.ke/liberocoffee/", "alt": "Eksterior dan teras Libero Coffee Grogol, dengan fasad kaca dan tempat duduk luar", "credit": "Photo: Libero Indonesia, official brand page"}),
  15:Object.freeze({name:'Lokale Coffee • Kemanggisan',url:'https://lokale.coffee/wp-content/uploads/2026/11/lokale-Kemanggisan.jpg',alt:'Outlet lokale coffee cabang Kemanggisan sebagaimana ditampilkan di direktori resmi',credit:'Foto outlet: lokale coffee, situs resmi',source:'https://lokale.coffee/outlet/'}),
  20:Object.freeze({"name": "Kopi Nako Palmerah", "url": "https://kanmagroup.id/media/thumb/outlet-images/WTZfnLFsh3WE8TdNeKreA4_size_500_webp.webp", "alt": "Eksterior Kopi Nako Palmerah dari direktori outlet resmi Kanma Group", "credit": "Foto eksterior: Kanma Group / Kopi Nako", "source": "https://kanmagroup.id/brands/kopi-nako/outlets"}),
  37:Object.freeze({"name": "Kopitagram • Tomang", "url": "https://kopitagram.com/wp-content/uploads/2021/07/pic-tomang.jpg", "alt": "Eksterior Kopitagram Tomang di Jalan Kasturi No. 22", "credit": "Foto eksterior: Kopitagram, situs resmi", "source": "https://kopitagram.com/"}),
  56:Object.freeze({name:'Temu Kamu • Kebon Jeruk',url:'https://ecatalogaset.bulog.co.id/storage/images/galleries/YyIXGqtJqWsufsfRoO1QI1NpstuRGVfiBAZ150Zg.jpg',alt:'Temu Kamu Coffee & Eatery cabang Kebon Jeruk, dari galeri Perum BULOG',credit:'Foto: galeri Perum BULOG',source:'https://ecatalogaset.bulog.co.id/galleries/temu-kamu-coffee-eatery-kebon-jeruk-pos-pengumben'}),
  1:Object.freeze({name:'WARJON • Kemanggisan',file:'warjon-cover.webp',
    alt:'Wooden bench seating and table inside WARJON Kemanggisan',
    credit:'Photo: StudySpot research team · cropped for privacy'}),
});
const venuePhotoLinks=Object.freeze({
  21:Object.freeze({name:"Fore Coffee Kemanggisan",url:"https://eatout.id/tempat/fore-coffee-kemanggisan-slipi-palmerah",label:"Branch listing — address needs confirmation"}),
  12:Object.freeze({name:'Kemala Coffee',url:'https://eatout.id/tempat/kemala-slipi-palmerah',label:'Galeri Kemala Palmerah di EatOut'}),
  15:Object.freeze({name:'Lokale Coffee • Kemanggisan',url:'https://lokale.coffee/outlet/',label:'Foto cabang pada direktori resmi lokale'}),
  16:Object.freeze({name:'K3MART • Palmerah',url:'https://hypelist.com/public/hypelist/grub-and-chug-55fb12a1?item=b3c820eb-f059-4b94-8dc0-e5e40407e4ee',label:'Foto dan listing K3MART Palmerah di Hypelist'}),
  60:Object.freeze({name:'Flash Coffee • Greenville',url:'https://eatout.id/tempat/flash-coffee-greenville-tanjung-duren',label:'Galeri Flash Coffee Greenville di EatOut'}),
  1:Object.freeze({"name": "WARJON • Kemanggisan", "url": "https://restaurantguru.com/WARJON-Kemanggisan-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  2:Object.freeze({"name": "Tsuka Ramen • Kemanggisan", "url": "https://restaurantguru.com/Tsuka-Ramen-Kemanggisan-by-Legit-Group-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  3:Object.freeze({"name": "The Cortado", "url": "https://eatout.id/tempat/the-cortado-slipi-palmerah", "label": "Photo on EatOut"}),
  4:Object.freeze({"name": "TOMORO Coffee • BINUS Anggrek", "url": "https://restaurantguru.com/Tomoro-Binus-Anggrek-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  5:Object.freeze({"name": "Kopi Kenangan • Rawa Belong", "url": "https://eatout.id/tempat/kopi-kenangan-rawa-belong-jakarta-slipi-palmerah", "label": "Photo on EatOut"}),
  6:Object.freeze({"name": "Serasan Coffee Community", "url": "https://eatout.id/tempat/serasan-coffee-community-slipi-palmerah", "label": "Photo on EatOut"}),
  7:Object.freeze({"name": "+62 Coffee & Space • Tanjung Duren", "url": "https://eatout.id/tempat/62-coffee-space-tanjung-duren-tanjung-duren", "label": "Photo on EatOut"}),
  8:Object.freeze({"name": "Titik Koma • Kemanggisan", "url": "https://restaurantguru.com/Kopi-Titik-Koma-Kemanggisan-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  9:Object.freeze({"name": "Aming Coffee • Tanjung Duren", "url": "https://eatout.id/tempat/aming-coffee-tanjung-duren-tanjung-duren", "label": "Photo on EatOut"}),
  10:Object.freeze({"name": "DoRei Donuts & Jumbo Pizza • Palmerah", "url": "https://eatout.id/tempat/dorei-donuts-jumbo-pizza-palmerah-slipi-palmerah", "label": "Photo on EatOut"}),
  11:Object.freeze({"name": "Kopi Noha • Kemanggisan", "url": "https://eatout.id/tempat/kopi-noha-kemanggisan-24-jam-slipi-palmerah", "label": "Photo on EatOut"}),
  13:Object.freeze({"name": "Chickin-san • Palmerah", "url": "https://restaurantguru.com/Chickin-san-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  14:Object.freeze({"name": "Alana Justbaked • Kemanggisan", "url": "https://eatout.id/tempat/alana-justbaked-kemanggisan-slipi-palmerah", "label": "Photo on EatOut"}),
  17:Object.freeze({"name": "Kopi Selamat Pagi • Bang Pitung", "url": "https://wanderlog.com/place/details/9756280/kopi-selamat-pagi-palmerah", "label": "Photo gallery on Wanderlog"}),
  18:Object.freeze({"name": "Toko Kopi TUKU • Kemanggisan", "url": "https://eatout.id/tempat/toko-kopi-tuku-kemanggisan-slipi-palmerah", "label": "Photo on EatOut"}),
  19:Object.freeze({"name": "Library BINUS • Anggrek", "url": "https://support.binus.ac.id/760-1311367", "label": "Official BINUS library virtual tour"}),
  20:Object.freeze({"name": "Kopi Nako Palmerah", "url": "https://eatout.id/tempat/kopi-nako-palmerah-slipi-palmerah", "label": "Photo on EatOut"}),
  22:Object.freeze({"name": "Firstly Coffee", "url": "https://restaurantguru.com/Firstly-Coffee-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  23:Object.freeze({"name": "Kopimpa Coffee", "url": "https://restaurantguru.com/Kopimpa-Coffee-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  24:Object.freeze({"name": "Kedai Kopi Koeii", "url": "https://eatout.id/tempat/kedai-kopi-koeii-slipi-palmerah", "label": "Photo on EatOut"}),
  25:Object.freeze({"name": "DUE Coffee and Kitchen", "url": "https://eatout.id/tempat/due-coffee-and-kitchen-kebon-jeruk", "label": "Photo on EatOut"}),
  26:Object.freeze({"name": "Lola Coffee", "url": "https://eatout.id/tempat/lola-coffee-kebayoran-lama", "label": "Photo on EatOut"}),
  27:Object.freeze({"name": "Foodsomnia", "url": "https://eatout.id/tempat/foodsomnia-tanjung-duren", "label": "Photo on EatOut"}),
  28:Object.freeze({"name": "Upstairs Coffee Signature", "url": "https://restaurantguru.com/Upstairs-Coffee-Signature-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  29:Object.freeze({"name": "Gather Coffee & Kitchen", "url": "https://eatout.id/tempat/gather-coffee-kitchen-kebon-jeruk", "label": "Photo on EatOut"}),
  30:Object.freeze({"name": "RENZ CAFE", "url": "https://eatout.id/tempat/renz-cafe-kebon-jeruk", "label": "Photo on EatOut"}),
  31:Object.freeze({"name": "Titik Koma • Tanjung Duren", "url": "https://eatout.id/tempat/titik-koma-tanjung-duren", "label": "Photo on EatOut"}),
  32:Object.freeze({"name": "Starbucks • Tanjung Duren Barat", "url": "https://eatout.id/tempat/starbucks-tanjung-duren-tanjung-duren", "label": "Photo on EatOut"}),
  33:Object.freeze({"name": "Morning Blues • Royal Mediterania", "url": "https://eatout.id/tempat/morning-blues-tanjung-duren-jakarta-barat-grogol", "label": "Photo on EatOut"}),
  34:Object.freeze({"name": "Starbucks • Kemanggisan Raya", "url": "https://eatout.id/tempat/starbucks-kemanggisan-raya-slipi-palmerah", "label": "Photo on EatOut"}),
  35:Object.freeze({"name": "Kopi Kenangan • Tanjung Duren Raya", "url": "https://nongkrongdimana.com/spot/kopi-kenangan-tanjung-duren-jakarta-barat-tanjung-duren-grogol-jakarta", "label": "Photo gallery on NongkrongDimana"}),
  36:Object.freeze({"name": "Starbucks • Central Park L1", "url": "https://eatout.id/tempat/starbucks-central-park-grogol", "label": "Photo on EatOut"}),
  37:Object.freeze({"name": "Kopitagram • Tomang", "url": "https://eatout.id/en/tempat/kopitagram-tomang-tanah-abang", "label": "Photo on EatOut"}),
  38:Object.freeze({"name": "Kopi Kenangan • Ruko Bendungan Hilir", "url": "https://nongkrongdimana.com/spot/kopi-kenangan-ruko-bendungan-hilir-fck-bendungan-hilir-benhil-jakarta", "label": "Photo gallery on NongkrongDimana"}),
  39:Object.freeze({"name": "TOMORO Coffee • Tanjung Duren", "url": "https://nongkrongdimana.com/spot/tomoro-coffee-tanjung-duren-tanjung-duren-grogol-jakarta-barat", "label": "Photo gallery on NongkrongDimana"}),
  40:Object.freeze({"name": "Sudutsatu • Tanjung Duren", "url": "https://eatout.id/tempat/sudutsatu-cafe-tanjung-duren", "label": "Photo on EatOut"}),
  41:Object.freeze({"name": "Satu Meja • Tanjung Duren", "url": "https://eatout.id/tempat/satu-meja-tanjung-duren", "label": "Photo on EatOut"}),
  42:Object.freeze({"name": "Libero Coffee, Kitchen & Gelato • Grogol", "url": "https://eatout.id/tempat/libero-coffee-kitchen-gelato-grogol", "label": "Photo on EatOut"}),
  43:Object.freeze({"name": "CRAFTOTE Gallery & Coffee • Tomang", "url": "https://restaurantguru.com/CRAFTOTE-Gallery-and-Coffee-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  44:Object.freeze({"name": "Finka Coffee • Kelapa Dua", "url": "https://eatout.id/tempat/finka-coffee-kebon-jeruk", "label": "Photo on EatOut"}),
  45:Object.freeze({"name": "Coffee House Kahwa • Pejompongan", "url": "https://eatout.id/tempat/coffee-house-kahwa-slipi-palmerah", "label": "Photo on EatOut"}),
  46:Object.freeze({"name": "Sohre Coffee • Bendungan Hilir", "url": "https://eatout.id/tempat/sohre-coffee-sudirman-benhil", "label": "Photo on EatOut"}),
  47:Object.freeze({"name": "Fore Coffee • Green Ville", "url": "https://eatout.id/tempat/fore-coffee-greenville-jakarta-tanjung-duren", "label": "Photo on EatOut"}),
  48:Object.freeze({"name": "Moriya Café • Green Ville", "url": "https://es.restaurantguru.com/Moriya-Cafe-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  49:Object.freeze({"name": "ON ROOF • Bendungan Hilir", "url": "https://eatout.id/tempat/on-roof-sudirman-benhil", "label": "Photo on EatOut"}),
  50:Object.freeze({"name": "C Code Coffee • Tomang", "url": "https://restaurantguru.com/C-Code-Coffe-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  51:Object.freeze({"name": "Senusa Kopi Indonesia", "url": "https://eatout.id/tempat/senusa-kopi-indonesia-slipi-palmerah", "label": "Photo on EatOut"}),
  52:Object.freeze({"name": "Caffeine Suite • Duri Kepa", "url": "https://eatout.id/tempat/caffeine-suite-tanjung-duren", "label": "Photo on EatOut"}),
  53:Object.freeze({"name": "Dakara Coffee and Tea", "url": "https://restaurantguru.com/Kedai-Dagang-KOPI-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  54:Object.freeze({"name": "Uplift Coffee Studio • Grogol", "url": "https://restaurantguru.com/Uplift-Coffee-Studio-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  55:Object.freeze({"name": "Wa’Nick Cafe • Palmerah", "url": "https://eatout.id/tempat/wa-nick-cafe-slipi-palmerah", "label": "Photo on EatOut"}),
  56:Object.freeze({"name": "Temu Kamu • Kebon Jeruk", "url": "https://ecatalogaset.bulog.co.id/galleries/temu-kamu-coffee-eatery-kebon-jeruk-pos-pengumben", "label": "Official photo gallery on Perum BULOG"}),
  57:Object.freeze({"name": "Arancia Cafe • Benhil", "url": "https://restaurantguru.com/Arancia-Cafe-Jakarta-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  58:Object.freeze({"name": "ARAH Coffee • Tomang", "url": "https://restaurantguru.com/ARAH-Coffee-Tomang-West-Jakarta", "label": "Photo gallery on Restaurant Guru"}),
  59:Object.freeze({"name": "Hang Tuah • S. Parman", "url": "https://eatout.id/tempat/hang-tuah-s-parman-grogol", "label": "Photo on EatOut"})
});
function mediaFor(place,collection){const entry=collection[place.id];return entry?.name===place.name?entry:null}
function photoUrl(media){if(media.url)return media.url;return new URL('assets/venue-photos/'+media.file,document.baseURI).href}
const brandLogos=Object.freeze({
  "2": {
    "name": "Tsuka Ramen \u2022 Kemanggisan",
    "url": "https://ugc.production.linktr.ee/c4d822b5-e72b-4893-9341-524673cf6f64_Screenshot-2026-10-07-at-11.51.07.png",
    "source": "https://linktr.ee/tsukaramenid"
  },
  "4": {
    "name": "TOMORO Coffee \u2022 BINUS Anggrek",
    "url": "https://www.tomoro-coffee.id/favicon.png",
    "source": "https://www.tomoro-coffee.id/app/download"
  },
  "5": {
    "name": "Kopi Kenangan \u2022 Rawa Belong",
    "url": "https://id-kk-web.oss-ap-southeast-5.aliyuncs.com/public/website/v2/site/logo-kopi-kenangan.webp",
    "source": "https://kenanganglobal.com/id/"
  },
  "8": {
    "name": "Titik Koma \u2022 Kemanggisan",
    "url": "https://ugc.production.linktr.ee/411001e5-8ea0-432b-a6ca-bbf1d60e3710_WhiteIcon.png",
    "source": "https://linktr.ee/kopi_titikkoma",
    "dark": true
  },
  "9": {
    "name": "Aming Coffee \u2022 Tanjung Duren",
    "url": "https://amingcoffee.com/images/logo.png",
    "source": "https://amingcoffee.com/"
  },
  "15": {
    "name": "Lokale Coffee \u2022 Kemanggisan",
    "url": "https://lokale.coffee/wp-content/uploads/2024/05/cropped-Logotype-Lokale-biru-07779d-web.png",
    "source": "https://lokale.coffee/"
  },
  "16": {
    "name": "K3MART \u2022 Palmerah",
    "url": "https://ugc.production.linktr.ee/7488948a-72fc-425b-a059-4fd9dba1dcda_LOGO-K3MART-TERBARU-2023-JUNI-SQUARE-LOGO-INSTAGRAM.jpeg",
    "source": "https://linktr.ee/k3mart"
  },
  "17": {
    "name": "Kopi Selamat Pagi \u2022 Bang Pitung",
    "url": "https://ugc.production.linktr.ee/CwuqZ5zSK6ocIkCtkFlR_6wDKS9647r6MMf8j",
    "source": "https://linktr.ee/kopiselamatpagi"
  },
  "18": {
    "name": "Toko Kopi TUKU \u2022 Kemanggisan",
    "url": "https://ugc.production.linktr.ee/4bRiarVRTODngTS7cMyg_y6wgpyAaZ1VYVdcP",
    "source": "https://linktr.ee/tokokopituku"
  },
  "20": {
    "name": "Kopi Nako Palmerah",
    "url": "https://kanmagroup.id/media/thumb/brand-logo/KL5qy45g4VYuA924eSkAcV_size_200_webp.webp",
    "source": "https://kanmagroup.id/brands/kopi-nako/outlets"
  },
  "21": {
    "name": "Fore Coffee Kemanggisan",
    "url": "https://fore.coffee/wp-content/uploads/2018/12/FORe-Pin-300x300.png",
    "source": "https://fore.coffee/id/"
  },
  "31": {
    "name": "Titik Koma \u2022 Tanjung Duren",
    "url": "https://ugc.production.linktr.ee/411001e5-8ea0-432b-a6ca-bbf1d60e3710_WhiteIcon.png",
    "source": "https://linktr.ee/kopi_titikkoma",
    "dark": true
  },
  "32": {
    "name": "Starbucks \u2022 Tanjung Duren Barat",
    "url": "https://www.starbucks.co.id/cdn/shop/files/sbux-logo.png?v=1793599352&width=600",
    "source": "https://www.starbucks.co.id/"
  },
  "34": {
    "name": "Starbucks \u2022 Kemanggisan Raya",
    "url": "https://www.starbucks.co.id/cdn/shop/files/sbux-logo.png?v=1793599352&width=600",
    "source": "https://www.starbucks.co.id/"
  },
  "35": {
    "name": "Kopi Kenangan \u2022 Tanjung Duren Raya",
    "url": "https://id-kk-web.oss-ap-southeast-5.aliyuncs.com/public/website/v2/site/logo-kopi-kenangan.webp",
    "source": "https://kenanganglobal.com/id/"
  },
  "36": {
    "name": "Starbucks \u2022 Central Park L1",
    "url": "https://www.starbucks.co.id/cdn/shop/files/sbux-logo.png?v=1793599352&width=600",
    "source": "https://www.starbucks.co.id/"
  },
  "37": {
    "name": "Kopitagram \u2022 Tomang",
    "url": "https://kopitagram.com/wp-content/uploads/2020/01/cropped-Asset-04-192x192.png",
    "source": "https://kopitagram.com/"
  },
  "38": {
    "name": "Kopi Kenangan \u2022 Ruko Bendungan Hilir",
    "url": "https://id-kk-web.oss-ap-southeast-5.aliyuncs.com/public/website/v2/site/logo-kopi-kenangan.webp",
    "source": "https://kenanganglobal.com/id/"
  },
  "39": {
    "name": "TOMORO Coffee \u2022 Tanjung Duren",
    "url": "https://www.tomoro-coffee.id/favicon.png",
    "source": "https://www.tomoro-coffee.id/app/download"
  },
  "47": {
    "name": "Fore Coffee \u2022 Green Ville",
    "url": "https://fore.coffee/wp-content/uploads/2018/12/FORe-Pin-300x300.png",
    "source": "https://fore.coffee/id/"
  },
  "56": {
    "name": "Temu Kamu \u2022 Kebon Jeruk",
    "url": "https://temukamu.id/wp-content/uploads/2025/04/cropped-Logo-Temu-Kamu-1-02-1-192x192.png",
    "source": "https://temukamu.id/"
  },
  "58": {
    "name": "ARAH Coffee \u2022 Tomang",
    "url": "https://arahcoffee.co.id/assets/images/logo_gray.png",
    "source": "https://arahcoffee.co.id/?lang=id"
  },
  "59": {
    "name": "Hang Tuah \u2022 S. Parman",
    "url": "https://ugc.production.linktr.ee/7QKpSqDlQ6Gk2QTiBVIV_a0a18a864e725f6beaf61f2f69daaac4",
    "source": "https://linktr.ee/Hangtuahid"
  },
  "60": {
    "name": "Flash Coffee \u2022 Greenville",
    "url": "https://ugc.production.linktr.ee/c6cc5aa5-1037-4537-bc60-f40a1b9df136_2024-PRIMARY-LOGO-YELLOW-ON-PINK.jpeg",
    "source": "https://linktr.ee/flashcoffee_id"
  },
  "1": {
    "name": "WARJON \u2022 Kemanggisan",
    "url": "https://ugc.production.linktr.ee/4514595f-5c62-439b-998b-3f03859e559d_0679a648-feb4-4298-9931-af61390594a3.jpeg",
    "source": "https://linktr.ee/warjon.nusantara",
    "provisional": true
  },
  "6": {
    "name": "Serasan Coffee Community",
    "url": "https://ugc.production.linktr.ee/a25f4d58-c009-4e1d-85cd-cd31e1f3b379_1.-LOGO-COLOR.png",
    "source": "https://linktr.ee/serasancoffeeco",
    "provisional": false
  },
  "7": {
    "name": "+62 Coffee & Space \u2022 Tanjung Duren",
    "url": "https://ugc.production.linktr.ee/f97ba6f7-eff9-442e-93f7-490678bb40b9_1eb7d7f1-818f-4548-accb-c58aaf89c00d-canva-design.png",
    "source": "https://linktr.ee/plusenamdua.id",
    "provisional": false
  },
  "10": {
    "name": "DoRei Donuts & Jumbo Pizza \u2022 Palmerah",
    "url": "https://images.glints.com/unsafe/1200x0/glints-dashboard.oss-ap-southeast-1.aliyuncs.com/company-logo/a6f897d801e46e00c4e7f37f1dd6ccdc.png",
    "source": "https://glints.com/id/opportunities/jobs/social-media-specialist-cafe-and-fnb-brand/fff70d9a-7340-4fec-8c96-fe132c786f49",
    "provisional": true
  },
  "11": {
    "name": "Kopi Noha \u2022 Kemanggisan",
    "url": "https://images.glints.com/unsafe/glints-dashboard.oss-ap-southeast-1-internal.aliyuncs.com/company-logo/f236f840cf432592a8e2ab3028336fc8.png",
    "source": "https://glints.com/id/companies/kopi-noha/4c227ff7-9cef-4033-8dfb-78de57ffc9af",
    "provisional": true
  },
  "12": {
    "name": "Kemala Coffee",
    "url": "https://ugc.production.linktr.ee/06f8e949-9ccd-4d8c-a92b-7650184c7f5d_KEMALA---LOGO2-DARK.png",
    "source": "https://linktr.ee/coffeekemala",
    "provisional": false
  },
  "13": {
    "name": "Chickin-san \u2022 Palmerah",
    "url": "https://images.glints.com/unsafe/glints-dashboard.oss-ap-southeast-1-internal.aliyuncs.com/company-logo/ea8f6118c9f4697760b5fab066e9721e.png",
    "source": "https://glints.com/id/en/companies/chickin-san/08286958-c781-4cc1-be41-ba3d4c34f3ca",
    "provisional": true
  },
  "14": {
    "name": "Alana Justbaked \u2022 Kemanggisan",
    "url": "https://images.glints.com/unsafe/70x70/glints-dashboard.oss-ap-southeast-1-internal.aliyuncs.com/company-logo/87bd78b53ed348b85bef13c576c8c47d.png",
    "source": "https://glints.com/id/opportunities/jobs/host-live-talent/205c3aac-2c8f-4e9b-869b-e4e301b8f8bd",
    "provisional": true
  },
  "19": {
    "name": "Library BINUS \u2022 Anggrek",
    "url": "https://ugc.production.linktr.ee/yzH9GCySmy9xWmfOtcAs_u0r80YZVZYeUkH1D",
    "source": "https://linktr.ee/binuslibrary",
    "provisional": false
  },
  "22": {
    "name": "Firstly Coffee",
    "url": "https://images.glints.com/unsafe/70x70/glints-dashboard.oss-ap-southeast-1-internal.aliyuncs.com/company-logo/dcec92adfbdace952c604275ac354ce3.png",
    "source": "https://glints.com/id/opportunities/jobs/barista/6fa4cd12-9d9a-4e01-a399-c16dd44c271b",
    "provisional": true
  },
  "28": {
    "name": "Upstairs Coffee Signature",
    "url": "https://upstairssignature.cafe/assets/img/logo-dark.png",
    "source": "https://upstairssignature.cafe/contact/",
    "provisional": true
  },
  "41": {
    "name": "Satu Meja \u2022 Tanjung Duren",
    "url": "https://r2.loker.id/logos/legacy/2022/01/Satu-Meja-Group-150x150.jpg",
    "source": "https://www.loker.id/profile/satu-meja",
    "provisional": true
  },
  "43": {
    "name": "CRAFTOTE Gallery & Coffee \u2022 Tomang",
    "url": "https://craftotegallery.my.canva.site/company-profile/images/b4a6322324b5100694d4918a51eda5b6.png",
    "source": "https://craftotegallery.my.canva.site/company-profile",
    "provisional": false
  },
  "44": {
    "name": "Finka Coffee \u2022 Kelapa Dua",
    "url": "https://images.glints.com/unsafe/glints-dashboard.oss-ap-southeast-1-internal.aliyuncs.com/company-logo/9a08ce46e5f43e92f0e49ef6e6acd906.jpeg",
    "source": "https://glints.com/id/companies/finka-coffee/58c47f34-dad0-47f0-8473-4eb490b79186",
    "provisional": true
  },
  "48": {
    "name": "Moriya Caf\u00e9 \u2022 Green Ville",
    "url": "https://recome-platform-idn-public.oss-ap-southeast-5.aliyuncs.com/uploads/2026/04/21/3c9c2be063e24328a557aa315aa772b8.jpg?x-oss-process=image%2Fresize%2Cw_1280%2Fformat%2Cwebp%2Fquality%2Cq_80",
    "source": "https://www.recomeapp.com/en/shopinfo/2046604661123051520",
    "provisional": true
  },
  "53": {
    "name": "Dakara Coffee and Tea",
    "url": "https://ugc.production.linktr.ee/5d67409f-0104-4e14-ad98-6772b6917df4_dakara-fc-red.jpeg",
    "source": "https://linktr.ee/Dakaracoffeeandtea",
    "provisional": false
  }
});
function brandInitials(place){
  const label=place.name.split(' • ')[0].trim();
  const words=label.split(/\s+/).filter(Boolean);
  if(words[0]==='+62')return '+62';
  if(words.length===1)return label.slice(0,3).toUpperCase();
  return words.slice(0,3).map(word=>word[0]).join('').toUpperCase();
}
function placeThumbnail(place){
  const tile=node('span','place-photo brand-tile');
  tile.setAttribute('aria-hidden','true');
  const initials=()=>{
    tile.classList.remove('brand-dark','brand-photo-tile');
    tile.classList.add('brand-fallback');
    tile.title='Initials only — image unavailable';
    tile.replaceChildren(node('span','brand-initials',brandInitials(place)));
  };
  const photoFallback=()=>{
    tile.classList.remove('brand-dark','brand-fallback');
    const photo=mediaFor(place,venuePhotos);
    if(!photo){initials();return}
    tile.classList.add('brand-photo-tile');
    tile.title='Temporary photo — logo not available';
    const img=node('img','brand-photo-fallback');img.alt='';img.loading='lazy';img.decoding='async';
    img.referrerPolicy='no-referrer';
    img.addEventListener('error',initials,{once:true});img.src=photoUrl(photo);
    tile.replaceChildren(img);
  };
  const media=mediaFor(place,brandLogos);
  if(!media){photoFallback();return tile}
  if(media.dark)tile.classList.add('brand-dark');
  tile.title=media.provisional?'Brand logo candidate — needs confirmation':'Brand logo';
  const img=node('img','brand-logo');img.alt='';img.loading='lazy';img.decoding='async';
  img.referrerPolicy='no-referrer';
  img.addEventListener('error',photoFallback,{once:true});
  img.src=media.url;tile.append(img);return tile;
}
function venuePhoto(place){
  const section=node('section','venue-media');
  const media=mediaFor(place,venuePhotos);
  const unavailable=()=>{const note=node('p','source-note',media?'Photo could not load. ':'No branch photo available yet; open the original photo sources below.');if(media?.source)note.append(safeLink(media.source,'Open original photo source ↗'));return note};
  if(media){
    const figure=node('figure','venue-photo'),img=node('img','venue-cover');
    img.alt=media.alt;img.decoding='async';img.referrerPolicy='no-referrer';
    img.addEventListener('error',()=>figure.replaceWith(unavailable()),{once:true});
    img.src=photoUrl(media);
    const caption=node('figcaption','source-note',media.credit+(media.provisional?' · Temporary reference — verify photo/branch.':'')+(media.photoType?' · '+media.photoType:'')+(media.context?' · Not the library interior.':' · Historical photo, not live availability.'));
    if(media.source&&!media.license)caption.append(document.createTextNode(' · '),safeLink(media.source,'Sumber foto'));
    if(media.source&&media.license){caption.append(document.createTextNode(' · '),safeLink(media.source,'Original photo ↗'),document.createTextNode(' · '),safeLink(media.license,media.licenseLabel));}
    figure.append(img,caption);section.append(figure);
  }else{
    const brand=mediaFor(place,brandLogos);
    if(brand){
      const figure=node('figure','venue-photo'),img=node('img','venue-brand-reference');
      img.alt=place.name+' brand mark';img.decoding='async';img.referrerPolicy='no-referrer';
      img.addEventListener('error',()=>figure.replaceWith(unavailable()),{once:true});
      img.src=brand.url;figure.append(img,node('figcaption','source-note','Brand reference only — branch photo unavailable.'));section.append(figure);
    }else section.append(unavailable());
  }
  const sources=node('div','detail-photo');
  sources.append(node('h3','score-title','Venue photos'));
  const links=node('div','external-links'),gallery=mediaFor(place,venuePhotoLinks);
  if(gallery)links.append(safeLink(gallery.url,gallery.label+' ↗','photo-source-link'));
  if(place.id===21&&place.name==='Fore Coffee Kemanggisan'){links.append(safeLink('https://fore.coffee/store/','Official outlet directory ↗','photo-source-link'));sources.append(node('p','source-note','Address differs between the research listing and official directory. Confirm the branch before assigning a photo.'));}
  links.append(safeLink(place.profile_url||place.maps_url,'View photos on Google Maps ↗','photo-source-link'));
  sources.append(links);
  const brand=mediaFor(place,brandLogos);
  if(brand){const credit=node('p','source-note');credit.append(safeLink(brand.source,brand.provisional?'Temporary logo source ↗':'Brand logo source ↗','brand-source-link'));sources.append(credit)}
  section.append(sources);return section;
}
function emptyState(root){
  const box=node('div','empty');
  box.append(illustration(savedOnly&&!savedPlaces.size?'saved':'search','empty-art'));
  box.append(node('p','',savedOnly?'No saved places match. Use Save on any place to keep it here.':'No places match this search and area.'));
  const resetButton=node('button','secondary','Reset all filters');
  resetButton.type='button';resetButton.addEventListener('click',()=>{$('browse').click();$('search').focus()});
  box.append(resetButton);root.append(box);
}
function factText(place){
  const facts=[place.wifi?'Wi-Fi: '+place.wifi:'Wi-Fi not verified',place.outlets?'Outlets: '+place.outlets:'Outlets not verified'];
  if(place.cooling)facts.push(place.cooling);
  return facts.join(', ');
}
function toggleButton(cls,label,pressed,name,onToggle){
  const button=node('button',cls,label);button.type='button';
  button.setAttribute('aria-pressed',String(pressed));button.setAttribute('aria-label',name);
  button.addEventListener('click',onToggle);return button;
}
function render(places){
  filtered=places;const root=$('places');
  const focusKey=document.activeElement?.dataset?.key;
  root.replaceChildren();
  $('count').textContent=`${places.length} ${places.length===1?'place':'places'}`;
  $('discover-title').textContent=ranking?'Best matches':'Study spaces';
  if(!places.length){emptyState(root);syncMap();return}
  for(const place of places){
    const card=node('button','place-card');card.type='button';
    const photoSlot=placeThumbnail(place);
    const main=node('span','place-main');
    main.append(node('span','place-name',place.name),node('span','area-label',place.area),node('span','place-facts',factText(place)));
    if(ranking&&Number.isFinite(place.score))main.append(scoreBar(place));
    const figures=node('span','place-figures');
    figures.append(node('span','place-price',price(place)),node('span','place-distance',place.campus_distance_km==null?'Distance not verified':place.campus_distance_km+' km from campus'));
    card.append(photoSlot,main,figures);card.addEventListener('click',()=>openPlace(place.id));
    const isSaved=savedPlaces.has(place.id),isPicked=compareIds.has(place.id);
    const saveButton=toggleButton('action-save',isSaved?'♥ Saved':'♡ Save',isSaved,(isSaved?'Remove saved place ':'Save place ')+place.name,()=>toggleSaved(place.id));
    const compareButton=toggleButton('action-compare',isPicked?'✓ Comparing':'＋ Compare',isPicked,(isPicked?'Remove from comparison ':'Add to comparison ')+place.name,()=>toggleCompare(place.id));
    compareButton.disabled=!isPicked&&compareIds.size>=3;
    saveButton.dataset.key='s'+place.id;compareButton.dataset.key='c'+place.id;
    const wrap=node('article','place-wrap'),actions=node('div','place-actions');
    actions.append(saveButton,compareButton);
    const galleryButton=node('button','gallery-action','Lihat foto');
    galleryButton.type='button';galleryButton.setAttribute('aria-label','Lihat foto '+place.name);
    galleryButton.dataset.key='p'+place.id;
    galleryButton.addEventListener('click',()=>openPlace(place.id));
    actions.append(galleryButton);wrap.append(card,actions);root.append(wrap);
  }
  if(focusKey)(root.querySelector(`[data-key="${focusKey}"]`)||$('saved-toggle')).focus();
  syncMap();
}
function filter(){const q=appliedQuery,area=appliedArea;render(current.filter(p=>(!savedOnly||savedPlaces.has(p.id))&&(!area||p.area===area)&&[p.name,p.address,p.area].some(s=>s.toLocaleLowerCase().includes(q))))}
async function load(){if(request)request.abort();const ctrl=new AbortController();request=ctrl;$('error').hidden=true;$('places').setAttribute('aria-busy','true');try{const d=await json('/api/places',{signal:ctrl.signal});if(ctrl!==request)return;allPlaces=d.places;current=allPlaces;ranking=false;$('area').replaceChildren(new Option('All areas',''));for(const area of [...new Set(allPlaces.map(p=>p.area))].sort())$('area').append(new Option(area,area));filter();
const direct=Number(new URLSearchParams(window.location.search).get('place'));
if(Number.isSafeInteger(direct)&&direct>0&&allPlaces.some(p=>p.id===direct))openPlace(direct);
}catch(e){if(e.name!=='AbortError'&&ctrl===request){$('places').replaceChildren();const retryButton=node('button','secondary','Try again');retryButton.type='button';retryButton.addEventListener('click',load);$('error').replaceChildren('Could not load study places. Check your connection. ',retryButton);$('error').hidden=false;$('count').textContent='Unavailable'}}finally{if(ctrl===request)$('places').setAttribute('aria-busy','false')}}
async function recommend(e){e.preventDefault();if(request)request.abort();const ctrl=new AbortController();request=ctrl;$('error').hidden=true;$('places').setAttribute('aria-busy','true');const p=readPrefs(),q=$('search').value.trim().toLocaleLowerCase(),area=$('area').value;try{const d=await json('/api/recommendations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p),signal:ctrl.signal});if(ctrl!==request)return;current=d.places;ranking=true;
 $('result-note').textContent='Ranked using sourced straight-line distances from BINUS Anggrek (not road distance).'+(p.mode!=='any'?' Study-mode suitability is not yet measured.':'');
 appliedQuery=q;appliedArea=area;storageSet('studyspot-preferences-v2',JSON.stringify(p));filter();$('result-note').scrollIntoView({block:'nearest'})}catch(e){if(e.name!=='AbortError'&&ctrl===request){$('error').textContent='Could not calculate recommendations. Please try again.';$('error').hidden=false}}finally{if(ctrl===request)$('places').setAttribute('aria-busy','false')}}
$('preferences').addEventListener('submit',recommend);
// Search and area are discovery filters; apply them immediately without retraining or resending recommendation requests.
$('search').addEventListener('input',()=>{appliedQuery=$('search').value.trim().toLocaleLowerCase();filter()});
$('area').addEventListener('change',()=>{appliedArea=$('area').value;filter()});
$('browse').addEventListener('click',()=>{savedOnly=false;refreshUtilities();if(request)request.abort();$('preferences').reset();$('search').value='';$('area').value='';appliedQuery='';appliedArea='';storageSet('studyspot-preferences-v2',JSON.stringify(readPrefs()));$('error').hidden=true;if(!allPlaces.length){load();return}current=allPlaces;ranking=false;$('result-note').textContent='Research candidates · Recheck reported details before visiting.';$('places').setAttribute('aria-busy','false');filter()});
function showView(next){view=next;$('list-view').setAttribute('aria-pressed',String(next==='list'));$('map-view').setAttribute('aria-pressed',String(next==='map'));$('places').hidden=next!=='list';$('map-panel').hidden=next!=='map';if(next==='map')syncMap()}
$('list-view').addEventListener('click',()=>showView('list'));
$('map-view').addEventListener('click',()=>showView('map'));
function syncMap(){
  if(view!=='map')return;
  const select=$('map-place');
  $('map-content').hidden=filtered.length===0;$('map-empty').hidden=filtered.length!==0;
  if(!filtered.length){mapSelected=null;mapUrl='';$('map-frame').removeAttribute('src');select.replaceChildren();return}
  if(!filtered.some(p=>p.id===mapSelected))mapSelected=filtered[0].id;
  select.replaceChildren(...filtered.map(p=>new Option(p.name,String(p.id))));
  select.value=String(mapSelected);
  updateMap();
}
function updateMap(){
  const p=filtered.find(p=>p.id===mapSelected);if(!p)return;
  $('map-name').textContent=p.name;$('map-address').textContent=p.address;
  const anchor=safeLink(p.maps_url,'Open in Google Maps ↗');
  const link=$('map-external');
  if(anchor.hasAttribute('href'))link.href=anchor.href;else link.removeAttribute('href');
  const url='https://maps.google.com/maps?'+new URLSearchParams({q:p.name.replace(/ • /g,' ')+', '+p.address,output:'embed',hl:'en'});
  if(url!==mapUrl){mapUrl=url;$('map-frame').src=url;$('map-frame').title='Google Maps preview: '+p.name}
}
$('map-place').addEventListener('change',()=>{mapSelected=Number($('map-place').value);updateMap()});
$('map-details').addEventListener('click',()=>{if(mapSelected!==null)openPlace(mapSelected)});
function safeLink(url,label,cls='external-link'){const a=node('a',cls,label);try{const u=new URL(url);if(u.protocol!=='https:')throw Error();a.href=u.href;a.target='_blank';a.rel='noopener noreferrer'}catch{a.removeAttribute('href');a.textContent='Link unavailable'}return a}
function appendOccupancy(placeId,root,signal){
  const section=node('section','occupancy-panel');
  section.setAttribute('aria-label','Experimental table occupancy status');
  const heading=node('h3','score-title','Table occupancy · experimental');
  const state=node('p','occupancy-state','Checking whether occupancy data is available…');
  state.setAttribute('role','status');
  const context=node('p','source-note','Table-based estimates are not proof that seats are available. No camera feed or photo is displayed.');
  section.append(heading,state,context);root.append(section);
  json('/api/places/'+placeId+'/occupancy',{signal}).then(d=>{
    if(signal.aborted||!section.isConnected)return;
    if(d.status==='estimate'){
      state.textContent=d.empty_tables_estimate+' estimated empty table(s) · '+d.occupied_tables_estimate+
        ' occupied · '+d.uncertain_tables_estimate+' uncertain.';
      context.textContent='Captured '+new Date(d.captured_at).toLocaleString()+
        '. Experimental model '+d.model_version+'. Not a reservation or seat guarantee.';
    }else if(d.status==='stale'){
      state.textContent='Occupancy estimate is outdated.';
      context.textContent='Last capture '+new Date(d.captured_at).toLocaleString()+
        '. There is no current availability estimate.';
    }else{
      state.textContent='Occupancy estimate unavailable.';
      context.textContent='No trained occupancy model or venue camera is connected. StudySpot does not claim any free seats.';
    }
  }).catch(e=>{
    if(e.name!=='AbortError'&&section.isConnected){
      state.textContent='Occupancy service unavailable.';
      context.textContent='No reliable table-availability estimate can be shown.';
    }
  });
}

function appendPretrainedAnalysis(placeId,root,signal){
  const section=node('section','pretrained-panel');
  section.setAttribute('aria-label','Analyze study-space photo or video');
  section.append(node('h3','score-title','Try existing seat detection AI'));
  section.append(node('p','source-note','Experimental public pretrained model: Empty Seat / Occupied Seat. This is not a live venue camera and is not validated for StudySpot locations.'));
  const form=document.createElement('form');form.className='pretrained-form';
  const label=node('label','media-label','Choose a photo or short MP4 video (max 16 MB)');
  const file=document.createElement('input');file.type='file';file.name='file';file.accept='image/jpeg,image/png,image/webp,video/mp4';file.required=true;
  label.append(file);
  const consentLabel=node('label','media-consent');
  const consent=document.createElement('input');consent.type='checkbox';consent.required=true;
  consentLabel.append(consent,document.createTextNode(' I agree to send this media to Roboflow for analysis. I have permission to use the media and understand it may contain identifiable people.'));
  const venueLabel=node('label','media-consent');
  const venueConfirmed=document.createElement('input');venueConfirmed.type='checkbox';
  venueLabel.append(venueConfirmed,document.createTextNode(' This media shows the selected study place. Use its estimate in Compare for this session.'));
  const submit=node('button','primary','Analyze with pretrained AI');submit.type='submit';
  const status=node('p','pretrained-result','No media analyzed.');status.setAttribute('role','status');
  const sub=node('p','source-note','Only provide media you have permission to upload. StudySpot does not save the uploaded photo/video. External processing is subject to the provider\'s privacy terms. No retraining occurs.');
  form.append(label,consentLabel,venueLabel,submit,status,sub);section.append(form);root.append(section);
  form.addEventListener('submit',async event=>{
    event.preventDefault();if(signal.aborted||!form.reportValidity()||!file.files?.length)return;
    const selected=file.files[0],useInCompare=venueConfirmed.checked;
    if(selected.size>16*1024*1024){status.textContent='File exceeds 16 MB. Choose a smaller file.';return}
    const body=new FormData();body.append('file',selected);body.append('external_processing_consent','true');
    submit.disabled=true;status.textContent='Analyzing externally. The result may be inaccurate…';
    try{
      const response=await fetch('/api/ai/seat-analysis',{method:'POST',body,signal,cache:'no-store'});
      const payload=await response.json().catch(()=>({}));
      if(signal.aborted||!section.isConnected)return;
      if(!response.ok){
        status.textContent=String(payload.detail||'Pretrained AI is currently unavailable.');
        return;
      }
      const estimate=seatEstimate(payload);
      if(!estimate){status.textContent='No valid seat estimate returned.';return}
      const ratio=estimate.total===0?'No chairs detected':estimate.empty+'/'+estimate.total+' detected chairs empty';
      status.textContent=ratio+' · '+payload.sampled_frames+' sampled frame(s). Experimental estimate from the uploaded media only; not live availability.';
      if(useInCompare){
        venueSeatEstimates.set(placeId,estimate);
        const value=root.querySelector('[data-seat-availability]');
        if(value)value.textContent=seatAvailability(placeId);
        status.textContent+=' Added to Compare for this session.';
      }
    }catch(err){if(err.name!=='AbortError'&&section.isConnected)status.textContent='Could not analyze this media. Please retry.';}
    finally{if(!signal.aborted&&section.isConnected)submit.disabled=false}
  });
}

function appendFeedback(placeId, root, signal){
  const section=node('section','feedback-panel');
  const title=node('h3','score-title','Rate this place');
  const info=node('p','source-note','Only rate places you have visited. Voluntary pilot feedback; visits are not verified. No name, email or location is requested.');
  const summary=node('p','feedback-summary','Loading visitor rating summary…');
  const form=document.createElement('form');
  form.className='feedback-form';
  // Static markup only; no source data is inserted as HTML.
  form.innerHTML=[
    '<fieldset class="feedback-stars"><legend>Overall suitability for studying (required)</legend>',
    '<div class="feedback-rating">',
    ...[1,2,3,4,5].map(n=>'<label><input type="radio" name="rating" value="'+n+'" required> '+n+' ★</label>'),
    '</div></fieldset>',
    '<div class="feedback-fields">',
    '<label>Study mode<select name="study_mode" required><option value="individual">Studying alone</option><option value="group">Group study</option></select></label>',
    '<label>Wi-Fi experience<select name="wifi" required><option value="not_used">Not used / not checked</option><option value="good">Good</option><option value="fair">Fair</option><option value="poor">Poor</option></select></label>',
    '<label>Noise level<select name="noise" required><option value="unsure">Not sure</option><option value="quiet">Quiet</option><option value="moderate">Moderate</option><option value="noisy">Noisy</option></select></label>',
    '<label>Comfort (optional)<select name="comfort"><option value="">Not rated</option>',
    ...[1,2,3,4,5].map(n=>'<option value="'+n+'">'+n+' / 5</option>'),
    '</select></label></div>',
    '<label class="feedback-confirm"><input type="checkbox" name="visited" required> I have personally visited this place.</label>',
    '<label class="feedback-confirm"><input type="checkbox" name="consent" required> I voluntarily agree to use this rating in StudySpot student research. It is stored on this server for up to 90 days after the last update, and I can withdraw it from this browser.</label>',
    '<button class="primary feedback-submit" type="submit">Save my feedback</button>',
    '<button class="secondary feedback-withdraw" type="button">Withdraw my feedback</button>',
    '<p class="feedback-status" role="status" aria-live="polite"></p>',
    '<p class="source-note">One rating per browser and venue; submitting again updates it. Feedback is stored on this app server for up to 90 days and can be withdrawn from this browser. Ratings are not yet used to rank places.</p>'
  ].join('');
  const status=form.querySelector('.feedback-status');
  const button=form.querySelector('button[type=submit]');
  const renderSummary=data=>{
    if(!section.isConnected||signal.aborted)return;
    summary.textContent=data.count
      ? data.count+' browser rating(s) · '+data.average_rating+' / 5 average suitability'+
        (data.average_comfort==null?'':' · '+data.average_comfort+' / 5 average comfort')+'.'
      : 'No feedback yet for this place.';
  };
  const invitation=new URL(window.location.href);
  invitation.searchParams.set('place',String(placeId));
  const share=node('button','secondary','Copy feedback invitation link');
  share.type='button';
  share.addEventListener('click',async ()=>{
    try{
      if(!navigator.clipboard?.writeText)throw Error('Clipboard unavailable');
      await navigator.clipboard.writeText(invitation.href);
      status.textContent='Link copied. It works only while this StudySpot server is reachable.';
    }catch{
      status.textContent='Invitation link: '+invitation.href;
    }
  });
  section.append(title,info,summary,form,share);
  root.append(section);
  json('/api/places/'+placeId+'/feedback',{signal})
    .then(renderSummary)
    .catch(e=>{if(e.name!=='AbortError'&&section.isConnected)summary.textContent='Feedback summary unavailable.';});
  const withdrawButton=form.querySelector('.feedback-withdraw');
  withdrawButton.addEventListener('click',async ()=>{
    const visitorId=storageGet('studyspot-feedback-visitor-v1');
    if(!visitorId){
      status.textContent='No feedback identifier exists in this browser.';
      return;
    }
    if(signal.aborted)return;
    withdrawButton.disabled=true;
    status.textContent='Removing feedback…';
    try{
      const response=await json('/api/places/'+placeId+'/feedback',{
        method:'DELETE',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({visitor_id:visitorId}),signal
      });
      if(signal.aborted||!section.isConnected)return;
      status.textContent=response.deleted?'Your feedback has been removed.':'No existing feedback was found for this browser.';
      renderSummary(response.summary);
      if(response.deleted)form.reset();
    }catch(err){
      if(err.name!=='AbortError'&&section.isConnected)status.textContent='Unable to remove feedback right now. Try again.';
    }finally{
      if(!signal.aborted&&section.isConnected)withdrawButton.disabled=false;
    }
  });
  form.addEventListener('submit',async e=>{
    e.preventDefault();
    if(!form.reportValidity()||signal.aborted)return;
    if(!window.crypto?.randomUUID){
      status.textContent='A secure browser context is required to save feedback (HTTPS or localhost).';
      return;
    }
    const key='studyspot-feedback-visitor-v1';
    let visitorId=storageGet(key);
    if(!visitorId||!/^[0-9a-f-]{36}$/i.test(visitorId)){
      visitorId=window.crypto.randomUUID();
      storageSet(key,visitorId);
    }
    const fields=new FormData(form);
    const payload={
      visitor_id:visitorId,
      visited:true,
      consent:fields.get('consent')==='on',
      rating:Number(fields.get('rating')),
      comfort:fields.get('comfort')===''?null:Number(fields.get('comfort')),
      study_mode:String(fields.get('study_mode')),
      wifi:String(fields.get('wifi')),
      noise:String(fields.get('noise'))
    };
    button.disabled=true;status.textContent='Saving feedback…';
    try{
      const saved=await json('/api/places/'+placeId+'/feedback',{
        method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify(payload),signal
      });
      if(signal.aborted||!section.isConnected)return;
      status.textContent=saved.updated_previous?'Your previous feedback was updated.':'Feedback saved. Thank you!';
      renderSummary(saved.summary);
    }catch(err){
      if(err.name!=='AbortError'&&section.isConnected)status.textContent='Could not save feedback. Check the connection and try again.';
    }finally{
      if(!signal.aborted&&section.isConnected)button.disabled=false;
    }
  });
}

async function openPlace(id){if(detailRequest)detailRequest.abort();const ctrl=new AbortController();detailRequest=ctrl;const dialog=$('detail'),root=$('detail-content');const loading=node('h2','detail-title','Loading…');loading.id='detail-title';root.replaceChildren(loading);if(!dialog.open)dialog.showModal();try{const p=await json('/api/places/'+id,{signal:ctrl.signal});if(ctrl!==detailRequest||!dialog.open)return;const heading=node('h2','detail-title',p.name);heading.id='detail-title';const dl=node('dl','details');const ranked=ranking?current.find(x=>x.id===id):null;for(const [label,value] of [['Estimated price',price(p)],['Cooling',unknown(p.cooling)],['Wi-Fi',unknown(p.wifi)],['Power outlets',unknown(p.outlets)],['Seating',unknown(p.seating)],['Cleanliness',unknown(p.cleanliness)],['Opening hours (WIB)',unknown(p.hours)],['Distance from BINUS (straight-line)',p.campus_distance_km!=null?`${p.campus_distance_km} km (research sheet)`:'Not verified'],['Category',unknown(p.category)],['Public contact',unknown(p.public_contact)]]){const wrap=node('div');wrap.append(node('dt','',label),node('dd','',value));dl.append(wrap)}heading.tabIndex=-1;
const seatRow=node('div'),seatValue=node('dd','',seatAvailability(id));seatValue.dataset.seatAvailability='';
seatRow.append(node('dt','','Available chairs'),seatValue);dl.append(seatRow);
root.replaceChildren(heading,node('p','detail-address',p.address),node('span','tag unknown',p.verification),venuePhoto(p),dl);
root.append(node('p','source-note','Chair counts are estimates from confirmed uploaded media, not total venue capacity or live availability.'),node('h3','score-title','Research notes'),node('p','source-note',p.source_note));if(p.raw_observations?.wifi&&!p.wifi)root.append(node('p','source-note',`Original Wi-Fi note (Indonesian): ${p.raw_observations.wifi}`));
root.append(node('h3','score-title','Popular Times'),node('p','source-note',p.popularity_research_present?'Historical observations were recorded in the research sheet. Open the original Google profile to check availability and current conditions. No copied hourly chart is embedded.':'No historical chart was recorded for this branch. Google may show more information on the live profile.'));
const external=node('div','external-links');external.append(safeLink(p.maps_url,'Open in Google Maps ↗','maps-link'),safeLink(p.profile_url,'Check Popular Times on Google ↗'));if(mediaFor(p,venuePhotoLinks)?.url!==p.source_url)external.append(safeLink(p.source_url,'Open comparison source ↗'));root.append(external);
if(staticPreview)return;
appendOccupancy(id,root,ctrl.signal);
appendPretrainedAnalysis(id,root,ctrl.signal);
appendFeedback(id,root,ctrl.signal);
try{
  const ml=await json('/api/ml/similar/'+id+'?limit=3',{signal:ctrl.signal});
  if(ctrl!==detailRequest||!dialog.open)return;
  root.append(node('h3','score-title','Discover similar study spaces (unsupervised ML)'));
  root.append(node('p','source-note',`Segment ${ml.cluster_id}. Similarity uses price, sourced campus distance, facilities and seating; not actual study satisfaction.`));
  for(const neighbor of ml.similar){
    const b=node('button','secondary',neighbor.name);
    b.type='button';
    b.style.display='block';b.style.margin='0.5rem 0';
    b.addEventListener('click',async()=>{await openPlace(neighbor.id);$('detail').querySelector('h2.detail-title')?.focus()});
    root.append(b);
  }
}catch(mlError){if(mlError.name!=='AbortError'&&ctrl===detailRequest&&dialog.open)root.append(node('p','source-note','Similar places are unavailable in this preview.'))}
}catch(e){if(e.name!=='AbortError'&&ctrl===detailRequest){loading.textContent='Place unavailable';root.append(node('p','source-note','Could not load details. Close and try again.'))}}}
$('close').addEventListener('click',()=>$('detail').close());$('detail').addEventListener('close',()=>detailRequest?.abort());$('detail').addEventListener('click',e=>{if(e.target===$('detail')){const r=$('detail').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('detail').close()}});

let mlSummaryLoaded=false;
$('ml-discovery')?.addEventListener('toggle',async ()=>{
  if(!$('ml-discovery').open||mlSummaryLoaded)return;
  const target=$('ml-summary');target.textContent='Loading model evaluation…';
  try{
    const report=await json('/api/ml/summary');
    target.replaceChildren(node('p','source-note',`Fitted on ${report.training_venues} venues · ${report.chosen_k} clusters · silhouette ${report.silhouette_score_internal} (internal-only; not recommendation accuracy).`));
    for(const c of report.clusters){
      const line=node('p','source-note',`Segment ${c.cluster_id}: ${c.count} places · median listed midpoint ${c.median_reported_price_rp==null?'unknown':money(c.median_reported_price_rp)} · mean straight-line campus distance ${c.mean_campus_distance_km??'unknown'} km.`);
      target.append(line);
    }
    target.append(node('p','source-note','These are unsupervised similarities from reported features. Noise and group suitability are not measured. No user satisfaction accuracy is available.'));
    mlSummaryLoaded=true;
  }catch(e){target.textContent='Model summary unavailable. The weighted recommendation list still works.';}
});
load();if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register(staticPreview?'./service-worker.js':'/service-worker.js').catch(()=>{});

if(window.matchMedia('(min-width:900px)').matches)$('more-filters').open=true;
