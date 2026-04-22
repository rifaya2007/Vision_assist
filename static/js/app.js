/**
 * VisionAssist — Main Application Controller
 * Wires SocketIO, camera controls, UI updates, and settings.
 */

// ── State ────────────────────────────────────────────────────────
const state = {
  connected:   false,
  running:     false,
  voiceOn:     true,
  lastObjects: [],
  frameCount:  0,
  fpsTimer:    null,
  config: {
    model_size:  's',
    confidence:  0.45,
    cooldown:    2.0,
    max_objects: 3,
  },
};

// ── DOM refs ─────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

const el = {
  statusDot:      $('statusDot'),
  statusText:     $('statusText'),
  connectionBadge:$('connectionBadge'),
  fpsVal:         $('fpsVal'),
  modelVal:       $('modelVal'),
  objVal:         $('objVal'),
  startBtn:       $('startBtn'),
  stopBtn:        $('stopBtn'),
  describeBtn:    $('describeBtn'),
  videoFeed:      $('videoFeed'),
  cameraPlaceholder: $('cameraPlaceholder'),
  detectionList:  $('detectionList'),
  detectionBadge: $('detectionBadge'),
  emptyState:     $('emptyState'),
  logList:        $('logList'),
  clearLogBtn:    $('clearLogBtn'),
  totalAnn:       $('totalAnn'),
  totalObjects:   $('totalObjects'),
  topObjects:     $('topObjects'),
  settingsToggle: $('settingsToggle'),
  closeDrawer:    $('closeDrawer'),
  settingsDrawer: $('settingsDrawer'),
  drawerOverlay:  $('drawerOverlay'),
  voiceToggle:    $('voiceToggle'),
  voiceIcon:      $('voiceIcon'),
  // Settings inputs
  modelToggle:    $('modelToggle'),
  confSlider:     $('confSlider'),
  confVal:        $('confVal'),
  cooldownSlider: $('cooldownSlider'),
  cooldownVal:    $('cooldownVal'),
  maxObjSlider:   $('maxObjSlider'),
  maxObjVal:      $('maxObjVal'),
  rateSlider:     $('rateSlider'),
  rateVal:        $('rateVal'),
  volSlider:      $('volSlider'),
  volVal:         $('volVal'),
  voiceSelect:    $('voiceSelect'),
  applySettings:  $('applySettings'),
  toastContainer: $('toastContainer'),
};

// ── SocketIO ─────────────────────────────────────────────────────
const socket = io({ transports: ['websocket', 'polling'] });

socket.on('connect', () => {
  state.connected = true;
  setStatus('connected', 'Connected');
  toast('Connected to VisionAssist', 'success');
});

socket.on('disconnect', () => {
  state.connected = false;
  state.running = false;
  setStatus('error', 'Disconnected');
  toast('Disconnected from server', 'error');
  syncCameraButtons();
});

socket.on('status', data => {
  const type = data.type || 'info';
  toast(data.message, type);
  if (data.message && data.message.toLowerCase().includes('loading')) {
    setStatus('connecting', data.message);
  }
});

socket.on('config_update', cfg => {
  Object.assign(state.config, cfg);
  syncSettingsUI();
});

socket.on('detections', data => {
  state.frameCount++;
  const objects   = data.objects  || [];
  const messages  = data.messages || [];
  const stats     = data.stats    || {};

  updateDetectionPanel(objects);
  updateStatsPanel(stats);

  // Speak messages
  messages.forEach(m => {
    if (state.voiceOn) {
      window.speechEngine.speak(m.text, m.priority);
    }
    addLogItem(m.text, m.priority);
  });
});

socket.on('clear', data => {
  updateDetectionPanel([]);
  if (state.voiceOn && data.message) {
    window.speechEngine.speak(data.message, 9);
  }
  addLogItem(data.message, 9);
});

socket.on('error', data => {
  toast(data.message, 'error');
  state.running = false;
  syncCameraButtons();
});

// ── FPS counter ───────────────────────────────────────────────────
function startFPS() {
  state.frameCount = 0;
  clearInterval(state.fpsTimer);
  state.fpsTimer = setInterval(() => {
    el.fpsVal.textContent = state.frameCount;
    state.frameCount = 0;
  }, 1000);
}
function stopFPS() {
  clearInterval(state.fpsTimer);
  el.fpsVal.textContent = '--';
}

// ── Camera controls ───────────────────────────────────────────────
el.startBtn.addEventListener('click', async () => {
  try {
    const res = await fetch('/api/start', { method: 'POST' });
    const data = await res.json();
    if (data.status === 'started' || data.status === 'already_running') {
      state.running = true;
      el.videoFeed.src = '/video_feed?' + Date.now();
      el.videoFeed.classList.remove('hidden');
      el.cameraPlaceholder.classList.add('hidden');
      startFPS();
      syncCameraButtons();
      toast('Camera started', 'success');
      window.speechEngine.speak('Vision assist started', 5);
    }
  } catch (e) {
    toast('Failed to start camera', 'error');
  }
});

el.stopBtn.addEventListener('click', async () => {
  try {
    await fetch('/api/stop', { method: 'POST' });
  } catch (_) {}
  state.running = false;
  el.videoFeed.src = '';
  el.videoFeed.classList.add('hidden');
  el.cameraPlaceholder.classList.remove('hidden');
  stopFPS();
  syncCameraButtons();
  clearDetections();
  window.speechEngine.cancel();
  toast('Camera stopped', 'info');
});

// ── Describe scene ────────────────────────────────────────────────
el.describeBtn.addEventListener('click', () => {
  if (state.lastObjects.length === 0) {
    window.speechEngine.speak('No objects detected in the scene', 5);
    return;
  }
  const desc = state.lastObjects
    .map(o => `${o.label} ${o.distance} ${o.direction}`)
    .join('. ');
  window.speechEngine.speak('Scene: ' + desc, 1);
  toast('Describing scene…', 'info');
});

// ── Voice toggle ──────────────────────────────────────────────────
el.voiceToggle.addEventListener('click', () => {
  state.voiceOn = window.speechEngine.toggle();
  el.voiceToggle.classList.toggle('active', state.voiceOn);
  toast(state.voiceOn ? 'Voice ON' : 'Voice OFF', 'info');
});

// ── Settings drawer ───────────────────────────────────────────────
function openDrawer()  {
  el.settingsDrawer.classList.remove('hidden');
  el.drawerOverlay.classList.remove('hidden');
  setTimeout(() => el.settingsDrawer.classList.add('open'), 10);
}
function closeDrawer() {
  el.settingsDrawer.classList.remove('open');
  el.drawerOverlay.classList.add('hidden');
  setTimeout(() => el.settingsDrawer.classList.add('hidden'), 350);
}
el.settingsToggle.addEventListener('click', openDrawer);
el.closeDrawer.addEventListener('click', closeDrawer);
el.drawerOverlay.addEventListener('click', closeDrawer);

// Model buttons
el.modelToggle.querySelectorAll('.model-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    el.modelToggle.querySelectorAll('.model-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    state.config.model_size = btn.dataset.model;
    el.modelVal.textContent = 'v8' + btn.dataset.model;
  });
});

// Sliders
function wireSlider(slider, display, formatter) {
  slider.addEventListener('input', () => {
    display.textContent = formatter(parseFloat(slider.value));
  });
}
wireSlider(el.confSlider,     el.confVal,     v => v.toFixed(2));
wireSlider(el.cooldownSlider, el.cooldownVal, v => v.toFixed(1) + 's');
wireSlider(el.maxObjSlider,   el.maxObjVal,   v => Math.round(v));
wireSlider(el.rateSlider,     el.rateVal,     v => v.toFixed(1));
wireSlider(el.volSlider,      el.volVal,      v => Math.round(v * 100) + '%');

el.rateSlider.addEventListener('input', () => {
  window.speechEngine.setRate(parseFloat(el.rateSlider.value));
});
el.volSlider.addEventListener('input', () => {
  window.speechEngine.setVolume(parseFloat(el.volSlider.value));
});
el.voiceSelect.addEventListener('change', () => {
  window.speechEngine.setVoiceByIndex(parseInt(el.voiceSelect.value));
});

// Apply settings button
el.applySettings.addEventListener('click', async () => {
  const cfg = {
    model_size:  state.config.model_size,
    confidence:  parseFloat(el.confSlider.value),
    cooldown:    parseFloat(el.cooldownSlider.value),
    max_objects: parseInt(el.maxObjSlider.value),
  };
  try {
    await fetch('/api/config', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(cfg),
    });
    Object.assign(state.config, cfg);
    toast('Settings applied!', 'success');
    closeDrawer();
  } catch (e) {
    toast('Failed to apply settings', 'error');
  }
});

el.clearLogBtn.addEventListener('click', () => {
  el.logList.innerHTML = '<p class="log-empty">No announcements yet</p>';
});

// ── UI helpers ────────────────────────────────────────────────────
function setStatus(type, text) {
  el.statusDot.className = 'status-dot';
  if (type === 'connected') el.statusDot.classList.add('connected');
  if (type === 'error')     el.statusDot.classList.add('error');
  el.statusText.textContent = text;
}

function syncCameraButtons() {
  if (state.running) {
    el.startBtn.classList.add('hidden');
    el.stopBtn.classList.remove('hidden');
  } else {
    el.startBtn.classList.remove('hidden');
    el.stopBtn.classList.add('hidden');
  }
}

function syncSettingsUI() {
  const c = state.config;
  el.confSlider.value     = c.confidence;
  el.confVal.textContent  = c.confidence.toFixed(2);
  el.cooldownSlider.value = c.cooldown;
  el.cooldownVal.textContent = c.cooldown.toFixed(1) + 's';
  el.maxObjSlider.value   = c.max_objects;
  el.maxObjVal.textContent = c.max_objects;
  el.modelVal.textContent  = 'v8' + c.model_size;

  el.modelToggle.querySelectorAll('.model-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.model === c.model_size);
  });
}

// ── Detection panel ───────────────────────────────────────────────
const PRIORITY_COLORS = {
  1: '#ff3232', 2: '#ffa500', 3: '#ff00ff',
  4: '#00ffff', 5: '#00ff64', 6: '#b0b0b0',
};

function updateDetectionPanel(objects) {
  state.lastObjects = objects;
  el.detectionBadge.textContent = objects.length;
  el.objVal.textContent = objects.length;

  if (objects.length === 0) {
    el.detectionList.innerHTML = '';
    el.detectionList.appendChild(el.emptyState);
    el.emptyState.classList.remove('hidden');
    return;
  }

  el.emptyState.classList.add('hidden');
  el.detectionList.innerHTML = '';

  objects.forEach(obj => {
    const color = PRIORITY_COLORS[obj.priority] || '#b0b0b0';
    const isWarn = obj.priority <= 2;
    const card = document.createElement('div');
    card.className = 'detection-card';
    card.style.borderLeftColor = color;
    card.innerHTML = `
      <div class="det-row">
        <span class="det-label" style="color:${color}">${obj.label}</span>
        <span class="det-conf">${(obj.confidence * 100).toFixed(0)}%</span>
      </div>
      <div class="det-meta">
        <span class="det-tag dir">${obj.dir_short}</span>
        <span class="det-tag dist">${obj.distance}</span>
        ${isWarn ? '<span class="det-tag warn">⚠ PRIORITY</span>' : ''}
        <span class="det-tag">${obj.category}</span>
      </div>`;
    el.detectionList.appendChild(card);
  });
}

function clearDetections() {
  state.lastObjects = [];
  el.detectionBadge.textContent = '0';
  el.objVal.textContent = '0';
  el.detectionList.innerHTML = '';
  el.detectionList.appendChild(el.emptyState);
  el.emptyState.classList.remove('hidden');
}

// ── Log ───────────────────────────────────────────────────────────
let logEmpty = true;
function addLogItem(text, priority) {
  if (!text) return;
  if (logEmpty) { el.logList.innerHTML = ''; logEmpty = false; }

  const item = document.createElement('div');
  item.className = 'log-item';
  if (priority <= 2) item.classList.add('priority-high');
  else if (priority <= 4) item.classList.add('priority-med');

  const time = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  item.textContent = `${time}  ${text}`;
  el.logList.prepend(item);

  // Keep max 40 items
  while (el.logList.children.length > 40) {
    el.logList.removeChild(el.logList.lastChild);
  }
}

// ── Stats panel ───────────────────────────────────────────────────
function updateStatsPanel(stats) {
  el.totalAnn.textContent     = stats.total_announcements || 0;
  const counts = stats.session_counts || {};
  el.totalObjects.textContent = Object.keys(counts).length;

  const top = stats.top_objects || [];
  if (top.length === 0) {
    el.topObjects.innerHTML = '<p class="log-empty">No data yet</p>';
    return;
  }
  const maxCount = top[0][1] || 1;
  el.topObjects.innerHTML = top.map(([name, count]) => `
    <div class="top-obj-row">
      <span class="top-obj-name">${name}</span>
      <div class="top-obj-bar-wrap">
        <div class="top-obj-bar" style="width:${Math.round((count/maxCount)*100)}%"></div>
      </div>
      <span class="top-obj-count">${count}</span>
    </div>`
  ).join('');
}

// ── Toast ─────────────────────────────────────────────────────────
function toast(msg, type = 'info') {
  const t = document.createElement('div');
  t.className = `toast ${type}`;
  t.textContent = msg;
  el.toastContainer.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}

// ── Init ──────────────────────────────────────────────────────────
(async function init() {
  try {
    const res  = await fetch('/api/config');
    const cfg  = await res.json();
    Object.assign(state.config, cfg);
    syncSettingsUI();
  } catch (_) {}

  // Check if camera was already running
  try {
    const r = await fetch('/api/camera_status');
    const d = await r.json();
    if (d.running) {
      state.running = true;
      el.videoFeed.src = '/video_feed?' + Date.now();
      el.videoFeed.classList.remove('hidden');
      el.cameraPlaceholder.classList.add('hidden');
      startFPS();
      syncCameraButtons();
    }
  } catch (_) {}
})();
