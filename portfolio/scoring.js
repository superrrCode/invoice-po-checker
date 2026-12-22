export function qualify({industry,employees,evidence,source}){
 let url;try{url=new URL(source)}catch{return {score:0,reasons:[]}}
 if(!evidence.trim()||!['https:','http:'].includes(url.protocol)||!url.hostname)return {score:0,reasons:[]};
 const reasons=[['Source link supplied, not checked',10]];
 if(['software','saas','ecommerce','retail'].includes(industry))reasons.push(['Target industry',25]);
 if(Number(employees)>=10&&Number(employees)<=500)reasons.push(['Target headcount',20]);
 if(/\b(hiring|expansion|launch|automation|support)\b/i.test(evidence))reasons.push(['Relevant trigger',15]);
 return {score:reasons.reduce((a,x)=>a+x[1],0),reasons};
}
