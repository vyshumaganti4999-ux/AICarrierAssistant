// Sidebar navigation
const navItems = document.querySelectorAll('.nav-item');
const sections = document.querySelectorAll('.section');
function go(id){
  sections.forEach(s=>s.classList.toggle('active', s.id===id));
  navItems.forEach(n=>n.classList.toggle('active', n.dataset.target===id));
  window.scrollTo({top:0,behavior:'smooth'});
}
navItems.forEach(n=>n.addEventListener('click',()=>go(n.dataset.target)));

// Minimal markdown -> HTML
function md(t){
  if(!t) return '';
  t = t.replace(/[&<>]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
  t = t.replace(/^### (.*)$/gm,'<h3>$1</h3>')
       .replace(/^## (.*)$/gm,'<h2>$1</h2>')
       .replace(/^# (.*)$/gm,'<h1>$1</h1>')
       .replace(/\*\*(.+?)\*\*/g,'<b>$1</b>')
       .replace(/\*(.+?)\*/g,'<i>$1</i>')
       .replace(/`([^`]+)`/g,'<code>$1</code>')
       .replace(/^- (.*)$/gm,'<li>$1</li>');
  t = t.replace(/(<li>[\s\S]*?<\/li>)/g,'<ul>$1</ul>');
  return t.replace(/\n/g,'<br>');
}

// Profile save
const profileForm = document.getElementById('profileForm');
if(profileForm){
  profileForm.addEventListener('submit', async (e)=>{
    e.preventDefault();
    const fd = new FormData(profileForm);
    const r = await fetch('/api/profile',{method:'POST',body:fd});
    const j = await r.json();
    const msg = document.getElementById('profileMsg');
    msg.textContent = j.message || (j.ok?'Saved':'Failed');
    setTimeout(()=>msg.textContent='',2500);
  });
}

// Run AI agent
async function runAgent(name, hasInput){
  const out = document.getElementById(name+'-result');
  out.style.display='block';
  out.innerHTML = '<span class="spinner"></span> Thinking with Groq…';
  const input = hasInput ? (document.getElementById(name+'-input')?.value || '') : '';
  try{
    const r = await fetch('/api/agent/'+name,{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({input})
    });
    const j = await r.json();
    out.innerHTML = j.ok ? md(j.result) : ('Error: '+(j.error||'unknown'));
  }catch(e){
    out.textContent = 'Network error: '+e.message;
  }
}

// Applications
async function addApp(){
  const body = {
    company: document.getElementById('t-company').value,
    role: document.getElementById('t-role').value,
    status: document.getElementById('t-status').value,
    notes: document.getElementById('t-notes').value,
  };
  if(!body.company || !body.role){alert('Company and role are required');return;}
  await fetch('/api/applications',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  location.reload();
}
async function delApp(id){
  if(!confirm('Delete this application?')) return;
  await fetch('/api/applications/'+id,{method:'DELETE'});
  location.reload();
}
