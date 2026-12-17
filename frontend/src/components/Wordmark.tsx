import { Link } from '@tanstack/react-router'

/** A small guide-sign: green panel, white border inset, bold highway type. */
export function Wordmark() {
  return (
    <Link
      to="/"
      className="inline-flex items-center rounded-[6px] bg-sign p-[3px] text-white no-underline"
      aria-label="Local Digest home"
    >
      <span className="rounded-[4px] border-2 border-white/90 px-2.5 pt-[3px] pb-[1px] text-[15px] font-extrabold tracking-wide">
        Local Digest
      </span>
    </Link>
  )
}
