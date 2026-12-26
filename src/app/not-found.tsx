import Link from "next/link";
import { Compass } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-xl py-16">
      <EmptyState
        icon={Compass}
        title="Page not found"
        description="The requested route does not exist in LOCAL FALCON V3."
        action={
          <Button asChild>
            <Link href="/">Back to Overview</Link>
          </Button>
        }
      />
    </div>
  );
}
