import { useCallback, useEffect, useState } from 'react';
import { api, errorMessage } from '../api/client';
import type { NotificationRow } from '../lib/types';
import { formatDateTime } from '../lib/format';
import { Alert } from './Alert';
import { Icon } from './Icon';

/** The in-app inbox. Works for every role. */
export function NotificationsPanel() {
  const [rows, setRows] = useState<NotificationRow[]>([]);
  const [unread, setUnread] = useState(0);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const response = await api.get<{ notifications: NotificationRow[]; unread: number }>(
        '/api/notifications',
      );
      setRows(response.data.notifications);
      setUnread(response.data.unread);
      setError('');
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function markRead(id: string) {
    try {
      await api.post(`/api/notifications/${id}/read`);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function markAll() {
    setBusy(true);
    try {
      await api.post('/api/notifications/read-all');
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2 className="text-base font-semibold text-ink-900">Notifications</h2>
          <p className="mt-0.5 text-sm text-ink-500">
            {unread > 0 ? `${unread} unread` : 'No unread messages'}
          </p>
        </div>
        <button
          type="button"
          className="btn-ghost px-3 text-sm"
          onClick={markAll}
          disabled={busy || unread === 0}
        >
          Mark all read
        </button>
      </div>
      <div className="card-body space-y-3">
        {error ? <Alert tone="error">{error}</Alert> : null}
        {rows.length === 0 ? (
          <p className="text-sm text-ink-500">Nothing yet. Alerts and updates appear here.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {rows.map((row) => (
              <li key={row.id} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
                <span
                  className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                    row.read_at ? 'bg-slate-200' : 'bg-brand-600'
                  }`}
                  aria-hidden="true"
                />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-ink-900">{row.title}</p>
                  <p className="mt-0.5 text-sm leading-relaxed text-ink-600">{row.body}</p>
                  <p className="mt-1 text-xs text-ink-400">{formatDateTime(row.created_at)}</p>
                </div>
                {row.read_at ? null : (
                  <button
                    type="button"
                    className="btn-ghost px-2 text-xs"
                    onClick={() => markRead(row.id)}
                    aria-label={`Mark "${row.title}" as read`}
                  >
                    <Icon name="check" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
