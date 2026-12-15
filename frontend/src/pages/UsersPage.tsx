import {
  Plus,
  ShieldCheck,
  UserCheck,
  UserPlus,
  UserX,
} from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api } from '../api/client'
import type { User, UserCreateRequest } from '../api/types'
import { useAuth } from '../auth/context'
import { isSuperuserRole } from '../auth/roles'
import { PageHeader } from '../components/PageHeader'
import { EmptyState, ErrorState, LoadingState } from '../components/States'
import { useResource } from '../hooks/useResource'

const EMPTY_USER: UserCreateRequest = {
  user_code: '',
  display_name: '',
  email: '',
}

export function UsersPage() {
  const { principal } = useAuth()
  const isSuperuser = isSuperuserRole(principal?.role)
  const users = useResource(
    () =>
      isSuperuser
        ? api.allManagedUsers()
        : Promise.resolve([] as User[]),
    [isSuperuser],
  )
  const [draft, setDraft] = useState<UserCreateRequest>(EMPTY_USER)
  const [isCreating, setIsCreating] = useState(false)
  const [updatingUserCode, setUpdatingUserCode] = useState<string | null>(
    null,
  )
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  if (!isSuperuser) {
    return (
      <div className="page-stack">
        <PageHeader
          eyebrow="User administration"
          title="Superuser access required"
          description="Adding and deactivating CIMS users is restricted to the superuser account."
        />
        <div className="notice notice--warning">
          Sign in with the CIMS superuser account to manage users.
        </div>
      </div>
    )
  }
  if (users.isLoading && !users.data) {
    return <LoadingState label="Loading CIMS users…" />
  }
  if (users.error) {
    return <ErrorState error={users.error} onRetry={users.reload} />
  }
  if (!users.data) return null

  const activeCount = users.data.filter((user) => user.is_active).length

  async function createUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setSuccess(null)
    setIsCreating(true)
    try {
      const created = await api.createUser({
        user_code: draft.user_code.trim(),
        display_name: draft.display_name.trim(),
        email: draft.email?.trim() || undefined,
      })
      setDraft(EMPTY_USER)
      setSuccess(
        `${created.display_name} (${created.user_code}) was added to CIMS.`,
      )
      users.reload()
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : 'The CIMS user could not be added.',
      )
    } finally {
      setIsCreating(false)
    }
  }

  async function setUserActive(user: User) {
    setError(null)
    setSuccess(null)
    setUpdatingUserCode(user.user_code)
    try {
      const updated = await api.setUserActive(
        user.user_code,
        !user.is_active,
      )
      setSuccess(
        `${updated.display_name} is now ${
          updated.is_active ? 'active' : 'inactive'
        }.`,
      )
      users.reload()
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : 'The CIMS user could not be updated.',
      )
    } finally {
      setUpdatingUserCode(null)
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="Superuser administration"
        title="CIMS users"
        description="Add users and control which accounts are available in inventory workflows."
        actions={
          <span className="page-count">
            {activeCount.toLocaleString()} active of{' '}
            {users.data.length.toLocaleString()}
          </span>
        }
      />

      {error && (
        <div className="notice notice--warning" role="alert">
          <strong>User update failed</strong>
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="notice notice--success" role="status">
          <strong>Users updated</strong>
          <span>{success}</span>
        </div>
      )}

      <section className="card user-admin-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <UserPlus size={20} aria-hidden="true" />
            <div>
              <span className="eyebrow">New account</span>
              <h2>Add CIMS user</h2>
            </div>
          </div>
        </div>
        <form className="user-admin-form" onSubmit={createUser}>
          <label className="field">
            <span>User code</span>
            <input
              value={draft.user_code}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  user_code: event.target.value,
                }))
              }
              maxLength={32}
              pattern="[A-Za-z0-9][A-Za-z0-9._-]*"
              placeholder="e.g. r1234"
              required
            />
          </label>
          <label className="field field--grow">
            <span>Display name</span>
            <input
              value={draft.display_name}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  display_name: event.target.value,
                }))
              }
              maxLength={160}
              required
            />
          </label>
          <label className="field field--grow">
            <span>Email</span>
            <input
              type="email"
              value={draft.email}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  email: event.target.value,
                }))
              }
              maxLength={255}
              placeholder="Optional"
            />
          </label>
          <button
            className="button button--primary user-admin-form__submit"
            type="submit"
            disabled={isCreating}
          >
            <Plus size={16} aria-hidden="true" />
            {isCreating ? 'Adding…' : 'Add user'}
          </button>
        </form>
      </section>

      <section className="card user-admin-card table-card">
        <div className="card-section-heading">
          <div className="heading-with-icon">
            <ShieldCheck size={20} aria-hidden="true" />
            <div>
              <span className="eyebrow">All accounts</span>
              <h2>Active and inactive users</h2>
            </div>
          </div>
        </div>
        {users.data.length ? (
          <div className="table-scroll">
            <table className="data-table user-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Code</th>
                  <th>Email</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {users.data.map((user) => {
                  const isCurrentUser =
                    user.user_code === principal?.user_code
                  return (
                    <tr key={user.user_code}>
                      <td>
                        <strong>{user.display_name}</strong>
                      </td>
                      <td className="mono">{user.user_code}</td>
                      <td>{user.email || '—'}</td>
                      <td>
                        <span
                          className={`badge ${
                            user.is_active
                              ? 'badge--type'
                              : 'badge--muted'
                          }`}
                        >
                          {user.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td>
                        <button
                          className="button button--secondary button--small"
                          type="button"
                          disabled={
                            Boolean(updatingUserCode) ||
                            (isCurrentUser && user.is_active)
                          }
                          title={
                            isCurrentUser && user.is_active
                              ? 'The signed-in superuser cannot be deactivated.'
                              : undefined
                          }
                          onClick={() => void setUserActive(user)}
                        >
                          {user.is_active ? (
                            <UserX size={15} aria-hidden="true" />
                          ) : (
                            <UserCheck size={15} aria-hidden="true" />
                          )}
                          {updatingUserCode === user.user_code
                            ? 'Updating…'
                            : user.is_active
                              ? 'Deactivate'
                              : 'Activate'}
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No CIMS users">
            Add the first user with the form above.
          </EmptyState>
        )}
      </section>
    </div>
  )
}
