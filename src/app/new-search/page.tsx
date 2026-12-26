import type { Metadata } from "next";
import { NewSearchView } from "@/features/search/new-search-view";

export const metadata: Metadata = {
  title: "New Search — LOCAL FALCON V3",
};

export default function NewSearchPage() {
  return <NewSearchView />;
}
