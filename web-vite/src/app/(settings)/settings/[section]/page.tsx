"use client";

import { useParams } from "next/navigation";
import SettingsPageContent from "@/components/settings/SettingsPageContent";

export default function SettingsSectionPage() {
  const params = useParams<{ section?: string | string[] }>();
  const raw = params?.section;
  const section = Array.isArray(raw) ? (raw[0] ?? "") : (raw ?? "");
  return <SettingsPageContent section={section} />;
}
