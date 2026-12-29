'use strict';
let key='';
const el=id=>document.getElementById(id);
async function request(path,body){
  const response=await fetch(path,{method:body?'POST':'GET',headers:{'X-API-Key':key,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
  if(!response.ok) throw new Error(`Request failed (${response.status}). Check credentials and server status.`);
  return response.json();
}
el('connect').addEventListener('submit',async event=>{
  event.preventDefault();key=el('key').value;el('key').value='';
  try{
    const sources=await request('/sources');el('source').replaceChildren();
    for(const s of sources){const option=document.createElement('option');option.value=s.id;option.textContent=s.name+(s.approved?'':' — disabled');el('source').append(option);}
    el('source').value='synthetic';
    const rows=await request('/coverage');el('coverage').replaceChildren();
    for(const r of rows){const tr=document.createElement('tr');for(const v of [r.name,r.observed_records,r.earliest_observed,r.latest_observed]){const td=document.createElement('td');td.textContent=v??'Unknown';tr.append(td);}el('coverage').append(tr);}
    el('status').textContent='Connected to the local research API.';
  }catch(error){key='';el('status').textContent=error.message;}
});
el('ask').addEventListener('submit',async event=>{
  event.preventDefault();el('status').textContent='Retrieving evidence…';
  try{
    const result=await request('/ask',{question:el('question').value,source:el('source').value});
    el('answer').textContent=result.answer;el('citations').replaceChildren();
    for(const c of result.citations){const card=document.createElement('pre');card.dir='auto';card.textContent=JSON.stringify({source:c.source_name,post_id:c.root_post_id,comment_id:c.comment_id,text:c.text,cosine:c.cosine_similarity,lexical:c.lexical_score,fusion:c.fusion_score},null,2);el('citations').append(card);}
    const stats=await request('/analytics/topics?source='+encodeURIComponent(el('source').value));el('topics').textContent=JSON.stringify(stats,null,2);
    el('status').textContent='Query audit ID: '+result.query_id;
  }catch(error){el('status').textContent=error.message;}
});
