import assert from 'node:assert/strict';
import test from 'node:test';
import { Counter, cost, countFile } from '../docs/count.js';

const ask = (text, time) => ({
  type:'user', message:{content:text}, timestamp:'2026-12-20T' + time + ':00Z'
});
const answer = (id, time, write, read=0) => ({
  type:'assistant', timestamp:'2026-12-20T' + time + ':01Z',
  message:{id, model:'claude-opus-5-5', usage:{
    input_tokens:4, output_tokens:330,
    cache_creation_input_tokens:write, cache_read_input_tokens:read,
    cache_creation:{ephemeral_1h_input_tokens:write}
  }}
});
const encode = rows => rows.map(x=>JSON.stringify(x)).join('\r\n');

test('The historical first call has 4 fresh tokens and a $4.20 write', () => {
  const v = cost('claude-opus-5-5-20261101',answer('x','16:30',524959,49407).message.usage);
  assert.equal(v.write.toFixed(6),'4.199672');
  assert.equal(v.total.toFixed(2),'4.22');
  assert.equal(cost('unknown',{}),null);
  assert.equal(cost('toString',{}),null);
});

test('Only Haiku inputs over 100k take the long-context rate', () => {
  const u = {cache_creation_input_tokens:100000};
  assert.equal(cost('claude-haiku-5-5',u).assumed,100000);
  assert.equal(cost('claude-haiku-5-5',u).write.toFixed(2),'0.02');
  assert.equal(cost('claude-haiku-5-5',{...u,input_tokens:1}).write.toFixed(2),'0.10');
  assert.equal(cost('claude-haiku-5-5',{...u,cache_creation:{ephemeral_5m_input_tokens:100000}}).write.toFixed(4),'0.0125');
});

test('Fragments, duplicate IDs, non-text parts, cold gaps and no final newline', async () => {
  const message = 'private words go here';
  const rows=[ask(message,'01:00'),answer('A','01:01',60000),
    {...ask('ignored','01:30'),isSidechain:true},
    ask([{type:'text',text:'Any news?'}],'03:55'),
    answer('B','03:56',200),answer('B','03:56',524959,49407),
    ask([{type:'tool_result',content:message}],'03:56'),
    answer('C','03:57',20,575000),answer('A','01:01',60000),
    answer('C','03:57',44,575000)];
  const got=await countFile(new Blob([encode(rows)]));
  assert.equal(got.calls,3);
  assert.equal(got.turns,2);
  assert.equal(got.questions,1);
  assert.equal(got.cold,1);
  assert.equal(got.coldQuestions,1);
  assert.equal(got.late,1);
  assert.equal(got.largest,524959);
  assert.equal(got.questionWrites,524959);
  assert.ok(!JSON.stringify(got).includes(message));
});

test('A bad record and a line over 8M characters do not prevent recovery',async()=>{
  const blob=new Blob(['invalid\n','x'.repeat(8_000_001),'\n',encode([ask('你好','01:00'),answer('A','01:01',81)])]);
  const r = await countFile(blob);
  assert.equal(r.skipped,2);
  assert.equal(r.calls,1);
  assert.equal(r.cold,0);
});

test('No previous call, small context, or at least half cached are excluded',()=>{
  const c = new Counter();
  for (const row of [ask('news','00:00'),answer('1','00:01',52000),
                      ask('news','01:30'),answer('2','01:31',19996),
                      ask('news','03:00'),answer('3','03:01',24996,25000)]) c.line(JSON.stringify(row));
  assert.equal(c.sum().coldQuestions,0);
  assert.equal(c.sum().questions,3);
});

