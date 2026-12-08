import { fireEvent, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../auth/AuthProvider'
import { LoginPage } from './LoginPage'
import { renderRoute } from '../test/render'

const { mockedLogin } = vi.hoisted(() => ({
  mockedLogin: vi.fn(),
}))

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      login: mockedLogin,
    },
  }
})

describe('LoginPage', () => {
  beforeEach(() => {
    sessionStorage.clear()
    mockedLogin.mockReset()
  })

  it('stores a valid token and completes sign in', async () => {
    mockedLogin.mockResolvedValue({
      access_token: 'phase3-session-token',
      token_type: 'bearer',
      user_code: 'r1699',
      role: 'ADMIN',
    })
    renderRoute(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      '/login',
    )

    fireEvent.change(screen.getByLabelText('Username'), {
      target: { value: 'cims' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'cims' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Open inventory' }),
    )

    await waitFor(() => {
      expect(mockedLogin).toHaveBeenCalledWith('cims', 'cims')
    })
    expect(sessionStorage.getItem('cims.api-token')).toBe(
      'phase3-session-token',
    )
  })

  it('shows an authentication error and removes the invalid token', async () => {
    mockedLogin.mockRejectedValue(
      new Error('Invalid username or password.'),
    )
    renderRoute(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
      '/login',
    )

    fireEvent.change(screen.getByLabelText('Username'), {
      target: { value: 'cims' },
    })
    fireEvent.change(screen.getByLabelText('Password'), {
      target: { value: 'wrong' },
    })
    fireEvent.click(
      screen.getByRole('button', { name: 'Open inventory' }),
    )

    expect(
      await screen.findByText(
        'Sign in failed. Check your username and password.',
      ),
    ).toBeInTheDocument()
    expect(sessionStorage.getItem('cims.api-token')).toBeNull()
  })
})
