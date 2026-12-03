// "Ask about this clip": answers questions about one scored clip (lib/clips.ts) from
// TRIBE v2's real per-second prediction (built by research/clip_chat_context.py),
// via any OpenAI-compatible chat endpoint or Cloudflare Workers AI.
//
// Served by app/api/clip-chat/route.node.ts under `next dev` / `next start`, and by
// functions/api/clip-chat.ts on Cloudflare Pages (static export). Server-only env,
// never committed (apps/web/.env.local locally, Pages project settings in prod):
//   CHAT_LLM_BASE_URL  e.g. https://host:8000/v1 (an OpenAI-compatible server)
//   CHAT_LLM_API_KEY
//   CHAT_LLM_MODEL     optional; defaults to the first model the server lists
// With no CHAT_LLM_BASE_URL, an `AI` (Workers AI) binding is used instead.

import { CLIPS, getClip, REGION_KEYS as KEYS, type ClipContext } from './clips'

export type ChatEnv = {
  CHAT_LLM_BASE_URL?: string
  CHAT_LLM_API_KEY?: string
  CHAT_LLM_MODEL?: string
  AI?: { run(model: string, input: Record<string, unknown>): Promise<unknown> }
}

/** Workers AI model used when the AI binding serves the chat. */
const WORKERS_AI_MODEL = '@cf/meta/llama-3.3-70b-instruct-fp8-fast'

const MAX_TURNS = 12
const MAX_CHARS = 800
const MAX_ANSWER_CHARS = 3000

type Turn = { role: 'user' | 'assistant'; content: string }

// One row per second: what's on screen, then each region's value relative to the
// whole cortex at that second (z). Compact so the prompt prefills fast.
function contextTable(clip: ClipContext): string {
  const header = ['sec', 'shot', 'cortexGFP', ...KEYS].join(' | ')
  const rows = Array.from({ length: clip.seconds }, (_, s) => {
    const shot = clip.timeline.findIndex(t => s >= t.from && s < t.to) + 1
    return [
      s,
      shot,
      clip.whole_cortex.global_field_power_per_second[s].toFixed(2),
      ...KEYS.map(k => clip.regions[k].vs_cortex_z[s].toFixed(2)),
    ].join(' | ')
  })
  return [header, ...rows].join('\n')
}

/** Highs and lows computed here, so the model quotes them instead of scanning the table. */
function keyFacts(clip: ClipContext): string {
  const ext = (xs: number[]) => {
    let hi = 0
    let lo = 0
    xs.forEach((v, i) => {
      if (v > xs[hi]) hi = i
      if (v < xs[lo]) lo = i
    })
    return `highest ${xs[hi].toFixed(2)} at ${hi} s, lowest ${xs[lo].toFixed(2)} at ${lo} s`
  }
  return [
    `- overall predicted drive: ${ext(clip.whole_cortex.global_field_power_per_second)}`,
    ...KEYS.map(k => `- ${k} (vs cortex): ${ext(clip.regions[k].vs_cortex_z)}`),
  ].join('\n')
}

// Group results from research/ugc_baseline/RESULTS.md (pre-registered plan, 64 public ads).
// Keep in step with that file; the chat may cite nothing else from the study.
const STUDY_FACTS = `STUDY (our 64-ad baseline; the only study findings you may cite):
- Human-made ads drew about 15% stronger overall predicted drive than AI-made ads across the whole clip (n = 61, p = 0.003). It is a group difference, not a detector: it tells one ad from another only modestly (AUC 0.71).
- Creator-style (UGC) ads scored above polished studio spots on PrePost's composite (p = 0.004).
- Product category (beauty, food, home, tech) made little difference.
- None of it measured views, clicks or sales.`

// Layered answers: a plain lead, the in-depth why (the UI folds it behind
// "Show the science"), then plain edits. ClipChat splits on these labels.
const ANSWER_FORMAT = `ANSWER FORMAT (always, in this order, plain text):
1. One plain sentence a busy marketer understands: everyday words, the second(s), NO numbers, NO region names. Answer what was asked. If the second they ask about is not weak, say so and name the weakest nearby second instead.
2. A new line starting "Why: ", then two to four short sentences: the two or three values that explain it (from the table or KEY FACTS), what changes on screen in that shot, and a STUDY finding only if it bears directly on the question. Do not list every region.
3. A new line starting "Try this: ", then one or two concrete edits to the video in everyday words (a cut, motion, a face, on-screen text, a sound change), each tied to the region it targets. Skip this line only for purely factual questions (e.g. "which second peaks?").
Wording by evidence:
- This clip's table: state it ("predicted visual response drops at 4 s").
- A STUDY finding: "In our study of 64 ads, ...".
- Any edit you suggest is untested: "can", "may", "likely" ("adding motion can lift the visual response").
- Retention or sales: only "may help hold viewers, but that link is untested".
Describe the prediction, never viewers: "the predicted response drops", not "viewers lose attention". Never write "engaged", "interest", "bored" or "hooked".
Target edits at what is LOW in that stretch (see SHOT SUMMARY and the table). Never suggest adding something whose region is already high there.`

/** Per-shot averages and the change from the previous shot, so the model compares shots from numbers, not by eye. */
function shotFacts(clip: ClipContext): string {
  const mean = (xs: number[], from: number, to: number) => {
    const part = xs.slice(from, Math.min(to, clip.seconds))
    return part.reduce((a, b) => a + b, 0) / Math.max(part.length, 1)
  }
  const series: [string, number[]][] = [
    ['overall predicted drive', clip.whole_cortex.global_field_power_per_second],
    ...KEYS.map(k => [k, clip.regions[k].vs_cortex_z] as [string, number[]]),
  ]
  return clip.timeline
    .map((t, i) => {
      const prev = clip.timeline[i - 1]
      const parts = series.map(([name, xs]) => {
        const m = mean(xs, t.from, t.to)
        if (!prev) return `${name} ${m.toFixed(2)}`
        const d = m - mean(xs, prev.from, prev.to)
        // Drive sits on a small scale (~0.1-0.3), so judge it by relative change; regions are z-scores.
        const base = mean(xs, prev.from, prev.to)
        const flat = name === 'overall predicted drive' ? Math.abs(d) < 0.05 * Math.abs(base) : Math.abs(d) < 0.1
        const dir = flat ? 'about the same' : d > 0 ? 'UP' : 'DOWN'
        return `${name} ${m.toFixed(2)} (${dir} vs shot ${i})`
      })
      return `- shot ${i + 1} (${t.from}-${t.to}s): ${parts.join('; ')}`
    })
    .join('\n')
}

/** Weakest and strongest 3-second stretch of overall predicted drive. */
function stretchFacts(clip: ClipContext): string {
  const g = clip.whole_cortex.global_field_power_per_second
  const avg = (i: number) => (g[i] + g[i + 1] + g[i + 2]) / 3
  let lo = 0
  let hi = 0
  for (let i = 0; i + 2 < g.length; i++) {
    if (avg(i) < avg(lo)) lo = i
    if (avg(i) > avg(hi)) hi = i
  }
  return `- weakest 3-second stretch: ${lo}-${lo + 3}s (avg ${avg(lo).toFixed(2)}); strongest: ${hi}-${hi + 3}s (avg ${avg(hi).toFixed(2)})`
}

function systemPrompt(clip: ClipContext, about: string, study: boolean): string {
  return `You are PrePost's clip analyst. You answer questions about ONE video using ONLY the data below: Meta TRIBE v2's predicted cortical response to it. Be concrete: cite seconds and values from the table.

CLIP: ${clip.clip}
ABOUT THIS CLIP: ${about}
SHOTS:
${clip.timeline.map((t, i) => `${i + 1}. ${t.from}-${t.to}s: ${t.shot}`).join('\n')}

REGIONS (what each column is):
${KEYS.map(k => `- ${k}: ${clip.regions[k].area}`).join('\n')}

TABLE: per second, cortexGFP = global field power (spread of the predicted response across the cortex; higher = stronger overall drive). Region columns = that region's predicted response minus the whole-cortex mean at the same second, in cortex SDs (positive = above the cortex average).
${contextTable(clip)}

KEY FACTS (computed from the table; use these for any highest/lowest/peak/strongest question):
${keyFacts(clip)}
${stretchFacts(clip)}

SHOT SUMMARY (averages per shot, computed in code; use these for ANY question about a shot or comparing shots, never work out ranges or directions yourself):
${shotFacts(clip)}

${study ? STUDY_FACTS : 'STUDY: not relevant to this question; do not mention the 64-ad study.'}

${ANSWER_FORMAT}

RULES (non-negotiable; this is shown to scientists):
- Say "predicted response" or "the model predicts", never "the viewer's brain did" or "brain activity". It is a group-average encoding model, not a measurement of anyone.
- The released TRIBE v2 checkpoint predicts the cortical surface only (the paper's subcortical head was not released). It cannot see the nucleus accumbens / ventral striatum, the main reward signal in neuroforecasting work. If asked about reward, wanting or "dopamine", say this.
- Never say the clip WILL get views, retention or engagement. An edit "may help hold viewers" is allowed only as an untested hypothesis, said as one. If asked whether the score predicts performance, say it is unvalidated: our pilot found r = 0.25, p = 0.24, n = 24, and Sahu & Pandey (arXiv:2607.01400, 2026) found TRIBE's signal did not predict YouTube re-watch.
- Only cite the 64-ad study for the findings listed under STUDY. Never attribute anything else to it. Mention it only when the question is about human vs AI, creator vs studio style, product category, or what the study found; otherwise leave it out.
- If asked whether this clip will beat another ad on views, say the study compared predicted response, not views, so it cannot say.
- Timing is approximate: the prediction is BOLD-like, so it is smooth and seconds-scale.
- Regions are Destrieux-atlas approximations of HCP MMP1.0 areas.
- If the table can't answer the question, say so plainly. Never invent numbers.
- Report what the numbers show; don't explain them as feelings or intent ("reduces affective valuation"). If you offer an interpretation, label it a hypothesis.
- Plain text only: no markdown, no backticks, no bold. Call regions by plain name (attention, social...) and cortexGFP "overall predicted drive"; never write column names.
- Under 170 words unless asked for detail.`
}

// Two prompts per clip: with and without the study block. Code decides which, because
// the model cites the study in unrelated answers when it is always present.
const SYSTEM = new Map(
  CLIPS.map(c => [c.slug, { plain: systemPrompt(c.context, c.blurb, false), study: systemPrompt(c.context, c.blurb, true) }]),
)

// Only words that are about what the study measured. Bare "human", "creator", "studio",
// "compare" and "64" are left out: they come up in ordinary single-clip questions.
const STUDY_RE =
  /(?:^|[^a-z])(?:a\.?i\.?|ai[- ]?(?:made|generated))(?![a-z])|\b(?:generated|ugc|polished|categor\w*|stud(?:y|ies)|research|views?|clicks?|sales|benchmark|human[- ]made|humans|made by (?:a )?humans?|64 ads|other ads)\b/i

/** True when the latest question touches what the 64-ad study measured. */
export function asksAboutStudy(question: string): boolean {
  return STUDY_RE.test(question)
}

function badRequest(msg: string) {
  return Response.json({ error: msg }, { status: 400 })
}

function parseTurns(body: unknown): Turn[] | string {
  const msgs = (body as { messages?: unknown })?.messages
  if (!Array.isArray(msgs) || msgs.length === 0) return 'messages must be a non-empty array'
  if (msgs.length > MAX_TURNS) return `at most ${MAX_TURNS} messages`
  const turns: Turn[] = []
  for (const m of msgs) {
    const { role, content } = (m ?? {}) as Partial<Turn>
    if ((role !== 'user' && role !== 'assistant') || typeof content !== 'string') return 'bad message'
    if (role === 'user' && content.length > MAX_CHARS) return `messages are limited to ${MAX_CHARS} characters`
    // Earlier answers can run long when the user asks for detail; keep them, trimmed.
    turns.push({ role, content: role === 'assistant' ? content.slice(0, MAX_ANSWER_CHARS) : content })
  }
  if (turns[turns.length - 1].role !== 'user') return 'last message must be from the user'
  return turns
}

let cachedModel: string | undefined

async function modelId(base: string, key: string, configured?: string): Promise<string> {
  if (configured) return configured
  if (cachedModel) return cachedModel
  const res = await fetch(`${base}/models`, { headers: { Authorization: `Bearer ${key}` } })
  if (!res.ok) throw new Error(`model list failed: ${res.status}`)
  const id = (await res.json())?.data?.[0]?.id
  if (!id) throw new Error('chat server lists no models')
  cachedModel = id as string
  return cachedModel
}

/** Drops any <think>…</think> span from a stream of text chunks. Call flush() at the end. */
function thinkFilter() {
  let inThink = false
  let buf = ''
  const push = (chunk: string): string => {
    buf += chunk
    let out = ''
    for (;;) {
      if (inThink) {
        const end = buf.indexOf('</think>')
        if (end < 0) {
          buf = buf.slice(-8)
          return out
        }
        buf = buf.slice(end + 8)
        inThink = false
      } else {
        const start = buf.indexOf('<think>')
        if (start < 0) {
          // Hold back a possible partial "<think" tag at the end.
          const keep = buf.lastIndexOf('<')
          const safe = keep >= 0 && buf.length - keep < 7 ? keep : buf.length
          out += buf.slice(0, safe)
          buf = buf.slice(safe)
          return out
        }
        out += buf.slice(0, start)
        buf = buf.slice(start + 7)
        inThink = true
      }
    }
  }
  // Text held back as a possible "<think" (e.g. "z <1") is real text once the stream ends.
  const flush = (): string => {
    const rest = inThink ? '' : buf
    buf = ''
    return rest
  }
  return { push, flush }
}

/** OpenAI-style SSE (choices[0].delta.content) or Workers AI SSE ({"response": ...}) to plain text. */
function sseToText(body: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
  const decoder = new TextDecoder()
  const encoder = new TextEncoder()
  const strip = thinkFilter()
  const reader = body.getReader()
  let pending = ''

  return new ReadableStream<Uint8Array>({
    async start(controller) {
      const emit = (text: string) => {
        if (text) controller.enqueue(encoder.encode(text))
      }
      const handle = (line: string) => {
        const data = line.trim()
        if (!data.startsWith('data:')) return
        const payload = data.slice(5).trim()
        if (payload === '[DONE]') return
        try {
          const event = JSON.parse(payload)
          const text = event?.choices?.[0]?.delta?.content ?? event?.response
          if (typeof text === 'string') emit(strip.push(text))
        } catch {
          // ignore keep-alives and partial events
        }
      }
      try {
        for (;;) {
          const { done, value } = await reader.read()
          if (done) break
          pending += decoder.decode(value, { stream: true })
          const lines = pending.split('\n')
          pending = lines.pop() ?? ''
          lines.forEach(handle)
        }
        handle(pending)
        emit(strip.flush())
      } catch {
        // Upstream dropped mid-answer: say so rather than pass off a partial answer.
        try {
          emit(strip.flush() + ' [answer cut off]')
        } catch {
          // the client already went away
        }
      } finally {
        try {
          controller.close()
        } catch {
          // already cancelled by the client
        }
      }
    },
    cancel(reason) {
      return reader.cancel(reason)
    },
  })
}

export async function handleClipChat(req: Request, env: ChatEnv): Promise<Response> {
  const base = env.CHAT_LLM_BASE_URL?.replace(/\/$/, '')
  const key = env.CHAT_LLM_API_KEY
  if (!(base && key) && !env.AI) {
    return Response.json({ error: 'Chat is not configured on this server.' }, { status: 503 })
  }

  const body = await req.json().catch(() => null)
  const slug = (body as { clip?: unknown })?.clip ?? CLIPS[0].slug
  const prompts = typeof slug === 'string' && getClip(slug) ? SYSTEM.get(slug) : undefined
  if (!prompts) return badRequest('unknown clip')
  const turns = parseTurns(body)
  if (typeof turns === 'string') return badRequest(turns)
  // Look at the last two questions so a follow-up ("why is that?") keeps the study facts.
  const recent = turns.filter(t => t.role === 'user').slice(-2)
  const system = recent.some(t => asksAboutStudy(t.content)) ? prompts.study : prompts.plain
  const messages = [{ role: 'system', content: system }, ...turns]

  let upstream: ReadableStream<Uint8Array>
  try {
    if (base && key) {
      const res = await fetch(`${base}/chat/completions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${key}` },
        body: JSON.stringify({
          model: await modelId(base, key, env.CHAT_LLM_MODEL),
          messages,
          stream: true,
          max_tokens: 500,
          temperature: 0.3,
          // Thinking off: vLLM/TabbyAPI read chat_template_kwargs, Ollama reads reasoning_effort.
          chat_template_kwargs: { enable_thinking: false },
          reasoning_effort: 'none',
        }),
        signal: req.signal,
      })
      if (!res.ok || !res.body) {
        return Response.json({ error: `The analysis model returned ${res.status}.` }, { status: 502 })
      }
      upstream = res.body
    } else {
      const out = await env.AI!.run(env.CHAT_LLM_MODEL || WORKERS_AI_MODEL, {
        messages,
        stream: true,
        max_tokens: 500,
        temperature: 0.3,
      })
      if (!(out instanceof ReadableStream)) throw new Error('Workers AI did not stream')
      upstream = out as ReadableStream<Uint8Array>
    }
  } catch {
    return Response.json({ error: 'The analysis model is unreachable right now.' }, { status: 502 })
  }

  return new Response(sseToText(upstream), {
    headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store' },
  })
}
