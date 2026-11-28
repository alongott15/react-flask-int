import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { startAuthentication } from "@simplewebauthn/browser";
import { api, ApiError, errorMessage } from "../lib/api";
import { useAuth } from "../auth/AuthContext";
import { passkeysSupported } from "../lib/platform";
import { DroidBot } from "../components/Art";
import { Icon } from "../components/Icon";
import { Field } from "../components/ui";
import type { User } from "../lib/types";

function strength(pw: string): { score: number; label: string } {
  if (!pw) return { score: 0, label: "" };
  if (pw.length < 12) return { score: 1, label: `${12 - pw.length} more character${pw.length === 11 ? "" : "s"} needed` };
  let s = 2;
  if (pw.length >= 16) s++;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) s += 0.5;
  if (/\d/.test(pw)) s += 0.5;
  if (/[^A-Za-z0-9]/.test(pw) || /\s/.test(pw)) s += 0.5;
  if (new Set(pw).size < 6) s = 1.5;
  const score = Math.min(4, Math.floor(s));
  return { score, label: ["", "Too short", "Okay", "Strong", "Hyperdrive-grade"][score] };
}

export function Welcome({ mode }: { mode: "login" | "register" }) {
  const { setUser } = useAuth();
  const nav = useNavigate();
  const config = useQuery({ queryKey: ["auth-config"], queryFn: () => api<{ registration: string }>("/auth/config") });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [invite, setInvite] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string[]>>({});
  const [busy, setBusy] = useState(false);
  const registration = config.data?.registration ?? "closed";

  useEffect(() => {
    setError(null);
    setFieldErrors({});
  }, [mode]);

  useEffect(() => {
    // First visit to a fresh install: send the pilot straight to enlistment.
    let known = false;
    try {
      known = localStorage.getItem("rebelrun-has-account") === "1";
    } catch {
      /* storage unavailable (private mode) */
    }
    if (mode === "login" && registration === "open" && config.data && !known) nav("/register", { replace: true });
  }, [mode, registration, config.data, nav]);

  const done = (u: User) => {
    try {
      localStorage.setItem("rebelrun-has-account", "1");
    } catch {
      /* storage may be unavailable */
    }
    setUser(u);
    nav("/", { replace: true });
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setFieldErrors({});
    try {
      if (mode === "login") {
        done(await api<User>("/auth/login", { method: "POST", body: { email, password } }));
      } else {
        done(await api<User>("/auth/register", {
          method: "POST",
          body: { email, password, display_name: name, ...(registration === "invite" ? { invite_code: invite } : {}) },
        }));
      }
    } catch (err) {
      setError(errorMessage(err));
      if (err instanceof ApiError && err.fields) setFieldErrors(err.fields);
    } finally {
      setBusy(false);
    }
  }

  async function passkeyLogin() {
    setBusy(true);
    setError(null);
    try {
      const optionsJSON = await api<Parameters<typeof startAuthentication>[0]["optionsJSON"]>("/auth/passkeys/login/options", { method: "POST" });
      const credential = await startAuthentication({ optionsJSON });
      done(await api<User>("/auth/passkeys/login/verify", { method: "POST", body: { credential } }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const st = strength(password);
  return (
    <main className="page page--bare welcome">
      <div className="welcome__hero">
        <DroidBot size={84} mood="happy" />
        <h1 className="logo">REBEL<span>RUN</span></h1>
        <p className="dim">A marathon quest across the galaxy.</p>
      </div>

      <form className="holo holo--hud stack" onSubmit={submit} noValidate>
        <h2>{mode === "login" ? "Welcome back, pilot" : "Enlist as a pilot"}</h2>
        {mode === "register" && registration === "closed" && (
          <div className="form-error">Enlistment is closed on this base. Ask the owner for access, or sign in.</div>
        )}
        {mode === "register" && (
          <Field label="Pilot name" error={fieldErrors.display_name?.[0]}>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="nickname" maxLength={40} required placeholder="e.g. Alon" />
          </Field>
        )}
        <Field label="Email" error={fieldErrors.email?.[0]}>
          <input className="input" type="email" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false}
            value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required />
        </Field>
        <Field
          label="Password"
          error={fieldErrors.password?.[0]}
          hint={mode === "register" ? "At least 12 characters. A few random words make a great passphrase." : undefined}
        >
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "register" ? 12 : 1} maxLength={128} required />
        </Field>
        {mode === "register" && password && (
          <div className="pw-meter" aria-live="polite">
            <div className="pw-meter__bars">{[1, 2, 3, 4].map((i) => <i key={i} className={i <= st.score ? `on s${st.score}` : ""} />)}</div>
            <span className="tiny dim">{st.label}</span>
          </div>
        )}
        {mode === "register" && registration === "invite" && (
          <Field label="Invite code" error={fieldErrors.invite_code?.[0]}>
            <input className="input" value={invite} onChange={(e) => setInvite(e.target.value)} autoComplete="off" autoCapitalize="none" />
          </Field>
        )}
        {error && <div className="form-error" role="alert">{error}</div>}
        <button className="btn btn--primary btn--block" disabled={busy || (mode === "register" && registration === "closed")}>
          {busy ? "Engaging…" : mode === "login" ? "Sign in" : "Enlist"}
        </button>
        {mode === "login" && passkeysSupported() && (
          <>
            <div className="divider">or</div>
            <button type="button" className="btn btn--ghost btn--block" onClick={passkeyLogin} disabled={busy}>
              <Icon name="faceid" /> Sign in with Face ID
            </button>
          </>
        )}
      </form>

      <p className="center small dim">
        {mode === "login" ? (
          registration !== "closed" ? <>New pilot? <Link to="/register">Enlist here</Link></> : null
        ) : (
          <>Already enlisted? <Link to="/login">Sign in</Link></>
        )}
      </p>
      <p className="center tiny faint">
        <Icon name="lock" size={12} className="inline-icon" /> Your training data lives only on your own Rebel Run base.
      </p>
    </main>
  );
}
