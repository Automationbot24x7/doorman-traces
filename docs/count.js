// This module has no network or storage dependencies. Values are USD per million
// tokens in the experiment, in order: fresh, 5m write, 1h write, read, output.
const prices = new Map([
  ['claude-opus-5-5', [4, 5, 8, 0.2, 20]],
  ['claude-haiku-5-5', [0.1, 0.125, 0.2, 0.01, 0.5]]
]);
const status = /^(?!.*(pending|progress|\bstarts?\b|catch|project|deadline|paid|\bdue\b|http|other free))(so |ok |hi |hey |and )*(any\b|anything\b|news\b|update|updates|new\b|status|winner|win or|annouc|announc|check again|what('s| is)? new|results?\b|got any|is there any|are there any)/i;
const tokens = x => Number.isSafeInteger(x) && x > 0 ? x : 0;
const maxLine = 8_000_000;

export function cost(model, usage) {
  const id = String(model || '').replace(/-\d{8}$/, '');
  const pricesHere = prices.get(id);
  if (!pricesHere) return null;
  const fresh = tokens(usage.input_tokens), read = tokens(usage.cache_read_input_tokens);
  const created = tokens(usage.cache_creation_input_tokens);
  const m5 = tokens(usage.cache_creation?.ephemeral_5m_input_tokens);
  const h1 = tokens(usage.cache_creation?.ephemeral_1h_input_tokens);
  // When only an aggregate write count is available, use the 1-hour rate.
  const assumed = Math.max(0, created - m5 - h1);
  const multiplier = id === 'claude-haiku-5-5' && fresh + read + created > 100000 ? 5 : 1;
  const [a,b,c,d,e] = pricesHere.map(n => n * multiplier / 1e6);
  const write = m5*b + (h1 + assumed)*c;
  return {write, assumed, total:write + fresh*a + read*d + tokens(usage.output_tokens)*e};
}

export class Counter {
  constructor() {
    this.current = null;
    this.pending = null;
    this.done = new Set();
    this.lastEnd = null;
    this.totals = {
      calls:0, turns:0, value:0, unpriced:0, cold:0, late:0,
      written:0, writeValue:0, assumed:0, questions:0, coldQuestions:0,
      questionWrites:0, largest:0, skipped:0
    };
  }

  line(raw) {
    if (!raw.trim()) return;
    if (raw.length > maxLine) { this.totals.skipped++; return; }
    let d;
    try { d = JSON.parse(raw); } catch { this.totals.skipped++; return; }
    if (!d || d.isSidechain || !['user','assistant'].includes(d.type)) return;
    const t = Date.parse(d.timestamp);
    if (!Number.isFinite(t)) { this.totals.skipped++; return; }
    const m = d.message || {};
    if (d.type === 'assistant') {
      if (!m.usage || !m.id || this.done.has(m.id) || m.model === '<synthetic>') return;
      if (this.pending && this.pending.id !== m.id) this.close();
      // The last fragment for this call ID contains the cumulative token counts.
      this.pending = {id:m.id, model:m.model, usage:m.usage, time:t};
      return;
    }
    const content = m.content;
    if (d.isMeta || d.isCompactSummary) return;
    if (Array.isArray(content) && content.some(x=>x?.type === 'tool_result')) return;
    this.close();
    let question = typeof content === 'string' ? content : Array.isArray(content)
      ? content.map(x=>x?.text || '').join(' ') : '';
    question = question.replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g,'').replace(/\s+/g,' ').trim();
    const human = d.turnOrigin === undefined || d.turnOrigin === 'human';
    this.current = {
      first:true, human, ask:human && question.length <= 45 && status.test(question),
      away:this.lastEnd === null || this.lastEnd > t ? null : (t-this.lastEnd)/60000
    };
  }

  close() {
    const m = this.pending, turn = this.current;
    if (!m) return;
    this.pending = null;
    this.done.add(m.id);
    this.lastEnd = m.time;
    const u = m.usage, totals = this.totals;
    const read = tokens(u.cache_read_input_tokens), wrote = tokens(u.cache_creation_input_tokens);
    const size = tokens(u.input_tokens) + read + wrote;
    if (!turn || !size) return;
    const v = cost(m.model, u);
    totals.calls++;
    if (v) { totals.value += v.total; totals.assumed += v.assumed; }
    else totals.unpriced++;
    if (!turn.first) return;
    turn.first = false;
    totals.turns++;
    if (turn.ask) totals.questions++;
    if (turn.away === null || size <= 20000 || read >= size/2) return;
    totals.cold++;
    totals.written += wrote;
    if (v) totals.writeValue += v.write;
    totals.largest = Math.max(totals.largest,wrote);
    if (turn.human && turn.away > 60) totals.late++;
    if (turn.ask) {
      totals.coldQuestions++;
      totals.questionWrites += wrote;
    }
  }
  sum() {
    this.close();
    return {...this.totals};
  }
}

export async function countFile(file, progress = () => {}) {
  const counter = new Counter();
  const reader = file.stream().pipeThrough(new TextDecoderStream()).getReader();
  let part = '', overflow = false, seen = 0, last = 0;
  function fragment(text, end) {
    if (part.length + text.length > maxLine) { overflow = true; part = ''; }
    if (!overflow) part += text;
    if (!end) return;
    if (overflow) counter.totals.skipped++;
    else counter.line(part);
    part = '';
    overflow = false;
  }
  try {
    for (;;) {
      const {value,done} = await reader.read();
      if (done) break;
      seen += value.length;
      let at=0, i;
      while ((i = value.indexOf('\n',at)) !== -1) {
        fragment(value.slice(at,i),true);
        at = i+1;
      }
      fragment(value.slice(at),false);
      if (seen - last > 1500000) {
        last = seen;
        progress(Math.min(.99,seen / file.size));
        await new Promise(resolve=>setTimeout(resolve,0));
      }
    }
    fragment('',true);
    progress(1);
    return counter.sum();
  } finally { reader.releaseLock(); }
}
