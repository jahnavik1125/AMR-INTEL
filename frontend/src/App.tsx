import React, { useEffect, useState } from "react";
import {
  BrowserRouter,
  MemoryRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import { AnimatePresence, motion, MotionConfig } from "framer-motion";
import { ThemeProvider } from "./context/ThemeContext";
import { api } from "./services/api";
import type { SystemHealthResponse } from "./types/api";
import { GeminiCopilotDrawer } from "./components/ai/GeminiCopilotDrawer";
import { SidebarNav, type NavTab } from "./components/layout/SidebarNav";
import { TopBar } from "./components/layout/TopBar";
import { AiStudioPage } from "./pages/AiStudioPage";
import { CommandOverviewPage } from "./pages/CommandOverviewPage";
import { EarlyWarningPage } from "./pages/EarlyWarningPage";
import { LandingPage } from "./pages/LandingPage";
import { PipelineArchitecturePage } from "./pages/PipelineArchitecturePage";
import { SurveillanceLabPage } from "./pages/SurveillanceLabPage";

const TAB_TITLES: Record<NavTab, string> = {
  overview: "Command Overview",
  surveillance: "Surveillance Lab",
  alerts: "Early Warning Queue",
  pipeline: "System Architecture & Data Ops",
  ai: "Gemini AMR Copilot",
};

const VALID_TABS: NavTab[] = ["overview", "surveillance", "alerts", "pipeline", "ai"];

const DashboardShell: React.FC<{
  health: SystemHealthResponse | null;
  onRefreshHealth: () => void;
}> = ({ health, onRefreshHealth }) => {
  const { section } = useParams<{ section?: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  const [copilotOpen, setCopilotOpen] = useState(false);

  const activeTab: NavTab = VALID_TABS.includes(section as NavTab)
    ? (section as NavTab)
    : "overview";

  const aiConnectionStatus = health?.ai_connection_status ?? "GEMINI_NOT_CONFIGURED";
  const fromPortal = Boolean((location.state as { fromPortal?: boolean } | null)?.fromPortal);

  return (
    <motion.div
      initial={
        fromPortal
          ? { opacity: 0, scale: 0.978 }
          : { opacity: 0 }
      }
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: fromPortal ? 0.55 : 0.28, ease: [0.22, 1, 0.36, 1] }}
      className="relative flex min-h-screen w-full flex-col overflow-x-clip lg:flex-row"
    >
      {/* Subtle animated ambient clinical aurora */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-10 overflow-hidden"
      >
        <div className="ambient-orb absolute -left-24 -top-24 h-96 w-96 rounded-full bg-cyan-500/10 blur-3xl dark:bg-cyan-400/10" />
        <div
          className="ambient-orb absolute -right-24 top-1/4 h-96 w-96 rounded-full bg-emerald-500/10 blur-3xl dark:bg-emerald-400/10"
          style={{ animationDelay: "4s" }}
        />
      </div>

      <SidebarNav
        activeTab={activeTab}
        onSelectTab={(tab) => navigate(`/app/${tab}`)}
        onBackHome={() => navigate("/")}
        health={health}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-x-clip">
        <TopBar
          title={TAB_TITLES[activeTab]}
          health={health}
          onRefreshHealth={onRefreshHealth}
          onOpenCopilot={() => setCopilotOpen(true)}
        />

        <main className="mx-auto w-full max-w-[1440px] min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-8">
          <AnimatePresence mode="wait">
            {activeTab === "overview" && (
              <CommandOverviewPage
                key="overview"
                onNavigateAlerts={() => navigate("/app/alerts")}
              />
            )}
            {activeTab === "surveillance" && <SurveillanceLabPage key="surveillance" />}
            {activeTab === "alerts" && <EarlyWarningPage key="alerts" />}
            {activeTab === "pipeline" && (
              <PipelineArchitecturePage key="pipeline" health={health} />
            )}
            {activeTab === "ai" && (
              <AiStudioPage key="ai" aiConnectionStatus={aiConnectionStatus} />
            )}
          </AnimatePresence>
        </main>
      </div>

      <GeminiCopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        aiConnectionStatus={aiConnectionStatus}
      />
    </motion.div>
  );
};

const AppRoutes: React.FC = () => {
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);

  const loadHealth = async () => {
    try {
      const h = await api.getHealth();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  };

  useEffect(() => {
    loadHealth();
  }, []);

  return (
    <Routes>
      <Route path="/" element={<LandingPage health={health} />} />
      <Route path="/app" element={<Navigate to="/app/overview" replace />} />
      <Route
        path="/app/:section"
        element={<DashboardShell health={health} onRefreshHealth={loadHealth} />}
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
};

export const App: React.FC<{ initialEntries?: string[] }> = ({ initialEntries }) => (
  <MotionConfig reducedMotion="user">
    <ThemeProvider>
      {initialEntries ? (
        <MemoryRouter initialEntries={initialEntries}>
          <AppRoutes />
        </MemoryRouter>
      ) : (
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      )}
    </ThemeProvider>
  </MotionConfig>
);

export default App;
