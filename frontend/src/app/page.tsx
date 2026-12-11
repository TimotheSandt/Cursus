import { ApiStatus } from "@/components/ApiStatus";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-24">
      <h1 className="text-4xl font-bold tracking-tight">Cursus</h1>
      <p className="text-lg text-zinc-600 dark:text-zinc-400">
        Apprends n&apos;importe quel sujet avec des cours interactifs générés par l&apos;IA.
      </p>
      <section className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
        <h2 className="mb-2 font-semibold">État du système</h2>
        <ApiStatus />
      </section>
    </main>
  );
}
