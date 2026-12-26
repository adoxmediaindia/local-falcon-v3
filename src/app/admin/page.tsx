import type { Metadata } from "next";
import { AdminView } from "@/features/admin/admin-view";

export const metadata: Metadata = {
  title: "Admin Panel — LOCAL FALCON V3",
};

export default function AdminPage() {
  return <AdminView />;
}
