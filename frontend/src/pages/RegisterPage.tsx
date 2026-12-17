import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { errorMessage, fieldErrors } from '../api/client';
import { Alert } from '../components/Alert';
import { AuthShell } from '../components/AuthShell';
import { Icon, type IconName } from '../components/Icon';
import { Spinner } from '../components/Spinner';
import { useAuth } from '../context/AuthContext';

type RoleChoice = 'donor' | 'hospital';

const ROLE_OPTIONS: Array<{ value: RoleChoice; title: string; body: string; icon: IconName }> = [
  {
    value: 'donor',
    icon: 'drop',
    title: 'Donor',
    body: 'I may help when a hospital nearby needs blood.',
  },
  {
    value: 'hospital',
    icon: 'building',
    title: 'Hospital',
    body: 'My hospital needs a verified account to raise requests.',
  },
];

function FieldError({ message }: { message?: string }) {
  return message ? <p className="mt-1.5 text-xs text-red-700">{message}</p> : null;
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();

  const [role, setRole] = useState<RoleChoice>('donor');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setFields({});

    if (password !== confirm) {
      setFields({ confirm: 'The two passwords do not match.' });
      return;
    }

    setSubmitting(true);
    try {
      await register({ email, password, role });
      navigate('/login', { replace: true, state: { registered: true } });
    } catch (err) {
      setError(errorMessage(err));
      setFields(fieldErrors(err));
      setSubmitting(false);
    }
  }

  return (
    <AuthShell
      eyebrow="Create an account"
      title={role === 'donor' ? 'Join as a donor' : 'Register your hospital'}
      subtitle="Patients and their families do not register. A verified hospital raises requests on their behalf."
      footer={
        <>
          <span className="text-ink-500">Already registered?</span>{' '}
          <Link className="font-semibold text-brand-700 hover:text-brand-800" to="/login">
            Log in instead
          </Link>
        </>
      }
    >
      <form className="space-y-5" onSubmit={handleSubmit} noValidate>
        {error ? <Alert tone="error">{error}</Alert> : null}

        <fieldset className="grid grid-cols-2 gap-3">
          <legend className="sr-only">Account type</legend>
          {ROLE_OPTIONS.map((option) => {
            const selected = role === option.value;
            return (
              <label
                key={option.value}
                className={`relative cursor-pointer rounded-xl border p-3.5 transition ${
                  selected
                    ? 'border-brand-600 bg-brand-50/70 ring-1 ring-brand-600/30'
                    : 'border-slate-300 bg-white hover:border-slate-400'
                }`}
              >
                <input
                  className="sr-only"
                  type="radio"
                  name="role"
                  value={option.value}
                  checked={selected}
                  onChange={() => setRole(option.value)}
                />
                <span className="flex items-center gap-2">
                  <Icon
                    name={option.icon}
                    className={selected ? 'h-4 w-4 text-brand-700' : 'h-4 w-4 text-ink-500'}
                  />
                  <span
                    className={`text-sm font-semibold ${
                      selected ? 'text-brand-800' : 'text-ink-800'
                    }`}
                  >
                    {option.title}
                  </span>
                </span>
                <span className="mt-1.5 block text-xs leading-relaxed text-ink-500">
                  {option.body}
                </span>
              </label>
            );
          })}
        </fieldset>

        <Alert tone="info">
          {role === 'hospital'
            ? 'After registration you must submit licence documents and wait for administrator approval. A hospital cannot raise requests before approval.'
            : 'Registering does not turn on donor alerts. You review and accept the consent terms before any alert can reach you.'}
        </Alert>

        <div>
          <label className="label" htmlFor="email">
            Email address
          </label>
          <input
            id="email"
            className={`input ${fields.email ? 'input-invalid' : ''}`}
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            aria-invalid={fields.email ? true : undefined}
          />
          <FieldError message={fields.email} />
        </div>

        <div>
          <label className="label" htmlFor="password">
            Password
          </label>
          <input
            id="password"
            className={`input ${fields.password ? 'input-invalid' : ''}`}
            type="password"
            autoComplete="new-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-invalid={fields.password ? true : undefined}
          />
          {fields.password ? (
            <FieldError message={fields.password} />
          ) : (
            <p className="hint">At least 10 characters, including a letter and a number.</p>
          )}
        </div>

        <div>
          <label className="label" htmlFor="confirm">
            Confirm password
          </label>
          <input
            id="confirm"
            className={`input ${fields.confirm ? 'input-invalid' : ''}`}
            type="password"
            autoComplete="new-password"
            required
            value={confirm}
            onChange={(event) => setConfirm(event.target.value)}
            aria-invalid={fields.confirm ? true : undefined}
          />
          <FieldError message={fields.confirm} />
        </div>

        <button className="btn-primary btn-block" type="submit" disabled={submitting}>
          {submitting ? (
            <>
              <Spinner variant="light" />
              Creating account…
            </>
          ) : (
            'Create account'
          )}
        </button>
      </form>
    </AuthShell>
  );
}
