"use client";

import { useParams } from "next/navigation";
import LegacyWatchingSession from "@/components/reading/workspace/LegacyWatchingSession";

export default function WatchingPage() {
  const params = useParams<{ sessionId?: string | string[] }>();
  const raw = params?.sessionId;
  const sessionId = Array.isArray(raw) ? (raw[0] ?? "") : (raw ?? "");
  return <LegacyWatchingSession sessionId={sessionId} />;
}
