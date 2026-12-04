import { BrowserRouter } from "react-router-dom";
import { ToastProvider } from "@/hooks/ToastProvider";
import { WorkspaceProvider } from "@/hooks/WorkspaceProvider";
import { AppRoutes } from "@/routes/AppRoutes";

export function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <WorkspaceProvider>
          <AppRoutes />
        </WorkspaceProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}

export default App;
