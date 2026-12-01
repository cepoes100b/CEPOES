(() => {
  const data = JSON.parse(document.getElementById('hidrico-datos').textContent);
  const byId = id => document.getElementById(id);
  const barrio = byId('sel');
  const comuna = byId('pr');
  const map = document.querySelector('.en .map svg');
  const number = new Intl.NumberFormat('es-AR', {maximumFractionDigits:1});
  const cases = {
    'Barracas':['sur','21-24 y Zavaleta: pasillos anegados y desbordes cloacales'],
    'Villa Soldati':['sur','Los Piletones y Nueva Esperanza: antecedentes junto al lago'],
    'Villa Lugano':['sur','Barrio 20: urbanización y refuerzo pluvial'],
    'Saavedra':['historia','Medrano: inundación de abril de 2013'],
    'La Boca':['historia','Sudestadas y defensas de la ribera'],
    'Villa Crespo':['historia','El corredor del Maldonado en enero de 2001'],
    'Palermo':['historia','Las inundaciones del Maldonado']
  };
  function pdfLink() {
    byId('fp').href='fichas/Comuna-'+comuna.value.padStart(2,'0')+'.pdf';
  }
  function link(label, url) {
    const a=document.createElement('a'); a.href=url; a.textContent=label; return a;
  }
  let zoomed=false;
  function viewport() {
    const active=map.querySelector('.district.active');
    const zoom=byId('zoom');
    zoom.disabled=!active;
    if(!active)zoomed=false;
    zoom.setAttribute('aria-pressed',String(zoomed));
    zoom.textContent=zoomed?'Ver toda la Ciudad':'Ampliar barrio seleccionado';
    if(!zoomed){map.setAttribute('viewBox','-14 12 745 790');return;}
    const box=active.getBBox();
    map.setAttribute('viewBox',[box.x-18,box.y-18,box.width+36,box.height+36].join(' '));
  }
  byId('zoom').onclick=()=>{zoomed=!zoomed;viewport()};
  function render() {
    const current=data.bs.find(b=>b.b===barrio.value);
    byId('result').textContent=current ? number.format(current.ha)+' ha · '+number.format(current.pct)+'% del barrio' : '48 barrios · 15 comunas';
    byId('cuenca-barrio').textContent=current ? 'Comuna '+current.c+' · Cuencas con más de una hectárea en el barrio: '+current.basins.join(', ')+'.' : 'Elegí un barrio para consultar cuencas, antecedentes y sedes.';
    const related=byId('related'); related.replaceChildren();
    const item=cases[barrio.value]; if(item)related.append(link(item[1],'#'+item[0]));
    map.querySelectorAll('[data-b]').forEach(p=>p.classList.toggle('active',p.dataset.b===barrio.value));
    for (const [id,group] of [['layer','.risk'],['basins','#hydro-lines'],['popular','#pop-lines']]) map.querySelector(group).style.display=byId(id).checked?'':'none';
    const points=byId('points'),records=byId('records');points.replaceChildren();records.replaceChildren();
    const visible=data.cent.filter(x=>(!current||current.b===x.b)&&(!byId('kind').value||x.kind===byId('kind').value));
    byId('record-count').textContent=visible.length+' establecimientos en el directorio';
    for(const x of visible){
      const row=document.createElement('p'),name=document.createElement('strong');name.textContent=x.name;
      const br=()=>document.createElement('br');
      row.append(name,br(),x.address+' · '+x.b);
      if(x.access)row.append(br(),x.access);
      if(x.phone)row.append(br(),link((x.kind==='Atención primaria'?'Teléfono ':'Guardia ')+'(11) '+x.phone,'tel:11'+x.phone.replace('-','')));
      row.append(br(),link('Ficha oficial',x.url));records.append(row);
      if(!byId('health').checked||!x.p)continue;
      const ns=map.namespaceURI,circle=document.createElementNS(ns,'circle'),title=document.createElementNS(ns,'title');
      circle.setAttribute('cx',x.p[0]);circle.setAttribute('cy',x.p[1]);circle.setAttribute('r',5);circle.setAttribute('class','point');title.textContent=x.name;circle.append(title);
      circle.onclick=()=>row.scrollIntoView({block:'nearest'});points.append(circle);
    }
    if(!visible.length)records.textContent='Consultá también los barrios vecinos o elegí Toda la Ciudad.';
    viewport();
    if(current){comuna.value=current.c;pdfLink();}
  }
  barrio.add(new Option('Toda la Ciudad',''));
  for(const b of [...data.bs].sort((a,b)=>a.b.localeCompare(b.b,'es')))barrio.add(new Option(b.b,b.b));
  for(let n=1;n<=15;n++)comuna.add(new Option('Comuna '+n,n));
  map.querySelectorAll('[data-b]').forEach(p=>p.onclick=()=>{barrio.value=p.dataset.b;render()});
  for(const id of ['sel','kind','basins','popular','layer','health'])byId(id).onchange=render;
  document.querySelectorAll('.barrio-link').forEach(a=>a.addEventListener('click',()=>{barrio.value=a.dataset.barrio;render()}));
  comuna.onchange=pdfLink;barrio.value='Villa Soldati';render();
})();
