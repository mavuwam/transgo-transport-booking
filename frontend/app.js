/* TransGo — Frontend Mockup (no backend) */

function switchRole(role) {
  document.querySelectorAll('.pill').forEach(b => b.classList.remove('active'));
  document.querySelector(`.pill[data-role="${role}"]`).classList.add('active');
  // Hide all apps
  document.querySelectorAll('.phone, .admin-layout').forEach(v => v.classList.remove('active'));
  const el = document.getElementById('app-' + role);
  if (el) el.classList.add('active');
}

function show(hideId, showId) {
  const h = document.getElementById(hideId);
  const s = document.getElementById(showId);
  if (h) h.classList.add('gone');
  if (s) s.classList.remove('gone');
}

function cTab(name, btn) {
  document.querySelectorAll('#app-customer .tab').forEach(t => t.classList.remove('active'));
  const tab = document.getElementById('ct-' + name);
  if (tab) tab.classList.add('active');
  document.querySelectorAll('#app-customer .bar .bi').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
}

function dTab(name, btn) {
  document.querySelectorAll('#app-driver .tab').forEach(t => t.classList.remove('active'));
  const tab = document.getElementById('dt-' + name);
  if (tab) tab.classList.add('active');
  document.querySelectorAll('#app-driver .bar .bi').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
}

function adminTab(name) {
  document.querySelectorAll('.admin-panel').forEach(p => p.classList.remove('active'));
  const panel = document.getElementById('admin-tab-' + name);
  if (panel) panel.classList.add('active');
  document.querySelectorAll('.sidebar-item').forEach(b => b.classList.remove('active'));
  if (event && event.currentTarget) event.currentTarget.classList.add('active');
}

function pickCar(el, price) {
  el.parentElement.querySelectorAll('.car-opt').forEach(c => c.classList.remove('on'));
  el.classList.add('on');
  const btn = document.getElementById('book-btn');
  if (btn) btn.textContent = 'Confirm — $' + price;
  const mf = document.getElementById('modal-fare');
  if (mf) mf.textContent = '$' + price;
}

function pickSz(el) {
  el.parentElement.querySelectorAll('.sz').forEach(c => c.classList.remove('on'));
  el.classList.add('on');
}

function setStar(n) {
  document.querySelectorAll('#stars .s').forEach((s, i) => {
    s.classList.toggle('on', i < n);
  });
}

function toggleModal(id) {
  const m = document.getElementById(id);
  if (m) m.classList.toggle('gone');
}

// Tag toggle
document.addEventListener('click', function(e) {
  if (e.target.classList.contains('tag')) {
    e.target.classList.toggle('on');
  }
});
