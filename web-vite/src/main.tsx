import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import "./styles/fonts.css";
import "./app/globals.css";
import "./features/ui-layout/classic/classic.css";
import "./features/ui-layout/modern/modern.css";

import MotionProvider from "@/components/common/MotionProvider";
import ToastViewport from "@/components/common/ToastViewport";
import SettingsReturnTracker from "@/components/settings/SettingsReturnTracker";
import { WorkspaceNavigation } from "@/components/workspaces/WorkspaceNavigation";
import { AppShellProvider } from "@/context/AppShellContext";
import { I18nClientBridge } from "@/i18n/I18nClientBridge";
import { AppRouter } from "./router";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <AppShellProvider>
        <SettingsReturnTracker />
        <WorkspaceNavigation />
        <MotionProvider>
          <I18nClientBridge>
            <AppRouter />
          </I18nClientBridge>
        </MotionProvider>
        <ToastViewport />
      </AppShellProvider>
    </BrowserRouter>
  </StrictMode>,
);
