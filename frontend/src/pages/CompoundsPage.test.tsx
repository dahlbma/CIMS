import { fireEvent, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { CompoundsPage } from './CompoundsPage'
import { renderRoute } from '../test/render'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      compounds: vi.fn(),
    },
  }
})

const mockedCompounds = vi.mocked(api.compounds)

describe('CompoundsPage', () => {
  beforeEach(() => {
    mockedCompounds.mockResolvedValue({
      items: [],
      total: 0,
      limit: 25,
      offset: 0,
    })
  })

  it('submits a compound search and resets paging', async () => {
    renderRoute(<CompoundsPage />, '/compounds')
    fireEvent.change(screen.getByPlaceholderText('Name, CAS or CIMS ID'), {
      target: { value: '354' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))

    await screen.findByText('No compounds matched')
    expect(mockedCompounds).toHaveBeenLastCalledWith(25, 0, '354')
  })
})
