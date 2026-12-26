import { countFile } from './count.js';

const byId = id => document.getElementById(id);
const sample = byId('sample'), pick = byId('pick'), log = byId('log');
const msg = byId('message'), report = byId('report');
const usd = new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'});
const format = n => n.toLocaleString('en-US');

function fixture() {
  const ask = (stamp,content) => ({type:'user',turnOrigin:'human',timestamp:stamp,message:{content}});
  const answer = (stamp,id,read,written) => ({
    type:'assistant',timestamp:stamp,
    message:{id,model:'claude-opus-5-5',usage:{input_tokens:4,cache_read_input_tokens:read,
      cache_creation_input_tokens:written,cache_creation:{ephemeral_1h_input_tokens:written},output_tokens:20}}
  });
  return new Blob([[
    ask('2026-12-24T10:00:00Z','Remember the fictional Lantern Jam.'),
    answer('2026-12-24T10:00:03Z','one',0,36000),
    ask('2026-12-24T10:10:00Z','Any news?'),
    answer('2026-12-24T10:10:02Z','two',36000,34),
    ask('2026-12-24T11:27:00Z','Any news?'),
    answer('2026-12-24T11:27:02Z','three',0,37500)
  ].map(row=>JSON.stringify(row)).join('\n')],{type:'application/x-ndjson'});
}
function clear() {
  report.hidden = true;
  byId('metrics').replaceChildren();
  byId('notice').textContent = msg.textContent = log.value = '';
}
async function scan(file, demo) {
  clear();
  pick.disabled = sample.disabled = true;
  msg.textContent = 'Reading locally…';
  try {
    const s = await countFile(file, p => { msg.textContent = 'Reading locally… ' + Math.floor(p*100) + '%'; });
    if (!s.calls) {
      msg.textContent = 'No usable calls found. Choose a Claude Code JSONL conversation with timestamps, user turns and assistant usage.';
      return;
    }
    byId('source').textContent = demo ? 'Fictional sample' : 'Your log';
    const rows = [
      ['Turns / model calls',format(s.turns)+' / '+format(s.calls)],
      ['Cold first calls',format(s.cold)],
      ['After an hour away',format(s.late)],
      ['Tokens written on cold starts',format(s.written)],
      ['Largest cold write',format(s.largest)],
      ['Cold status checks',format(s.coldQuestions)+' of '+format(s.questions)],
      ['Writes on those checks',format(s.questionWrites)],
      ['Cold write list value',s.unpriced===s.calls ? 'Unavailable' : usd.format(s.writeValue)]
    ];
    for (const [title,value] of rows) {
      const row = document.createElement('div');
      const label = document.createElement('dt');
      label.textContent = title;
      const result = document.createElement('dd');
      result.textContent = value;
      row.append(label,result);
      if (title.startsWith('Tokens written')) row.className = 'written';
      byId('metrics').append(row);
    }
    const warnings = ['List prices only.'];
    if (s.unpriced) warnings.push(format(s.unpriced)+' calls had unknown rates and are excluded from the dollar estimate.');
    if (s.assumed) warnings.push('Used the one-hour rate for unspecified writes.');
    if (s.skipped) warnings.push(format(s.skipped)+' lines were invalid or over 8 million characters.');
    byId('notice').textContent = warnings.join(' ');
    report.hidden = false;
    msg.textContent = demo ? 'Three sample turns. The last question comes 77 minutes after the previous reply.' : 'Counted in your browser. The file stayed on your device.';
  } catch {
    msg.textContent = 'Could not read this file. Try one uncompressed UTF-8 JSONL file in a recent browser.';
  } finally { pick.disabled = sample.disabled = false; }
}
pick.onclick = () => log.click();
log.onchange = () => { if (log.files.length) scan(log.files[0],false); };
sample.onclick = () => scan(fixture(),true);
byId('clear').onclick = () => { clear(); msg.textContent='Results cleared.'; pick.focus(); };
