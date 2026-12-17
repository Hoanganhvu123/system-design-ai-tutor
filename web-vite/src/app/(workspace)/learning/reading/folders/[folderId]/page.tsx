"use client";

import { useParams } from "next/navigation";
import { ReadingFolderPage } from "@/components/reading/library/ReadingFolder";

export default function ImmersiveReadingFolderRoute() {
  const params = useParams<{ folderId?: string | string[] }>();
  const raw = params?.folderId;
  const folderId = Array.isArray(raw) ? (raw[0] ?? "") : (raw ?? "");
  return <ReadingFolderPage folderId={decodeURIComponent(folderId)} />;
}
