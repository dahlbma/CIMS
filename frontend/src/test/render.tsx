import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import type { ReactNode } from 'react'

export function renderRoute(node: ReactNode, path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>{node}</MemoryRouter>,
  )
}
