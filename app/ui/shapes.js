/* Ways to fill the window with pictures. The best match sits in the middle and the rest spread out from it, for as long as there are more.
   Each shape hands out one outline at a time, nearest first, and never moves an outline it has given: that is why the wall can grow while you look at it.
   Where the pictures end, the edge is made of whole pieces. To add a shape, add a function to KIND and a name in app.js */
const hash=s=>{let h=2166136261;for(const c of String(s))h=Math.imul(h^c.charCodeAt(0),16777619);h^=h>>>15;h=Math.imul(h,2246822507);return((h^h>>>13)>>>0)/4294967296};
function cutBy(P,nx,ny,c){const O=[],n=P.length;let a=P[n-1],da=a[0]*nx+a[1]*ny-c;for(let i=0;i<n;i++){const b=P[i],db=b[0]*nx+b[1]*ny-c;if(da<=0!==db<=0){const t=da/(da-db);O.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t])}if(db<=0)O.push(b);a=b;da=db}return O}
function centre(P){let A=0,x=0,y=0,n=P.length;for(let i=0;i<n;i++){const p=P[i],q=P[(i+1)%n],k=p[0]*q[1]-q[0]*p[1];A+=k;x+=(p[0]+q[0])*k;y+=(p[1]+q[1])*k}return Math.abs(A)<1e-6?[0,...P[0]]:[Math.abs(A/2),x/(3*A),y/(3*A)]}
const TAU=Math.PI*2,clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function ray(P,x,y,dx,dy){let t=1e9;for(let i=0,n=P.length;i<n;i++){const a=P[i],b=P[(i+1)%n],ex=b[0]-a[0],ey=b[1]-a[1],d=dx*ey-dy*ex;if(Math.abs(d)<1e-9)continue;const u=((a[0]-x)*ey-(a[1]-y)*ex)/d,v=((a[0]-x)*dy-(a[1]-y)*dx)/d;if(u>0&&v>=-1e-6&&v<=1+1e-6)t=Math.min(t,u)}return t<1e9?t:0}
function inset(P,g){const[,x,y]=centre(P);let Q=P;for(let k=0;k<P.length;k++){const a=P[k],b=P[(k+1)%P.length];let nx=b[1]-a[1],ny=a[0]-b[0];const l=Math.hypot(nx,ny);if(l<.5)continue;nx/=l;ny/=l;if((x-a[0])*nx+(y-a[1])*ny>0){nx=-nx;ny=-ny}Q=cutBy(Q,nx,ny,a[0]*nx+a[1]*ny-g);if(Q.length<3)return Q}return Q.filter((p,k)=>{const q=Q[(k+1)%Q.length];return Math.hypot(p[0]-q[0],p[1]-q[1])>2})}
/* the same for outlines with inward corners: each corner moves in along both its sides */
function shrink(P,g){let A=0;const n=P.length;P.forEach((p,i)=>{const q=P[(i+1)%n];A+=p[0]*q[1]-q[0]*p[1]});const s=A>0?g:-g;return P.map((b,i)=>{const a=P[(i+n-1)%n],c=P[(i+1)%n],l=Math.hypot(b[0]-a[0],b[1]-a[1]),m=Math.hypot(c[0]-b[0],c[1]-b[1]),x=-(b[1]-a[1])/l,y=(b[0]-a[0])/l,u=-(c[1]-b[1])/m,v=(c[0]-b[0])/m,k=s/Math.max(.3,1+x*u+y*v);return[b[0]+(x+u)*k,b[1]+(y+v)*k]})}
/* how far out a place is. A wide window counts sideways steps as shorter, so it gets a wide wall */
const far=(o,x,y)=>Math.cbrt((Math.abs(x)/o.ax)**3+(Math.abs(y)/o.ay)**3);
/* large in the middle, small further out */
const size=(o,d)=>Math.max(o.small,o.small+(o.big*1.05-o.small)*Math.exp(-Math.max(0,d-o.big*.62)/(o.big*2.1)));
/* what comes next: outlines and unfinished work wait in one line, nearest first */
function line(){const H=[],up=i=>{const v=H[i];while(i){const p=i-1>>1;if(H[p][0]<=v[0])break;H[i]=H[p];i=p}H[i]=v};return{at:0,put(k,v){H.push([k,v]);up(H.length-1)},next(){while(H.length){const t=H[0],v=H.pop();if(H.length){let i=0;for(;;){let c=2*i+1;if(c>=H.length)break;if(c+1<H.length&&H[c+1][0]<H[c][0])c++;if(H[c][0]>=v[0])break;H[i]=H[c];i=c}H[i]=v}if(t[1].P){this.at=Math.max(this.at,t[0]);return t[1]}t[1]()}return null}}}
/* ---- panels: one endless page, cut again and again until each piece is small enough. Only the pieces nearest the middle are cut further ---- */
function cutPage(o,mode){const q=line(),B=o.big*.62,mid=(mode=='action'?[[-1.08,-.72],[.62,-1.16],[1.1,.66],[-.6,1.18]]:mode=='focus'?Array.from({length:6},(_,k)=>[1.05*Math.cos((k+.5)*TAU/6),1.05*Math.sin((k+.5)*TAU/6)]):[[-.86,-1.02],[.98,-.84],[.82,1.06],[-.96,.88]]).map(p=>[p[0]*B,p[1]*B]),cut=(P,nx,ny,c)=>[cutBy(P,nx,ny,c),cutBy(P,-nx,-ny,-c)],put=(P,x=0)=>{P=inset(P,o.gap*.45);if(P.length>2){const c=centre(P);q.put(far(o,c[1],c[2])+x,{P})}};
  /* the closest a piece comes to the middle */const near=P=>{let d=1e9;for(let i=0,n=P.length;i<n;i++){const a=P[i],b=P[(i+1)%n],x=a[0]/o.ax,y=a[1]/o.ay,u=b[0]/o.ax-x,v=b[1]/o.ay-y,t=clamp(-(x*u+y*v)/(u*u+v*v||1),0,1);d=Math.min(d,Math.hypot(x+u*t,y+v*t))}return d*.89};
  /* rough: neighbours that were one piece stay together, so the outer edge breaks off in chunks */const go=(P,k,rough)=>{if(P.length<3)return;const[A,x,y]=centre(P),h=size(o,far(o,x,y)),r=hash(k),lim=h*h*.8*(1+o.mix*(r>.8?.9:r>.45?0:-.45));if(rough==null&&A<h*h*9)rough=r;
    let xx=0,yy=0,xy=0;for(const p of P){xx+=(p[0]-x)**2;yy+=((p[1]-y)*.8)**2;xy+=(p[0]-x)*(p[1]-y)*.8}const W=Math.sqrt((xx+yy+Math.hypot(xx-yy,2*xy))/Math.max(1,xx+yy-Math.hypot(xx-yy,2*xy)));if(A<lim*1.5&&W<2.4||A<o.small*o.small*.9)return put(P,h*o.rough*((rough||0)*1.5+r*.4));
    /* it is cut across its long side */const t=.5*Math.atan2(2*xy,xx-yy);let e=t+(hash(k+'t')-.5)*.5;if(mode=='action')e=t+(hash(k+'u')>.5?1:-1)*(.3+.34*hash(k+'t'));else if(mode=='focus'){const g=Math.atan2(y,x),w=v=>{const D=P.map(p=>p[0]*Math.cos(v)+p[1]*Math.sin(v));return Math.max(...D)-Math.min(...D)};e=(w(g)>w(g+Math.PI/2)*1.12?g:g+Math.PI/2)+(hash(k+'t')-.5)*.12}
    const nx=Math.cos(e),ny=Math.sin(e),[a,b]=cut(P,nx,ny,x*nx+y*ny+(hash(k+'s')-.5)*.2*Math.sqrt(A));later(a,k+'a',rough);later(b,k+'b',rough)},later=(P,k,rough)=>P.length>2&&q.put(near(P),()=>go(P,k,rough));
  const E=4e5;let rest=[[-E,-E],[E,-E],[E,E],[-E,E]];q.put(0,{P:inset(mid,o.gap*.45)});mid.forEach((a,i)=>{const b=mid[(i+1)%mid.length],l=Math.hypot(b[1]-a[1],a[0]-b[0]),nx=(b[1]-a[1])/l,ny=(a[0]-b[0])/l,[x,y]=cut(rest,nx,ny,a[0]*nx+a[1]*ny);later(y,'m'+i);rest=x});return q}
/* ---- columns: upright strips, widest in the middle, cut across. A strip parts in two where pictures get smaller. lean: slanted cuts; shear: the whole wall leans ---- */
function upright(o,{lean=0,shear=0}){const q=line(),g=o.gap/2,asp=1.65,W0=o.big*.92,at=u=>{const y=-(u*shear/o.ax**2)/(shear*shear/o.ax**2+1/o.ay**2);return[far(o,u+shear*y,y),y]},wide=(u,y)=>size(o,far(o,u+shear*y,y))*.8;
  const cell=(a,b,y0,y1,s0,s1,x)=>{const c=(a+b)/2,y=(y0+y1)/2,p=(u,v,l)=>[u+shear*v,v+l];q.put(x==null?0:far(o,c+shear*y,y)+x,{P:[p(a+g,y0+g,-s0),p(b-g,y0+g,s0),p(b-g,y1-g,s1),p(a+g,y1-g,-s1)]})};
  /* one piece further along a strip, up (-1) or down (1) */const run=(a,b,y,dir,s,id,j)=>q.put(far(o,(a+b)/2+shear*y,y),()=>{const w=b-a,h=w*asp*(1+o.mix*.9*(hash(id+j)-.5)),e=y+dir*h,part=w>1.55*wide((a+b)/2,e)&&w>1.5*o.small,s1=part?0:lean*w*(hash(id+'n'+j)>.5?1:-1);dir>0?cell(a,b,y,e,s,s1,w*o.rough*(1.5*hash(id)+.5*hash(id+'e'+j))):cell(a,b,e,y,s1,s,w*o.rough*(1.5*hash(id)+.5*hash(id+'e'+j)));if(part){const m=a+w*(.5+.12*(hash(id+'m')-.5));run(a,m,e,dir,0,id+'a',0);run(m,b,e,dir,0,id+'b',0)}else run(a,b,e,dir,s1,id,j+1)});
  const strip=(a,b,id)=>{const y=at((a+b)/2)[1],w=b-a,h=w*asp*(1+o.mix*.9*(hash(id)-.5)),t=y-h*hash(id+'y'),s0=lean*w*(hash(id+'p')>.5?1:-1),s1=lean*w*(hash(id+'q')>.5?1:-1);cell(a,b,t,t+h,s0,s1,w*o.rough*1.6*hash(id+'z'));run(a,b,t,-1,s0,id+'u',0);run(a,b,t+h,1,s1,id+'d',0)};
  const more=(u,k)=>q.put(at(u)[0],()=>{const w=Math.max(o.small*.9,(o.small*.9+(o.big*.8-o.small*.9)*Math.exp(-(k-1)/2.4))*(1+o.mix*.45*(hash('ln'+k)-.6)));strip(u,u+w,'r'+k);strip(-u-w,-u,'l'+k);more(u+w,k+1)});
  const h=W0*1.62;cell(-W0/2,W0/2,-h/2,h/2,0,0);run(-W0/2,W0/2,-h/2,-1,0,'t',0);run(-W0/2,W0/2,h/2,1,0,'b',0);more(W0/2,1);return q}
/* ---- hexagons: a honeycomb. even: all alike, around one large picture; grown: larger towards the middle; broken: cells joined into bigger pieces, and tilted ---- */
const HX=[[1,0],[0,1],[-1,1],[-1,0],[0,-1],[1,-1]],SQ3=Math.sqrt(3);
function comb(o,mode){const q=line(),s=mode=='grown'?o.small*.62:mode=='broken'?o.small*.5:clamp((o.small+(o.big-o.small)*.22)*.56,o.small*.5,o.big*.34),t=mode=='broken'?-.2:0,co=Math.cos(t),si=Math.sin(t),mul=o.big*1.1/(2*s)-1,L=s*5.5;
  const map=(x,y)=>{if(mode=='grown'){const r=Math.hypot(x,y)||1,f=1+mul*L*(1-Math.exp(-r/L))/r;return[x*f,y*f]}return[x*co-y*si,x*si+y*co]},mid=(a,b)=>[SQ3*s*(a+b/2),1.5*s*b],key=(a,b)=>a+','+b;
  /* the outline around some cells: every side that only one of them has */const around=C=>{const E=new Map(),pt=(x,y)=>Math.round(x*8)+','+Math.round(y*8);for(const[a,b]of C){const[x,y]=mid(a,b),V=HX.map((_,k)=>[x+s*Math.cos((k-.5)*TAU/6),y+s*Math.sin((k-.5)*TAU/6)]);V.forEach((v,k)=>{const w=V[(k+1)%6],i=pt(...v),j=pt(...w);if(E.has(j+'>'+i))E.delete(j+'>'+i);else E.set(i+'>'+j,[i,j,v])})}const N=new Map([...E.values()].map(e=>[e[0],e])),P=[];let e=N.values().next().value;for(let k=0;k<N.size&&e;k++){P.push(e[2]);e=N.get(e[1])}return P};
  const put=(C,x)=>{const P=shrink(around(C).map(p=>map(...p)),o.gap/2),c=centre(P);q.put(x==null?0:far(o,c[1],c[2])+x,{P})},used=new Set(),free=(a,b)=>!used.has(key(a,b)),take=(C,x)=>{for(const c of C)used.add(key(...c));put(C,x)},hood=(a,b)=>[[a,b],...HX.map(d=>[a+d[0],b+d[1]])];
  take(mode=='grown'?[[0,0]]:mode=='broken'?[...new Map(hood(0,0).flatMap(c=>hood(...c)).map(c=>[key(...c),c])).values()]:hood(0,0));const piece=(a,b,k)=>{const id='h'+a+'_'+b,r=hash(id),[x,y]=map(...mid(a,b)),d=far(o,x,y),x_=s*o.rough*(2.2*hash('g'+(a>>1)+'_'+(b>>1))+.9*r);if(mode=='broken'){const big=Math.exp(-Math.max(0,d-o.big)/(o.big*1.6)),n=Math.floor(hash(id+'d')*6);
     if(r<(.25+.6*big)*(.45+o.mix))for(let i=0;i<6;i++){const v=HX[(i+n)%6],H=hood(a+v[0],b+v[1]);if(H.every(c=>free(...c)))return take(H,x_)}
     if(r<.4+.45*o.mix)for(let i=0;i<6;i++){const v=HX[(i+n)%6],w=HX[(i+n+1)%6],H=[[a,b],[a+v[0],b+v[1]],[a+w[0],b+w[1]]];if(H.every(c=>free(...c)))return take(H,x_)}}take([[a,b]],x_)};
  const ring=k=>{const[x]=map(1.5*s*k-s*1.6,0),d=Math.max(0,x)*Math.min(1/o.ax,1/o.ay)*.89;q.put(d,()=>{let a=0,b=-k;for(const v of HX)for(let j=0;j<k;j++){if(free(a,b))piece(a,b,k);a+=v[0];b+=v[1]}ring(k+1)})};ring(1);return q}
/* ---- circles: best first, each one takes the free spot closest to the middle. Spots are the corners between two circles that are already there ---- */
function bubbles(o){const X=[],Y=[],Q=[],G=new Map(),u=o.small*1.3,gap=o.gap*.8,rmin=o.small*.47,rmax=o.big*.75;let C=[];
  const spots=(x,y,r,f)=>{for(let a=Math.floor((x-r)/u);a<=Math.floor((x+r)/u);a++)for(let b=Math.floor((y-r)/u);b<=Math.floor((y+r)/u);b++)if(f(a*65536+b))return true;return false},hit=(x,y,r)=>spots(x,y,r+gap,k=>{const L=G.get(k);if(L)for(const i of L){const d=Q[i]+r+gap-.01;if((X[i]-x)**2+(Y[i]-y)**2<d*d)return true}});
  const spot=(c,r)=>{const[i,j,s]=c,A=Q[i]+r+gap,B=Q[j]+r+gap,dx=X[j]-X[i],dy=Y[j]-Y[i],D=Math.hypot(dx,dy);if(D>A+B)return null;const m=(D*D+A*A-B*B)/(2*D),h=Math.sqrt(Math.max(0,A*A-m*m))*s;return[X[i]+(dx*m-dy*h)/D,Y[i]+(dy*m+dx*h)/D]};
  const add=(x,y,r)=>{const n=X.length;X.push(x);Y.push(y);Q.push(r);const S=new Set();spots(x,y,r+gap*2+2*rmin,k=>{for(const j of G.get(k)||[])S.add(j)});for(const j of S)if(Math.hypot(X[j]-x,Y[j]-y)<Q[j]+r+2*rmin+2*gap+rmin)C.push([j,n,1,0],[j,n,-1,0]);spots(x,y,r,k=>{(G.get(k)||G.set(k,[]).get(k)).push(n)})};
  return{at:0,own:true,next(m,i){const t=m.match!=null?clamp((m.match-15)/75,0,1):Math.exp(-i/60),q=hash(m.id+'s'),h=i?Math.max(o.small,(o.small+(o.big-o.small)*(.62*Math.pow(t,1.5)+.38*Math.exp(-i/45)))*(1+o.mix*(q>.86?.55:q>.6?.12:q>.3?-.12:-.34))):o.big*1.5,r=Math.min(rmax,h*.47);let x=0,y=0;
    if(i==1){const a=hash(m.id+'c')*TAU,d=Q[0]+r+gap;x=d*Math.cos(a);y=d*Math.sin(a)}else if(i){let best=1e9,dead=0;for(const c of C){if(c[3]>best)continue;const p=spot(c,r);if(!p)continue;const d=far(o,...p);if(d>=best)continue;if(hit(p[0],p[1],r)){const z=spot(c,rmin);if(!z||hit(z[0],z[1],rmin)){c[3]=1e9;dead++}continue}best=d;[x,y]=p}if(dead)C=C.filter(c=>c[3]<1e9);if(best==1e9)x=Math.max(...X.map((v,k)=>v+Q[k]))+r+gap}
    add(x,y,r);this.at=Math.max(this.at,far(o,x,y));return{r,c:[x,y],P:Array.from({length:28},(_,k)=>[x+r*Math.cos(k*TAU/28),y+r*Math.sin(k*TAU/28)])}}}}
const KIND={
 mixed:bubbles,
 slanted:o=>cutPage(o),
 action:o=>cutPage(o,'action'),
 focus:o=>cutPage(o,'focus'),
 cut:o=>upright(o,{lean:.1}),
 plain:o=>upright(o,{}),
 leaning:o=>upright(o,{shear:-.32}),
 even:o=>comb(o,'even'),
 grown:o=>comb(o,'grown'),
 broken:o=>comb(o,'broken')};
function box(t,P){const X=P.map(p=>p[0]),Y=P.map(p=>p[1]);t.x=Math.min(...X);t.y=Math.min(...Y);t.w=Math.max(...X)-t.x;t.h=Math.max(...Y)-t.y}
/* a wall that can go on. o: kind, big, small (px, height of the largest and the smallest), mix (0 to 1, how much sizes vary), gap, rough (how uneven the outer edge is, 1 if not given), asp (window width / height).
   add() brings pictures, best first ({id, match, ar, ex, j}); step(reach, ms) places them until the wall reaches that far, the time is up or they run out, and returns the new ones.
   The same pictures always land in the same places, however they arrive */
function wallOf(o){const a=clamp(o.asp||1,.45,2.6);o={rough:1,...o,ax:Math.sqrt(a),ay:1/Math.sqrt(a)};const q=(KIND[o.kind]||KIND.slanted)(o),T=[];let pool=[],head=0,end=false;
  const win=()=>T.length?Math.min(26,6+T.length*.12|0):1,left=()=>pool.length-head;
  const hex=/even|grown|broken/.test(o.kind);return{T,far:(x,y)=>far(o,x,y),trim:(P,g)=>hex?shrink(P,g):inset(P,g),get at(){return q.at},get left(){return left()},get end(){return end&&!left()},get hungry(){return!end&&left()<=win()},add(L,last){if(head>400){pool=pool.slice(head);head=0}pool.push(...L);end=!!last},
   step(reach,ms=1e9){const N=[],t0=performance.now();while(left()&&(end||left()>win())&&(q.at<reach||!T.length)){const i=T.length,w=Math.min(win(),left());let m=pool[head],t;if(q.own)t=q.next(m,i);else{t=q.next();if(!t)break}
     const X=t.P.map(p=>p[0]),Y=t.P.map(p=>p[1]);box(t,t.P);if(!q.own&&w>1){/* among the next few, the one whose pose suits this outline best, so more of it shows */const ar=t.w/t.h;let z=0,g=1e9;for(let j=0;j<w;j++){const c=pool[head+j],l=Math.log(shapeOf(c)/ar),v=l*l+j*.02;if(v<g&&(m.match==null||m.match-c.match<14)){g=v;z=j}}m=pool[head+z];for(let j=z;j;j--)pool[head+j]=pool[head+j-1];pool[head]=m}
     head++;const c=t.c||centre(t.P).slice(1);t.cx=c[0];t.cy=c[1];t.m=m;t.k=i;place(t);t.lab=t.cy+ray(t.P,t.cx,t.cy,0,1);t.top=t.cy-ray(t.P,t.cx,t.cy,0,-1);T.push(t);N.push(t);if(performance.now()-t0>ms)break}return N}}}
function reach(m){const J=m.j||[],a=m.ar||.6;if(J.length<4)return[0,0,1,1];let x0=1,y0=1,x1=0,y1=0;for(const[x,y]of J){x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)}/* room for hair, hands and feet */const p=.1,q=.1*Math.min(1.6,a<1?1/a*.6:1);return[Math.max(-.05,x0-q),Math.max(-.02,y0-p*1.1),Math.min(1.05,x1+q),Math.min(1.02,y1+p*.7)]}
const shapeOf=m=>{const r=reach(m);return Math.max(.3,Math.min(2.2,(r[2]-r[0])*(m.ar||.6)/Math.max(.05,r[3]-r[1])))};
const PTS=[[.5,0],[-.5,0],[0,.5],[0,-.5],[.36,.4],[-.36,.4],[.36,-.4],[-.36,-.4]];
function place(t){const m=t.m,a=m.ar||.6,e=m.ex||[0,0,0,0],EW=(e[0]+1+e[2])*a,EH=e[1]+1+e[3],r=reach(m),rw=(r[2]-r[0])*a,rh=r[3]-r[1],fit=(x,y)=>Math.min(...PTS.map(p=>{const dx=p[0]*rw,dy=p[1]*rh;return ray(t.P,x,y,dx,dy)}));let X=t.cx,Y=t.cy,b=fit(X,Y),st=Math.min(t.w,t.h)*.09;/* small steps to where it fits best */for(let k=0;k<7;k++)for(const[u,v]of[[1,0],[-1,0],[0,1],[0,-1]]){const q=fit(X+u*st,Y+v*st);if(q>b*1.01){b=q;X+=u*st;Y+=v*st}}
  const B={},s=Math.max(b,t.w/EW,t.h/EH);box(B,t.P);let x=X-(r[0]+r[2])/2*a*s-e[0]*a*s,y=Y-(r[1]+r[3])/2*s-e[1]*s;/* when something has to be cut off, keep the head */if(rh*s>B.h*.96)y=B.y+.03*B.h-(r[1]+e[1])*s;/* never show an empty edge */x=clamp(x,t.x+t.w-EW*s,t.x);y=clamp(y,t.y+t.h-EH*s,t.y);t.s=s;t.im=[x,y,EW*s,EH*s]}
if(typeof module!='undefined')module.exports={wallOf,KIND,centre,shrink,inset};
