import { useCallback, useEffect, useMemo, useState, useRef } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import html2pdf from "html2pdf.js";
import { Navigate, useLocation } from "react-router-dom";
import { Toaster, toast } from "sonner";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import PageContainer from "../components/layout/PageContainer";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Select } from "../components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { Textarea } from "../components/ui/textarea";
import { cn, getTrafficLightMetric } from "../lib/utils";
import InstallationAnalyticsView from "../components/installation/InstallationAnalyticsView";
import InstallationSurveyExplorer from "../components/installation/InstallationSurveyExplorer";
import InstallationTrendsView from "../components/installation/InstallationTrendsView";
import PlatformUserGuidePage from "../components/user-guide/PlatformUserGuidePage";
import SurveysDataTable from "../components/b2b/SurveysDataTable";
import ReviewQueueDataTable from "../components/b2b/ReviewQueueDataTable";
import PlannedVisitsDataTable from "../components/b2b/PlannedVisitsDataTable";
import BusinessesDataTable from "../components/b2b/BusinessesDataTable";
import ExecutivesDataTable from "../components/b2b/ExecutivesDataTable";
import ActionPointsDataTable from "../components/b2b/ActionPointsDataTable";
import SimpleStatusDataTable from "../components/shared/SimpleStatusDataTable";
import EmailRecipientsInput from "../components/shared/EmailRecipientsInput";
import EntityCombobox from "../components/shared/EntityCombobox";
import ActionDialog from "../components/shared/ActionDialog";
import { ReviewActionPoints, ReviewSaveBar } from "../components/shared/ReviewEditorParts";
import { dirtyReviewResponseIds } from "../components/shared/reviewDrafts";
import ChartScope, { chartScopeText } from "../components/shared/ChartScope";
import { CHART_SEMANTIC, CHART_SERIES } from "../lib/chartColors";
import Disclosure from "../components/shared/Disclosure";
import DateRangeFilter, { describeDateRange } from "../components/shared/DateRangeFilter";
import Field from "../components/shared/Field";
import FilterBar from "../components/shared/FilterBar";
import SidePanel from "../components/shared/SidePanel";
import ReportStep from "../components/shared/ReportStep";
import ReportTypePicker from "../components/shared/ReportTypePicker";
import InfoHint from "../components/shared/InfoHint";
import MysteryReviewQueueSection from "../features/mystery-shopper/components/MysteryReviewQueueSection";
import MysteryVisitDetailCard from "../features/mystery-shopper/components/MysteryVisitDetailCard";
import MysterySurveyResultsSection from "../features/mystery-shopper/components/MysterySurveyResultsSection";
import MysteryReportsSection from "../features/mystery-shopper/components/MysteryReportsSection";
import MysteryAnalyticsSummarySection from "../features/mystery-shopper/components/MysteryAnalyticsSummarySection";
import MysteryLocationsSection from "../features/mystery-shopper/components/MysteryLocationsSection";
import MysteryPurposesSection from "../features/mystery-shopper/components/MysteryPurposesSection";
import MysteryUsersSection from "../features/mystery-shopper/components/MysteryUsersSection";
import {
  buildAnalyticsCards,
  presentB2BMetrics,
  getDeclaredQuestionScale,
  summarizeMysteryQuestions,
} from "../features/mystery-shopper/mysteryPresentation";

import { createRequestScope } from "../lib/requestScope";

const API_BASE = import.meta.env.VITE_API_URL || "/api";
const B2B_API_BASE = `${API_BASE}/b2b`;
const ANALYTICS_BUSINESS_FILTER_KEY = "cx.b2b.analyticsBusinessIds";
const ANALYTICS_DATE_RANGE_KEY = "cx.analytics.dateRange";
const ACTION_TIMEFRAME_OPTIONS = ["<1 month", "<3 months", "<6 months", ">6 months"];
const REPORT_TYPE_OPTIONS = [
  { key: "survey", label: "Selected Business", description: "View survey details for a specific business. Pick a business then select an approved survey." },
  { key: "date", label: "Selected Date", description: "All approved surveys completed on a single date or within a date range." },
  { key: "lifetime", label: "Lifetime Overview", description: "Full lifetime metrics, visits per business, and any pending visits across the platform." },
  { key: "action_points", label: "Action Points", description: "All outstanding and completed action points. Filter by business, date range, or status." },
];

function normalizeTeamMembers(values) {
  if (!Array.isArray(values)) return [];
  return values.map((item) => String(item || "").trim()).filter(Boolean);
}

function surveyScoreColor(score, max) {
  const s = Number(score);
  if (Number.isNaN(s)) return null;
  if (max <= 5) {
    if (s <= 2) return "red";
    if (s === 3) return "amber";
    return "green";
  }
  if (s <= 5) return "red";
  if (s <= 7) return "amber";
  return "green";
}

function SurveyScoreBadge({ score, max }) {
  const color = surveyScoreColor(score, max);
  const label = `${score} / ${max}`;
  const colorClass =
    color === "red"
      ? "bg-red-100 dark:bg-red-500/15 text-red-700 dark:text-red-300 border-red-300 dark:border-red-500/40"
      : color === "amber"
        ? "bg-amber-100 dark:bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-300 dark:border-amber-500/40"
        : "bg-emerald-100 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-300 dark:border-emerald-500/40";
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-sm font-semibold tabular-nums ${colorClass}`}>
      {label}
    </span>
  );
}

function SurveyYesNoBadge({ value }) {
  const norm = String(value || "").toLowerCase().trim();
  if (norm === "yes") {
    return <span className="inline-flex items-center rounded border border-emerald-300 dark:border-emerald-500/40 bg-emerald-100 dark:bg-emerald-500/15 px-2 py-0.5 text-sm font-semibold text-emerald-700 dark:text-emerald-300">Yes</span>;
  }
  if (norm === "no") {
    return <span className="inline-flex items-center rounded border border-red-300 dark:border-red-500/40 bg-red-100 dark:bg-red-500/15 px-2 py-0.5 text-sm font-semibold text-red-700 dark:text-red-300">No</span>;
  }
  return <span className="text-sm text-muted-foreground">{value || "--"}</span>;
}

function SurveyResponseDisplay({ response }) {
  const hasScore = response?.score !== null && response?.score !== undefined;
  if (hasScore) {
    const scoreMax = response?.score_max ?? (Number(response?.score) > 5 ? 10 : 5);
    return <SurveyScoreBadge score={response.score} max={scoreMax} />;
  }
  const answerText = typeof response?.answer_text === "string" ? response.answer_text.trim() : (response?.answer_text ?? "");
  const type = String(response?.question_type || "").toLowerCase();
  if (type === "yes_no" || ["yes", "no"].includes(String(answerText).toLowerCase().trim())) {
    return <SurveyYesNoBadge value={answerText} />;
  }
  return <span className="text-sm text-foreground">{answerText || "--"}</span>;
}

const EMAIL_SPLIT_REGEX = /[\s,;]+/;
const SIMPLE_EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function normalizeRecipients(values) {
  return [...new Set((values || []).map((item) => String(item || "").trim().toLowerCase()).filter(Boolean))];
}

function splitRecipientDraft(value) {
  return String(value || "")
    .split(EMAIL_SPLIT_REGEX)
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);
}

function collectRecipients(recipients, draft) {
  const draftItems = splitRecipientDraft(draft);
  const all = normalizeRecipients([...(recipients || []), ...draftItems]);
  const invalid = all.filter((item) => !SIMPLE_EMAIL_REGEX.test(item));
  return {
    recipients: all.filter((item) => SIMPLE_EMAIL_REGEX.test(item)),
    invalid,
  };
}

function filenameFromDisposition(disposition, fallback) {
  const match = String(disposition || "").match(/filename\*?=(?:UTF-8''|\")?([^\";]+)/i);
  if (!match) return fallback;
  try {
    return decodeURIComponent(match[1].replace(/\"/g, "")).trim();
  } catch {
    return match[1].replace(/\"/g, "").trim() || fallback;
  }
}

function triggerBlobDownload(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.URL.revokeObjectURL(url);
}

function pdfFilenameFromHtmlFilename(filename, fallback = "cwscx-report.pdf") {
  if (!filename) return fallback;
  return String(filename).endsWith(".html") ? String(filename).replace(/\.html$/i, ".pdf") : String(filename).replace(/\.[^.]+$/, "") + ".pdf";
}

function buildPdfSourceElement(reportHtml) {
  const parser = new DOMParser();
  const parsed = parser.parseFromString(reportHtml || "", "text/html");
  const container = document.createElement("div");
  container.style.position = "fixed";
  container.style.left = "-10000px";
  container.style.top = "0";
  container.style.width = "1200px";
  container.style.background = "#ffffff";
  container.style.zIndex = "-1";
  const printStyle = document.createElement("style");
  printStyle.textContent = `
    * { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
    body { margin: 0 !important; background: #ffffff !important; }
    .page { box-shadow: none !important; }
  `;
  container.appendChild(printStyle);
  Array.from(parsed.head.children).forEach((node) => container.appendChild(node.cloneNode(true)));
  const bodyWrapper = document.createElement("div");
  bodyWrapper.innerHTML = parsed.body.innerHTML;
  bodyWrapper.querySelectorAll("script").forEach((node) => node.remove());
  container.appendChild(bodyWrapper);
  document.body.appendChild(container);
  return container;
}
const INSTALL_REPORT_TYPE_OPTIONS = [
  { key: "lifetime", label: "Lifetime Summary", description: "Complete analytics overview of all installation assessments with clear, easy-to-understand metrics and explanations." },
  { key: "survey", label: "Single Survey Report", description: "Detailed report for a specific installation survey, including all question scores and overall assessment." },
];

const COLORS = {
  promoters: CHART_SEMANTIC.good,
  passives: CHART_SEMANTIC.warning,
  detractors: CHART_SEMANTIC.bad,
  very_satisfied: CHART_SEMANTIC.good,
  satisfied: CHART_SEMANTIC.goodSoft,
  neutral: CHART_SEMANTIC.warning,
  dissatisfied: CHART_SEMANTIC.badSoft,
  very_dissatisfied: CHART_SEMANTIC.bad,
};

// Y-axis title with the unit, so a number on the axis is never ambiguous.
const axisTitle = (value) => ({ value, angle: -90, position: "insideLeft", style: { textAnchor: "middle", fontSize: 12, fill: "hsl(var(--muted-foreground))" } });

// "Questions 4, 6 and 9" built from the numbers actually on the card, never typed in.
const describeQuestionNumbers = (numbers) => {
  const list = [...new Set(numbers.filter((n) => Number.isFinite(n)))].sort((x, y) => x - y);
  if (list.length === 0) return "";
  if (list.length === 1) return `Question ${list[0]}`;
  return `Questions ${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}`;
};

function normalizeBusinessPriorityLevel(value) {
  const normalized = String(value || "").toLowerCase();
  if (normalized === "large_corporate" || normalized === "high") return "large_corporate";
  return "sme";
}

async function fetchJsonSafe(url, options = {}, timeout = 30000) {
  const controller = new AbortController();
  const externalSignal = options.signal;
  const onExternalAbort = () => controller.abort(externalSignal?.reason);
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort(externalSignal.reason);
    else externalSignal.addEventListener("abort", onExternalAbort, { once: true });
  }
  const timeoutId = timeout > 0 ? setTimeout(() => controller.abort(), timeout) : null;
  try {
    const response = await fetch(url, { ...options, signal: controller.signal });
    const text = await response.text();
    let data = null;
    try {
      data = JSON.parse(text);
    } catch {
      // ignore parse error
    }
    return { res: response, data };
  } catch (error) {
    if (error?.name === "AbortError") {
      return {
        res: { ok: false, status: 408 },
        data: { detail: "Request timed out", aborted: true },
      };
    }
    return {
      res: { ok: false, status: 500 },
      data: { detail: error?.message || "Request failed" },
    };
  } finally {
    if (timeoutId) clearTimeout(timeoutId);
    if (externalSignal) externalSignal.removeEventListener("abort", onExternalAbort);
  }
}

// Parse a JSON body without throwing when the server returns plain text (e.g. a proxy 502/500 page).
async function readJsonSafe(res) {
  try {
    return await res.json();
  } catch {
    return { detail: res.ok ? null : `Request failed (${res.status})` };
  }
}

function formatApiError(detail, fallback = "Unexpected error") {
  if (detail == null || detail === "") return fallback;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const joined = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const loc = Array.isArray(item.loc) ? item.loc.join(".") : "";
          const msg = typeof item.msg === "string" ? item.msg : "";
          if (loc && msg) return `${loc}: ${msg}`;
          if (msg) return msg;
        }
        try {
          return JSON.stringify(item);
        } catch {
          return String(item);
        }
      })
      .filter(Boolean)
      .join("; ");
    return joined || fallback;
  }
  if (typeof detail === "object") {
    if (typeof detail.msg === "string" && detail.msg) return detail.msg;
    try {
      return JSON.stringify(detail);
    } catch {
      return fallback;
    }
  }
  return String(detail);
}

export default function DashboardPage({ headers, activePlatform, onSessionExpired }) {
  const location = useLocation();
  const normalizedPlatform = String(activePlatform || "").toLowerCase();
  const isB2BPlatform = normalizedPlatform.includes("b2b");
  const isMysteryShopperPlatform = normalizedPlatform.includes("mystery");
  const isInstallationPlatform = normalizedPlatform.includes("installation");
  const [analytics, setAnalytics] = useState(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(true);
  const [analyticsError, setAnalyticsError] = useState("");
  const [questionsLoading, setQuestionsLoading] = useState(true);
  const [questionAverages, setQuestionAverages] = useState([]);
  const [yesNoQuestionAnalytics, setYesNoQuestionAnalytics] = useState([]);
  const [selectedQuestionId, setSelectedQuestionId] = useState("");
  const [trendData, setTrendData] = useState([]);
  const [trendLoading, setTrendLoading] = useState(false);
  const [trendError, setTrendError] = useState("");
  const [accountExecutiveYesNoTrendData, setAccountExecutiveYesNoTrendData] = useState([]);
  const [accountExecutiveYesNoLoading, setAccountExecutiveYesNoLoading] = useState(false);
  const [accountExecutiveYesNoError, setAccountExecutiveYesNoError] = useState("");
  const [pendingVisits, setPendingVisits] = useState([]);
  const [pendingVisitsLoading, setPendingVisitsLoading] = useState(false);
  const [businesses, setBusinesses] = useState([]);
  // Businesses that have at least one Approved (completed + approved) survey.
  // Used ONLY by the analytics page filter so draft-only businesses are hidden.
  const [analyticsBusinesses, setAnalyticsBusinesses] = useState([]);
  const [representatives, setRepresentatives] = useState([]);
  const [selectedExecutive, setSelectedExecutive] = useState(null);
  const [executiveForm, setExecutiveForm] = useState({ name: "", email: "" });
  const [selectedBusiness, setSelectedBusiness] = useState(null);
  const [businessForm, setBusinessForm] = useState({
    name: "",
    location: "",
    priority_level: "sme",
    active: true,
    account_executive_id: ""
  });
  const [accountExecutiveQuery, setAccountExecutiveQuery] = useState("");
  const [businessDialog, setBusinessDialog] = useState(null);
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const errorText = useMemo(() => formatApiError(error, ""), [error]);
  // Kept in sessionStorage because every sidebar tab remounts this page; the Analytics business
  // filter should still apply when the user moves to Trends and back.
  const [selectedAnalyticsBusinessIds, setSelectedAnalyticsBusinessIds] = useState(() => {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(ANALYTICS_BUSINESS_FILTER_KEY) || "[]");
      return Array.isArray(parsed) ? parsed.filter((id) => Number.isInteger(id)) : [];
    } catch {
      return [];
    }
  });
  // Date range for Analytics and Trends (inclusive, on the visit date). Same day in both fields = a single day.
  const [analyticsDateRange, setAnalyticsDateRange] = useState(() => {
    try {
      const parsed = JSON.parse(sessionStorage.getItem(ANALYTICS_DATE_RANGE_KEY) || "{}");
      const ok = (value) => (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : "");
      return { from: ok(parsed?.from), to: ok(parsed?.to) };
    } catch {
      return { from: "", to: "" };
    }
  });
  // A reversed range is not sent (it would match nothing); the filter says so instead.
  const analyticsDateRangeInvalid = Boolean(analyticsDateRange.from && analyticsDateRange.to && analyticsDateRange.from > analyticsDateRange.to);
  const analyticsDateFrom = analyticsDateRangeInvalid ? "" : analyticsDateRange.from;
  const analyticsDateTo = analyticsDateRangeInvalid ? "" : analyticsDateRange.to;
  const [analyticsBusinessSearch, setAnalyticsBusinessSearch] = useState("");
  const [surveyResults, setSurveyResults] = useState([]);
  const [selectedSurveyVisit, setSelectedSurveyVisit] = useState(null);
  const [reviewResponseDrafts, setReviewResponseDrafts] = useState({});
  const [reviewSavingResponseId, setReviewSavingResponseId] = useState("");
  const [actionsBoardItems, setActionsBoardItems] = useState([]);
  const [actionsBoardSummary, setActionsBoardSummary] = useState(null);
  const [actionsBoardLoading, setActionsBoardLoading] = useState(false);
  const [actionsTimelineOptions, setActionsTimelineOptions] = useState(ACTION_TIMEFRAME_OPTIONS);
  const [actionsStatusOptions, setActionsStatusOptions] = useState(["Outstanding", "In Progress", "Completed"]);
  const [actionsFilters, setActionsFilters] = useState({
    lead_owner: "",
    support: "",
    timeline: "",
    action_status: "",
    business_id: "",
  });
  const [plannedVisits, setPlannedVisits] = useState([]);
  const [plannedLoading, setPlannedLoading] = useState(false);
  const [plannedForm, setPlannedForm] = useState({ business_id: "", visit_date: "", visit_type: "Planned", account_executive_name: "", team_member_names: [""] });
  const [editingPlannedVisitId, setEditingPlannedVisitId] = useState("");
  const [plannedEditForm, setPlannedEditForm] = useState({ visit_date: "", visit_type: "Planned", account_executive_name: "", team_member_names: [""] });
  const [newPlannedExecutiveName, setNewPlannedExecutiveName] = useState("");
  const [newPlannedExecutiveEmail, setNewPlannedExecutiveEmail] = useState("");
  const [plannedExecutiveSaving, setPlannedExecutiveSaving] = useState(false);
  const [surveyStatusFilter, setSurveyStatusFilter] = useState("all");
  const [selectedSurveyBusiness, setSelectedSurveyBusiness] = useState("");
  const [selectedSurveyLocation, setSelectedSurveyLocation] = useState("");
  const [surveyDateRange, setSurveyDateRange] = useState({ from: "", to: "" });
  const surveyDateRangeInvalid = Boolean(surveyDateRange.from && surveyDateRange.to && surveyDateRange.from > surveyDateRange.to);
  const [surveyLoading, setSurveyLoading] = useState(false);
  const [reportDateFrom, setReportDateFrom] = useState("");
  const [reportDateTo, setReportDateTo] = useState("");
  const [reportType, setReportType] = useState("lifetime");
  const [reportVisitId, setReportVisitId] = useState("");
  const [reportSelectedDate, setReportSelectedDate] = useState("");
  const [reportBusinessId, setReportBusinessId] = useState("");
  const [reportEmailRecipients, setReportEmailRecipients] = useState([]);
  const [reportEmailDraft, setReportEmailDraft] = useState("");
  const [reportPreview, setReportPreview] = useState(null);
  const [reportPreviewHtml, setReportPreviewHtml] = useState("");
  const [reportEligibleSurveys, setReportEligibleSurveys] = useState([]);
  const [reportIneligibleSurveys, setReportIneligibleSurveys] = useState([]);
  const [reportSurveyLoading, setReportSurveyLoading] = useState(false);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportSending, setReportSending] = useState(false);
  const [reviewActionLoadingVisitId, setReviewActionLoadingVisitId] = useState("");
  const [reviewDialog, setReviewDialog] = useState(null);
  // Generic confirm dialog for destructive actions (replaces window.confirm). Open with askConfirm({...}).
  const [confirmDialog, setConfirmDialog] = useState(null);
  const askConfirm = (config) => setConfirmDialog({ ...config, busy: false });
  const submitConfirmDialog = async () => {
    const dialog = confirmDialog;
    if (!dialog) return;
    setConfirmDialog({ ...dialog, busy: true });
    try {
      await dialog.run();
    } finally {
      setConfirmDialog(null);
    }
  };


  const [mysteryLocations, setMysteryLocations] = useState([]);
  const [mysteryPurposes, setMysteryPurposes] = useState([]);
  const [newMysteryLocation, setNewMysteryLocation] = useState("");
  const [newMysteryPurpose, setNewMysteryPurpose] = useState("");
  const [mysteryLocationsLoading, setMysteryLocationsLoading] = useState(false);
  const [mysteryPurposesLoading, setMysteryPurposesLoading] = useState(false);
  const [mysteryLegacySeeding, setMysteryLegacySeeding] = useState(false);
  const [mysteryUsers, setMysteryUsers] = useState([]);
  const [mysteryUsersLoading, setMysteryUsersLoading] = useState(false);
  const [newMysteryUserEmail, setNewMysteryUserEmail] = useState("");
  const [newMysteryUserName, setNewMysteryUserName] = useState("");
  const [mysteryEnrollmentLink, setMysteryEnrollmentLink] = useState(null);
  const [selectedAnalyticsLocationIds, setSelectedAnalyticsLocationIds] = useState([]);
  const [analyticsLocationSearch, setAnalyticsLocationSearch] = useState("");
  const [expandedCategory, setExpandedCategory] = useState("");
  const [installationAnalytics, setInstallationAnalytics] = useState(null);
  const [installationAnalyticsLoading, setInstallationAnalyticsLoading] = useState(false);
  const [installationSurveyFilters, setInstallationSurveyFilters] = useState({
    customer_name: "",
    inspector_name: "",
    work_order: "",
    location: "",
    date_work_done: "",
    date_from: "",
    date_to: "",
    customer_type: "",
    worker_type: "",
  });
   const [installationSurveys, setInstallationSurveys] = useState([]);
   const [installationSurveysLoading, setInstallationSurveysLoading] = useState(false);
   const [selectedInstallationSurvey, setSelectedInstallationSurvey] = useState(null);

   // Installation Report states
   const [installReportType, setInstallReportType] = useState("lifetime");
   const [installReportDateFrom, setInstallReportDateFrom] = useState("");
   const [installReportDateTo, setInstallReportDateTo] = useState("");
   const [installReportMonth, setInstallReportMonth] = useState("");
   const [installReportSurveyId, setInstallReportSurveyId] = useState("");
   const [installReportEmailRecipients, setInstallReportEmailRecipients] = useState([]);
   const [installReportEmailDraft, setInstallReportEmailDraft] = useState("");
   const [installReportPreview, setInstallReportPreview] = useState(null);
   const [installReportPreviewHtml, setInstallReportPreviewHtml] = useState("");
   const [installReportSurveyList, setInstallReportSurveyList] = useState([]);
   const [installReportSurveyListLoading, setInstallReportSurveyListLoading] = useState(false);
   const [installReportLoading, setInstallReportLoading] = useState(false);
   const [installReportSending, setInstallReportSending] = useState(false);
  const [installationTrendMonth, setInstallationTrendMonth] = useState("");
  const [installationTrendCustomerType, setInstallationTrendCustomerType] = useState("");
  const [installationTrendWorkerType, setInstallationTrendWorkerType] = useState("");

  const addReportRecipients = useCallback(() => {
    const items = splitRecipientDraft(reportEmailDraft);
    if (!items.length) return;
    setReportEmailRecipients((current) => normalizeRecipients([...current, ...items]));
    setReportEmailDraft("");
  }, [reportEmailDraft]);

  const removeReportRecipient = useCallback((recipient) => {
    setReportEmailRecipients((current) => current.filter((item) => item !== recipient));
  }, []);

  const addInstallReportRecipients = useCallback(() => {
    const items = splitRecipientDraft(installReportEmailDraft);
    if (!items.length) return;
    setInstallReportEmailRecipients((current) => normalizeRecipients([...current, ...items]));
    setInstallReportEmailDraft("");
  }, [installReportEmailDraft]);

  const removeInstallReportRecipient = useCallback((recipient) => {
    setInstallReportEmailRecipients((current) => current.filter((item) => item !== recipient));
  }, []);
   const [installationTrends, setInstallationTrends] = useState(null);
   const [installationTrendsLoading, setInstallationTrendsLoading] = useState(false);
   const [installationContractorQuery, setInstallationContractorQuery] = useState("");
   const [installationContractors, setInstallationContractors] = useState([]);
   const [installationContractorsLoading, setInstallationContractorsLoading] = useState(false);
   const [newInstallationContractorName, setNewInstallationContractorName] = useState("");
  const [installationContractorSaving, setInstallationContractorSaving] = useState(false);
  const requests = useRef(createRequestScope()).current;
  useEffect(() => () => requests.invalidateAll(), [activePlatform, location.pathname, requests]);
  const closeSurveyDetails = () => {
    requests.invalidate("detail");
    requests.invalidate("reviewSave");
    setSelectedSurveyVisit(null);
    setReviewResponseDrafts({});
  };
  // Review edits are saved one response at a time. Closing the panel with unsaved edits asks first.
  const dirtyResponseIds = dirtyReviewResponseIds(selectedSurveyVisit, reviewResponseDrafts);
  const requestCloseSurveyDetails = () => {
    if (!dirtyResponseIds.length) {
      closeSurveyDetails();
      return;
    }
    askConfirm({
      title: "Discard unsaved changes?",
      description: `${dirtyResponseIds.length} ${dirtyResponseIds.length === 1 ? "response has" : "responses have"} edits that are not saved. Closing the panel discards them.`,
      label: "Discard changes",
      variant: "destructive",
      run: async () => closeSurveyDetails(),
    });
  };
  const closeInstallationDetails = () => {
    requests.invalidate("loadInstallationSurveyDetail");
    setSelectedInstallationSurvey(null);
  };
  const platformRequestVersion = useRef(0);
const platformAbortRef = useRef(null);
  const getPlatformSignal = () => {
    if (!platformAbortRef.current) platformAbortRef.current = new AbortController();
    return platformAbortRef.current.signal;
  };

  const pushToast = useCallback((kind, title, duration = 2600) => {
    if (kind === "success") toast.success(title, { duration });
    else if (kind === "error") toast.error(title, { duration });
    else toast.info(title, { duration });
  }, []);

  const loadInstallationAnalytics = useCallback(async () => {
    const request = requests.begin("loadInstallationAnalytics");
    setInstallationAnalyticsLoading(true);
    setError("");
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/analytics`, { headers, signal: request.signal });
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load installation analytics");
        setInstallationAnalytics(null);
        return;
      }
      setInstallationAnalytics(data || null);
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to load installation analytics");
      setInstallationAnalytics(null);
    } finally {
      if (request.isStale()) return;
      setInstallationAnalyticsLoading(false);
    }
  }, [headers, fetchJsonSafe]);

  const loadInstallationTrends = useCallback(async () => {
    const request = requests.begin("loadInstallationTrends");
    setInstallationTrendsLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (installationTrendMonth) {
        const [year, month] = installationTrendMonth.split("-");
        if (year && month) {
          const start = `${installationTrendMonth}-01`;
          const endDate = new Date(Number(year), Number(month), 0);
          const end = `${installationTrendMonth}-${String(endDate.getDate()).padStart(2, "0")}`;
          params.set("date_from", start);
          params.set("date_to", end);
        }
      }
      if (installationTrendCustomerType) params.set("customer_type", installationTrendCustomerType);
      if (installationTrendWorkerType) params.set("worker_type", installationTrendWorkerType);
      const query = params.toString();
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/trends${query ? `?${query}` : ""}`, { headers, signal: request.signal });
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load installation trends");
        setInstallationTrends(null);
        return;
      }
      setInstallationTrends(data || null);
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to load installation trends");
      setInstallationTrends(null);
    } finally {
      if (request.isStale()) return;
      setInstallationTrendsLoading(false);
    }
  }, [headers, fetchJsonSafe, installationTrendMonth, installationTrendCustomerType, installationTrendWorkerType]);

  const loadInstallationSurveys = useCallback(async () => {
    const request = requests.begin("loadInstallationSurveys");
    if (!isInstallationPlatform) return;
    setInstallationSurveysLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      Object.entries(installationSurveyFilters).forEach(([key, value]) => {
        if (value) params.set(key, value);
      });
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/surveys?${params.toString()}`, { headers, signal: request.signal });
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load installation surveys");
        setInstallationSurveys([]);
        return;
      }
      setInstallationSurveys(Array.isArray(data) ? data : []);
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to load installation surveys");
      setInstallationSurveys([]);
    } finally {
      if (request.isStale()) return;
      setInstallationSurveysLoading(false);
    }
  }, [isInstallationPlatform, installationSurveyFilters, headers, fetchJsonSafe]);

  const loadInstallationContractors = useCallback(async (query = installationContractorQuery) => {
    const request = requests.begin("loadInstallationContractors");
    if (!isInstallationPlatform) return;
    setInstallationContractorsLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if ((query || "").trim()) params.set("q", query.trim());
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/contractors${params.toString() ? `?${params.toString()}` : ""}`, { headers, signal: request.signal });
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load contractors");
        setInstallationContractors([]);
        return;
      }
      setInstallationContractors(Array.isArray(data) ? data : []);
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to load contractors");
      setInstallationContractors([]);
    } finally {
      if (request.isStale()) return;
      setInstallationContractorsLoading(false);
    }
  }, [isInstallationPlatform, installationContractorQuery, headers, fetchJsonSafe]);

  const createInstallationContractor = useCallback(async () => {
    const trimmedName = newInstallationContractorName.trim();
    if (!trimmedName) {
      setError("Contractor name is required");
      return;
    }
    setInstallationContractorSaving(true);
    setError("");
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/contractors`, {
        method: "POST",
        headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify({ name: trimmedName }),
      });
      if (!res.ok) {
        setError(data?.detail || "Failed to create contractor");
        return;
      }
      setNewInstallationContractorName("");
      pushToast("success", `Contractor '${trimmedName}' saved`);
      loadInstallationContractors(installationContractorQuery);
    } catch (err) {
      setError("Failed to create contractor");
    } finally {
      setInstallationContractorSaving(false);
    }
  }, [newInstallationContractorName, installationContractorQuery, headers, fetchJsonSafe, pushToast, loadInstallationContractors]);

  const handleInstallationFilterChange = useCallback((key, value) => {
    setInstallationSurveyFilters((prev) => ({ ...prev, [key]: value }));
  }, []);

  const resetInstallationSurveyFilters = useCallback(() => {
    setInstallationSurveyFilters({
      customer_name: "",
      inspector_name: "",
      work_order: "",
      location: "",
      date_work_done: "",
      date_from: "",
      date_to: "",
      customer_type: "",
      worker_type: "",
    });
  }, []);

  const loadInstallationSurveyDetail = useCallback(async (surveyId) => {
    const request = requests.begin("loadInstallationSurveyDetail");
    setError("");
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/surveys/${surveyId}`, { headers, signal: request.signal });
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load survey detail");
        return;
      }
      setSelectedInstallationSurvey(data || null);
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to load survey detail");
    }
  }, [headers, fetchJsonSafe]);

  // Load surveys for report selection dropdown
  const loadInstallationReportSurveyList = useCallback(async () => {
    const request = requests.begin("loadInstallationReportSurveyList");
    setInstallReportSurveyListLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/surveys?${params.toString()}`, { headers, signal: request.signal });
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load surveys for report");
        setInstallReportSurveyList([]);
        return;
      }
      // Expect data as array of surveys
      setInstallReportSurveyList(Array.isArray(data) ? data : []);
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to load surveys for report");
      setInstallReportSurveyList([]);
    } finally {
      if (request.isStale()) return;
      setInstallReportSurveyListLoading(false);
    }
  }, [headers, fetchJsonSafe]);

  useEffect(() => {
    for (const key of ["handleInstallationPreviewReport", "handleInstallationDownloadReport", "handleInstallationDownloadPdfReport", "handleInstallationEmailReport", "loadInstallationReportSurveyList"]) requests.invalidate(key);
    setInstallReportPreview(null);
    setInstallReportPreviewHtml("");
    setInstallReportLoading(false);
    setInstallReportSending(false);
  }, [installReportType, installReportDateFrom, installReportDateTo, installReportSurveyId, installReportMonth]);

  // Every delivery mode uses the same scope. Explicit date bounds override month bounds.
  const buildInstallationReportScope = useCallback(() => {
    const params = new URLSearchParams({ report_type: installReportType });
    if (installReportMonth) {
      const [year, month] = installReportMonth.split("-");
      if (year && month) {
        params.set("date_from", `${installReportMonth}-01`);
        const endDate = new Date(Number(year), Number(month), 0);
        params.set("date_to", `${installReportMonth}-${String(endDate.getDate()).padStart(2, "0")}`);
      }
    }
    if (installReportDateFrom) params.set("date_from", installReportDateFrom);
    if (installReportDateTo) params.set("date_to", installReportDateTo);
    if (installReportSurveyId) params.set("survey_id", installReportSurveyId);
    return params;
  }, [installReportType, installReportMonth, installReportDateFrom, installReportDateTo, installReportSurveyId]);

  const handleInstallationPreviewReport = useCallback(async () => {
    const request = requests.begin("handleInstallationPreviewReport");
    // Validation
    if (installReportType === "survey" && !installReportSurveyId) {
      setError("Please select a survey for the single survey report.");
      return;
    }
    setInstallReportLoading(true);
    setError("");
    try {
      const params = buildInstallationReportScope();

      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/reports/export?${params.toString()}`, { headers, signal: request.signal }, 30000);
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to generate report preview");
        setInstallReportPreview(null);
        setInstallReportPreviewHtml("");
        return;
      }
      setInstallReportPreview(data?.report || null);
      setInstallReportPreviewHtml(data?.report_html || "");
      pushToast("success", "Report preview generated");
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to generate report preview");
      setInstallReportPreview(null);
      setInstallReportPreviewHtml("");
    } finally {
      if (request.isStale()) return;
      setInstallReportLoading(false);
    }
  }, [buildInstallationReportScope, installReportType, installReportSurveyId, headers, fetchJsonSafe, pushToast]);

  const handleInstallationDownloadReport = useCallback(async () => {
    const request = requests.begin("handleInstallationDownloadReport");
    const params = buildInstallationReportScope();
    params.set("download", "true");
    try {
      const res = await fetch(`${API_BASE}/installation/reports/export?${params.toString()}`, { headers, signal: request.signal });
      if (!res.ok) {
        const text = await res.text();
        if (request.isStale()) return;
        setError(text || "Failed to download report");
        return;
      }
      const blob = await res.blob();
      if (request.isStale()) return;
      triggerBlobDownload(blob, filenameFromDisposition(res.headers.get("Content-Disposition"), `cwscx-installation-report-${new Date().toISOString().slice(0, 10)}.html`));
      pushToast("success", "Report downloaded");
    } catch {
      if (request.isStale()) return;
      setError("Failed to download report");
    }
  }, [headers, buildInstallationReportScope, pushToast]);

  const handleInstallationDownloadPdfReport = useCallback(async () => {
    const request = requests.begin("handleInstallationDownloadPdfReport");
    const params = buildInstallationReportScope();
    try {
      const res = await fetch(`${API_BASE}/installation/reports/pdf?${params.toString()}`, { headers, signal: request.signal });
      if (!res.ok) {
        const text = await res.text();
        if (request.isStale()) return;
        setError(text || "Failed to download PDF report");
        return;
      }
      const blob = await res.blob();
      if (request.isStale()) return;
      triggerBlobDownload(blob, filenameFromDisposition(res.headers.get("Content-Disposition"), `cwscx-installation-report-${new Date().toISOString().slice(0, 10)}.pdf`));
      pushToast("success", "PDF report downloaded");
    } catch {
      if (request.isStale()) return;
      setError("Failed to download PDF report");
    }
  }, [headers, buildInstallationReportScope, pushToast]);

  const handleInstallationEmailReport = useCallback(async () => {
    const request = requests.begin("handleInstallationEmailReport");
    const { recipients, invalid } = collectRecipients(installReportEmailRecipients, installReportEmailDraft);
    if (invalid.length) {
      setError(`Fix invalid email address${invalid.length === 1 ? "" : "es"}: ${invalid.join(", ")}`);
      return;
    }
    if (!recipients.length) {
      setError("Please enter at least one email recipient");
      return;
    }
    setInstallReportSending(true);
    setError("");
    try {
      const scope = buildInstallationReportScope();
      const payload = {
        report_type: scope.get("report_type"),
        date_from: scope.get("date_from"),
        date_to: scope.get("date_to"),
        survey_id: scope.get("survey_id"),
        to: recipients,
      };
      const { res, data } = await fetchJsonSafe(`${API_BASE}/installation/reports/email`, {
        method: "POST",
        signal: request.signal,
        headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }, 30000);
      if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to send report email");
      } else {
        setInstallReportEmailRecipients([]);
        setInstallReportEmailDraft("");
        pushToast("success", `Report emailed to ${recipients.join(", ")}`);
      }
    } catch (err) {
      if (request.isStale()) return;
      setError("Failed to send report email");
    } finally {
      if (request.isStale()) return;
      setInstallReportSending(false);
    }
  }, [buildInstallationReportScope, installReportEmailRecipients, installReportEmailDraft, headers, fetchJsonSafe, pushToast]);

  useEffect(() => {
    if (!isInstallationPlatform) {
      setInstallationAnalytics(null);
      return;
    }
    loadInstallationAnalytics();
  }, [isInstallationPlatform, loadInstallationAnalytics]);

  useEffect(() => {
    if (!isInstallationPlatform || location.pathname !== "/trends") {
      setInstallationTrends(null);
      return;
    }
    loadInstallationTrends();
  }, [isInstallationPlatform, location.pathname, loadInstallationTrends]);

  useEffect(() => {
    if (!isInstallationPlatform || location.pathname !== "/surveys") {
      return;
    }
    loadInstallationSurveys();
   }, [isInstallationPlatform, location.pathname, loadInstallationSurveys]);

   useEffect(() => {
     if (!isInstallationPlatform || location.pathname !== "/contractors") {
       return;
     }
     loadInstallationContractors();
   }, [isInstallationPlatform, location.pathname, loadInstallationContractors]);

   // Load installation report survey list when on reports page and report type is 'survey'
   useEffect(() => {
     if (!isInstallationPlatform || location.pathname !== "/reports") {
       return;
     }
     if (installReportType === "survey") {
       loadInstallationReportSurveyList();
     } else {
       setInstallReportSurveyList([]);
     }
   }, [isInstallationPlatform, location.pathname, installReportType, loadInstallationReportSurveyList]);


  const selectedAnalyticsEntityIds = useMemo(() => {
    if (isB2BPlatform) {
      return selectedAnalyticsBusinessIds;
    }
    if (isMysteryShopperPlatform) {
      return selectedAnalyticsLocationIds;
    }
    return [];
  }, [isB2BPlatform, isMysteryShopperPlatform, selectedAnalyticsBusinessIds, selectedAnalyticsLocationIds]);

  useEffect(() => {
    platformRequestVersion.current += 1;
    platformAbortRef.current = new AbortController();
    setError("");
    setMessage("");
    setAnalytics(null);
    setQuestionAverages([]);
    setTrendData([]);
    setYesNoQuestionAnalytics([]);
    setAccountExecutiveYesNoTrendData([]);
    setPendingVisits([]);
    setSurveyResults([]);
    setSelectedSurveyVisit(null);
    setReviewResponseDrafts({});
    setSelectedAnalyticsBusinessIds([]);
    setSelectedAnalyticsLocationIds([]);
    setAnalyticsBusinessSearch("");
    setAnalyticsLocationSearch("");
    setSelectedSurveyBusiness("");
    setSelectedSurveyLocation("");
    setSurveyStatusFilter("all");
    setReportType("lifetime");
    setReportBusinessId("");
    setReportVisitId("");
    setReportSelectedDate("");
    setReportDateFrom("");
    setReportDateTo("");
    setReportEligibleSurveys([]);
    setReportIneligibleSurveys([]);
    setReportPreview(null);
    setReportPreviewHtml("");
    return () => {
      platformAbortRef.current?.abort();
    };
  }, [activePlatform]);

   // Reset selected question when platform changes
   useEffect(() => {
     setSelectedQuestionId("");
   }, [activePlatform]);


   // Load core metrics (NPS, Category Breakdown, CSAT + B2B analytics)
    useEffect(() => {
     if (location.pathname !== "/") return;
     if (!activePlatform || isInstallationPlatform) return;
     const request = requests.begin("analytics");
     const load = async () => {
       const isStale = request.isStale;
       setError("");
       setAnalyticsError("");
       setAnalyticsLoading(true);
       setAnalytics(null);
        const params = new URLSearchParams();
        params.set("survey_type", activePlatform);
        if (analyticsDateFrom) params.set("date_from", analyticsDateFrom);
        if (analyticsDateTo) params.set("date_to", analyticsDateTo);
        if (selectedAnalyticsEntityIds.length > 0) {
          params.set(
            isMysteryShopperPlatform ? "mystery_location_ids" : "business_ids",
            selectedAnalyticsEntityIds.join(",")
          );
        }
        params.set("_cb", Date.now().toString());
        const queryString = `?${params.toString()}`;

        try {
         const platformSignal = request.signal;
         const analyticsRes = await fetchJsonSafe(`${API_BASE}/analytics${queryString}`, { headers, signal: platformSignal }, 45000);
         const analyticsData = analyticsRes.data || {};
          if (!analyticsRes.res.ok) {
            if (isStale()) return;
            setAnalyticsError(formatApiError(analyticsData.detail, "Failed to load metrics"));
            return;
          }

         const b2bMetrics = presentB2BMetrics(analyticsData);
         const npsData = isMysteryShopperPlatform ? (analyticsData.nps || {}) : { ...analyticsData.nps, nps: b2bMetrics.nps };
         const catData = Array.isArray(analyticsData.category_breakdown) ? analyticsData.category_breakdown : [];

          if (isStale()) return;
          setAnalytics({
            ...analyticsData,
            nps: npsData,
           category_breakdown: Array.isArray(catData) ? catData : [],
           customer_satisfaction: isMysteryShopperPlatform ? (analyticsData.customer_satisfaction || analyticsData) : { ...analyticsData.customer_satisfaction, csat_score: b2bMetrics.csat },
           relationship_score: analyticsData.relationship_score || null,
           competitive_exposure: analyticsData.competitive_exposure || null,
           mystery_shopper: analyticsData.mystery_shopper || null,
           visits: analyticsData.visits || null,
         });
        } catch (err) {
          if (isStale()) return;
          setAnalyticsError("Failed to load metrics");
        } finally {
          if (!isStale()) setAnalyticsLoading(false);
        }
      };
     load();
     return () => requests.invalidate("analytics");
     }, [location.pathname, activePlatform, isInstallationPlatform, isMysteryShopperPlatform, selectedAnalyticsEntityIds, analyticsDateFrom, analyticsDateTo, fetchJsonSafe]);

   // Load yes/no question analytics (B2B and Mystery Shopper)
    useEffect(() => {
      if (location.pathname !== "/") return;
      if (!activePlatform || (!isB2BPlatform && !isMysteryShopperPlatform)) {
        setYesNoQuestionAnalytics([]);
        return;
     }

     const request = requests.begin("yesNo");
     const load = async () => {
        const isStale = request.isStale;
        const params = new URLSearchParams({ survey_type: activePlatform });
        if (analyticsDateFrom) params.set("date_from", analyticsDateFrom);
        if (analyticsDateTo) params.set("date_to", analyticsDateTo);
        if (isMysteryShopperPlatform && selectedAnalyticsEntityIds.length > 0) {
          params.set("mystery_location_ids", selectedAnalyticsEntityIds.join(","));
        } else if (selectedAnalyticsEntityIds.length > 0) {
          params.set("business_ids", selectedAnalyticsEntityIds.join(","));
        }
        const { res, data } = await fetchJsonSafe(`${API_BASE}/analytics/questions/yes-no?${params.toString()}`, { headers, signal: request.signal });
        if (!res.ok) {
          if (isStale()) return;
          setYesNoQuestionAnalytics([]);
          return;
        }
        if (isStale()) return;
        setYesNoQuestionAnalytics(Array.isArray(data?.items) ? data.items : []);
      };

      load();
     return () => requests.invalidate("yesNo");
    }, [location.pathname, activePlatform, isB2BPlatform, isMysteryShopperPlatform, selectedAnalyticsEntityIds, analyticsDateFrom, analyticsDateTo, fetchJsonSafe]);

    // The account executive chart is drawn on the Trends page, so it is loaded there (it used to load only on "/").
    useEffect(() => {
      if (location.pathname !== "/trends") return;
      if (!activePlatform || !isB2BPlatform) {
        setAccountExecutiveYesNoTrendData([]);
        setAccountExecutiveYesNoError("");
        setAccountExecutiveYesNoLoading(false);
        return;
      }

      const request = requests.begin("executiveTrends");
      const load = async () => {
        const isStale = request.isStale;
        setAccountExecutiveYesNoLoading(true);
        setAccountExecutiveYesNoError("");
        const params = new URLSearchParams({ survey_type: activePlatform });
        if (analyticsDateFrom) params.set("date_from", analyticsDateFrom);
        if (analyticsDateTo) params.set("date_to", analyticsDateTo);
        if (selectedAnalyticsEntityIds.length > 0) {
          params.set("business_ids", selectedAnalyticsEntityIds.join(","));
        }
        try {
          const { res, data } = await fetchJsonSafe(`${API_BASE}/analytics/account-executives/yes-no-trends?${params.toString()}`, { headers, signal: request.signal });
          if (isStale()) return;
          if (!res.ok) {
            setAccountExecutiveYesNoTrendData([]);
            setAccountExecutiveYesNoError(formatApiError(data?.detail, "Could not load account executive results"));
            return;
          }
          setAccountExecutiveYesNoTrendData(Array.isArray(data?.items) ? data.items : []);
        } finally {
          if (!isStale()) setAccountExecutiveYesNoLoading(false);
        }
      };

      load();
      return () => requests.invalidate("executiveTrends");
    }, [location.pathname, activePlatform, isB2BPlatform, selectedAnalyticsEntityIds, analyticsDateFrom, analyticsDateTo, headers, fetchJsonSafe]);

   // Load question averages for drilldown table
   useEffect(() => {
     if (!["/", "/trends"].includes(location.pathname)) return;
     if (!activePlatform || isInstallationPlatform) return;
      setQuestionsLoading(true);
     setQuestionAverages([]);
     const request = requests.begin("questions");
     const load = async () => {
        const isStale = request.isStale;
        const params = new URLSearchParams({ survey_type: activePlatform });
        if (analyticsDateFrom) params.set("date_from", analyticsDateFrom);
        if (analyticsDateTo) params.set("date_to", analyticsDateTo);
        if (selectedAnalyticsEntityIds.length > 0) {
          params.set(
            isMysteryShopperPlatform ? "mystery_location_ids" : "business_ids",
            selectedAnalyticsEntityIds.join(",")
          );
        }
        const { res, data } = await fetchJsonSafe(`${API_BASE}/analytics/questions?${params.toString()}`, { headers, signal: request.signal });
        if (!res.ok) {
          if (isStale()) return;
          setQuestionsLoading(false);
          setAnalyticsError(formatApiError(data?.detail, "Failed to load question metrics"));
          return;
        }
        const values = Array.isArray(data?.items) ? data.items : [];
        if (isStale()) return;
        setQuestionAverages(values);
       setQuestionsLoading(false);
       if (values.length === 0) {
         setSelectedQuestionId("");
         return;
       }
       const hasSelected = values.some((item) => String(item.question_id) === String(selectedQuestionId));
       if (!hasSelected && values[0]?.question_id) {
         setSelectedQuestionId(String(values[0].question_id));
       }
     };
     load();
     return () => requests.invalidate("questions");
    }, [location.pathname, activePlatform, isInstallationPlatform, isMysteryShopperPlatform, selectedAnalyticsEntityIds, analyticsDateFrom, analyticsDateTo, fetchJsonSafe]);

   // Load question trend data
   useEffect(() => {
     if (!["/", "/trends"].includes(location.pathname)) return;
     if (!selectedQuestionId || !activePlatform) {
       setTrendData([]);
       setTrendLoading(false);
       return;
     }
      const request = requests.begin("trend");
     const load = async () => {
        const isStale = request.isStale;
        setTrendLoading(true);
        setTrendError("");
        setTrendData([]);
        const params = new URLSearchParams({ survey_type: activePlatform, interval: "week" });
        if (analyticsDateFrom) params.set("date_from", analyticsDateFrom);
        if (analyticsDateTo) params.set("date_to", analyticsDateTo);
        if (selectedAnalyticsEntityIds.length > 0) {
          params.set(
            isMysteryShopperPlatform ? "mystery_location_ids" : "business_ids",
            selectedAnalyticsEntityIds.join(",")
          );
        }
        const { res, data } = await fetchJsonSafe(`${API_BASE}/analytics/questions/${selectedQuestionId}/trend?${params.toString()}`, { headers, signal: request.signal });
        if (!res.ok) {
          if (isStale()) return;
          setTrendLoading(false);
          setTrendError(formatApiError(data?.detail, "Failed to load trend data"));
          return;
        }
        const rows = Array.isArray(data?.points) ? data.points : [];
        if (isStale()) return;
        setTrendData(rows.map((row) => ({ period: row.period_label || row.period, average: row.average_score == null || row.average_score === "" || !Number.isFinite(Number(row.average_score)) ? null : Number(row.average_score) })));
        setTrendLoading(false);
      };
     load();
     return () => requests.invalidate("trend");
    }, [location.pathname, activePlatform, isMysteryShopperPlatform, selectedQuestionId, selectedAnalyticsEntityIds, analyticsDateFrom, analyticsDateTo, fetchJsonSafe]);

  const loadPendingVisits = useCallback(async () => {
    const request = requests.begin("pending");
    const isStale = request.isStale;
    const params = new URLSearchParams();
    params.set("status", "Pending");
    if (!isMysteryShopperPlatform && activePlatform) params.set("survey_type", activePlatform);
    const endpoint = isMysteryShopperPlatform
      ? `${API_BASE}/mystery-shopper/admin/visits?${params.toString()}`
      : `${API_BASE}/dashboard-visits/all?${params.toString()}`;
    setPendingVisitsLoading(true);
    const { res, data } = await fetchJsonSafe(endpoint, { headers, signal: request.signal });
    if (!res.ok) {
      if (isStale()) return;
      setError(data?.detail || "Failed to load pending visits");
      setPendingVisitsLoading(false);
      return;
    }
    const normalized = (Array.isArray(data) ? data : []).map((visit) => ({
      ...visit,
      visit_id: visit.visit_id ?? visit.id,
    }));
    if (isStale()) return;
    setPendingVisits(normalized);
    setPendingVisitsLoading(false);
  }, [activePlatform, headers, fetchJsonSafe, isMysteryShopperPlatform]);



  // Load pending visits for review queue
  useEffect(() => {
    if (!["/", "/review"].includes(location.pathname)) return;
    if (isInstallationPlatform) return;
    loadPendingVisits();
  }, [location.pathname, loadPendingVisits, isInstallationPlatform]);

  const loadMysteryLocations = async () => {
    if (!isMysteryShopperPlatform) {
      setMysteryLocations([]);
      return;
    }
    const requestVersion = platformRequestVersion.current;
    const isStale = () => requestVersion !== platformRequestVersion.current;
    setMysteryLocationsLoading(true);
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/locations`, { headers, signal: getPlatformSignal() });
      if (isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load locations");
        return;
      }
      setMysteryLocations(Array.isArray(data) ? data : []);
    } catch {
      if (isStale()) return;
      setError("Failed to load locations");
    } finally {
      if (!isStale()) setMysteryLocationsLoading(false);
    }
  };

  const loadMysteryPurposes = async () => {
    if (!isMysteryShopperPlatform) {
      setMysteryPurposes([]);
      return;
    }
    const requestVersion = platformRequestVersion.current;
    const isStale = () => requestVersion !== platformRequestVersion.current;
    setMysteryPurposesLoading(true);
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/purposes`, { headers, signal: getPlatformSignal() });
      if (isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load purposes");
        return;
      }
      setMysteryPurposes(Array.isArray(data) ? data : []);
    } catch {
      if (isStale()) return;
      setError("Failed to load purposes");
    } finally {
      if (!isStale()) setMysteryPurposesLoading(false);
    }
  };

  const loadMysteryUsers = async () => {
    if (!isMysteryShopperPlatform) {
      setMysteryUsers([]);
      return;
    }
    const requestVersion = platformRequestVersion.current;
    const isStale = () => requestVersion !== platformRequestVersion.current;
    setMysteryUsersLoading(true);
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-admin/users`, { headers, signal: getPlatformSignal() });
      if (isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to load mystery shopper users");
        return;
      }
      setMysteryUsers(Array.isArray(data) ? data : []);
    } catch {
      if (isStale()) return;
      setError("Failed to load mystery shopper users");
    } finally {
      if (!isStale()) setMysteryUsersLoading(false);
    }
  };

  useEffect(() => {
    if (!isMysteryShopperPlatform) {
      setMysteryLocations([]);
      setMysteryPurposes([]);
      setMysteryUsers([]);
      setMysteryEnrollmentLink(null);
      setSelectedAnalyticsLocationIds([]);
      setSelectedSurveyLocation("");
      return;
    }
    if (["/", "/surveys", "/reports", "/locations"].includes(location.pathname)) {
      loadMysteryLocations();
    }
    if (location.pathname === "/purposes") {
      loadMysteryPurposes();
    }
    if (location.pathname === "/mystery-users") {
      loadMysteryUsers();
    }
  }, [isMysteryShopperPlatform, headers, location.pathname]);

  useEffect(() => {
    if (!message) return;
    pushToast("success", message);
  }, [message, pushToast]);

  useEffect(() => {
    if (!error) return;
    pushToast("error", error, 3400);
  }, [error, pushToast]);

  const loadSurveyResults = async () => {
    if (!activePlatform || isInstallationPlatform) return;
    const request = requests.begin("surveys");
    const isStale = request.isStale;

    const params = new URLSearchParams();
    if (surveyStatusFilter !== "all") params.set("status", surveyStatusFilter);
    if (isB2BPlatform && selectedSurveyBusiness) params.set("business_name", selectedSurveyBusiness);
    if (isMysteryShopperPlatform && selectedSurveyLocation) params.set("business_name", selectedSurveyLocation);
    if (!isMysteryShopperPlatform && activePlatform) params.set("survey_type", activePlatform);
    // Dates filter on the visit date, inclusive. A reversed range is not sent (the filter shows a warning).
    if (!surveyDateRangeInvalid) {
      if (surveyDateRange.from) params.set("date_from", surveyDateRange.from);
      if (surveyDateRange.to) params.set("date_to", surveyDateRange.to);
    }

    setSurveyLoading(true);
    setSurveyResults([]);
    setError("");
    try {
      const endpoint = isMysteryShopperPlatform
        ? `${API_BASE}/mystery-shopper/admin/visits?${params.toString()}`
        : `${API_BASE}/dashboard-visits/all?${params.toString()}`;
      const { res, data } = await fetchJsonSafe(endpoint, { headers, signal: request.signal });
      if (!res.ok) {
        if (isStale()) return;
        setError(data?.detail || "Failed to load survey results");
        return;
      }
      const rows = Array.isArray(data) ? data : [];
      rows.sort((a, b) => String(b.visit_date || "").localeCompare(String(a.visit_date || "")));
      if (isStale()) return;
      setSurveyResults(rows);
    } finally {
      if (isStale()) return;
      setSurveyLoading(false);
    }
  };

  const validateReportSelection = useCallback(() => {
    if (reportType === "survey") {
      if (!reportBusinessId) {
        setError(isMysteryShopperPlatform ? "Select a location first for the per-survey report." : "Select a business first for the per-survey report.");
        return false;
      }
      if (!reportVisitId) {
        setError(isMysteryShopperPlatform ? "Select an approved survey for this location before generating the report." : "Select an approved survey for this business before generating the report.");
        return false;
      }
    }
    if (reportType === "date") {
      const hasSingleDate = Boolean(reportSelectedDate);
      const hasDateRange = Boolean(reportDateFrom || reportDateTo);
      if (!hasSingleDate && !hasDateRange) {
        setError("Select a single report date or a date range for the selected-date report.");
        return false;
      }
    }
    return true;
  }, [isMysteryShopperPlatform, reportBusinessId, reportDateFrom, reportDateTo, reportSelectedDate, reportType, reportVisitId]);

  const buildReportParams = useCallback(() => {
    const params = new URLSearchParams();
    params.set("report_type", reportType);
    if (!isMysteryShopperPlatform) params.set("survey_type", activePlatform || "B2B");
    if (reportBusinessId) params.set(isMysteryShopperPlatform ? "location_id" : "business_id", reportBusinessId);
    if (reportVisitId.trim()) params.set("visit_id", reportVisitId.trim());
    if (reportSelectedDate) params.set("report_date", reportSelectedDate);
    if (reportDateFrom) params.set("date_from", reportDateFrom);
    if (reportDateTo) params.set("date_to", reportDateTo);
    return params;
  }, [activePlatform, isMysteryShopperPlatform, reportBusinessId, reportDateFrom, reportDateTo, reportSelectedDate, reportType, reportVisitId]);

  const handlePreviewReport = useCallback(async () => {
    const request = requests.begin("preview");
    if (!validateReportSelection()) return;
    setReportLoading(true);
    setError("");
    try {
      const params = buildReportParams();
      const endpoint = isMysteryShopperPlatform
        ? `${API_BASE}/mystery-shopper/reports/export?${params.toString()}`
        : `${API_BASE}/dashboard-visits/reports/export?${params.toString()}`;
      const { res, data } = await fetchJsonSafe(endpoint, { headers, signal: request.signal }, 25000);
    if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to generate report preview");
        return;
      }
      setReportPreview(data?.report || null);
      setReportPreviewHtml(data?.report_html || "");
      setMessage("Report preview generated.");
    } finally {
      if (request.isStale()) return;
      setReportLoading(false);
    }
  }, [buildReportParams, fetchJsonSafe, headers, isMysteryShopperPlatform, validateReportSelection]);

  const handleDownloadReport = useCallback(async () => {
    const request = requests.begin("download");
    if (!validateReportSelection()) return;
    pushToast("info", "Preparing report download...", 1500);
    setError("");
    const params = buildReportParams();
    params.set("download", "true");
    try {
      const endpoint = isMysteryShopperPlatform
        ? `${API_BASE}/mystery-shopper/reports/export?${params.toString()}`
        : `${API_BASE}/dashboard-visits/reports/export?${params.toString()}`;
      const res = await fetch(endpoint, { headers, signal: request.signal });
      if (!res.ok) {
        const text = await res.text();
        if (request.isStale()) return;
        setError(text || "Failed to download report");
        return;
      }
      const blob = await res.blob();
      if (request.isStale()) return;
      triggerBlobDownload(blob, filenameFromDisposition(res.headers.get("Content-Disposition"), "cwscx-survey-report.html"));
      setMessage("Report downloaded.");
    } catch {
      if (request.isStale()) return;
      setError("Failed to download report");
    }
  }, [buildReportParams, headers, isMysteryShopperPlatform, pushToast, validateReportSelection]);

  const handleDownloadPdfReport = useCallback(async () => {
    const request = requests.begin("pdf");
    if (!validateReportSelection()) return;
    pushToast("info", "Preparing PDF download...", 1500);
    setError("");
    const params = buildReportParams();
    try {
      const endpoint = isMysteryShopperPlatform
        ? `${API_BASE}/mystery-shopper/reports/pdf?${params.toString()}`
        : `${API_BASE}/dashboard-visits/reports/pdf?${params.toString()}`;
      const res = await fetch(endpoint, { headers, signal: request.signal });
      if (!res.ok) {
        const text = await res.text();
        if (request.isStale()) return;
        setError(text || "Failed to download PDF report");
        return;
      }
      const blob = await res.blob();
      if (request.isStale()) return;
      triggerBlobDownload(blob, filenameFromDisposition(res.headers.get("Content-Disposition"), isMysteryShopperPlatform ? "cwscx-mystery-shopper-report.pdf" : "cwscx-survey-report.pdf"));
      setMessage("PDF report downloaded.");
    } catch {
      if (request.isStale()) return;
      setError("Failed to download PDF report");
    }
  }, [buildReportParams, headers, isMysteryShopperPlatform, pushToast, validateReportSelection]);

  const handleEmailReport = useCallback(async () => {
    const request = requests.begin("email");
    if (!validateReportSelection()) return;
    const { recipients, invalid } = collectRecipients(reportEmailRecipients, reportEmailDraft);
    if (invalid.length) {
      setError(`Fix invalid email address${invalid.length === 1 ? "" : "es"}: ${invalid.join(", ")}`);
      return;
    }
    if (recipients.length === 0) {
      setError("Enter at least one email address.");
      return;
    }
    setReportSending(true);
    setError("");
    try {
      const payload = {
        report_type: reportType,
        to: recipients,
        ...(isMysteryShopperPlatform ? {} : { survey_type: activePlatform || "B2B" }),
        ...(isMysteryShopperPlatform
          ? { location_id: reportBusinessId ? Number(reportBusinessId) : null }
          : { business_id: reportBusinessId ? Number(reportBusinessId) : null }),
        visit_id: reportVisitId.trim() || null,
        report_date: reportSelectedDate || null,
        date_from: reportDateFrom || null,
        date_to: reportDateTo || null,
      };
      const endpoint = isMysteryShopperPlatform
        ? `${API_BASE}/mystery-shopper/reports/email`
        : `${API_BASE}/dashboard-visits/reports/email`;
      const { res, data } = await fetchJsonSafe(endpoint, {
        method: "POST",
        headers,
        signal: request.signal,
        body: JSON.stringify(payload),
      }, 25000);
    if (request.isStale()) return;
      if (!res.ok) {
        setError(data?.detail || "Failed to send report email");
        return;
      }
      setReportEmailRecipients([]);
      setReportEmailDraft("");
      setMessage(`Report emailed to ${recipients.join(", ")}.`);
    } finally {
      if (request.isStale()) return;
      setReportSending(false);
    }
  }, [activePlatform, fetchJsonSafe, headers, isMysteryShopperPlatform, reportBusinessId, reportDateFrom, reportDateTo, reportEmailRecipients, reportEmailDraft, reportSelectedDate, reportType, reportVisitId, validateReportSelection]);

  useEffect(() => {
    const request = requests.begin("eligible");
    setReportSurveyLoading(false);
    setReportEligibleSurveys([]);
    setReportIneligibleSurveys([]);
    if (location.pathname !== "/reports") return;
    if (reportType !== "survey") {
      setReportEligibleSurveys([]);
      setReportIneligibleSurveys([]);
      return;
    }
    if (!reportBusinessId) {
      setReportEligibleSurveys([]);
      setReportIneligibleSurveys([]);
      setReportVisitId("");
      return;
    }

    const loadEligibleSurveys = async () => {
      setReportSurveyLoading(true);
      setError("");
      try {
        const params = new URLSearchParams();
        params.set(isMysteryShopperPlatform ? "location_id" : "business_id", reportBusinessId);
        if (!isMysteryShopperPlatform) params.set("survey_type", activePlatform || "B2B");
        const endpoint = isMysteryShopperPlatform
          ? `${API_BASE}/mystery-shopper/reports/surveys?${params.toString()}`
          : `${API_BASE}/dashboard-visits/reports/surveys?${params.toString()}`;
        const { res, data } = await fetchJsonSafe(endpoint, { headers, signal: request.signal }, 20000);
        if (request.isStale()) return;
        if (!res.ok) {
          setError(data?.detail || "Failed to load report-eligible surveys");
          return;
        }
        const eligible = Array.isArray(data?.eligible) ? data.eligible : [];
        setReportEligibleSurveys(eligible);
        setReportIneligibleSurveys(Array.isArray(data?.ineligible) ? data.ineligible : []);
        if (reportVisitId && !eligible.some((item) => String(item.visit_id) === String(reportVisitId))) {
          setReportVisitId("");
        }
      } finally {
        if (request.isStale()) return;
        setReportSurveyLoading(false);
      }
    };

    loadEligibleSurveys();
    return () => requests.invalidate("eligible");
  }, [activePlatform, fetchJsonSafe, headers, isMysteryShopperPlatform, location.pathname, reportBusinessId, reportType, reportVisitId, setError, setReportVisitId]);

  const loadActionsBoard = useCallback(async () => {
    if (!isB2BPlatform) {
      setActionsBoardItems([]);
      setActionsBoardSummary(null);
      return;
    }

    setActionsBoardLoading(true);
    setError("");

    try {
      const params = new URLSearchParams();
      params.set("survey_type", activePlatform || "B2B");
      if (actionsFilters.lead_owner.trim()) params.set("lead_owner", actionsFilters.lead_owner.trim());
      if (actionsFilters.support.trim()) params.set("support", actionsFilters.support.trim());
      if (actionsFilters.timeline) params.set("timeline", actionsFilters.timeline);
      if (actionsFilters.action_status) params.set("action_status", actionsFilters.action_status);
      if (actionsFilters.business_id) params.set("business_id", actionsFilters.business_id);

      const { res, data } = await fetchJsonSafe(`${API_BASE}/dashboard-visits/actions?${params.toString()}`, { headers });
      if (!res.ok) {
        setError(data?.detail || "Failed to load actions board");
        return;
      }

      setActionsBoardItems(Array.isArray(data?.items) ? data.items : []);
      setActionsBoardSummary(data?.summary || null);
      setActionsTimelineOptions(
        Array.isArray(data?.timeline_options) && data.timeline_options.length > 0
          ? data.timeline_options
          : ACTION_TIMEFRAME_OPTIONS
      );
      setActionsStatusOptions(
        Array.isArray(data?.status_options) && data.status_options.length > 0
          ? data.status_options
          : ["Outstanding", "In Progress", "Completed"]
      );
    } finally {
      setActionsBoardLoading(false);
    }
  }, [activePlatform, actionsFilters, fetchJsonSafe, headers, isB2BPlatform]);

  const handleUpdateActionPointStatus = useCallback(async (item, draft = {}) => {
    const rid = String(item?.response_id || "").trim();
    const aidx = Number(item?.action_index ?? 0);
    if (!rid) {
      setError("Action point cannot be updated: response_id is missing or invalid.");
      return;
    }
    if (!Number.isFinite(aidx) || aidx < 0) {
      setError("Action point cannot be updated: action_index is invalid.");
      return;
    }
    const payload = {
      response_id: rid,
      action_index: aidx,
      status: draft.action_status || item.action_status || "Outstanding",
      comments: draft.action_comments ?? item.action_comments ?? "",
    };
    const { res, data } = await fetchJsonSafe(`${API_BASE}/dashboard-visits/actions/status`, {
      method: "PUT",
      headers,
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const rawDetail = data?.detail;
      const msg = Array.isArray(rawDetail)
        ? rawDetail.map((e) => e.msg || JSON.stringify(e)).join("; ")
        : (typeof rawDetail === "string" ? rawDetail : null);
      setError(msg || "Failed to update action point status");
      return;
    }
    setActionsBoardItems((prev) => prev.map((row) => {
      if (row.response_id === item.response_id && Number(row.action_index || 0) === Number(item.action_index || 0)) {
        return {
          ...row,
          action_status: data?.action_status || payload.status,
          action_comments: data?.action_comments ?? payload.comments,
        };
      }
      return row;
    }));
    setMessage("Action point updated.");
  }, [fetchJsonSafe, headers]);

  const loadPlannedVisits = async () => {
    if (!isB2BPlatform) {
      setPlannedVisits([]);
      return;
    }
    setPlannedLoading(true);
    const params = new URLSearchParams({ status: "Draft", survey_type: "B2B", _cb: Date.now().toString() });
    const { res, data } = await fetchJsonSafe(`${API_BASE}/dashboard-visits/all?${params.toString()}`, { headers });
    setPlannedLoading(false);
    if (!res.ok) {
      setError(data?.detail || "Failed to load planned visits");
      return;
    }
    const rows = Array.isArray(data) ? data : [];
    rows.sort((a, b) => String(a.visit_date || "").localeCompare(String(b.visit_date || "")));
    setPlannedVisits(rows);
  };

  const updateEditingPlannedTeamMember = (index, value) => updatePlannedTeamMember(index, value, true);
  const addEditingPlannedTeamMember = () => addPlannedTeamMember(true);
  const removeEditingPlannedTeamMember = (index) => removePlannedTeamMember(index, true);

  const updatePlannedTeamMember = (index, value, isEdit = false) => {
    const setter = isEdit ? setPlannedEditForm : setPlannedForm;
    setter((prev) => {
      const next = [...(Array.isArray(prev.team_member_names) ? prev.team_member_names : [""])];
      next[index] = value;
      return { ...prev, team_member_names: next };
    });
  };

  const addPlannedTeamMember = (isEdit = false) => {
    const setter = isEdit ? setPlannedEditForm : setPlannedForm;
    setter((prev) => ({
      ...prev,
      team_member_names: [...(Array.isArray(prev.team_member_names) ? prev.team_member_names : [""]), ""],
    }));
  };

  const removePlannedTeamMember = (index, isEdit = false) => {
    const setter = isEdit ? setPlannedEditForm : setPlannedForm;
    setter((prev) => {
      const current = Array.isArray(prev.team_member_names) ? prev.team_member_names : [""];
      const next = current.filter((_, itemIndex) => itemIndex !== index);
      return { ...prev, team_member_names: next.length > 0 ? next : [""] };
    });
  };

  // Picking a business pre-fills its assigned account executive (if the field is still empty).
  const handlePlannedBusinessChange = (businessId) => {
    const business = businesses.find((item) => String(item.id) === String(businessId));
    const assigned = business?.account_executive_id
      ? representatives.find((executive) => executive.id === business.account_executive_id)
      : null;
    setPlannedForm((prev) => ({
      ...prev,
      business_id: businessId,
      account_executive_name: prev.account_executive_name.trim() ? prev.account_executive_name : (assigned?.name || ""),
    }));
  };

  const createPlannedAccountExecutive = async () => {
    const name = newPlannedExecutiveName.trim();
    const email = newPlannedExecutiveEmail.trim();
    if (!name || !email) {
      setError("Account executive name and email are required.");
      return;
    }
    setPlannedExecutiveSaving(true);
    setError("");
    try {
      const { res, data } = await fetchJsonSafe(`${API_BASE}/account-executives`, {
        method: "POST",
        headers,
        body: JSON.stringify({ name, email }),
      });
      if (!res.ok) {
        setError(formatApiError(data?.detail, "Failed to create account executive"));
        return;
      }
      await loadRepresentatives();
      setPlannedForm((prev) => ({ ...prev, account_executive_name: data.name }));
      setPlannedEditForm((prev) => ({ ...prev, account_executive_name: prev.account_executive_name || data.name }));
      setNewPlannedExecutiveName("");
      setNewPlannedExecutiveEmail("");
      pushToast("success", `Account executive added: ${data.name}`);
    } finally {
      setPlannedExecutiveSaving(false);
    }
  };

  const handleCreatePlannedVisit = async () => {
    if (!isB2BPlatform) return;
    if (!plannedForm.business_id || !plannedForm.visit_date) {
      setError("Business and visit date are required.");
      return;
    }
    setError("");
    setMessage("");
    pushToast("info", "Creating planned visit...", 1500);
    const payload = {
      business_id: Number(plannedForm.business_id),
      representative_id: Number(headers["X-User-Id"] || 0),
      visit_date: plannedForm.visit_date,
      visit_type: plannedForm.visit_type,
      survey_type: "B2B",
      account_executive_name: plannedForm.account_executive_name.trim() || null,
      team_member_names: normalizeTeamMembers(plannedForm.team_member_names),
    };
    const res = await fetch(`${API_BASE}/dashboard-visits?_cb=${Date.now()}`, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
    });
    const data = await readJsonSafe(res);
    if (!res.ok) {
      setError(formatApiError(data.detail, "Failed to create planned visit"));
      return;
    }
    setPlannedForm({ business_id: plannedForm.business_id, visit_date: "", visit_type: "Planned", account_executive_name: "", team_member_names: [""] });
    setMessage("Planned visit created.");
    await loadPlannedVisits();
  };

  const handleDeletePlannedVisit = (visitId) => {
    askConfirm({
      title: "Delete this draft planned visit?",
      description: <p>The draft is removed from the planned visits list. This cannot be undone.</p>,
      label: "Delete visit",
      variant: "destructive",
      run: () => runHandleDeletePlannedVisit(visitId),
    });
  };

  const runHandleDeletePlannedVisit = async (visitId) => {
    pushToast("info", "Deleting planned visit...", 1500);
    const res = await fetch(`${API_BASE}/dashboard-visits/${visitId}?_cb=${Date.now()}`, { method: "DELETE", headers });
    const data = await readJsonSafe(res);
    if (!res.ok) {
      setError(formatApiError(data.detail, "Failed to delete planned visit"));
      return;
    }
    setMessage("Planned visit deleted.");
    await loadPlannedVisits();
  };

  const startEditPlannedVisit = (visit) => {
    const visitId = String(visit.id || visit.visit_id || "");
    setEditingPlannedVisitId(visitId);
    setPlannedEditForm({
      visit_date: visit.visit_date || "",
      visit_type: visit.visit_type || "Planned",
      account_executive_name: visit.account_executive_name || "",
      team_member_names: Array.isArray(visit.team_member_names) && visit.team_member_names.length > 0 ? visit.team_member_names : [""],
    });
  };

  const cancelEditPlannedVisit = () => {
    setEditingPlannedVisitId("");
    setPlannedEditForm({ visit_date: "", visit_type: "Planned", account_executive_name: "", team_member_names: [""] });
  };

  const savePlannedVisitEdit = async (visitId) => {
    if (!plannedEditForm.visit_date) {
      setError("Visit date is required.");
      return;
    }
    pushToast("info", "Saving planned visit changes...", 1500);
    const res = await fetch(`${API_BASE}/dashboard-visits/${visitId}/draft?_cb=${Date.now()}`, {
      method: "PUT",
      headers,
      body: JSON.stringify({
        visit_date: plannedEditForm.visit_date,
        visit_type: plannedEditForm.visit_type,
        account_executive_name: plannedEditForm.account_executive_name.trim() || null,
        team_member_names: normalizeTeamMembers(plannedEditForm.team_member_names),
      }),
    });
    const data = await readJsonSafe(res);
    if (!res.ok) {
      setError(formatApiError(data.detail, "Failed to update planned visit"));
      return;
    }
    setMessage("Planned visit updated.");
    cancelEditPlannedVisit();
    await loadPlannedVisits();
  };

  const loadSurveyVisitDetails = async (visitId, options = {}) => {
    const request = requests.begin("detail");
    requests.invalidate("reviewSave");
    setSelectedSurveyVisit(null);
    pushToast("info", "Loading full survey details...", 1400);
    const endpoint = isMysteryShopperPlatform
      ? `${API_BASE}/mystery-shopper/visits/${visitId}?_cb=${Date.now()}`
      : `${API_BASE}/dashboard-visits/${visitId}?_cb=${Date.now()}`;
    const { res, data } = await fetchJsonSafe(endpoint, { headers, signal: request.signal, cache: "no-store" });
    if (request.isStale()) return;
    if (!res.ok) {
      setError(formatApiError(data.detail, "Failed to load survey details"));
      return;
    }
    setSelectedSurveyVisit(data);
    const drafts = {};
    (Array.isArray(data?.responses) ? data.responses : []).forEach((response) => {
      drafts[String(response.response_id)] = {
        answer_text: response.answer_text || "",
        verbatim: response.verbatim || "",
        actions: Array.isArray(response.actions) ? response.actions : [],
      };
    });
    // After saving one response, edits still open on the other responses stay as typed.
    if (options.keepDraftsExcept === undefined) setReviewResponseDrafts(drafts);
    else setReviewResponseDrafts((prev) => ({ ...drafts, ...Object.fromEntries(Object.entries(prev).filter(([key]) => key !== options.keepDraftsExcept && key in drafts)) }));
  };

  // Approve / Reject / Needs Changes open a dialog (replaces window.prompt). For B2B, rejecting
  // or sending back for changes requires a note so the surveyor knows what to fix.
  const REVIEW_DECISION_COPY = {
    approve: { title: "Approve this visit?", verb: "Approve", past: "approved", noteLabel: "Approval notes (optional)", variant: "default" },
    reject: { title: "Reject this visit?", verb: "Reject", past: "rejected", noteLabel: "Reason for rejection", variant: "destructive" },
    "needs-changes": { title: "Send back for changes?", verb: "Send back", past: "sent back for changes", noteLabel: "What needs to change?", variant: "default" },
  };

  // Approve / Reject / Needs Changes open a dialog (replaces window.prompt). For B2B, rejecting
  // or sending back for changes requires a note so the surveyor knows what to fix.
  const openReviewDialog = (visit, decision) => {
    const visitId = String(visit?.id || visit?.visit_id || "");
    if (!visitId) return;
    setReviewDialog({ visit, visitId, decision, busy: false, error: "" });
  };

  // Performs the decision. Returns { ok, error, status } for the dialog, or undefined when a newer
  // request / navigation made this one stale.
  const handleReviewDecision = async (visit, decision, note = "") => {
    const request = requests.begin("review");
    const visitId = String(visit?.id || visit?.visit_id || "");
    if (!visitId) return undefined;

    setReviewActionLoadingVisitId(visitId);

    const payload = decision === "approve"
      ? { approval_notes: note }
      : decision === "reject"
        ? { rejection_notes: note }
        : { change_notes: note };
    const endpoint = isMysteryShopperPlatform
      ? `${API_BASE}/mystery-shopper/visits/${visitId}/${decision}`
      : `${API_BASE}/dashboard-visits/${visitId}/${decision}`;
    const { res, data } = await fetchJsonSafe(endpoint, {
      method: "PUT",
      headers,
      signal: request.signal,
      body: JSON.stringify(payload),
    });
    if (request.isStale()) return undefined;

    setReviewActionLoadingVisitId("");

    if (!res.ok) {
      // A 409 means it was already reviewed elsewhere; refresh so the queue is accurate.
      if (res.status === 409) await Promise.all([loadPendingVisits(), loadSurveyResults()]);
      return { ok: false, status: res.status, error: formatApiError(data?.detail, `Failed to ${decision === "needs-changes" ? "send back" : decision} visit`) };
    }

    const past = { approve: "approved", reject: "rejected", "needs-changes": "sent back for changes" }[decision];
    setMessage(`Visit ${visitId} ${past}.`);
    setSelectedSurveyVisit((current) =>
      String(current?.id || current?.visit_id || "") === visitId ? null : current
    );

    await Promise.all([loadPendingVisits(), loadSurveyResults()]);
    return { ok: true };
  };

  const submitReviewDialog = async (_actionKey, note) => {
    const dialog = reviewDialog;
    if (!dialog) return;
    setReviewDialog({ ...dialog, busy: true, error: "" });
    const result = await handleReviewDecision(dialog.visit, dialog.decision, note);
    if (!result) {
      setReviewDialog(null);
      return;
    }
    setReviewDialog(result.ok ? null : { ...dialog, busy: false, error: result.error });
  };

  const formatSurveyResponseValue = (response) => {
    const hasScore = response?.score !== null && response?.score !== undefined;
    if (hasScore) {
      return {
        label: "Score",
        value: String(response.score),
        isScore: true,
      };
    }

    const answerText = typeof response?.answer_text === "string" ? response.answer_text.trim() : "";
    if (answerText) {
      return {
        label: "Answer",
        value: answerText,
        isScore: false,
      };
    }

    return {
      label: "Answer",
      value: "--",
      isScore: false,
    };
  };

  const canEditResponseAnswer = (response) => {
    const type = String(response?.question_type || "").toLowerCase();
    if (!type) {
      return response?.score == null;
    }
    return type !== "score" && type !== "yes_no";
  };

  const canEditResponseActions = (response) => {
    return Boolean(response?.response_id);
  };

  const updateReviewDraft = (responseId, updater) => {
    setReviewResponseDrafts((prev) => {
      const current = prev[responseId] || {};
      return { ...prev, [responseId]: typeof updater === "function" ? updater(current) : updater };
    });
  };

  const updateReviewAction = (responseId, actionIndex, field, value) => {
    updateReviewDraft(responseId, (current) => {
      const actions = Array.isArray(current.actions) ? [...current.actions] : [];
      actions[actionIndex] = { ...(actions[actionIndex] || {}), [field]: value };
      return { ...current, actions };
    });
  };

  const addReviewAction = (responseId) => {
    updateReviewDraft(responseId, (current) => ({
      ...current,
      actions: [
        ...(Array.isArray(current.actions) ? current.actions : []),
        { action_required: "", action_owner: "", action_timeframe: "", action_support_needed: "", action_comments: "" },
      ],
    }));
  };

  const removeReviewAction = (responseId, actionIndex) => {
    updateReviewDraft(responseId, (current) => ({
      ...current,
      actions: (Array.isArray(current.actions) ? current.actions : []).filter((_, index) => index !== actionIndex),
    }));
  };

  const saveReviewResponseEdits = async (response) => {
    const request = requests.begin("reviewSave");
    const responseId = String(response?.response_id || "");
    const visitId = String(selectedSurveyVisit?.id || selectedSurveyVisit?.visit_id || "");
    if (!responseId || !visitId) return;
    const draft = reviewResponseDrafts[responseId] || {};
    const payload = {
      question_id: response.question_id,
      score: response.score,
      answer_text: canEditResponseAnswer(response) ? (draft.answer_text ?? response.answer_text ?? "") : response.answer_text,
      verbatim: draft.verbatim ?? response.verbatim ?? "",
      actions: draft.actions ?? response.actions ?? [],
    };
    setReviewSavingResponseId(responseId);
    const endpoint = isMysteryShopperPlatform
      ? `${API_BASE}/mystery-shopper/visits/${visitId}/responses/${responseId}`
      : `${API_BASE}/dashboard-visits/${visitId}/responses/${responseId}`;
    const { res, data } = await fetchJsonSafe(endpoint, {
      method: "PUT",
      headers,
      signal: request.signal,
      body: JSON.stringify(payload),
    });
    if (request.isStale()) return;
    setReviewSavingResponseId("");
    if (!res.ok) {
      setError(data?.detail || "Failed to update response");
      return;
    }
    setMessage("Survey response updated.");
    await loadSurveyVisitDetails(visitId, { keepDraftsExcept: responseId });
  };

  const formatReadableDateTime = (value) => {
    if (!value) return "";
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return String(value);
    return parsed.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  };

  useEffect(() => {
    if (!isB2BPlatform) {
      setSelectedSurveyBusiness("");
    }
    if (!isMysteryShopperPlatform) {
      setSelectedSurveyLocation("");
    }
    if (!isInstallationPlatform) {
      setSelectedInstallationSurvey(null);
    }
  }, [isB2BPlatform, isMysteryShopperPlatform, isInstallationPlatform]);

   useEffect(() => {
     if (location.pathname !== "/surveys") return;
    loadSurveyResults();
   }, [location.pathname, activePlatform, surveyStatusFilter, selectedSurveyBusiness, selectedSurveyLocation, surveyDateRange.from, surveyDateRange.to, surveyDateRangeInvalid]);

   useEffect(() => {
     if (location.pathname !== "/planned") return;
     loadPlannedVisits();
   }, [location.pathname, activePlatform]);

  // Debounced so typing in the owner/support filters does not fire a request per keystroke.
  useEffect(() => {
    if (location.pathname !== "/actions") return undefined;
    const timeoutId = window.setTimeout(loadActionsBoard, 300);
    return () => window.clearTimeout(timeoutId);
  }, [location.pathname, loadActionsBoard]);

  useEffect(() => {
    for (const key of ["preview", "download", "pdf", "email"]) requests.invalidate(key);
    setReportLoading(false);
    setReportSending(false);
    setReportPreview(null);
    setReportPreviewHtml("");
  }, [reportType, reportBusinessId, reportVisitId, reportSelectedDate, reportDateFrom, reportDateTo]);

  useEffect(() => {
    setReportBusinessId("");
    setReportVisitId("");
    setReportSelectedDate("");
    setReportDateFrom("");
    setReportDateTo("");
    setReportEligibleSurveys([]);
    setReportIneligibleSurveys([]);
    setReportPreview(null);
    setReportPreviewHtml("");
  }, [reportType]);

  useEffect(() => {
    if (!isMysteryShopperPlatform) return;
    if (reportType === "action_points") setReportType("lifetime");
  }, [isMysteryShopperPlatform, reportType]);

   const analyticsCards = [
     ...buildAnalyticsCards({ isMysteryShopper: isMysteryShopperPlatform, analytics, pendingReviewCount: pendingVisits.length }),
     ...(isB2BPlatform && !isMysteryShopperPlatform
        ? [
            { title: "Relationship Score", value: analytics?.relationship_score?.score?.toFixed?.(1) ?? "--", numericValue: analytics?.relationship_score?.score, metric: "b2b_relationship" },
            { title: "Competitive Exposure", value: `${analytics?.competitive_exposure?.exposure_rate?.toFixed?.(1) ?? "--"}%`, numericValue: analytics?.competitive_exposure?.exposure_rate, metric: "b2b_competitive_exposure" }
          ]
        : []),
     ];

   const reportTypeOptions = (isMysteryShopperPlatform
     ? REPORT_TYPE_OPTIONS.filter((option) => option.key !== "action_points")
     : REPORT_TYPE_OPTIONS
   ).map((option) => {
     if (!isMysteryShopperPlatform) return option;
     if (option.key === "survey") {
       return {
         ...option,
         label: "Single Visit Detail",
         description: "View the full scorecard for one specific visit. Choose a location, then pick a completed survey to see every question and answer.",
       };
     }
     if (option.key === "lifetime") {
       return {
         ...option,
         label: "Lifetime Overview",
         description: "A complete picture of all mystery shopper visits ever recorded. Useful for board-level or management reviews.",
       };
     }
     if (option.key === "date") {
       return {
         ...option,
         label: "Date Range",
         description: "See all visits that took place on a specific day or within a date range. Useful for monthly or quarterly reviews.",
       };
     }
     return option;
   });

   const reportMetricCards = [
     { title: "Selected NPS", value: reportPreview?.analytics_comparison?.nps?.selected ?? "--", metric: "b2b_nps" },
     ...(reportType === "lifetime" ? [{ title: "Overall NPS", value: reportPreview?.analytics_comparison?.nps?.overall ?? "--", metric: "b2b_nps" }] : []),
     { title: "Selected CSAT", value: `${reportPreview?.analytics_comparison?.csat?.selected?.toFixed?.(1) ?? "--"}%`, metric: "b2b_csat" },
     ...(reportType === "lifetime" ? [{ title: "Overall CSAT", value: `${reportPreview?.analytics_comparison?.csat?.overall?.toFixed?.(1) ?? "--"}%`, metric: "b2b_csat" }] : []),
     { title: "Selected Relationship", value: reportPreview?.analytics_comparison?.relationship_score?.selected?.toFixed?.(1) ?? "--", metric: "b2b_relationship" },
     ...(reportType === "lifetime" ? [{ title: "Overall Relationship", value: reportPreview?.analytics_comparison?.relationship_score?.overall?.toFixed?.(1) ?? "--", metric: "b2b_relationship" }] : []),
     { title: "Selected Competitive Exposure", value: `${reportPreview?.analytics_comparison?.competitor_exposure?.selected?.toFixed?.(1) ?? "--"}%`, metric: "b2b_competitive_exposure" },
     ...(reportType === "lifetime" ? [{ title: "Overall Competitive Exposure", value: `${reportPreview?.analytics_comparison?.competitor_exposure?.overall?.toFixed?.(1) ?? "--"}%`, metric: "b2b_competitive_exposure" }] : []),
   ];

   const mysteryReportMetricCards = [
     { title: "NPS — Would Recommend?", value: reportPreview?.mystery_metrics?.selected_nps ?? "--", metric: "mystery_nps" },
     ...(reportType === "lifetime" ? [{ title: "Overall NPS (All Time)", value: reportPreview?.mystery_metrics?.overall_nps ?? "--", metric: "mystery_nps" }] : []),
     { title: "CSAT — Satisfaction (0–10)", value: reportPreview?.mystery_metrics?.selected_csat?.toFixed?.(2) ?? "--", metric: "mystery_csat" },
     ...(reportType === "lifetime" ? [{ title: "Overall CSAT (All Time)", value: reportPreview?.mystery_metrics?.overall_csat?.toFixed?.(2) ?? "--", metric: "mystery_csat" }] : []),
     { title: "Overall Experience Score", value: reportPreview?.mystery_metrics?.selected_overall_experience?.toFixed?.(2) ?? "--", metric: "mystery_overall_experience" },
     { title: "Service Quality Score", value: reportPreview?.mystery_metrics?.selected_quality?.toFixed?.(2) ?? "--", metric: "mystery_quality" },
   ];

   const installPreviewAverage = (items, key, target) => {
     const match = (Array.isArray(items) ? items : []).find((item) => item[key] === target);
     return match?.average_score ?? null;
   };

   const installationReportMetricCards = [
     { title: "Overall Average", value: installReportPreview?.summary?.overall_average_score?.toFixed?.(2) ?? "--", metric: "installation_average" },
     { title: "B2B Average", value: installPreviewAverage(installReportPreview?.customer_type_averages, "customer_type", "B2B")?.toFixed?.(2) ?? "--", metric: "installation_average" },
     { title: "B2C Average", value: installPreviewAverage(installReportPreview?.customer_type_averages, "customer_type", "B2C")?.toFixed?.(2) ?? "--", metric: "installation_average" },
     { title: "Field Team Average", value: installPreviewAverage(installReportPreview?.worker_type_averages, "worker_type", "Field Team")?.toFixed?.(2) ?? "--", metric: "installation_average" },
     { title: "Contractor Average", value: installPreviewAverage(installReportPreview?.worker_type_averages, "worker_type", "Contractor")?.toFixed?.(2) ?? "--", metric: "installation_average" },
   ];

   // Prepare NPS pie data
   const npsPieData = useMemo(() => {
     const nps = analytics?.nps;
     if (!nps || !((nps.promoters || 0) + (nps.passives || 0) + (nps.detractors || 0))) return [];
     return [
       { name: "Promoters", value: nps.promoters || 0, color: COLORS.promoters },
       { name: "Passives", value: nps.passives || 0, color: COLORS.passives },
       { name: "Detractors", value: nps.detractors || 0, color: COLORS.detractors },
     ];
   }, [analytics]);

   // Prepare CSAT pie data
   const csatPieData = useMemo(() => {
     const csat = analytics?.customer_satisfaction?.score_distribution;
     if (!csat || !((csat.very_satisfied || 0) + (csat.satisfied || 0) + (csat.neutral || 0) + (csat.dissatisfied || 0) + (csat.very_dissatisfied || 0))) return [];
     return [
       { name: "Very Satisfied", value: csat.very_satisfied || 0, color: COLORS.very_satisfied },
       { name: "Satisfied", value: csat.satisfied || 0, color: COLORS.satisfied },
       { name: "Neutral", value: csat.neutral || 0, color: COLORS.neutral },
       { name: "Dissatisfied", value: csat.dissatisfied || 0, color: COLORS.dissatisfied },
       { name: "Very Dissatisfied", value: csat.very_dissatisfied || 0, color: COLORS.very_dissatisfied },
     ];
    }, [analytics]);

  // What the analytics charts are drawn from: the date range and any business/location picked on Analytics.
  const chartScope = chartScopeText({
    dateFrom: analyticsDateFrom,
    dateTo: analyticsDateTo,
    businessCount: selectedAnalyticsBusinessIds.length,
    locationCount: selectedAnalyticsLocationIds.length,
  });

  const representativeMap = useMemo(() => {
    return representatives.reduce((acc, rep) => {
      const label = rep.name || rep.full_name || rep.display_name || rep.email || "Unknown";
      acc[rep.id] = label;
      acc[String(rep.id)] = label;
      return acc;
    }, {});
  }, [representatives]);

  const filteredAnalyticsBusinesses = useMemo(() => {
    const query = analyticsBusinessSearch.trim().toLowerCase();
    if (!query) return analyticsBusinesses;
    return analyticsBusinesses.filter((b) => {
      const name = (b.name || "").toLowerCase();
      const location = (b.location || "").toLowerCase();
      return name.includes(query) || location.includes(query);
    });
  }, [analyticsBusinesses, analyticsBusinessSearch]);

  const filteredAnalyticsLocations = useMemo(() => {
    const query = analyticsLocationSearch.trim().toLowerCase();
    if (!query) return mysteryLocations;
    return mysteryLocations.filter((item) => (item.name || "").toLowerCase().includes(query));
  }, [mysteryLocations, analyticsLocationSearch]);

  const mysteryAnalyticsSummary = useMemo(
    () => (isMysteryShopperPlatform ? summarizeMysteryQuestions(questionAverages) : summarizeMysteryQuestions([])),
    [isMysteryShopperPlatform, questionAverages],
  );
  const selectedQuestionScale = useMemo(
    () => getDeclaredQuestionScale(questionAverages, selectedQuestionId),
    [questionAverages, selectedQuestionId],
  );
  // Success messages go to the toaster (auto-dismiss) instead of a banner that pushed the page down.
  useEffect(() => {
    if (message) pushToast("success", message, 3200);
  }, [message, pushToast]);

  const groupedActionsBoard = useMemo(() => {
    const grouped = {};
    actionsBoardItems.forEach((item) => {
      const surveyName = item.survey_type || "Unknown";
      const businessName = item.business_name || "Unknown";
      if (!grouped[surveyName]) grouped[surveyName] = {};
      if (!grouped[surveyName][businessName]) grouped[surveyName][businessName] = [];
      grouped[surveyName][businessName].push(item);
    });
    return grouped;
  }, [actionsBoardItems]);


   const categoryBreakdownData = useMemo(() => {
    const shouldUseTargetedBreakdown = selectedAnalyticsEntityIds.length > 0;
    if (!questionAverages.length) {
      return analytics?.category_breakdown || [];
    }
    if (!shouldUseTargetedBreakdown && Array.isArray(analytics?.category_breakdown) && analytics.category_breakdown.length > 0) {
      return analytics.category_breakdown;
    }

    const grouped = questionAverages.reduce((acc, item) => {
      const category = item.category || "Uncategorized";
      if (!acc[category]) {
        acc[category] = { category, weightedScore: 0, responseCount: 0 };
      }
      const score = Number(item.average_score || 0);
      const count = Number(item.response_count || 0);
      acc[category].weightedScore += score * count;
      acc[category].responseCount += count;
      return acc;
    }, {});

    return Object.values(grouped)
      .map((item) => ({
        category: item.category,
        average_score: item.responseCount > 0 ? item.weightedScore / item.responseCount : 0,
        response_count: item.responseCount,
      }))
      .sort((a, b) => a.category.localeCompare(b.category));
  }, [analytics, questionAverages, selectedAnalyticsEntityIds]);

  const categoryQuestions = useMemo(() => {
    const grouped = {};
    questionAverages.forEach((question) => {
      const category = question.category || "Uncategorized";
      if (!grouped[category]) grouped[category] = [];
      const rawNum = Number(question.question_number);
      grouped[category].push({
        id: question.question_id,
        question_number: rawNum,
        display_number: rawNum > 1000 ? rawNum - 2000 : rawNum,
        question_text: question.question_text,
      });
    });
    Object.keys(grouped).forEach((category) => {
      grouped[category].sort((a, b) => Number(a.question_number || 0) - Number(b.question_number || 0));
    });
    return grouped;
  }, [questionAverages]);

  const npsBreakdown = useMemo(() => {
    const nps = analytics?.nps || {};
    const promoters = Number(nps.promoters || 0);
    const passives = Number(nps.passives || 0);
    const detractors = Number(nps.detractors || 0);
    const total = Number(nps.total_responses || 0);
    const toPct = (value) => (total > 0 ? ((value / total) * 100).toFixed(1) : "0.0");
    return {
      promoters,
      passives,
      detractors,
      promotersPct: toPct(promoters),
      passivesPct: toPct(passives),
      detractorsPct: toPct(detractors),
    };
  }, [analytics?.nps]);

  const surveyResponseCategoryGroups = useMemo(() => {
    const rawResponses = Array.isArray(selectedSurveyVisit?.responses) ? selectedSurveyVisit.responses : [];

    // Defensive dedup: legacy visits (created before the UNIQUE
    // (visit_id, question_id) constraint) may carry multiple rows per
    // question. Keep only the freshest per question_id so the review never
    // shows repeated questions or skewed display numbers.
    const freshestByQuestion = new Map();
    for (const response of rawResponses) {
      const existing = freshestByQuestion.get(response.question_id);
      const stamp = (r) => r?.updated_at || r?.created_at || "";
      if (!existing || stamp(response) >= stamp(existing)) {
        freshestByQuestion.set(response.question_id, response);
      }
    }
    const responses = Array.from(freshestByQuestion.values());

    // Assign sequential 1-based display numbers sorted by question_number
    const sortedForNumbering = [...responses].sort(
      (a, b) => Number(a.question_number || a.question_id || 0) - Number(b.question_number || b.question_id || 0)
    );
    const displayNumberMap = new Map(sortedForNumbering.map((r, i) => [r.question_id, i + 1]));

    const grouped = responses.reduce((acc, response) => {
      const category = String(response.category || "Uncategorized").trim() || "Uncategorized";
      if (!acc[category]) acc[category] = [];
      acc[category].push({ ...response, display_number: displayNumberMap.get(response.question_id) ?? response.question_number ?? response.question_id });
      return acc;
    }, {});

    return Object.entries(grouped)
      .map(([category, groupedResponses]) => ({
        category,
        responses: groupedResponses.sort((a, b) => Number(a.question_number || a.question_id || 0) - Number(b.question_number || b.question_id || 0)),
      }))
      .sort((a, b) => {
        const aMin = Math.min(...a.responses.map((r) => Number(r.question_number || r.question_id || 0)));
        const bMin = Math.min(...b.responses.map((r) => Number(r.question_number || r.question_id || 0)));
        return aMin - bMin;
      });
  }, [selectedSurveyVisit]);

  const relationshipGraphData = useMemo(() => {
    const score = Number(analytics?.relationship_score?.score || 0);
    return [{ label: "Relationship", score: Number.isFinite(score) ? score : 0 }];
  }, [analytics]);

  const competitorGraphData = useMemo(() => {
    const totalAccounts = Number(analytics?.competitive_exposure?.total_accounts || 0);
    const usingCompetitors = Number(analytics?.competitive_exposure?.accounts_using_competitors || 0);
    return [
      { label: "Using Competitors", value: usingCompetitors },
      { label: "Total Accounts", value: totalAccounts },
    ];
  }, [analytics]);

  const yesNoBarChartData = useMemo(() => {
    return yesNoQuestionAnalytics.map((item) => ({
      label: `Q${item.question_number || item.question_id}`,
      question_text: item.question_text,
      question_key: item.question_key,
      question_number: Number(item.question_number || item.question_id || 0),
      yes_percent: Number(item.yes_percent || 0),
      no_percent: Number(item.no_percent || 0),
      yes_count: Number(item.yes_count || 0),
      no_count: Number(item.no_count || 0),
      total_count: Number(item.total_count || 0),
    }));
  }, [yesNoQuestionAnalytics]);

  // One bar series per question number that is in the data (the API decides which questions these are).
  const accountExecutiveYesNoQuestions = useMemo(
    () => [...new Set(accountExecutiveYesNoTrendData.map((item) => Number(item.question_number)).filter((n) => Number.isFinite(n)))].sort((x, y) => x - y),
    [accountExecutiveYesNoTrendData]
  );

  const accountExecutiveYesNoChartData = useMemo(() => {
    const grouped = accountExecutiveYesNoTrendData.reduce((acc, item) => {
      const name = item.account_executive_name || "Unassigned";
      if (!acc[name]) acc[name] = { accountExecutive: name };
      acc[name][`q${Number(item.question_number)}YesPercent`] = Number(item.yes_percent || 0);
      return acc;
    }, {});
    const rows = Object.values(grouped).map((row) => {
      accountExecutiveYesNoQuestions.forEach((n) => { if (row[`q${n}YesPercent`] === undefined) row[`q${n}YesPercent`] = 0; });
      return row;
    });
    return rows.sort((a, b) => a.accountExecutive.localeCompare(b.accountExecutive));
  }, [accountExecutiveYesNoTrendData, accountExecutiveYesNoQuestions]);

  const yesNoQuestionCards = useMemo(() => {
    const requiredQuestions = [
      { key: "q04_ae_business_understanding", text: "Does the C&W Account Executive understand your business?." },
      { key: "q06_regular_updates", text: "Are you receiving regular updates on your account? (Y or N)." },
      { key: "q09_issues_resolved_on_time", text: "Are your issues resolved on time? (Y/N)" },
      { key: "q16_other_provider_products", text: "Do you have other products and services from other service providers? (Yes or No)" },
      { key: "q18_competitor_service_with_cws", text: "Would you consider taking the same  competition services that you have now but with cws?" },
    ];

    return requiredQuestions.map((required) => {
      const matched = yesNoBarChartData.find((item) => item.question_key === required.key);

      const yesCount = Number(matched?.yes_count || 0);
      const noCount = Number(matched?.no_count || 0);
      const totalCount = Number(matched?.total_count || 0);
      const yesPercent = totalCount > 0 ? (yesCount / totalCount) * 100 : 0;
      const noPercent = totalCount > 0 ? (noCount / totalCount) * 100 : 0;
      const displayNumber = matched?.question_number;

      return {
        key: required.key,
        label: displayNumber ? `Question ${displayNumber}` : "Question",
        number: displayNumber ? Number(displayNumber) : null,
        question_text: matched?.question_text || required.text,
        yes_count: yesCount,
        no_count: noCount,
        total_count: totalCount,
        yes_percent: yesPercent,
        no_percent: noPercent,
        chart_data: [
          { name: "Yes", value: yesCount, color: CHART_SEMANTIC.good },
          { name: "No", value: noCount, color: CHART_SEMANTIC.bad },
        ],
      };
    });
  }, [yesNoBarChartData]);

  const loadRepresentatives = useCallback(async () => {
    if (!isB2BPlatform) {
      setRepresentatives([]);
      return;
    }
    try {
      const { res, data } = await fetchJsonSafe(`${B2B_API_BASE}/public/account-executives`, { headers }, 30000);
      if (!res.ok) return;
      setRepresentatives(Array.isArray(data) ? data : []);
    } catch (err) {
      if (err?.name === "AbortError") return;
      console.error("Failed to load representatives", err);
    }
  }, [isB2BPlatform, headers, fetchJsonSafe]);

  useEffect(() => {
    loadRepresentatives();
  }, [loadRepresentatives]);

  // Business CRUD handlers
  const handleEditBusiness = (business) => {
    setSelectedBusiness(business);
    setBusinessForm({
      name: business.name,
      location: business.location || "",
      priority_level: normalizeBusinessPriorityLevel(business.priority_level),
      active: business.active,
      account_executive_id: business.account_executive_id ? String(business.account_executive_id) : ""
    });
    setAccountExecutiveQuery(
      business.account_executive_id ? representativeMap[business.account_executive_id] || "" : ""
    );
  };

  const resetBusinessForm = () => {
    setSelectedBusiness(null);
    setBusinessForm({ name: "", location: "", priority_level: "sme", active: true, account_executive_id: "" });
    setAccountExecutiveQuery("");
  };

  const buildBusinessPayload = () => {
    const name = businessForm.name.trim();
    if (!name) {
      setError("Business name is required.");
      return null;
    }
    if (accountExecutiveQuery.trim() && !businessForm.account_executive_id) {
      setError("Pick an account executive from the list, or clear the field to leave the business unassigned.");
      return null;
    }
    // Explicit nulls tell the API to clear the value.
    return {
      name,
      location: businessForm.location.trim() || null,
      priority_level: normalizeBusinessPriorityLevel(businessForm.priority_level),
      active: businessForm.active,
      account_executive_id: businessForm.account_executive_id ? Number(businessForm.account_executive_id) : null,
    };
  };

  const handleCreateBusiness = async () => {
    setError("");
    setMessage("");
    const payload = buildBusinessPayload();
    if (!payload) return;
    const { res, data } = await fetchJsonSafe(`${B2B_API_BASE}/businesses`, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      setError(formatApiError(data?.detail, "Failed to create business"));
      return;
    }
    resetBusinessForm();
    setMessage(`Business created: ${data.name}`);
    await Promise.all([loadBusinesses(), loadAnalyticsBusinesses()]);
  };

  const handleUpdateBusiness = async () => {
    if (!selectedBusiness) return;
    setError("");
    setMessage("");
    const payload = buildBusinessPayload();
    if (!payload) return;
    const { res, data } = await fetchJsonSafe(`${B2B_API_BASE}/businesses/${selectedBusiness.id}`, {
      method: "PUT",
      headers,
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      setError(formatApiError(data?.detail, "Failed to update business"));
      return;
    }
    setMessage(`Business updated: ${data.name}`);
    resetBusinessForm();
    await Promise.all([loadBusinesses(), loadAnalyticsBusinesses()]);
  };

  const handleReactivateBusiness = async (business) => {
    setError("");
    setMessage("");
    const { res, data } = await fetchJsonSafe(`${B2B_API_BASE}/businesses/${business.id}`, {
      method: "PUT",
      headers,
      body: JSON.stringify({ active: true }),
    });
    if (!res.ok) {
      setError(formatApiError(data?.detail, "Failed to reactivate business"));
      return;
    }
    setMessage(`Business reactivated: ${data.name}`);
    await loadBusinesses();
  };

  // Retire / delete go through a confirmation dialog (see <ActionDialog> at the bottom of the page).
  const handleRetireBusiness = (business) => {
    setBusinessDialog({ mode: "retire", business, summary: null, busy: false, error: "" });
  };

  const handleDeleteBusiness = async (business) => {
    setBusinessDialog({ mode: "delete", business, summary: null, busy: true, error: "" });
    const { res, data } = await fetchJsonSafe(`${B2B_API_BASE}/businesses/${business.id}/deletion-summary`, { headers });
    setBusinessDialog((current) => {
      if (!current || current.business.id !== business.id) return current;
      if (!res.ok) return { ...current, busy: false, error: formatApiError(data?.detail, "Could not load what would be deleted.") };
      return { ...current, summary: data, busy: false };
    });
  };

  const submitBusinessDialog = async () => {
    const dialog = businessDialog;
    if (!dialog) return;
    const { business, mode } = dialog;
    setBusinessDialog({ ...dialog, busy: true, error: "" });
    const { res, data } = mode === "retire"
      ? await fetchJsonSafe(`${B2B_API_BASE}/businesses/${business.id}/retire`, { method: "PUT", headers })
      : await fetchJsonSafe(`${B2B_API_BASE}/businesses/${business.id}`, { method: "DELETE", headers });
    if (!res.ok) {
      setBusinessDialog({ ...dialog, busy: false, error: formatApiError(data?.detail, `Failed to ${mode} business`) });
      return;
    }
    setBusinessDialog(null);
    if (mode === "retire") {
      setMessage(`Business retired: ${business.name}`);
      await loadBusinesses();
    } else {
      setBusinesses((prev) => prev.filter((item) => item.id !== business.id));
      setMessage(`Business deleted: ${business.name}`);
    }
    await loadAnalyticsBusinesses();
  };

  const loadBusinesses = async () => {
    if (!isB2BPlatform) {
      setBusinesses([]);
      return;
    }
    try {
      const { res, data } = await fetchJsonSafe(`${B2B_API_BASE}/public/businesses`, { headers });
      if (!res.ok) {
        setError(data?.detail || "Failed to load businesses");
        return;
      }
      setBusinesses(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message || "Failed to load businesses");
    }
  };

  useEffect(() => {
     loadBusinesses();
   }, [isB2BPlatform, fetchJsonSafe]);

  // Load the analytics filter list: only businesses with an Approved survey.
  const loadAnalyticsBusinesses = async () => {
    if (!isB2BPlatform) {
      setAnalyticsBusinesses([]);
      return;
    }
    try {
      const { res, data } = await fetchJsonSafe(
        `${B2B_API_BASE}/public/businesses?with_approved_surveys=true`,
        { headers }
      );
      if (!res.ok) return;
      setAnalyticsBusinesses(Array.isArray(data) ? data : []);
    } catch {
      // Non-fatal: the analytics filter simply shows nothing selectable.
    }
  };

  useEffect(() => {
    loadAnalyticsBusinesses();
  }, [isB2BPlatform, fetchJsonSafe]);

  useEffect(() => {
    try {
      sessionStorage.setItem(ANALYTICS_BUSINESS_FILTER_KEY, JSON.stringify(selectedAnalyticsBusinessIds));
    } catch {
      // storage unavailable: the filter simply will not persist
    }
  }, [selectedAnalyticsBusinessIds]);

  useEffect(() => {
    try {
      sessionStorage.setItem(ANALYTICS_DATE_RANGE_KEY, JSON.stringify(analyticsDateRange));
    } catch {
      // storage unavailable: the date range simply will not persist
    }
  }, [analyticsDateRange]);

  // Drop saved selections for businesses that no longer qualify (deleted/retired/no approved surveys).
  useEffect(() => {
    if (!isB2BPlatform || analyticsBusinesses.length === 0) return;
    setSelectedAnalyticsBusinessIds((current) => {
      const valid = new Set(analyticsBusinesses.map((business) => business.id));
      const next = current.filter((id) => valid.has(id));
      return next.length === current.length ? current : next;
    });
  }, [analyticsBusinesses, isB2BPlatform]);

  const resetExecutiveForm = () => {
    setSelectedExecutive(null);
    setExecutiveForm({ name: "", email: "" });
  };

  const saveExecutive = async () => {
    if (!isB2BPlatform) return;
    if (!executiveForm.name.trim() || !executiveForm.email.trim()) {
      setError("Account executive name and email are required.");
      return;
    }
    const isEdit = Boolean(selectedExecutive?.id && selectedExecutive.id !== "new");
    const url = isEdit ? `${API_BASE}/account-executives/${selectedExecutive.id}` : `${API_BASE}/account-executives`;
    const method = isEdit ? "PUT" : "POST";
    const { res, data } = await fetchJsonSafe(url, {
      method,
      headers,
      body: JSON.stringify({ name: executiveForm.name.trim(), email: executiveForm.email.trim() }),
    });
    if (!res.ok) {
      setError(formatApiError(data?.detail, `Failed to ${isEdit ? "update" : "create"} account executive`));
      return;
    }
    setMessage(`Account executive ${isEdit ? "updated" : "created"}.`);
    resetExecutiveForm();
    await loadRepresentatives();
  };

  const editExecutive = (executive) => {
    setSelectedExecutive(executive);
    setExecutiveForm({ name: executive.name || "", email: executive.email || "" });
  };

  const deleteExecutive = (executive) => {
    askConfirm({
      title: `Delete "${executive.name}"?`,
      description: <p>This removes the account executive from the list. This cannot be undone.</p>,
      label: "Delete executive",
      variant: "destructive",
      run: () => runDeleteExecutive(executive),
    });
  };

  const runDeleteExecutive = async (executive) => {
    const { res, data } = await fetchJsonSafe(`${API_BASE}/account-executives/${executive.id}`, { method: "DELETE", headers });
    if (!res.ok) {
      setError(formatApiError(data?.detail, "Failed to delete account executive"));
      return;
    }
    setMessage(`Account executive deleted: ${executive.name}`);
    setRepresentatives((prev) => prev.filter((item) => item.id !== executive.id));
    if (selectedExecutive?.id === executive.id) resetExecutiveForm();
  };

  const createMysteryLocation = async () => {
    const name = newMysteryLocation.trim();
    if (!name) {
      setError("Location name is required");
      return;
    }
    pushToast("info", "Adding location...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/locations`, {
      method: "POST",
      headers,
      body: JSON.stringify({ name }),
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to create location");
      return;
    }
    setNewMysteryLocation("");
    setMessage(`Location added: ${data?.name}`);
    await loadMysteryLocations();
  };

  const deactivateMysteryLocation = async (locationId) => {
    pushToast("info", "Archiving location...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/locations/${locationId}`, { method: "DELETE", headers }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to deactivate location");
      return;
    }
    setMessage(`Location archived: ${data?.name}`);
    await loadMysteryLocations();
  };

  const reactivateMysteryLocation = async (locationId) => {
    pushToast("info", "Reactivating location...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/locations/${locationId}`, {
      method: "PUT",
      headers,
      body: JSON.stringify({ active: true }),
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to reactivate location");
      return;
    }
    setMessage(`Location reactivated: ${data?.name}`);
    await loadMysteryLocations();
  };

  const deleteMysteryLocation = (locationItem) => {
    askConfirm({
      title: `Delete "${locationItem.name}"?`,
      description: <p>This permanently deletes the location. This cannot be undone.</p>,
      label: "Delete location",
      variant: "destructive",
      run: () => runDeleteMysteryLocation(locationItem),
    });
  };

  const runDeleteMysteryLocation = async (locationItem) => {
    pushToast("info", "Deleting location...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/locations/${locationItem.id}/purge`, { method: "DELETE", headers }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to delete location");
      return;
    }
    setMessage(`Location deleted: ${data?.name}`);
    await loadMysteryLocations();
  };

  const inviteMysteryUser = async (expiresInMinutes = 30) => {
    const email = newMysteryUserEmail.trim();
    const fullName = newMysteryUserName.trim();
    if (!email || !fullName) {
      setError("Email and full name are required to add a user");
      return;
    }
    pushToast("info", "Adding user...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-admin/users`, {
      method: "POST",
      headers,
      body: JSON.stringify({ email, full_name: fullName, expires_in_minutes: expiresInMinutes }),
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to add user");
      return;
    }
    setNewMysteryUserEmail("");
    setNewMysteryUserName("");
    setMysteryEnrollmentLink(data);
    setMessage(`User added: ${data?.email}. An enrollment link was created below — copy it or email it to them.`);
    await loadMysteryUsers();
  };

  const reissueMysteryUserLink = async (userItem, expiresInMinutes = 30) => {
    pushToast("info", "Creating enrollment link...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-admin/users/${userItem.id}/reissue-enrollment`, {
      method: "POST",
      headers,
      body: JSON.stringify({ expires_in_minutes: expiresInMinutes }),
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to generate enrollment link");
      return;
    }
    setMysteryEnrollmentLink(data);
    setMessage(`New enrollment link created for ${data?.email}. Any earlier unused link no longer works.`);
    await loadMysteryUsers();
  };

  const emailMysteryUserLink = async (userItem, expiresInMinutes = 30) => {
    pushToast("info", "Sending enrollment email...", 2000);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-admin/users/${userItem.id}/email-enrollment`, {
      method: "POST",
      headers,
      body: JSON.stringify({ expires_in_minutes: expiresInMinutes }),
    }, 45000);
    if (!res.ok) {
      setError(data?.detail || "Failed to send enrollment email");
      return;
    }
    setMessage(`New enrollment link emailed to ${data?.email}. It is valid until ${data?.expires_at ? new Date(data.expires_at).toLocaleString() : "its expiry time"}.`);
    await loadMysteryUsers();
  };

  const suspendMysteryUser = (userItem) => {
    askConfirm({
      title: `Suspend "${userItem.email}"?`,
      description: <p>Their active sessions are revoked straight away. You can reactivate the user later.</p>,
      label: "Suspend user",
      variant: "destructive",
      run: () => runSuspendMysteryUser(userItem),
    });
  };

  const runSuspendMysteryUser = async (userItem) => {
    pushToast("info", "Suspending user...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-admin/users/${userItem.id}/suspend`, {
      method: "POST",
      headers,
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to suspend user");
      return;
    }
    setMessage(`User suspended: ${userItem.email}`);
    await loadMysteryUsers();
  };

  const reactivateMysteryUser = async (userItem) => {
    pushToast("info", "Reactivating user...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-admin/users/${userItem.id}/reactivate`, {
      method: "POST",
      headers,
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to reactivate user");
      return;
    }
    setMessage(`User reactivated: ${userItem.email}`);
    await loadMysteryUsers();
  };

  const createMysteryPurpose = async () => {
    const name = newMysteryPurpose.trim();
    if (!name) {
      setError("Purpose name is required");
      return;
    }
    pushToast("info", "Adding purpose...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/purposes`, {
      method: "POST",
      headers,
      body: JSON.stringify({ name }),
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to create purpose");
      return;
    }
    setNewMysteryPurpose("");
    setMessage(`Purpose added: ${data?.name}`);
    await loadMysteryPurposes();
  };

  const deactivateMysteryPurpose = async (purposeId) => {
    pushToast("info", "Archiving purpose...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/purposes/${purposeId}`, { method: "DELETE", headers }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to deactivate purpose");
      return;
    }
    setMessage(`Purpose archived: ${data?.name}`);
    await loadMysteryPurposes();
  };

  const reactivateMysteryPurpose = async (purposeId) => {
    pushToast("info", "Reactivating purpose...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/purposes/${purposeId}`, {
      method: "PUT",
      headers,
      body: JSON.stringify({ active: true }),
    }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to reactivate purpose");
      return;
    }
    setMessage(`Purpose reactivated: ${data?.name}`);
    await loadMysteryPurposes();
  };

  const deleteMysteryPurpose = (purposeItem) => {
    askConfirm({
      title: `Delete "${purposeItem.name}"?`,
      description: <p>This permanently deletes the purpose. This cannot be undone.</p>,
      label: "Delete purpose",
      variant: "destructive",
      run: () => runDeleteMysteryPurpose(purposeItem),
    });
  };

  const runDeleteMysteryPurpose = async (purposeItem) => {
    pushToast("info", "Deleting purpose...", 1500);
    const { res, data } = await fetchJsonSafe(`${API_BASE}/mystery-shopper/purposes/${purposeItem.id}/purge`, { method: "DELETE", headers }, 30000);
    if (!res.ok) {
      setError(data?.detail || "Failed to delete purpose");
      return;
    }
    setMessage(`Purpose deleted: ${data?.name}`);
    await loadMysteryPurposes();
  };

  const seedMysteryLegacyData = async () => {
    setMysteryLegacySeeding(true);
    pushToast("info", "Seeding legacy location data...", 1700);
    const res = await fetch(`${API_BASE}/mystery-shopper/seed-legacy`, { method: "POST", headers });
    const data = await readJsonSafe(res);
    if (!res.ok) {
      setError(data.detail || "Failed to seed old data");
      setMysteryLegacySeeding(false);
      return;
    }
    setMessage(`Legacy seed completed. Locations: ${data.seeded_location_count || 0}, purposes: ${data.seeded_purpose_count || 0}`);
    await Promise.all([loadMysteryLocations(), loadMysteryPurposes()]);
    setMysteryLegacySeeding(false);
  };

  // Seeding writes rows, so it asks first and says exactly what it adds.
  const requestSeedMysteryLegacyData = () => {
    askConfirm({
      title: "Add locations and purposes from past visits?",
      description: (
        <>
          <p>This adds, only where they do not exist yet:</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>a location for each business that already has Mystery Shopper visits (named after the business location);</li>
            <li>a purpose option for each purpose of visit used in past Mystery Shopper assessments.</li>
          </ul>
          <p>Nothing is changed or removed, and running it again adds nothing that is already there.</p>
        </>
      ),
      label: "Add them",
      run: seedMysteryLegacyData,
    });
  };

  const toggleAnalyticsBusiness = (businessId) => {
    setSelectedAnalyticsBusinessIds((prev) => {
      if (prev.includes(businessId)) {
        return prev.filter((id) => id !== businessId);
      }
      return [...prev, businessId];
    });
  };

  const toggleAnalyticsLocation = (locationId) => {
    setSelectedAnalyticsLocationIds((prev) => {
      if (prev.includes(locationId)) {
        return prev.filter((id) => id !== locationId);
      }
      return [...prev, locationId];
    });
  };

  return (
    <PageContainer>
      <Toaster position="top-right" richColors closeButton />
      {/* Error display */}
      {/* The page title and help line live in the sticky <Header>; repeating them here doubled every heading. */}
      {errorText && (
        <div role="alert" className="mb-6 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">
          {errorText}
        </div>
      )}

      {location.pathname === "/" ? (
        isInstallationPlatform ? (
          <InstallationAnalyticsView
            analytics={installationAnalytics}
            loading={installationAnalyticsLoading}
            onRefresh={loadInstallationAnalytics}
          />
        ) : (
        <>
          <DateRangeFilter className="mb-6" from={analyticsDateRange.from} to={analyticsDateRange.to} invalid={analyticsDateRangeInvalid} onChange={setAnalyticsDateRange} />

          {isB2BPlatform ? (
            <Disclosure
              className="mb-6"
              summary="Filter by business"
              meta={selectedAnalyticsBusinessIds.length === 0 ? "Showing all businesses" : `${selectedAnalyticsBusinessIds.length} selected`}
              defaultOpen={selectedAnalyticsBusinessIds.length > 0}
            >
              <div className="space-y-4">
                <Input
                  aria-label="Search businesses"
                  placeholder="Search businesses by name or location"
                  value={analyticsBusinessSearch}
                  onChange={(event) => setAnalyticsBusinessSearch(event.target.value)}
                />
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setSelectedAnalyticsBusinessIds([])}
                    disabled={selectedAnalyticsBusinessIds.length === 0}
                    title="Clear the selected businesses and return to the full business overview"
                  >
                    Clear Business Selection
                  </Button>
                  <span className="text-muted-foreground">
                    {selectedAnalyticsBusinessIds.length === 0
                      ? "Showing all businesses"
                      : `Showing ${selectedAnalyticsBusinessIds.length} selected business${selectedAnalyticsBusinessIds.length === 1 ? "" : "es"}`}
                  </span>
                </div>
                <div className="max-h-52 space-y-2 overflow-y-auto rounded-md border p-3">
                  {filteredAnalyticsBusinesses.length === 0 ? (
                    <p className="text-sm text-muted-foreground">
                      {analyticsBusinessSearch.trim()
                        ? "No businesses match this search."
                        : "No businesses with approved surveys yet."}
                    </p>
                  ) : (
                    filteredAnalyticsBusinesses.map((business) => {
                      const checked = selectedAnalyticsBusinessIds.includes(business.id);
                      return (
                        <label key={business.id} className="flex min-h-10 cursor-pointer items-center justify-between gap-3 rounded px-2 hover:bg-muted">
                          <span className="text-sm">{business.name}</span>
                          <input
                            type="checkbox"
                            className="h-5 w-5 shrink-0"
                            checked={checked}
                            onChange={() => toggleAnalyticsBusiness(business.id)}
                          />
                        </label>
                      );
                    })
                  )}
                </div>
              </div>
            </Disclosure>
          ) : null}

          {isMysteryShopperPlatform ? (
            <Disclosure
              className="mb-6"
              summary="Filter by location"
              meta={selectedAnalyticsLocationIds.length === 0 ? "Showing all locations" : `${selectedAnalyticsLocationIds.length} selected`}
              defaultOpen={selectedAnalyticsLocationIds.length > 0}
            >
              <div className="space-y-4">
                <Input
                  aria-label="Search locations"
                  placeholder="Search locations"
                  value={analyticsLocationSearch}
                  onChange={(event) => setAnalyticsLocationSearch(event.target.value)}
                />
                <div className="max-h-52 space-y-2 overflow-y-auto rounded-md border p-3">
                  {filteredAnalyticsLocations.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No locations match this search.</p>
                  ) : (
                    filteredAnalyticsLocations.map((locationItem) => {
                      const checked = selectedAnalyticsLocationIds.includes(locationItem.id);
                      return (
                        <label key={locationItem.id} className="flex min-h-10 cursor-pointer items-center justify-between gap-3 rounded px-2 hover:bg-muted">
                          <span className="text-sm">{locationItem.name}</span>
                          <input type="checkbox" className="h-5 w-5 shrink-0" checked={checked} onChange={() => toggleAnalyticsLocation(locationItem.id)} />
                        </label>
                      );
                    })
                  )}
                </div>
              </div>
            </Disclosure>
          ) : null}

          {analyticsLoading ? (
            <div className="mb-8 rounded-lg border bg-card p-6 text-sm text-muted-foreground" role="status">Loading {activePlatform} analytics...</div>
          ) : analyticsError ? (
            <div className="mb-8 rounded-lg border p-6 text-sm text-destructive" role="alert">Analytics unavailable: {analyticsError}</div>
          ) : !analytics ? (
            <div className="mb-8 rounded-lg border p-6 text-sm text-muted-foreground">Analytics are unavailable.</div>
          ) : (
          <div className="mb-8 grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
            {analyticsCards.map((card) => {
              const grade = getTrafficLightMetric(card.metric, card.numericValue ?? card.value);
              return (
              <Card key={card.title} className={cn(card.metric ? grade.card : "")}>
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-3">
                    <CardDescription>{card.title}</CardDescription>
                    {card.metric ? <span className={cn("inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium", grade.badge)}>{grade.label}</span> : null}
                  </div>
                  <CardTitle className={cn("text-3xl", card.metric ? grade.value : "")}>{card.value}</CardTitle>
                  {card.unit ? <p className="text-xs text-muted-foreground">{card.unit}</p> : null}
                </CardHeader>
              </Card>
            );})}
          </div>
          )}

          <div className="grid grid-cols-1 gap-6">
            <Card className="min-w-0">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  Category Breakdown
                  <InfoHint text="Click a category to open the list of questions behind that score. This helps you understand why the number is high or low." />
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {categoryBreakdownData.map((item) => (
                  <div key={item.category} className="rounded-md bg-muted/60 p-2">
                    <Button
                      type="button"
                      variant="ghost"
                      className="h-auto w-full justify-between gap-2 px-2 py-1 text-left"
                      onClick={() => setExpandedCategory((prev) => (prev === item.category ? "" : item.category))}
                    >
                      <span className="text-sm font-medium">{item.category}</span>
                      <span className="inline-flex items-center gap-2">
                        <Badge>{Number(item.average_score || 0).toFixed(2)}</Badge>
                        {expandedCategory === item.category ? <ChevronUp className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
                      </span>
                    </Button>
                    {expandedCategory === item.category ? (
                      <div className="mt-2 rounded-md border bg-background p-2 text-sm">
                        {(categoryQuestions[item.category] || []).length === 0 ? (
                          <p className="text-muted-foreground">No score questions found for this category.</p>
                        ) : (
                          <ul className="space-y-1">
                            {(categoryQuestions[item.category] || []).map((question) => (
                              <li key={`${item.category}-${question.id}`} className="text-muted-foreground">
                                Q{question.display_number ?? question.question_number ?? question.id}: {question.question_text}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ) : null}
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          {/* B2B NPS and percentage CSAT use a separate metric contract. */}
          {isB2BPlatform ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 mt-6">
            {/* NPS Card */}
            <Card className="min-w-0 lg:col-span-6">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  NPS Survey
                  <InfoHint text="NPS tells you how likely customers are to recommend us. We group answers into Promoters (9-10), Passives (7-8), and Detractors (0-6). The final NPS number is Promoters% minus Detractors%. Higher is better." />
                </CardTitle>
                <CardDescription>
                  Based on {analytics?.nps?.total_responses ?? 0} completed responses.
                </CardDescription>
                <ChartScope text={chartScope} />
              </CardHeader>
              <CardContent>
                <div className="flex flex-col items-center">
                  <div className={cn("mb-4 text-6xl font-bold", getTrafficLightMetric("b2b_nps", analytics?.nps?.nps).value)}>
                    {analytics?.nps?.nps ?? "--"}
                  </div>
                  
                  <div className="min-w-0 w-full h-64">
                    {npsPieData.length > 0 ? (
                    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                      <PieChart>
                        <Pie
                          data={npsPieData}
                          cx="50%"
                          cy="50%"
                          innerRadius={60}
                          outerRadius={80}
                          paddingAngle={2}
                          dataKey="value"
                        >
                          {npsPieData.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(value) => [value, "Count"]} />
                      </PieChart>
                    </ResponsiveContainer>
                    ) : (
                      <div className="flex items-center justify-center h-full text-sm text-muted-foreground">No NPS data</div>
                    )}
                  </div>

                  <div className="mt-4 grid w-full grid-cols-1 gap-2 sm:grid-cols-3">
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.promoters }}></div>
                      <span className="text-sm">Promoters: {npsBreakdown.promoters} ({npsBreakdown.promotersPct}%)</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.passives }}></div>
                      <span className="text-sm">Passives: {npsBreakdown.passives} ({npsBreakdown.passivesPct}%)</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.detractors }}></div>
                      <span className="text-sm">Detractors: {npsBreakdown.detractors} ({npsBreakdown.detractorsPct}%)</span>
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* CSAT Card */}
            <Card className="min-w-0 lg:col-span-6">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  Customer Satisfaction
                  <InfoHint text="CSAT shows the percentage of customers who gave a positive satisfaction rating. We count scores of 8, 9, and 10, then divide by all answers to the satisfaction question. Higher means customers are happier." />
                </CardTitle>
                <CardDescription>
                  Based on {analytics?.customer_satisfaction?.response_count ?? 0} answers to the satisfaction question.
                </CardDescription>
                <ChartScope text={chartScope} />
              </CardHeader>
              <CardContent>
                <div className="flex flex-col items-center">
                  <div className={cn("mb-4 text-6xl font-bold", getTrafficLightMetric("b2b_csat", analytics?.customer_satisfaction?.csat_score).value)}>
                    {analytics?.customer_satisfaction?.csat_score != null ? `${analytics.customer_satisfaction.csat_score.toFixed?.(1) ?? analytics.customer_satisfaction.csat_score}%` : "--"}
                  </div>
                  
                  <div className="min-w-0 w-full h-64">
                    {csatPieData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                      <PieChart>
                        <Pie
                          data={csatPieData}
                          cx="50%"
                          cy="50%"
                          innerRadius={60}
                          outerRadius={80}
                          paddingAngle={2}
                          dataKey="value"
                        >
                          {csatPieData.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(value) => [value, "Count"]} />
                      </PieChart>
                    </ResponsiveContainer>
                    ) : (
                      <div className="flex items-center justify-center h-full text-sm text-muted-foreground">No satisfaction data</div>
                    )}
                  </div>

                  <div className="mt-4 grid w-full grid-cols-1 gap-2 sm:grid-cols-2">
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.very_satisfied }}></div>
                      <span className="text-xs">Very Satisfied (9-10): {analytics?.customer_satisfaction?.score_distribution?.very_satisfied ?? 0}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.satisfied }}></div>
                      <span className="text-xs">Satisfied (8): {analytics?.customer_satisfaction?.score_distribution?.satisfied ?? 0}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.neutral }}></div>
                      <span className="text-xs">Neutral (5-7): {analytics?.customer_satisfaction?.score_distribution?.neutral ?? 0}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.dissatisfied }}></div>
                      <span className="text-xs">Dissatisfied (3-4): {analytics?.customer_satisfaction?.score_distribution?.dissatisfied ?? 0}</span>
                    </div>
                    <div className="flex items-center gap-2 col-span-2">
                      <div className="w-3 h-3 rounded-full" style={{ backgroundColor: COLORS.very_dissatisfied }}></div>
                      <span className="text-xs">Very Dissatisfied (0-2): {analytics?.customer_satisfaction?.score_distribution?.very_dissatisfied ?? 0}</span>
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
          ) : null}

          {isB2BPlatform ? (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 mt-6">
              <Card className={cn("min-w-0", getTrafficLightMetric("b2b_relationship", analytics?.relationship_score?.score).card)}>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    Overall Relationship Score
                    <InfoHint text="This score combines key relationship questions into one number from 0 to 100. A higher score means customers feel the relationship is strong and healthy." />
                  </CardTitle>
                  <CardDescription>A simple 0-100 score that summarizes relationship quality from key relationship questions. Higher means a stronger relationship.</CardDescription>
                  <ChartScope text={chartScope} />
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className={cn("text-4xl font-semibold", getTrafficLightMetric("b2b_relationship", analytics?.relationship_score?.score).value)}>{analytics?.relationship_score?.score?.toFixed?.(1) ?? "--"}</div>
                  <div className="min-w-0 h-48">
                    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                      <BarChart data={relationshipGraphData} margin={{ top: 8, right: 8, left: 8, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="label" />
                        <YAxis width={64} domain={[0, 100]} label={axisTitle("Score (0-100)")} />
                        <Tooltip formatter={(value) => [`${Number(value).toFixed(1)} / 100`, "Score"]} />
                        <Bar dataKey="score" radius={[6, 6, 0, 0]} fill={CHART_SERIES[0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                    <div className="rounded bg-muted p-3">
                      <p className="text-muted-foreground">Average Score</p>
                      <p className="font-medium">{analytics?.relationship_score?.avg_score?.toFixed?.(2) ?? "0.00"}</p>
                    </div>
                    <div className="rounded bg-muted p-3">
                      <p className="text-muted-foreground">Questions Answered</p>
                      <p className="font-medium">{analytics?.relationship_score?.questions_answered ?? 0}</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
              <Card className={cn("min-w-0", getTrafficLightMetric("b2b_competitive_exposure", analytics?.competitive_exposure?.exposure_rate).card)}>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    Competitive Exposure
                    <InfoHint text="This shows how many customers also buy similar services from other providers. If this is high, there is more risk of losing business and we should follow up." />
                  </CardTitle>
                  <CardDescription>Shows how many customers also use competitor services. Lower is better for retention.</CardDescription>
                  <ChartScope text={chartScope} />
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className={cn("text-4xl font-semibold", getTrafficLightMetric("b2b_competitive_exposure", analytics?.competitive_exposure?.exposure_rate).value)}>{analytics?.competitive_exposure?.exposure_rate?.toFixed?.(1) ?? "0.0"}%</div>
                  <div className="min-w-0 h-48">
                    <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                      <BarChart data={competitorGraphData} margin={{ top: 8, right: 8, left: 8, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="label" />
                        <YAxis width={64} allowDecimals={false} domain={[0, "dataMax"]} label={axisTitle("Accounts")} />
                        <Tooltip formatter={(value) => [Number(value), "Accounts"]} />
                        <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                          <Cell fill={CHART_SERIES[3]} />
                          <Cell fill={CHART_SERIES[0]} />
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                    <div className="rounded bg-muted p-3">
                      <p className="text-muted-foreground">Using Competitors</p>
                      <p className="font-medium">{analytics?.competitive_exposure?.accounts_using_competitors ?? 0}</p>
                    </div>
                    <div className="rounded bg-muted p-3">
                      <p className="text-muted-foreground">Total Accounts</p>
                      <p className="font-medium">{analytics?.competitive_exposure?.total_accounts ?? 0}</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : null}

          {isB2BPlatform ? (
            <Card className="mt-6">
              <CardHeader>
                <CardTitle>Yes/No Question Results</CardTitle>
                <CardDescription>{yesNoQuestionCards.some((item) => item.number) ? `Shows how people answered Yes or No for ${describeQuestionNumbers(yesNoQuestionCards.map((item) => item.number))}.` : "Shows how people answered the Yes/No questions."}</CardDescription>
                <ChartScope text={chartScope} />
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                  {yesNoQuestionCards.map((item) => (
                      <div key={item.key} className="min-w-0 rounded-lg border bg-muted/30 p-4">
                      <p className="text-sm font-semibold">{item.label}</p>
                      <p className="mt-1 text-sm text-muted-foreground">{item.question_text}</p>
                       <div className="min-w-0 mt-3 h-56">
                        <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                          <PieChart>
                            <Pie
                              data={item.chart_data}
                              cx="50%"
                              cy="50%"
                              innerRadius={48}
                              outerRadius={74}
                              paddingAngle={2}
                              dataKey="value"
                            >
                              {item.chart_data.map((entry) => (
                                <Cell key={`${item.key}-${entry.name}`} fill={entry.color} />
                              ))}
                            </Pie>
                            <Tooltip formatter={(value) => [value, "Count"]} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                      <div className="mt-2 grid grid-cols-1 gap-1 text-xs sm:grid-cols-2">
                        <p className="text-muted-foreground">Yes: {item.yes_count} ({item.yes_percent.toFixed(1)}%)</p>
                        <p className="text-muted-foreground">No: {item.no_count} ({item.no_percent.toFixed(1)}%)</p>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ) : null}

          {isMysteryShopperPlatform ? (
            <MysteryAnalyticsSummarySection loading={analyticsLoading || questionsLoading} error={analyticsError} mysteryAnalyticsSummary={mysteryAnalyticsSummary} analytics={analytics} questionAverages={questionAverages} yesNoAnalytics={yesNoQuestionAnalytics} />
          ) : null}
        </>
        )
      ) : null}

      {location.pathname === "/trends" ? (
        isInstallationPlatform ? (
          <div className="space-y-6">
            <Card className="min-w-0">
              <CardHeader>
                <CardTitle>Installation Trends</CardTitle>
                <CardDescription>Track installation performance over time by month, customer type, worker type, and question.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <Input type="month" aria-label="Month" value={installationTrendMonth} onChange={(event) => setInstallationTrendMonth(event.target.value)} />
                  <Select aria-label="Customer type" value={installationTrendCustomerType} onChange={(event) => setInstallationTrendCustomerType(event.target.value)}>
                    <option value="">All customer types</option>
                    <option value="B2B">B2B (Business/Corporate)</option>
                    <option value="B2C">B2C (Residential)</option>
                  </Select>
                  <Select aria-label="Worker type" value={installationTrendWorkerType} onChange={(event) => setInstallationTrendWorkerType(event.target.value)}>
                    <option value="">All worker types</option>
                    <option value="Field Team">Field Team</option>
                    <option value="Contractor">Contractor</option>
                  </Select>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button type="button" variant="outline" onClick={loadInstallationTrends}>{installationTrendsLoading ? "Refreshing..." : "Refresh Trends"}</Button>
                  <Button type="button" variant="ghost" onClick={() => { setInstallationTrendMonth(""); setInstallationTrendCustomerType(""); setInstallationTrendWorkerType(""); }}>Clear Filters</Button>
                </div>
              </CardContent>
            </Card>
            <InstallationTrendsView trends={installationTrends} loading={installationTrendsLoading} />
          </div>
        ) : (
          <div className="space-y-6">
            <DateRangeFilter from={analyticsDateRange.from} to={analyticsDateRange.to} invalid={analyticsDateRangeInvalid} onChange={setAnalyticsDateRange} />
            {isB2BPlatform && selectedAnalyticsBusinessIds.length > 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border bg-muted/40 px-4 py-2 text-sm">
                <span>Filtered to {selectedAnalyticsBusinessIds.length} business{selectedAnalyticsBusinessIds.length === 1 ? "" : "es"} chosen on the Analytics page.</span>
                <Button type="button" variant="outline" size="sm" onClick={() => setSelectedAnalyticsBusinessIds([])}>Show all businesses</Button>
              </div>
            ) : null}
            <Card>
              <CardHeader>
                <CardTitle>Trend Explorer</CardTitle>
                <CardDescription>Shows how the selected score changes over time so you can spot improvements or declines.</CardDescription>
                <ChartScope text={chartScope} />
              </CardHeader>
              <CardContent className="space-y-3">
                <Select aria-label="Question" value={selectedQuestionId} onChange={(event) => setSelectedQuestionId(event.target.value)}>
                  {questionAverages.length === 0 ? <option value="">No questions available</option> : null}
                  {questionAverages.map((question) => (
                    <option key={question.question_id} value={String(question.question_id)}>{question.question_text}</option>
                  ))}
                </Select>
                <div className="min-w-0 h-[420px]">
                  {trendLoading ? (
                    <div className="flex h-full items-center justify-center text-sm text-muted-foreground" role="status">Loading trend data...</div>
                  ) : trendError ? (
                  <div className="flex h-full items-center justify-center text-sm text-destructive" role="alert">Trend unavailable: {trendError}</div>
                ) : !selectedQuestionScale ? (
                    <div className="flex h-full items-center justify-center px-4 text-center text-sm text-muted-foreground">This question has no declared score scale, so a score trend cannot be drawn.</div>
                  ) : trendData.length === 0 ? (
                    <div className="flex h-full items-center justify-center px-4 text-center text-sm text-muted-foreground">No approved ratings are available for this question and filter selection.</div>
                  ) : (
                  <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                    <LineChart data={trendData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="period" />
                      <YAxis width={64} domain={[selectedQuestionScale.min, selectedQuestionScale.max]} label={axisTitle(`Average rating (${selectedQuestionScale.min}-${selectedQuestionScale.max})`)} />
                      <Tooltip formatter={(value) => [`${Number(value).toFixed(2)} / ${selectedQuestionScale.max}`, "Average rating"]} />
                      <Line type="monotone" dataKey="average" stroke="hsl(var(--primary))" strokeWidth={2.5} />
                    </LineChart>
                  </ResponsiveContainer>
                  )}
                </div>
              </CardContent>
            </Card>

            {isB2BPlatform ? (
              <Card className="min-w-0">
                <CardHeader>
                  <CardTitle>Account Executive Yes/No Performance</CardTitle>
                  <CardDescription>{accountExecutiveYesNoQuestions.length ? `Shows the percentage of "Yes" answers for ${describeQuestionNumbers(accountExecutiveYesNoQuestions)}` : 'Shows the percentage of "Yes" answers'} grouped by the account executive captured on each approved survey.</CardDescription>
                  <ChartScope text={chartScope} />
                </CardHeader>
                <CardContent>
                  <div className="min-w-0 h-[420px]">
                    {accountExecutiveYesNoLoading ? (
                      <div className="flex h-full items-center justify-center text-sm text-muted-foreground" role="status">Loading account executive results...</div>
                    ) : accountExecutiveYesNoError ? (
                      <div className="flex h-full items-center justify-center px-4 text-center text-sm text-destructive" role="alert">Account executive results unavailable: {accountExecutiveYesNoError}</div>
                    ) : accountExecutiveYesNoChartData.length > 0 ? (
                      <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={1}>
                        <BarChart data={accountExecutiveYesNoChartData} margin={{ top: 8, right: 8, left: 8, bottom: 24 }}>
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="accountExecutive" interval={0} angle={-20} textAnchor="end" height={80} />
                          <YAxis width={64} domain={[0, 100]} tickFormatter={(value) => `${value}%`} label={axisTitle("Yes answers (%)")} />
                          <Tooltip formatter={(value) => [`${Number(value).toFixed(1)}%`, "Yes Rate"]} />
                          <Legend />
                          {accountExecutiveYesNoQuestions.map((n, index) => (
                            <Bar key={n} dataKey={`q${n}YesPercent`} fill={CHART_SERIES[index % CHART_SERIES.length]} name={`Q${n} Yes %`} radius={[4, 4, 0, 0]} />
                          ))}
                        </BarChart>
                      </ResponsiveContainer>
                    ) : (
                      <div className="flex h-full items-center justify-center px-4 text-center text-sm text-muted-foreground">No account executive results yet. This chart uses approved surveys that have an account executive name recorded.</div>
                    )}
                  </div>
                </CardContent>
              </Card>
            ) : null}
          </div>
        )
      ) : null}

      {location.pathname === "/review" ? (
        isMysteryShopperPlatform ? (
          <MysteryReviewQueueSection
            pendingVisits={pendingVisits}
            loading={pendingVisitsLoading}
            loadingVisitId={reviewActionLoadingVisitId}
            onView={loadSurveyVisitDetails}
            onApprove={(visit) => openReviewDialog(visit, "approve")}
            onReject={(visit) => openReviewDialog(visit, "reject")}
          />
        ) : (
          <Card>
            <CardHeader>
              <CardTitle className="text-xl font-semibold tracking-tight">Review Queue</CardTitle>
              <CardDescription className="text-sm">These submitted visits are waiting for manager review. Approve each one, send it back with Needs Changes, or reject it.</CardDescription>
            </CardHeader>
            <CardContent>
              {pendingVisitsLoading ? (
                <p className="py-8 text-center text-sm text-muted-foreground" role="status">Loading B2B visits awaiting review...</p>
              ) : (
              <ReviewQueueDataTable
                data={pendingVisits}
                isMysteryShopperPlatform={isMysteryShopperPlatform}
                loadingVisitId={reviewActionLoadingVisitId}
                onView={loadSurveyVisitDetails}
                onApprove={(visit) => openReviewDialog(visit, "approve")}
                onReject={(visit) => openReviewDialog(visit, "reject")}
                onNeedsChanges={(visit) => openReviewDialog(visit, "needs-changes")}
              />
              )}
            </CardContent>
          </Card>
        )
      ) : null}

          {location.pathname === "/review" && selectedSurveyVisit ? (
            <SidePanel open title="Visit details" subtitle={selectedSurveyVisit.business_name || selectedSurveyVisit.location_name || ""} onClose={requestCloseSurveyDetails}>
            {isMysteryShopperPlatform ? (
              <MysteryVisitDetailCard
                visit={selectedSurveyVisit}
                responseGroups={surveyResponseCategoryGroups}
                formatSurveyResponseValue={formatSurveyResponseValue}
                formatReadableDateTime={formatReadableDateTime}
                onClose={requestCloseSurveyDetails}
                editable
                canEditResponseAnswer={canEditResponseAnswer}
                canEditResponseActions={canEditResponseActions}
                reviewResponseDrafts={reviewResponseDrafts}
                reviewSavingResponseId={reviewSavingResponseId}
                updateReviewDraft={updateReviewDraft}
                addReviewAction={addReviewAction}
                updateReviewAction={updateReviewAction}
                removeReviewAction={removeReviewAction}
                onSaveResponse={saveReviewResponseEdits}
                actionTimeframeOptions={ACTION_TIMEFRAME_OPTIONS}
                dirtyResponseIds={dirtyResponseIds}
              />
            ) : (
              <Card id="survey-visit-detail">
                <CardHeader>
              <CardTitle className="text-xl font-semibold tracking-tight">Survey Detail - {selectedSurveyVisit.business_name || "Visit"}</CardTitle>
              <CardDescription>
                {selectedSurveyVisit.visit_date || "--"} | {selectedSurveyVisit.status || "--"} | Representative: {selectedSurveyVisit.representative_name || selectedSurveyVisit.representative_id || "--"}
              </CardDescription>
              <CardDescription>
                  Account Executive: {selectedSurveyVisit.account_executive_name || "--"} | Team Members: {(selectedSurveyVisit.team_member_names || []).join(", ") || "--"}
              </CardDescription>
              <CardDescription>
                  Last Edited Before Review: {selectedSurveyVisit.edited_by_name || "--"} {selectedSurveyVisit.edited_at ? `at ${formatReadableDateTime(selectedSurveyVisit.edited_at)}` : ""}
              </CardDescription>
                <CardDescription>
                  Audit Signature: {selectedSurveyVisit.submitted_by_name || "--"} ({selectedSurveyVisit.submitted_by_email || "--"}) {selectedSurveyVisit.submitted_at ? `at ${formatReadableDateTime(selectedSurveyVisit.submitted_at)}` : ""}
                </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {surveyResponseCategoryGroups.length > 0 ? (
                surveyResponseCategoryGroups.map(({ category, responses }) => (
                  <section key={category} aria-label={category}>
                    <div className="flex items-center justify-between border-b pb-2">
                      <h3 className="text-base font-semibold tracking-tight">{category}</h3>
                      <Badge variant="secondary">{responses.length} questions</Badge>
                    </div>
                    <div className="divide-y">
                    {responses.map((response) => {
                      const responseId = String(response.response_id || "");
                      const draft = reviewResponseDrafts[responseId] || { answer_text: response.answer_text || "", verbatim: response.verbatim || "", actions: response.actions || [] };
                      const isSaving = reviewSavingResponseId === responseId;
                      return (
                        <div key={response.response_id || `${response.question_id}-${response.created_at || ""}`} className="space-y-3 py-4">
                          <div>
                            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Q{response.display_number ?? response.question_number ?? response.question_id}</p>
                            <p className="mt-1 text-sm font-semibold leading-snug">{response.question_text || "--"}</p>
                          </div>
                          {canEditResponseAnswer(response) ? (
                            <div>
                              <label htmlFor={`review-answer-${responseId}`} className="mb-1 block text-xs font-semibold uppercase tracking-wide text-muted-foreground">Answer</label>
                              <Textarea id={`review-answer-${responseId}`} value={draft.answer_text} onChange={(event) => updateReviewDraft(responseId, { ...draft, answer_text: event.target.value })} />
                            </div>
                          ) : (
                            <div className="flex items-start gap-3">
                              <span className="shrink-0 text-xs font-semibold uppercase tracking-wide text-muted-foreground pt-0.5">Answer</span>
                              <div className="min-w-0 text-sm"><SurveyResponseDisplay response={response} /></div>
                            </div>
                          )}
                          <div>
                            <label htmlFor={`review-verbatim-${responseId}`} className="mb-1 block text-xs font-semibold uppercase tracking-wide text-muted-foreground">Verbatim / Comments</label>
                            <Textarea id={`review-verbatim-${responseId}`} value={draft.verbatim} onChange={(event) => updateReviewDraft(responseId, { ...draft, verbatim: event.target.value })} />
                          </div>
                          {canEditResponseActions(response) ? (
                            <ReviewActionPoints
                              responseId={responseId}
                              actions={draft.actions}
                              timeframeOptions={ACTION_TIMEFRAME_OPTIONS}
                              onAdd={addReviewAction}
                              onUpdate={updateReviewAction}
                              onRemove={removeReviewAction}
                            />
                          ) : null}
                          <ReviewSaveBar dirty={dirtyResponseIds.includes(responseId)} saving={isSaving} onSave={() => saveReviewResponseEdits(response)} />
                        </div>
                      );
                    })}
                    </div>
                  </section>
                ))
              ) : (
                <p className="text-sm text-muted-foreground">No responses found for this visit.</p>
              )}
              <div>
                <Button type="button" variant="outline" onClick={requestCloseSurveyDetails}>Close Details</Button>
              </div>
            </CardContent>
          </Card>
            )}
            </SidePanel>
      ) : null}

      {location.pathname === "/planned" ? (
        isB2BPlatform ? (
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle>Create Planned Visit</CardTitle>
                <CardDescription>Create a draft visit that surveyors can open and complete. Fields marked <span className="text-destructive" aria-hidden="true">*</span><span className="sr-only">with an asterisk</span> are required.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  <Field label="Business" required>
                    <Select value={plannedForm.business_id} onChange={(event) => handlePlannedBusinessChange(event.target.value)}>
                      <option value="">Select business</option>
                      {businesses.map((business) => (
                        <option key={business.id} value={String(business.id)}>{business.name}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Visit date" required>
                    <Input type="date" value={plannedForm.visit_date} onChange={(event) => setPlannedForm((prev) => ({ ...prev, visit_date: event.target.value }))} />
                  </Field>
                  <Field label="Visit type">
                    <Select value={plannedForm.visit_type} onChange={(event) => setPlannedForm((prev) => ({ ...prev, visit_type: event.target.value }))}>
                      <option value="Planned">Planned</option>
                      <option value="Priority">Priority</option>
                      <option value="Substitution">Substitution</option>
                    </Select>
                  </Field>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <Field label="Account executive" hint="Responsible for this customer. Pick from the directory or type a name.">
                    <Input
                      type="text"
                      list="planned-account-executive-list"
                      value={plannedForm.account_executive_name}
                      onChange={(event) => setPlannedForm((prev) => ({ ...prev, account_executive_name: event.target.value }))}
                      placeholder="Select or type account executive"
                      title="Associate an account executive with this planned visit"
                    />
                    <datalist id="planned-account-executive-list">
                      {representatives.map((executive) => (
                        <option key={`planned-exec-${executive.id}`} value={executive.name || executive.full_name || executive.display_name || executive.email || ""} />
                      ))}
                    </datalist>
                    {plannedForm.account_executive_name.trim() && !representatives.some((executive) => (executive.name || "").toLowerCase() === plannedForm.account_executive_name.trim().toLowerCase()) ? (
                      <p className="text-xs text-amber-700 dark:text-amber-400">Not in the account executive directory. Pick an existing name, or add them below.</p>
                    ) : null}
                  </Field>
                  <Field label="Team members" hint="Add each person separately so they stay visible in the dashboard and survey workspace.">
                    <div className="space-y-2">
                      {plannedForm.team_member_names.map((memberName, index) => (
                        <div key={`planned-form-member-${index}`} className="flex gap-2">
                          <Input
                            value={memberName}
                            onChange={(event) => updatePlannedTeamMember(index, event.target.value)}
                            aria-label={`Team member ${index + 1}`}
                            placeholder={`Team member ${index + 1}`}
                            title="Add one team member per row"
                          />
                          <Button
                            type="button"
                            variant="outline"
                            onClick={() => removePlannedTeamMember(index)}
                            disabled={plannedForm.team_member_names.length === 1 && !String(plannedForm.team_member_names[0] || "").trim()}
                          >
                            Remove
                          </Button>
                        </div>
                      ))}
                      <Button type="button" size="sm" variant="outline" onClick={() => addPlannedTeamMember()}>
                        Add team member
                      </Button>
                    </div>
                  </Field>
                </div>

                <Disclosure summary="Account executive not in the list? Add a new one" className="bg-muted/30">
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_1fr_auto] md:items-end">
                    <Field label="Name">
                      <Input value={newPlannedExecutiveName} onChange={(event) => setNewPlannedExecutiveName(event.target.value)} placeholder="New account executive name" />
                    </Field>
                    <Field label="Email">
                      <Input value={newPlannedExecutiveEmail} onChange={(event) => setNewPlannedExecutiveEmail(event.target.value)} placeholder="New account executive email" />
                    </Field>
                    <Button type="button" variant="outline" onClick={createPlannedAccountExecutive} disabled={plannedExecutiveSaving} title="Create a new account executive and reuse them immediately on this planned visit">
                      {plannedExecutiveSaving ? "Adding..." : "Add account executive"}
                    </Button>
                  </div>
                </Disclosure>

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-muted-foreground">After the draft is created, surveyors can open it and continue with the full response flow.</p>
                  <Button type="button" onClick={handleCreatePlannedVisit}>Create draft visit</Button>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="flex flex-row items-start justify-between gap-4 space-y-0">
                <div className="space-y-1.5">
                  <CardTitle>Draft Planned Visits</CardTitle>
                  <CardDescription>Current B2B draft visits queued for survey completion.</CardDescription>
                </div>
                <Button type="button" variant="outline" size="sm" onClick={loadPlannedVisits} disabled={plannedLoading}>
                  {plannedLoading ? "Refreshing..." : "Refresh"}
                </Button>
              </CardHeader>
              <CardContent className="space-y-4">
                <PlannedVisitsDataTable
                  data={plannedVisits}
                  representatives={representatives}
                  loading={plannedLoading}
                  editingVisitId={editingPlannedVisitId}
                  editForm={plannedEditForm}
                  onEditFormChange={setPlannedEditForm}
                  onAddTeamMember={addEditingPlannedTeamMember}
                  onRemoveTeamMember={removeEditingPlannedTeamMember}
                  onUpdateTeamMember={updateEditingPlannedTeamMember}
                  onStartEdit={startEditPlannedVisit}
                  onSaveEdit={savePlannedVisitEdit}
                  onCancelEdit={cancelEditPlannedVisit}
                  onDelete={handleDeletePlannedVisit}
                />
              </CardContent>
            </Card>
          </div>
        ) : (
          <Navigate to="/" replace />
        )
      ) : null}

      {location.pathname === "/surveys" && isInstallationPlatform ? (
        <InstallationSurveyExplorer
          filters={installationSurveyFilters}
          onFilterChange={handleInstallationFilterChange}
          surveys={installationSurveys}
          loading={installationSurveysLoading}
          onSearch={() => loadInstallationSurveys()}
          onReset={resetInstallationSurveyFilters}
          onView={loadInstallationSurveyDetail}
          selectedSurvey={selectedInstallationSurvey}
          onCloseDetails={closeInstallationDetails}
        />
      ) : null}

      {location.pathname === "/contractors" && isInstallationPlatform ? (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-xl font-semibold tracking-tight">Contractor Directory</CardTitle>
              <CardDescription>Create and search contractor names used by installation surveys.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-col gap-3 md:flex-row md:items-end">
                <Field label="Contractor name" className="md:flex-1">
                  <Input
                    value={newInstallationContractorName}
                    onChange={(event) => setNewInstallationContractorName(event.target.value)}
                    placeholder="Enter contractor name"
                  />
                </Field>
                <Button type="button" onClick={createInstallationContractor} disabled={installationContractorSaving}>
                  {installationContractorSaving ? "Saving..." : "Add Contractor"}
                </Button>
              </div>
              <div className="flex flex-col gap-3 md:flex-row md:items-end">
                <Field label="Search contractors" className="md:flex-1">
                  <Input
                    value={installationContractorQuery}
                    onChange={(event) => setInstallationContractorQuery(event.target.value)}
                    placeholder="Search contractors"
                  />
                </Field>
                <Button type="button" variant="outline" onClick={() => loadInstallationContractors(installationContractorQuery)}>
                  {installationContractorsLoading ? "Searching..." : "Search"}
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    setInstallationContractorQuery("");
                    loadInstallationContractors("");
                  }}
                >
                  Clear
                </Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Available Contractors</CardTitle>
              <CardDescription>{installationContractorsLoading ? "Loading..." : `${installationContractors.length} contractor${installationContractors.length === 1 ? "" : "s"}`}</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Name</TableHead>
                      <TableHead>Created</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {installationContractorsLoading ? (
                      <TableRow>
                        <TableCell colSpan={2}><span role="status">Loading contractors...</span></TableCell>
                      </TableRow>
                    ) : installationContractors.length ? (
                      installationContractors.map((contractor) => (
                        <TableRow key={contractor.id}>
                          <TableCell>{contractor.name}</TableCell>
                          <TableCell>{contractor.created_at ? contractor.created_at.slice(0, 10) : "--"}</TableCell>
                        </TableRow>
                      ))
                    ) : (
                      <TableRow>
                        <TableCell colSpan={2}>No contractors found.</TableCell>
                      </TableRow>
                    )}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {location.pathname === "/user-guide" ? (
        isB2BPlatform ? (
          <PlatformUserGuidePage platform="b2b" />
        ) : isMysteryShopperPlatform ? (
          <PlatformUserGuidePage platform="mystery" />
        ) : isInstallationPlatform ? (
          <PlatformUserGuidePage platform="installation" />
        ) : (
          <PlatformUserGuidePage platform="unsupported" />
        )
      ) : null}

      {location.pathname === "/reports" && isInstallationPlatform ? (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-xl font-semibold tracking-tight">Installation Reports</CardTitle>
              <CardDescription>Generate clear, comprehensive reports for installation assessments. Choose a report type and customize the scope below.</CardDescription>
            </CardHeader>
          </Card>

          <div className="space-y-8">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <p className="text-base font-semibold tracking-tight">Export and Share Report</p>
                <p className="text-sm text-muted-foreground">Select a report type and define its scope. Then preview, download, or email.</p>
              </div>
            </div>

            <ReportStep number={1} title="Select Report Type" hint="Pick the report format you need.">
              <ReportTypePicker options={INSTALL_REPORT_TYPE_OPTIONS} value={installReportType} onSelect={(key) => {
                      setInstallReportType(key);
                      setInstallReportSurveyId("");
                      setInstallReportPreview(null);
                      setInstallReportPreviewHtml("");
                    }} />
            </ReportStep>

            <section className="space-y-4">
              <div>
                <div className="mb-1 flex items-center gap-3"><span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground" aria-hidden="true">2</span><h3 className="text-base font-semibold tracking-tight">Define Report Scope</h3></div>
                {installReportType === "lifetime" ? (
                  <p className="text-xs text-muted-foreground">Lifetime Summary uses all installation data. Optionally limit it by month or date range; if you fill in From or To, they take priority over Month.</p>
                ) : installReportType === "survey" ? (
                  <p className="text-xs text-muted-foreground">Select a single installation survey to generate a detailed report.</p>
                ) : null}
              </div>

              {installReportType === "lifetime" ? (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <Field label="Month (optional)">
                    <Input type="month" value={installReportMonth} onChange={(e) => setInstallReportMonth(e.target.value)} />
                  </Field>
                  <Field label="From Date (optional)">
                    <Input type="date" value={installReportDateFrom} onChange={(e) => setInstallReportDateFrom(e.target.value)} />
                  </Field>
                  <Field label="To Date (optional)">
                    <Input type="date" value={installReportDateTo} onChange={(e) => setInstallReportDateTo(e.target.value)} />
                  </Field>
                </div>
              ) : null}

              {installReportType === "survey" ? (
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Button type="button" variant="outline" onClick={loadInstallationReportSurveyList} disabled={installReportSurveyListLoading}>
                      {installReportSurveyListLoading ? "Loading..." : "Refresh Survey List"}
                    </Button>
                    <span className="text-sm text-muted-foreground">
                      {installReportSurveyListLoading ? "Loading..." : `${installReportSurveyList.length} surveys available`}
                    </span>
                  </div>
                    <Select aria-label="Survey" value={installReportSurveyId} onChange={(e) => setInstallReportSurveyId(e.target.value)}>
                      <option value="">Select a survey</option>
                      {installReportSurveyList.map((survey) => (
                        <option key={survey.survey_id} value={survey.survey_id}>
                        {`${survey.work_order ? `Work Order ${survey.work_order}` : "Work Order not captured"} | ${survey.customer_name || "Unknown customer"} | ${survey.location || "Unknown location"} | ${survey.date_work_done || "No date"} | Avg ${survey.overall_score?.toFixed(1) ?? "--"}`}
                        </option>
                      ))}
                    </Select>
                </div>
              ) : null}
            </section>

            <section className="space-y-4">
              <div>
                <div className="mb-1 flex items-center gap-3"><span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground" aria-hidden="true">3</span><h3 className="text-base font-semibold tracking-tight">Deliver Report</h3></div>
                <p className="text-xs text-muted-foreground">Preview the report, download as HTML, or send by email.</p>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {(installReportType === "lifetime" || installReportType === "survey") && (
                  <EmailRecipientsInput
                    label="Email recipients"
                    placeholder="manager@example.com"
                    recipients={installReportEmailRecipients}
                    draft={installReportEmailDraft}
                    onDraftChange={setInstallReportEmailDraft}
                    onAddRecipient={addInstallReportRecipients}
                    onRemoveRecipient={removeInstallReportRecipient}
                    onDraftBlur={addInstallReportRecipients}
                  />
                )}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <Button type="button" variant="outline" onClick={handleInstallationPreviewReport} disabled={installReportLoading}>
                  {installReportLoading ? "Generating..." : "Preview Report"}
                </Button>
                <Button type="button" variant="outline" onClick={handleInstallationDownloadReport}>Download HTML</Button>
                <Button type="button" variant="outline" onClick={handleInstallationDownloadPdfReport}>Download PDF</Button>
                <Button type="button" onClick={handleInstallationEmailReport} disabled={installReportSending}>
                  {installReportSending ? "Sending..." : "Email Report"}
                </Button>
                <Button type="button" variant="ghost" onClick={() => {
                  setInstallReportType("lifetime");
                  setInstallReportMonth("");
                  setInstallReportDateFrom("");
                  setInstallReportDateTo("");
                  setInstallReportSurveyId("");
                  setInstallReportEmailRecipients([]);
                  setInstallReportEmailDraft("");
                  setInstallReportPreview(null);
                  setInstallReportPreviewHtml("");
                  setInstallReportSurveyList([]);
                }}>Clear</Button>
              </div>
              {installReportPreview && (
                <div className="mt-4 space-y-3 rounded-md border bg-background p-3">
                  <p className="text-sm font-semibold">Report Preview Summary</p>
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-4">
                    <div className="rounded-md border p-2"><p className="text-xs text-muted-foreground">Total Surveys</p><p className="text-lg font-semibold">{installReportPreview.summary?.total_surveys ?? 0}</p></div>
                    <div className="rounded-md border p-2"><p className="text-xs text-muted-foreground">Categories</p><p className="text-lg font-semibold">{installReportPreview.category_averages?.length ?? 0}</p></div>
                    {installReportPreview.survey_detail && (
                      <div className={cn("rounded-md border p-2", getTrafficLightMetric("installation_average", installReportPreview.survey_detail?.overall_score).card)}><p className="text-xs text-muted-foreground">Survey Score</p><p className={cn("text-lg font-semibold", getTrafficLightMetric("installation_average", installReportPreview.survey_detail?.overall_score).value)}>{installReportPreview.survey_detail?.overall_score?.toFixed(2) ?? "--"}</p></div>
                    )}
                    {installationReportMetricCards.filter((card) => card.value !== "--").map((card) => {
                      const grade = getTrafficLightMetric(card.metric, card.value);
                      return (
                        <div key={card.title} className={cn("rounded-md border p-2", grade.card)}>
                          <div className="flex items-start justify-between gap-2">
                            <p className="text-xs text-muted-foreground">{card.title}</p>
                            <span className={cn("inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium", grade.badge)}>{grade.label}</span>
                          </div>
                          <p className={cn("text-lg font-semibold", grade.value)}>{card.value}</p>
                        </div>
                      );
                    })}
                  </div>
                  <p className="text-xs text-muted-foreground">Scoring Range: {installReportPreview.scoring_range || "1-5"}</p>
                  {installReportPreviewHtml ? (
                    <div className="rounded-md border">
                      <iframe title="Report Preview" sandbox="" srcDoc={installReportPreviewHtml} className="h-[720px] w-full rounded-md bg-white" />
                    </div>
                  ) : null}
                </div>
              )}
            </section>
          </div>
        </div>
      ) : null}

      {(location.pathname === "/surveys" || location.pathname === "/reports") && !isInstallationPlatform ? (
        isMysteryShopperPlatform ? (
          location.pathname === "/surveys" ? (
            <MysterySurveyResultsSection
              surveyStatusFilter={surveyStatusFilter}
              setSurveyStatusFilter={setSurveyStatusFilter}
              selectedSurveyLocation={selectedSurveyLocation}
              setSelectedSurveyLocation={setSelectedSurveyLocation}
              mysteryLocations={mysteryLocations}
              loadSurveyResults={loadSurveyResults}
              surveyLoading={surveyLoading}
              surveyResults={surveyResults}
              loadSurveyVisitDetails={loadSurveyVisitDetails}
              selectedSurveyVisit={selectedSurveyVisit}
              surveyResponseCategoryGroups={surveyResponseCategoryGroups}
              formatSurveyResponseValue={formatSurveyResponseValue}
              formatReadableDateTime={formatReadableDateTime}
              onCloseDetails={closeSurveyDetails}
            />
          ) : (
            <MysteryReportsSection
              reportTypeOptions={reportTypeOptions}
              reportType={reportType}
              setReportType={setReportType}
              reportBusinessId={reportBusinessId}
              setReportBusinessId={setReportBusinessId}
              mysteryLocations={mysteryLocations}
              reportVisitId={reportVisitId}
              setReportVisitId={setReportVisitId}
              reportEligibleSurveys={reportEligibleSurveys}
              reportDateFrom={reportDateFrom}
              setReportDateFrom={setReportDateFrom}
              reportDateTo={reportDateTo}
              setReportDateTo={setReportDateTo}
              reportSurveyLoading={reportSurveyLoading}
              reportIneligibleSurveys={reportIneligibleSurveys}
              reportEmailRecipients={reportEmailRecipients}
              reportEmailDraft={reportEmailDraft}
              setReportEmailDraft={setReportEmailDraft}
              addReportRecipients={addReportRecipients}
              removeReportRecipient={removeReportRecipient}
              handlePreviewReport={handlePreviewReport}
              handleDownloadReport={handleDownloadReport}
              handleDownloadPdfReport={handleDownloadPdfReport}
              handleEmailReport={handleEmailReport}
              reportLoading={reportLoading}
              reportSending={reportSending}
              reportPreview={reportPreview}
              reportPreviewHtml={reportPreviewHtml}
              mysteryReportMetricCards={mysteryReportMetricCards}
            />
          )
        ) : (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-xl font-semibold tracking-tight">{location.pathname === "/reports" ? "Survey Reports" : "Survey Results"}</CardTitle>
              <CardDescription>
                {location.pathname === "/reports"
                  ? isMysteryShopperPlatform
                    ? "Create Mystery Shopper reports by date or location, then preview, download, or email them."
                    : "Create visual management reports by date/business, then download or email them."
                  : "View full survey submissions, then open each visit to inspect all questions and answers."}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {location.pathname === "/surveys" ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <Field label="Status">
                    <Select value={surveyStatusFilter} onChange={(event) => setSurveyStatusFilter(event.target.value)}>
                      <option value="all">All Statuses</option>
                      <option value="Draft">Draft</option>
                      <option value="Pending">Pending</option>
                      <option value="Approved">Approved</option>
                      <option value="Rejected">Rejected</option>
                    </Select>
                  </Field>
                  {isB2BPlatform ? (
                    <Field label="Business">
                      <Select value={selectedSurveyBusiness} onChange={(event) => setSelectedSurveyBusiness(event.target.value)}>
                        <option value="">All Businesses</option>
                        {businesses.map((business) => (
                          <option key={business.id} value={business.name}>{business.name}</option>
                        ))}
                      </Select>
                    </Field>
                  ) : isMysteryShopperPlatform ? (
                    <Field label="Location">
                      <Select value={selectedSurveyLocation} onChange={(event) => setSelectedSurveyLocation(event.target.value)}>
                        <option value="">All Locations</option>
                        {mysteryLocations.map((locationItem) => (
                          <option key={locationItem.id} value={locationItem.name}>{locationItem.name}</option>
                        ))}
                      </Select>
                    </Field>
                  ) : null}
                </div>
                <DateRangeFilter from={surveyDateRange.from} to={surveyDateRange.to} invalid={surveyDateRangeInvalid} onChange={setSurveyDateRange} />
                {(() => {
                  const chips = [
                    surveyStatusFilter !== "all" ? { key: "status", label: `Status: ${surveyStatusFilter}`, clear: () => setSurveyStatusFilter("all") } : null,
                    isB2BPlatform && selectedSurveyBusiness ? { key: "business", label: `Business: ${selectedSurveyBusiness}`, clear: () => setSelectedSurveyBusiness("") } : null,
                    isMysteryShopperPlatform && selectedSurveyLocation ? { key: "location", label: `Location: ${selectedSurveyLocation}`, clear: () => setSelectedSurveyLocation("") } : null,
                    !surveyDateRangeInvalid && (surveyDateRange.from || surveyDateRange.to) ? { key: "dates", label: `Dates: ${describeDateRange(surveyDateRange.from, surveyDateRange.to)}`, clear: () => setSurveyDateRange({ from: "", to: "" }) } : null,
                  ].filter(Boolean);
                  if (!chips.length) return null;
                  return (
                    <div className="flex flex-wrap items-center gap-2" aria-label="Active filters" role="group">
                      {chips.map((chip) => (
                        <button key={chip.key} type="button" onClick={chip.clear} aria-label={`Remove filter: ${chip.label}`} className="inline-flex items-center gap-1 rounded-full border bg-muted px-3 py-1 text-xs hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                          {chip.label} <span aria-hidden="true">&times;</span>
                        </button>
                      ))}
                      <Button type="button" variant="ghost" size="sm" onClick={() => { setSurveyStatusFilter("all"); setSelectedSurveyBusiness(""); setSelectedSurveyLocation(""); setSurveyDateRange({ from: "", to: "" }); }}>
                        Clear filters
                      </Button>
                    </div>
                  );
                })()}
              </div>
              ) : null}

              {location.pathname === "/reports" ? (
              <div className="space-y-8">
                <div className="mb-3 flex items-center justify-between">
                  <div>
                    <p className="text-base font-semibold tracking-tight">Export and Share Report</p>
                    <p className="text-sm text-muted-foreground">Choose a report type below. Each type has its own set of filters and options.</p>
                  </div>
                </div>
                <ReportStep number={1} title="Select Report Type" hint="Pick the report format that matches your reporting objective.">
                  <ReportTypePicker options={reportTypeOptions} value={reportType} onSelect={(key) => setReportType(key)} />
                </ReportStep>

                <section className="space-y-4">
                <div>
                  <div className="mb-1 flex items-center gap-3"><span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground" aria-hidden="true">2</span><h3 className="text-base font-semibold tracking-tight">Define Report Scope</h3></div>
                  {reportType === "lifetime" ? (
                    <p className="text-xs text-muted-foreground">{isMysteryShopperPlatform ? "Lifetime overview uses all Mystery Shopper data across the selected scope." : "Lifetime Overview uses all completed and approved surveys. Optionally limit it to a date range."}</p>
                  ) : reportType === "survey" ? (
                    <p className="text-xs text-muted-foreground">{isMysteryShopperPlatform ? "Select a location, then pick an approved survey to view its full details." : "Select a business, then pick an approved survey to view its full details."}</p>
                  ) : reportType === "date" ? (
                    <p className="text-xs text-muted-foreground">Pick a single date to see all surveys completed that day, or a date range to cover multiple days.</p>
                  ) : (
                    <p className="text-xs text-muted-foreground">Filter action points by business, date range, or status. Leave blank to see all.</p>
                  )}
                </div>

                {reportType === "lifetime" ? (
                  <div className="rounded-md border bg-blue-50 dark:bg-blue-500/10 p-3">
                    <p className="text-sm text-blue-900 dark:text-blue-200">{isMysteryShopperPlatform ? "This report aggregates Mystery Shopper visits across the selected date scope and available locations." : "This report aggregates all completed and approved surveys across all businesses. Leave both dates blank to include every date."}</p>
                  </div>
                ) : null}

                {reportType === "lifetime" ? (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <Field label="From Date (optional)">
                      <Input type="date" value={reportDateFrom} onChange={(event) => setReportDateFrom(event.target.value)} />
                    </Field>
                    <Field label="To Date (optional)">
                      <Input type="date" value={reportDateTo} onChange={(event) => setReportDateTo(event.target.value)} />
                    </Field>
                  </div>
                ) : null}

                {reportType === "survey" ? (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <Field label={isMysteryShopperPlatform ? "Select Location" : "Select Business"}>
                      <EntityCombobox
                        options={isMysteryShopperPlatform ? mysteryLocations : businesses}
                        value={reportBusinessId}
                        onChange={setReportBusinessId}
                        placeholder={isMysteryShopperPlatform ? "Type to search location..." : "Type to search business..."}
                      />
                    </Field>
                    <Field label="Survey">
                      <Select value={reportVisitId} onChange={(event) => setReportVisitId(event.target.value)}>
                        <option value="">Select approved survey</option>
                        {reportEligibleSurveys.map((visit) => (
                          <option key={visit.visit_id} value={visit.visit_id}>Survey on {visit.visit_date || "--"} ({visit.status})</option>
                        ))}
                      </Select>
                    </Field>
                  </div>
                ) : null}

                {reportType === "date" ? (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="rounded-md border bg-blue-50 dark:bg-blue-500/10 p-3 md:col-span-2">
                      <p className="text-sm font-medium text-blue-900 dark:text-blue-200">Single Date vs Date Range</p>
                      <p className="text-xs text-blue-800 dark:text-blue-300 mt-1"><strong>Single date:</strong> Shows all surveys completed on exactly that date. Use the date picker below.</p>
                      <p className="text-xs text-blue-800 dark:text-blue-300 mt-1"><strong>Date range:</strong> Shows all surveys completed between two dates. Fill in both "From" and "To" fields below.</p>
                    </div>
                    <Field label="From Date">
                      <Input type="date" value={reportDateFrom} onChange={(event) => setReportDateFrom(event.target.value)} />
                    </Field>
                    <Field label="To Date">
                      <Input type="date" value={reportDateTo} onChange={(event) => setReportDateTo(event.target.value)} />
                    </Field>
                  </div>
                ) : null}

                {reportType === "action_points" ? (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
                    <Field label="Business (optional)">
                      <EntityCombobox
                        options={businesses}
                        value={reportBusinessId}
                        onChange={setReportBusinessId}
                        placeholder="All businesses"
                      />
                    </Field>
                    <Field label="From Date (optional)">
                      <Input type="date" value={reportDateFrom} onChange={(event) => setReportDateFrom(event.target.value)} />
                    </Field>
                    <Field label="To Date (optional)">
                      <Input type="date" value={reportDateTo} onChange={(event) => setReportDateTo(event.target.value)} />
                    </Field>
                    <Field label="Status">
                      <Select value={reportVisitId} onChange={(event) => setReportVisitId(event.target.value)}>
                        <option value="">All action points</option>
                          <option value="Outstanding">Outstanding only</option>
                          <option value="In Progress">In Progress only</option>
                          <option value="Completed">Completed only</option>
                      </Select>
                    </Field>
                  </div>
                ) : null}

                {reportType === "survey" ? (
                  <div className="space-y-2">
                    {reportSurveyLoading ? <p className="text-sm text-muted-foreground">Loading available surveys...</p> : null}
                    {!reportSurveyLoading && reportBusinessId && reportEligibleSurveys.length === 0 ? (
                      <p className="text-sm text-amber-700 dark:text-amber-400">No completed/approved surveys are available for this business yet.</p>
                    ) : null}
                    {reportIneligibleSurveys.length > 0 ? (
                      <div className="rounded-md border bg-amber-50 dark:bg-amber-500/10 p-3">
                        <p className="text-sm font-medium text-amber-900 dark:text-amber-200">Unavailable surveys (cannot generate report)</p>
                        <div className="mt-2 space-y-1 text-xs text-amber-800 dark:text-amber-300">
                          {reportIneligibleSurveys.slice(0, 8).map((visit) => (
                            <p key={`ineligible-${visit.visit_id}`}>Survey on {visit.visit_date || "--"} ({visit.status}) - {visit.reason || "Not report-eligible"}</p>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>
                ) : null}
                </section>

                <section className="space-y-4">
                <div>
                  <div className="mb-1 flex items-center gap-3"><span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground" aria-hidden="true">3</span><h3 className="text-base font-semibold tracking-tight">Deliver Report</h3></div>
                  <p className="text-xs text-muted-foreground">Preview in-page, download as HTML, or send by email.</p>
                </div>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
                  <EmailRecipientsInput
                    label="Email recipients"
                    placeholder="manager@example.com"
                    recipients={reportEmailRecipients}
                    draft={reportEmailDraft}
                    onDraftChange={setReportEmailDraft}
                    onAddRecipient={addReportRecipients}
                    onRemoveRecipient={removeReportRecipient}
                    onDraftBlur={addReportRecipients}
                  />
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button type="button" variant="outline" onClick={handlePreviewReport} disabled={reportLoading} title="Generate an in-page preview so you can check the report before sending or downloading it">
                    {reportLoading ? "Generating..." : "Preview Report"}
                  </Button>
                  <Button type="button" variant="outline" onClick={handleDownloadReport} title="Download the current report as an HTML file you can open or share">Download HTML</Button>
                  <Button type="button" variant="outline" onClick={handleDownloadPdfReport} title="Download the current report as a formatted PDF file">Download PDF</Button>
                  <Button type="button" onClick={handleEmailReport} disabled={reportSending} title="Email the current report to the addresses entered above">
                    {reportSending ? "Sending..." : "Email Report"}
                  </Button>
                </div>
                {reportType === "survey" ? (
                  <div className="rounded-md border bg-blue-50 dark:bg-blue-500/10 p-3 text-sm text-blue-900 dark:text-blue-200">
                    <p className="font-medium">Quick tips</p>
                    <p className="mt-1">1. Select the business or location first.</p>
                    <p className="mt-1">2. Choose one approved survey from the list.</p>
                    <p className="mt-1">3. You do not need a date range for a single-survey report because the selected survey already fixes the scope.</p>
                  </div>
                ) : null}
                    {reportPreview ? (
                  <div className="mt-4 space-y-3 rounded-md border bg-background p-3">
                    <p className="text-sm font-semibold">Report Preview Summary</p>
                    <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-4">
                      <div className="rounded-md border p-2"><p className="text-xs text-muted-foreground">Visits</p><p className="text-lg font-semibold">{reportPreview.summary?.total_visits ?? 0}</p></div>
                      <div className="rounded-md border p-2"><p className="text-xs text-muted-foreground">{isMysteryShopperPlatform ? "Locations" : "Businesses"}</p><p className="text-lg font-semibold">{isMysteryShopperPlatform ? (reportPreview.summary?.total_locations ?? 0) : (reportPreview.summary?.total_businesses ?? 0)}</p></div>
                      {!isMysteryShopperPlatform ? <div className="rounded-md border p-2"><p className="text-xs text-muted-foreground">Outstanding Action Points</p><p className="text-lg font-semibold">{(reportPreview.action_points || []).filter((item) => item.action_status !== "Completed").length}</p></div> : null}
                      {!isMysteryShopperPlatform ? <div className="rounded-md border p-2"><p className="text-xs text-muted-foreground">Completed Action Points</p><p className="text-lg font-semibold">{(reportPreview.action_points || []).filter((item) => item.action_status === "Completed").length}</p></div> : null}
                      {(isMysteryShopperPlatform ? mysteryReportMetricCards : reportMetricCards).filter((card) => card.value !== "--" && card.value !== "--%").map((card) => {
                        const grade = getTrafficLightMetric(card.metric, card.value);
                        return (
                          <div key={card.title} className={cn("rounded-md border p-2", grade.card)}>
                            <div className="flex items-start justify-between gap-2">
                              <p className="text-xs text-muted-foreground">{card.title}</p>
                              <span className={cn("inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium", grade.badge)}>{grade.label}</span>
                            </div>
                            <p className={cn("text-lg font-semibold", grade.value)}>{card.value}</p>
                          </div>
                        );
                      })}
                    </div>
                    <p className="text-xs text-muted-foreground">{isMysteryShopperPlatform ? "Includes Mystery Shopper KPI summaries, visit scope details, and survey-level answers in a shareable report format." : "Includes executive metrics (NPS, CSAT, Relationship, Competitor Exposure), selected-vs-overall comparison, and yes/no analytics in a visual report format."}</p>
                    {reportPreviewHtml ? (
                      <div className="rounded-md border">
                        <iframe title="Report Preview" sandbox="" srcDoc={reportPreviewHtml} className="h-[720px] w-full rounded-md bg-white" />
                      </div>
                    ) : null}
                  </div>
                ) : null}
                </section>
              </div>
              ) : null}

              {location.pathname === "/surveys" ? (
              <>
              <div className="flex flex-wrap gap-2">
                <Button type="button" variant="outline" onClick={loadSurveyResults} title="Reload the current survey list using the selected filters">Refresh</Button>
                <span className="inline-flex items-center text-sm text-muted-foreground">{surveyLoading ? "Loading..." : `${surveyResults.length} result${surveyResults.length === 1 ? "" : "s"}`}</span>
              </div>

              <SurveysDataTable
                data={surveyResults}
                loading={surveyLoading}
                isMysteryShopperPlatform={isMysteryShopperPlatform}
                onViewDetails={loadSurveyVisitDetails}
              />
              </>
              ) : null}
            </CardContent>
          </Card>

          {location.pathname === "/surveys" && selectedSurveyVisit ? (
            <SidePanel open title="Visit details" subtitle={selectedSurveyVisit.business_name || selectedSurveyVisit.location_name || ""} onClose={closeSurveyDetails}>
            {isMysteryShopperPlatform ? (
              <MysteryVisitDetailCard
                visit={selectedSurveyVisit}
                responseGroups={surveyResponseCategoryGroups}
                formatSurveyResponseValue={formatSurveyResponseValue}
                formatReadableDateTime={formatReadableDateTime}
                onClose={closeSurveyDetails}
              />
            ) : (
              <div id="survey-visit-detail" className="space-y-4">
                {/* Flat layout like the review panel: one header, category sections separated by rules, questions separated by dividers. The panel's own Close button closes it. */}
                <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                  {[
                    ["Visit date", selectedSurveyVisit.visit_date || "--"],
                    ["Status", selectedSurveyVisit.status || "--"],
                    ["Representative", selectedSurveyVisit.representative_name || selectedSurveyVisit.representative_id || "--"],
                    ["Account Executive", selectedSurveyVisit.account_executive_name || "--"],
                    ["Team Members", (selectedSurveyVisit.team_member_names || []).join(", ") || "--"],
                    ["Audit Signature", `${selectedSurveyVisit.submitted_by_name || "--"} (${selectedSurveyVisit.submitted_by_email || "--"})${selectedSurveyVisit.submitted_at ? ` at ${formatReadableDateTime(selectedSurveyVisit.submitted_at)}` : ""}`],
                  ].map(([label, value]) => (
                    <div key={label} className="min-w-0">
                      <dt className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{label}</dt>
                      <dd className="break-words">{value}</dd>
                    </div>
                  ))}
                </dl>
                {surveyResponseCategoryGroups.length > 0 ? (
                  surveyResponseCategoryGroups.map(({ category, responses }) => (
                    <section key={category} aria-label={category}>
                      <div className="flex items-center justify-between border-b pb-2">
                        <h3 className="text-base font-semibold tracking-tight">{category}</h3>
                        <Badge variant="secondary">{responses.length} questions</Badge>
                      </div>
                      <div className="divide-y">
                        {responses.map((response) => {
                          const qLabel = response.display_number ?? response.question_number ?? response.question_id;
                          return (
                            <div key={response.response_id || `${response.question_id}-${response.created_at || ""}`} className="space-y-2 py-4">
                              <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Q{qLabel}</p>
                              <p className="text-sm font-semibold leading-snug">{response.question_text || "--"}</p>
                              <div className="flex items-start gap-3">
                                <span className="shrink-0 pt-0.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Answer</span>
                                <div className="min-w-0 text-sm"><SurveyResponseDisplay response={response} /></div>
                              </div>
                              {response.verbatim ? (
                                <div>
                                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Verbatim / Comments</p>
                                  <p className="mt-0.5 text-sm text-foreground">{response.verbatim}</p>
                                </div>
                              ) : null}
                            </div>
                          );
                        })}
                      </div>
                    </section>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">No responses found for this visit.</p>
                )}
              </div>
            )}
            </SidePanel>
          ) : null}
        </div>
        )
      ) : null}

      {location.pathname === "/actions" ? (
        isB2BPlatform ? (
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle>Action Points Management</CardTitle>
                <CardDescription>Track action points raised during surveys. Filter by business and status, or open More filters for owner, support and timeline.</CardDescription>
              </CardHeader>
              <CardContent>
                <FilterBar
                  more={(
                    <>
                      <Field label="Lead owner">
                        <Input
                          placeholder="Filter by lead owner"
                          value={actionsFilters.lead_owner}
                          onChange={(event) => setActionsFilters((prev) => ({ ...prev, lead_owner: event.target.value }))}
                        />
                      </Field>
                      <Field label="Support needed">
                        <Input
                          placeholder="Filter by support needed"
                          value={actionsFilters.support}
                          onChange={(event) => setActionsFilters((prev) => ({ ...prev, support: event.target.value }))}
                        />
                      </Field>
                      <Field label="Timeline">
                        <Select
                          value={actionsFilters.timeline}
                          onChange={(event) => setActionsFilters((prev) => ({ ...prev, timeline: event.target.value }))}
                        >
                          <option value="">All timelines</option>
                          {actionsTimelineOptions.map((option) => (
                            <option key={option} value={option}>{option}</option>
                          ))}
                        </Select>
                      </Field>
                    </>
                  )}
                  moreActiveCount={[actionsFilters.lead_owner, actionsFilters.support, actionsFilters.timeline].filter(Boolean).length}
                  onClear={() => setActionsFilters({ lead_owner: "", support: "", timeline: "", action_status: "", business_id: "" })}
                  clearDisabled={!Object.values(actionsFilters).some(Boolean)}
                  onRefresh={loadActionsBoard}
                  refreshing={actionsBoardLoading}
                  resultLabel={actionsBoardLoading ? "Loading actions..." : `${actionsBoardItems.length} action${actionsBoardItems.length === 1 ? "" : "s"}`}
                >
                  <Field label="Business">
                    <EntityCombobox
                      options={businesses}
                      value={actionsFilters.business_id}
                      onChange={(businessId) => setActionsFilters((prev) => ({ ...prev, business_id: businessId }))}
                      placeholder="Type to search business..."
                    />
                  </Field>
                  <Field label="Status">
                    <Select
                      value={actionsFilters.action_status}
                      onChange={(event) => setActionsFilters((prev) => ({ ...prev, action_status: event.target.value }))}
                    >
                      <option value="">All statuses</option>
                      {actionsStatusOptions.map((option) => (
                        <option key={option} value={option}>{option}</option>
                      ))}
                    </Select>
                  </Field>
                </FilterBar>
              </CardContent>
            </Card>

            {Object.keys(actionsBoardSummary?.by_survey || {}).length > 0 || Object.keys(actionsBoardSummary?.by_business || {}).length > 0 ? (
              <Card>
                <CardContent className="space-y-4 p-6">
                  {[
                    ["By survey type", actionsBoardSummary?.by_survey],
                    ["By business", actionsBoardSummary?.by_business],
                  ].map(([label, counts]) => (
                    Object.keys(counts || {}).length > 0 ? (
                      <div key={label} className="space-y-2">
                        <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{label}</p>
                        <div className="flex flex-wrap gap-2">
                          {Object.entries(counts).map(([name, count]) => (
                            <Badge key={name} variant="secondary" className="gap-2">
                              <span>{name}</span>
                              <span className="tabular-nums">{count}</span>
                            </Badge>
                          ))}
                        </div>
                      </div>
                    ) : null
                  ))}
                </CardContent>
              </Card>
            ) : null}

            <div className="space-y-4">
              {Object.entries(groupedActionsBoard).length === 0 ? (
                <Card>
                  <CardContent className="p-6">
                    <p className="text-sm text-muted-foreground">No actions available for this filter set.</p>
                  </CardContent>
                </Card>
              ) : (
                Object.entries(groupedActionsBoard).map(([surveyName, businessGroups], groupIndex) => {
                  const groupTotal = Object.values(businessGroups).reduce((sum, rows) => sum + rows.length, 0);
                  return (
                    <Disclosure
                      key={surveyName}
                      summary={surveyName}
                      meta={`${groupTotal} action${groupTotal === 1 ? "" : "s"}`}
                      defaultOpen={groupIndex === 0}
                      bodyClassName="space-y-6"
                    >
                      {Object.entries(businessGroups).map(([businessName, rows]) => (
                        <div key={`${surveyName}-${businessName}`} className="space-y-3">
                          <div className="flex items-center justify-between gap-3">
                            <h4 className="text-sm font-semibold">{businessName}</h4>
                            <Badge>{rows.length}</Badge>
                          </div>
                          <ActionPointsDataTable data={rows} statusOptions={actionsStatusOptions} onSaveActionPoint={handleUpdateActionPointStatus} />
                        </div>
                      ))}
                    </Disclosure>
                  );
                })
              )}
            </div>
          </div>
        ) : (
          <Navigate to="/" replace />
        )
      ) : null}

      {location.pathname === "/locations" ? (
        isMysteryShopperPlatform ? (
          <MysteryLocationsSection
            newMysteryLocation={newMysteryLocation}
            setNewMysteryLocation={setNewMysteryLocation}
            createMysteryLocation={createMysteryLocation}
            loadMysteryLocations={loadMysteryLocations}
            mysteryLocationsLoading={mysteryLocationsLoading}
            seedMysteryLegacyData={requestSeedMysteryLegacyData}
            mysteryLegacySeeding={mysteryLegacySeeding}
            mysteryLocations={mysteryLocations}
            reactivateMysteryLocation={reactivateMysteryLocation}
            deactivateMysteryLocation={deactivateMysteryLocation}
            deleteMysteryLocation={deleteMysteryLocation}
          />
        ) : (
          <Navigate to="/" replace />
        )
      ) : null}

      {location.pathname === "/purposes" ? (
        isMysteryShopperPlatform ? (
          <MysteryPurposesSection
            newMysteryPurpose={newMysteryPurpose}
            setNewMysteryPurpose={setNewMysteryPurpose}
            createMysteryPurpose={createMysteryPurpose}
            loadMysteryPurposes={loadMysteryPurposes}
            mysteryPurposesLoading={mysteryPurposesLoading}
            mysteryPurposes={mysteryPurposes}
            reactivateMysteryPurpose={reactivateMysteryPurpose}
            deactivateMysteryPurpose={deactivateMysteryPurpose}
            deleteMysteryPurpose={deleteMysteryPurpose}
          />
        ) : (
          <Navigate to="/" replace />
        )
      ) : null}

      {location.pathname === "/mystery-users" ? (
        isMysteryShopperPlatform ? (
          <MysteryUsersSection
            mysteryUsers={mysteryUsers}
            mysteryUsersLoading={mysteryUsersLoading}
            loadMysteryUsers={loadMysteryUsers}
            newMysteryUserEmail={newMysteryUserEmail}
            setNewMysteryUserEmail={setNewMysteryUserEmail}
            newMysteryUserName={newMysteryUserName}
            setNewMysteryUserName={setNewMysteryUserName}
            inviteMysteryUser={inviteMysteryUser}
            reissueMysteryUserLink={reissueMysteryUserLink}
            emailMysteryUserLink={emailMysteryUserLink}
            suspendMysteryUser={suspendMysteryUser}
            reactivateMysteryUser={reactivateMysteryUser}
            mysteryEnrollmentLink={mysteryEnrollmentLink}
            clearMysteryEnrollmentLink={() => setMysteryEnrollmentLink(null)}
          />
        ) : (
          <Navigate to="/" replace />
        )
      ) : null}

       {location.pathname === "/businesses" ? (
         isB2BPlatform ? (
         <>
            <Card>
              <CardHeader>
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <CardTitle>Business Directory</CardTitle>
                    <CardDescription>Businesses that visits can be planned for. Add, edit, retire or reactivate them here.</CardDescription>
                  </div>
                  <Button type="button" variant="outline" size="sm" onClick={loadBusinesses} title="Reload the business directory list">Refresh</Button>
                </div>
              </CardHeader>
              <CardContent>
                <BusinessesDataTable
                  data={businesses}
                  representatives={representatives}
                  representativeMap={representativeMap}
                  selectedBusiness={selectedBusiness}
                  businessForm={businessForm}
                  setBusinessForm={setBusinessForm}
                  accountExecutiveQuery={accountExecutiveQuery}
                  setAccountExecutiveQuery={setAccountExecutiveQuery}
                  onStartNew={() => {
                    setSelectedBusiness({ id: "new" });
                      setBusinessForm({ name: "", location: "", priority_level: "sme", active: true, account_executive_id: "" });
                    setAccountExecutiveQuery("");
                  }}
                  onEdit={handleEditBusiness}
                  onSave={selectedBusiness?.id === "new" ? handleCreateBusiness : handleUpdateBusiness}
                  onCancel={() => { setSelectedBusiness(null); setBusinessForm({ name: "", location: "", priority_level: "sme", active: true, account_executive_id: "" }); setAccountExecutiveQuery(""); }}
                  onRetire={handleRetireBusiness}
                  onReactivate={handleReactivateBusiness}
                  onDelete={handleDeleteBusiness}
                />
              </CardContent>
            </Card>
            <ActionDialog
              open={Boolean(businessDialog)}
              title={businessDialog?.mode === "delete" ? `Delete "${businessDialog?.business?.name}"?` : `Retire "${businessDialog?.business?.name}"?`}
              description={businessDialog?.mode === "delete" ? (
                <>
                  {businessDialog?.summary ? (
                    <>
                      <p>
                        This permanently deletes the business together with{" "}
                        <strong>{businessDialog.summary.related_records?.total_visits ?? 0} visit(s)</strong> and{" "}
                        <strong>{businessDialog.summary.related_records?.total_responses ?? 0} survey response(s)</strong>
                        {Object.keys(businessDialog.summary.related_records?.visits_by_status || {}).length > 0
                          ? ` (${Object.entries(businessDialog.summary.related_records.visits_by_status).map(([name, count]) => `${count} ${name}`).join(", ")})`
                          : ""}
                        . It cannot be undone.
                      </p>
                      {businessDialog.summary.can_delete === false ? (
                        <p className="text-destructive">This business is linked to Mystery Shopper assessments and cannot be deleted. Retire it instead.</p>
                      ) : (
                        <p>If you only want to hide it from normal use and keep the history, use Retire instead.</p>
                      )}
                    </>
                  ) : (
                    <p>{businessDialog?.busy ? "Checking what would be deleted..." : "Could not check what would be deleted."}</p>
                  )}
                </>
              ) : (
                <p>The business is hidden from normal use but all of its visits and survey results are kept. You can reactivate it later.</p>
              )}
              confirmText={businessDialog?.mode === "delete" ? businessDialog?.business?.name : ""}
              confirmTextLabel="Type the business name to confirm"
              actions={businessDialog?.mode === "delete"
                ? [{ key: "delete", label: "Delete permanently", variant: "destructive", disabled: !businessDialog?.summary || businessDialog.summary.can_delete === false }]
                : [{ key: "retire", label: "Retire business" }]}
              busy={Boolean(businessDialog?.busy)}
              error={businessDialog?.error || ""}
              onSubmit={submitBusinessDialog}
              onCancel={() => setBusinessDialog(null)}
            />
         </>
         ) : (
          <Navigate to="/" replace />
         )
        ) : null}

       {location.pathname === "/executives" ? (
         isB2BPlatform ? (
          <>
            <Card>
              <CardHeader>
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-1.5">
                    <CardTitle>Account Executive Directory</CardTitle>
                    <CardDescription>Account executives that can be assigned to businesses and planned visits.</CardDescription>
                  </div>
                  <Button type="button" variant="outline" size="sm" onClick={loadRepresentatives}>Refresh</Button>
                </div>
              </CardHeader>
              <CardContent>
                <ExecutivesDataTable
                  data={representatives}
                  selectedExecutive={selectedExecutive}
                  executiveForm={executiveForm}
                  setExecutiveForm={setExecutiveForm}
                  onStartNew={() => {
                    setSelectedExecutive({ id: "new" });
                    setExecutiveForm({ name: "", email: "" });
                  }}
                  onEdit={editExecutive}
                  onSave={saveExecutive}
                  onCancel={resetExecutiveForm}
                  onDelete={deleteExecutive}
                />
              </CardContent>
            </Card>
          </>
         ) : (
          <Navigate to="/" replace />
         )
       ) : null}
      <ActionDialog
        open={Boolean(reviewDialog)}
        title={reviewDialog ? REVIEW_DECISION_COPY[reviewDialog.decision].title : ""}
        description={reviewDialog ? (
          <p>
            {reviewDialog.visit?.business_name || "This visit"}
            {reviewDialog.visit?.visit_date ? ` · ${reviewDialog.visit.visit_date}` : ""}
            {reviewDialog.decision === "needs-changes" ? " — it returns to the surveyor as a Draft with your note." : ""}
          </p>
        ) : null}
        showNote
        noteLabel={reviewDialog ? REVIEW_DECISION_COPY[reviewDialog.decision].noteLabel : "Notes"}
        actions={reviewDialog ? [{
          key: reviewDialog.decision,
          label: REVIEW_DECISION_COPY[reviewDialog.decision].verb,
          variant: REVIEW_DECISION_COPY[reviewDialog.decision].variant,
          requireNote: !isMysteryShopperPlatform && reviewDialog.decision !== "approve",
        }] : []}
        busy={Boolean(reviewDialog?.busy)}
        error={reviewDialog?.error || ""}
        onSubmit={submitReviewDialog}
        onCancel={() => setReviewDialog(null)}
      />
      <ActionDialog
        open={Boolean(confirmDialog)}
        title={confirmDialog?.title || ""}
        description={confirmDialog?.description}
        actions={confirmDialog ? [{ key: "confirm", label: confirmDialog.label, variant: confirmDialog.variant }] : []}
        busy={Boolean(confirmDialog?.busy)}
        onSubmit={submitConfirmDialog}
        onCancel={() => setConfirmDialog(null)}
      />
    </PageContainer>
  );
}
