import { Pen, grain } from './ink.js';
import { draw } from './night.js';
import * as story from './play.js';

const find = s => document.querySelector(s);
const all = s => [...document.querySelectorAll(s)];
const reduce = matchMedia('(prefers-reduced-motion: reduce)');
const number = n => n.toLocaleString('en-US', { maximumFractionDigits: 1 });
function el(tag, text, cls) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function highlight(list, key, value) {
  list.forEach(b => b.setAttribute('aria-pressed', b.dataset[key] === String(value)));
}
function setupDialogs() {
  const film = find('#film'), video = find('video'), proof = find('#proof');
  if (typeof film.showModal !== 'function') return;
  const evidence = {
    write: ['The first model call', 'The first input has 524,959 cache writes. This is part of 574,370 input tokens.'],
    answer: ['The same trace, opened in Transcript', 'The visible words are the start of the response. The rest is private.'],
    hour: ['One conversation, grouped by time away', 'The vertical axis is the share of first calls flagged cold. More than 20,000 input tokens and fewer than half read from cache.'],
    'book-hour': ['18 of the 80 timed chats', 'Sentry averages the two cache-write counts at each planned wait. The table shows the last warm pair and the first cold pair.'],
    'failed-tool': ['First attempt · Case 21', 'The tool failed. The local exception showed that the model had requested an unknown source.'],
    'fixed-tool': ['Same input, deterministic lookup', 'Python checked the configured source. The sorter still flagged a quiet case.'],
    replay: ['Case 54 · Saved sources', 'Two lookups and one model call. 946 input tokens, 52 output tokens.'],
    demo: ['First run · Arrival trace', 'Two tools ran and the local model used 568 tokens.'],
    'trace-arrival': ['1 / Mail arrives', 'Two lookups found three items. One was already known. Ranking the other two used 559 input and 9 output tokens.'],
    'trace-repeat': ['2 / Ask again', 'Both lookups succeeded. All three items were familiar. No model call was needed.'],
    'trace-outage': ['3 / Lose mail access', 'The second lookup failed in 0.35 ms. The agent and the tool both report the failure. This check also used zero model tokens.'],
    'trace-recovery': ['4 / Restore mail', 'After the mailbox returned, the local model ranked one new item using 537 input and 5 output tokens.'],
    'conversation-before': ['Before · Agent rows only', 'The four traces were grouped together. The model and tool rows were missing.'],
    'conversation-after': ['After · ID on the current scope', 'A fresh run reports two calls and 1.1K tokens. The CLI counted 568 + 542.'],
    'mailbox-down': ['Outage · Missing file', 'The second look tool failed. The agent returned “Check incomplete.”']
  };
  function watch(userAction) {
    film.showModal();
    if (userAction) video.play().catch(() => {}); // Native controls are always available.
    else video.load();
  }
  find('#watch').onclick = event => { event.preventDefault(); watch(true); };
  film.onclose = () => { video.pause(); };
  all('[data-proof]').forEach(link => {
    link.onclick = e => {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const info = evidence[link.href.split('/').pop().split('.')[0]];
      if (!info) return;
      e.preventDefault();
      find('#proof-title').textContent = info[0];
      find('#evidence').src = link.href;
      find('#evidence').alt = find('#note').textContent = info[1];
      find('#full').href = link.href;
      proof.showModal();
    };
  });
  all('dialog').forEach(d => {
    d.querySelector('[data-close]').onclick = () => d.close();
    d.onclick = e => {
      if (e.target !== d) return;
      const r = d.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) d.close();
    };
  });
  if (new URLSearchParams(location.search).has('watch')) {
    video.poster = 'poster.jpg';
    video.preload = 'metadata';
    watch(false);
  }
}

function illustration() {
  const canvas = find('#scene'), c = canvas.getContext('2d'), pen = new Pen(c);
  const texture = grain(800, 450);
  const pause = find('#pause'), buttons = all('[data-act]');
  const descriptions = {
    cold: 'The giant wakes up, reads the stack and replies “Nothing new, bro.”',
    quiet: 'The doorman checks the mail and finds nothing new. The giant sleeps.',
    news: 'The doorman finds the shortlist notice and hands it to the visitor. The giant sleeps.'
  };
  let time = 2, position = 0, act = null, playing = !reduce.matches, onscreen = true, last = 0, frame = 0;
  const duration = () => act === 'cold' ? story.COLD : story.DOOR;
  function paint() {
    const {s, cam} = act === null ? story.cold(1.36, {away:175.41})
      : act === 'cold' ? story.cold(position, {away:175.41})
      : story.door(position, {news: act === 'news' ? 'Shortlisted!' : null});
    if (s.bubbles[0] && (!act || position < 2.15)) {
      s.bubbles[0].size = 44;
      s.bubbles[0].at = [206, 561];
    }
    if (!act || act === 'cold' && position < 2.65) s.tag = '524,959';
    if (!act) { s.guest.wave = .78 + Math.sin(time * 1.4) * .19; s.man.look = [-.77, 0]; }
    c.save();
    c.translate(800,450); c.scale(cam.z,cam.z); c.translate(-cam.x,-cam.y);
    draw(pen,s,time);
    c.restore();
    c.save(); c.globalCompositeOperation='multiply'; c.drawImage(texture,0,0,1600,900); c.restore();
    find('#progress').style.width = (act ? 100 * position / duration() : 0) + '%';
  }
  function icon() {
    const label = playing ? 'Pause animation' : 'Play animation';
    pause.setAttribute('aria-label',label);
    pause.title = label;
    pause.querySelector('path').setAttribute('d', playing ? 'M0 0h4v14H0zm8 0h4v14H8z' : 'M0 0v14l12-7z');
  }
  function animate(now) {
    frame = 0;
    if (!playing || !onscreen || document.hidden || document.querySelector('dialog[open]')) return;
    if (!last || now - last >= (act ? 50 : 143)) {
      const step = last ? Math.min(.18,(now-last)/1000) : 0;
      last = now; time += step; position += step;
      if (act && position >= duration()) {
        act = null;
        highlight(buttons, 'act', '');
        if (reduce.matches) playing = false;
        icon();
      }
      paint();
    }
    if (playing) frame = requestAnimationFrame(animate);
  }
  function resume() {
    if (frame) cancelAnimationFrame(frame);
    last = 0;
    frame = requestAnimationFrame(animate);
    icon();
  }
  pause.hidden = false;
  pause.onclick = () => { playing = !playing; resume(); };
  buttons.forEach(b => b.onclick = () => {
    act = b.dataset.act; position = .08;
    find('#narrative').textContent = descriptions[act];
    highlight(buttons, 'act', act);
    playing = true; resume();
  });
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => { onscreen = entry.isIntersecting; resume(); }).observe(canvas);
  }
  document.addEventListener('visibilitychange',resume);
  reduce.addEventListener('change', () => { playing = !reduce.matches; resume(); });
  all('dialog').forEach(d => d.addEventListener('close',resume));
  document.fonts.ready.then(paint);
  paint(); resume();
}

function experiment(rows) {
  const choices = all('[data-ttl]'), slider = find('#wait'), chart = find('#chart');
  let trials, groups;
  const mean = (a,k) => a.reduce((s,v) => s + v[k],0)/a.length;
  function select(ix) {
    const [plan, pair] = groups[ix];
    const blurb = plan.toFixed(2) + ' minutes, ' + number(mean(pair,'write')) + ' tokens written';
    slider.value = ix;
    slider.setAttribute('aria-valuetext',blurb);
    highlight([...chart.children], 'index', ix);
    const result = find('#result');
    result.replaceChildren();
    for (const [value,label] of [
      [plan.toFixed(2) + ' min', 'planned wait'],
      [number(mean(pair,'write')), 'mean writes'],
      [number(mean(pair,'read')), 'mean reads']
    ]) {
      const field = el('span','');
      field.append(el('strong',value),label);
      result.append(field);
    }
    const waits = pair.map(r => r.wait.toFixed(2)).join(', ');
    find('#finding').textContent = pair.length + ' trials. Estimated waits in minutes: ' + waits +
      '. Reported API time in ms: ' + pair.map(r => r.ms).join(', ') + '.';
  }
  function setting(ttl) {
    highlight(choices, 'ttl', ttl);
    trials = rows.filter(r => r.ttl === ttl);
    groups = [...new Set(trials.map(r => r.planned))].sort((a,b)=>a-b).map(t => [t, trials.filter(r => r.planned === t)]);
    slider.max = groups.length - 1;
    chart.replaceChildren();
    groups.forEach(([t,g],i) => {
      const write = mean(g,'write');
      const button = el('button','',mean(g,'read') ? 'warm' : 'cold');
      button.title = t.toFixed(2) + ' minutes · ' + number(write) + ' writes';
      button.setAttribute('aria-label',button.title);
      button.dataset.index = i;
      const bar = el('i','');
      bar.style.height = (write/60000 * 100) + '%';
      button.append(bar);
      button.onclick = () => select(i);
      chart.append(button);
    });
    find('.axes span:first-child').textContent = groups[0][0].toFixed(2);
    find('.axes span:last-child').textContent = groups.at(-1)[0].toFixed(2);
    select(Math.max(0,groups.findIndex(([,g]) => !mean(g,'read'))));
  }
  choices.forEach(b => b.onclick = () => setting(+b.dataset.ttl));
  slider.oninput = () => select(+slider.value);
  setting(60);
  find('#lab').hidden = false;
}

function recordedRun(data) {
  const answers = data.filter(e=>e.kind==='result');
  const turns = all('[data-turn]'), c = find('#calls'), state = find('#state'), summary = find('#receipt');
  const reply = find('#reply');
  const labels = {priority:'Read first',unchanged:'Unchanged',incomplete:'Incomplete',review:'Review'};
  let active=0, timers=[];
  function turn(index, replay) {
    timers.forEach(clearTimeout);
    timers = [];
    active=index;
    const result = answers[index];
    const i = data.findIndex(e => e.kind === 'ask' && e.mode === result.mode);
    const events = data.slice(i+1, data.indexOf(result)+1);
    highlight(turns,'turn',index);
    find('#id').textContent = 'Trace ' + result.trace;
    find('#turn-proof').href = 'evidence/trace-' + result.mode + '.jpg';
    find('#turn-proof').setAttribute('aria-label', 'Open this Sentry trace for ' + result.mode);
    c.replaceChildren();
    state.className='mono'; state.textContent='Checking…';
    summary.textContent=''; reply.textContent='';
    function render(e) {
      if (e.kind === 'tool') {
        const row = el('div','look / ' + e.name);
        row.append(el('b', e.failed ? 'Failed' : e.count + ' found', e.failed ? 'error' : ''));
        c.append(row);
        if (e === events.at(-2) && result.usage.calls) state.textContent='Sorting locally…';
      } else if (e.kind === 'result') {
        const u = e.usage;
        summary.textContent = u.calls + ' model call' + (u.calls===1?'':'s') + ' · ' + e.elapsed.toFixed(3) +
          ' s\n' + u.input + ' in · ' + u.output + ' out';
        state.textContent = labels[e.status].toUpperCase();
        if (e.closed) state.classList.add('error');
        reply.textContent=e.text;
      }
    }
    for (const event of events) {
      if (replay) timers.push(setTimeout(() => render(event), 1000 * (event.at-data[i].at)));
      else render(event);
    }
  }
  turns.forEach(b => b.onclick = () => turn(+b.dataset.turn,true));
  find('#again').onclick = () => turn(active,true);
  find('#run').hidden = false;
  find('#replay-fallback').hidden = true;
  const linked = answers.findIndex(r => r.mode === new URLSearchParams(location.search).get('turn'));
  turn(linked < 0 ? 0 : linked,false);
  if (location.hash === '#compare') find('#compare').open = true;
}

function score(rows) {
  const updates = rows.filter(r => r.truth === 'update');
  const group = all('[data-method]'), dots=find('#dots');
  const descriptions = {
    first:'The first agent wrote an answer and chose where to look. It flagged 18 of 23 quiet cases. Two tool errors left no answer, one on each type of case.',
    source:'No ranking. Show up to 15 unfamiliar items in source order, 300 characters each. This baseline has no priority flag. It also caught all 16 clues outside the development set.',
    ranked:'Up to three priorities at 260 characters, followed by 12 short previews of 70 characters. 33 clues were in priority items. Another 19 were visible in the list.',
    expanded:'The same saved ranking with 300 characters per item. 33 clues were in priority items, 26 in the list. All eight gains over source order came from development cases.'
  };
  let current = 0;
  function method(key) {
    highlight(group,'method',key);
    const word = {top:'Priority',listed:'In list',miss:'Miss',error:'Error'};
    const good = updates.filter(r => ['top','listed'].includes(r[key])).length;
    find('#total').replaceChildren(el('b',good + ' / ' + updates.length),'update clues visible');
    find('#explanation').textContent=descriptions[key];
    dots.replaceChildren();
    function inspect(i) {
      current = i;
      highlight([...dots.children],'index',i);
      const r = updates[i];
      find('#case').textContent='Case ' + r.case + ' · ' + word[r[key]] + ' · ' + r.checked + ' source items · ' +
        (r.split === 'practice' ? 'Development' : 'Other cases');
    }
    updates.forEach((r,i) => {
      const b=el('button','',r[key]);
      b.dataset.index=i;
      b.title='Case ' + r.case + ' · ' + word[r[key]];
      b.setAttribute('aria-label', b.title);
      b.onclick=()=>inspect(i);
      b.onfocus=()=>inspect(i);
      b.onkeydown=e=>{
        const width = matchMedia('(max-width:600px)').matches ? 10 : 12;
        const diff = {ArrowUp:-width,ArrowDown:width,ArrowLeft:-1,ArrowRight:1}[e.key];
        if (diff) {
          e.preventDefault();
          dots.children[(i+diff+updates.length)%updates.length].focus();
        }
      };
      dots.append(b);
    });
    inspect(current);
  }
  group.forEach(b=>b.onclick=()=>method(b.dataset.method));
  method('expanded');
  find('#scores').hidden=false;
}

setupDialogs();
illustration();
for (const [file, render] of [['timings',experiment],['session',recordedRun],['replay',score]]) {
  fetch('data/' + file + '.json').then(r => {
    if (!r.ok) throw Error('Cannot load ' + file);
    return r.json();
  }).then(render).catch(() => {
    const p = el('p','The interactive view could not load. ');
    const a = el('a','Open the data file.');
    a.href = 'data/' + file + '.json';
    p.append(a);
    find({timings:'#lab',session:'#run',replay:'#scores'}[file]).after(p);
  });
}
