export function App() {
  return (
    <div className="flex h-screen flex-col bg-canvas text-ink-primary">
      <header className="flex h-[52px] items-center justify-between border-b border-line-subtle bg-surface px-5">
        <span className="text-[15px] font-semibold tracking-[-0.015em]">PipeGuard</span>
        <span className="font-mono text-[12px] text-ink-muted">Copilot</span>
      </header>
      <main className="flex flex-1 items-center justify-center p-6">
        <div className="max-w-md space-y-2 text-center">
          <p className="text-[14px] font-medium text-ink-primary">Karar akışı hazır</p>
          <p className="font-mono text-[12px] text-ink-muted">pip install pipeguard-airflow</p>
        </div>
      </main>
    </div>
  );
}
