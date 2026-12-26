import type { Metadata } from "next";
import { CrmView } from "@/features/crm/crm-view";

export const metadata: Metadata = {
  title: "CRM — LOCAL FALCON V3",
};

export default function CrmPage() {
  return <CrmView mode="crm" />;
}
