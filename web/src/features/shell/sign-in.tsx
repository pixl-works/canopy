/** Shown instead of any page while nobody is signed in. A button, not a jump: after signing out, people stay out. */
export function SignIn() {
  const back = location.pathname + location.search
  return (
    <main className="mx-auto grid min-h-dvh max-w-[760px] content-center gap-7 px-5 py-12">
      <header>
        <h1 className="text-[34px]">Canopy</h1>
        <p className="mt-3 max-w-[52ch] text-xl leading-snug">
          See how your repos hang together, what a change can reach, and which work can run side by side.
        </p>
      </header>
      <div>
        <a href={`/login?next=${encodeURIComponent(back)}`} className="btn go">
          Sign in
        </a>
      </div>
    </main>
  )
}
