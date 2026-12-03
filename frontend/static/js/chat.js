/* Chatbot page: search, cards, AI notes, voice search. */
'use strict';

(() => {
  const { esc, api, styleCard, toast } = SMS;
  const thread = document.getElementById('thread');
  const welcome = document.getElementById('welcome');
  const form = document.getElementById('composer');
  const input = document.getElementById('q');
  const sendBtn = document.getElementById('send');
  const micBtn = document.getElementById('mic');
  const langSel = document.getElementById('voice-lang');
  const hint = document.getElementById('hint');
  let busy = false;

  const AVATAR = '<span class="bot-avatar" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 24 24" fill="#fff"><rect x="2" y="2" width="9" height="9" rx="2.5"/><rect x="13" y="2" width="9" height="9" rx="2.5" opacity=".55"/><rect x="2" y="13" width="9" height="9" rx="2.5" opacity=".55"/><rect x="13" y="13" width="9" height="9" rx="2.5"/></svg></span>';

  function scrollDown() {
    requestAnimationFrame(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'smooth' }));
  }

  function addUser(text) {
    welcome?.remove();
    const el = document.createElement('div');
    el.className = 'msg msg-user';
    el.innerHTML = `<div class="bubble">${esc(text)}</div>`;
    thread.appendChild(el);
    scrollDown();
  }

  function addTyping() {
    const el = document.createElement('div');
    el.className = 'msg msg-bot';
    el.innerHTML = `<div class="bot-row">${AVATAR}<div class="bubble"><span class="typing" aria-label="Searching"><i></i><i></i><i></i></span></div></div>`;
    thread.appendChild(el);
    scrollDown();
    return el;
  }

  function chips(names) {
    return `<div class="chips">${names.map(n => `<button type="button" class="chip" data-style="${esc(n)}">${esc(n)}</button>`).join('')}</div>`;
  }

  function renderReply(slot, data) {
    const cls = data.type === 'not_found' ? 'bubble notfound' : 'bubble';
    let html = `<div class="bot-row">${AVATAR}<div class="bot-body"><div class="${cls}">${esc(data.reply)}</div>`;
    if (data.styles && data.styles.length) html += `<div class="cards">${data.styles.map(styleCard).join('')}</div>`;
    if (data.suggestions && data.suggestions.length) html += chips(data.suggestions);
    html += '</div></div>';
    slot.innerHTML = html;
    scrollDown();
    // AI notes are fetched one after another so a small PC is never overloaded.
    (data.styles || []).forEach(s => summaryQueue.push({ id: s.id, root: slot }));
    runSummaryQueue();
  }

  const summaryQueue = [];
  let summaryRunning = false;
  async function runSummaryQueue() {
    if (summaryRunning) return;
    summaryRunning = true;
    while (summaryQueue.length) {
      const { id, root } = summaryQueue.shift();
      const target = root.querySelector(`.style-card[data-id="${CSS.escape(String(id))}"] [data-ai]`);
      if (!target) continue;
      target.textContent = 'Writing a short note...';
      try {
        const res = await api('/api/chat/summary', { method: 'POST', body: { style_id: id } });
        target.innerHTML = `<b>${res.source === 'ai' ? 'AI note' : 'Summary'}:</b> ${esc(res.summary)}`;
      } catch (e) {
        target.textContent = '';
      }
    }
    summaryRunning = false;
  }

  async function ask(text) {
    text = (text || '').trim();
    if (!text || busy) return;
    busy = true;
    sendBtn.disabled = true;
    addUser(text);
    input.value = '';
    const slot = addTyping();
    try {
      const data = await api('/api/chat', { method: 'POST', body: { message: text } });
      slot.innerHTML = '';
      renderReply(slot, data);
    } catch (e) {
      slot.innerHTML = `<div class="bot-row">${AVATAR}<div class="bubble notfound">${esc(e.message)}</div></div>`;
    } finally {
      busy = false;
      sendBtn.disabled = false;
      input.focus();
    }
  }

  form.addEventListener('submit', e => { e.preventDefault(); ask(input.value); });
  thread.addEventListener('click', e => {
    const chipBtn = e.target.closest('button[data-style]');
    if (chipBtn) ask(chipBtn.dataset.style);
  });

  /* ---------- welcome suggestions ---------- */
  api('/api/styles/suggest?limit=6').then(res => {
    if (!res.items.length || !welcome) return;
    document.getElementById('chips-label').hidden = false;
    document.getElementById('welcome-chips').innerHTML = chips(res.items.map(i => i.style_name));
  }).catch(() => {});

  /* ---------- AI status pill ---------- */
  const pill = document.getElementById('ai-pill');
  const pillText = document.getElementById('ai-text');
  async function checkAI() {
    try {
      const s = await api('/api/ai/status');
      pill.classList.remove('pill-on', 'pill-warn');
      if (s.online && s.model_installed) { pill.classList.add('pill-on'); pillText.textContent = `AI ready - ${s.model}`; }
      else { pill.classList.add('pill-warn'); pillText.textContent = s.enabled ? (s.online ? 'AI model missing' : 'AI offline') : 'AI off'; }
      pill.title = s.message;
    } catch (e) {
      pill.classList.add('pill-warn'); pillText.textContent = 'Server offline'; pill.title = e.message;
    }
  }
  checkAI();
  setInterval(checkAI, 30000);

  /* ---------- voice search (browser speech recognition) ---------- */
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognizer = null;
  let listening = false;

  const VOICE_ERRORS = {
    'not-allowed': 'Microphone access was blocked. Allow the microphone for this site in the browser address bar.',
    'service-not-allowed': 'Microphone access was blocked. Allow the microphone for this site in the browser address bar.',
    'no-speech': 'I did not hear anything. Tap the microphone and say the style name again.',
    'audio-capture': 'No microphone was found. Plug one in and try again.',
    'network': 'Voice recognition needs an internet connection in Chrome and Edge. You can still type the style name.',
    'language-not-supported': 'This voice language is not supported by your browser.',
  };

  function stopListening() {
    listening = false;
    micBtn.classList.remove('listening');
    micBtn.setAttribute('aria-pressed', 'false');
  }

  if (!Recognition) {
    micBtn.disabled = true;
    micBtn.title = 'Voice search needs Chrome or Edge';
    hint.textContent = 'Voice search is not available in this browser. Use Chrome or Edge, or type the style name.';
  } else {
    micBtn.addEventListener('click', () => {
      if (listening) { recognizer && recognizer.stop(); return; }
      recognizer = new Recognition();
      recognizer.lang = langSel.value;
      recognizer.interimResults = true;
      recognizer.maxAlternatives = 1;
      recognizer.continuous = false;
      let finalText = '';
      recognizer.onstart = () => {
        listening = true;
        micBtn.classList.add('listening');
        micBtn.setAttribute('aria-pressed', 'true');
        hint.textContent = 'Listening... say the style name.';
      };
      recognizer.onresult = ev => {
        let interim = '';
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const piece = ev.results[i][0].transcript;
          if (ev.results[i].isFinal) finalText += piece; else interim += piece;
        }
        input.value = (finalText || interim).trim();
      };
      recognizer.onerror = ev => {
        stopListening();
        hint.textContent = VOICE_ERRORS[ev.error] || `Voice search stopped (${ev.error}).`;
        if (ev.error !== 'aborted') toast(hint.textContent, 'err', 6000);
      };
      recognizer.onend = () => {
        const heard = (finalText || input.value).trim().replace(/[.,!?]+$/, '');
        const wasListening = listening;
        stopListening();
        if (wasListening && heard) { hint.textContent = `Heard: "${heard}"`; ask(heard); }
        else if (wasListening) hint.textContent = VOICE_ERRORS['no-speech'];
      };
      try { recognizer.start(); } catch (e) { stopListening(); }
    });
  }
})();
