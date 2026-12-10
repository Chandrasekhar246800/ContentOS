import { ApiStatusPanel } from "@/components/api-status-panel";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function HomePage(): React.ReactElement {
  return (
    <main className="mx-auto max-w-4xl space-y-6 px-6 py-12">
      <header className="space-y-2 border-b border-border pb-6">
        <div className="flex items-center gap-2">
          <Badge variant="default">Nightclub</Badge>
          <Badge variant="warn">Phase 1 — Project Foundation</Badge>
        </div>
        <h1 className="text-2xl font-bold tracking-tight">ContentOS</h1>
        <p className="text-sm text-muted-foreground">
          Multi-Tenant Creator Intelligence &amp; Revenue Operating System — Development Foundation
        </p>
      </header>

      <ApiStatusPanel />

      <Card>
        <CardHeader>
          <CardTitle>Phase 1 Scope</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          <p>
            This minimal landing page verifies the Next.js App Router, strict TypeScript, Tailwind CSS,
            shadcn/ui primitives, and generated OpenAPI contract integration. Product modules (Auth,
            Intelligence OS, and Revenue OS) will be implemented incrementally in Phases 2–13 per{" "}
            <code className="font-mono text-foreground">design.md</code>.
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
