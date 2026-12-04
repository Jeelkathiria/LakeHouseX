import { BrowserRouter, Route, Routes } from "react-router-dom";
import { RootLayout } from "@/layouts/RootLayout";

function FoundationPlaceholder() {
  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <p className="text-sm text-muted-foreground">
        LakeHouseX — Project Foundation Ready
      </p>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<RootLayout />}>
          <Route index element={<FoundationPlaceholder />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
