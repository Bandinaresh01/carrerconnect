import { useEffect, useState } from "react";
import { ArrowUpRight, Building2, RefreshCw, Copy, Users } from "lucide-react";
import { type State, type Job, type Person, request, date } from "./lib";
import { Avatar, Logo, Match } from "./visuals";

type Props = {
  data: State;
  go: (route: string) => void;
  reload: () => Promise<void>;
};
type Company = {
  name: string;
  key: string;
  jobs: number[];
  matched: number;
  employees: number;
  recruiters: number;
  drafts: number;
  confirmed: number;
  applications: number;
};
type Result = {
  id: number;
  days: number | null;
  early: boolean;
  fresher: boolean;
};
type Ranked = Person & {
  kind: string;
  common: string[];
  shared: string[];
  points: Record<string, number>;
  score: number;
};

function useRecords<T>(path: string, data: State) {
  const [rows, set] = useState<T[]>(),
    [error, fail] = useState(""),
    [attempt, retry] = useState(0);
  useEffect(() => {
    let current = true;
    set(undefined);
    fail("");
    if (path)
      request(path)
        .then((r) => {
          if (current) set(r);
        })
        .catch((e) => {
          if (current) fail(e.message);
        });
    return () => {
      current = false;
    };
  }, [path, data, attempt]);
  const notice = error ? (
    <div role="alert">
      {error}{" "}
      <button className="link" onClick={() => retry(attempt + 1)}>
        Retry
      </button>
    </div>
  ) : path && !rows ? (
    <p role="status">Loading results…</p>
  ) : null;
  return { rows: rows || [], notice };
}
export function usePeople(job: Job | undefined, data: State) {
  return useRecords<Ranked>(
    job ? "contacts?job_id=" + job.id + "&limit=500" : "",
    data,
  );
}
const defaults = {
  title: "",
  company: "",
  skill: "",
  place: "",
  days: "",
  level: "",
};
export function Discovery({
  data,
  go,
  reload,
  children,
  recommend = false,
}: Props & {
  children: (jobs: Job[]) => React.ReactNode;
  recommend?: boolean;
}) {
  const { rows, notice } = useRecords<Result>("linkedin/discovery", data);
  const [f, set] = useState(defaults),
    [busy, wait] = useState(false),
    [note, say] = useState(""),
    [limit, more] = useState(5);
  const lookup = new Map(data.jobs.map((j) => [j.id, j]));
  const includes = (text: string, v: string) =>
    text.toLowerCase().includes(v.trim().toLowerCase());
  const matchesSkill = (job: Job, term: string) => {
    const skill = term.trim().toLowerCase();
    if (!skill) return true;
    if (job.skills.some((name) => name.toLowerCase() === skill)) return true;
    const escaped = skill.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return new RegExp("(^|[^a-z0-9+#])" + escaped + "(?![a-z0-9+#])", "i").test(
      job.description,
    );
  };
  const jobs = rows.flatMap((r) => {
    const j = lookup.get(r.id);
    if (!j || (recommend && j.match.score === undefined)) return [];
    if (f.days && (r.days === null || r.days >= Number(f.days))) return [];
    if (
      (f.level === "fresh" && !r.fresher) ||
      (f.level === "early" && !r.early)
    )
      return [];
    return includes(j.title, f.title) &&
      includes(j.company, f.company) &&
      includes(j.location, f.place) &&
      f.skill.split(",").every((s) => matchesSkill(j, s))
      ? [j]
      : [];
  });
  async function refresh() {
    wait(true);
    say("");
    try {
      const r = await request("search", {
        refresh: true,
        query: f.title,
        location: f.place,
      });
      await reload();
      say(
        [r.fetched + " listings refreshed", ...(r.warnings || [])].join(" · "),
      );
    } catch (e) {
      say((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="panel form">
      <div className="li-flex">
        <div>
          <h2>
            {recommend ? "AI Job Recommendations" : "Job matches"}
            {!notice && " · " + jobs.length}
          </h2>
          <p>
            {recommend
              ? "Ranked by resume evidence and job preferences."
              : "From your connected job boards and imported listings."}
          </p>
        </div>
        <div className="buttons">
          <button className="secondary" onClick={() => go("companies")}>
            <Building2 size={16} />
            Company dashboard
          </button>
          {!recommend && (
            <button
              className="primary"
              disabled={busy || !data.settings.can_refresh}
              onClick={refresh}
            >
              <RefreshCw size={15} />
              {busy ? "Refreshing…" : "Refresh boards"}
            </button>
          )}
        </div>
      </div>
      {!recommend && (
        <>
          <div className="cc-filters">
            {(["title", "company", "skill", "place"] as const).map((key, i) => (
              <label key={key}>
                {["Role", "Company", "Skills", "Location"][i]}
                <input
                  maxLength={180}
                  value={f[key]}
                  placeholder={
                    [
                      "Any title",
                      "All companies",
                      "e.g. Java, AWS",
                      "Any location",
                    ][i]
                  }
                  onChange={(e) => {
                    set({ ...f, [key]: e.target.value });
                    more(5);
                  }}
                />
              </label>
            ))}
            <label>
              Posted
              <select
                value={f.days}
                onChange={(e) => set({ ...f, days: e.target.value })}
              >
                <option value="">Any date</option>
                <option value="1">Today</option>
                {[3, 7, 14, 30].map((n) => (
                  <option key={n} value={n}>
                    Last {n} days
                  </option>
                ))}
              </select>
            </label>
            <label>
              Experience
              <select
                value={f.level}
                onChange={(e) => set({ ...f, level: e.target.value })}
              >
                <option value="">Any experience</option>
                <option value="fresh">Fresher</option>
                <option value="early">0–2 years</option>
              </select>
            </label>
          </div>
          <div className="li-flex">
            <small>
              {data.settings.can_refresh
                ? "Refresh uses role and location, or your saved preferences."
                : "No job boards configured. Add a listing below or configure JOB_BOARDS."}{" "}
              {f.days && "Unknown posting dates are excluded."}
            </small>
            <button className="link" onClick={() => set(defaults)}>
              Reset filters
            </button>
          </div>
          {!!data.sync.length && (
            <details>
              <summary>
                Source status · {data.sync.filter((s) => s.ok).length} of{" "}
                {data.sync.length} available at last check
              </summary>
              {data.sync.map((s) => (
                <p key={s.source}>
                  {s.source} ·{" "}
                  {s.ok ? s.count + " source listings" : "Unavailable"} ·{" "}
                  {date(s.recorded)}
                </p>
              ))}
            </details>
          )}
          {note && <p role="status">{note}</p>}
        </>
      )}
      {notice ||
        (!jobs.length ? (
          <p>
            {recommend
              ? "Add your resume and an open listing to see recommendations."
              : "No matching openings. Adjust the filters, refresh your boards or save a listing below."}
          </p>
        ) : (
          children(jobs.slice(0, limit))
        ))}
      {jobs.length > limit && (
        <button className="secondary" onClick={() => more(limit + 10)}>
          Show more matches
        </button>
      )}
    </section>
  );
}

function Metrics({ company: c }: { company: Company }) {
  return (
    <div className="cc-metrics">
      {Object.entries({
        "Open jobs": c.jobs.length,
        "Skill matches": c.matched,
        "Imported contacts": c.employees,
        Recruiters: c.recruiters,
        "Unsent drafts": c.drafts,
        "Confirmed sent": c.confirmed,
        Applications: c.applications,
      }).map(([label, value]) => (
        <div key={label}>
          <b>{value}</b>
          <small>{label}</small>
        </div>
      ))}
    </div>
  );
}

function EmployerSummary({
  jobs,
  data,
  companyKey,
  go,
}: {
  jobs: Job[];
  data: State;
  companyKey: string;
  go: Props["go"];
}) {
  const counts = new Map<string, number>();
  for (const job of jobs) {
    for (const skill of new Set(job.skills))
      counts.set(skill, (counts.get(skill) || 0) + 1);
  }
  const top = [...counts]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 6);
  const checked = jobs.filter((j) => j.status === "active" && j.verified);
  const applied = new Set(
    data.history.filter((e) => e.status === "Applied").map((e) => e.job_id),
  );
  const applications = data.jobs.filter(
    (j) => j.key === companyKey && j.source !== "Sample" && applied.has(j.id),
  );
  return (
    <>
      {jobs.length > 0 && (
        <small>
          {checked.length} verified by a source · {jobs.length - checked.length}{" "}
          unverified
          {checked.length > 0 &&
            " · Latest check " +
              date(
                checked
                  .map((j) => j.verified!)
                  .sort()
                  .at(-1)!,
              )}
        </small>
      )}
      {top.length > 0 && (
        <div className="chips">
          <b>Skills across listings</b>
          {top.map(([name, count]) => (
            <span key={name}>
              {name} · {count}
            </span>
          ))}
        </div>
      )}
      {!!applications.length && (
        <details>
          <summary>View applications ({applications.length})</summary>
          {applications.map((j) => (
            <div className="li-flex" key={j.id}>
              <button className="link" onClick={() => go("details/" + j.id)}>
                {j.title} · {j.location}
              </button>
              <button
                className="secondary"
                onClick={() => go("update/" + j.id)}
              >
                Update application
              </button>
            </div>
          ))}
        </details>
      )}
    </>
  );
}

export function Companies({
  data,
  go,
  reload,
  id,
  companyKey,
  toggle,
}: Props & { id?: number; companyKey?: string; toggle: (j: Job) => void }) {
  const { rows, notice } = useRecords<Company>("linkedin/companies", data);
  const [q, search] = useState("");
  const lookup = new Map(data.jobs.map((j) => [j.id, j]));
  const filtered = rows.filter((c) =>
    c.name.toLowerCase().includes(q.trim().toLowerCase()),
  );
  const c = rows.find((c) =>
    id
      ? c.key === lookup.get(id)?.key
      : encodeURIComponent(c.key) === companyKey,
  );
  if (notice) return <section className="panel form">{notice}</section>;
  if (!id && !companyKey)
    return (
      <section className="panel form">
        <div className="li-flex">
          <h2>Companies · {filtered.length}</h2>
          <button className="primary" onClick={() => go("linkedin")}>
            Find jobs
          </button>
        </div>
        <input
          aria-label="Filter companies"
          placeholder="Search companies"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <p>
          Open jobs include unverified listings. A skill match means at least
          one listed skill appears in your resume. Contact counts come from your
          import only.
        </p>
        {!filtered.length && (
          <p>
            No companies found. Import connections or add a job to get started.
          </p>
        )}
        {filtered.map((c) => (
          <article key={c.key} className="li-item">
            <div className="li-flex">
              <div className="li-identity">
                <Logo name={c.name} />
                <h3>{c.name}</h3>
              </div>
              <button
                className="link"
                onClick={() => go("company/key/" + encodeURIComponent(c.key))}
              >
                Company intelligence <ArrowUpRight size={15} />
              </button>
            </div>
            <Metrics company={c} />
          </article>
        ))}
      </section>
    );
  if (!c)
    return (
      <section className="panel form">
        Company unavailable.
        <button className="link" onClick={() => go("companies")}>
          Company dashboard
        </button>
      </section>
    );
  const jobs = c.jobs.flatMap((i) => lookup.get(i) || []);
  const job = jobs.find((j) => j.id === id) || jobs[0];
  return (
    <div className="li-page">
      <section className="panel form li-profile">
        <div className="li-flex">
          <div className="li-identity">
            <Logo name={c.name} />
            <h2>{c.name}</h2>
          </div>
          <button className="link" onClick={() => go("companies")}>
            All companies
          </button>
        </div>
        {jobs.length > 0 && (
          <p>
            Hiring locations ·{" "}
            {[...new Set(jobs.map((j) => j.location))].join(" · ")}
            <br />
            Sources · {[...new Set(jobs.map((j) => j.source))].join(", ")}
          </p>
        )}
        <EmployerSummary jobs={jobs} data={data} companyKey={c.key} go={go} />
        <Metrics company={c} />
      </section>
      <div className="li-grid">
        <section className="panel form">
          <h2>Ranked openings</h2>
          <p>Select a role to rank contacts for that job.</p>
          {!jobs.length && <p>No open roles in your workspace.</p>}
          {jobs.map((j) => (
            <article
              className={"li-item " + (j === job ? "cc-selected" : "")}
              key={j.id}
            >
              <button
                className="li-flex cc-title"
                aria-pressed={j === job}
                onClick={() => go("company/" + j.id)}
              >
                <b>{j.title}</b>
                <Match job={j} />
              </button>
              <small>
                {j.location} · {j.source} · {j.status || "unverified"}
              </small>
              {j === job && (
                <>
                  <p>{j.match.reason}</p>
                  <details>
                    <summary>Job description</summary>
                    <p className="cc-description">{j.description}</p>
                  </details>
                  <div className="buttons">
                    <button
                      className="secondary"
                      onClick={() => go("details/" + j.id)}
                    >
                      Job details
                    </button>
                    <button className="link" onClick={() => toggle(j)}>
                      {j.saved ? "Unsave" : "Save job"}
                    </button>
                  </div>
                </>
              )}
            </article>
          ))}
        </section>
        <Team
          key={job?.id || c.key}
          {...{ job, go, data, reload, company: c }}
        />
      </div>
    </div>
  );
}

function Team({
  data,
  job,
  company,
  go,
  reload,
}: Props & { job?: Job; company: Company }) {
  const { rows, notice } = usePeople(job, data);
  const [ids, choose] = useState<number[]>([]),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const people = job
    ? rows
    : data.contacts.filter((p) => !p.sample && p.key === company.key);
  async function prepare() {
    wait(true);
    fail("");
    try {
      await request("queue/drafts", { job_id: job?.id, contact_ids: ids });
      await reload();
      go("queue");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="panel form">
      <div className="li-flex">
        <h2>Imported connections</h2>
        <button className="link" onClick={() => go("connections")}>
          <Users size={15} />
          Import CSV
        </button>
      </div>
      {job && (
        <>
          <p>
            For {job.title} · Relevant recruiters first, then engineering
            managers, leads, senior engineers and others. Points rank contacts
            within each group. Titles suggest fit but cannot confirm hiring
            responsibility.
          </p>
          <button
            className="primary"
            disabled={!ids.length || busy}
            onClick={prepare}
          >
            {busy ? "Preparing…" : "Prepare drafts · " + ids.length}
          </button>
          <small>
            Select up to 25 contacts. Drafts can include an active resume link
            for this job. Review each one before sending manually.
          </small>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      {notice ||
        (!people.length && <p>No imported connections at this company.</p>)}
      {people.map((p) => (
        <article className="li-item" key={p.id}>
          <label className="switch">
            {job && (
              <input
                type="checkbox"
                checked={ids.includes(p.id)}
                disabled={ids.length >= 25 && !ids.includes(p.id)}
                onChange={(e) =>
                  choose(
                    e.target.checked
                      ? [...ids, p.id]
                      : ids.filter((i) => i !== p.id),
                  )
                }
              />
            )}
            <Avatar name={p.name} />
            <b>{p.name}</b>
          </label>
          <p>
            {p.position || "Position unknown"} · {p.company}
          </p>
          {"points" in p && <Breakdown person={p as Ranked} />}
          <small>
            {p.source || "LinkedIn CSV"} ·{" "}
            {p.verified_on
              ? "Verified by you " + p.verified_on
              : "Not verified"}
            <br />
            {p.years != null
              ? p.years + " years reported"
              : "Experience unknown"}
            {p.domain && " · " + p.domain}
          </small>
          <Evidence person={p} reload={reload} />
          <div className="buttons">
            {job && (
              <button
                className="secondary"
                onClick={() => go("referrals/" + job.id + "/" + p.id)}
              >
                Draft referral
              </button>
            )}
            <a className="link" href={p.url} target="_blank" rel="noreferrer">
              Open profile <ArrowUpRight size={14} />
            </a>
          </div>
        </article>
      ))}
      {people.length < company.employees && (
        <small>Showing the top {people.length} contacts.</small>
      )}
    </section>
  );
}
function Breakdown({ person: p }: { person: Ranked }) {
  return (
    <details>
      <summary>
        {p.kind} · {p.score} relevance points
      </summary>
      <p>
        {Object.entries(p.points)
          .map(([k, v]) => k + " +" + v)
          .join(" · ")}
      </p>
      <p>
        Shared with the job ·{" "}
        {p.common.join(", ") || "No explicit domain overlap"}
        <br />
        Also in your resume · {p.shared.join(", ") || "None identified"}
      </p>
    </details>
  );
}
function Evidence({
  person: p,
  reload,
}: {
  person: Person;
  reload: Props["reload"];
}) {
  const [error, fail] = useState("");
  return (
    <details>
      <summary>Edit contact evidence</summary>
      <form
        className="form"
        onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          try {
            await request(
              "contacts/" + p.id + "/evidence",
              {
                domain: f.get("domain"),
                years: f.get("years") ? Number(f.get("years")) : null,
                verified_on: f.get("verified") || null,
              },
              "PUT",
            );
            await reload();
          } catch (e) {
            fail((e as Error).message);
          }
        }}
      >
        <label>
          Known domain or skills
          <input name="domain" maxLength={240} defaultValue={p.domain} />
        </label>
        <label>
          Known years of experience
          <input
            name="years"
            type="number"
            min={0}
            max={80}
            defaultValue={p.years ?? ""}
          />
        </label>
        <label>
          Last verified by you
          <input
            name="verified"
            type="date"
            defaultValue={p.verified_on || ""}
          />
        </label>
        <button className="secondary">Save evidence</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </details>
  );
}

type QueueProps = Props & { copy: (s: string) => Promise<void> };
export function Queue(props: QueueProps) {
  const { data, go } = props;
  const [filter, set] = useState("");
  const [page, selectPage] = useState(0);
  const { rows, notice } = useRecords<State["queue"][number]>(
    page ? "activity/invitation?offset=" + page * 200 + "&limit=200" : "",
    data,
  );
  const items = (page ? rows : data.queue).filter(
    (r) => !filter || (r.state === "Pending" ? "Ready" : r.state) === filter,
  );
  return (
    <section className="panel form">
      <div className="li-flex">
        <h2>Connection Requests · {items.length}</h2>
        <button className="secondary" onClick={() => go("companies")}>
          Prepare company drafts
        </button>
      </div>
      <p>
        Review each note. Send Connection Request opens the recipient’s profile.
        Complete the invitation on LinkedIn and confirm the outcome here.
      </p>
      <select
        aria-label="Invitation status"
        value={filter}
        onChange={(e) => set(e.target.value)}
      >
        <option value="">All statuses</option>
        {["Draft", "Ready", "Opened", "Sent", "Accepted", "Declined"].map(
          (s) => (
            <option key={s}>{s}</option>
          ),
        )}
      </select>
      {data.stats.prepared > 200 && (
        <div className="li-flex">
          <button
            className="secondary"
            disabled={!page}
            onClick={() => selectPage(page - 1)}
          >
            Newer requests
          </button>
          <small>
            Filtering page {page + 1} of {Math.ceil(data.stats.prepared / 200)}
          </small>
          <button
            className="secondary"
            disabled={(page + 1) * 200 >= data.stats.prepared}
            onClick={() => selectPage(page + 1)}
          >
            Older requests
          </button>
        </div>
      )}
      {notice}
      {!notice && !items.length && (
        <p>
          No requests in this view. Select a different status or prepare a draft
          in Company Intelligence.
        </p>
      )}
      {items.map((r) => (
        <Invitation key={r.record_id} {...props} row={r} />
      ))}
    </section>
  );
}
function Invitation({
  row: r,
  data,
  copy,
  reload,
}: QueueProps & { row: State["queue"][number] }) {
  const [message, write] = useState(r.message),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [alt, change] = useState(!r.alternative);
  const stage = r.state === "Pending" ? "Ready" : r.state;
  const draft = stage === "Draft",
    active = stage === "Ready" || stage === "Opened";
  const length = Array.from(draft ? message : r.message).length;
  const expired =
    r.link &&
    message.includes(r.link) &&
    !data.links.some(
      (l) => l.url === r.link && l.active && l.expires * 1000 > Date.now(),
    );
  async function act(state: string) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      if (state === "Regenerate") {
        const next = await request("referrals", {
          contact_id: r.contact_id,
          job_id: r.job_id,
          resume_id: r.resume_id,
          alternative: alt,
        });
        write(next.message);
        change(!alt);
      } else {
        await request("queue/" + r.record_id + "/transition", {
          state,
          confirmed: state !== "Opened",
          message: draft ? message : undefined,
        });
        await reload();
      }
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <article className="li-item">
      <div className="li-flex">
        <b>
          {r.name} · {r.company} · {stage}
        </b>
        <small>
          {r.title} · {date(r.recorded)}
        </small>
      </div>
      {draft ? (
        <label>
          Review personal note
          <textarea
            rows={3}
            value={message}
            onChange={(e) => write(e.target.value)}
          />
        </label>
      ) : (
        <p>{r.message}</p>
      )}
      <small>
        {length}/200 {r.sample && " · Sample only"}
      </small>
      {r.history && (
        <details>
          <summary>Invitation history</summary>
          {r.history.map((h) => (
            <p key={h.state}>
              {h.state} · {new Date(h.at).toLocaleString()}
            </p>
          ))}
        </details>
      )}
      {expired && (
        <p role="alert">
          Resume link unavailable. Remove it or prepare another draft.
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      <div className="buttons">
        {draft ? (
          <>
            <button
              className="primary"
              disabled={busy || !!expired || length > 200 || !message.trim()}
              onClick={() => act("Ready")}
            >
              Reviewed · mark ready
            </button>
            <button
              className="secondary"
              disabled={busy}
              onClick={() => act("Regenerate")}
            >
              Regenerate message
            </button>
          </>
        ) : (
          <>
            {!expired && (
              <button className="secondary" onClick={() => copy(r.message)}>
                <Copy size={15} />
                Copy message
              </button>
            )}
            {!r.sample && !expired && (
              <a
                className={active ? "primary" : "link"}
                href={r.url}
                target="_blank"
                rel="noreferrer"
                onClick={() => {
                  if (stage === "Ready") void act("Opened");
                }}
              >
                {active ? "Send Connection Request" : "View profile"}
                <ArrowUpRight size={15} />
              </a>
            )}
            {active && (
              <button
                className="link"
                disabled={busy}
                onClick={() => act("Sent")}
              >
                Mark as sent
              </button>
            )}
            {stage === "Sent" &&
              ["Accepted", "Declined"].map((s) => (
                <button
                  key={s}
                  className="secondary"
                  disabled={busy}
                  onClick={() => act(s)}
                >
                  Confirm {s.toLowerCase()}
                </button>
              ))}
          </>
        )}
      </div>
    </article>
  );
}
