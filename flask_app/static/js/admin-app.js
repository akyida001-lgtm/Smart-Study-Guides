/* SSG Admin app: live counts (red badges), app-icon badge, and phone push registration. */
(function () {
  var total = 0;
  function badges(c) {
    document.querySelectorAll('[data-badge="notifs"]').forEach(function (b) { b.textContent = c.notifs > 99 ? '99+' : c.notifs; b.hidden = !c.notifs; });
    document.querySelectorAll('[data-badge="chats"]').forEach(function (b) { b.textContent = c.chats > 99 ? '99+' : c.chats; b.hidden = !c.chats; });
    total = c.total || 0;
    document.title = (total ? '(' + total + ') ' : '') + document.title.replace(/^\(\d+\)\s*/, '');
    try { if (navigator.setAppBadge) { total ? navigator.setAppBadge(total) : navigator.clearAppBadge(); } } catch (e) {}
    try {                                   /* the number on the Android app icon (when the phone's launcher supports it) */
      var B = window.Capacitor && Capacitor.Plugins && Capacitor.Plugins.Badge;
      if (B) { total ? B.set({ count: total }) : B.clear(); }
    } catch (e) {}
  }
  function poll() {
    if (document.visibilityState === 'hidden') return;
    fetch('/admin-app/api/counts', { credentials: 'same-origin' })
      .then(function (r) { if (r.status === 401) { location.href = '/admin-app/login'; throw 0; } return r.json(); })
      .then(badges).catch(function () {});
  }
  poll(); setInterval(poll, 25000);
  document.addEventListener('visibilitychange', poll);
  window.addEventListener('focus', poll);
  window.ssgAdminRefresh = poll;

  /* Real phone push (only inside the Android app, and only when Firebase is set up on the server) */
  var cap = window.Capacitor;
  if (!(cap && cap.isNativePlatform && cap.isNativePlatform()) || !(window.SSG_ADMIN && SSG_ADMIN.push)) return;
  var P = cap.Plugins && cap.Plugins.PushNotifications;
  if (!P) return;
  P.requestPermissions().then(function (r) {
    if (r.receive !== 'granted') return;
    try { P.createChannel({ id: 'ssg-admin', name: 'SSG Admin alerts', description: 'Orders, messages, payments and more', importance: 5, visibility: 1, vibration: true }); } catch (e) {}
    P.addListener('registration', function (t) {
      fetch('/admin-app/api/push-token', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: t.value }) }).catch(function () {});
    });
    P.addListener('pushNotificationReceived', function () { poll(); });
    P.addListener('pushNotificationActionPerformed', function (a) {
      var u = a && a.notification && a.notification.data && a.notification.data.url;
      if (u && u.charAt(0) === '/') location.href = u;
    });
    P.register();
  }).catch(function () {});
})();
