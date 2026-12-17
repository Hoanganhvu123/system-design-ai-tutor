import React, { Suspense, lazy } from "react";
import { Navigate, Outlet, Route, Routes, useLocation, useParams } from "react-router-dom";
import { parseAuthEnabled } from "@/shared/api/client";

import AdminLayout from "./app/(admin)/layout";
import AuthLayout from "./app/(auth)/layout";
import SettingsRouteLayout from "./app/(settings)/layout";
import SettingsLayout from "./app/(settings)/settings/layout";
import UtilityLayout from "./app/(utility)/layout";
import AgentsLayout from "./app/(utility)/agents/layout";
import MemoryLayout from "./app/(utility)/memory/layout";
import SpaceLayout from "./app/(utility)/space/layout";
import WorkspaceLayout from "./app/(workspace)/layout";
import NotesLayout from "./app/(workspace)/co-writer/layout";
import LearningLayout from "./app/(workspace)/learning/layout";
import MasteryLayout from "./app/(workspace)/learning/mastery/layout";
import MasteryStudyLayout from "./app/(workspace)/learning/mastery/[pathId]/sessions/layout";
import ReadingLayout from "./app/(workspace)/learning/reading/layout";

const HandoffPage = lazy(() => import("./app/handoff/page"));
const AdminUsersPage = lazy(() => import("./app/(admin)/admin/users/page"));
const LoginPage = lazy(() => import("./app/(auth)/login/page"));
const RegisterPage = lazy(() => import("./app/(auth)/register/page"));

const SettingsPage = lazy(() => import("./app/(settings)/settings/page"));
const SettingsSectionPage = lazy(() => import("./app/(settings)/settings/[section]/page"));

const SettingsProgressPage = lazy(() => import("./app/(utility)/settings/progress/page"));
const AgentsPage = lazy(() => import("./app/(utility)/agents/page"));
const AvatarPreviewPage = lazy(() => import("./app/(utility)/avatar-preview/page"));
const KnowledgeBasesPage = lazy(() => import("./app/(utility)/knowledge-bases/page"));
const KnowledgeBaseDetailPage = lazy(() => import("./app/(utility)/knowledge-bases/[kbName]/page"));
const MemoryPage = lazy(() => import("./app/(utility)/memory/page"));
const MemoryGraphPage = lazy(() => import("./app/(utility)/memory/graph/page"));
const MemoryL1Page = lazy(() => import("./app/(utility)/memory/l1/page"));
const MemoryL2Page = lazy(() => import("./app/(utility)/memory/l2/page"));
const MemoryL2SurfacePage = lazy(() => import("./app/(utility)/memory/l2/[surface]/page"));
const MemoryL3Page = lazy(() => import("./app/(utility)/memory/l3/page"));
const MemoryL3SlotPage = lazy(() => import("./app/(utility)/memory/l3/[slot]/page"));
const MemoryResolvePage = lazy(() => import("./app/(utility)/memory/resolve/page"));
const NotebooksPage = lazy(() => import("./app/(utility)/notebooks/page"));
const NotebookDetailPage = lazy(() => import("./app/(utility)/notebooks/[notebookId]/page"));
const PersonalizationPage = lazy(() => import("./app/(utility)/personalization/page"));
const ProfilePage = lazy(() => import("./app/(utility)/profile/page"));
const SessionHandoffPage = lazy(() => import("./app/(utility)/session-handoff/page"));
const SpacePage = lazy(() => import("./app/(utility)/space/page"));
const SpaceChatHistoryPage = lazy(() => import("./app/(utility)/space/chat-history/page"));
const SpaceCliAppsPage = lazy(() => import("./app/(utility)/space/cli-apps/page"));
const SpaceJournalPage = lazy(() => import("./app/(utility)/space/journal/page"));
const SpaceMcpPage = lazy(() => import("./app/(utility)/space/mcp/page"));
const SpacePersonasPage = lazy(() => import("./app/(utility)/space/personas/page"));
const SpaceQuestionsPage = lazy(() => import("./app/(utility)/space/questions/page"));
const SpaceSkillsPage = lazy(() => import("./app/(utility)/space/skills/page"));

const CalendarPage = lazy(() => import("./app/(workspace)/calendar/page"));
const ChatPage = lazy(() => import("./app/(workspace)/chat/page"));
const ChatSessionPage = lazy(() => import("./app/(workspace)/chat/[sessionId]/page"));
const CoWriterPage = lazy(() => import("./app/(workspace)/co-writer/page"));
const CoWriterDocPage = lazy(() => import("./app/(workspace)/co-writer/[docId]/page"));
const KanbanPage = lazy(() => import("./app/(workspace)/kanban/page"));
const LearningPage = lazy(() => import("./app/(workspace)/learning/page"));
const LearningNewPage = lazy(() => import("./app/(workspace)/learning/new/page"));
const LearningPracticePage = lazy(() => import("./app/(workspace)/learning/practice/page"));
const BooksPage = lazy(() => import("./app/(workspace)/learning/books/page"));
const BookDetailPage = lazy(() => import("./app/(workspace)/learning/books/[bookId]/page"));
const BookPageDetailPage = lazy(() => import("./app/(workspace)/learning/books/[bookId]/pages/[pageId]/page"));
const MasteryPage = lazy(() => import("./app/(workspace)/learning/mastery/page"));
const MasteryPathPage = lazy(() => import("./app/(workspace)/learning/mastery/[pathId]/page"));
const MasterySessionsPage = lazy(() => import("./app/(workspace)/learning/mastery/[pathId]/sessions/page"));
const MasterySessionDetailPage = lazy(() => import("./app/(workspace)/learning/mastery/[pathId]/sessions/[sessionId]/page"));
const ReadingPage = lazy(() => import("./app/(workspace)/learning/reading/page"));
const ReadingMaterialsPage = lazy(() => import("./app/(workspace)/learning/reading/materials/page"));
const ReadingFolderPageRoute = lazy(() => import("./app/(workspace)/learning/reading/folders/[folderId]/page"));
const ReadingWorkspacePage = lazy(() => import("./app/(workspace)/learning/reading/[workspaceId]/page"));
const ReadingSessionsPage = lazy(() => import("./app/(workspace)/learning/reading/[workspaceId]/sessions/page"));
const ReadingSessionDetailPage = lazy(() => import("./app/(workspace)/learning/reading/[workspaceId]/sessions/[sessionId]/page"));
const WatchingPage = lazy(() => import("./app/(workspace)/learning/watching/page"));
const WatchingSessionPage = lazy(() => import("./app/(workspace)/learning/watching/[sessionId]/page"));
const PartnersPage = lazy(() => import("./app/(workspace)/partners/page"));
const PartnersNewPage = lazy(() => import("./app/(workspace)/partners/new/page"));
const PartnerGroupsNewPage = lazy(() => import("./app/(workspace)/partners/groups/new/page"));
const PartnerGroupDetailPage = lazy(() => import("./app/(workspace)/partners/groups/[groupId]/page"));
const PartnerDetailPage = lazy(() => import("./app/(workspace)/partners/[partnerId]/page"));
const AnatomyPage = lazy(() => import("./app/(workspace)/anatomy/page"));
const PdfStudioPage = lazy(() => import("./app/(workspace)/pdf-studio/page"));
const SystemDesignPage = lazy(() => import("./app/(workspace)/system-design/page"));
const WhisperPage = lazy(() => import("./app/(workspace)/whisper/page"));

const AUTH_ENABLED = parseAuthEnabled(
  process.env.DEEPTUTOR_AUTH_ENABLED ?? process.env.NEXT_PUBLIC_AUTH_ENABLED,
);

function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : undefined;
}

function isTokenValid(token: string | undefined): boolean {
  if (!token) return false;
  const parts = token.split(".");
  if (parts.length !== 3) return false;
  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const payload = JSON.parse(atob(padded)) as { exp?: number };
    if (payload.exp && Date.now() >= payload.exp * 1000) return false;
    return true;
  } catch {
    return false;
  }
}

function AuthGate({ children }: { children: React.ReactNode }) {
  const location = useLocation();
  if (!AUTH_ENABLED) return <>{children}</>;

  const { pathname, search } = location;
  if (
    pathname.startsWith("/login") ||
    pathname.startsWith("/register") ||
    pathname === "/handoff"
  ) {
    return <>{children}</>;
  }

  const token = readCookie("dt_token");
  if (!isTokenValid(token)) {
    const next = encodeURIComponent(`${pathname}${search}`);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  return <>{children}</>;
}

function LayoutOutlet({
  Layout,
}: {
  Layout: React.ComponentType<{ children: React.ReactNode }>;
}) {
  return (
    <Layout>
      <Suspense fallback={null}>
        <Outlet />
      </Suspense>
    </Layout>
  );
}

function RedirectPreservingQuery({ to }: { to: string }) {
  const location = useLocation();
  return <Navigate to={`${to}${location.search}${location.hash}`} replace />;
}

function PrefixRedirect({ prefix }: { prefix: string }) {
  const location = useLocation();
  const params = useParams<{ "*": string }>();
  const rest = params["*"] ? `/${params["*"]}` : "";
  return (
    <Navigate
      to={`${prefix}${rest}${location.search}${location.hash}`}
      replace
    />
  );
}

function MasteryStudyRedirect({ withSession = false }: { withSession?: boolean }) {
  const location = useLocation();
  const { pathId = "", sessionId = "" } = useParams<{
    pathId?: string;
    sessionId?: string;
  }>();
  const target = withSession
    ? `/learning/mastery/${pathId}/sessions/${sessionId}`
    : `/learning/mastery/${pathId}/sessions`;
  return <Navigate to={`${target}${location.search}${location.hash}`} replace />;
}

function NotFoundPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--background)] px-6 text-center text-[var(--foreground)]">
      <div>
        <h1 className="text-2xl font-semibold">404</h1>
        <p className="mt-2 text-sm text-[var(--muted-foreground)]">
          Page not found.
        </p>
      </div>
    </div>
  );
}

export function AppRouter() {
  return (
    <AuthGate>
      <Suspense fallback={null}>
        <Routes>
          <Route path="/handoff" element={<HandoffPage />} />

          <Route element={<LayoutOutlet Layout={AdminLayout} />}>
            <Route path="/admin/users" element={<AdminUsersPage />} />
          </Route>

          <Route element={<LayoutOutlet Layout={AuthLayout} />}>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
          </Route>

          {/* /settings/progress belongs to UtilityLayout, not SettingsLayout */}
          <Route element={<LayoutOutlet Layout={UtilityLayout} />}>
            <Route path="/settings/progress" element={<SettingsProgressPage />} />

            <Route path="/agents" element={<LayoutOutlet Layout={AgentsLayout} />}>
              <Route index element={<AgentsPage />} />
            </Route>
            <Route path="/avatar-preview" element={<AvatarPreviewPage />} />
            <Route path="/knowledge-bases" element={<KnowledgeBasesPage />} />
            <Route path="/knowledge-bases/:kbName" element={<KnowledgeBaseDetailPage />} />

            <Route path="/memory" element={<LayoutOutlet Layout={MemoryLayout} />}>
              <Route index element={<MemoryPage />} />
              <Route path="graph" element={<MemoryGraphPage />} />
              <Route path="l1" element={<MemoryL1Page />} />
              <Route path="l2" element={<MemoryL2Page />} />
              <Route path="l2/:surface" element={<MemoryL2SurfacePage />} />
              <Route path="l3" element={<MemoryL3Page />} />
              <Route path="l3/:slot" element={<MemoryL3SlotPage />} />
              <Route path="resolve" element={<MemoryResolvePage />} />
            </Route>

            <Route path="/notebooks" element={<NotebooksPage />} />
            <Route path="/notebooks/:notebookId" element={<NotebookDetailPage />} />
            <Route path="/personalization" element={<PersonalizationPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/session-handoff" element={<SessionHandoffPage />} />

            <Route path="/space" element={<LayoutOutlet Layout={SpaceLayout} />}>
              <Route index element={<SpacePage />} />
              <Route path="chat-history" element={<SpaceChatHistoryPage />} />
              <Route path="cli-apps" element={<SpaceCliAppsPage />} />
              <Route path="journal" element={<SpaceJournalPage />} />
              <Route path="mcp" element={<SpaceMcpPage />} />
              <Route path="personas" element={<SpacePersonasPage />} />
              <Route path="questions" element={<SpaceQuestionsPage />} />
              <Route path="skills" element={<SpaceSkillsPage />} />
            </Route>
          </Route>

          <Route element={<LayoutOutlet Layout={SettingsRouteLayout} />}>
            <Route element={<LayoutOutlet Layout={SettingsLayout} />}>
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/settings/:section" element={<SettingsSectionPage />} />
            </Route>
          </Route>

          <Route element={<LayoutOutlet Layout={WorkspaceLayout} />}>
            <Route path="/" element={<RedirectPreservingQuery to="/chat" />} />
            <Route path="/calendar" element={<CalendarPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/chat/:sessionId" element={<ChatSessionPage />} />

            <Route path="/co-writer" element={<LayoutOutlet Layout={NotesLayout} />}>
              <Route index element={<CoWriterPage />} />
              <Route path=":docId" element={<CoWriterDocPage />} />
            </Route>

            <Route path="/kanban" element={<KanbanPage />} />

            <Route path="/learning" element={<LayoutOutlet Layout={LearningLayout} />}>
              <Route index element={<LearningPage />} />
              <Route path="new" element={<LearningNewPage />} />
              <Route path="practice" element={<LearningPracticePage />} />
              <Route path="books" element={<BooksPage />} />
              <Route path="books/:bookId" element={<BookDetailPage />} />
              <Route path="books/:bookId/pages/:pageId" element={<BookPageDetailPage />} />

              <Route path="mastery" element={<LayoutOutlet Layout={MasteryLayout} />}>
                <Route index element={<MasteryPage />} />
                <Route path=":pathId" element={<MasteryPathPage />} />
                <Route
                  path=":pathId/sessions"
                  element={<LayoutOutlet Layout={MasteryStudyLayout} />}
                >
                  <Route index element={<MasterySessionsPage />} />
                  <Route path=":sessionId" element={<MasterySessionDetailPage />} />
                </Route>
              </Route>

              <Route path="reading" element={<LayoutOutlet Layout={ReadingLayout} />}>
                <Route index element={<ReadingPage />} />
                <Route path="materials" element={<ReadingMaterialsPage />} />
                <Route path="folders/:folderId" element={<ReadingFolderPageRoute />} />
                <Route path=":workspaceId" element={<ReadingWorkspacePage />} />
                <Route path=":workspaceId/sessions" element={<ReadingSessionsPage />} />
                <Route path=":workspaceId/sessions/:sessionId" element={<ReadingSessionDetailPage />} />
              </Route>

              <Route path="watching" element={<WatchingPage />} />
              <Route path="watching/:sessionId" element={<WatchingSessionPage />} />
            </Route>

            <Route path="/partners" element={<PartnersPage />} />
            <Route path="/partners/new" element={<PartnersNewPage />} />
            <Route path="/partners/groups" element={<NotFoundPage />} />
            <Route path="/partners/groups/new" element={<PartnerGroupsNewPage />} />
            <Route path="/partners/groups/:groupId" element={<PartnerGroupDetailPage />} />
            <Route path="/partners/:partnerId" element={<PartnerDetailPage />} />

            <Route path="/anatomy" element={<AnatomyPage />} />
            <Route path="/pdf-studio" element={<PdfStudioPage />} />
            <Route path="/system-design" element={<SystemDesignPage />} />
            <Route path="/whisper" element={<WhisperPage />} />
          </Route>

          {/* Legacy compatibility redirects */}
          <Route path="/notebook/*" element={<PrefixRedirect prefix="/notebooks" />} />
          <Route path="/notebook" element={<RedirectPreservingQuery to="/notebooks" />} />
          <Route path="/mastery/:pathId/study" element={<MasteryStudyRedirect />} />
          <Route
            path="/mastery/:pathId/study/:sessionId"
            element={<MasteryStudyRedirect withSession />}
          />
          <Route path="/books" element={<RedirectPreservingQuery to="/learning/books" />} />
          <Route path="/books/*" element={<PrefixRedirect prefix="/learning/books" />} />
          <Route path="/mastery" element={<RedirectPreservingQuery to="/learning/mastery" />} />
          <Route path="/mastery/*" element={<PrefixRedirect prefix="/learning/mastery" />} />
          <Route path="/reading" element={<RedirectPreservingQuery to="/learning/reading" />} />
          <Route path="/reading/*" element={<PrefixRedirect prefix="/learning/reading" />} />
          <Route path="/watching" element={<RedirectPreservingQuery to="/learning/watching" />} />
          <Route path="/watching/*" element={<PrefixRedirect prefix="/learning/watching" />} />

          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </Suspense>
    </AuthGate>
  );
}
