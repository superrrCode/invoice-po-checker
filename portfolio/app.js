import {qualify} from './scoring.js';
const el=id=>document.getElementById(id);
function update(){
 const {score,reasons}=qualify({industry:el('industry').value,employees:el('employees').value,evidence:el('evidence').value,source:el('source').value});
 el('score').textContent=score;el('result-name').textContent=el('company').value;
 el('reasons').replaceChildren(...reasons.map(([r,n])=>{const li=document.createElement('li');li.textContent=`${r}: ${n}`;return li}));
 el('result-note').textContent=score?'Fixed rules, not a prediction.':'Add a signal and a valid source link.';
}
el('scoring').addEventListener('submit',e=>{e.preventDefault();update()});update();
