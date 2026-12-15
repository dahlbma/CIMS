import { fireEvent, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { User } from '../api/types'
import { AuthContext } from '../auth/context'
import { renderRoute } from '../test/render'
import { UsersPage } from './UsersPage'

vi.mock('../api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('../api/client')>()
  return {
    ...original,
    api: {
      ...original.api,
      allManagedUsers: vi.fn(),
      createUser: vi.fn(),
      setUserActive: vi.fn(),
    },
  }
})

const users: User[] = [
  {
    user_code: 'super',
    display_name: 'CIMS Superuser',
    email: null,
    is_active: true,
    created_at: '2026-12-15T00:00:00',
    updated_at: '2026-12-15T00:00:00',
  },
  {
    user_code: 'r1234',
    display_name: 'Regular User',
    email: 'regular@example.test',
    is_active: true,
    created_at: '2026-12-15T00:00:00',
    updated_at: '2026-12-15T00:00:00',
  },
  {
    user_code: 'old-user',
    display_name: 'Inactive User',
    email: null,
    is_active: false,
    created_at: '2026-12-15T00:00:00',
    updated_at: '2026-12-15T00:00:00',
  },
]

function renderUsersPage(role: 'ADMIN' | 'SUPERUSER') {
  return renderRoute(
    <AuthContext.Provider
      value={{
        principal: { user_code: 'super', role },
        isCheckingSession: false,
        signIn: vi.fn(),
        signOut: vi.fn(),
      }}
    >
      <UsersPage />
    </AuthContext.Provider>,
    '/users',
  )
}

describe('UsersPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.allManagedUsers).mockResolvedValue(users)
    vi.mocked(api.createUser).mockResolvedValue({
      ...users[1],
      user_code: 'r7570',
      display_name: 'New User',
      email: null,
    })
    vi.mocked(api.setUserActive).mockResolvedValue({
      ...users[1],
      is_active: false,
    })
  })

  it('restricts user administration to the superuser role', async () => {
    renderUsersPage('ADMIN')

    expect(
      await screen.findByRole('heading', {
        name: 'Superuser access required',
      }),
    ).toBeInTheDocument()
    expect(api.allManagedUsers).not.toHaveBeenCalled()
  })

  it('creates users and deactivates or reactivates existing users', async () => {
    renderUsersPage('SUPERUSER')

    expect(
      await screen.findByRole('heading', { name: 'CIMS users' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByLabelText('User code'),
    ).not.toBeInTheDocument()
    expect(
      screen.getByText(
        'CIMS assigns the next available r-number automatically.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Inactive User')).toBeInTheDocument()
    expect(
      screen.getAllByText('Inactive', { selector: 'span' }),
    ).toHaveLength(1)

    fireEvent.change(screen.getByLabelText('Display name'), {
      target: { value: 'New User' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Add user' }))

    expect(api.createUser).toHaveBeenCalledWith({
      display_name: 'New User',
      email: undefined,
    })
    expect(
      await screen.findByText(
        'New User (r7570) was added to CIMS.',
      ),
    ).toBeInTheDocument()

    const regularRow = screen
      .getByText('Regular User')
      .closest('tr') as HTMLTableRowElement
    fireEvent.click(
      within(regularRow).getByRole('button', {
        name: 'Deactivate',
      }),
    )
    expect(api.setUserActive).toHaveBeenCalledWith('r1234', false)

    const superRow = screen
      .getByText('CIMS Superuser')
      .closest('tr') as HTMLTableRowElement
    expect(
      within(superRow).getByRole('button', {
        name: 'Deactivate',
      }),
    ).toBeDisabled()
  })
})
