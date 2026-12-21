export function Legend() {
  return (
    <div className="text-muted pointer-events-none absolute z-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] max-[819px]:top-1 max-[819px]:left-[18px] min-[820px]:right-6 min-[820px]:bottom-[80px] min-[820px]:justify-end">
      <span>
        few files lean on it
        <span
          aria-hidden
          className="mx-1.5 inline-block h-[9px] w-[74px] rounded-[5px] bg-[linear-gradient(90deg,var(--h0),var(--h1),var(--h2),var(--h3),var(--h4))]"
        />
        many
      </span>
      <span>
        <span aria-hidden className="mr-1.5 inline-block size-2.5 rounded-full border-2 border-(--h2)" />
        test
      </span>
    </div>
  )
}
