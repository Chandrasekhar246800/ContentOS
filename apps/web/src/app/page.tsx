import Link from "next/link";
import { ApiStatusPanel } from "@/components/api-status-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export default function HomePage(): React.ReactElement {
  return (
    <main className="mx-auto max-w-4xl space-y-6 px-6 py-12">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-6">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <Badge variant="default">Nightclub</Badge>
            <Badge variant="ok">Phase 2 — Auth &amp; Multi-Tenancy</Badge>
          </div>
          <h1 className="text-2xl font-bold tracking-tight">ContentOS</h1>
          <p className="text-sm text-muted-foreground">
            Multi-Tenant Creator Intelligence &amp; Revenue Operating System
          </p>
        </div>

        <nav className="flex items-center gap-2" aria-label="Primary actions">
          <Link href="/login">
            <Button variant="outline">Login</Button>
          </Link>
          <Link href="/register">
            <Button variant="primary">Get Started</Button>
          </Link>
          <Link href="/app">
            <Button variant="outline">Dashboard</Button>
          </Link>
        </nav>
      </header>

      <ApiStatusPanel />

      <Card>
        <CardHeader>
          <CardTitle>Authentication &amp; Tenant Foundation</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          <p>
            Phase 2 provides Argon2id authentication, rotating HttpOnly refresh sessions, organization
            and workspace isolation backed by PostgreSQL FORCE ROW LEVEL SECURITY, RBAC, and account/team
            management under <code className="font-mono text-foreground">/app</code>.
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
