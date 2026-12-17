/* BloodConnect service worker.
 *
 * One job: show a browser alert when the server sends a push, and open the
 * app when the donor taps it. No caching, so the app is never stale.
 */

self.addEventListener('install', () => self.skipWaiting());

self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()));

self.addEventListener('push', (event) => {
  let data = { title: 'BloodConnect', body: 'Open BloodConnect to see the request.' };
  try {
    if (event.data) {
      data = { ...data, ...event.data.json() };
    }
  } catch (error) {
    // A malformed payload must not stop the alert.
  }

  event.waitUntil(
    self.registration
      .showNotification(data.title, {
        body: data.body,
        tag: 'bloodconnect-request',
        renotify: true,
        data: { url: '/' },
      })
      .then(() => {
        // Tell any open tab that the alert arrived, so the page can show it too.
        return self.clients
          .matchAll({ type: 'window', includeUncontrolled: true })
          .then((clients) => {
            clients.forEach((client) => client.postMessage({ type: 'bc-push', ...data }));
          });
      }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ('focus' in client) {
          client.navigate(url);
          return client.focus();
        }
      }
      return self.clients.openWindow(url);
    }),
  );
});
