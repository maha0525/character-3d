/** Run a project's own offscreen WebGL stage, without loading the editor or a user profile. */
import {readFileSync, writeFileSync} from 'node:fs'
import {dirname, join} from 'node:path'
import {pathToFileURL} from 'node:url'
import {spawn} from 'node:child_process'
import {once} from 'node:events'

const [, , manifest, engine, work, selected] = process.argv
const take = JSON.parse(readFileSync(manifest, 'utf8'))
const {studio} = await import(pathToFileURL(join(take.studio, 'server.mjs')))
const worker = readFileSync(new URL('stage.mjs', import.meta.url))
const fit = take.profile.webgl.fit
const pending = new Set()
for (const [begin,end] of JSON.parse(selected))
    for (let index=begin; index<end; index++) pending.add(index)
const start = performance.now()
let done, timer
const result = new Promise(resolve => {done = resolve})
function reset() {
    clearTimeout(timer)
    timer = setTimeout(() => done({error: 'WebGL 出演エンジンが 120 秒以上無応答'}), 120000)
}
const server = await studio(0, async (req, res, path) => {
    if (path === '/worker.mjs' || (fit && path === '/'+fit)) {
        res.writeHead(200, {'Content-Type':'text/javascript'})
        res.end(path === '/worker.mjs' ? worker : readFileSync(take.fit))
        return true
    }
    if (path === '/worker/request') {
        res.end(JSON.stringify({
            profile:take.profile, size:take.size, fps:take.fps,
            samples:take.spans.flatMap(s => Array.from({length:s.frames},(_,j) => s.first+j)
                .filter(i => pending.has(i))
                .map(i => [i, take.poses[i], s.start-s.trim+(i-s.first)/take.fps]))
        }))
        return true
    }
    if (path.startsWith('/api/')) {res.writeHead(404); res.end(); return true}
    if (req.method !== 'POST') return false
    try {
        if (req.headers.origin !== 'http://' + req.headers.host) throw Error('ローカルのレンダリングデータのみ受付可能')
        const buffers = []
        for await (const data of req) buffers.push(data)
        const body = Buffer.concat(buffers)
        const match = path.match(/^\/worker\/image\/(\d+)$/)
        if (match) {
            const idx = Number(match[1])
            if (!pending.has(idx) || body.length < 32 || body.toString('ascii', 1, 4) !== 'PNG')
                throw Error('出演フレームを受信できない: ' + idx)
            writeFileSync(join(dirname(manifest), String(idx).padStart(6, '0') + '.png'),body,{flag:'wx'})
            pending.delete(idx)
            reset()
        } else if (path === '/worker/done') {
            if (pending.size) throw Error('エンジン完了時点で欠損フレームあり')
            done(JSON.parse(body.toString()))
        } else done({error:body.toString().slice(-1600)})
        res.end('ok')
    } catch (e) {
        res.writeHead(400); res.end(); done({error:e.message})
    }
    return true
})
let child, log = ''
try {
    reset()
    child = spawn(engine, [
        '--headless','--no-first-run','--disable-background-networking','--disable-extensions',
        '--enable-gpu','--use-angle=d3d11','--disable-renderer-backgrounding',
        '--user-data-dir=' + join(work,'engine'), '--disk-cache-dir=' + join(work,'cache'),
        '--disk-cache-size=1048576',
        'http://127.0.0.1:' + server.address().port + '/engine.html'
    ], {windowsHide:true,stdio:['ignore','ignore','pipe']})
    child.stderr.on('data', b => {log = (log+b).slice(-1400)})
    child.on('error', e => done({error:e.message}))
    child.on('exit', code => done({error:'出演レンダラーが早期終了: ' + code}))
    const stats = await result
    if (stats.error) throw Error(stats.error + '\n' + log)
    stats.wall = (performance.now()-start)/1000
    console.log('PRESENTER ' + JSON.stringify(stats))
} finally {
    clearTimeout(timer)
    if (child?.pid && child.exitCode == null) {
        const stopped = once(child, 'exit')
        child.kill()
        await stopped
    }
    server.closeAllConnections()
    server.close()
}
