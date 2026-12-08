import { lazy, Suspense } from 'react'
import type { Ketcher } from 'ketcher-core'
import { LoadingState } from './States'

const KetcherEditor = lazy(async () => {
  const module = await import('./KetcherEditor')
  return { default: module.KetcherEditor }
})

export function LazyKetcherEditor(props: {
  initialStructure?: string | null
  onReady: (ketcher: Ketcher) => void
  onError: (message: string) => void
}) {
  return (
    <Suspense
      fallback={
        <div className="editor-loading">
          <LoadingState label="Loading the structure editor…" />
        </div>
      }
    >
      <KetcherEditor {...props} />
    </Suspense>
  )
}
