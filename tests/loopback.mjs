import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {api, verifyVersion} from '../web/src/api/client.ts'
const {base, code, restart} = JSON.parse(readFileSync(0, 'utf8'))
const network = globalThis.fetch
let cookie = ''
globalThis.fetch = async (path, options = {}) => {
  const response = await network(base + path, {...options, headers: {...options.headers, Origin: base, Cookie: cookie}})
  if (response.headers.has("set-cookie")) cookie=response.headers.get("set-cookie").split(";")[0]
  return response
}
assert.throws(() => verifyVersion(2), /incompatível/)
verifyVersion((await api.health()).schema_version)
await assert.rejects(api.runs(), e => e.status === 401)
await api.pair({code})
const follow = async id => {
  const response=await fetch('/api/v1/runs/'+id+'/events')
  const events=(await response.text()).split('\n').filter(s=>s.startsWith('data: ')).map(s=>JSON.parse(s.slice(6)))
  assert.equal(events.at(-1).type,'end')
  assert(events.every(e=>e.run_id===id))
  return events.at(-1).data.status
}
if (!restart) {
  const left=(await api.submit({key:"first"})).run_id
  const right=(await api.submit({key:"second",policy:"fifo"})).run_id
  const study={settings:{policy:"contextual",paired_with:"lru"}}
  const {sha256}=await api.plan(study)
  const queued=await api.launch({key:"study",study,sha256})
  await api.cancel(queued.run_id)
  assert.equal(await follow(queued.run_id),"cancelled")
  for(const id of [left,right]) assert.equal(await follow(id),"succeeded")
  assert.equal((await api.summary(left)).metrics.hits,3)
  assert.equal((await api.comparison({left,right})).incompatible.length,0)
}
const page=await api.runs()
assert.equal(page.items.filter(r=>r.status==='succeeded').length,2)
assert.equal(page.items.filter(r=>r.status==='cancelled').length,1)
console.log("ok")
