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
  match: {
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
  drive: Record<string, { public: boolean; webViewLink: string }>;
};
export type Status = {
  id: number;
  job_id: number;
  status: string;
  created: string;
  resume_id?: number;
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
  settings: {
    demo: boolean;
    drive: boolean;
    configured: boolean;
    ai: string;
    mcp: string;
    oauth: boolean;
    alerts: boolean;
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
export async function request(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  token = "",
) {
  const file = body instanceof FormData;
  const r = await fetch("/api/" + path, {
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
  return data;
}
