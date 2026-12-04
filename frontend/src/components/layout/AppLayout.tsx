import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  ArrowDownToLine,
  BarChart3,
  Bell,
  Check,
  ChevronDown,
  ChevronRight,
  Database,
  ExternalLink,
  HelpCircle,
  History,
  Layers,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  ShieldCheck,
  Table2,
  TerminalSquare,
  User,
  Workflow,
  X,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { BrandLogo } from "@/components/common/BrandLogo";
import { StatusBadge } from "@/components/common/StatusBadge";
import { Modal } from "@/components/ui/modal";
import { useToast } from "@/hooks/useToast";
import { useWorkspaceState } from "@/hooks/useWorkspaceState";
import { cn } from "@/utils/cn";

interface SidebarLink {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
}

interface SidebarGroup {
  heading: string;
  items: SidebarLink[];
}

const SIDEBAR_GROUPS: SidebarGroup[] = [
  {
    heading: "Overview",
    items: [{ label: "Dashboard", to: "/app/dashboard", icon: LayoutDashboard }],
  },
  {
    heading: "Data Management",
    items: [
      { label: "Data Sources", to: "/app/sources", icon: Database },
      { label: "Ingestion", to: "/app/ingestion", icon: ArrowDownToLine },
      { label: "Datasets", to: "/app/datasets", icon: Table2 },
    ],
  },
  {
    heading: "Data Engineering",
    items: [
      { label: "Pipelines", to: "/app/pipelines", icon: Workflow },
      { label: "Data Layers", to: "/app/layers", icon: Layers },
      { label: "Data Quality", to: "/app/quality", icon: ShieldCheck },
    ],
  },
  {
    heading: "Analytics",
    items: [
      { label: "SQL Workspace", to: "/app/sql", icon: TerminalSquare },
      { label: "Analytics", to: "/app/analytics", icon: BarChart3 },
    ],
  },
  {
    heading: "System",
    items: [
      { label: "Execution History", to: "/app/runs", icon: History },
      { label: "Settings", to: "/app/settings", icon: Settings },
    ],
  },
];

function getRouteMeta(pathname: string): { group: string; title: string } {
  if (pathname.startsWith("/app/pipelines/")) {
    return { group: "Data Engineering", title: "Pipeline Details" };
  }
  for (const group of SIDEBAR_GROUPS) {
    for (const item of group.items) {
      if (pathname === item.to || pathname.startsWith(`${item.to}/`)) {
        return { group: group.heading, title: item.label };
      }
    }
  }
  return { group: "Overview", title: "Dashboard" };
}

export function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { datasets, pipelines, sources, activities, settings, updateSettings } =
    useWorkspaceState();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [workspaceOpen, setWorkspaceOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);

  const searchContainerRef = useRef<HTMLDivElement>(null);
  const notifRef = useRef<HTMLDivElement>(null);
  const workspaceRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  const routeMeta = getRouteMeta(location.pathname);

  useEffect(() => {
    setMobileMenuOpen(false);
    setNotifOpen(false);
    setWorkspaceOpen(false);
    setProfileOpen(false);
    setSearchFocused(false);
  }, [location.pathname]);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (searchContainerRef.current && !searchContainerRef.current.contains(target)) {
        setSearchFocused(false);
      }
      if (notifRef.current && !notifRef.current.contains(target)) {
        setNotifOpen(false);
      }
      if (workspaceRef.current && !workspaceRef.current.contains(target)) {
        setWorkspaceOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(target)) {
        setProfileOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  const searchResults = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    const results: Array<{ label: string; kind: string; to: string }> = [];

    datasets.forEach((ds) => {
      if (ds.name.toLowerCase().includes(q) || ds.layer.toLowerCase().includes(q)) {
        results.push({ label: ds.name, kind: `Dataset · ${ds.layer}`, to: "/app/datasets" });
      }
    });
    pipelines.forEach((p) => {
      if (p.name.toLowerCase().includes(q)) {
        results.push({ label: p.name, kind: "Pipeline", to: `/app/pipelines/${p.id}` });
      }
    });
    sources.forEach((s) => {
      if (s.name.toLowerCase().includes(q)) {
        results.push({ label: s.name, kind: `Source · ${s.type}`, to: "/app/sources" });
      }
    });
    SIDEBAR_GROUPS.forEach((g) =>
      g.items.forEach((item) => {
        if (item.label.toLowerCase().includes(q)) {
          results.push({ label: item.label, kind: "Page", to: item.to });
        }
      }),
    );

    return results.slice(0, 8);
  }, [searchQuery, datasets, pipelines, sources]);

  const workspaceOptions = ["Default Workspace", "Staging Lakehouse", "Analytics Sandbox"];

  const renderNavContent = (isMobile = false) => (
    <div className="flex h-full flex-col">
      <div
        className={cn(
          "flex h-16 items-center border-b border-border px-4",
          collapsed && !isMobile ? "justify-center px-2" : "justify-between",
        )}
      >
        <Link
          to="/app/dashboard"
          className="flex items-center gap-2.5 overflow-hidden rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {collapsed && !isMobile ? (
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-border bg-secondary font-mono text-xs font-bold text-primary-deep">
              LX
            </div>
          ) : (
            <BrandLogo />
          )}
        </Link>

        {!isMobile && (
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden h-7 w-7 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground lg:inline-flex cursor-pointer"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        )}

        {isMobile && (
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close navigation"
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border text-muted-foreground hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <nav aria-label="Application sidebar" className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
        {SIDEBAR_GROUPS.map((group) => (
          <div key={group.heading}>
            {(!collapsed || isMobile) && (
              <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/80">
                {group.heading}
              </p>
            )}
            <ul className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      title={collapsed && !isMobile ? item.label : undefined}
                      className={({ isActive }) =>
                        cn(
                          "group relative flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                          collapsed && !isMobile && "justify-center px-2",
                          isActive
                            ? "bg-secondary text-foreground border border-[#F3D5B5]"
                            : "text-muted-foreground hover:bg-surface hover:text-foreground border border-transparent",
                        )
                      }
                    >
                      {({ isActive }) => (
                        <>
                          <Icon
                            className={cn(
                              "h-4 w-4 shrink-0",
                              isActive
                                ? "text-primary-deep"
                                : "text-muted-foreground group-hover:text-foreground",
                            )}
                          />
                          {(!collapsed || isMobile) && (
                            <span className="truncate">{item.label}</span>
                          )}
                          {collapsed && !isMobile && (
                            <span className="pointer-events-none absolute left-full z-50 ml-2.5 hidden whitespace-nowrap rounded-md border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground shadow-md group-hover:block">
                              {item.label}
                            </span>
                          )}
                        </>
                      )}
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      <div className="border-t border-border p-3">
        <Link
          to="/"
          title={collapsed && !isMobile ? "Back to Landing Page" : undefined}
          className={cn(
            "flex items-center gap-2 rounded-md border border-border bg-background px-2.5 py-2 text-xs font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground",
            collapsed && !isMobile && "justify-center px-2",
          )}
        >
          <ExternalLink className="h-3.5 w-3.5 shrink-0 text-primary-deep" />
          {(!collapsed || isMobile) && <span>Landing Page</span>}
        </Link>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-border bg-card transition-all duration-200 lg:block",
          collapsed ? "w-[68px]" : "w-60",
        )}
      >
        <div className="sticky top-0 h-screen">{renderNavContent(false)}</div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#29251F]/30 backdrop-blur-[2px]"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-64 border-r border-border bg-card">
            {renderNavContent(true)}
          </aside>
        </div>
      )}

      {/* Main Content Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Minimal Top Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border bg-background/95 px-4 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-border bg-card text-foreground hover:bg-secondary lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className="min-w-0">
              <div className="hidden items-center gap-1.5 text-[11px] text-muted-foreground sm:flex">
                <span>LakeHouseX</span>
                <ChevronRight className="h-3 w-3" />
                <span>{routeMeta.group}</span>
                <ChevronRight className="h-3 w-3" />
                <span className="font-medium text-foreground">{routeMeta.title}</span>
              </div>
              <p className="truncate text-sm font-semibold text-foreground sm:hidden">
                {routeMeta.title}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-2.5">
            {/* Global Search */}
            <div ref={searchContainerRef} className="relative hidden md:block">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <input
                type="search"
                value={searchQuery}
                onFocus={() => setSearchFocused(true)}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setSearchFocused(true);
                }}
                placeholder="Search datasets, pipelines..."
                aria-label="Global search"
                className="h-8 w-52 rounded-md border border-border bg-card pl-8 pr-3 text-xs text-foreground placeholder:text-muted-foreground/80 focus:w-64 focus:border-primary-deep focus:outline-none focus:ring-2 focus:ring-ring transition-all"
              />
              {searchFocused && searchQuery.trim() && (
                <div className="absolute right-0 mt-1.5 w-72 overflow-hidden rounded-lg border border-border bg-card shadow-lg">
                  {searchResults.length > 0 ? (
                    <ul className="divide-y divide-border/70">
                      {searchResults.map((res, idx) => (
                        <li key={`${res.to}-${idx}`}>
                          <button
                            type="button"
                            onClick={() => {
                              navigate(res.to);
                              setSearchQuery("");
                              setSearchFocused(false);
                            }}
                            className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs hover:bg-secondary/70 cursor-pointer"
                          >
                            <span className="truncate font-medium text-foreground">
                              {res.label}
                            </span>
                            <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
                              {res.kind}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="px-3 py-3 text-xs text-muted-foreground">
                      No matching items found.
                    </p>
                  )}
                </div>
              )}
            </div>

            {/* Workspace Selector */}
            <div ref={workspaceRef} className="relative hidden sm:block">
              <button
                type="button"
                onClick={() => setWorkspaceOpen((o) => !o)}
                aria-expanded={workspaceOpen}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-card px-2.5 text-xs font-medium text-foreground transition-colors hover:bg-surface cursor-pointer"
              >
                <span className="h-2 w-2 rounded-full bg-primary-deep" />
                <span className="max-w-[130px] truncate">{settings.workspaceName}</span>
                <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
              </button>

              {workspaceOpen && (
                <div className="absolute right-0 mt-1.5 w-52 rounded-lg border border-border bg-card p-1 shadow-lg">
                  {workspaceOptions.map((ws) => (
                    <button
                      key={ws}
                      type="button"
                      onClick={() => {
                        updateSettings({ workspaceName: ws });
                        setWorkspaceOpen(false);
                        showToast({
                          title: `Switched to ${ws}`,
                          description: "Workspace context updated (mock session).",
                          tone: "info",
                        });
                      }}
                      className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs text-foreground hover:bg-secondary/70 cursor-pointer"
                    >
                      <span>{ws}</span>
                      {settings.workspaceName === ws && (
                        <Check className="h-3.5 w-3.5 text-primary-deep" />
                      )}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Notifications */}
            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="Notifications"
                aria-expanded={notifOpen}
                className="relative inline-flex h-8 w-8 items-center justify-center rounded-md border border-border bg-card text-muted-foreground transition-colors hover:bg-surface hover:text-foreground cursor-pointer"
              >
                <Bell className="h-4 w-4" />
                <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-primary-deep" />
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-1.5 w-80 overflow-hidden rounded-lg border border-border bg-card shadow-lg">
                  <div className="flex items-center justify-between border-b border-border bg-surface px-3.5 py-2.5">
                    <span className="text-xs font-semibold text-foreground">
                      Platform Notifications
                    </span>
                    <span className="font-mono text-[10px] text-muted-foreground">
                      Recent
                    </span>
                  </div>
                  <div className="max-h-72 divide-y divide-border overflow-y-auto">
                    {activities.length === 0 ? (
                      <p className="px-3.5 py-6 text-center text-xs text-muted-foreground">
                        No notifications yet.
                      </p>
                    ) : (
                      activities.slice(0, 4).map((act) => (
                        <div key={act.id} className="px-3.5 py-2.5 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-foreground truncate">
                              {act.title}
                            </span>
                            <StatusBadge status={act.status} />
                          </div>
                          <p className="mt-1 text-[11px] text-muted-foreground">
                            {act.detail}
                          </p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Help */}
            <button
              type="button"
              onClick={() => setHelpOpen(true)}
              aria-label="Platform help"
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-border bg-card text-muted-foreground transition-colors hover:bg-surface hover:text-foreground cursor-pointer"
            >
              <HelpCircle className="h-4 w-4" />
            </button>

            {/* User Profile Dropdown */}
            <div ref={profileRef} className="relative">
              <button
                type="button"
                onClick={() => setProfileOpen((o) => !o)}
                aria-label="User profile menu"
                aria-expanded={profileOpen}
                className="inline-flex h-8 items-center gap-2 rounded-md border border-border bg-card px-2 text-xs font-medium text-foreground transition-colors hover:bg-surface cursor-pointer"
              >
                <div className="flex h-5 w-5 items-center justify-center rounded-full bg-secondary font-mono text-[10px] font-semibold text-primary-deep">
                  {settings.profileName
                    .split(" ")
                    .map((n) => n[0])
                    .join("")
                    .slice(0, 2)
                    .toUpperCase()}
                </div>
                <span className="hidden xl:inline">{settings.profileName}</span>
                <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
              </button>

              {profileOpen && (
                <div className="absolute right-0 mt-1.5 w-56 overflow-hidden rounded-lg border border-border bg-card shadow-lg">
                  <div className="border-b border-border bg-surface px-3.5 py-2.5">
                    <p className="text-xs font-semibold text-foreground">
                      {settings.profileName}
                    </p>
                    <p className="truncate text-[11px] text-muted-foreground">
                      {settings.profileEmail}
                    </p>
                  </div>
                  <div className="p-1">
                    <Link
                      to="/app/settings"
                      className="flex items-center gap-2 rounded-md px-2.5 py-2 text-xs text-foreground hover:bg-secondary/70"
                    >
                      <User className="h-3.5 w-3.5 text-muted-foreground" />
                      <span>Profile &amp; Preferences</span>
                    </Link>
                    <Link
                      to="/app/runs"
                      className="flex items-center gap-2 rounded-md px-2.5 py-2 text-xs text-foreground hover:bg-secondary/70"
                    >
                      <Activity className="h-3.5 w-3.5 text-muted-foreground" />
                      <span>Execution History</span>
                    </Link>
                    <Link
                      to="/"
                      className="flex items-center gap-2 rounded-md px-2.5 py-2 text-xs text-foreground hover:bg-secondary/70"
                    >
                      <ExternalLink className="h-3.5 w-3.5 text-muted-foreground" />
                      <span>Back to Landing Page</span>
                    </Link>
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>

      {/* Help Modal */}
      <Modal
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        title="LakeHouseX Workspace Guide"
        description="Frontend simulation overview and navigation shortcuts."
        maxWidthClass="max-w-lg"
      >
        <div className="space-y-4 text-xs leading-relaxed text-muted-foreground">
          <p>
            Welcome to the <strong className="text-foreground">LakeHouseX</strong>{" "}
            application interface. All datasets, sources, ingestion workflows,
            pipeline builders, SQL queries, and execution logs operate on consistent
            frontend mock state.
          </p>
          <div className="rounded-lg border border-border bg-surface p-3.5 space-y-2">
            <p className="font-semibold text-foreground">Quick Tips</p>
            <ul className="list-disc pl-4 space-y-1">
              <li>Use <strong className="text-foreground">Connect Source</strong> to upload a CSV or JSON file (or configure a REST API).</li>
              <li>Run <strong className="text-foreground">Upload New Data</strong> in Ingestion to land your source into Bronze, Silver, or Gold datasets.</li>
              <li>Inspect uploaded datasets and run SQL queries against them in <strong className="text-foreground">Datasets</strong> and <strong className="text-foreground">SQL Workspace</strong>.</li>
              <li>Create and edit stage workflows in <strong className="text-foreground">Pipelines</strong>.</li>
            </ul>
          </div>
        </div>
      </Modal>
    </div>
  );
}
