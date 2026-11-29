const $ = (id) => document.getElementById(id);
const state = { token: sessionStorage.getItem('brujula_token'), profile: null, busy: false };

async function request(path, data, authorized = false) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(authorized ? { Authorization: `Bearer ${state.token}` } : {}) },
    body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error || 'No se pudo completar la solicitud.'), { status: response.status });
  return result;
}

const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
};

const fechaCorta = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('es-MX', { weekday: 'short', day: 'numeric', month: 'short' });

function planBlock(plan) {
  const box = el('section', 'study-plan');
  box.setAttribute('aria-label', 'Plan de estudio');
  const head = el('div', 'study-plan-head');
  head.append(el('strong', '', plan.emergencia ? 'Plan de emergencia' : 'Tu plan de estudio'),
    el('span', '', `${plan.materia} · antes del ${fechaCorta(plan.fecha_limite)}`));
  const list = el('ol', 'study-plan-list');
  for (const s of plan.sesiones) {
    const row = el('li');
    row.append(el('span', 'plan-date', fechaCorta(s.fecha)), el('span', 'plan-topic', s.tema),
      el('span', 'plan-type', s.tipo), el('span', 'plan-min', `${s.minutos} min`));
    list.append(row);
  }
  box.append(head, list);
  return box;
}

function contactsBlock(contactos) {
  const box = el('section', 'support-card');
  box.setAttribute('aria-label', 'Contactos de apoyo');
  box.append(el('strong', 'support-title', 'Personas que pueden ayudarte'));
  const list = el('ul', 'support-list');
  for (const c of contactos) {
    const row = el('li');
    const name = el('div', 'support-name', c.nombre);
    if (c.ejemplo) name.append(el('span', 'example-tag', 'Contacto de ejemplo'));
    const tel = el('a', 'support-phone', c.telefono);
    tel.href = `tel:${c.telefono.split(',')[0].replace(/[^\d+]/g, '')}`;
    row.append(name, tel);
    for (const extra of [c.correo, c.horario]) if (extra) row.append(el('span', 'support-meta', extra));
    list.append(row);
  }
  box.append(list);
  return box;
}

function backToLogin(message) {
  state.token = null;
  state.profile = null;
  sessionStorage.removeItem('brujula_token');
  sessionStorage.removeItem('brujula_profile');
  setView(false);
  $('loginError').textContent = message || '';
  $('controlInput').focus();
}

function setView(loggedIn) {
  toggleProfile(false);
  $('loginView').classList.toggle('hidden', loggedIn);
  $('chatView').classList.toggle('hidden', !loggedIn);
  $('logoutBtn').classList.toggle('hidden', !loggedIn);
}

// Hoja de perfil (solo visible como hoja en pantallas angostas, ver style.css)
function toggleProfile(open) {
  $('chatView').classList.toggle('sheet-open', open);
  $('sheetBackdrop').hidden = !open;
  $('profileBtn').setAttribute('aria-expanded', String(open));
  if (open) $('profileClose').focus();
  else if (document.activeElement && $('profilePanel').contains(document.activeElement)) $('profileBtn').focus();
}

function fillProfile(profile) {
  const items = [profile.semestre, ...profile.habitos.slice(0, 3), ...profile.preferencias.slice(0, 2), ...profile.recursos.slice(0, 1)];
  $('profileItems').replaceChildren(...items.map((item) => el('li', '', item)));
}

function needle() {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', '#needle');
  svg.append(use);
  return svg;
}

function addMessage(role, content) {
  const item = el('article', `message ${role}`);
  const body = el('div', 'message-body');
  const meta = el('p', role === 'user' ? 'sr-only' : 'message-meta', role === 'user' ? 'Tú' : 'Brújula');
  body.append(meta, el('div', 'bubble', content));
  if (role !== 'user') {
    const icon = el('div', 'message-icon');
    icon.setAttribute('aria-hidden', 'true');
    icon.append(needle());
    item.append(icon);
  }
  item.append(body);
  $('messages').append(item);
  $('messages').scrollTop = $('messages').scrollHeight;
  return item;
}

function beginChat(profile) {
  state.profile = profile;
  $('loginError').textContent = '';
  $('messages').replaceChildren();
  fillProfile(profile);
  setView(true);
  addMessage('assistant', 'Soy Brújula, tu asistente de estudio. Puedo ayudarte a comprender temas, planear sesiones, practicar para un examen o resolver dudas de programación paso a paso. ¿Qué estás estudiando hoy?');
  $('chatInput').focus();
}

$('loginForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  $('loginError').textContent = '';
  const button = $('loginForm').querySelector('button');
  button.disabled = true;
  try {
    const result = await request('/api/login', { control: $('controlInput').value.trim() });
    state.token = result.token;
    sessionStorage.setItem('brujula_token', result.token);
    sessionStorage.setItem('brujula_profile', JSON.stringify(result.profile));
    $('controlInput').value = '';
    beginChat(result.profile);
  } catch (error) {
    $('loginError').textContent = error.message;
  } finally { button.disabled = false; }
});

$('logoutBtn').addEventListener('click', async () => {
  try { await request('/api/logout', {}, true); } catch (_) { /* Salir igualmente. */ }
  backToLogin();
});

async function sendMessage(value) {
  const message = value.trim();
  if (!message || state.busy) return;
  state.busy = true;
  $('sendBtn').disabled = true;
  $('suggestions').classList.add('hidden');
  $('chatInput').value = '';
  growInput();
  addMessage('user', message);
  const waiting = addMessage('assistant', 'Preparando tu respuesta');
  waiting.querySelector('.bubble').classList.add('pending');
  try {
    const result = await request('/api/chat', { message }, true);
    const bubble = waiting.querySelector('.bubble');
    bubble.classList.remove('pending');
    bubble.textContent = result.answer;
    if (result.contactos?.length) bubble.before(contactsBlock(result.contactos)); // en crisis, antes del texto
    if (result.plan?.sesiones?.length) bubble.after(planBlock(result.plan));
  } catch (error) {
    if (error.status === 401) { backToLogin('Tu sesión terminó. Vuelve a ingresar.'); return; }
    const bubble = waiting.querySelector('.bubble');
    bubble.classList.remove('pending');
    bubble.textContent = error.message; // incluye el 429 como mensaje del asistente
  } finally {
    state.busy = false;
    $('sendBtn').disabled = false;
    if (state.token) $('chatInput').focus();
    $('messages').scrollTop = $('messages').scrollHeight;
  }
}

$('chatForm').addEventListener('submit', (event) => { event.preventDefault(); sendMessage($('chatInput').value); });
$('chatInput').addEventListener('keydown', (event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(event.target.value); } });
document.querySelectorAll('[data-prompt]').forEach((button) => button.addEventListener('click', () => sendMessage(button.dataset.prompt)));

function growInput() {
  const input = $('chatInput');
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
}
$('chatInput').addEventListener('input', growInput);
$('profileBtn').addEventListener('click', () => toggleProfile(true));
$('profileClose').addEventListener('click', () => toggleProfile(false));
$('sheetBackdrop').addEventListener('click', () => toggleProfile(false));
document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && $('chatView').classList.contains('sheet-open')) toggleProfile(false); });

fetch('/api/status').then((r) => r.json()).then((data) => {
  $('modeBadge').textContent = data.modo === 'api' ? data.modelo.replace(/^claude-(\w)(\w*)-(\d+)-(\d+)$/, (_, a, b, x, y) => `${a.toUpperCase()}${b} ${x}.${y}`) : 'Demostración';
}).catch(() => { $('modeBadge').textContent = 'Sin conexión'; });
if (state.token) {
  try { beginChat(JSON.parse(sessionStorage.getItem('brujula_profile'))); }
  catch (_) { state.token = null; sessionStorage.clear(); }
}
if (!state.token) setView(false);
