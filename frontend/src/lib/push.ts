import { api } from '../api/client';

/**
 * Browser alerts (web push).
 *
 * The service worker lives at /sw.js. It shows the alert when the server sends
 * a push. This file registers it, and talks to the API about the subscription.
 */

export function pushSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    typeof Notification !== 'undefined'
  );
}

/** Chrome requires the VAPID key as raw bytes, not as base64url text. */
export function urlBase64ToUint8Array(value: string): Uint8Array {
  const padding = '='.repeat((4 - (value.length % 4)) % 4);
  const base64 = (value + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = window.atob(base64);
  const output = new Uint8Array(raw.length);
  for (let index = 0; index < raw.length; index += 1) {
    output[index] = raw.charCodeAt(index);
  }
  return output;
}

export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator)) return null;
  try {
    return await navigator.serviceWorker.register('/sw.js', { scope: '/' });
  } catch {
    return null;
  }
}

export async function currentPushSubscription(): Promise<PushSubscription | null> {
  if (!pushSupported()) return null;
  const registration = await navigator.serviceWorker.getRegistration('/');
  if (!registration) return null;
  return registration.pushManager.getSubscription();
}

export function notificationPermission(): NotificationPermission | 'unsupported' {
  if (typeof Notification === 'undefined') return 'unsupported';
  return Notification.permission;
}

/** Ask for permission, subscribe, and tell the server. */
export async function enablePushAlerts(): Promise<string> {
  if (!pushSupported()) {
    throw new Error('This browser cannot show browser alerts.');
  }

  const permission =
    Notification.permission === 'default'
      ? await Notification.requestPermission()
      : Notification.permission;
  if (permission !== 'granted') {
    throw new Error('Browser alerts are blocked. Allow notifications for this site, then try again.');
  }

  const keyResponse = await api.get<{ public_key: string; supported: boolean }>(
    '/api/notifications/push-key',
  );
  if (!keyResponse.data.public_key) {
    throw new Error('Browser alerts are not set up on the server.');
  }

  const registration =
    (await navigator.serviceWorker.getRegistration('/')) ??
    (await navigator.serviceWorker.register('/sw.js', { scope: '/' }));
  await navigator.serviceWorker.ready;

  const existing = await registration.pushManager.getSubscription();
  const subscription =
    existing ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(keyResponse.data.public_key) as BufferSource,
    }));

  const json = subscription.toJSON();
  await api.post('/api/notifications/push-subscribe', {
    endpoint: json.endpoint,
    keys: json.keys,
    user_agent: navigator.userAgent,
  });

  return subscription.endpoint;
}

/** Remove the subscription on the server and in this browser. */
export async function disablePushAlerts(): Promise<void> {
  const subscription = await currentPushSubscription();
  if (!subscription) return;
  try {
    await api.post('/api/notifications/push-unsubscribe', { endpoint: subscription.endpoint });
  } catch {
    // The server row may already be inactive. Still unsubscribe locally.
  }
  await subscription.unsubscribe();
}
