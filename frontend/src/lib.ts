export type Job = {
  id: number;
  company: string;
  key: string;
  title: string;
  description: string;
  experience: string;
  skills: string[];
  location: string;
  source: string;
  posted: string;
  url: string;
  saved: boolean;
  created: string;
  mode?: string;
  status?: string;
  verified?: string;
  salary?: string;
  requirements?: string;
  match: {
    education_gap?: string;
    learning_plan?: string[];
    score?: number;
    matching: string[];
    missing: string[];
    experience_gap: string;
    projects: string[];
    reason: string;
    breakdown: Record<string, number>;
  };
};
export type Person = {
  name: string;
  id: number;
  key: string;
  url: string;
  position: string;
  company: string;
  sample?: boolean;
  domain?: string;
  verified_on?: string;
  years?: number;
  source?: string;
  connected: string;
  email: string;
};
export type Resume = {
  id: number;
  job_id: number;
  version: number;
  created: string;
  sections: Record<string, string>;
  keywords: string[];
  provider: string;
  ats?: { coverage: number; missing: string[] };
  changed?: string[];
  drive: Record<string, { public: boolean; webViewLink: string }>;
};
export type Status = {
  id: number;
  job_id: number;
  status: string;
  created: string;
  resume_id?: number;
  notes?: string;
  follow_up?: string;
  result?: string;
  application_date?: string;
};
export type State = {
  jobs: Job[];
  contacts: Person[];
  resumes: Resume[];
  history: Status[];
  profile: Record<string, string>;
  filename: string;
  preferences: {
    roles: string[];
    locations: string[];
    education: string;
    experience: string;
  };
  links: {
    id: string;
    url: string;
    format: string;
    provider: string;
    hits: number;
    active: boolean;
    revoked: boolean;
    expires: number;
    resume_id: number;
  }[];
  queue: {
    record_id: string;
    contact_id?: number;
    job_id?: number;
    resume_id?: number;
    history?: { state: string; at: string }[];
    alternative?: boolean;
    name: string;
    message: string;
    link?: string;
    title: string;
    company: string;
    state: string;
    url: string;
    sample: boolean;
    length: number;
    recorded: string;
  }[];
  stats: {
    discovered: number;
    shortlisted: number;
    resumes: number;
    prepared: number;
    sent: number;
    applied: number;
    interview_percent: number;
    by_company: Record<string, number>;
  };
  notifications: { text: string }[];
  schedule: {
    enabled: boolean;
    alerts: boolean;
    hour: number;
    reminders: boolean;
  };
  mail: {
    subject: string;
    category: string;
    links: { title: string; url: string; site: string }[];
  }[];
  sync: { source: string; count: number; ok: boolean; recorded: string }[];
  tasks: { action: string; status: string }[];
  settings: {
    member: boolean;
    linkedin: boolean;
    gmail: boolean;
    drafts: boolean;
    storage: string;
    workers: boolean;
    demo: boolean;
    drive: boolean;
    configured: boolean;
    ai: string;
    mcp: string;
    oauth: boolean;
    alerts: boolean;
    can_refresh: boolean;
    boards: string;
  };
};
export const statuses = ["Saved", "Applied", "Interview", "Offer", "Rejected"];
export const colors = ["#a78bfa", "#7054ee", "#4298f7", "#16bb91", "#ff9a62"];
export const profileFields = [
  "name",
  "contact",
  "summary",
  "skills",
  "education",
  "experience",
  "projects",
  "certifications",
  "achievements",
];
export const date = (s: string) =>
  new Date(s).toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
export function ago(s: string) {
  let h = Math.floor((Date.now() - Date.parse(s)) / 3600000);
  return h < 1
    ? "Just now"
    : h < 24
      ? h + "h ago"
      : Math.floor(h / 24) + "d ago";
}
const API_BASE = (
  (import.meta as ImportMeta & { env?: { VITE_API_URL?: string } }).env
    ?.VITE_API_URL || "/api"
).replace(/\\/$/, "");

export async function request(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  token = "",
): Promise<any> {
  const file = body instanceof FormData;
  const r = await fetch(API_BASE + "/" + path, {
    method,
    body: file ? body : JSON.stringify(body),
    headers: {
      "X-CareerConnect": "1",
      ...(!file ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(data.detail || "Request failed. Please retry.");
  if (data.task) {
    for (let i = 0; i < 150; i++) {
      await new Promise((resolve) => setTimeout(resolve, 2000));
      const result = await request("tasks/" + data.task);
      if (result.status === "complete") return result.result;
      if (result.status === "failed")
        throw Error(
          "Task failed. Check the account settings and integration permissions.",
        );
    }
    throw Error("Still queued. Check the task status in Account Settings.");
  }
  return data;
}
