// The way in: finds out what the page was opened for and does it.
import { fail, live, post, reasons } from './page.js'

try {
  const job = await (await fetch('/job')).json()
  if (job.problem) throw new Error(job.problem)
  document.title = job.config?.title ?? document.title
  const { default: run } = await import({ render: './render.js', compare: './compare.js', live: './live.js' }[job.mode])
  const result = await run(job)
  if (!live && !reasons.length) await post('done', JSON.stringify(result))
} catch (error) {
  fail(error)
}
