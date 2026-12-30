import {
  Bookmark,
  Building2,
  ArrowRight,
  ChevronRight,
  MapPin,
  Clock3,
  BriefcaseBusiness,
  ScanLine,
  FileText,
  Users,
  Target,
  Crosshair,
} from "lucide-react";
import {
  type Job,
  type Person,
  type State,
  ago,
  colors,
  statuses,
} from "./lib";
export function Brand() {
  return (
    <div className="brand">
      <svg viewBox="0 0 38 38" width="36">
        <defs>
          <linearGradient id="brand" x2="1" y2="1">
            <stop stopColor="#926aff" />
            <stop offset="1" stopColor="#5836df" />
          </linearGradient>
        </defs>
        <rect width="38" height="38" rx="11" fill="url(#brand)" />
        <path
          d="m8 21 11 6 11-6m-22-4 11 6 11-6"
          stroke="white"
          strokeWidth="2.2"
          fill="none"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path d="m8 13 11-6 11 6-11 6z" fill="white" />
      </svg>
      CareerConnect<span>AI</span>
    </div>
  );
}
export function Peaks() {
  return (
    <svg viewBox="0 0 200 84" className="peaks" aria-hidden>
      <defs>
        <linearGradient id="peak" x2="0" y2="1">
          <stop stopColor="#9273fc" />
          <stop offset="1" stopColor="#cabeff" />
        </linearGradient>
      </defs>
      <g fill="#b2a1fd">
        <path d="m45 23 2 5 5 2-5 2-2 5-2-5-5-2 5-2zM159 26l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5z" />
        <circle cx="73" cy="14" r="2" />
        <circle cx="176" cy="14" r="1.6" />
      </g>
      <path
        d="M0 65 26 49 42 57 77 31 118 64 162 42 200 59V84H0"
        fill="#dbd3ff"
      />
      <path d="M0 76 53 53 80 66 121 28 185 84H0" fill="url(#peak)" />
      <path d="m121 28-12 25 12-6 3 8 7-5 13 4z" fill="#fff" opacity=".8" />
      <path d="m121 28 4 27 20 29h36z" fill="#815bf0" opacity=".42" />
      <path d="M0 65Q53 91 102 74T200 55V84H0" fill="#b29afb" opacity=".8" />
      <path d="M121 29V5" stroke="#6540ce" strokeWidth="2" />
      <path d="M122 5q7-4 15 0t12-1v13q-6 4-13 0t-14 0" fill="#7750f1" />
    </svg>
  );
}
export function Logo({ name }: { name: string }) {
  const icons: Record<string, React.ReactNode> = {
    Google: (
      <svg viewBox="0 0 48 48">
        <path
          fill="#4285F4"
          d="M46 24.5q0-2.3-.4-4.5H24v9h12.4a11 11 0 0 1-4.6 7v6h7.5Q46 36 46 24.5"
        />
        <path
          fill="#34A853"
          d="M24 47q9.2 0 15.3-5l-7.5-6q-3 2.2-7.8 2.2A14 14 0 0 1 10.8 29H3v6A23 23 0 0 0 24 47"
        />
        <path fill="#FBBC05" d="M10.8 29q-1.8-5 0-10v-6H3a24 24 0 0 0 0 22z" />
        <path
          fill="#EA4335"
          d="M24 10q5.2 0 9.2 3.6L40 7A23.5 23.5 0 0 0 3 13l7.8 6A14 14 0 0 1 24 10"
        />
      </svg>
    ),
    Microsoft: (
      <svg viewBox="0 0 22 22">
        {["#f35325", "#81bc06", "#05a6f0", "#ffba08"].map((c, i) => (
          <rect
            key={c}
            x={1 + (i % 2) * 10.5}
            y={1 + Math.floor(i / 2) * 10.5}
            width="9.5"
            height="9.5"
            fill={c}
          />
        ))}
      </svg>
    ),
    Amazon: (
      <svg viewBox="0 0 34 34">
        <text
          x="6"
          y="23"
          fontSize="32"
          fontWeight="bold"
          fontFamily="Georgia"
          fill="#161923"
        >
          a
        </text>
        <path
          d="M3 25Q16 36 30 25Q17 31 3 25M26 24l5 1-2 4"
          fill="#ff9700"
          stroke="#ff9700"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
      </svg>
    ),
    Atlassian: (
      <svg viewBox="0 0 32 32">
        <path
          fill="#1667ed"
          d="M15 2Q10 11 15 20l5 10h12zM9 13Q8 12 7 14L0 30h14q2-10-5-17"
        />
      </svg>
    ),
    Adobe: (
      <svg viewBox="0 0 32 32" fill="#f42525">
        <path d="M1 2h11L1 30zm30 0H20l11 28zM16 12l7 18h-5l-2-5h-5z" />
      </svg>
    ),
  };
  return <div className="logo">{icons[name] || name[0]}</div>;
}
export function Avatar({
  name,
  id = 0,
  sample = false,
}: {
  name: string;
  id?: number;
  sample?: boolean;
}) {
  const photos = [
    "1500648767791-00dcc994a43e",
    "1534528741775-53994a69daeb",
    "1506794778202-cad84cf45f1d",
    "1580489944761-15a19d654956",
    "1507003211169-0a1dd7228f2d",
  ];
  return sample && photos[id] ? (
    <img className="avatar" alt="" src={"/photos/" + photos[id] + ".jpg"} />
  ) : (
    <span className="avatar">
      {name
        .split(" ")
        .map((s) => s[0])
        .slice(0, 2)
        .join("")}
    </span>
  );
}
export function Match({ job }: { job: Job }) {
  const s = job.match.score;
  return (
    <span className={"match " + ((s ?? 0) < 70 ? "low" : "")}>
      {s === undefined ? "Unscored" : s + "% match"}
    </span>
  );
}
export function JobRow({
  job: j,
  open,
  toggle,
}: {
  job: Job;
  open: () => void;
  toggle: () => void;
}) {
  return (
    <div className="jobrow">
      <button className="rowmain" onClick={open}>
        <Logo name={j.company} />
        <span className="min-w-0 flex-1">
          <strong>{j.title}</strong>
          <small>
            {j.company}
            <i /> <MapPin size={13} />
            {j.location}
            <i />
            {j.source === "Sample"
              ? "Sample"
              : j.status === "active"
                ? "Verified"
                : j.status === "expired"
                  ? "Expired"
                  : "Unverified"}{" "}
            · {ago(j.created)}
          </small>
        </span>
        <Match job={j} />
      </button>
      {j.source !== "Sample" && (
        <a
          className="bookmark"
          href={"#company/" + j.id}
          title={"Company intelligence · " + j.company}
          aria-label={"Company intelligence for " + j.company}
        >
          <Building2 size={18} />
        </a>
      )}
      <button
        className={"bookmark " + (j.saved ? "purple" : "")}
        aria-label={(j.saved ? "Unsave " : "Save ") + j.title}
        onClick={toggle}
      >
        <Bookmark size={19} fill={j.saved ? "currentColor" : "none"} />
      </button>
    </div>
  );
}
export function PersonRow({
  person: p,
  open,
}: {
  person: Person;
  open: () => void;
}) {
  return (
    <button className="person" onClick={open}>
      <Avatar {...p} />
      <div className="min-w-0 flex-1">
        <strong>{p.name}</strong>
        <small>
          {p.position} at {p.company}
        </small>
      </div>
      <ChevronRight size={18} />
    </button>
  );
}
export function PanelTitle({
  title,
  action,
  label = "View all",
}: {
  title: string;
  action?: () => void;
  label?: string;
}) {
  return (
    <div className="panelTitle">
      <h2>{title}</h2>
      {action && (
        <button className="link" onClick={action}>
          {label}
          <ArrowRight size={15} />
        </button>
      )}
    </div>
  );
}
const curves = [
  "M0 34 Q6 35 12 28T24 27 T38 20 T51 22 T65 18 T78 12 T91 8 T106 3",
  "M0 35 Q5 30 12 31T25 24 T38 25 T54 16 T70 21 T84 13 T96 10 L106 4",
  "M0 35 Q7 35 14 31T28 29 T41 20 T55 22 T70 17 T82 14 T95 10 L106 2",
  "M0 34 Q8 34 14 29T26 26 T42 22 T57 15 T74 18 T87 12 T98 10 L106 4",
];
export function Metrics({
  data,
  go,
}: {
  data: State;
  go: (p: string) => void;
}) {
  const metrics = [
    {
      title: "Jobs discovered",
      icon: BriefcaseBusiness,
      c: "#7454ed",
      page: "jobs",
      items: data.jobs,
    },
    {
      title: "Strong matches",
      icon: Target,
      c: "#10b58a",
      page: "matches",
      items: data.jobs.filter(
        (j) => j.status !== "expired" && (j.match.score ?? 0) >= 75,
      ),
    },
    {
      title: "Resumes created",
      icon: FileText,
      c: "#3885f8",
      page: "resumes",
      items: data.resumes,
    },
    {
      title: "Referral opportunities",
      icon: Users,
      c: "#f69036",
      page: "referrals",
      items: data.jobs.filter(
        (j) =>
          j.status !== "expired" && data.contacts.some((p) => p.key === j.key),
      ),
    },
  ];
  return (
    <div className="metrics">
      {metrics.map(({ icon: Icon, title, c, page, items }, i) => {
        const recent = items.filter(
          (x) => Date.now() - Date.parse(x.created) < 604800000,
        ).length;
        const points = Array.from(
          { length: 8 },
          (_, i) =>
            items.filter(
              (x) => Date.now() - Date.parse(x.created) < 86400000 * i,
            ).length,
        );
        const path = data.settings.demo
          ? curves[i]
          : points
              .reverse()
              .map(
                (v, n) =>
                  (n ? "L" : "M") +
                  n * 15 +
                  " " +
                  (34 - (30 * (recent - v)) / Math.max(1, recent)),
              )
              .join(" ");
        return (
          <button
            className="metric panel"
            key={page}
            style={{ "--accent": c } as React.CSSProperties}
            onClick={() => go(page)}
          >
            <div className="flex items-center gap-2.5">
              <span className="tint">
                <Icon size={19} />
              </span>
              {title}
            </div>
            <div className="flex justify-between items-center mt-3">
              <b>{items.length}</b>
              <svg className="spark" viewBox="0 0 108 44" aria-hidden>
                <defs>
                  <linearGradient id={page} x2="0" y2="1">
                    <stop stopColor={c} stopOpacity=".22" />
                    <stop offset="1" stopColor={c} stopOpacity="0" />
                  </linearGradient>
                </defs>
                <path d={path + " V44 H0Z"} fill={"url(#" + page + ")"} />
                <path
                  d={path}
                  stroke={c}
                  fill="none"
                  strokeLinecap="round"
                  strokeWidth="2.4"
                />
              </svg>
            </div>
            <small>
              <span className="gain">+{recent}</span> this week
            </small>
          </button>
        );
      })}
    </div>
  );
}
export function Chart({
  counts,
  labels = statuses,
}: {
  counts: number[];
  labels?: string[];
}) {
  const total = counts.reduce((a, b) => a + b, 0);
  let offset = 0;
  return (
    <div className="chart">
      <div className="chartRing">
        <svg viewBox="0 0 120 120">
          <circle
            cx="60"
            cy="60"
            r="51"
            stroke="#f0f0fa"
            fill="none"
            strokeWidth="15"
          />
          {counts.map((n, i) => {
            const len = total ? (n * 100) / total : 0;
            offset += len;
            return n ? (
              <circle
                key={i}
                cx="60"
                cy="60"
                r="51"
                pathLength="100"
                stroke={colors[i % colors.length]}
                fill="none"
                strokeWidth="15"
                strokeDasharray={Math.max(0.2, len - 1) + " 100"}
                strokeDashoffset={len - offset}
                transform="rotate(-90 60 60)"
              />
            ) : null;
          })}
        </svg>
        <div>
          <b>{total}</b>
          <small>Total jobs</small>
        </div>
      </div>
      <div className="legend">
        {labels.map((s, i) => (
          <div key={s}>
            <span style={{ background: colors[i % colors.length] }} />
            {s}
            <b>{counts[i]}</b>
          </div>
        ))}
      </div>
    </div>
  );
}
