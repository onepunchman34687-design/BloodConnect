import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { errorMessage } from '../api/client';
import { Alert } from '../components/Alert';
import { AuthShell } from '../components/AuthShell';
import { Spinner } from '../components/Spinner';
import { useAuth } from '../context/AuthContext';
import { HOME_BY_ROLE } from '../lib/roles';

export function LoginPage() {
  const { user, loading, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const registered = (location.state as { registered?: boolean } | null)?.registered;

  if (!loading && user) {
    return <Navigate to={HOME_BY_ROLE[user.role]} replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const signedIn = await login(email, password);
      navigate(HOME_BY_ROLE[signedIn.role], { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setSubmitting(false);
    }
  }

  return (
    <AuthShell
      eyebrow="Welcome back"
      title="Log in to your account"
      subtitle="Donors, verified hospitals and administrators use the same sign-in."
      footer={
        <>
          <span className="text-ink-500">No account yet?</span>{' '}
          <Link className="font-semibold text-brand-700 hover:text-brand-800" to="/register">
            Register as a donor or a hospital
          </Link>
        </>
      }
    >
      <form className="space-y-5" onSubmit={handleSubmit} noValidate>
        {registered ? (
          <Alert tone="success" title="Account created">
            Log in with your new account to continue.
          </Alert>
        ) : null}

        {error ? <Alert tone="error">{error}</Alert> : null}

        <div>
          <label className="label" htmlFor="email">
            Email address
          </label>
          <input
            id="email"
            className="input"
            type="email"
            autoComplete="email"
            autoFocus
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </div>

        <div>
          <label className="label" htmlFor="password">
            Password
          </label>
          <input
            id="password"
            className="input"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>

        <button className="btn-primary btn-block" type="submit" disabled={submitting}>
          {submitting ? (
            <>
              <Spinner variant="light" />
              Logging in…
            </>
          ) : (
            'Log in'
          )}
        </button>
      </form>
    </AuthShell>
  );
}
