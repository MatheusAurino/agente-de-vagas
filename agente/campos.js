// Lista os campos de formulário visíveis da página e marca cada um com data-agente="<idx>"
// para o Python conseguir preencher depois. Recebe o índice inicial (um por frame).
(inicio) => {
  document.querySelectorAll('[data-agente]').forEach(e => e.removeAttribute('data-agente'));

  const limpa = t => (t || '').replace(/\s+/g, ' ').trim().slice(0, 300);
  const visivel = el => {
    if (!el) return false;
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const labelFor = el => el.id ? document.querySelector('label[for="' + CSS.escape(el.id) + '"]') : null;
  const rotulo = el => {
    const aria = el.getAttribute('aria-label');
    if (aria) return limpa(aria);
    const lb = el.getAttribute('aria-labelledby');
    if (lb) {
      const t = limpa(lb.split(/\s+/).map(id => document.getElementById(id)?.innerText || '').join(' '));
      if (t) return t;
    }
    const lf = labelFor(el);
    if (lf && limpa(lf.innerText)) return limpa(lf.innerText);
    const pai = el.closest('label');
    if (pai && limpa(pai.innerText)) return limpa(pai.innerText);
    let n = el.parentElement;
    for (let i = 0; i < 4 && n; i++, n = n.parentElement) {
      const t = limpa(n.innerText);
      if (t) return t;
    }
    return limpa(el.placeholder || el.name || el.id);
  };
  // radio/checkbox costumam ficar escondidos atrás de um label estilizado
  const visivelOuLabel = el => visivel(el) || visivel(labelFor(el)) || visivel(el.closest('label'));

  const campos = [], grupos = {};
  let idx = inicio;

  for (const el of document.querySelectorAll('input, textarea, select')) {
    const tipo = el.tagName === 'INPUT' ? (el.type || 'text').toLowerCase() : el.tagName.toLowerCase();
    if (['hidden', 'submit', 'button', 'reset', 'image', 'search', 'password'].includes(tipo)) continue;
    if (el.disabled || el.readOnly) continue;
    if (tipo === 'radio' || tipo === 'checkbox') { if (!visivelOuLabel(el)) continue; }
    else if (tipo !== 'file' && !visivel(el)) continue;

    if (tipo === 'radio') {
      const nome = el.name || ('_sem_nome_' + idx);
      if (!grupos[nome]) {
        grupos[nome] = { idx: idx++, tipo: 'radio', rotulo: '', opcoes: [], vazio: true, _primeiro: el, _nome: el.name };
        campos.push(grupos[nome]);
      }
      const g = grupos[nome];
      el.setAttribute('data-agente', g.idx + '-' + g.opcoes.length);
      const lf = labelFor(el) || el.closest('label');
      g.opcoes.push(limpa(lf ? lf.innerText : el.value));
      if (el.checked) g.vazio = false;
      continue;
    }

    const c = { idx: idx++, tipo, rotulo: rotulo(el), obrigatorio: el.required || el.getAttribute('aria-required') === 'true' };
    el.setAttribute('data-agente', String(c.idx));
    if (tipo === 'select') {
      c.opcoes = [...el.options].map(o => limpa(o.text)).slice(0, 80);
      c.vazio = el.selectedIndex <= 0 || !el.value;
    } else if (tipo === 'checkbox') {
      c.vazio = !el.checked;
    } else if (tipo === 'file') {
      c.vazio = !(el.files && el.files.length);
      c.accept = el.accept || '';
    } else {
      c.vazio = !el.value;
      if (el.maxLength > 0) c.max = el.maxLength;
    }
    campos.push(c);
  }

  // pergunta de cada grupo de radio: legend do fieldset, ou o texto do bloco que envolve o grupo
  for (const g of Object.values(grupos)) {
    const fs = g._primeiro.closest('fieldset, [role=radiogroup]');
    let pergunta = fs ? limpa(fs.querySelector('legend')?.innerText || fs.getAttribute('aria-label') || '') : '';
    if (!pergunta) {
      const total = g._nome ? document.querySelectorAll('input[type=radio][name="' + CSS.escape(g._nome) + '"]').length : 1;
      let n = g._primeiro.parentElement;
      while (n && n.parentElement && (!g._nome ||
             n.querySelectorAll('input[type=radio][name="' + CSS.escape(g._nome) + '"]').length < total)) n = n.parentElement;
      // menor bloco com todas as opções; se só tiver as opções (sem a pergunta), sobe mais um nível
      const semOpcoes = el => g.opcoes.reduce((t, o) => t.replace(o, ''), limpa(el?.innerText)).trim();
      for (let i = 0; i < 3 && n && n.parentElement && semOpcoes(n).length < 3; i++) n = n.parentElement;
      pergunta = limpa(n?.innerText || '');
    }
    g.rotulo = pergunta;
    delete g._primeiro; delete g._nome;
  }
  return campos;
}
