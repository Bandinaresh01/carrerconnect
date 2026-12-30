import { Discovery, Queue, usePeople } from "./intelligence";
import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowUpRight,
  BriefcaseBusiness,
  BookmarkCheck,
  Users,
  UserSearch,
  Send,
  Sparkles,
  Plus,
  RefreshCw,
  Network,
} from "lucide-react";
import { type State, type Job, type Person, request, date } from "./lib";
import { Match, Logo, Avatar } from "./visuals";

const tabs = [
  ["Find Jobs", BriefcaseBusiness],
  ["Find Recruiters", UserSearch],
  ["Find Connections", Users],
  ["Connection Requests", Send],
  ["Saved Jobs", BookmarkCheck],
  ["AI Job Recommendations", Sparkles],
] as const;
type Identity = {
  configured: boolean;
  linked: boolean;
  expired: boolean;
  expires: number;
  profile: {
    name?: string;
    given_name?: string;
    family_name?: string;
    email?: string;
    email_verified?: boolean;
  };
};
type Props = {
  data: State;
  go: (s: string) => void;
  reload: () => Promise<void>;
  toggle: (j: Job) => void;
  copy: (s: string) => Promise<void>;
  result: string;
};
function External({
  url,
  children,
  primary = false,
}: {
  url: string;
  children: ReactNode;
  primary?: boolean;
}) {
  return (
    <a
      className={primary ? "primary" : "secondary"}
      href={url}
      target="_blank"
      rel="noopener noreferrer"
    >
      {children}
      <ArrowUpRight size={16} />
    </a>
  );
}

function Profile({
  data,
  result,
  reload,
}: Pick<Props, "data" | "result" | "reload">) {
  const [status, set] = useState<Identity>(),
    [busy, wait] = useState(false),
    [note, say] = useState(
      (
        {
          error: "Authorization failed or was cancelled. Try connecting again.",
          conflict:
            "This profile or workspace already has a different link. Disconnect the previous link first.",
        } as Record<string, string>
      )[result] || "",
    );
  const demo = data.settings.demo;
  useEffect(() => {
    if (!demo)
      request("linkedin/profile")
        .then(set)
        .catch((e) => say(e.message));
  }, [demo]);
  async function change(action: string) {
    if (
      action === "disconnect" &&
      !confirm(
        "Remove the stored profile and token and disable LinkedIn sign-in? Your saved jobs and drafts will stay.",
      )
    )
      return;
    wait(true);
    say("");
    try {
      const r = await request("linkedin/" + action, {});
      if (r.url) location.assign(r.url);
      else {
        set(r);
        if (action === "disconnect") await reload();
        say(
          action === "disconnect"
            ? "Disconnected locally. You can also remove access in your LinkedIn settings."
            : "",
        );
      }
    } catch (e) {
      say((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const p = status?.profile;
  const linked = status?.linked && !status.expired && status.configured;
  return (
    <section className="panel form li-profile">
      <div className="li-flex">
        <div className="li-identity">
          <div className="li-symbol">
            <Network size={26} />
          </div>
          <div>
            <h2>
              {linked
                ? p?.name ||
                  [p?.given_name, p?.family_name].filter(Boolean).join(" ") ||
                  "LinkedIn connected"
                : "LinkedIn account"}
            </h2>
            <p>
              {demo
                ? "Account linking is disabled in the sample workspace."
                : !status
                  ? "Checking connection…"
                  : !status.configured
                    ? "LinkedIn sign-in needs server setup. Search links and manual tools are available."
                    : status.expired
                      ? "Access expired or was revoked. Reconnect to refresh your profile."
                      : linked
                        ? [
                            p?.email,
                            p?.email_verified ? "Verified email" : "",
                            "Access until " +
                              date(
                                new Date(status.expires * 1000).toISOString(),
                              ),
                          ]
                            .filter(Boolean)
                            .join(" · ")
                        : "Share your name and email with CareerConnect." +
                          (data.settings.member
                            ? " You can then sign in with LinkedIn."
                            : "")}
            </p>
          </div>
        </div>
        <div className="buttons">
          {linked && (
            <button
              className="secondary"
              disabled={busy}
              onClick={() => change("refresh")}
            >
              <RefreshCw size={15} />
              Refresh profile
            </button>
          )}
          {!linked && (
            <button
              className="primary"
              disabled={!status?.configured || busy}
              onClick={() => change("connect")}
            >
              {status?.linked ? "Reconnect LinkedIn" : "Connect LinkedIn"}
            </button>
          )}
          {status?.linked && (
            <button
              className="link"
              disabled={busy}
              onClick={() => change("disconnect")}
            >
              Disconnect
            </button>
          )}
        </div>
      </div>
      {note && <p role="status">{note}</p>}
    </section>
  );
}

const emptySearch = {
  title: "",
  company: "",
  skills: "",
  location: "",
  experience: "",
  mode: "",
};
function searchLink(fields: typeof emptySearch) {
  const params = new URLSearchParams();
  const keywords = [fields.title, fields.skills, fields.company]
    .filter(Boolean)
    .join(" ");
  if (keywords) params.set("keywords", keywords);
  if (fields.location) params.set("location", fields.location);
  if (fields.experience) params.set("f_E", fields.experience);
  if (fields.mode) params.set("f_WT", fields.mode);
  return "https://www.linkedin.com/jobs/search/?" + params.toString();
}
function FindJobs({
  reload,
  showSaved,
  data,
}: {
  reload: Props["reload"];
  showSaved: () => void;
  data: State;
}) {
  const [fields, set] = useState(emptySearch),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  return (
    <div className="li-grid">
      <section className="panel form">
        <h2>Find Jobs on LinkedIn</h2>
        <p>
          Search opens on LinkedIn. Company and skills are included as keywords.
        </p>
        <div className="li-fields">
          {(["title", "skills", "location", "company"] as const).map((k, i) => (
            <label key={k}>
              {["Job title", "Skills", "Location", "Company"][i]}
              <input
                value={fields[k]}
                maxLength={150}
                placeholder={
                  [
                    "Python developer",
                    "Python, SQL",
                    "Hyderabad",
                    "Employer name",
                  ][i]
                }
                onChange={(e) => set({ ...fields, [k]: e.target.value })}
              />
            </label>
          ))}
          <label>
            Experience level
            <select
              value={fields.experience}
              onChange={(e) => set({ ...fields, experience: e.target.value })}
            >
              {[
                "Any level",
                "Internship",
                "Entry level",
                "Associate",
                "Mid-Senior level",
                "Director",
                "Executive",
              ].map((s, i) => (
                <option value={i || ""} key={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label>
            Workplace
            <select
              value={fields.mode}
              onChange={(e) => set({ ...fields, mode: e.target.value })}
            >
              {["Any workplace", "On-site", "Remote", "Hybrid"].map((s, i) => (
                <option key={s} value={i || ""}>
                  {s}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="buttons">
          <External primary url={searchLink(fields)}>
            Search on LinkedIn
          </External>
          <button className="link" onClick={() => set(emptySearch)}>
            Clear
          </button>
        </div>
        <button
          className="link"
          onClick={() =>
            set({
              ...fields,
              title: data.preferences.roles[0] || "",
              location: data.preferences.locations[0] || "",
            })
          }
        >
          Use my search preferences
        </button>
      </section>
      <form
        className="panel form"
        onSubmit={async (e) => {
          e.preventDefault();
          wait(true);
          fail("");
          const form = e.currentTarget;
          try {
            await request(
              "linkedin/jobs",
              Object.fromEntries(new FormData(form)),
            );
            await reload();
            showSaved();
          } catch (e) {
            fail((e as Error).message);
          } finally {
            wait(false);
          }
        }}
      >
        <h2>Save a LinkedIn job</h2>
        <p>
          Paste the listing details to score the role against your resume.
          CareerConnect won’t fetch the page.
        </p>
        <label>
          LinkedIn job URL
          <input
            type="url"
            name="url"
            maxLength={2048}
            placeholder="https://www.linkedin.com/jobs/view/…"
            required
          />
        </label>
        <div className="li-fields">
          {["title", "company", "location"].map((k, i) => (
            <label key={k}>
              {["Role", "Employer", "Job location"][i]}
              <input required name={k} maxLength={180} />
            </label>
          ))}
        </div>
        <label>
          Job description and requirements
          <textarea
            name="description"
            rows={4}
            minLength={5}
            maxLength={50000}
            required
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          <Plus size={16} />
          Save job
        </button>
      </form>
    </div>
  );
}

function Jobs({
  jobs,
  recommend,
  go,
  toggle,
  recruit,
}: {
  jobs: Job[];
  recommend: boolean;
  go: Props["go"];
  toggle: Props["toggle"];
  recruit: (job: Job) => void;
}) {
  return (
    <>
      {jobs.map((j) => (
        <article key={j.id} className="li-item">
          <div className="li-flex">
            <div className="li-identity">
              <Logo name={j.company} />
              <div>
                <h3>{j.title}</h3>
                <p>
                  <button
                    className="link"
                    onClick={() => go("company/" + j.id)}
                  >
                    {j.company}
                  </button>{" "}
                  · {j.location} · {j.experience}
                </p>
                <p>
                  {j.source} · {j.status || "unverified"}{" "}
                  {j.verified && " · Checked " + date(j.verified)} ·{" "}
                  {j.posted ? "Posted " + j.posted : "Posting date unknown"}
                </p>
              </div>
            </div>
            <Match job={j} />
          </div>
          {j.match.score === undefined ? (
            <button className="link" onClick={() => go("profile")}>
              Add your resume to calculate a match
            </button>
          ) : (
            <>
              <p>{j.match.reason}</p>
              <div className="chips">
                {j.match.matching.map((s) => (
                  <span key={s}>{s}</span>
                ))}
              </div>
              {j.match.missing.length > 0 && (
                <p>
                  <b>Missing skills</b> · {j.match.missing.join(", ")}
                </p>
              )}
              {recommend && (
                <p>
                  <b>Resume tip</b> ·{" "}
                  {j.match.matching.length
                    ? "Lead with a project or work example that demonstrates " +
                      j.match.matching.slice(0, 3).join(" and ") +
                      ". Explain your contribution and the outcome."
                    : "Check the required skills against your projects and add only experience you can demonstrate."}
                </p>
              )}
            </>
          )}
          <div className="buttons">
            {j.url && j.status !== "expired" && (
              <External url={j.url}>
                {j.source === "LinkedIn"
                  ? "View job on LinkedIn"
                  : "View original listing"}
              </External>
            )}
            <button className="secondary" onClick={() => go("company/" + j.id)}>
              Company intelligence
            </button>
            <button className="secondary" onClick={() => go("details/" + j.id)}>
              Job details
            </button>
            <button className="link" onClick={() => go("resumes/" + j.id)}>
              Tailor resume
            </button>
            {j.status !== "expired" && (
              <button className="link" onClick={() => recruit(j)}>
                Find recruiters
              </button>
            )}
            <button className="link" onClick={() => toggle(j)}>
              {j.saved ? "Unsave" : "Save job"}
            </button>
          </div>
        </article>
      ))}
    </>
  );
}

const blank = {
  name: "",
  company: "",
  url: "",
  role: "",
  job_id: null as number | null,
  contact_id: null as number | null,
};
function People({
  data,
  go,
  reload,
  recruiter,
  job,
  onPrepared,
}: {
  data: State;
  go: Props["go"];
  reload: Props["reload"];
  recruiter: boolean;
  job?: Job;
  onPrepared: () => void;
}) {
  const [target, choose] = useState(job?.id);
  job = data.jobs.find((j) => j.id === target);
  const { rows, notice } = usePeople(job, data);
  const [alternative, change] = useState(true);
  const [q, search] = useState(""),
    [form, set] = useState({
      ...blank,
      company: job?.company || "",
      job_id: job?.id || null,
    }),
    [message, write] = useState(""),
    [note, say] = useState(""),
    [busy, wait] = useState(false);
  const candidates = (job ? rows : data.contacts).filter(
    (p) =>
      !p.sample &&
      (!recruiter ||
        ("kind" in p
          ? p.kind === "Recruiter"
          : /recruit|talent acquisition|human resources|\bhr\b|sourcer|staffing/i.test(
              p.position,
            ))) &&
      q
        .toLowerCase()
        .split(/\s+/)
        .every((word) =>
          [p.name, p.company, p.position, p.domain]
            .join(" ")
            .toLowerCase()
            .includes(word),
        ),
  );
  const peopleUrl =
    "https://www.linkedin.com/search/results/people/?" +
    new URLSearchParams({
      keywords: [recruiter ? "recruiter" : "", job?.company, q]
        .filter(Boolean)
        .join(" "),
    });
  const roles = data.jobs.filter(
    (j) => j.status !== "expired" && j.source !== "Sample",
  );
  function select(p: Person) {
    set({
      ...blank,
      name: p.name,
      company: p.company,
      url: p.url,
      contact_id: p.id,
      job_id:
        job?.key === p.key
          ? job.id
          : roles.find((j) => j.key === p.key)?.id || null,
    });
    write("");
    say("");
  }
  function update(value: Partial<typeof blank>) {
    set({ ...form, ...value });
    write("");
    say("");
  }
  const count = Array.from(message).length;
  return (
    <div className="li-grid">
      <section className="panel form">
        <h2>{recruiter ? "Find Recruiters" : "Find Connections"}</h2>
        <label>
          Rank contacts for a job
          <select
            value={target || ""}
            onChange={(e) => {
              const chosen = roles.find((j) => j.id === Number(e.target.value));
              choose(chosen?.id);
              search("");
              update({
                ...blank,
                company: chosen?.company || "",
                job_id: chosen?.id || null,
              });
            }}
          >
            <option value="">All imported contacts</option>
            {roles.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title} · {j.company}
              </option>
            ))}
          </select>
        </label>
        {job && (
          <button className="link" onClick={() => go("company/" + job!.id)}>
            View score breakdown and prepare drafts
          </button>
        )}
        <label>
          Name, company, role or domain
          <input
            placeholder={
              recruiter ? "Company or technical domain" : "Search people"
            }
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </label>
        <External url={peopleUrl} primary>
          {recruiter
            ? "Search recruiters on LinkedIn"
            : "Search people on LinkedIn"}
        </External>
        <p>
          Search LinkedIn in a new tab, then paste a profile URL. Imported
          contacts below come from your own CSV.
        </p>
        <div className="li-flex">
          <b>Imported matches · {candidates.length}</b>
          <button className="link" onClick={() => go("connections")}>
            Manage contacts
          </button>
        </div>
        {notice ||
          (!candidates.length && (
            <p>
              No matching imports. Try another role or import a Connections.csv
              file.
            </p>
          ))}
        <div className="li-people">
          {candidates.map((p) => (
            <button
              key={p.id}
              className="li-identity"
              onClick={() => select(p)}
            >
              <Avatar name={p.name} />
              <span>
                <b>{p.name}</b>
                <small>
                  {p.position} · {p.company}{" "}
                  {"score" in p && " · " + p.score + " points"}
                </small>
              </span>
            </button>
          ))}
        </div>
      </section>
      <form
        className="panel form"
        onSubmit={async (e) => {
          e.preventDefault();
          wait(true);
          say("");
          try {
            if (message.trim()) {
              await request("linkedin/invitations", { ...form, message });
              await reload();
              onPrepared();
            } else {
              const r = await request("linkedin/outreach", form);
              write(r.message);
            }
          } catch (e) {
            say((e as Error).message);
          } finally {
            wait(false);
          }
        }}
      >
        <h2>Personalize outreach</h2>
        <p>
          Prepare a note here, then review and send it yourself on LinkedIn.
        </p>
        <div className="li-fields">
          {(["name", "company"] as const).map((k, i) => (
            <label key={k}>
              {["Recipient name", "Company"][i]}
              <input
                value={form[k]}
                maxLength={180}
                required
                onChange={(e) =>
                  update({ [k]: e.target.value, contact_id: null })
                }
              />
            </label>
          ))}
        </div>
        <label>
          LinkedIn profile URL
          <input
            type="url"
            value={form.url}
            placeholder="https://www.linkedin.com/in/…"
            required
            onChange={(e) => update({ url: e.target.value, contact_id: null })}
          />
        </label>
        <label>
          Target job
          <select
            value={form.job_id || ""}
            onChange={(e) => {
              const job = roles.find((j) => j.id === +e.target.value);
              update({
                job_id: job?.id || null,
                company: form.company || job?.company || "",
              });
            }}
          >
            <option value="">Enter a role manually</option>
            {roles.map((j) => (
              <option value={j.id} key={j.id}>
                {j.title} · {j.company}
              </option>
            ))}
          </select>
        </label>
        {!form.job_id && (
          <label>
            Role of interest
            <input
              value={form.role}
              maxLength={180}
              onChange={(e) => update({ role: e.target.value })}
            />
          </label>
        )}
        <label>
          Personal note · {count}/200
          <textarea
            value={message}
            rows={4}
            onChange={(e) => write(e.target.value)}
            placeholder="Write your own or generate a note below."
          />
        </label>
        {note && <p role="alert">{note}</p>}
        <div className="buttons">
          <button className="primary" disabled={busy || count > 200}>
            {message.trim() ? "Add to connection requests" : "Generate message"}
          </button>
          {message && (
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={async () => {
                wait(true);
                say("");
                try {
                  const note = await request("linkedin/outreach", {
                    ...form,
                    alternative,
                  });
                  write(note.message);
                  change(!alternative);
                } catch (e) {
                  say((e as Error).message);
                } finally {
                  wait(false);
                }
              }}
            >
              Regenerate message
            </button>
          )}
          {message && (
            <button type="button" className="link" onClick={() => write("")}>
              Clear message
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

export function LinkedIn({ data, go, toggle, copy, reload, result }: Props) {
  const [tab, open] = useState(0),
    [target, setTarget] = useState<Job>();
  const saved = data.jobs.filter((j) => j.source !== "Sample" && j.saved);
  function cards(jobs: Job[]) {
    return (
      <Jobs
        jobs={jobs}
        recommend={tab === 5}
        go={go}
        toggle={toggle}
        recruit={(j) => {
          setTarget(j);
          open(1);
        }}
      />
    );
  }
  return (
    <div className="li-page">
      <Profile data={data} result={result} reload={reload} />
      <div className="panel tabs">
        {tabs.map(([s, Icon], i) => (
          <button
            key={s}
            aria-pressed={tab === i}
            className={tab === i ? "active" : ""}
            onClick={() => {
              setTarget(undefined);
              open(i);
            }}
          >
            <Icon size={16} />
            {s}
          </button>
        ))}
      </div>
      {(tab === 0 || tab === 5) && (
        <Discovery key={tab} {...{ data, go, reload }} recommend={tab === 5}>
          {cards}
        </Discovery>
      )}
      {tab === 0 && (
        <FindJobs data={data} reload={reload} showSaved={() => open(4)} />
      )}
      {(tab === 1 || tab === 2) && (
        <People
          key={tab}
          recruiter={tab === 1}
          data={data}
          reload={reload}
          go={go}
          job={target}
          onPrepared={() => open(3)}
        />
      )}
      {tab === 3 && <Queue {...{ data, go, reload, copy }} />}
      {tab === 4 && (
        <section className="panel form">
          <h2>Saved Jobs · {saved.length}</h2>
          {saved.length ? (
            cards(saved)
          ) : (
            <p>Save an opening in Find Jobs to track it here.</p>
          )}
        </section>
      )}
    </div>
  );
}
