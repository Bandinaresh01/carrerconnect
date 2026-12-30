import { useState, useEffect } from "react";
import { Brand } from "./visuals";
import { request, type State } from "./lib";
const labels: Record<string, string> = {
  login: "Sign in",
  register: "Create account",
  forgot: "Forgot password",
  verify: "Verify email",
  reset: "Reset password",
  google: "Continue with Google",
  "linkedin-login": "Continue with LinkedIn",
  owner: "Owner token",
};
export function Access({ reload }: { reload: () => void }) {
  const [initial, token] = location.hash.slice(1).split("/");
  const [mode, set] = useState(
    ["reset", "verify", "google", "linkedin-login"].includes(initial)
      ? initial
      : "login",
  );
  const [options, configure] = useState({
    registration: true,
    google: false,
    linkedin: false,
  });
  const [note, say] = useState(
      initial === "linkedin-unlinked"
        ? "Sign in with your CareerConnect account first, then connect LinkedIn in the dashboard."
        : initial === "linkedin-error"
          ? "LinkedIn sign-in was cancelled or failed. Please try again."
          : "",
    ),
    [busy, wait] = useState(false);
  useEffect(() => {
    if (initial === "linkedin-unlinked" || initial === "linkedin-error")
      history.replaceState(null, "", "/");
    request("auth/options")
      .then(configure)
      .catch(() => {});
  }, []);
  const email = ["login", "register", "forgot"].includes(mode);
  return (
    <main className="login">
      <form
        key={mode}
        className="panel form"
        style={{ width: "min(94vw,420px)" }}
        onSubmit={async (e) => {
          e.preventDefault();
          const values = Object.fromEntries(new FormData(e.currentTarget));
          wait(true);
          try {
            if (mode === "owner") {
              await request("login", {}, "POST", String(values.password));
              return reload();
            }
            if (mode === "linkedin-login") {
              await request("auth/linkedin/finish", values);
              location.hash = "linkedin";
              return reload();
            }
            if (mode === "google") {
              await request("auth/google/finish", values);
              location.hash = "dashboard";
              return reload();
            }
            if (["verify", "reset"].includes(mode)) {
              await request("auth/finish/" + mode, { token, ...values });
              history.replaceState(null, "", "/");
              say("Done. Sign in to continue.");
              set("login");
              return;
            }
            await request("auth/start/" + mode, values);
            if (mode === "login") return reload();
            say(
              "Check your email for a one-time link. It expires in 20 minutes.",
            );
            set("login");
          } catch (e) {
            say((e as Error).message);
          } finally {
            wait(false);
          }
        }}
      >
        <Brand />
        <h1>{labels[mode]}</h1>
        {email && (
          <label>
            Email address
            <input name="email" type="email" autoComplete="email" required />
          </label>
        )}
        {!["forgot", "verify", "google", "linkedin-login"].includes(mode) && (
          <label>
            {mode === "owner" ? "APP_TOKEN" : "Password"}
            <input
              name="password"
              type="password"
              minLength={12}
              autoComplete={
                mode === "register" || mode === "reset"
                  ? "new-password"
                  : "current-password"
              }
              required
              placeholder="At least 12 characters"
            />
          </label>
        )}
        {["login", "google", "linkedin-login"].includes(mode) && (
          <label>
            Authenticator or recovery code
            <input
              name="code"
              placeholder="If enabled"
              autoComplete="one-time-code"
            />
          </label>
        )}
        {note && <p role="status">{note}</p>}
        <button className="primary" disabled={busy}>
          {busy
            ? "Please wait…"
            : mode === "owner"
              ? "Open workspace"
              : labels[mode]}
        </button>
        {options.linkedin && mode === "login" && (
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() =>
              request("auth/linkedin/start", {})
                .then((r) => location.assign(r.url))
                .catch((e) => say(e.message))
            }
          >
            Sign in with LinkedIn
          </button>
        )}
        {options.google && mode === "login" && (
          <button
            type="button"
            className="secondary"
            onClick={() =>
              request("auth/google/start", {})
                .then((r) => (location.href = r.url))
                .catch((e) => say(e.message))
            }
          >
            Sign in with Google
          </button>
        )}
        <div className="buttons">
          {(mode === "login"
            ? [...(options.registration ? ["register"] : []), "forgot", "owner"]
            : ["login"]
          ).map((k) => (
            <button
              className="link"
              key={k}
              type="button"
              onClick={() => {
                set(k);
                say("");
              }}
            >
              {labels[k]}
            </button>
          ))}
        </div>
      </form>
    </main>
  );
}
type Session = {
  email: string;
  totp: boolean;
  role: string;
  api_key: boolean;
  connector: boolean;
  sessions: { client: string; until: number; current: boolean }[];
};
export function Settings({
  data: d,
  security,
  reload,
}: {
  data: State;
  security: boolean;
  reload: () => Promise<void>;
}) {
  const [user, set] = useState<Session>(),
    [password, pw] = useState(""),
    [code, otp] = useState(""),
    [setup, challenge] = useState(""),
    [notice, say] = useState(""),
    [permission, scope] = useState("read");
  const refresh = () => {
    if (d.settings.member)
      request("auth/me")
        .then(set)
        .catch((e) => say(e.message));
  };
  useEffect(refresh, [d.settings.member]);
  async function action(op: string) {
    if (
      [
        "delete",
        "disable",
        "logout-all",
        "app-token",
        "app-revoke",
        "revoke",
        "token",
      ].includes(op) &&
      !confirm("Confirm " + op + " for your account?")
    )
      return;
    try {
      const r = await request("auth/security/" + op, {
        password,
        code,
        setup,
        permission,
      });
      if (["delete", "logout-all"].includes(op)) return location.reload();
      challenge(r.setup || "");
      otp("");
      say(
        r.secret
          ? "Add this key to your authenticator and enter its code below. " +
              r.secret
          : r.recovery
            ? "Store these one-use codes securely. " + r.recovery.join(" ")
            : r.app_token
              ? "Save your personal APP_TOKEN now. " + r.app_token
              : r.token
                ? "Save your MCP token now. " + r.token
                : "Updated successfully.",
      );
      refresh();
    } catch (e) {
      say((e as Error).message);
    }
  }
  return (
    <div className="columns">
      <section className="panel form">
        <h2>{user?.email || "Private workspace"}</h2>
        {!user ? (
          <p>
            Registered accounts can manage their password, sessions and MFA
            here. Legacy owners use the server configuration.
          </p>
        ) : security ? (
          <>
            <label>
              Confirm password
              <input
                type="password"
                value={password}
                onChange={(e) => pw(e.target.value)}
              />
            </label>
            <label>
              Authenticator or recovery code
              <input value={code} onChange={(e) => otp(e.target.value)} />
            </label>
            <button
              className="secondary"
              onClick={() =>
                action(user.totp ? "disable" : setup ? "activate" : "enroll")
              }
            >
              {user.totp
                ? "Disable two-factor login"
                : setup
                  ? "Confirm authenticator"
                  : "Set up two-factor login"}
            </button>
            <h2>Personal API access</h2>
            <p>This key grants access to your workspace. Keep it private.</p>
            <div className="buttons">
              <button className="secondary" onClick={() => action("app-token")}>
                {user.api_key ? "Rotate" : "Create"} APP_TOKEN
              </button>
              {user.api_key && (
                <button className="link" onClick={() => action("app-revoke")}>
                  Revoke APP_TOKEN
                </button>
              )}
            </div>
            <h2>ChatGPT access</h2>
            {d.settings.oauth ? (
              <p>
                Remote MCP uses your linked OAuth account and its approved
                scopes.
              </p>
            ) : (
              <>
                <div />
                <label>
                  Tool permissions
                  <select
                    value={permission}
                    onChange={(e) => scope(e.target.value)}
                  >
                    <option value="read">Read only</option>
                    <option value="write">Read and edit</option>
                    <option value="share">Edit, upload and share</option>
                  </select>
                </label>
                <div className="buttons">
                  <button className="primary" onClick={() => action("token")}>
                    {user.connector ? "Rotate" : "Create"} MCP token
                  </button>
                  {user.connector && (
                    <button
                      className="secondary"
                      onClick={() => action("revoke")}
                    >
                      Revoke
                    </button>
                  )}
                </div>
              </>
            )}
            <button className="link" onClick={() => action("delete")}>
              Delete account and workspace
            </button>
          </>
        ) : (
          <>
            <p>
              {user.role} · Two-factor login{" "}
              {user.totp ? "enabled" : "disabled"}
            </p>
            <button
              className="link"
              onClick={() =>
                request("auth/start/forgot", { email: user.email })
                  .then(() => say("Check your email."))
                  .catch((e) => say(e.message))
              }
            >
              Email password reset link
            </button>
            <h2>Active sessions</h2>
            {user.sessions.map((s, i) => (
              <p key={i}>
                {s.current ? "This device · " : ""}
                {s.client} · Expires {new Date(s.until * 1000).toLocaleString()}
              </p>
            ))}
            <button className="secondary" onClick={() => action("logout-all")}>
              Sign out on all devices
            </button>
          </>
        )}
        {notice && (
          <div className="message" role="status">
            {notice}
          </div>
        )}
      </section>
      <form
        className="panel form"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          try {
            await request(
              "schedule",
              {
                enabled: form.has("enabled"),
                hour: Number(form.get("hour")),
                alerts: form.has("alerts"),
                reminders: form.has("reminders"),
              },
              "PUT",
            );
            await reload();
            say("Schedule saved");
          } catch (e) {
            say((e as Error).message);
          }
        }}
      >
        <h2>Daily recommendations</h2>
        <p>
          {d.settings.workers
            ? "Choose a daily refresh time in UTC."
            : "Daily tasks require Redis and a running worker."}
        </p>
        {(["enabled", "alerts", "reminders"] as const).map((k, i) => (
          <label key={k} className="switch">
            <input name={k} type="checkbox" defaultChecked={d.schedule[k]} />
            {
              [
                "Discover jobs daily",
                "Read connected Gmail alerts",
                "Notify me of follow-ups",
              ][i]
            }
          </label>
        ))}
        <label>
          Hour in UTC
          <input
            type="number"
            name="hour"
            min="0"
            max="23"
            defaultValue={d.schedule.hour}
          />
        </label>
        <button className="primary">Save schedule</button>
        {d.tasks.map((t, i) => (
          <p key={i}>
            {t.action} · {t.status}
          </p>
        ))}
      </form>
    </div>
  );
}
