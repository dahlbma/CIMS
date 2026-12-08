import { Eye, EyeOff, FlaskConical, LockKeyhole, UserRound } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { ApiError, apiBaseUrl } from '../api/client'
import { useAuth } from '../auth/context'

export function LoginPage() {
  const { principal, signIn } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (principal) return <Navigate to="/compounds" replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      await signIn(username.trim(), password)
      navigate('/compounds', { replace: true })
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : 'Sign in failed. Check your username and password.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="login-page">
      <section className="login-hero">
        <div className="login-hero__brand">
          <span className="brand-mark brand-mark--large">
            <FlaskConical size={30} />
          </span>
          <span>CIMS</span>
        </div>
        <div className="login-hero__copy">
          <span className="eyebrow eyebrow--light">CBCS inventory</span>
          <h1>A clearer view of every bottle.</h1>
          <p>
            Search compounds, inspect physical bottles, and resolve
            classification issues from one inventory workspace.
          </p>
        </div>
        <div className="login-hero__metrics">
          <div>
            <strong>14,462</strong>
            <span>compounds</span>
          </div>
          <div>
            <strong>22,791</strong>
            <span>live bottles</span>
          </div>
          <div>
            <strong>12</strong>
            <span>location types</span>
          </div>
        </div>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <div className="login-card__icon">
            <LockKeyhole size={24} />
          </div>
          <span className="eyebrow">Secure access</span>
          <h2>Sign in to CIMS</h2>
          <p className="login-card__intro">
            Enter your CIMS username and password. The issued access token is
            kept only for this browser session.
          </p>
          <form className="login-form" onSubmit={handleSubmit}>
            <label htmlFor="username">Username</label>
            <div className="input-with-icon input-with-action">
              <UserRound size={18} aria-hidden="true" />
              <input
                id="username"
                type="text"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                autoComplete="username"
                placeholder="CIMS username"
                required
              />
            </div>
            <label htmlFor="password">Password</label>
            <div className="input-with-icon input-with-action">
              <LockKeyhole size={18} aria-hidden="true" />
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete="current-password"
                placeholder="CIMS password"
                required
              />
              <button
                type="button"
                className="input-action"
                onClick={() => setShowPassword((current) => !current)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
              </button>
            </div>
            {error && <div className="form-error" role="alert">{error}</div>}
            <button
              className="button button--primary button--wide"
              disabled={
                isSubmitting || !username.trim() || !password
              }
            >
              {isSubmitting ? 'Checking access…' : 'Open inventory'}
            </button>
          </form>
          <p className="login-card__endpoint">
            Connected to <code>{apiBaseUrl}</code>
          </p>
        </div>
      </section>
    </div>
  )
}
