import { useCallback, useEffect, useState } from 'react'

type ResourceState<T> = {
  data: T | null
  error: Error | null
  isLoading: boolean
  reload: () => void
}

export function useResource<T>(
  loader: () => Promise<T>,
  dependencies: readonly unknown[],
): ResourceState<T> {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [revision, setRevision] = useState(0)

  const reload = useCallback(() => {
    setRevision((current) => current + 1)
  }, [])

  useEffect(() => {
    let active = true
    Promise.resolve().then(() => {
      if (!active) return
      setIsLoading(true)
      setError(null)
    })
    loader()
      .then((value) => {
        if (active) setData(value)
      })
      .catch((caught) => {
        if (active) {
          setError(
            caught instanceof Error
              ? caught
              : new Error('The request failed.'),
          )
        }
      })
      .finally(() => {
        if (active) setIsLoading(false)
      })
    return () => {
      active = false
    }
    // The caller explicitly provides the dependency list.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...dependencies, revision])

  return { data, error, isLoading, reload }
}
