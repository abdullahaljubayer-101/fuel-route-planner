import { useEffect, useState } from 'react'

export function ShareButton({ url }: { url: string }) {
  const [copied, setCopied] = useState<'idle' | 'copied' | 'failed'>('idle')

  useEffect(() => {
    if (copied === 'idle') return
    const timer = window.setTimeout(() => setCopied('idle'), 2500)
    return () => window.clearTimeout(timer)
  }, [copied])

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setCopied('copied')
    } catch {
      setCopied('failed')
    }
  }

  return (
    <div className="share">
      <button type="button" className="secondary" onClick={copy}>
        Copy share link
      </button>
      <output className="share-status">
        {copied === 'copied' && 'Link copied'}
        {copied === 'failed' && 'Copy failed: use the address bar'}
      </output>
    </div>
  )
}
