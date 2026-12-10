export default function GlobalLoading(): React.ReactElement {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl items-center justify-center p-6">
      <div className="text-sm text-muted-foreground" role="status" aria-live="polite">
        Loading ContentOS foundation...
      </div>
    </main>
  );
}
