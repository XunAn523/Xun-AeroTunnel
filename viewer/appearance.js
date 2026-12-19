// Apply the palette before the first paint, including newly opened A/B frames.
(()=>{
  const key='xunaero.theme';
  const system=matchMedia('(prefers-color-scheme: dark)');
  const element=document.documentElement;
  let choice;
  try{choice=localStorage.getItem(key)}catch{}
  const icon={
    light:'<path d="M20.7 13.1A9 9 0 1 1 10.9 3.3a7 7 0 0 0 9.8 9.8Z"/>',
    dark:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5"/>'
  };
  function apply(){
    const override=window!==parent?localStorage.getItem('xa.canvas'):null;
    const theme=['light','dark'].includes(override)?override:choice==='dark'?'dark':'light';
    const dark=theme==='dark';
    element.dataset.theme=theme;
    const canvas=localStorage.getItem('xa.canvas');
    element.dataset.canvas=['light','dark'].includes(canvas)?canvas:theme;
    element.style.colorScheme=theme;
    for(const button of document.querySelectorAll('[data-theme-toggle]')){
      button.title=dark?'切换浅色模式':'切换深色模式';
      button.setAttribute('aria-pressed',String(dark));
      button.setAttribute('aria-label',button.title);
      button.innerHTML='<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">'+icon[theme]+'</svg>';
      if(button.id==='themeToggle'){
        const label=document.createElement('span');
        label.textContent=dark?'深色主题':'浅色主题';button.append(label)
      }
    }
  }
  window.paintAppearance=apply;
  apply();
  system.addEventListener('change',apply);
  window.addEventListener('storage',e=>{if(e.key===key||e.key===null){choice=e.newValue;apply()}else if(e.key==='xa.canvas')apply()});
  document.addEventListener('DOMContentLoaded',()=>{
    apply();
    document.querySelectorAll('[data-theme-toggle]').forEach(button=>button.addEventListener('click',()=>{
      choice=element.dataset.theme==='dark'?'light':'dark';
      try{localStorage.setItem(key,choice)}catch{}
      apply();
      for(const frame of document.querySelectorAll('#viewer iframe')){
        frame.contentWindow.postMessage({type:'xa-appearance',theme:choice},location.origin)
      }
    }));
  },{once:true});
  if(window!==parent){
    window.addEventListener('message',e=>{
      if(e.origin===location.origin&&e.source===parent&&e.data?.type==='xa-appearance'){
        choice=e.data.theme;apply()
      }
    });
  }
})();
