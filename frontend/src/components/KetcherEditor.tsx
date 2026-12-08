import { useEffect, useMemo, useState } from 'react'
import type { Ketcher } from 'ketcher-core'
import { Editor } from 'ketcher-react'
import { StandaloneStructServiceProvider } from 'ketcher-standalone'
import 'ketcher-react/dist/index.css'

export function KetcherEditor({
  initialStructure,
  onReady,
  onError,
}: {
  initialStructure?: string | null
  onReady: (ketcher: Ketcher) => void
  onError: (message: string) => void
}) {
  const serviceProvider = useMemo(
    () => new StandaloneStructServiceProvider(),
    [],
  )
  const [editor, setEditor] = useState<Ketcher | null>(null)

  useEffect(() => {
    if (!editor) return
    let active = true
    const initialize = async () => {
      if (initialStructure) {
        await editor.setMolecule(initialStructure)
        await editor.layout()
      }
      if (active) onReady(editor)
    }
    void initialize()
      .catch((error: unknown) => {
        if (active) {
          onError(
            error instanceof Error
              ? `Unable to load structure: ${error.message}`
              : 'Unable to load the selected structure.',
          )
        }
        if (active) onReady(editor)
      })
    return () => {
      active = false
    }
  }, [editor, initialStructure, onError, onReady])

  return (
    <div className="ketcher-host">
      <Editor
        staticResourcesUrl={import.meta.env.BASE_URL}
        structServiceProvider={serviceProvider}
        disableMacromoleculesEditor
        errorHandler={onError}
        onInit={(ketcher) => {
          setEditor(ketcher)
        }}
      />
    </div>
  )
}
