import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { ErrorBox, Field } from "../components/common";
import BrandLogo from "../components/BrandLogo";
import { useAuth } from "../context/AuthContext";
import { authApi } from "../services/api";

function AuthShell({ title, children }) {
  return (
    <main className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-gradient-to-br from-ink via-inkdeep to-accentdark text-white lg:flex lg:flex-col lg:justify-between lg:p-12">
        <div aria-hidden="true" className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-accent/30 blur-3xl" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-32 -left-16 h-96 w-96 rounded-full bg-white/10 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <BrandLogo size="auth" tone="light"/>
        </div>
        <div className="relative max-w-lg">
          <h2 className="text-4xl font-bold leading-tight tracking-tight">
            Every salary, split exactly where you say.
          </h2>
          <p className="mt-4 text-base leading-relaxed text-white/70">
            Savings, obligations and the people you love — disbursed automatically each pay cycle, with a precise record of every movement.
          </p>
          <dl className="mt-8 grid grid-cols-3 gap-4 text-sm">
            <div><dt className="text-white/50">Example income</dt><dd className="mt-1 text-lg font-semibold">₦600,000</dd></div>
            <div><dt className="text-white/50">Tithe 10%</dt><dd className="mt-1 text-lg font-semibold">₦60,000</dd></div>
            <div><dt className="text-white/50">Savings</dt><dd className="mt-1 text-lg font-semibold">₦200,000</dd></div>
          </dl>
        </div>
        <p className="relative text-xs text-white/45">Sandbox product — no real money moves.</p>
      </section>
      <section className="flex items-center justify-center bg-surface px-4 py-10">
        <div className="w-full max-w-md rounded-3xl border border-neutral-200/80 bg-white p-7 shadow-lift">
          <BrandLogo size="auth-mobile" tone="dark"/>
          <h2 className="mt-1 text-xl font-bold tracking-tight text-ink">{title}</h2>
          <div className="mt-6">{children}</div>
        </div>
      </section>
    </main>
  );
}

export function LoginPage() {
  const { login, verifyOtp } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);

  async function onPasswordLogin(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  async function onSendOtp() {
    setError(null);
    try {
      await authApi.requestOtp(email);
      setNotice("If this email has an account, a sign-in code was sent.");
    } catch (err) {
      setError(err);
    }
  }

  async function onOtpLogin(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await verifyOtp(email, code);
      navigate("/dashboard");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Welcome back">
      <form onSubmit={onPasswordLogin} className="space-y-4">
        <ErrorBox error={error} />
        {notice && !error ? <p className="text-sm text-green-700">{notice}</p> : null}
        <Field label="Email address">
          <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
        </Field>
        <Field label="Password">
          <input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </Field>
        <button className="btn-primary w-full" disabled={busy}>Sign in</button>
      </form>
      <div className="mt-6 border-t border-neutral-200 pt-4">
        <p className="text-sm font-medium text-neutral-700">Or sign in with a code</p>
        <form onSubmit={onOtpLogin} className="mt-3 space-y-3">
          <Field label="One-time code">
            <input className="input" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} placeholder="6-digit code" />
          </Field>
          <div className="flex gap-2">
            <button type="button" className="btn-secondary" onClick={onSendOtp}>Email me a code</button>
            <button className="btn-secondary" disabled={busy || !code}>Verify code</button>
          </div>
        </form>
      </div>
      <p className="mt-6 flex justify-between text-sm">
        <Link className="text-accent hover:underline" to="/forgot-password">Forgot password?</Link>
        <Link className="text-accent hover:underline" to="/register">Create account</Link>
      </p>
    </AuthShell>
  );
}

export function RegisterPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [form, setForm] = useState(() => ({ full_name: searchParams.get("full_name") || "", email: searchParams.get("email") || "", password: "" }));
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    try {
      await authApi.register(form);
      setDone(true);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <AuthShell title="Create your account">
      {done ? (
        <p className="text-sm text-neutral-700">
          Account created. Verify your email, then{" "}
          <Link className="text-accent hover:underline" to="/login">sign in</Link>{" "}
          and request a HePaid salary account from your Dashboard if you want one. We’ll ask for your BVN or NIN and explicit consent first.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <ErrorBox error={error} />
          <Field label="Full name">
            <input className="input" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} autoComplete="name" />
          </Field>
          <Field label="Email address">
            <input className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} autoComplete="email" />
          </Field>
          <Field label="Password (8+ characters)">
            <input className="input" type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete="new-password" />
          </Field>
          <button className="btn-primary w-full">Create account</button>
          <p className="text-sm text-neutral-600">
            Already have one? <Link className="text-accent hover:underline" to="/login">Sign in</Link>
          </p>
        </form>
      )}
    </AuthShell>
  );
}

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [state, setState] = useState("idle");
  const [error, setError] = useState(null);

  async function onVerify() {
    setError(null);
    try {
      await authApi.verifyEmail(token);
      setState("done");
    } catch (err) {
      setError(err);
    }
  }

  return (
    <AuthShell title="Verify your email">
      <ErrorBox error={error} />
      {state === "done" ? (
        <p className="text-sm text-green-700">
          Email verified. <Link className="underline" to="/login">Sign in</Link>, then visit your Dashboard to request a HePaid salary account if you want one. Your BVN or NIN and explicit consent are required before provisioning.
        </p>
      ) : (
        <button className="btn-primary w-full" onClick={onVerify} disabled={!token}>
          Confirm email address
        </button>
      )}
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState(null);

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    try {
      await authApi.forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <AuthShell title="Reset your password">
      {sent ? (
        <p className="text-sm text-neutral-700">If a verified account exists for that email, a reset link is on its way.</p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <ErrorBox error={error} />
          <Field label="Email address">
            <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <button className="btn-primary w-full">Send reset link</button>
        </form>
      )}
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);

  async function onSubmit(event) {
    event.preventDefault();
    setError(null);
    try {
      await authApi.resetPassword({ token: params.get("token") || "", new_password: password });
      setDone(true);
    } catch (err) {
      setError(err);
    }
  }

  return (
    <AuthShell title="Choose a new password">
      {done ? (
        <p className="text-sm text-green-700">
          Password updated. <Link className="underline" to="/login">Sign in</Link> with the new password.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <ErrorBox error={error} />
          <Field label="New password">
            <input className="input" type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
          </Field>
          <button className="btn-primary w-full">Update password</button>
        </form>
      )}
    </AuthShell>
  );
}
