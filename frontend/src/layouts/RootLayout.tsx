import { Outlet } from "react-router-dom";

/**
 * Minimal structural root layout wrapper for Phase 1 routing setup.
 * Application shell, navigation, and page designs will be built in Phase 2+.
 */
export function RootLayout() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <main>
        <Outlet />
      </main>
    </div>
  );
}
