"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Download,
  History,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError } from "@/lib/api-client";
import {
  apiServices,
  type LeadActivityRecord,
  type LeadRecord,
  type LeadStatusValue,
  type PaginatedResponse,
} from "@/services/api";

const LEAD_STATUS_OPTIONS: ReadonlyArray<{ value: LeadStatusValue; label: string }> = [
  { value: "new_lead", label: "New Lead" },
  { value: "not_contacted", label: "Not Contacted" },
  { value: "contacted", label: "Contacted" },
  { value: "interested", label: "Interested" },
  { value: "demo_required", label: "Demo Required" },
  { value: "demo_given", label: "Demo Given" },
  { value: "follow_up", label: "Follow-up" },
  { value: "negotiation", label: "Negotiation" },
  { value: "advance_received", label: "Advance Received" },
  { value: "closed_won", label: "Closed Won" },
  { value: "closed_lost", label: "Closed Lost" },
];

interface CrmViewProps {
  mode?: "crm" | "saved";
}

export function CrmView({ mode = "crm" }: CrmViewProps) {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();

  const [data, setData] = useState<PaginatedResponse<LeadRecord> | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [reloadToken, setReloadToken] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create lead form state
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newContact, setNewContact] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newWebsite, setNewWebsite] = useState("");
  const [newDealAmount, setNewDealAmount] = useState("");
  const [newFollowUp, setNewFollowUp] = useState("");
  const [newNotes, setNewNotes] = useState("");
  const [isCreating, setIsCreating] = useState(false);

  // Selected lead drawer / activity history
  const [selectedLead, setSelectedLead] = useState<LeadRecord | null>(null);
  const [activities, setActivities] = useState<LeadActivityRecord[]>([]);
  const [loadedActKey, setLoadedActKey] = useState("");
  const [actReloadToken, setActReloadToken] = useState(0);
  const [noteText, setNoteText] = useState("");
  const [isAddingNote, setIsAddingNote] = useState(false);
  const [isExporting, setIsExporting] = useState(false);

  const requestKey = `${statusFilter}:${searchQuery}:${reloadToken}`;
  const isLoading = loadedKey !== requestKey;
  const actKey = selectedLead ? `${selectedLead.id}:${actReloadToken}` : "";
  const isLoadingActs = Boolean(selectedLead) && loadedActKey !== actKey;

  const withRefresh = useCallback(
    async <T,>(fn: () => Promise<T>): Promise<T> => {
      try {
        return await fn();
      } catch (err) {
        if (err instanceof ApiHttpError && err.status === 401) {
          const refreshed = await refreshSession();
          if (!refreshed) throw err;
          return await fn();
        }
        throw err;
      }
    },
    [refreshSession]
  );

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const res = await withRefresh(() =>
          apiServices.crm.listLeads({
            page: 1,
            pageSize: 50,
            status: statusFilter || undefined,
            q: searchQuery.trim() || undefined,
          })
        );
        if (!active) return;
        setData(res);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : t.errors.genericDesc);
      } finally {
        if (active) setLoadedKey(requestKey);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [requestKey, searchQuery, statusFilter, t.errors.genericDesc, withRefresh]);

  useEffect(() => {
    if (!selectedLead) return;
    let active = true;
    const loadActs = async () => {
      try {
        const res = await withRefresh(() => apiServices.crm.listActivities(selectedLead.id));
        if (!active) return;
        setActivities(res.items);
      } catch {
        if (!active) return;
        setActivities([]);
      } finally {
        if (active) setLoadedActKey(actKey);
      }
    };
    void loadActs();
    return () => {
      active = false;
    };
  }, [actKey, selectedLead, withRefresh]);

  const handleCreateLead = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setIsCreating(true);
    setNotice(null);
    try {
      const created = await withRefresh(() =>
        apiServices.crm.createLead({
          business_name: newName.trim(),
          contact_name: newContact.trim() || null,
          phone: newPhone.trim() || null,
          email: newEmail.trim() || null,
          website: newWebsite.trim() || null,
          deal_amount: newDealAmount ? Number(newDealAmount) : null,
          follow_up_date: newFollowUp ? new Date(newFollowUp).toISOString() : null,
          notes: newNotes.trim() || null,
          status: "new_lead",
        })
      );
      const dupWarning =
        created.possible_duplicates && created.possible_duplicates.length > 0
          ? ` Warning: ${created.possible_duplicates.length} similar lead(s) already exist.`
          : "";
      setNotice(`Created lead "${created.business_name}".${dupWarning}`);
      setNewName("");
      setNewContact("");
      setNewPhone("");
      setNewEmail("");
      setNewWebsite("");
      setNewDealAmount("");
      setNewFollowUp("");
      setNewNotes("");
      setShowCreate(false);
      setReloadToken((n) => n + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    } finally {
      setIsCreating(false);
    }
  };

  const handleStatusChange = async (lead: LeadRecord, nextStatus: LeadStatusValue) => {
    setNotice(null);
    try {
      const updated = await withRefresh(() =>
        apiServices.crm.updateLead(lead.id, { status: nextStatus })
      );
      setReloadToken((n) => n + 1);
      if (selectedLead?.id === lead.id) {
        setSelectedLead(updated);
        setActReloadToken((n) => n + 1);
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    }
  };

  const handleDeleteLead = async (lead: LeadRecord) => {
    setNotice(null);
    try {
      await withRefresh(() => apiServices.crm.deleteLead(lead.id));
      if (selectedLead?.id === lead.id) setSelectedLead(null);
      setReloadToken((n) => n + 1);
      setNotice(`Deleted lead "${lead.business_name}".`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedLead || !noteText.trim()) return;
    setIsAddingNote(true);
    try {
      await withRefresh(() =>
        apiServices.crm.addActivity(selectedLead.id, {
          activity_type: "note",
          note: noteText.trim(),
        })
      );
      setNoteText("");
      setActReloadToken((n) => n + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    } finally {
      setIsAddingNote(false);
    }
  };

  const handleExportCsv = async () => {
    setIsExporting(true);
    try {
      const { blob, filename } = await apiServices.crm.downloadExportCsv(
        statusFilter || undefined
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename ?? "local-falcon-leads.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    } finally {
      setIsExporting(false);
    }
  };

  const pageMeta = mode === "saved" ? t.modules.savedProspects : t.modules.crm;

  return (
    <div className="space-y-6">
      <PageHeader
        title={pageMeta.title}
        subtitle={pageMeta.subtitle}
        badge={data ? <Badge variant="outline">{data.total}</Badge> : null}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleExportCsv}
              disabled={isExporting}
            >
              {isExporting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{locale === "hi" ? "CSV निर्यात" : "Export CSV"}</span>
            </Button>
            <Button
              type="button"
              size="sm"
              onClick={() => setShowCreate((v) => !v)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>{locale === "hi" ? "नया लीड जोड़ें" : "Add Lead"}</span>
            </Button>
          </div>
        }
      />

      {showCreate ? (
        <Card>
          <CardHeader>
            <CardTitle>{locale === "hi" ? "नया CRM लीड" : "Create CRM Lead"}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateLead} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="lead-business-name">Business name *</Label>
                <Input
                  id="lead-business-name"
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-contact-name">Contact name</Label>
                <Input
                  id="lead-contact-name"
                  value={newContact}
                  onChange={(e) => setNewContact(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-phone">Phone</Label>
                <Input
                  id="lead-phone"
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-email">Email</Label>
                <Input
                  id="lead-email"
                  type="email"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-website">Website</Label>
                <Input
                  id="lead-website"
                  value={newWebsite}
                  onChange={(e) => setNewWebsite(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-deal">Deal amount (INR)</Label>
                <Input
                  id="lead-deal"
                  type="number"
                  min={0}
                  value={newDealAmount}
                  onChange={(e) => setNewDealAmount(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-followup">Follow-up date</Label>
                <Input
                  id="lead-followup"
                  type="date"
                  value={newFollowUp}
                  onChange={(e) => setNewFollowUp(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lead-notes">Notes</Label>
                <Input
                  id="lead-notes"
                  value={newNotes}
                  onChange={(e) => setNewNotes(e.target.value)}
                />
              </div>
              <div className="flex justify-end gap-2 sm:col-span-2">
                <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={isCreating}>
                  {isCreating ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                  <span>Save Lead</span>
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="search"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder={locale === "hi" ? "नाम, फोन या ईमेल खोजें…" : "Search name, phone, or email…"}
          className="max-w-xs"
        />
        <select
          aria-label="Filter leads by CRM status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-9 rounded-lg border border-border bg-card px-3 text-xs text-foreground"
        >
          <option value="">{locale === "hi" ? "सभी स्थिति" : "All 11 statuses"}</option>
          {LEAD_STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setReloadToken((n) => n + 1)}
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} aria-hidden="true" />
          <span>{t.common.retry}</span>
        </Button>
      </div>

      {notice ? (
        <div role="status" className="rounded-lg border border-blue-200 bg-accent-soft px-3.5 py-2 text-xs text-primary">
          {notice}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className={selectedLead ? "lg:col-span-7" : "lg:col-span-12"}>
          <Card>
            <CardContent className="p-0">
              {isLoading ? (
                <div className="space-y-3 p-5">
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                </div>
              ) : error ? (
                <div className="p-5">
                  <ErrorState
                    title={t.errors.genericTitle}
                    description={error}
                    onRetry={() => setReloadToken((n) => n + 1)}
                    retryLabel={t.common.retry}
                  />
                </div>
              ) : !data || data.items.length === 0 ? (
                <div className="p-6">
                  <EmptyState
                    icon={Users}
                    title={pageMeta.emptyTitle}
                    description={pageMeta.emptyDesc}
                    action={
                      <Button type="button" onClick={() => setShowCreate(true)}>
                        <Plus className="h-4 w-4" aria-hidden="true" />
                        <span>{locale === "hi" ? "नया लीड जोड़ें" : "Add Lead"}</span>
                      </Button>
                    }
                  />
                </div>
              ) : (
                <ul className="divide-y divide-border">
                  {data.items.map((lead) => (
                    <li
                      key={lead.id}
                      className={`flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between ${
                        selectedLead?.id === lead.id ? "bg-accent-soft/60" : ""
                      }`}
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="font-semibold text-sm text-foreground">
                          {lead.business_name}
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {[lead.contact_name, lead.phone, lead.email]
                            .filter(Boolean)
                            .join(" · ") || "No contact info"}
                          {lead.deal_amount !== null
                            ? ` · ₹${lead.deal_amount.toLocaleString("en-IN")}`
                            : ""}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          aria-label={`Status for ${lead.business_name}`}
                          value={lead.status}
                          onChange={(e) =>
                            handleStatusChange(lead, e.target.value as LeadStatusValue)
                          }
                          className="h-8 rounded-md border border-border bg-card px-2 text-xs"
                        >
                          {LEAD_STATUS_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => setSelectedLead(lead)}
                        >
                          <History className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{locale === "hi" ? "इतिहास" : "History"}</span>
                        </Button>
                        <Button
                          type="button"
                          size="icon-sm"
                          variant="ghost"
                          aria-label={`Delete ${lead.business_name}`}
                          onClick={() => handleDeleteLead(lead)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-red-700" aria-hidden="true" />
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>

        {selectedLead ? (
          <div className="lg:col-span-5">
            <Card className="sticky top-20">
              <CardHeader className="flex flex-row items-start justify-between gap-2 space-y-0">
                <div>
                  <CardTitle>{selectedLead.business_name}</CardTitle>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {selectedLead.status_label}
                  </p>
                </div>
                <Button
                  type="button"
                  size="icon-sm"
                  variant="ghost"
                  onClick={() => setSelectedLead(null)}
                  aria-label="Close lead history"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </Button>
              </CardHeader>
              <CardContent className="space-y-4">
                <form onSubmit={handleAddNote} className="flex gap-2">
                  <Input
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    placeholder={locale === "hi" ? "नोट जोड़ें…" : "Add call or follow-up note…"}
                    className="text-xs"
                  />
                  <Button type="submit" size="sm" disabled={isAddingNote || !noteText.trim()}>
                    Add
                  </Button>
                </form>

                {isLoadingActs ? (
                  <Skeleton className="h-20 w-full" />
                ) : activities.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No activity recorded yet.</p>
                ) : (
                  <ul className="max-h-72 space-y-2 overflow-y-auto pr-1 text-xs">
                    {activities.map((a) => (
                      <li key={a.id} className="rounded-lg border border-border bg-muted/30 p-2.5">
                        <div className="flex items-center justify-between">
                          <Badge variant="outline" className="text-[10px] capitalize">
                            {a.activity_type.replaceAll("_", " ")}
                          </Badge>
                          <span className="text-[10px] text-muted-foreground">
                            {new Date(a.created_at).toLocaleString()}
                          </span>
                        </div>
                        {a.note ? <p className="mt-1 text-foreground">{a.note}</p> : null}
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}
      </div>
    </div>
  );
}
