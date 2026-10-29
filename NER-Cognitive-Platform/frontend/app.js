/* ===== helpers ===== */
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
let _gen = 0;  // bumped whenever a new game/assessment starts; waits from an older run then stop quietly
const sleep = ms => { const g = _gen; return new Promise((r, j) => setTimeout(() => g === _gen ? r() : j(new Error('cancelled')), ms)); };
const shuffle = a => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0; [a[i], a[j]] = [a[j], a[i]]; } return a; };
const pick = (a, n) => shuffle(a).slice(0, n);
const mean = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0;

if (location.protocol === 'file:') document.body.innerHTML = `<div style="max-width:640px;margin:60px auto;font:20px system-ui;padding:20px"><h2>⚠️ Open through the server</h2><p>index.html cannot be opened by double-click. Start the backend (<code>run.bat</code>) and open <b>http://localhost:5000</b> in the browser.</p></div>`;
let _toastTimer = null;
function toast(m, persist) {
  console.warn('[MemCare+]', m);
  const t = $('#banner'); t.hidden = false; t.style.background = '#fecaca'; t.style.cursor = 'pointer';
  t.innerHTML = ''; t.append(document.createTextNode(m + '  '));
  const x = document.createElement('span'); x.textContent = '✕ dismiss'; x.style.textDecoration = 'underline'; x.style.marginLeft = '8px';
  t.appendChild(x);
  t.onclick = () => { t.hidden = true; t.style.background = ''; clearTimeout(_toastTimer); };
  clearTimeout(_toastTimer);
  if (!persist) _toastTimer = setTimeout(() => { t.hidden = true; t.style.background = ''; }, 12000);
}
async function api(p, body, method) {
  try { return await api0(p, body, method); }
  catch (e) { toast('Cannot reach the backend. Is the server window still running?'); throw e; }
}
async function api0(p, body, method) {
  const headers = {};
  if (body !== undefined || method) headers['Content-Type'] = 'application/json';
  if (localStorage.authToken) headers['Authorization'] = 'Bearer ' + localStorage.authToken;
  const o = { headers, ...(body !== undefined || method ? { method: method || 'POST', body: body !== undefined ? JSON.stringify(body) : undefined } : {}) };
  const apiBase = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '/api' : 'https://dimentiaplatform.onrender.com/api';
  const r = await fetch(apiBase + p, o); const j = await r.json();
  if (!r.ok) { toast(j.error || 'Request failed'); throw new Error(j.error); }
  return j;
}

/* ===== All-India states ===== */
const STATES = ["Andaman & Nicobar", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh", "Chhatisgarh",
  "Dadra & Nagar Haveli", "Daman & Diu", "Delhi", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu & Kashmir",
  "Jharkhand", "Karnataka", "Kerala", "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
  "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
  "Uttar Pradesh", "Uttarakhand", "West Bengal"];

/* ===== i18n ===== */
const T = {
  en: { tagline: 'For a Brighter Tomorrow', home: 'Home', assess: 'Assessment', games: 'Cognitive Games', support: 'Memory Assistant', progress: 'Progress', reports: 'Reports', resources: 'Resources', about: 'About', data: 'Data & Model', whoSub: 'Take care, stay active!', overview: 'Your Cognitive Health Overview', recent: 'Recent Activity', sideTitle: 'Healthy Minds, Happier Lives' },
  hi: { tagline: 'एक बेहतर कल के लिए', home: 'होम', assess: 'आकलन', games: 'दिमागी खेल', support: 'मेमोरी सहायक', progress: 'प्रगति', reports: 'रिपोर्ट', resources: 'संसाधन', about: 'परिचय', data: 'डेटा और मॉडल', whoSub: 'ख्याल रखें, सक्रिय रहें!', overview: 'आपका संज्ञानात्मक स्वास्थ्य विवरण', recent: 'हाल की गतिविधि', sideTitle: 'स्वस्थ मन, खुशहाल जीवन' },
  as: { tagline: 'এক উজ্জ্বল অহাৰ বাবে', home: 'ঘৰ', assess: 'মূল্যায়ন', games: 'জ্ঞানমূলক খেল', support: 'স্মৃতি সহায়ক', progress: 'অগ্ৰগতি', reports: 'প্ৰতিবেদন', resources: 'সম্পদ', about: 'বিষয়ে', data: 'তথ্য আৰু মডেল', whoSub: 'যত্ন লওক, সক্ৰিয় থাকক!', overview: 'আপোনাৰ জ্ঞানমূলক স্বাস্থ্যৰ বিৱৰণ', recent: 'শেহতীয়া কাৰ্যকলাপ', sideTitle: 'সুস্থ মন, সুখী জীৱন' }
};
const VOICE = { en: 'en-IN', hi: 'hi-IN', as: 'as-IN' };
let lang = localStorage.lang || 'en';
function applyLang() {
  $$('[data-i18n]').forEach(e => e.textContent = T[lang][e.dataset.i18n]);
  $('#lang').value = lang; document.documentElement.lang = lang;
}
$('#lang').onchange = e => { lang = localStorage.lang = e.target.value; applyLang(); renderHome(); };
function speak(t) {
  if (!window.speechSynthesis) return;
  speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(t); u.lang = VOICE[lang]; u.rate = .85; speechSynthesis.speak(u);
}

/* ===== state + tabs ===== */
let user = null, rec = null;
function show(tab) {
  $$('section').forEach(s => s.classList.toggle('on', s.id === tab));
  $$('#nav button').forEach(b => b.classList.toggle('on', b.dataset.tab === tab));
  window.scrollTo(0, 0);
  ({ home: renderHome, games: renderGames, support: renderSupport, care: renderDash, data: renderData, progress: renderProgress, resources: renderResources, about: renderAbout })[tab]?.();
}
window.show = show;
$$('#nav button').forEach(b => b.onclick = () => show(b.dataset.tab));
$('#who').onclick = () => show('home');
$('#bell').onclick = () => show('support');

/* ===== Home ===== */
const TIPS = [
  "Stay socially active. Conversations and social interactions help keep your brain healthy.",
  "Keep learning something new — a recipe, a route, a few words in another language.",
  "Regular sleep helps memory consolidate. Try to keep a steady bedtime.",
  "A short daily walk supports blood flow to the brain as much as it does the body.",
  "Write things down. Lists and notes reduce the load on working memory.",
  "Keep a consistent daily routine — it reduces confusion and builds helpful habits."
];
function tipOfDay() { return TIPS[new Date().getDate() % TIPS.length]; }

async function renderHome() {
  if (!user) {
    $('#whoName').textContent = 'Guest'; $('#whoAvatar').textContent = '🙂';
    $('#heroCard').innerHTML = `<div class="htxt"><h1>Stronger Memories,<br>Brighter Days</h1>
      <p>Cognitive assessment, engaging games and smart assistance for a healthier tomorrow — for every state in India.</p>
      <div class="row"><input id="uName" placeholder="Name"><input id="uAge" type="number" placeholder="Age" value="68" style="max-width:100px"></div>
      <div class="row"><select id="uReg">${STATES.map(s => `<option ${s === 'Assam' ? 'selected' : ''}>${s}</option>`).join('')}</select></div>
      <button class="big" id="uGo">Create My Profile →</button>${localStorage.authRole === 'admin' ? '<button id="accountSettings" style="background:#475569;border-color:#475569;margin-left:8px">Account Settings</button>' : ''}<button id="logoutBtn" style="background:#64748b;border-color:#64748b;margin-left:8px">Log out</button></div>
      <div class="hillus">🧓👵<div class="bubble">A healthier mind for a happier you!</div></div>`;
    if ($('#accountSettings')) $('#accountSettings').onclick = openAccountSettings; $('#logoutBtn').onclick = logoutAccount;
    $('#uGo').onclick = async () => {
      const btn = $('#uGo'); const name = $('#uName').value.trim();
      let err = $('#uErr'); if (!err) { err = document.createElement('p'); err.id = 'uErr'; err.style.color = '#dc2626'; err.style.fontWeight = '700'; btn.insertAdjacentElement('afterend', err); }
      err.textContent = '';
      if (!name) { err.textContent = '⚠️ Please enter a name.'; return; }
      const age = +$('#uAge').value;
      if (!age || age < 1 || age > 120) { err.textContent = '⚠️ Please enter a valid age.'; return; }
      btn.disabled = true; btn.textContent = 'Saving…';
      try {
        user = await api('/users', { name, age, region: $('#uReg').value, language: lang });
        localStorage.uid = user.id; renderHome();
      } catch (e) {
        btn.disabled = false; btn.textContent = 'Get Started →';
        err.textContent = '⚠️ Could not save your profile. The server may be closed, or the project folder may be inside OneDrive/Dropbox — try moving it to Desktop and restart run.bat.';
        toast('Profile save failed: ' + (e.message || 'unknown error'), true);
      }
    };
    $('#featureGrid').innerHTML = ''; $('#overviewBody').innerHTML = '<p>Create a profile to see your overview.</p>';
    $('#activityList').innerHTML = ''; renderRail(); renderUserMgr(); return;
  }
  $('#whoName').textContent = user.name; $('#whoAvatar').textContent = '🙂';
  $('#heroCard').innerHTML = `<div class="htxt"><h1>Welcome back,<br>${user.name}!</h1>
    <p>${user.baseline == null ? "Let's start with your baseline assessment." : `Your cognitive level: <b>${user.level}</b>. Keep up the daily games!`}</p>
    <button class="big" id="uGo">${user.baseline == null ? 'Start Assessment →' : "Play Today's Games →"}</button>
    ${localStorage.authRole === 'admin' ? '<button id="uOut" style="background:#64748b;border-color:#64748b;margin-left:8px">+ Add new profile</button><button id="accountSettings" style="background:#475569;border-color:#475569;margin-left:8px">Account Settings</button>' : ''}<button id="logoutBtn" style="background:#64748b;border-color:#64748b;margin-left:8px">Log out</button></div>
    <div class="hillus">🧓👵<div class="bubble">A healthier mind for a happier you!</div></div>`;
  $('#uGo').onclick = () => show(user.baseline == null ? 'assess' : 'games');
  // Adding a new user does NOT delete anyone: every saved user stays in the list below and can be opened again.
  if ($('#uOut')) $('#uOut').onclick = () => { localStorage.removeItem('uid'); user = null; renderHome(); };
  $('#logoutBtn').onclick = logoutAccount;
  if ($('#accountSettings')) $('#accountSettings').onclick = openAccountSettings;

  $('#featureGrid').innerHTML = [
    ['assess', '📋', 'var(--pri-l)', 'Cognitive Assessment', 'Check your cognitive health with simple assessments.', 'Start Assessment', 'var(--pri)'],
    ['games', '🎮', 'var(--good-l)', 'Cognitive Games', 'Fun and engaging games to boost memory and focus.', 'Play Games', 'var(--good)'],
    ['support', '🔔', 'var(--purple-l)', 'Memory Assistant', 'Set reminders and get personalized memory support.', 'Set Reminder', 'var(--purple)'],
    ['progress', '📈', 'var(--orange-l)', 'Track Progress', 'Visualize your improvements over time.', 'View Progress', 'var(--orange)']
  ].map(([tab, ic, bg, t, d, cta, col]) => `<div class="feature"><div class="ic" style="background:${bg}">${ic}</div><h3>${t}</h3><p>${d}</p><a onclick="show('${tab}')" style="color:${col}">${cta} →</a></div>`).join('');

  renderUserMgr();
  rec = await api('/recommend?user_id=' + user.id);
  const d = await api('/dashboard?user_id=' + user.id);
  const b = user.baseline;
  const pct = b != null ? Math.round(b) : null;
  const subs = subScores(user);
  $('#overviewBody').innerHTML = `<div class="donutWrap">
    <div class="donut" style="background:conic-gradient(var(--pri) ${(pct || 0) * 3.6}deg, #eef1f6 0deg)"><b>${pct != null ? pct + '%' : '—'}<small>Last assessment</small></b></div>
    <div class="subscores">${subs ? [['Memory', subs.memory, 'var(--pri)', '🧠'], ['Attention', subs.attention, 'var(--good)', '👁'], ['Problem Solving', subs.pattern, 'var(--purple)', '🧩'], ['Reaction Speed', subs.reaction, 'var(--orange)', '⚡']]
      .map(([l, v, c, ic]) => `<div class="subrow"><span class="dot" style="background:${c}22;color:${c}">${ic}</span><span class="lbl">${l}</span><div class="bar"><div style="width:${Math.round(v * 100)}%;background:${c}"></div></div><span class="pct">${Math.round(v * 100)}%</span></div>`).join('')
      : '<p style="color:var(--sub)">Complete the Assessment tab to see your breakdown.</p>'}</div></div>`;

  $('#activityList').innerHTML = (d.recent || []).length ? d.recent.map(s => {
    const dt = new Date(s.ts), today = new Date().toDateString() === dt.toDateString();
    const when = (today ? 'Today, ' : dt.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) + ', ') + dt.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
    return `<li><span class="ic">${GAME_INFO[s.game]?.name.slice(0, 2) || '🎮'}</span><div class="txt"><b>${GAME_INFO[s.game]?.name.replace(/^\S+\s/, '') || s.game}</b><small>${when}</small></div><span class="badge ${s.accuracy >= .6 ? 'good' : 'warn'}">${s.completed ? `Score: ${Math.round(s.accuracy * 100)}%` : 'Incomplete'}</span></li>`;
  }).join('') : '<li style="color:var(--sub)">No activity yet — play a game to get started.</li>';
  renderRail();
}

async function renderUserMgr() {
  const box = $('#userMgr'); const us = await api('/users');
  const isAdminAccount = localStorage.authRole === 'admin';
  const accounts = isAdminAccount ? await api('/admin/accounts') : [];
  const collection = isAdminAccount ? await api('/admin/data-collection') : null;
  box.innerHTML = `<h2>👥 ${isAdminAccount ? 'All profiles (Admin)' : 'My profile'}</h2>
    <p style="color:var(--sub);margin-top:0">${isAdminAccount ? `Total registered profiles: <b>${us.length}</b>.` : (us.length ? 'This is your profile. Only you and the Admin can access it.' : 'No profile yet. Create your profile above.')}</p>
    ${isAdminAccount && collection ? `<div class="kv" style="margin:12px 0"><div><b>${collection.account_count}</b>Accounts</div><div><b>${collection.profile_count}</b>Profiles</div><div><b>${collection.session_count}</b>Real game sessions</div><div><b>${collection.users_with_sessions}</b>Users with sessions</div><div><b>${collection.readiness?.eligible_users ?? 0}/20</b>Users with 6+ sessions</div><div><b>${collection.readiness?.sequence_count ?? 0}</b>Sequences</div></div><p><small>${collection.readiness?.ready ? 'Real-session data currently meets the configured LSTM/GRU readiness gates.' : (collection.readiness?.reasons || ['Collect more real game sessions before training.']).join(' ')}</small></p><button id="trainingCsv" style="background:#0f766e;border-color:#0f766e;margin-bottom:12px">⬇ Download research game-session CSV</button>` : ''}
    ${us.map(u => `<div class="urow ${user && user.id === u.id ? 'cur' : ''}">
      <div><b>${u.name}</b> ${user && user.id === u.id ? '<span class="badge good">active</span>' : ''}<br>
        <small>Age ${u.age} · ${u.region} · ${u.sessions} games played · ${u.baseline == null ? 'no assessment yet' : 'baseline ' + Math.round(u.baseline) + '/100'}${isAdminAccount ? ' · Owner: ' + (accounts.find(a => a.id === u.account_id)?.username || 'Unassigned') : ''}</small></div>
      ${isAdminAccount ? `<label style="display:flex;align-items:center;gap:6px;font-size:12px">Assign owner <select data-owner="${u.id}" style="max-width:150px"><option value="">Unassigned</option>${accounts.map(a => `<option value="${a.id}" ${Number(u.account_id) === a.id ? 'selected' : ''}>${a.username} (${a.role})</option>`).join('')}</select></label>` : ''}
      <div class="uact">
        ${user && user.id === u.id ? '' : `<button data-act="open" data-id="${u.id}">Open</button>`}
        ${isAdminAccount || (user && user.id === u.id) ? `<button data-act="clear" data-id="${u.id}" style="background:#f59e0b;border-color:#f59e0b">Clear data</button><button data-act="del" data-id="${u.id}" style="background:#dc2626;border-color:#dc2626">Delete</button>` : ''}
      </div></div>`).join('')}
    ${isAdminAccount ? `<div class="row" style="margin-top:12px"><button id="bkDown" style="background:#64748b;border-color:#64748b">⬇ Download backup (all users)</button><button id="bkUp" style="background:#64748b;border-color:#64748b">⬆ Restore from backup</button><input type="file" id="bkFile" accept=".json" hidden></div>` : ''}`;
  box.querySelectorAll('[data-owner]').forEach(sel => sel.onchange = async () => { try { await api(`/admin/profiles/${sel.dataset.owner}/owner`, {account_id: sel.value || null}, 'PUT'); toast('Profile owner updated.'); renderHome(); } catch(e) { toast(e.message || 'Could not assign profile owner.'); } });
  box.querySelectorAll('[data-act]').forEach(b => b.onclick = async () => {
    const id = +b.dataset.id, u = us.find(x => x.id === id);
    if (b.dataset.act === 'open') { user = await api('/users/' + id); localStorage.uid = id; renderHome(); }
    if (b.dataset.act === 'clear' && confirm(`Clear all games, reminders, photos and the assessment of ${u.name}? The user itself is kept.`)) {
      const r = await api(`/users/${id}/clear`, {}); if (user && user.id === id) user = r; renderHome();
    }
    if (b.dataset.act === 'del' && confirm(`Delete ${u.name} and all of their data? This cannot be undone.`)) {
      await api('/users/' + id, undefined, 'DELETE');
      if (user && user.id === id) { user = null; localStorage.removeItem('uid'); }
      renderHome();
    }
  });
  if (isAdminAccount) {
  $('#trainingCsv').onclick = async () => { try { const base = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '/api' : 'https://dimentiaplatform.onrender.com/api'; const r = await fetch(base + '/admin/training-sessions.csv', {headers:{'Authorization':'Bearer '+localStorage.authToken}}); if (!r.ok) { const j = await r.json().catch(()=>({})); throw new Error(j.error || 'Training dataset download failed'); } const blob = await r.blob(); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'research_game_sessions.csv'; a.click(); URL.revokeObjectURL(a.href); } catch(e) { toast(e.message || 'Training dataset download failed'); } };
  $('#bkDown').onclick = async () => { try { const base = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '/api' : 'https://dimentiaplatform.onrender.com/api'; const r = await fetch(base + '/export', {headers:{'Authorization':'Bearer '+localStorage.authToken}}); if (!r.ok) throw new Error('Backup download failed'); const blob = await r.blob(); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'memcare_backup.json'; a.click(); URL.revokeObjectURL(a.href); } catch(e) { toast(e.message || 'Backup download failed'); } };
  $('#bkUp').onclick = () => $('#bkFile').click();
  $('#bkFile').onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    try { const r = await api('/import', JSON.parse(await f.text())); toast(`Restored ${r.imported.users} user(s) and ${r.imported.sessions} game sessions.`); renderHome(); }
    catch (err) { toast('That file could not be restored.'); }
  };
  }
}

function subScores(u) {  // saved in the database; old browser copy used only as a fallback
  try {
    if (u.subscores) { const p = JSON.parse(u.subscores); return { memory: p.recall, attention: p.attention, reaction: p.reaction, pattern: p.pattern }; }
    return JSON.parse(localStorage['cog' + u.id] || 'null');
  } catch (e) { return null; }
}

function renderRail() {
  $('#quoteCard').innerHTML = `<div class="q">❝</div><p>Small steps today,<br>a sharper tomorrow.</p>`;
  $('#tipCard').innerHTML = `<h3>💡 Today's Tip</h3><p style="font-size:.9rem;color:#7c2d12">${tipOfDay()}</p>`;
  $('#quickCard').innerHTML = `<h2>⚙ Quick Actions</h2>
    <div class="qa" onclick="show('assess')">📋 Take Assessment <span>›</span></div>
    <div class="qa" onclick="show('games')">🎮 Play Memory Game <span>›</span></div>
    <div class="qa" onclick="show('support')">🔔 Set a Reminder <span>›</span></div>
    <div class="qa" onclick="show('care')">📄 View Progress Report <span>›</span></div>`;
  const num = (user && user.emergency) || '';
  $('#emergencyCard').innerHTML = `<h3>📞 Emergency Contact</h3><p style="font-size:.88rem;color:#7f1d1d">Need help? Contact a family member or caregiver.</p>
    <input id="emNum" placeholder="${user ? 'Caregiver phone number' : 'Create a profile first'}" value="${num}" ${user ? '' : 'disabled'} style="width:100%;margin-top:8px">
    <button id="emCall">Call Now</button>`;
  $('#emNum').onchange = async e => { if (!user) return; user = await api('/users/' + user.id, { emergency: e.target.value.trim() }, 'PUT'); };
  $('#emCall').onclick = () => { const n = $('#emNum').value.trim(); if (!n) return alert('Enter a phone number first'); location.href = 'tel:' + n; };
}

/* ===== game engine (unchanged mechanics) ===== */
const EMOJI = ['🍎', '🐶', '🚗', '🌳', '🏠', '⭐', '🐱', '🍌', '🌸', '⚽', '🎈', '🚲', '☂️', '🎵', '🍞', '🐟', '🔔', '🍇', '🌙', '☕'];
const ENAME = ['Apple', 'Dog', 'Car', 'Tree', 'House', 'Star', 'Cat', 'Banana', 'Flower', 'Ball', 'Balloon', 'Bicycle', 'Umbrella', 'Music', 'Bread', 'Fish', 'Bell', 'Grapes', 'Moon', 'Tea'];
const WORDS = ['River', 'Table', 'Mango', 'Cloud', 'Book', 'Chair', 'Bridge', 'Rice', 'Lamp', 'Tiger', 'Bamboo', 'Tea', 'Hill', 'Drum', 'Boat', 'Shoe', 'Clock', 'Bird', 'Stone', 'Milk'];
const SHAPES = ['🔺', '🟦', '🔴', '⭐', '🟩', '🟡'];
const GAME_INFO = {
  matching: { name: '🃏 Memory Matching', fn: g_matching }, sequence: { name: '🔢 Sequence Memory', fn: g_sequence },
  recall: { name: '🖼 Picture Recall', fn: d => recallGame('pic', d) }, object: { name: '🍎 Object Recognition', fn: g_object },
  pattern: { name: '🔷 Pattern Recognition', fn: g_pattern }, word: { name: '🔤 Word Memory', fn: d => recallGame('word', d) },
  stroop: { name: '🎨 Stroop Colours', fn: g_stroop }, nback: { name: '🔁 N-back', fn: g_nback },
  trail: { name: '🔗 Trail Making', fn: g_trail }, hanoi: { name: '🗼 Tower of Hanoi', fn: g_hanoi },
  digitback: { name: '🔙 Digit Span Backward', fn: g_digitback }
};
const D = { easy: 0, medium: 1, hard: 2 };
let stage = $('#stageG');
const setStage = h => stage.innerHTML = h;
// find elements inside whichever card is running (games use #stageG, the assessment uses #stageA)
const S = sel => [...stage.querySelectorAll(sel)];
const R = (c, w, rts, att) => ({ correct: c, wrong: w, rts, attempts: att ?? c + w, completed: 1 });

async function g_matching(d) {
  const p = [3, 6, 8][d], cols = p === 3 ? 'c3' : 'c4';
  const cards = shuffle(pick(EMOJI, p).flatMap(x => [x, x])); let open = [], matched = 0, wrong = 0, moves = 0, lock = false; const t0 = performance.now();
  setStage(`<h2>Find the matching pairs</h2><div class="grid ${cols}">${cards.map((c, i) => `<button class="tile back" data-i="${i}">${c}</button>`).join('')}</div>`);
  const btn = S('.tile');
  return new Promise(res => btn.forEach(b => b.onclick = async () => {
    if (lock || b.classList.contains('good') || open.includes(b)) return;
    b.classList.remove('back'); open.push(b);
    if (open.length === 2) {
      lock = true; moves++;
      if (open[0].textContent === open[1].textContent) { open.forEach(x => x.classList.add('good')); matched++; }
      else { wrong++; await sleep(900); open.forEach(x => x.classList.add('back')); }
      open = []; lock = false;
      if (matched === p) res(R(p, wrong, [(performance.now() - t0) / p], moves));
    }
  }));
}

async function g_sequence(d, rounds = 3) {
  const cols = ['#ef4444', '#3b82f6', '#22c55e', '#eab308']; let c = 0, w = 0; const rts = [];
  for (let r = 0; r < rounds; r++) {
    const len = [3, 4, 5][d] + r, seq = Array.from({ length: len }, () => Math.random() * 4 | 0);
    setStage(`<h2>Round ${r + 1}/${rounds}: watch…</h2><div class="pad">${cols.map((x, i) => `<button data-i="${i}" style="background:${x}"></button>`).join('')}</div>`);
    const b = S('.pad button'); b.forEach(x => x.disabled = true); await sleep(700);
    for (const s of seq) { b[s].classList.add('lit'); await sleep(600); b[s].classList.remove('lit'); await sleep(250); }
    stage.querySelector('h2').textContent = `Round ${r + 1}/${rounds}: your turn!`; b.forEach(x => x.disabled = false);
    let idx = 0, t0 = performance.now();
    await new Promise(done => b.forEach(x => x.onclick = async () => {
      const i = +x.dataset.i; x.classList.add('lit'); setTimeout(() => x.classList.remove('lit'), 250);
      if (i === seq[idx]) { c++; rts.push(performance.now() - t0); t0 = performance.now(); idx++; if (idx === len) { await sleep(400); done(); } }
      else { w++; b.forEach(y => y.disabled = true); stage.querySelector('h2').textContent = 'Oops! Next round…'; await sleep(1000); done(); }
    }));
  }
  return R(c, w, rts);
}

async function recallGame(kind, d, n) {
  n = n || [4, 6, 8][d]; const pool = kind === 'word' ? WORDS : EMOJI, items = pick(pool, n);
  setStage(`<h2>Remember these ${kind === 'word' ? 'words' : 'pictures'}</h2><div class="grid">${items.map(x => `<div class="tile">${x}</div>`).join('')}</div><p id="cd"></p>`);
  for (let s = 6; s > 0; s--) { $('#cd').textContent = `Hiding in ${s}…`; await sleep(1000); }
  const opts = shuffle([...items, ...pick(pool.filter(x => !items.includes(x)), n)]);
  let c = 0, w = 0, picked = 0, t0 = performance.now(); const rts = [];
  setStage(`<h2>Tap the ${n} you saw</h2><div class="grid">${opts.map(x => `<button class="tile" data-x="${x}" style="font-size:${kind === 'word' ? 1.1 : 2}rem">${x}</button>`).join('')}</div>`);
  return new Promise(res => S('[data-x]').forEach(b => b.onclick = () => {
    if (b.disabled) return; b.disabled = true; const ok = items.includes(b.dataset.x);
    ok ? c++ : w++; b.classList.add(ok ? 'good' : 'bad'); rts.push(performance.now() - t0); t0 = performance.now();
    if (++picked >= n) setTimeout(() => res(R(c, w, rts, picked)), 700);
  }));
}
const g_recall = d => recallGame('pic', d), g_word = d => recallGame('word', d);  // kept for readability elsewhere

async function g_object(d, rounds = 5) {
  let c = 0, w = 0; const rts = [];
  for (let r = 0; r < rounds; r++) {
    const i = Math.random() * EMOJI.length | 0, opts = shuffle([i, ...pick([...ENAME.keys()].filter(k => k !== i), [3, 4, 6][d] - 1)]);
    setStage(`<h2>What is this? (${r + 1}/${rounds})</h2><div class="bigtxt" style="font-size:6rem">${EMOJI[i]}</div><div class="grid">${opts.map(o => `<button class="tile" data-o="${o}" style="font-size:1.2rem">${ENAME[o]}</button>`).join('')}</div>`);
    const t0 = performance.now();
    await new Promise(done => S('[data-o]').forEach(b => b.onclick = async () => {
      const ok = +b.dataset.o === i; ok ? c++ : w++; b.classList.add(ok ? 'good' : 'bad'); rts.push(performance.now() - t0);
      S('[data-o]').forEach(x => x.disabled = true); await sleep(700); done();
    }));
  }
  return R(c, w, rts);
}

async function g_pattern(d, rounds = 5) {
  let c = 0, w = 0; const rts = [];
  for (let r = 0; r < rounds; r++) {
    const u = [2, 2, 3][d], unit = pick(SHAPES, u), seq = Array.from({ length: u * 2 + (d ? 1 : 0) }, (_, k) => unit[k % u]), ans = unit[seq.length % u];
    const opts = shuffle([ans, ...pick(SHAPES.filter(s => s !== ans), d + 2)]);
    setStage(`<h2>What comes next? (${r + 1}/${rounds})</h2><div class="bigtxt">${seq.join(' ')} ❓</div><div class="grid">${opts.map(o => `<button class="tile" data-o="${o}">${o}</button>`).join('')}</div>`);
    const t0 = performance.now();
    await new Promise(done => S('[data-o]').forEach(b => b.onclick = async () => {
      const ok = b.dataset.o === ans; ok ? c++ : w++; b.classList.add(ok ? 'good' : 'bad'); rts.push(performance.now() - t0);
      S('[data-o]').forEach(x => x.disabled = true); await sleep(700); done();
    }));
  }
  return R(c, w, rts);
}

/* ===== 5 additional games: Stroop, N-back, Trail Making, Tower of Hanoi, Digit Span Backward =====
   Each takes d (0 easy, 1 medium, 2 hard) and returns R(correct, wrong, responseTimes, attempts). */

// wait for a click / key-press result, or time out (null). Cancelled cleanly when a new game starts.
function waitFor(register, ms) {
  const g = _gen;
  return new Promise((res, rej) => {
    let done = false, t = null;
    const finish = v => { if (done) return; done = true; clearTimeout(t); res(v); };
    if (ms) t = setTimeout(() => g === _gen ? finish(null) : rej(new Error('cancelled')), ms);
    register(finish);
  });
}

/* 1) Stroop: tap the INK colour, not the word that is written */
const STROOP_COLORS = [['Red', '#dc2626', '#fff'], ['Blue', '#2563eb', '#fff'], ['Green', '#16a34a', '#fff'], ['Yellow', '#eab308', '#1c1917']];
async function g_stroop(d, trials = 6) {
  const n = [3, 3, 4][d], pool = STROOP_COLORS.slice(0, n), pIncongruent = [0.2, 0.5, 1][d];
  let c = 0, w = 0; const rts = [];
  for (let i = 0; i < trials; i++) {
    const ink = pick(pool, 1)[0];
    const word = Math.random() < pIncongruent ? pick(pool.filter(x => x !== ink), 1)[0] : ink;
    setStage(`<h2>Stroop (${i + 1}/${trials})</h2><p>Tap the <b>colour of the letters</b>, not the word.</p>
      <div class="bigtxt" style="color:${ink[1]};letter-spacing:.05em;font-weight:800;${ink[0] === 'Yellow' ? 'text-shadow:0 0 2px #0006' : ''}">${word[0].toUpperCase()}</div>
      <div class="grid c${n === 4 ? 4 : 3}">${pool.map(x => `<button class="tile" data-c="${x[0]}" style="background:${x[1]};color:${x[2]};font-size:1.2rem;border-color:${x[1]}">${x[0]}</button>`).join('')}</div>`);
    const t0 = performance.now();
    const pickd = await waitFor(done => S('[data-c]').forEach(b => b.onclick = () => done(b.dataset.c)));
    const ok = pickd === ink[0]; ok ? c++ : w++; rts.push(performance.now() - t0);
    S('[data-c]').forEach(b => { b.disabled = true; if (b.dataset.c === ink[0]) b.classList.add('good'); else if (b.dataset.c === pickd) b.classList.add('bad'); });
    await sleep(700);
  }
  return R(c, w, rts);
}

/* 2) N-back: is this the same as the one N steps ago? */
async function g_nback(d) {
  const N = d === 2 ? 2 : 1, len = [8, 10, 10][d] + N, ms = [3200, 2800, 2600][d], letters = ['A', 'B', 'C', 'D', 'E', 'F'];
  const seq = [];
  for (let i = 0; i < len; i++) seq.push(i >= N && Math.random() < 0.38 ? seq[i - N] : pick(letters.filter(l => i < N || l !== seq[i - N]), 1)[0]);
  let c = 0, w = 0; const rts = [];
  for (let i = 0; i < len; i++) {
    const judged = i >= N;
    setStage(`<h2>${N}-back (${Math.max(0, i - N + 1)}/${len - N})</h2>
      <p>${judged ? `Is this letter the <b>same as ${N === 1 ? 'the one before' : '2 letters ago'}</b>?` : `Remember this letter…`}</p>
      <div class="bigtxt" style="font-size:5rem">${seq[i]}</div>
      ${judged ? `<div class="row" style="justify-content:center"><button class="big" data-a="same" style="background:var(--good);border-color:var(--good)">✅ Same</button><button class="big" data-a="diff" style="background:#64748b;border-color:#64748b">❌ Different</button></div>` : ''}`);
    if (!judged) { await sleep(1800); continue; }
    const t0 = performance.now();
    const ans = await waitFor(done => S('[data-a]').forEach(b => b.onclick = () => done(b.dataset.a)), ms);
    const truth = seq[i] === seq[i - N] ? 'same' : 'diff';
    const ok = ans === truth; ok ? c++ : w++; if (ans) rts.push(performance.now() - t0);
    S('[data-a]').forEach(b => b.disabled = true);
    S('.bigtxt').forEach(e => e.style.color = ok ? 'var(--good)' : 'var(--bad)');
    await sleep(500);
  }
  return R(c, w, rts);
}

/* 3) Trail Making: tap 1 → 2 → 3 …  (hard: 1 → A → 2 → B …) */
async function g_trail(d) {
  const labels = d === 0 ? ['1', '2', '3', '4', '5'] : d === 1 ? ['1', '2', '3', '4', '5', '6', '7', '8'] : ['1', 'A', '2', 'B', '3', 'C', '4', 'D'];
  const pts = [], W = Math.max(280, (stage.clientWidth || 640) - 44), H = 320;   // real pixel size of the play area
  for (let tries = 0, gap = 86; pts.length < labels.length; tries++) {                // circles are 58px: keep them clearly apart
    if (tries > 400) { gap -= 6; tries = 0; }
    const p = [10 + Math.random() * 80, 12 + Math.random() * 76];
    if (pts.every(q => Math.hypot((q[0] - p[0]) * W / 100, (q[1] - p[1]) * H / 100) > gap)) pts.push(p);
  }
  setStage(`<h2>Trail Making</h2><p>Tap the circles in order: <b>${labels.slice(0, 4).join(' → ')} …</b></p>
    <div class="trail"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><polyline id="trailLine" points="" fill="none" stroke="#2563eb" stroke-width="3" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round"/></svg>
    ${labels.map((l, i) => `<button class="node" data-i="${i}" style="left:${pts[i][0]}%;top:${pts[i][1]}%">${l}</button>`).join('')}</div>`);
  let next = 0, c = 0, w = 0; const rts = [], line = []; let t0 = performance.now();
  return new Promise(res => S('.node').forEach(b => b.onclick = async () => {
    if (b.disabled) return;
    if (+b.dataset.i === next) {
      c++; rts.push(performance.now() - t0); t0 = performance.now(); b.classList.add('done'); b.disabled = true;
      line.push(pts[next]); S('#trailLine')[0].setAttribute('points', line.map(p => p.join(',')).join(' ')); next++;
      if (next === labels.length) { await sleep(500); res(R(c, w, rts)); }
    } else { w++; b.classList.add('wrong'); setTimeout(() => b.classList.remove('wrong'), 500); }
  }));
}

/* 4) Tower of Hanoi: move the whole stack to the right-hand peg; a bigger disc never goes on a smaller one */
async function g_hanoi(d) {
  const n = [2, 3, 4][d], opt = 2 ** n - 1; let pegs = [Array.from({ length: n }, (_, i) => n - i), [], []];
  let sel = -1, moves = 0, illegal = 0, msg = 'Tap a peg to pick up its top disc, then tap where to put it.'; const rts = []; let t0 = performance.now();
  const colors = ['#ef4444', '#f59e0b', '#22c55e', '#3b82f6'];
  const draw = () => setStage(`<h2>Tower of Hanoi</h2><p>${msg}</p>
    <div class="hanoi">${pegs.map((p, i) => `<button class="peg ${sel === i ? 'sel' : ''}" data-p="${i}"><div class="rod"></div>
      ${[...p].reverse().map(x => `<div class="disc" style="width:${28 + x * 17}%;background:${colors[x - 1]}"></div>`).join('')}<small>${i === 2 ? 'GOAL' : ''}</small></button>`).join('')}</div>
    <p><small>Moves: ${moves} (best possible: ${opt})</small></p><button id="hanoiStop" style="background:#64748b;border-color:#64748b">I want to stop</button>`);
  return new Promise(res => {
    const finish = solved => { const onGoal = pegs[2].length; res(solved ? { correct: opt, wrong: Math.max(0, moves - opt) + illegal, rts, attempts: moves + illegal, completed: 1 }
      : { correct: onGoal, wrong: n - onGoal, rts, attempts: moves + illegal, completed: 0 }); };
    const wire = () => {
      S('.peg').forEach(b => b.onclick = async () => {
        const i = +b.dataset.p;
        if (sel < 0) { if (!pegs[i].length) { msg = 'That peg is empty. Pick a peg that has a disc.'; return draw(), wire(); } sel = i; msg = 'Now tap where to put it.'; return draw(), wire(); }
        if (i === sel) { sel = -1; msg = 'Put back. Pick a disc.'; return draw(), wire(); }
        const disc = pegs[sel][pegs[sel].length - 1], top = pegs[i][pegs[i].length - 1];
        if (top && top < disc) { illegal++; sel = -1; msg = '⚠️ A bigger disc cannot go on a smaller one. Try again.'; return draw(), wire(); }
        pegs[sel].pop(); pegs[i].push(disc); moves++; rts.push(performance.now() - t0); t0 = performance.now(); sel = -1; msg = 'Good move!';
        draw();
        if (pegs[2].length === n) { await sleep(500); return finish(true); }
        wire();
      });
      const st = S('#hanoiStop')[0]; if (st) st.onclick = () => finish(false);
    };
    draw(); wire();
  });
}

/* ---- on-screen number pad (0-9, delete, OK = 12 keys) that also accepts the real keyboard ---- */
const KEYPAD = `<div class="pad10">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map(x => `<button class="tile" data-k="${x}">${x}</button>`).join('')}<button class="tile" data-k="back" aria-label="Delete">⌫</button><button class="tile" data-k="0">0</button><button class="tile" data-k="ok" style="background:var(--good-l)">OK</button></div>`;
// Call right after the screen containing <div id="dbOut"> + KEYPAD is shown. Resolves with the typed digits (numbers) when OK / Enter is pressed.
function readDigits(max) {
  const g = _gen, typed = [], out = S('#dbOut')[0];
  const paint = () => { out.textContent = Array.from({ length: max }, (_, i) => typed[i] ?? '_').join(' '); };
  paint();
  return new Promise(res => {
    let onKey;
    const finish = () => { document.removeEventListener('keydown', onKey); res(typed); };
    const press = k => {
      if (k === 'back') { typed.pop(); paint(); }
      else if (k === 'ok') finish();
      else if (typed.length < max) { typed.push(+k); paint(); }
    };
    onKey = e => {
      if (g !== _gen) return document.removeEventListener('keydown', onKey);          // an older, cancelled run
      if (e.target && /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;      // never steal typing from a real text box
      if (/^[0-9]$/.test(e.key)) { press(e.key); e.preventDefault(); }
      else if (e.key === 'Backspace') { press('back'); e.preventDefault(); }
      else if (e.key === 'Enter') { press('ok'); e.preventDefault(); }
    };
    document.addEventListener('keydown', onKey);
    S('[data-k]').forEach(b => b.onclick = () => { b.blur(); press(b.dataset.k); });     // blur: a later Enter must not re-click this key
  });
}

/* 5) Digit Span Backward: see the digits, then enter them in REVERSE order */
async function g_digitback(d) {
  const lens = [[2, 3, 3], [3, 4, 4], [4, 5, 5]][d]; let c = 0, w = 0; const rts = [];
  for (let r = 0; r < lens.length; r++) {
    const digits = Array.from({ length: lens[r] }, () => Math.random() * 9 + 1 | 0);
    setStage(`<h2>Backward digits (${r + 1}/${lens.length})</h2><p>Watch the digits…</p><div class="bigtxt" id="dbShow">&nbsp;</div>`);
    await sleep(600);
    for (const x of digits) { S('#dbShow')[0].textContent = x; await sleep(900); S('#dbShow')[0].innerHTML = '&nbsp;'; await sleep(250); }
    setStage(`<h2>Backward digits (${r + 1}/${lens.length})</h2><p>Now enter them in <b>reverse order</b> (last digit first). Use the buttons or your keyboard.</p>
      <div class="bigtxt" id="dbOut">–</div>${KEYPAD}`);
    const t0 = performance.now();
    const typed = await readDigits(digits.length);
    const want = [...digits].reverse(); let hit = 0; want.forEach((x, i) => { if (typed[i] === x) hit++; });
    c += hit; w += want.length - hit; rts.push(performance.now() - t0);
    const all = hit === want.length;
    S('#dbOut')[0].style.color = all ? 'var(--good)' : 'var(--bad)';
    S('#dbOut')[0].textContent = all ? '✔ ' + want.join(' ') : `Answer: ${want.join(' ')}`;
    S('[data-k]').forEach(b => b.disabled = true);
    await sleep(1300);
  }
  return R(c, w, rts, c + w);
}

/* ---- session runner ---- */
async function play(game) {
  if (!user) { toast('⚠️ Create a profile on the Home tab first.'); return show('home'); }
  const myRun = ++_gen;  // a new start cancels any older unfinished game
  stage = $('#stageG'); stage.hidden = false; stage.scrollIntoView({ behavior: 'smooth' });
  try {
    const sel = $('#diffSel').value; const r0 = await api('/recommend?user_id=' + user.id);
    let diff = sel === 'auto' ? r0.difficulty[game] : sel;
    if (diff === 'hard' && !r0.hard_unlocked[game]) {   // hard is earned per game: 3 sessions in a row above 85%
      diff = r0.difficulty[game] === 'easy' ? 'easy' : 'medium';
      toast(`🔒 Hard is locked for this game. It opens after ${r0.hard_rule.streak} sessions in a row above ${Math.round(r0.hard_rule.accuracy * 100)}% (now ${r0.hard_progress[game]}/${r0.hard_rule.streak}). Playing ${diff} instead.`);
    }
    if (r0.hint && game === r0.next_game) speak(r0.message);
    const t0 = performance.now(), res = await GAME_INFO[game].fn(D[diff]);
    const s = { user_id: user.id, game, difficulty: diff, correct: res.correct, wrong: res.wrong, avg_rt_ms: Math.round(mean(res.rts)), attempts: res.attempts, completed: res.completed, duration_s: +((performance.now() - t0) / 1000).toFixed(1) };
    let out, nx;
    try {
      out = await api('/sessions', s); nx = await api('/recommend?user_id=' + user.id);
    } catch (e) {
      setStage(`<h2>⚠️ Result could not be saved</h2><p>You played the game, but the score could not be saved to the server. Check that the black server window is still open, then try again.</p>
        <button class="big" id="retryPlay">↻ Try again</button>`);
      $('#retryPlay').onclick = () => { _playRunning = false; play(game); };
      return;
    }
    const pct = Math.round(out.accuracy * 100);
    setStage(`<h2>${pct >= 70 ? '🎉 Well done!' : '👍 Good effort!'}</h2>
      <div class="kv"><div><b>${pct}%</b>Accuracy</div><div><b>${res.correct}✓ ${res.wrong}✗</b>Right / Wrong</div><div><b>${(s.avg_rt_ms / 1000).toFixed(1)}s</b>Avg response</div><div><b>${diff}</b>Difficulty</div></div>
      <p>${nx.message} Next level for this game: <b>${nx.difficulty[game]}</b>.</p>
      ${nx.hard_unlocked[game] && diff !== 'hard' ? '<p>🎉 <b>Hard level unlocked</b> for this game. Great consistency!</p>'
        : !nx.hard_unlocked[game] ? `<p><small>🔒 Hard unlocks after ${nx.hard_rule.streak} sessions in a row above ${Math.round(nx.hard_rule.accuracy * 100)}% (now ${nx.hard_progress[game]}/${nx.hard_rule.streak}).</small></p>` : ''}
      <button class="big" id="again">↻ Play again</button> <button class="big" id="nextG" style="background:var(--good);border-color:var(--good)">Next: ${GAME_INFO[nx.next_game].name}</button>`);
    speak(pct >= 70 ? 'Well done!' : 'Good effort!');
    $('#again').onclick = () => play(game); $('#nextG').onclick = () => play(nx.next_game); renderGames();
  } catch (e) {
    if (e.message !== 'cancelled') throw e;
  }
}
async function renderGames() {
  if (user) rec = await api('/recommend?user_id=' + user.id);
  const info = k => !rec ? '' : `<br><small>${rec.difficulty[k]}${rec.hard_unlocked[k] ? ' · 🔓 hard open' : ` · 🔒 hard ${rec.hard_progress[k]}/${rec.hard_rule.streak}`}</small>`;
  $('#gameGrid').innerHTML = Object.entries(GAME_INFO).map(([k, v]) => `<button data-g="${k}" class="${rec?.next_game === k ? 'rec' : ''}">${v.name}${rec?.next_game === k ? '<br><small>⭐ recommended</small>' : ''}${info(k)}</button>`).join('');
  $$('#gameGrid button').forEach(b => b.onclick = () => play(b.dataset.g));
}

/* ===== Baseline assessment ===== */
async function digitSpan(lens = [3, 4, 5]) {
  let c = 0;
  for (let i = 0; i < lens.length; i++) {
    const L = lens[i], dg = Array.from({ length: L }, () => Math.random() * 9 + 1 | 0).join('');
    stage.innerHTML = `<h2>Digit span (${i + 1}/${lens.length})</h2><p>Remember these digits:</p><div class="bigtxt">${dg}</div>`; await sleep(1000 + L * 700);
    stage.innerHTML = `<h2>Digit span (${i + 1}/${lens.length})</h2><p>Enter the <b>${L} digits</b> you saw, in the same order. Use the buttons or your keyboard.</p>
      <div class="bigtxt" id="dbOut">–</div>${KEYPAD}`;
    const typed = await readDigits(L);
    const ok = typed.join('') === dg; if (ok) c++;
    S('#dbOut')[0].style.color = ok ? 'var(--good)' : 'var(--bad)'; S('#dbOut')[0].textContent = ok ? '✔ ' + dg.split('').join(' ') : '✖ ' + dg.split('').join(' ');
    S('[data-k]').forEach(b => b.disabled = true); await sleep(900);
  }
  return c / lens.length;
}
async function reaction(trials = 3) {
  const rts = [];
  for (let i = 0; i < trials; i++) {
    stage.innerHTML = `<h2>Reaction time (${i + 1}/${trials})</h2><div class="reactbox" id="rb" style="background:#dc2626">Wait for GREEN…</div>`;
    const rb = $('#rb'); let ready = false, t0;
    const to = setTimeout(() => { ready = true; rb.style.background = '#16a34a'; rb.textContent = 'TAP NOW!'; t0 = performance.now(); }, 1500 + Math.random() * 2000);
    await new Promise(done => rb.onclick = () => { if (!ready) { clearTimeout(to); rb.textContent = 'Too early! Try again…'; setTimeout(() => { i--; done(); }, 900); rb.onclick = null; } else { rts.push(performance.now() - t0); done(); } });
  }
  return Math.max(0, Math.min(1, (1500 - [...rts].sort((a, b) => a - b)[rts.length >> 1]) / 1200));
}
$('#startAssess').onclick = async () => {
  if (!user) { toast('⚠️ Create a profile on the Home tab first.'); return show('home'); }
  const myRun = ++_gen;  // a new start cancels any older unfinished assessment
  const btn = $('#startAssess'); btn.disabled = true;
  stage = $('#stageA'); stage.hidden = false; stage.scrollIntoView({ behavior: 'smooth' });
  try {
    stage.innerHTML = '';
    const r = await recallGame.call(null, 'word', 0, 5); stage = $('#stageA');
    const rc = r.correct / 5;
    const at = await digitSpan(), rt = await reaction(), pt = await g_pattern(1, 3), pc = pt.correct / 3;
    const flags = { memory: +$('#fMem').checked, confusion: +$('#fConf').checked, disorientation: +$('#fDis').checked, tasks: +$('#fTask').checked };
    const out = await api('/assessment', { user_id: user.id, scores: { recall: rc, attention: at, reaction: rt, pattern: pc }, flags });
    user = await api('/users/' + user.id);
    stage.innerHTML = `<h2>Baseline result</h2><div class="kv"><div><b>${out.baseline}/100</b>Baseline score</div><div><b>${out.level}</b>Cognitive level</div><div><b>${out.risk == null ? 'n/a' : Math.round(out.risk * 100) + '%'}</b>ML screening indicator</div><div><b>${out.start_difficulty}</b>Starting difficulty</div></div>
     <p>Recall ${Math.round(rc * 100)}% · Attention ${Math.round(at * 100)}% · Reaction ${Math.round(rt * 100)}% · Pattern ${Math.round(pc * 100)}%</p>
     ${out.peer ? `<p>📊 <b>Compared with LASI peers</b> (${out.peer.peer_group}): your recall ≈ ${out.peer.your_recall10}/10 vs peer median ${out.peer.peer_median}/10 - ${out.peer.position}.</p>` : ''}
     <p><small>Screening indicator only - not a medical diagnosis. Please consult a doctor.</small></p>
     <button class="big" onclick="show('games')">Go to Games →</button>`;
  } catch (e) {
    if (e.message === 'cancelled' || myRun !== _gen) return;
    stage.innerHTML = `<h2>⚠️ Assessment could not be saved</h2><p>The result could not be sent to the server. Check that the black server window is still open, then try again.</p><button class="big" id="retryAssess">↻ Try again</button>`;
    $('#retryAssess').onclick = () => { stage.hidden = true; $('#startAssess').click(); };
  } finally {
    if (myRun === _gen) btn.disabled = false;
  }
};

/* ===== Memory Assistant: reminders, people, guide ===== */
const uid = () => user?.id;
async function renderSupport() {
  if (!user) { $('#rList').innerHTML = '<li>Create a profile first.</li>'; return; }
  const rs = await api('/reminders?user_id=' + user.id); window._rs = rs;
  $('#rList').innerHTML = rs.map(r => `<li class="${r.done ? 'done' : ''}"><b>${r.time}</b> · ${r.category} · ${r.text}
    <button onclick="tg(${r.id})">${r.done ? 'Undo' : '✓ Done'}</button><button style="background:#dc2626;border-color:#dc2626" onclick="rm(${r.id})">✕</button></li>`).join('') || '<li>No reminders yet.</li>';
  renderPeople();
  const G = [['7:00', 'Wake up, drink water'], ['8:00', 'Breakfast & morning medicine'], ['10:00', 'Play memory games'], ['13:00', 'Lunch'], ['16:00', 'Light walk / exercise'], ['19:30', 'Dinner'], ['21:30', 'Relax & sleep']];
  $('#guide').innerHTML = G.map(g => `<li><b>${g[0]}</b> — ${g[1]}</li>`).join(''); window._g = G;
}
window.tg = async id => { await api(`/reminders/${id}/toggle`, {}); renderSupport(); };
window.rm = async id => { await api('/reminders/' + id, undefined, 'DELETE'); renderSupport(); };
$('#rAdd').onclick = async () => { if (!user || !$('#rText').value) return; await api('/reminders', { user_id: user.id, text: $('#rText').value, time: $('#rTime').value, category: $('#rCat').value }); $('#rText').value = ''; renderSupport(); };
$('#rSpeak').onclick = () => speak((window._rs || []).filter(r => !r.done).map(r => `At ${r.time}, ${r.text}`).join('. ') || 'No reminders.');
$('#gSpeak').onclick = () => speak((window._g || []).map(g => `${g[0]}, ${g[1]}`).join('. '));
async function renderPeople() {
  const ps = await api('/people?user_id=' + user.id);
  $('#pList').innerHTML = ps.map(p => `<div class="person" onclick="speak('${p.name.replace(/'/g, '')}')"><img src="${p.img}"><div>${p.name}</div><small onclick="event.stopPropagation();dp(${p.id})">remove</small></div>`).join('') || '<small>No photos added.</small>';
}
window.dp = async id => { await api('/people/' + id, undefined, 'DELETE'); renderPeople(); };
$('#pAdd').onclick = () => {
  const f = $('#pFile').files[0], name = $('#pName').value.trim(); if (!f || !name || !user) return alert('Add a name and a photo');
  const img = new Image(); img.onload = async () => {
    const c = document.createElement('canvas'); c.width = c.height = 200; c.getContext('2d').drawImage(img, 0, 0, 200, 200);
    await api('/people', { user_id: user.id, name, img: c.toDataURL('image/jpeg', .7) }); $('#pName').value = ''; $('#pFile').value = ''; renderPeople();
  }; img.src = URL.createObjectURL(f);
};
setInterval(async () => {
  if (!user) return; const t = new Date().toTimeString().slice(0, 5), key = new Date().toDateString();
  const rs = await api('/reminders?user_id=' + user.id);
  const due = rs.filter(r => !r.done && r.time === t && localStorage['rem' + r.id] !== key + t);
  if (due.length) $('#bellDot').hidden = false;
  due.forEach(r => {
    localStorage['rem' + r.id] = key + t; $('#banner').hidden = false; $('#banner').textContent = '⏰ ' + r.text; speak('Reminder. ' + r.text); setTimeout(() => $('#banner').hidden = true, 20000);
  });
}, 20000);

/* ===== Progress (patient-facing) ===== */
async function renderProgress() {
  const c = $('#progCard'); if (!user) { c.textContent = 'Create a profile first.'; return; }
  const d = await api('/dashboard?user_id=' + user.id);
  c.innerHTML = `<h2>📈 Your Progress</h2>
    <div class="kv"><div><b>${d.total_sessions}</b>Sessions played</div><div><b>${d.active_days}</b>Active days</div><div><b>${Math.round(d.avg_accuracy * 100)}%</b>Average accuracy</div><div><b>${user.baseline ?? '—'}</b>Baseline score</div></div>
    <h3>Accuracy trend</h3><canvas id="cvP" width="900" height="240"></canvas>
    <h3>By game</h3><div class="kv">${Object.entries(d.by_game).map(([g, v]) => `<div><b>${Math.round(v.accuracy * 100)}%</b>${GAME_INFO[g]?.name || g} (${v.sessions})</div>`).join('') || '<div>No games yet</div>'}</div>`;
  drawTrend('#cvP', d.trend);
}
function drawTrend(sel, tr) {
  const cv = $(sel), x = cv.getContext('2d'), W = cv.width, H = cv.height;
  x.clearRect(0, 0, W, H); x.strokeStyle = '#e6ebf3'; x.fillStyle = '#64748b'; x.font = '13px sans-serif';
  [0, .5, 1].forEach(v => { const y = H - 30 - v * (H - 50); x.beginPath(); x.moveTo(40, y); x.lineTo(W, y); x.stroke(); x.fillText(v * 100 + '%', 2, y + 4); });
  if (tr.length) { x.strokeStyle = '#2563eb'; x.lineWidth = 3; x.beginPath(); tr.forEach((p, i) => { const px = 50 + i * ((W - 70) / Math.max(1, tr.length - 1)), py = H - 30 - p.acc * (H - 50); i ? x.lineTo(px, py) : x.moveTo(px, py); }); x.stroke(); }
}

/* ===== Reports (caregiver dashboard) ===== */
async function renderDash() {
  const c = $('#dash'); if (!user) { c.textContent = 'Create a profile first.'; return; }
  const d = await api('/dashboard?user_id=' + user.id);
  c.innerHTML = `<h2>📄 Caregiver Reports — ${user.name}</h2>
   ${d.alerts.map(a => `<div class="alert">⚠️ ${a}</div>`).join('')}
   <div class="kv"><div><b>${d.total_sessions}</b>Sessions</div><div><b>${d.active_days}</b>Active days</div><div><b>${Math.round(d.avg_accuracy * 100)}%</b>Avg accuracy</div><div><b>${user.baseline ?? '—'}</b>Baseline</div></div>
   <h3>Accuracy trend</h3><canvas id="cv" width="900" height="260"></canvas>
   <h3>Per game</h3><table><tr><th>Game</th><th>Sessions</th><th>Accuracy</th><th>Avg response</th></tr>
   ${Object.entries(d.by_game).map(([g, v]) => `<tr><td>${GAME_INFO[g]?.name || g}</td><td>${v.sessions}</td><td>${Math.round(v.accuracy * 100)}%</td><td>${(v.avg_rt_ms / 1000).toFixed(1)}s</td></tr>`).join('')}</table>
   <p><a href="/api/sessions.csv?user_id=${user.id}"><button>⬇ Download gameplay dataset (CSV)</button></a></p>
   <h3>Feedback &amp; notes</h3><div class="row"><input id="fbMsg" placeholder="Note about game difficulty, mood, etc."><button id="fbGo">Send</button></div>
   ${d.feedback.map(f => `<div class="alert" style="background:#f1f5f9;border-left-color:#94a3b8">${f.ts.slice(0, 16).replace('T', ' ')} — ${f.message}</div>`).join('')}`;
  $('#fbGo').onclick = async () => { if ($('#fbMsg').value) { await api('/feedback', { user_id: user.id, message: $('#fbMsg').value }); renderDash(); } };
  drawTrend('#cv', d.trend);
}

/* ===== Resources ===== */
async function renderResources() {
  $('#resCard').innerHTML = `<h2>📚 Resources</h2>
   <h3>Caregiver tips</h3>
   <div class="resGrid">
    ${[["🥗 Diet", "Regular meals with fruits, vegetables and enough water support overall brain health."],
       ["🚶 Exercise", "A short daily walk or light stretching helps mood, sleep and circulation."],
       ["🏠 Home safety", "Keep floors clear, add night-lights, and label rooms/drawers with pictures if needed."],
       ["🗣 Communication", "Speak slowly and clearly, keep sentences short, and give time to respond."],
       ["😴 Sleep", "A consistent bedtime and calm evening routine can reduce night-time confusion."],
       ["🎨 Engagement", "Familiar music, old photos, and simple hobbies can lift mood and spark memories."]]
     .map(([t, d]) => `<div class="resItem"><h3>${t}</h3><p>${d}</p></div>`).join('')}
   </div>
   <h3>Helplines (India)</h3>
   <div class="helpline"><span>Elder Line (Ministry of Social Justice, Govt. of India)</span><b>14567</b></div>
   <div class="helpline"><span>National Emergency Number</span><b>112</b></div>
   <div class="helpline"><span>Women Helpline</span><b>1091</b></div>
   <p><small>Verify local helpline numbers for your state, as services and availability can change.</small></p>
   <h3>Getting the most from MemCare+</h3>
   <div class="stepRow"><span class="num">1</span><div><b>Complete the baseline Assessment</b><br><small>Sets a starting point and picks the right difficulty.</small></div></div>
   <div class="stepRow"><span class="num">2</span><div><b>Play a little every day</b><br><small>Short, regular sessions work better than long, rare ones.</small></div></div>
   <div class="stepRow"><span class="num">3</span><div><b>Check Reports weekly</b><br><small>Caregivers can review trends and adjust routines.</small></div></div>`;
}

/* ===== About ===== */
async function renderAbout() {
  $('#aboutCard').innerHTML = `<h2>ℹ️ About MemCare+</h2>
   <p><b>AI-Based Cognitive Gaming &amp; Memory Assistance Platform</b>, built to support elderly persons with dementia and their caregivers across India, with a special focus on the North Eastern Region.</p>
   <h3>What it does</h3>
   <ul><li>A short baseline cognitive assessment, compared against India-wide LASI age-band norms</li>
   <li>Eleven cognitive games with adaptive difficulty (hard unlocks only after 3 sessions in a row above 85%)</li>
   <li>Reminders, family-photo recognition and a daily activity guide</li>
   <li>A caregiver dashboard with trends and alerts</li>
   <li>A RandomForest model trained on a clinical Alzheimer's dataset for a screening indicator</li></ul>
   <h3>Data sources</h3>
   <ul><li>Kaggle Alzheimer's Disease dataset (2,149 patients) — trains the ML model</li>
   <li>Harmonized LASI (Longitudinal Ageing Study in India), Wave 1 — cognition norms for all states</li></ul>
   <h3>Important disclaimer</h3>
   <p>This is a research/educational prototype. It is <b>not</b> a diagnostic tool. Any risk indicator or score is a screening aid only — always consult a qualified doctor for medical decisions.</p>
   <h3>Contact</h3>
   <p>For feedback, use the notes box on the Reports tab, or reach your local caregiver support service.</p>`;
}

/* ===== Data & model ===== */
async function renderData() {
  const c = $('#dataCard'), s = await api('/dataset/summary'), pv = await api('/dataset/preview?n=8'), annStatus = await api('/ann/summary'), seqStatus = await api('/sequence/summary'), m = s.metrics, i = s.info;
  const mx = Math.max(...s.importances.map(v => v.importance), 0.0001);
  const am = annStatus.metrics;
  const annPanel = am ? `<h3>Deep learning model — ${annStatus.model_name}</h3>
   <p><small>Separate ANN/MLP model (64 and 32 ReLU neurons). Preprocessing is fitted on training data only. Metrics below are from a held-out 20% test split. This model does not replace the existing live ML ensemble.</small></p>
   <div class="kv"><div><b>${(am.accuracy * 100).toFixed(1)}%</b>ANN Accuracy</div><div><b>${(am.precision * 100).toFixed(1)}%</b>ANN Precision</div><div><b>${(am.recall * 100).toFixed(1)}%</b>ANN Recall</div><div><b>${Number(am.f1).toFixed(4)}</b>ANN F1-score</div><div><b>${am.train_rows}/${am.test_rows}</b>Train/Test rows</div><div><b>${am.epochs_run}</b>Training epochs</div></div>
   <h4>ANN confusion matrix</h4><p><small>Rows = actual class; columns = predicted class.</small></p>
   <table><tr><th>Actual vs Predicted</th><th>No Alzheimer's (0)</th><th>Alzheimer's (1)</th></tr><tr><th>No Alzheimer's (0)</th><td>${am.confusion_matrix[0][0]}</td><td>${am.confusion_matrix[0][1]}</td></tr><tr><th>Alzheimer's (1)</th><td>${am.confusion_matrix[1][0]}</td><td>${am.confusion_matrix[1][1]}</td></tr></table>
   <p><small>ANN is a research/educational classification experiment, not a medical diagnostic tool. No ROC-AUC is used.</small></p>` : `<h3>Deep learning model — ANN / MLP</h3><p>${annStatus.message || 'ANN has not been trained yet.'}</p><p><code>python scripts/train_ann.py</code></p><p><small>Training is run manually and does not block backend startup. The existing ML ensemble remains unchanged.</small></p>`;
  const sr = seqStatus.readiness || {}; const sm = seqStatus.metrics;
  const seqPanel = sm ? `<h3>Sequential deep learning — ${sm.selected_model}</h3>
   <p><small>Trained from real game sessions only. Users are split into train, validation and held-out test groups to prevent sessions from the same user leaking across splits. Target: whether the next game's accuracy is at least 70%; this is a game-performance label, not a clinical outcome.</small></p>
   <div class="kv"><div><b>${(sm.metrics.accuracy * 100).toFixed(1)}%</b>Test Accuracy</div><div><b>${(sm.metrics.precision * 100).toFixed(1)}%</b>Test Precision</div><div><b>${(sm.metrics.recall * 100).toFixed(1)}%</b>Test Recall</div><div><b>${Number(sm.metrics.f1).toFixed(4)}</b>Test F1</div><div><b>${sm.dataset.user_count}</b>Users</div><div><b>${sm.dataset.sequence_count}</b>Sequences</div></div>
   <h4>Confusion matrix (held-out users)</h4><table><tr><th>Actual / predicted</th><th>Below 70%</th><th>70% or higher</th></tr><tr><th>Below 70%</th><td>${sm.metrics.confusion_matrix[0][0]}</td><td>${sm.metrics.confusion_matrix[0][1]}</td></tr><tr><th>70% or higher</th><td>${sm.metrics.confusion_matrix[1][0]}</td><td>${sm.metrics.confusion_matrix[1][1]}</td></tr></table>
   <p><small>Architecture comparison validation F1: ${Object.entries(sm.architecture_comparison || {}).map(([k,v]) => `${k} ${v.validation_f1}`).join(' · ')}. No ROC-AUC is used.</small></p>` : `<h3>Sequential deep learning — LSTM / GRU</h3>
   <p>${seqStatus.message || 'The sequence model is not trained yet.'}</p><div class="kv"><div><b>${sr.session_count ?? 0}</b>Real sessions</div><div><b>${sr.user_count ?? 0}</b>Users</div><div><b>${sr.eligible_users ?? 0}</b>Users with 6+ sessions</div><div><b>${sr.sequence_count ?? 0}</b>Sequences</div></div>
   <ul>${(sr.reasons || ['Collect more real sessions, then rerun the training script.']).map(x => `<li>${x}</li>`).join('')}</ul>
   <p><code>python scripts/train_sequence_model.py</code></p><p><small>Training is manual and will be skipped unless at least 20 eligible users, 100 sequences, and adequate examples of both target classes exist. No synthetic sessions are generated.</small></p>`;
  c.innerHTML = `<h2>Dataset: Alzheimer's Disease Data</h2>
   <div class="kv"><div><b>${i.raw_rows}</b>Raw rows</div><div><b>${i.raw_cols}</b>Columns</div><div><b>${i.missing_cells}</b>Missing cells</div><div><b>${i.duplicates}</b>Duplicates</div><div><b>${i.clean_rows}</b>Clean rows</div></div>
   <p>Diagnosis: ${Object.entries(s.diagnosis_counts).map(([k, v]) => `<b>${k}</b> ${v}`).join(' · ')} · Age ${s.age.min}–${s.age.max} (mean ${s.age.mean})</p>
   <p><small>Preprocessing: drop IDs → remove duplicates → median-fill missing → IQR outlier clipping → 80/20 stratified split.</small></p>
   <h3>ML model — ${m.algorithm}</h3>
   <div class="kv"><div><b>${(m.accuracy * 100).toFixed(1)}%</b>Accuracy</div><div><b>${(m.precision * 100).toFixed(1)}%</b>Precision</div><div><b>${(m.recall * 100).toFixed(1)}%</b>Recall</div><div><b>${m.f1}</b>F1-Score</div><div><b>${m.train_rows}/${m.test_rows}</b>Train/Test</div></div>
   ${annPanel}
   ${seqPanel}
   <h3>Algorithm comparison</h3>
   <p><small>Same 80/20 train/test split for all models; every model uses hyperparameters tuned by 5-fold cross-validation on the training part only. The soft-voting ensemble drives the app's live risk indicator; the others are shown for comparison.</small></p>
   <table><tr><th>Algorithm</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1-Score</th><th>Used live?</th></tr>
   ${(s.comparison || []).map(c => `<tr>${c.name.startsWith('Soft-Voting') ? '<td><b>' + c.name + '</b></td>' : `<td>${c.name}</td>`}<td>${(c.accuracy * 100).toFixed(1)}%</td><td>${(c.precision * 100).toFixed(1)}%</td><td>${(c.recall * 100).toFixed(1)}%</td><td>${c.f1}</td><td>${c.name.startsWith('Soft-Voting') ? '✅ Yes' : '— comparison only'}</td></tr>`).join('') || '<tr><td colspan="5">Comparison unavailable (xgboost not installed)</td></tr>'}
   </table>
   ${s.tuning ? `<h3>Hyperparameter tuning (before → after)</h3>
   <p><small>Randomized search scored on F1, 5-fold stratified CV on the training split. Test-split metrics before and after tuning.</small></p>
   <table><tr><th>Model</th><th>Accuracy (before → after)</th><th>Precision</th><th>Recall</th><th>F1 (before → after)</th></tr>${Object.entries(s.tuning).map(([k, v]) => `<tr><td>${k}</td><td>${(v.before.accuracy * 100).toFixed(1)}% → ${(v.after.accuracy * 100).toFixed(1)}%</td><td>${(v.after.precision * 100).toFixed(1)}%</td><td>${(v.after.recall * 100).toFixed(1)}%</td><td>${v.before.f1} → ${v.after.f1}</td></tr>`).join('')}</table>` : ''}
   <h3>Feature importance</h3>${s.importances.map(v => `<div class="imp"><span>${v.feature}</span><div class="bar"><div style="width:${v.importance / mx * 100}%"></div></div><span>${v.importance}</span></div>`).join('')}
   <h3>Mean cognitive scores by diagnosis</h3><table><tr><th>Feature</th><th>No Alzheimer's</th><th>Alzheimer's</th></tr>${Object.entries(s.mean_by_diagnosis).map(([k, v]) => `<tr><td>${k}</td><td>${v[0]}</td><td>${v[1]}</td></tr>`).join('')}</table>
   <div id="lasiBox"></div>
   <h3>Data preview</h3><div class="scroll"><table><tr>${s.columns.map(k => `<th>${k}</th>`).join('')}</tr>${pv.map(r => `<tr>${s.columns.map(k => `<td>${typeof r[k] === 'number' ? +r[k].toFixed(2) : r[k]}</td>`).join('')}</tr>`).join('')}</table></div>`;
  renderLasi();
}
async function renderLasi() {
  const n = await api('/lasi/norms'); if (!n.national) return;
  const stateOpts = Object.keys(n.states).sort().map(s => `<option>${s}</option>`).join('');
  const draw = st => {
    const src = st === 'ALL' ? n.national : n.states[st].bands;
    const nCount = st === 'ALL' ? n.n_national : n.states[st].n;
    $('#lasiTbl').innerHTML = Object.keys(src).map(b => `<tr><td>${b}</td><td>${src[b].n}</td><td>${src[b].immediate_recall_mean}</td><td>${src[b].delayed_recall_mean}</td><td>${src[b].serial7_mean}</td><td>${src[b].orientation_mean}</td></tr>`).join('');
    $('#lasiN').textContent = nCount.toLocaleString();
  };
  $('#lasiBox').innerHTML = `<h3>🇮🇳 LASI India cognition norms (self-respondents, age 45+)</h3>
   <p><small>${n.source}. National n=${n.n_national.toLocaleString()}, covering all 36 states/UTs including the North East (n=${n.n_ner.toLocaleString()}).</small></p>
   <div class="row"><label style="flex:1">State: <select id="lasiSt"><option value="ALL">All-India</option>${stateOpts}</select></label></div>
   <table><tr><th>Age band</th><th>n</th><th>Imm. recall /10</th><th>Delayed /10</th><th>Serial-7 /5</th><th>Orientation /4</th></tr><tbody id="lasiTbl"></tbody></table>
   <p><small>n = <span id="lasiN"></span> respondents in the selected group.</small></p>`;
  $('#lasiSt').value = user?.region && n.states[user.region] ? user.region : 'ALL';
  draw($('#lasiSt').value);
  $('#lasiSt').onchange = e => draw(e.target.value);
}

/* ===== search (simple client-side jump) ===== */
$('#search').addEventListener('keydown', e => {
  if (e.key !== 'Enter') return;
  const q = e.target.value.toLowerCase();
  const map = { game: 'games', assess: 'assess', remind: 'support', memory: 'support', progress: 'progress', report: 'care', resource: 'resources', tip: 'resources', about: 'about', data: 'data', model: 'data' };
  const hit = Object.keys(map).find(k => q.includes(k));
  if (hit) show(map[hit]);
});

/* ===== account registration, login and admin recovery ===== */
function ensureAuthPanel() {
  if ($('#authPanel')) return;
  const el = document.createElement('div'); el.id = 'authPanel';
  el.style.cssText = 'position:fixed;inset:0;z-index:99999;background:rgba(12,24,42,.94);display:flex;align-items:center;justify-content:center;padding:18px;overflow:auto;font-family:system-ui,sans-serif';
  el.innerHTML = `<div style="background:white;color:#172033;border-radius:18px;padding:26px;width:min(440px,100%);box-shadow:0 20px 70px #0005">
    <div style="text-align:center"><div style="font-size:38px">🧠</div><h2 style="margin:5px 0">NER Cognitive Platform</h2><p style="color:#64748b;margin-top:0">Sign in or create your account</p></div>
    <div id="authFields"><label style="display:block;margin:12px 0 5px">Username</label><input id="authUsername" autocomplete="username" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px"><label style="display:block;margin:12px 0 5px">Password</label><input id="authPassword" type="password" autocomplete="current-password" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px"></div>
    <p id="authMessage" style="color:#b91c1c;min-height:20px;font-size:14px"></p>
    <button id="authPrimary" style="width:100%;padding:12px;border:0;border-radius:9px;background:#2563eb;color:white;font-weight:700;cursor:pointer">Login</button>
    <div style="display:flex;gap:8px;margin-top:10px"><button id="authToggle" style="flex:1;padding:10px;border:1px solid #cbd5e1;border-radius:8px;background:white;color:#172033;font-size:14px;font-weight:600;cursor:pointer">Create account</button><button id="authRecover" style="flex:1;padding:10px;border:1px solid #cbd5e1;border-radius:8px;background:white;color:#172033;font-size:14px;font-weight:600;cursor:pointer">Admin recovery</button></div>
    <p style="font-size:12px;color:#64748b;margin-bottom:0">Passwords are stored as secure hashes. Keep your admin recovery key private.</p></div>`;
  document.body.appendChild(el);
  let mode = 'login';
  const msg = text => { $('#authMessage').textContent = text || ''; };
  const setMode = m => {
    mode = m; msg('');
    $('#authFields').innerHTML = m === 'recover' ? `<label style="display:block;margin:12px 0 5px">Admin Recovery Key</label><input id="recoveryKey" type="password" autocomplete="off" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px"><label style="display:block;margin:12px 0 5px">New Admin Username</label><input id="authUsername" autocomplete="username" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px"><label style="display:block;margin:12px 0 5px">New Admin Password (12+ characters)</label><input id="authPassword" type="password" autocomplete="new-password" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px">` : `<label style="display:block;margin:12px 0 5px">Username</label><input id="authUsername" autocomplete="username" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px"><label style="display:block;margin:12px 0 5px">Password${m==='register'?' (10+ characters)':''}</label><input id="authPassword" type="password" autocomplete="${m==='register'?'new-password':'current-password'}" style="box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px">`;
    $('#authPrimary').textContent = m === 'login' ? 'Login' : m === 'register' ? 'Create account' : 'Reset Admin credentials';
    $('#authToggle').textContent = m === 'register' ? 'Back to login' : 'Create account';
  };
  $('#authToggle').onclick = () => setMode(mode === 'register' ? 'login' : 'register');
  $('#authRecover').onclick = () => setMode(mode === 'recover' ? 'login' : 'recover');
  $('#authPrimary').onclick = async () => {
    const username = $('#authUsername')?.value.trim() || '', password = $('#authPassword')?.value || '';
    const btn = $('#authPrimary'); btn.disabled = true; msg('');
    try {
      if (mode === 'recover') {
        const apiBase = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '/api' : 'https://dimentiaplatform.onrender.com/api';
        const r = await fetch(apiBase + '/admin/recover', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({recovery_key:$('#recoveryKey').value,username,password})});
        const j = await r.json(); if (!r.ok) throw new Error(j.error || 'Recovery failed');
        setMode('login'); msg('Admin credentials reset. Please log in with the new credentials.'); return;
      }
      const apiBase = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '/api' : 'https://dimentiaplatform.onrender.com/api';
      const r = await fetch(apiBase + '/auth/' + (mode === 'register' ? 'register' : 'login'), {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});
      const j = await r.json(); if (!r.ok) throw new Error(j.error || 'Authentication failed');
      localStorage.authToken = j.token; localStorage.authRole = j.account.role; localStorage.authUsername = j.account.username; localStorage.authAccountId = j.account.id;
      $('#authPanel').remove();
      const list = await api('/users');
      if (list.length) { user = await api('/users/' + list[0].id); localStorage.uid = user.id; }
      else { user = null; localStorage.removeItem('uid'); }
      show('home');
    } catch (e) { msg(e.message || 'Could not connect. Please try again.'); }
    finally { btn.disabled = false; }
  };
}
function logoutAccount() {
  localStorage.removeItem('authToken'); localStorage.removeItem('authRole'); localStorage.removeItem('authUsername'); localStorage.removeItem('authAccountId'); localStorage.removeItem('uid'); user = null;
  ensureAuthPanel();
}
async function openAccountSettings() {
  if (localStorage.authRole !== 'admin') { toast('Account settings are available to Admin only.'); return; }
  const username = prompt('New Admin username (leave unchanged by entering current username):', localStorage.authUsername || '');
  if (username === null) return;
  const current = prompt('Enter current Admin password to confirm:'); if (current === null) return;
  const newPass = prompt('New Admin password (minimum 12 characters). Leave blank to keep current password:'); if (newPass === null) return;
  try {
    const r = await api('/admin/credentials', {username, current_password: current, new_password: newPass}, 'PUT');
    localStorage.authToken = r.token; localStorage.authUsername = r.account.username; toast('Admin credentials updated successfully.');
  } catch (e) { toast(e.message || 'Could not update credentials.', true); }
}

/* ===== boot ===== */
(async () => {
  applyLang();
  if (!localStorage.authToken) { ensureAuthPanel(); show('home'); return; }
  if (localStorage.uid) {
    try { const apiBase = (location.hostname === 'localhost' || location.hostname === '127.0.0.1') ? '/api' : 'https://dimentiaplatform.onrender.com/api'; const r = await fetch(apiBase + '/users/' + localStorage.uid, {headers:{'Authorization':'Bearer '+localStorage.authToken}}); if (r.ok) user = await r.json(); else localStorage.removeItem('uid'); }
    catch (e) { /* server not reachable: stay on the Home page */ }
  }
  show('home');
})();
