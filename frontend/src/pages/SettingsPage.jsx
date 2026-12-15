import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorBox, Field, Loading, PageHeader, StatusBadge } from "../components/common";
import { useAuth } from "../context/AuthContext";
import { authApi, opsApi } from "../services/api";
import { formatDateTime } from "../utils/format";

export default function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [form, setForm] = useState({ full_name: "", timezone: "", pay_day: 1, country_code: "NG" });
  const [sessions, setSessions] = useState(null);
  const [notifications, setNotifications] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [s, n] = await Promise.all([authApi.sessions(), opsApi.notifications()]);
      setSessions(s);
      setNotifications(n.items);
    } catch (err) {
      setError(err);
    }
  }, []);

  useEffect(() => {
    if (user) {
      setForm({
        full_name: user.full_name || "",
        timezone: user.timezone || "Africa/Lagos",
        pay_day: user.pay_day || 1,
        country_code: user.country_code || "NG",
      });
    }
  }, [user]);

  useEffect(() => {
    load();
  }, [load]);

  async function onSaveProfile(event) {
    event.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await authApi.updateMe({ ...form, pay_day: Number(form.pay_day) });
      await refreshUser();
      setNotice("Profile updated.");
    } catch (err) {
      setError(err);
    }
  }

  async function onRevoke(id) {
    setError(null);
    try {
      await authApi.revokeSession(id);
      await load();
    } catch (err) {
      setError(err);
    }
  }

  async function onMarkRead(id) {
    try {
      await opsApi.markNotificationRead(id);
      await load();
    } catch (err) {
      setError(err);
    }
  }

  async function onResendVerification() {
    setError(null);
    try {
      await authApi.resendVerification();
      setNotice("Verification email sent.");
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div>
      <PageHeader title="Settings" subtitle="Profile, security sessions, notifications and your data." />
      <ErrorBox error={error} />
      {notice ? <p className="mb-4 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-800">{notice}</p> : null}

      <section className="card mb-4 max-w-xl">
        <h2 className="font-medium text-neutral-800">Profile</h2>
        <form onSubmit={onSaveProfile} className="mt-4 grid gap-3 md:grid-cols-2">
          <Field label="Full name">
            <input className="input" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </Field>
          <Field label="Country code">
            <input className="input" maxLength={2} value={form.country_code} onChange={(e) => setForm({ ...form, country_code: e.target.value.toUpperCase() })} />
          </Field>
          <Field label="Timezone">
            <input className="input" required value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} placeholder="Africa/Lagos" />
          </Field>
          <Field label="Pay day of month (1–28)">
            <input className="input" type="number" min="1" max="28" required value={form.pay_day} onChange={(e) => setForm({ ...form, pay_day: e.target.value })} />
          </Field>
          <button className="btn-primary md:col-span-2">Save profile</button>
        </form>
        {user && !user.email_verified_at ? (
          <p className="mt-4 text-sm text-amber-800">
            Your email is not verified yet — password reset and email notifications need it.{" "}
            <button type="button" className="underline" onClick={onResendVerification}>Resend verification email</button>
          </p>
        ) : null}
      </section>

      <section className="card mb-4">
        <h2 className="font-medium text-neutral-800">Active sessions</h2>
        {!sessions ? <Loading /> : sessions.length === 0 ? <EmptyState message="No sessions." /> : (
          <ul className="mt-3 divide-y divide-neutral-100">
            {sessions.map((s) => (
              <li key={s.id} className="flex items-center justify-between py-2 text-sm">
                <span>
                  {formatDateTime(s.created_at)} · expires {formatDateTime(s.expires_at)}
                  {s.is_current ? " · this session" : ""}
                  {s.revoked_at ? " · revoked" : ""}
                </span>
                {!s.revoked_at ? (
                  <button type="button" className="btn-secondary" onClick={() => onRevoke(s.id)}>Revoke</button>
                ) : <StatusBadge status="inactive" />}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card mb-4">
        <h2 className="font-medium text-neutral-800">Notifications</h2>
        {!notifications ? <Loading /> : notifications.length === 0 ? <EmptyState message="No notifications yet." /> : (
          <ul className="mt-3 divide-y divide-neutral-100">
            {notifications.map((n) => (
              <li key={n.id} className="flex items-center justify-between py-2 text-sm">
                <span>
                  <span className="font-medium">{n.title}</span>{" "}
                  <span className="text-neutral-600">{n.body}</span>{" "}
                  <span className="text-neutral-400">{formatDateTime(n.created_at)}</span>
                  {!n.read_at ? <span className="ml-2 rounded bg-blue-100 px-1.5 py-0.5 text-xs text-blue-800">new</span> : null}
                </span>
                {!n.read_at ? <button type="button" className="btn-secondary" onClick={() => onMarkRead(n.id)}>Mark read</button> : null}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card max-w-xl">
        <h2 className="font-medium text-neutral-800">Your data</h2>
        <p className="mt-1 text-sm text-neutral-600">Download a JSON export of your PaySplit records.</p>
        <button type="button" className="btn-primary mt-3" onClick={() => authApi.exportData().catch(setError)}>
          Download my data
        </button>
      </section>
    </div>
  );
}
