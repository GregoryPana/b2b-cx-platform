import { useEffect, useRef } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../ui/card";
import { Button } from "../ui/button";
import { Badge } from "../ui/badge";
import { Input } from "../ui/input";
import { Select } from "../ui/select";
import Field from "../shared/Field";
import DateRangeFilter from "../shared/DateRangeFilter";
import { getTrafficLightMetric } from "../../lib/utils";
import InstallationSurveysDataTable from "./InstallationSurveysDataTable";

function InstallationScoreBadge({ score }) {
  const n = Number(score);
  if (score == null || score === "" || !Number.isFinite(n)) return <span className="text-sm text-muted-foreground">No score recorded</span>;
  let className = "inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold";
  if (n >= 4) className += " border-green-200 dark:border-green-500/30 bg-green-50 dark:bg-green-500/10 text-green-800 dark:text-green-300";
  else if (n >= 3) className += " border-amber-300 dark:border-amber-500/40 bg-amber-50 dark:bg-amber-500/10 text-amber-800 dark:text-amber-300";
  else if (n >= 2) className += " border-red-200 dark:border-red-500/30 bg-red-100 dark:bg-red-500/15 text-red-800 dark:text-red-300";
  else className += " border-red-400 dark:border-red-400/60 bg-red-200 dark:bg-red-500/25 text-red-900 dark:text-red-200";
  const { label } = getTrafficLightMetric("installation_average", n);
  return <span className={className}>{n.toFixed(2)} / 5: {label}</span>;
}

export default function InstallationSurveyExplorer({
  filters,
  onFilterChange,
  surveys,
  loading,
  onSearch,
  onReset,
  onView,
  selectedSurvey,
  onCloseDetails,
}) {
  const dateRangeInvalid = Boolean(filters.date_from && filters.date_to && filters.date_from > filters.date_to);
  const detailRef = useRef(null);
  // The detail opens below a long table, so bring it into view and move focus to it (otherwise "View" looks like it did nothing).
  useEffect(() => {
    if (!selectedSurvey || !detailRef.current) return;
    const node = detailRef.current;
    const reduce = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    node.focus({ preventScroll: true });
    node.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }, [selectedSurvey]);

  const categoryGroups = selectedSurvey
    ? (selectedSurvey.responses || []).reduce((acc, resp) => {
        const cat = resp.category || "Uncategorized";
        if (!acc[cat]) acc[cat] = [];
        acc[cat].push(resp);
        return acc;
      }, {})
    : {};

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-xl font-semibold tracking-tight">Find and review submitted installation assessments</CardTitle>
          <CardDescription>Search assessment records by job, customer, location, date, customer type or worker type. Results contain Installation Assessment records only.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            <Field label="Customer name">
              <Input placeholder="Customer name" value={filters.customer_name} onChange={(event) => onFilterChange("customer_name", event.target.value)} />
            </Field>
            <Field label="Quality Assurance Inspector">
              <Input placeholder="Inspector name" value={filters.inspector_name} onChange={(event) => onFilterChange("inspector_name", event.target.value)} />
            </Field>
            <Field label="Work order">
              <Input placeholder="Work order" value={filters.work_order} onChange={(event) => onFilterChange("work_order", event.target.value)} />
            </Field>
            <Field label="Location">
              <Input placeholder="Location" value={filters.location} onChange={(event) => onFilterChange("location", event.target.value)} />
            </Field>
            <Field label="Customer type">
              <Select value={filters.customer_type} onChange={(event) => onFilterChange("customer_type", event.target.value)}>
                <option value="">All customer types</option>
                <option value="B2B">B2B</option>
                <option value="B2C">B2C</option>
              </Select>
            </Field>
            <Field label="Worker type">
              <Select value={filters.worker_type} onChange={(event) => onFilterChange("worker_type", event.target.value)}>
                <option value="">All worker types</option>
                <option value="Field Team">Field Team</option>
                <option value="Contractor">Contractor</option>
              </Select>
            </Field>
          </div>
          <DateRangeFilter
            from={filters.date_from}
            to={filters.date_to}
            invalid={dateRangeInvalid}
            invalidMessage="The From date is after the To date. Searching is paused until one of the dates is fixed."
            onChange={({ from, to }) => { onFilterChange("date_from", from); onFilterChange("date_to", to); }}
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" onClick={onSearch} disabled={loading || dateRangeInvalid}>{loading ? "Searching assessments..." : "Search assessments"}</Button>
            <Button type="button" variant="ghost" onClick={onReset} disabled={loading}>Clear filters</Button>
            <span className="text-sm text-muted-foreground" role="status">{loading ? "Loading installation assessments..." : `${surveys.length} submitted assessment${surveys.length === 1 ? "" : "s"}`}</span>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Submitted installation assessments</CardTitle>
          <CardDescription>The overall score is the mean of the seven scored installation questions, shown out of 5.</CardDescription>
        </CardHeader>
        <CardContent>
          <InstallationSurveysDataTable data={surveys} loading={loading} onView={onView} />
        </CardContent>
      </Card>

      {selectedSurvey ? (
        <div ref={detailRef} tabIndex={-1} role="region" aria-label="Installation assessment details" className="scroll-mt-4 outline-none">
        <Card>
          <CardHeader>
            <CardTitle>Review one installation assessment</CardTitle>
            <CardDescription>
              {selectedSurvey.customer_name || "Customer not recorded"} | {selectedSurvey.date_work_done || "Date not recorded"} | Overall score: {selectedSurvey.overall_score != null ? `${Number(selectedSurvey.overall_score).toFixed(2)} / 5` : "No score recorded"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Quality Assurance Inspector</p><p className="font-medium">{selectedSurvey.inspector_name || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Work Order</p><p className="font-medium">{selectedSurvey.work_order || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Customer Name</p><p className="font-medium">{selectedSurvey.customer_name || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Location</p><p className="font-medium">{selectedSurvey.location || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Customer Type</p><p className="font-medium">{selectedSurvey.customer_type || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Worker Type</p><p className="font-medium">{selectedSurvey.job_done_by || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Contractor Name</p><p className="font-medium">{selectedSurvey.contractor_name || "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Field Team Members</p><p className="font-medium">{Array.isArray(selectedSurvey.field_team_members) && selectedSurvey.field_team_members.length ? selectedSurvey.field_team_members.join(", ") : "--"}</p></div>
              <div className="rounded border p-3"><p className="text-xs text-muted-foreground">Date Work Done</p><p className="font-medium">{selectedSurvey.date_work_done || "--"}</p></div>
            </div>

            {Object.keys(categoryGroups).length > 0 ? (
              Object.entries(categoryGroups).map(([category, responses]) => (
                <div key={category} className="space-y-3 rounded-lg border p-4">
                  <div className="flex items-center justify-between">
                    <p className="text-base font-semibold tracking-tight">{category}</p>
                    <Badge variant="secondary">{responses.length} saved response{responses.length === 1 ? "" : "s"}</Badge>
                  </div>
                  {responses.map((resp) => (
                    <div key={resp.question_number} className="rounded-md border bg-background p-4 space-y-2">
                      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Q{resp.question_number}</p>
                      <p className="text-sm font-semibold leading-snug">{resp.question_text || "--"}</p>
                      <div className="flex items-start gap-3 rounded bg-muted/30 px-3 py-2">
                        <span className="shrink-0 text-xs font-semibold uppercase tracking-wide text-muted-foreground pt-0.5">Score</span>
                        <div className="min-w-0"><InstallationScoreBadge score={resp.score} /></div>
                      </div>
                    </div>
                  ))}
                </div>
              ))
            ) : (
              <p className="text-sm text-muted-foreground">This assessment has no saved question responses. No zero score is assumed.</p>
            )}

            <div className="space-y-2">
              <h4 className="text-sm font-semibold text-muted-foreground">Action Points / Recommendations</h4>
              {Array.isArray(selectedSurvey.action_points) && selectedSurvey.action_points.length ? (
                <ul className="list-disc pl-5 text-sm">
                  {selectedSurvey.action_points.map((point, index) => (
                    <li key={index}>{point}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No action points recorded.</p>
              )}
            </div>

            <Button type="button" variant="outline" onClick={onCloseDetails}>Close Details</Button>
          </CardContent>
        </Card>
        </div>
      ) : null}
    </div>
  );
}
