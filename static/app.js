const $=id=>document.getElementById(id);
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});return r.json();}
$('run').onclick=async()=>{$('status').textContent='研究中…（多 Agent 并行执行）';
 const d=await post('/api/research',{question:$('q').value,inject_fault:$('fault').checked?'fabricated_citation':null});
 $('status').textContent='run_id='+d.run_id+' 修订轮次='+d.revision_rounds;
 $('dag').innerHTML=d.layers.map((l,i)=>'<div>层'+i+': '+l.map(id=>{const n=d.dag.find(x=>x.id===id);return '<span class="node '+n.status+'">'+n.agent+'·'+n.title+'（'+n.status+'）</span>'}).join('→')+'</div>').join('');
 $('report').textContent=d.report;
 $('evidence').innerHTML=d.evidence.map(e=>'<p>['+e.index+'] '+e.title+'（'+e.doc_id+'，score='+e.score+'）<br>'+e.snippet+'</p>').join('');
 $('critic').textContent=JSON.stringify(d.critique,null,2);
 $('replay').textContent=d.replay;};
$('eval').onclick=async()=>{$('evalout').textContent='评测中…';const d=await post('/api/eval',{});$('evalout').textContent=JSON.stringify(d.summary,null,2);};
