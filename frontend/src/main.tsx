import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  BriefcaseBusiness,
  FileText,
  Users,
  MessageSquareText,
  ChartNoAxesColumn,
  Blocks,
  UserRound,
  Bell,
  ChevronDown,
  ChevronRight,
  Search,
  Menu,
  X,
  ArrowRight,
  Plus,
  Sparkles,
  ArrowUpRight,
  Copy,
  UploadCloud,
  LogOut,
  PanelLeft,
  Check,
  LoaderCircle,
} from "lucide-react";
import {
  Brand,
  Peaks,
  JobRow,
  PersonRow,
  PanelTitle,
  Avatar,
  Metrics,
  Chart,
  Logo,
  Match,
} from "./visuals";
import {
  request,
  date,
  statuses,
  profileFields,
  type State,
  type Job,
  type Person,
} from "./lib";
import "@fontsource-variable/inter/index.css";
import "./style.css";

const pages = [
  ["dashboard", "Dashboard", LayoutDashboard],
  ["jobs", "Job Discovery", BriefcaseBusiness],
  ["resumes", "Resume Builder", FileText],
  ["connections", "My Connections", Users],
  ["referrals", "Referral Assistant", MessageSquareText],
  ["tracker", "Application Tracker", ChartNoAxesColumn],
  ["profile", "My Profile", UserRound],
  ["integrations", "Integrations", Blocks],
] as const;
const subtitles: Record<string, string> = {
  dashboard: "Here’s what’s happening with your job search today.",
  jobs: "Find openings and compare them with your candidate profile.",
  resumes: "Tailor your experience to a job and keep each version.",
  connections: "Find people you know at companies hiring for your roles.",
  referrals: "Draft a personal request for a connection at a hiring company.",
  tracker: "Follow your applications from a saved role to an offer.",
  profile: "Review your resume details and edit search preferences.",
  integrations: "Manage your connected services and local settings.",
  details: "Compare this opening with your current profile.",
};
function Empty({ children }: { children: React.ReactNode }) {
  return <div className="empty">{children}</div>;
}
function Login({ reload }: { reload: () => void }) {
  const [msg, set] = useState("");
  return (
    <main className="login">
      <form
        className="panel form"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await request(
              "login",
              {},
              "POST",
              String(new FormData(e.currentTarget).get("password")),
            );
            reload();
          } catch {
            set("Check your owner token.");
          }
        }}
      >
        <Brand />
        <h1>Sign in</h1>
        <p>Enter the APP_TOKEN from your private .env file.</p>
        <input
          type="password"
          name="password"
          placeholder="Owner token"
          required
        />
        <button className="primary">Open workspace</button>
        {msg}
      </form>
    </main>
  );
}
function Root() {
  const [data, set] = useState<State>(),
    [error, fail] = useState("");
  async function reload() {
    const d = await request("workspace");
    set(d);
    fail("");
  }
  useEffect(() => {
    reload().catch((e) => fail(e.message));
  }, []);
  if (!data)
    return error === "Sign in required" ? (
      <Login reload={reload} />
    ) : (
      <div className="login">{error || "Opening workspace…"}</div>
    );
  return <Workspace data={data} reload={reload} />;
}
function Workspace({
  data: d,
  reload,
}: {
  data: State;
  reload: () => Promise<void>;
}) {
  const [route, setRoute] = useState(location.hash.slice(1) || "dashboard");
  const [page, arg, who] = route.split("/");
  const [menu, setMenu] = useState(""),
    [drawer, setDrawer] = useState(false),
    [compact, setCompact] = useState(false),
    [modal, setModal] = useState(""),
    [busy, setBusy] = useState(""),
    [toast, notify] = useState(""),
    [q, query] = useState(""),
    [loc, place] = useState(""),
    [filter, filterBy] = useState("All jobs"),
    [term, setTerm] = useState(""),
    [global, setGlobal] = useState(""),
    [status, stage] = useState("All"),
    [rid, version] = useState(0),
    [draft, setDraft] = useState<{
      message: string;
      length: number;
      includes_link: boolean;
    }>(),
    [csv, setCsv] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    function sync() {
      setRoute(location.hash.slice(1) || "dashboard");
      setDrawer(false);
      setMenu("");
      setModal("");
      setDraft(undefined);
      version(0);
      window.scrollTo(0, 0);
    }
    function key(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setMenu("");
        setModal("");
        setDrawer(false);
      }
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    }
    window.addEventListener("hashchange", sync);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("hashchange", sync);
      window.removeEventListener("keydown", key);
    };
  }, []);
  useEffect(() => {
    const id = setTimeout(() => notify(""), 4800);
    return () => clearTimeout(id);
  }, [toast]);
  function go(s: string) {
    setMenu("");
    setDrawer(false);
    setModal("");
    if (s === "matches" || s === "jobs") {
      filterBy(s === "matches" ? "Strong matches" : "All jobs");
      query("");
      place("");
      s = "jobs";
    }
    location.hash = s;
  }
  async function act(label: string, work: () => Promise<unknown>) {
    if (busy) return;
    setBusy(label);
    try {
      await work();
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  async function mutate(
    path: string,
    body: unknown,
    msg: string,
    method = "POST",
  ) {
    const r = await request(path, body, method);
    await reload();
    if (msg) notify(msg);
    return r;
  }
  const name = d.profile.name || "Job seeker",
    sample = d.settings.demo;
  const jobs = [...d.jobs].sort(
    (a, b) => (b.match.score ?? -1) - (a.match.score ?? -1),
  );
  const eligible = d.contacts.filter((p) => jobs.some((j) => j.key === p.key));
  const possible =
    page === "referrals"
      ? jobs.filter((j) => eligible.some((p) => p.key === j.key))
      : jobs;
  const job = possible.find((j) => j.id === Number(arg)) || possible[0];
  const people = d.contacts.filter((p) => p.key === job?.key);
  const person = people.find((p) => p.id === Number(who)) || people[0];
  const versions = d.resumes.filter((r) => r.job_id === job?.id);
  const cv = versions.find((r) => r.id === rid) || versions[0];
  const tracker = jobs
    .map((j) => ({ j, h: d.history.find((h) => h.job_id === j.id) }))
    .filter((x) => x.h || x.j.saved);
  const counts = statuses.map(
    (s) => tracker.filter(({ h }) => (h?.status || "Saved") === s).length,
  );
  const title = pages.find((p) => p[0] === page)?.[1] || "Job Details";
  const progress = Math.round(
    (profileFields.filter((k) => d.profile[k]).length / profileFields.length) *
      100,
  );
  function toggle(j: Job) {
    act("Saving", () =>
      mutate(
        "jobs/" + j.id + "/save?saved=" + !j.saved,
        {},
        j.saved ? "Bookmark removed" : "Saved to tracker",
        "PUT",
      ),
    );
  }
  function row(j: Job) {
    return (
      <JobRow
        key={j.id}
        job={j}
        open={() => go("details/" + j.id)}
        toggle={() => toggle(j)}
      />
    );
  }
  function refer(p: Person) {
    const j = jobs.find((j) => j.key === p.key);
    if (j) go("referrals/" + j.id + "/" + p.id);
    else setTerm(p.name);
  }
  function form(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    return Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
  }
  function upload(file: File | undefined, path: string) {
    if (!file) return;
    if (file.size > 5242880) return notify("Choose a file up to 5 MiB.");
    const body = new FormData();
    body.append("file", file);
    act("Importing", async () => {
      const r = await mutate(path, body, "");
      notify(
        path === "master"
          ? "Resume parsed. Review your details."
          : r.imported + " connections imported, " + r.skipped + " skipped",
      );
      setCsv(false);
    });
  }
  function fileInput(master: boolean) {
    return (
      <label className="drop">
        <UploadCloud size={26} />
        <b>{master ? "Upload master resume" : "Import Connections.csv"}</b>
        {master
          ? "PDF or DOCX · 5 MiB max"
          : "Official LinkedIn export · 5 MiB max"}
        <input
          type="file"
          accept={master ? ".pdf,.docx" : ".csv"}
          onChange={(e) =>
            upload(e.target.files?.[0], master ? "master" : "contacts")
          }
        />
      </label>
    );
  }
  const selectJob = (
    <label>
      Job
      <select
        value={job?.id || ""}
        onChange={(e) => go(page + "/" + e.target.value)}
      >
        {possible.map((j) => (
          <option key={j.id} value={j.id}>
            {j.title} · {j.company}
          </option>
        ))}
      </select>
    </label>
  );
  const selectCV = (
    <label>
      Resume version
      <select
        value={cv?.id || ""}
        onChange={(e) => {
          version(+e.target.value);
          setDraft(undefined);
        }}
      >
        {!versions.length && <option>No resume generated</option>}
        {versions.map((v) => (
          <option value={v.id} key={v.id}>
            Version {v.version} · {date(v.created)}
          </option>
        ))}
      </select>
    </label>
  );
  const noJobs = (
    <Empty>
      Add a job to get started.
      <button className="link" onClick={() => setModal("add")}>
        Add job <Plus size={16} />
      </button>
    </Empty>
  );
  const shown = jobs.filter(
    (j) =>
      q
        .toLowerCase()
        .split(" ")
        .every((w) =>
          (j.title + " " + j.company + " " + j.description)
            .toLowerCase()
            .includes(w),
        ) &&
      j.location
        .toLowerCase()
        .replace("bangalore", "bengaluru")
        .includes(loc.toLowerCase().replace("bangalore", "bengaluru")) &&
      (filter === "All jobs" ||
        (filter === "Saved" ? j.saved : (j.match.score ?? 0) >= 75)),
  );
  const discover = (alerts = false) =>
    act("Searching public sources", async () => {
      const r = await mutate(
        "search",
        { query: q, location: loc, refresh: !alerts, alerts },
        "",
      );
      notify(r.fetched + " listings retrieved. " + r.warnings.join(". "));
    });
  function generate() {
    act("Tailoring resume", async () => {
      await mutate("jobs/" + job.id + "/resumes", {}, "Resume created");
      version(0);
    });
  }
  function drive(fmt: string, share: boolean) {
    if (
      window.confirm(
        share
          ? "Allow anyone with the link to read this " +
              fmt.toUpperCase() +
              " on Google Drive?"
          : "Upload this " + fmt.toUpperCase() + " privately to Google Drive?",
      )
    )
      act("Updating Drive", () =>
        mutate(
          "drive/" + cv.id + "/" + fmt,
          { confirm_upload: true, confirm_public: share },
          share ? "Link sharing enabled" : "Uploaded privately",
        ),
      );
  }
  const primary =
    page === "dashboard" ? (
      <button className="primary" onClick={() => go("jobs")}>
        <Sparkles size={17} />
        Discover jobs
      </button>
    ) : page === "jobs" ? (
      <button className="primary" onClick={() => setModal("add")}>
        <Plus size={18} />
        Add job
      </button>
    ) : page === "connections" ? (
      <button className="primary" onClick={() => setCsv(!csv)}>
        <UploadCloud size={18} />
        Import CSV
      </button>
    ) : page === "tracker" ? (
      <button
        className="primary"
        onClick={() => go("update/" + jobs[0]?.id)}
        disabled={!jobs.length}
      >
        <Plus size={18} />
        Track job
      </button>
    ) : null;
  const showContacts = (list: Person[]) =>
    list.map((p) => <PersonRow key={p.id} person={p} open={() => refer(p)} />);
  const content = () => {
    switch (page) {
      case "dashboard":
        return (
          <>
            <Metrics data={d} go={go} />
            <div className="dashboardGrid">
              <section className="panel topjobs">
                <PanelTitle title="Top job matches" action={() => go("jobs")} />
                {jobs.length ? jobs.slice(0, 6).map(row) : noJobs}
              </section>
              <div className="rail">
                <section className="panel">
                  <PanelTitle
                    title="Application tracker"
                    action={() => go("tracker")}
                  />
                  <Chart counts={counts} />
                </section>
                <section className="panel referrals">
                  <PanelTitle
                    title="Referral opportunities"
                    action={() => go("referrals")}
                  />
                  {eligible.length ? (
                    showContacts(eligible.slice(0, 3))
                  ) : (
                    <Empty>
                      Import connections to see company matches.
                      <button
                        className="link"
                        onClick={() => go("connections")}
                      >
                        My connections <ArrowRight size={15} />
                      </button>
                    </Empty>
                  )}
                </section>
              </div>
            </div>
          </>
        );
      case "jobs":
        return (
          <>
            <form
              className="panel filters"
              onSubmit={(e) => {
                e.preventDefault();
                discover();
              }}
            >
              <input
                placeholder="Job title, company or skill"
                aria-label="Keywords"
                value={q}
                onChange={(e) => query(e.target.value)}
              />
              <input
                placeholder="Location"
                value={loc}
                onChange={(e) => place(e.target.value)}
              />
              <button className="primary">
                <Search size={16} />
                Search boards
              </button>
              {d.settings.alerts && (
                <button
                  className="secondary"
                  type="button"
                  onClick={() => discover(true)}
                >
                  Read alerts
                </button>
              )}
            </form>
            <section className="panel">
              <div className="tabs">
                {["All jobs", "Strong matches", "Saved"].map((s) => (
                  <button
                    key={s}
                    className={filter === s ? "active" : ""}
                    onClick={() => filterBy(s)}
                  >
                    {s}
                  </button>
                ))}
                <small>{shown.length} jobs</small>
              </div>
              {shown.length ? (
                shown.map(row)
              ) : (
                <Empty>
                  No matching jobs. Search public boards or add a job manually.
                </Empty>
              )}
            </section>
          </>
        );
      case "details":
        return job ? (
          <div className="columns">
            <section className="panel form">
              <button className="link" onClick={() => go("jobs")}>
                ← Job Discovery
              </button>
              <Logo name={job.company} />
              <h2>{job.title}</h2>
              <p>
                {job.company} · {job.location} · {job.experience}
              </p>
              <small>
                {job.source} {job.posted && " · " + job.posted}
              </small>
              <div className="buttons">
                <button
                  className="primary"
                  onClick={() => go("resumes/" + job.id)}
                >
                  Tailor resume
                </button>
                <button className="secondary" onClick={() => toggle(job)}>
                  {job.saved ? "Unsave" : "Save job"}
                </button>
                <button
                  className="secondary"
                  onClick={() => go("update/" + job.id)}
                >
                  Track application
                </button>
                {job.url && (
                  <a
                    className="link"
                    href={job.url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Apply <ArrowUpRight size={16} />
                  </a>
                )}
              </div>
              <h2>Job description</h2>
              <p className="pre">{job.description}</p>
            </section>
            <aside className="rail">
              <section className="panel form">
                <h2>Compatibility</h2>
                <Match job={job} />
                {job.match.reason ? (
                  <>
                    <p>{job.match.reason}</p>
                    <div className="chips">
                      {Object.entries(job.match.breakdown).map(([k, v]) => (
                        <span key={k}>
                          {k} +{v}
                        </span>
                      ))}
                    </div>
                    <b>Matching skills</b>
                    <p>{job.match.matching.join(", ") || "None detected"}</p>
                    <b>Missing skills</b>
                    <p>{job.match.missing.join(", ") || "None detected"}</p>
                    <b>Relevant projects</b>
                    <p>{job.match.projects.join(" · ") || "None detected"}</p>
                  </>
                ) : (
                  <button className="link" onClick={() => go("profile")}>
                    Complete your profile
                  </button>
                )}
              </section>
              <section className="panel">
                <PanelTitle title="Connections" />
                {people.length ? (
                  people.map((p) => (
                    <PersonRow
                      key={p.id}
                      person={p}
                      open={() => go("referrals/" + job.id + "/" + p.id)}
                    />
                  ))
                ) : (
                  <Empty>No matching connections</Empty>
                )}
              </section>
            </aside>
          </div>
        ) : (
          noJobs
        );
      case "profile":
        return (
          <div className="columns">
            <form
              key={JSON.stringify(d.profile)}
              className="panel form"
              onSubmit={(e) => {
                const p = form(e);
                act("Saving profile", () =>
                  mutate(
                    "profile",
                    p,
                    "Profile saved and matches updated",
                    "PUT",
                  ),
                );
              }}
            >
              <h2>Candidate details</h2>
              {fileInput(true)}
              {d.filename && <small>Master file · {d.filename}</small>}
              {profileFields.map((f) => (
                <label key={f}>
                  {f[0].toUpperCase() + f.slice(1)}
                  {f === "name" ? (
                    <input name={f} defaultValue={d.profile[f]} required />
                  ) : (
                    <textarea
                      name={f}
                      defaultValue={d.profile[f]}
                      rows={f === "projects" ? 5 : 2}
                    />
                  )}
                </label>
              ))}
              <button className="primary">Save profile</button>
            </form>
            <form
              className="panel form"
              onSubmit={(e) => {
                const p = form(e);
                act("Updating preferences", () =>
                  mutate(
                    "preferences",
                    {
                      ...p,
                      roles: p.roles.split(","),
                      locations: p.locations.split(","),
                    },
                    "Preferences updated",
                    "PUT",
                  ),
                );
              }}
            >
              <h2>Job preferences</h2>
              {Object.entries(d.preferences).map(([k, v]) => (
                <label key={k}>
                  {k[0].toUpperCase() + k.slice(1)}
                  {Array.isArray(v) ? " · comma separated" : ""}
                  <textarea
                    rows={k === "roles" ? 4 : 2}
                    name={k}
                    defaultValue={Array.isArray(v) ? v.join(", ") : v}
                    required
                  />
                </label>
              ))}
              <button className="primary">Save preferences</button>
            </form>
          </div>
        );
      case "resumes":
        return !job ? (
          noJobs
        ) : (
          <div className="columns rev">
            <section className="panel form">
              <h2>Tailor a resume</h2>
              {selectJob}
              <Match job={job} />
              <p>{job.match.reason || "Complete your profile first."}</p>
              <button className="primary" onClick={generate}>
                <Sparkles size={16} />
                Generate resume
              </button>
              {cv && (
                <>
                  {selectCV}
                  <small>Ranking provider · {cv.provider}</small>
                  {["pdf", "docx"].map((f) => (
                    <div className="buttons" key={f}>
                      <a
                        href={"/api/resumes/" + cv.id + "/" + f}
                        className="secondary"
                      >
                        Download {f.toUpperCase()}
                      </a>
                      {cv.drive[f] ? (
                        <>
                          <a
                            href={cv.drive[f].webViewLink}
                            target="_blank"
                            rel="noreferrer"
                            className="link"
                          >
                            Open Drive
                          </a>
                          {cv.drive[f].public ? (
                            <button
                              className="link"
                              onClick={() => copy(cv.drive[f].webViewLink)}
                            >
                              Copy link
                            </button>
                          ) : (
                            <button
                              className="link"
                              onClick={() => drive(f, true)}
                            >
                              Enable sharing
                            </button>
                          )}
                        </>
                      ) : (
                        <button
                          className="link"
                          onClick={() =>
                            d.settings.drive
                              ? drive(f, false)
                              : go("integrations")
                          }
                        >
                          {d.settings.drive
                            ? "Upload to Drive"
                            : "Connect Drive"}
                        </button>
                      )}
                    </div>
                  ))}
                </>
              )}
            </section>
            <section className="panel form paper">
              {cv ? (
                <>
                  <h1>{cv.sections.name}</h1>
                  {[
                    "contact",
                    "target",
                    "summary",
                    "skills",
                    "experience",
                    "projects",
                    "education",
                    "certifications",
                    "achievements",
                  ].map(
                    (s) =>
                      cv.sections[s] && (
                        <div key={s}>
                          {s !== "contact" && (
                            <b>{s === "target" ? "Target role" : s}</b>
                          )}
                          <p className="pre">{cv.sections[s]}</p>
                        </div>
                      ),
                  )}
                </>
              ) : (
                <Empty>Generate a version to preview it here.</Empty>
              )}
            </section>
          </div>
        );
      case "connections":
        return (
          <section className="panel form">
            {(csv || !d.contacts.length) && fileInput(false)}
            <input
              placeholder="Search by name, company or position"
              value={term}
              onChange={(e) => setTerm(e.target.value)}
            />
            {d.contacts
              .filter((p) =>
                (p.name + p.company + p.position)
                  .toLowerCase()
                  .includes(term.toLowerCase()),
              )
              .map((p) => (
                <div key={p.id} className="contact">
                  <Avatar {...p} />
                  <div className="flex-1">
                    <b>{p.name}</b>
                    <p>
                      {p.position} · {p.company}
                    </p>
                    <small>
                      {p.connected} {p.email}
                    </small>
                  </div>
                  {!p.sample && (
                    <a
                      href={p.url}
                      rel="noreferrer"
                      target="_blank"
                      className="link"
                    >
                      LinkedIn <ArrowUpRight size={16} />
                    </a>
                  )}
                  {eligible.includes(p) && (
                    <button className="secondary" onClick={() => refer(p)}>
                      View jobs
                    </button>
                  )}
                </div>
              ))}
          </section>
        );
      case "referrals":
        return job && person ? (
          <div className="columns rev">
            <section className="panel form">
              <h2>Referral details</h2>
              {selectJob}
              <label>
                Connection
                <select
                  value={person.id}
                  onChange={(e) =>
                    go("referrals/" + job.id + "/" + e.target.value)
                  }
                >
                  {people.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              {selectCV}
              <button
                className="primary"
                onClick={() =>
                  act("Drafting", async () =>
                    setDraft(
                      await request("referrals", {
                        job_id: job.id,
                        contact_id: person.id,
                        resume_id: cv?.id,
                      }),
                    ),
                  )
                }
              >
                <Sparkles size={16} />
                Generate message
              </button>
            </section>
            <section className="panel form">
              <div className="contact">
                <Avatar {...person} />
                <div>
                  <b>{person.name}</b>
                  <p>
                    {person.position} at {person.company}
                  </p>
                </div>
              </div>
              <h2>Connection message</h2>
              <div className="message">
                {draft?.message || "Generate a message for this connection."}
              </div>
              <small>
                {draft?.length || 0} / 200 characters{" "}
                {draft?.includes_link ? " · Resume linked" : ""}
              </small>
              <div className="buttons">
                <button
                  className="primary"
                  disabled={!draft}
                  onClick={() => copy(draft!.message)}
                >
                  <Copy size={16} />
                  Copy message
                </button>
                {!person.sample && (
                  <a
                    className="secondary"
                    target="_blank"
                    rel="noreferrer"
                    href={person.url}
                  >
                    Open LinkedIn profile <ArrowUpRight size={16} />
                  </a>
                )}
              </div>
              <p>
                {person.sample
                  ? "Sample contact. Import your own CSV to open real profiles."
                  : "Review your message and send it manually on LinkedIn."}
              </p>
            </section>
          </div>
        ) : (
          <section className="panel">
            <Empty>
              Import connections and add jobs at their companies to draft a
              referral.
              <button className="link" onClick={() => go("connections")}>
                My Connections
              </button>
            </Empty>
          </section>
        );
      case "tracker":
        return (
          <section className="panel">
            <div className="tabs">
              {["All", ...statuses].map((s) => (
                <button
                  key={s}
                  className={status === s ? "active" : ""}
                  onClick={() => stage(s)}
                >
                  {s}
                </button>
              ))}
            </div>
            {tracker
              .filter(
                ({ h }) =>
                  status === "All" || (h?.status || "Saved") === status,
              )
              .map(({ j, h }) => (
                <button
                  className="track"
                  key={j.id}
                  onClick={() => go("update/" + j.id)}
                >
                  <Logo name={j.company} />
                  <div className="min-w-0 flex-1">
                    <strong>{j.title}</strong>
                    <small>
                      {j.company} · {date(h?.created || j.created)}{" "}
                      {h?.resume_id &&
                        " · Resume v" +
                          d.resumes.find((v) => v.id === h.resume_id)?.version}
                    </small>
                  </div>
                  <span className="match low">{h?.status || "Saved"}</span>
                  <ChevronRight size={17} />
                </button>
              ))}
            {!tracker.length && (
              <Empty>Save jobs to add them to your tracker.</Empty>
            )}
          </section>
        );
      case "update":
        return job ? (
          <div className="columns">
            <form
              className="panel form"
              key={job.id}
              onSubmit={(e) => {
                const p = form(e);
                act("Updating tracker", async () => {
                  await mutate(
                    "tracker",
                    {
                      job_id: job.id,
                      status: p.status,
                      resume_id: Number(p.resume) || null,
                    },
                    "Application tracked",
                  );
                  stage("All");
                  go("tracker");
                });
              }}
            >
              <h2>Update application</h2>
              {selectJob}
              <label>
                Status
                <select
                  name="status"
                  defaultValue={
                    d.history.find((h) => h.job_id === job.id)?.status
                  }
                >
                  {statuses.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label>
                Resume
                <select
                  name="resume"
                  defaultValue={
                    d.history.find((h) => h.job_id === job.id)?.resume_id || ""
                  }
                >
                  <option value="">No resume linked</option>
                  {versions.map((v) => (
                    <option value={v.id} key={v.id}>
                      Version {v.version}
                    </option>
                  ))}
                </select>
              </label>
              <button className="primary">Save status</button>
              <button
                type="button"
                className="link"
                onClick={() => go("details/" + job.id)}
              >
                View job details
              </button>
            </form>
            <section className="panel form">
              <h2>Status history</h2>
              {d.history
                .filter((h) => h.job_id === job.id)
                .map((h) => (
                  <p key={h.id}>
                    {date(h.created)} · {h.status}{" "}
                    {h.resume_id && " · Resume #" + h.resume_id}
                  </p>
                ))}
            </section>
          </div>
        ) : (
          noJobs
        );
      case "integrations":
        return (
          <div className="grid gap-5 md:grid-cols-2">
            {[
              [
                "Google Drive",
                sample
                  ? "Disabled in sample mode."
                  : d.settings.drive
                    ? "Connected. Upload a private file from Resume Builder."
                    : d.settings.configured
                      ? "Connect your Google account to upload a resume."
                      : "Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env, then restart.",
              ],
              [
                "AI provider",
                d.settings.ai +
                  " · Change AI_PROVIDER in .env to local, ollama or openai. Local ranking runs offline.",
              ],
              [
                "ChatGPT connector",
                sample
                  ? "Disabled in sample mode. Run the private app to use MCP."
                  : d.settings.mcp +
                    " · " +
                    (d.settings.oauth ? "OAuth" : "Private bearer token") +
                    ". See mcp_server/README.md for setup.",
              ],
              [
                "Job sources",
                d.settings.boards +
                  ". Configure JOB_BOARDS and optional IMAP settings in .env.",
              ],
            ].map(([t, s], i) => (
              <section className="panel form" key={t}>
                <h2>{t}</h2>
                <p>{s}</p>
                {i === 0 && d.settings.configured && (
                  <button
                    className="primary"
                    onClick={() =>
                      act("Connecting", async () => {
                        location.href = (await request("google/start", {})).url;
                      })
                    }
                  >
                    {d.settings.drive ? "Reconnect" : "Connect Google Drive"}
                  </button>
                )}
              </section>
            ))}
          </div>
        );
      default:
        return (
          <Empty>
            <button onClick={() => go("dashboard")}>Back to dashboard</button>
          </Empty>
        );
    }
  };
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      notify("Copied to clipboard");
    } catch {
      notify("Select the text and copy it manually.");
    }
  }
  return (
    <div
      className={[
        "shell",
        drawer ? "drawer" : "",
        compact ? "compact" : "",
      ].join(" ")}
      onClick={() => setMenu("")}
    >
      {drawer && <div className="shade" onClick={() => setDrawer(false)} />}
      <aside className="sidebar">
        <Brand />
        <nav>
          {pages.map(([key, label, Icon], i) => (
            <React.Fragment key={key}>
              {(i === 0 || i === 6) && (
                <div className="navlabel">{i ? "Account" : "Workspace"}</div>
              )}
              <button
                title={label}
                className={
                  page === key ||
                  (page === "details" && key === "jobs") ||
                  (page === "update" && key === "tracker")
                    ? "selected"
                    : ""
                }
                onClick={() => go(key)}
              >
                <Icon size={19} />
                <span>{label}</span>
              </button>
            </React.Fragment>
          ))}
        </nav>
        <div className="strength">
          <div className="flex items-center justify-between">
            <b>Profile strength</b>
            <b className="purple">{progress}%</b>
          </div>
          <div className="progress">
            <div style={{ width: progress + "%" }} />
          </div>
          <button className="link" onClick={() => go("profile")}>
            {progress === 100 ? "Review" : "Complete"} profile{" "}
            <ArrowRight size={15} />
          </button>
          <Peaks />
        </div>
      </aside>
      <div className="body">
        <header>
          <button
            className="hamb"
            aria-label="Menu"
            onClick={() => setDrawer(true)}
          >
            <Menu />
          </button>
          <button
            className="collapseBtn"
            aria-label="Toggle sidebar"
            onClick={() => setCompact(!compact)}
          >
            <PanelLeft size={19} />
          </button>
          <b>{title}</b>
          <div className="spacer" />
          <form
            className="global"
            onSubmit={(e) => {
              e.preventDefault();
              go("jobs");
              query(global);
              setGlobal("");
            }}
          >
            <Search size={17} />
            <input
              ref={searchRef}
              placeholder="Search jobs, companies..."
              value={global}
              onChange={(e) => setGlobal(e.target.value)}
            />
            <kbd>⌘ K</kbd>
          </form>
          <button
            className="bell"
            aria-label="Recent activity"
            onClick={(e) => {
              e.stopPropagation();
              setMenu(menu === "bell" ? "" : "bell");
            }}
          >
            <Bell size={20} />
            {jobs.length > 0 && <i />}
          </button>
          <button
            className="account"
            onClick={(e) => {
              e.stopPropagation();
              setMenu(menu === "account" ? "" : "account");
            }}
          >
            <Avatar name={name} sample={sample} />
            <span>{name}</span>
            <ChevronDown size={15} />
          </button>
          {menu && (
            <div className="popup panel">
              {menu === "account" ? (
                <>
                  <button onClick={() => go("profile")}>
                    <UserRound /> My Profile
                  </button>
                  <button onClick={() => go("integrations")}>
                    <Blocks /> Integrations
                  </button>
                  {sample ? (
                    <small>Sample workspace · Temporary data</small>
                  ) : (
                    <button
                      onClick={() =>
                        request("logout", {}).then(() => location.reload())
                      }
                    >
                      <LogOut />
                      Sign out
                    </button>
                  )}
                </>
              ) : (
                <>
                  <b>Recent activity</b>
                  {!d.jobs.length && <p>No recent activity</p>}
                  {d.jobs.slice(0, 4).map((j) => (
                    <button key={j.id} onClick={() => go("details/" + j.id)}>
                      Added {j.title} at {j.company}
                    </button>
                  ))}
                </>
              )}
            </div>
          )}
        </header>
        <main>
          <div className="intro">
            <div>
              <h1>
                {page === "dashboard" ? (
                  <>
                    Welcome back, {name.split(" ")[0]}{" "}
                    <span className="wave">👋</span>
                  </>
                ) : page === "update" ? (
                  "Application Tracker"
                ) : (
                  title
                )}
              </h1>
              <p>{subtitles[page] || subtitles.tracker}</p>
            </div>
            {primary}
          </div>
          {content()}
          {sample && (
            <div className="foot">
              Sample workspace · Changes are temporary · Use sample files only
            </div>
          )}
        </main>
      </div>
      {modal && (
        <div
          className="overlay"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) setModal("");
          }}
        >
          <form
            className="panel form dialog"
            onSubmit={(e) => {
              const p = form(e);
              act("Adding job", async () => {
                const r =
                  p.title || p.description
                    ? await mutate("jobs", p, "Job added")
                    : (await mutate("search", { url: p.url }, "Job imported"))
                        .jobs[0];
                go("details/" + r.id);
              });
            }}
          >
            <div className="flex justify-between">
              <h2>Add job</h2>
              <button
                type="button"
                aria-label="Close"
                onClick={() => setModal("")}
              >
                <X size={20} />
              </button>
            </div>
            <label>
              Job URL
              <input name="url" type="url" placeholder="https://…" />
            </label>
            <p>
              Paste a Greenhouse, Lever or Ashby URL, or enter the details below
              for any job.
            </p>
            {["title", "company", "location", "experience"].map((f) => (
              <label key={f}>
                {f[0].toUpperCase() + f.slice(1)}
                <input name={f} />
              </label>
            ))}
            <label>
              Job description
              <textarea name="description" rows={4} />
            </label>
            <button className="primary">Add job</button>
          </form>
        </div>
      )}
      {(toast || busy) && (
        <div role="status" className="toast">
          {busy && <LoaderCircle size={17} className="animate-spin" />}
          {busy || toast}
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<Root />);
