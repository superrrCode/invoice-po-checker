import {qualify} from './scoring.js';
const el=id=>document.getElementById(id);
function update(){
 const {score,reasons}=qualify({industry:el('industry').value,employees:el('employees').value,evidence:el('evidence').value,source:el('source').value});
 el('score').firstChild.textContent=score;el('progress').style.width=score+'%';el('result-name').textContent=el('company').value;
 el('reasons').replaceChildren(...reasons.map(([r,n])=>{const li=document.createElement('li');li.textContent=r+'  +'+n;return li}));
 el('result-note').textContent=score?'Illustrative rules, not a trained probability model. Source is supplied, not verified by this demo.':'Valid source URL and evidence are required.';
}
el('scoring').addEventListener('submit',e=>{e.preventDefault();update()});update();
document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-filter]').forEach(x=>{x.classList.toggle('active',x===b);x.setAttribute('aria-pressed',String(x===b))});document.querySelectorAll('.project').forEach(p=>p.hidden=b.dataset.filter!=='all'&&!p.dataset.tags.split(' ').includes(b.dataset.filter))}));
