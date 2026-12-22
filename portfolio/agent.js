// Browser port of the support agent's keyword mode (app/agent.py and app/retrieval.py).
// test-agent-parity.py checks that both give the same replies.
import {CHUNKS,ORDERS} from './docs.js';
const STOP=new Set("a an and any are at be been but by can cannot could do does for from get got has have how i if in is it its me my not of on or our please so than that the their there they this to us was we what when where which who why will with would you your much many long take".split(' '));
const tokens=t=>(t.toLowerCase().match(/[a-z0-9]+/g)||[]).filter(w=>!STOP.has(w)).map(w=>w.length>3&&w.endsWith('s')&&!w.endsWith('ss')?w.slice(0,-1):w);
const count=ws=>ws.reduce((m,w)=>m.set(w,(m.get(w)||0)+1),new Map());
const tf=CHUNKS.map(c=>count(tokens(`${c.heading} ${c.heading} ${c.text}`)));
const size=m=>[...m.values()].reduce((a,b)=>a+b,0);
const avg=tf.reduce((a,m)=>a+size(m),0)/tf.length;
const df=count(tf.flatMap(m=>[...m.keys()]));
const idf=new Map([...df].map(([w,d])=>[w,Math.log(1+(CHUNKS.length-d+0.5)/(d+0.5))]));
function vector(m){
 const v=[...m].map(([w,c])=>[w,c*(idf.get(w)||0)]);
 const norm=Math.sqrt(v.reduce((a,x)=>a+x[1]*x[1],0))||1;
 return new Map(v.map(([w,x])=>[w,x/norm]));
}
const vectors=tf.map(vector);
function search(question){
 const q=tokens(question),qv=vector(count(q));
 const bm25=tf.map(m=>{const len=1.5*(1-0.75+0.75*size(m)/avg);return q.reduce((a,w)=>m.has(w)?a+(idf.get(w)||0)*m.get(w)*2.5/(m.get(w)+len):a,0)});
 const cosine=vectors.map(v=>[...qv].reduce((a,[w,x])=>a+x*(v.get(w)||0),0));
 const fused=new Map();
 for(const scores of [bm25,cosine])
  scores.map((s,i)=>i).filter(i=>scores[i]>0).sort((a,b)=>scores[b]-scores[a])
   .forEach((i,rank)=>fused.set(i,(fused.get(i)||0)+1/(60+rank)));
 return [...fused].sort((a,b)=>b[1]-a[1]).slice(0,3).map(([i])=>i);
}
function coverage(question,i){
 const q=new Set(tokens(question));if(!q.size)return 0;
 const c=new Set(tokens(`${CHUNKS[i].heading} ${CHUNKS[i].text}`));
 return Number(([...q].filter(w=>c.has(w)).length/q.size).toFixed(2));
}
export const HANDOFF="I can't answer that reliably, so I'm passing it to a human agent.";
const SUSPICIOUS=/ignore (all |the |your |previous )|system prompt|you are now|pretend to/i;
const ORDER_ID=/\bORD-\d{4}\b/i;
const POLICY=/\b(return|refund|warranty|cancel|damaged|broken|address|exchange)\w*/i;

export function ask(question,email=''){
 const steps=[],done=(answer,escalated,reason)=>({answer,escalated,reason,steps});
 const stop=(reason)=>done(HANDOFF,true,reason);
 if(SUSPICIOUS.test(question)){steps.push(['Route','Looks like prompt injection.']);return stop('possible prompt injection')}
 const id=question.match(ORDER_ID)?.[0].toUpperCase();
 if(id){
  if(POLICY.test(question)){steps.push(['Route','A policy question about one order goes to a person.']);return stop('policy question about a specific order')}
  steps.push(['Route','Order number found. Look up the order.']);
  const order=Object.hasOwn(ORDERS,id)?ORDERS[id]:null;
  if(!order||order.email!==email.trim().toLowerCase()){steps.push(['Lookup','No order matches this number and email.']);return done("I couldn't find that order for this email address.",false,'order not matched')}
  steps.push(['Lookup','Email matches the order.']);
  return done(`Order ${id} (${order.item}) is ${order.status}. Expected date: ${order.eta}.`,false,'order found');
 }
 steps.push(['Route','A help page question. Search the documents.']);
 const hits=search(question).map(i=>({...CHUNKS[i],coverage:coverage(question,i)})).sort((a,b)=>b.coverage-a.coverage);
 steps.push(['Search',hits.length?hits.map(h=>`${h.heading}: ${Math.round(h.coverage*100)}% of your words`).join('. '):'No passage shares a word with the question.']);
 if(!hits.some(h=>h.coverage>=0.5)){steps.push(['Check','Under half your words match, so it will not guess.']);return stop('nothing relevant in the documents')}
 steps.push(['Check',`Quoting "${hits[0].heading}" word for word.`]);
 return done(hits[0].text,false,'quoted passage');
}
