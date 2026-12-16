import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../auth/context'
import { renderRoute } from '../test/render'
import { AppShell } from './AppShell'

describe('AppShell navigation', () => {
  it('places structure search directly below compounds', () => {
    renderRoute(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'reader', role: 'READER' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <AppShell />
      </AuthContext.Provider>,
      '/compounds',
    )

    const navigationLinks = within(screen.getByRole('navigation'))
      .getAllByRole('link')
      .map((link) => link.textContent)

    expect(navigationLinks.slice(0, 3)).toEqual([
      'Compounds',
      'Structure search',
      'All bottles',
    ])
  })

  it('shows user management and admin navigation to a superuser', () => {
    renderRoute(
      <AuthContext.Provider
        value={{
          principal: { user_code: 'super', role: 'SUPERUSER' },
          isCheckingSession: false,
          signIn: vi.fn(),
          signOut: vi.fn(),
        }}
      >
        <AppShell />
      </AuthContext.Provider>,
      '/users',
    )

    const navigation = within(screen.getByRole('navigation'))
    expect(
      navigation.getByRole('link', { name: 'Operations' }),
    ).toBeInTheDocument()
    expect(
      navigation.getByRole('link', { name: 'Check-in / Check-out' }),
    ).toBeInTheDocument()
    expect(
      navigation.getByRole('link', { name: 'User management' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Superuser')).toBeInTheDocument()
  })
})
