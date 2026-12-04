import { useState } from "react";
import { Save } from "lucide-react";
import { PageHeader } from "@/components/common/PageHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FieldLabel, Input, Select, Textarea } from "@/components/ui/input";
import { Tabs } from "@/components/ui/tabs";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";

export function SettingsPage() {
  const { settings, updateSettings } = useWorkspaceState();
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState<
    "general" | "profile" | "preferences" | "platform"
  >("general");

  const [formState, setFormState] = useState(settings);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updateSettings(formState);
    showToast({
      title: "Settings saved",
      description: "Workspace preferences updated for the active session.",
      tone: "success",
    });
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        subtitle="Manage workspace configuration, profile details, preferences, and platform metadata."
      />

      <Tabs
        activeTab={activeTab}
        onChange={setActiveTab}
        items={[
          { id: "general", label: "General" },
          { id: "profile", label: "Profile" },
          { id: "preferences", label: "Preferences" },
          { id: "platform", label: "Platform Information" },
        ]}
      />

      <form onSubmit={handleSave} className="max-w-3xl space-y-6">
        {activeTab === "general" && (
          <div className="space-y-4 rounded-lg border border-border bg-card p-6">
            <h2 className="text-sm font-semibold text-foreground">General Workspace</h2>
            <div>
              <FieldLabel htmlFor="ws-name">Workspace Name</FieldLabel>
              <Input
                id="ws-name"
                value={formState.workspaceName}
                onChange={(e) =>
                  setFormState((s) => ({ ...s, workspaceName: e.target.value }))
                }
              />
            </div>

            <div>
              <FieldLabel htmlFor="ws-desc">Workspace Description</FieldLabel>
              <Textarea
                id="ws-desc"
                rows={3}
                value={formState.workspaceDescription}
                placeholder="Describe this workspace..."
                onChange={(e) =>
                  setFormState((s) => ({ ...s, workspaceDescription: e.target.value }))
                }
              />
            </div>

            <div>
              <FieldLabel htmlFor="ws-tz">Timezone</FieldLabel>
              <Select
                id="ws-tz"
                value={formState.timezone}
                onChange={(e) =>
                  setFormState((s) => ({ ...s, timezone: e.target.value }))
                }
              >
                <option value="UTC (Coordinated Universal Time)">
                  UTC (Coordinated Universal Time)
                </option>
                <option value="America/New_York (EST/EDT)">
                  America/New_York (EST/EDT)
                </option>
                <option value="Asia/Kolkata (IST)">Asia/Kolkata (IST)</option>
                <option value="Europe/London (GMT/BST)">
                  Europe/London (GMT/BST)
                </option>
              </Select>
            </div>

            <div className="pt-2">
              <Button type="submit" variant="primary" size="sm">
                <Save className="h-3.5 w-3.5" />
                <span>Save General Settings</span>
              </Button>
            </div>
          </div>
        )}

        {activeTab === "profile" && (
          <div className="space-y-4 rounded-lg border border-border bg-card p-6">
            <h2 className="text-sm font-semibold text-foreground">Profile Information</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <FieldLabel htmlFor="prof-name">Name</FieldLabel>
                <Input
                  id="prof-name"
                  value={formState.profileName}
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, profileName: e.target.value }))
                  }
                />
              </div>
              <div>
                <FieldLabel htmlFor="prof-email">Email</FieldLabel>
                <Input
                  id="prof-email"
                  type="email"
                  value={formState.profileEmail}
                  placeholder="you@company.com"
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, profileEmail: e.target.value }))
                  }
                />
              </div>
            </div>
            <div>
              <FieldLabel htmlFor="prof-role">Role</FieldLabel>
              <Input
                id="prof-role"
                value={formState.profileRole}
                onChange={(e) =>
                  setFormState((s) => ({ ...s, profileRole: e.target.value }))
                }
              />
            </div>
            <div className="pt-2">
              <Button type="submit" variant="primary" size="sm">
                <Save className="h-3.5 w-3.5" />
                <span>Update Profile</span>
              </Button>
            </div>
          </div>
        )}

        {activeTab === "preferences" && (
          <div className="space-y-5 rounded-lg border border-border bg-card p-6">
            <div className="space-y-3">
              <h2 className="text-sm font-semibold text-foreground">
                Notification Preferences
              </h2>
              {(
                [
                  {
                    key: "notifyOnFailure",
                    label: "Pipeline failure alerts",
                    desc: "Show immediate alerts when a pipeline execution halts.",
                  },
                  {
                    key: "notifyOnQualityWarn",
                    label: "Data quality warnings",
                    desc: "Notify when schema or null checks exceed warning thresholds.",
                  },
                  {
                    key: "weeklyDigest",
                    label: "Weekly platform summary",
                    desc: "Summarize dataset growth and pipeline reliability.",
                  },
                ] as const
              ).map((item) => (
                <label
                  key={item.key}
                  className="flex items-start justify-between gap-4 rounded-md border border-border bg-background p-3.5 cursor-pointer"
                >
                  <div>
                    <p className="text-xs font-medium text-foreground">{item.label}</p>
                    <p className="text-[11px] text-muted-foreground">{item.desc}</p>
                  </div>
                  <input
                    type="checkbox"
                    checked={formState[item.key]}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, [item.key]: e.target.checked }))
                    }
                    className="mt-1 h-4 w-4 accent-[#F46B25] cursor-pointer"
                  />
                </label>
              ))}
            </div>

            <div className="space-y-3 border-t border-border pt-4">
              <h2 className="text-sm font-semibold text-foreground">
                Display Preferences
              </h2>
              {(
                [
                  {
                    key: "compactTables",
                    label: "Compact table density",
                    desc: "Reduce vertical cell padding across data tables.",
                  },
                  {
                    key: "showInlineRowCounts",
                    label: "Show inline row counts",
                    desc: "Display record totals alongside dataset names.",
                  },
                ] as const
              ).map((item) => (
                <label
                  key={item.key}
                  className="flex items-start justify-between gap-4 rounded-md border border-border bg-background p-3.5 cursor-pointer"
                >
                  <div>
                    <p className="text-xs font-medium text-foreground">{item.label}</p>
                    <p className="text-[11px] text-muted-foreground">{item.desc}</p>
                  </div>
                  <input
                    type="checkbox"
                    checked={formState[item.key]}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, [item.key]: e.target.checked }))
                    }
                    className="mt-1 h-4 w-4 accent-[#F46B25] cursor-pointer"
                  />
                </label>
              ))}
            </div>

            <Button type="submit" variant="primary" size="sm">
              <Save className="h-3.5 w-3.5" />
              <span>Save Preferences</span>
            </Button>
          </div>
        )}

        {activeTab === "platform" && (
          <div className="space-y-4 rounded-lg border border-border bg-card p-6 text-xs">
            <div className="flex items-center justify-between border-b border-border pb-3">
              <h2 className="text-sm font-semibold text-foreground">
                Platform Information
              </h2>
              <Badge variant="cream" className="font-mono text-[10px]">
                Frontend Workspace
              </Badge>
            </div>

            <dl className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-md border border-border bg-background p-3.5">
                <dt className="text-muted-foreground">Application Version</dt>
                <dd className="mt-1 font-mono font-semibold text-foreground">v0.1.0</dd>
              </div>
              <div className="rounded-md border border-border bg-background p-3.5">
                <dt className="text-muted-foreground">Environment</dt>
                <dd className="mt-1 font-mono font-semibold text-foreground">
                  {import.meta.env.MODE}
                </dd>
              </div>
              <div className="rounded-md border border-border bg-background p-3.5 sm:col-span-2">
                <dt className="text-muted-foreground">Storage Configuration Overview</dt>
                <dd className="mt-1.5 space-y-1 font-mono text-[11px] text-foreground">
                  <p>Object Storage Target: MinIO (s3://lakehousex-raw, s3://lakehousex-processed)</p>
                  <p>Metadata &amp; Serving Target: PostgreSQL 16 (configured via environment)</p>
                  <p>Table Format Target: Apache Iceberg (Bronze / Silver / Gold layers)</p>
                </dd>
              </div>
            </dl>
          </div>
        )}
      </form>
    </div>
  );
}
