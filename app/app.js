const $ = (id) => document.getElementById(id);
const state = { token: sessionStorage.getItem('brujula_token'), profile: null, history: [], busy: false };

async function request(path, data, authorized = false) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(authorized ? { Authorization: `Bearer ${state.token}` } : {}) },
    body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'No se pudo completar la solicitud.');
  return result;
}

function setView(loggedIn) {
  $('loginView').classList.toggle('hidden', loggedIn);
  $('chatView').classList.toggle('hidden', !loggedIn);
  $('logoutBtn').classList.toggle('hidden', !loggedIn);
}

function fillProfile(profile) {
  $('profileItems').replaceChildren();
  const items = [profile.semestre, ...profile.habitos.slice(0, 3), ...profile.preferencias.slice(0, 2), ...profile.recursos.slice(0, 1)];
  for (const item of items) {
    const row = document.createElement('div');
    row.className = 'profile-item';
    const icon = document.createElement('span'); icon.textContent = '✦';
    const label = document.createElement('div'); label.textContent = item;
    row.append(icon, label);
    $('profileItems').append(row);
  }
}

function addMessage(role, content) {
  const item = document.createElement('article');
  item.className = `message ${role}`;
  const icon = document.createElement('div');
  icon.className = 'message-icon';
  icon.setAttribute('aria-hidden', 'true');
  icon.textContent = role === 'user' ? 'T' : '✳';
  const body = document.createElement('div');
  const meta = document.createElement('p');
  meta.className = 'message-meta';
  meta.textContent = role === 'user' ? 'Tú' : 'Brújula';
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = content;
  body.append(meta, bubble);
  item.append(icon, body);
  $('messages').append(item);
  $('messages').scrollTop = $('messages').scrollHeight;
  return item;
}

function beginChat(profile) {
  state.profile = profile;
  state.history = [];
  $('messages').replaceChildren();
  fillProfile(profile);
  setView(true);
  addMessage('assistant', '¡Hola! Soy Brújula, tu asistente de estudio. Puedo ayudarte a comprender temas, planear sesiones, practicar para un examen o resolver dudas de programación paso a paso. ¿Qué estás estudiando hoy?');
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
  state.token = null;
  state.profile = null;
  state.history = [];
  sessionStorage.removeItem('brujula_token');
  sessionStorage.removeItem('brujula_profile');
  setView(false);
  $('controlInput').focus();
});

async function sendMessage(value) {
  const message = value.trim();
  if (!message || state.busy) return;
  state.busy = true;
  $('sendBtn').disabled = true;
  $('suggestions').classList.add('hidden');
  $('chatInput').value = '';
  addMessage('user', message);
  const waiting = addMessage('assistant', 'Estoy preparando una respuesta…');
  try {
    const result = await request('/api/chat', { message, history: state.history }, true);
    waiting.querySelector('.bubble').textContent = result.answer;
    state.history.push({ role: 'user', content: message }, { role: 'assistant', content: result.answer });
  } catch (error) {
    waiting.querySelector('.bubble').textContent = error.message;
  } finally {
    state.busy = false;
    $('sendBtn').disabled = false;
    $('chatInput').focus();
    $('messages').scrollTop = $('messages').scrollHeight;
  }
}

$('chatForm').addEventListener('submit', (event) => { event.preventDefault(); sendMessage($('chatInput').value); });
$('chatInput').addEventListener('keydown', (event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage(event.target.value); } });
document.querySelectorAll('[data-prompt]').forEach((button) => button.addEventListener('click', () => sendMessage(button.dataset.prompt)));

fetch('/api/status').then((r) => r.json()).then((data) => { $('modeBadge').textContent = data.mode; }).catch(() => { $('modeBadge').textContent = 'Sin conexión'; });
if (state.token) {
  try { beginChat(JSON.parse(sessionStorage.getItem('brujula_profile'))); }
  catch (_) { state.token = null; sessionStorage.clear(); }
}
if (!state.token) setView(false);
