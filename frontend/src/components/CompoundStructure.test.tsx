import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { CompoundStructure } from './CompoundStructure'

const NativeURL = URL

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      structureImage: vi.fn(),
    },
  }
})

describe('CompoundStructure', () => {
  beforeEach(() => {
    vi.mocked(api.structureImage).mockResolvedValue(
      new Blob(['<svg xmlns="http://www.w3.org/2000/svg"></svg>'], {
        type: 'image/svg+xml',
      }),
    )
    vi.stubGlobal(
      'URL',
      class extends NativeURL {
        static createObjectURL = vi.fn(() => 'blob:compound-structure')
        static revokeObjectURL = vi.fn()
      },
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('opens a larger structure preview on hover', async () => {
    render(<CompoundStructure cimsId={321} status="VALID" />)
    const preview = await screen.findByLabelText(
      'Chemical structure preview for CIMS 321',
    )
    await screen.findByAltText('Structure for CIMS 321')

    fireEvent.mouseEnter(preview)

    const popup = await screen.findByRole('tooltip')
    expect(
      popup.querySelector(
        'img[alt="Enlarged structure for CIMS 321"]',
      ),
    ).toBeInTheDocument()

    fireEvent.mouseLeave(preview)
    await waitFor(() =>
      expect(screen.queryByRole('tooltip')).not.toBeInTheDocument(),
    )
  })

  it('supports focus preview and Escape dismissal', async () => {
    render(<CompoundStructure cimsId={654} status="VALID" />)
    const preview = await screen.findByLabelText(
      'Chemical structure preview for CIMS 654',
    )
    await screen.findByAltText('Structure for CIMS 654')

    fireEvent.focus(preview)
    expect(await screen.findByRole('tooltip')).toBeInTheDocument()

    fireEvent.keyDown(preview, { key: 'Escape' })
    await waitFor(() =>
      expect(screen.queryByRole('tooltip')).not.toBeInTheDocument(),
    )
  })

  it('does not create a hover target when no structure is available', () => {
    render(<CompoundStructure cimsId={987} status="MISSING" />)

    const preview = screen.getByLabelText('Chemical structure missing')
    expect(preview).not.toHaveAttribute('tabindex')
    fireEvent.mouseEnter(preview)
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument()
    expect(api.structureImage).not.toHaveBeenCalledWith(
      987,
      expect.any(Number),
      expect.any(Number),
    )
  })
})
