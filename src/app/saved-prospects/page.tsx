import type { Metadata } from "next";
import { CrmView } from "@/features/crm/crm-view";

export const metadata: Metadata = {
  title: "Saved Prospects — LOCAL FALCON V3",
};

export default function SavedProspectsPage() {
  return <CrmView mode="saved" />;
}
