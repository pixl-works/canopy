interface Props<T extends string> {
  label: string
  value: T
  options: readonly (readonly [T, string])[]
  onChange: (value: T) => void
}

/** A few choices in one pill. Real radio buttons underneath, so arrow keys work. */
export function Segments<T extends string>({ label, value, options, onChange }: Props<T>) {
  return (
    <fieldset className="bg-well inline-flex max-w-full rounded-[11px] p-[3px]">
      <legend className="sr-only">{label}</legend>
      {options.map(([key, text]) => (
        <label
          key={key}
          className="has-checked:bg-act has-checked:text-on-act has-focus-visible:outline-act flex min-h-10 cursor-pointer items-center rounded-[9px] px-3 text-[15px] has-checked:font-bold has-focus-visible:outline-2 has-focus-visible:outline-offset-2"
        >
          <input type="radio" name={label} className="sr-only" checked={value === key} onChange={() => onChange(key)} />
          {text}
        </label>
      ))}
    </fieldset>
  )
}
