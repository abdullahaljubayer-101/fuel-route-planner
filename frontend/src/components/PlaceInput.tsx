import { useEffect, useId, useState, type KeyboardEvent, type Ref } from 'react'
import { searchPlaces } from '../api/client'
import type { PlaceMatch } from '../api/types'

interface Props {
  label: string
  value: string
  onChange: (value: string) => void
  placeholder: string
  /** Wait this long after the last key before searching. */
  debounceMs?: number
  ref?: Ref<HTMLInputElement>
}

/**
 * A text field with place suggestions from the app's own API (the Census place table), so typing
 * never reaches the public geocoder. Follows the ARIA combobox pattern: the best match is
 * highlighted, arrow keys move through the list, Enter picks, Escape closes (and then Enter
 * submits the text as typed, for an address the list does not know).
 */
export function PlaceInput({ label, value, onChange, placeholder, debounceMs = 150, ref }: Props) {
  const id = useId()
  const listId = `${id}-list`
  const [matches, setMatches] = useState<PlaceMatch[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [query, setQuery] = useState('')

  const searching = query.trim().length >= 2
  const shown = searching ? matches : []

  useEffect(() => {
    if (!searching) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      searchPlaces(query, controller.signal)
        .then((found) => {
          setMatches(found)
          setActive(found.length > 0 ? 0 : -1) // Enter picks the best match
        })
        .catch(() => setMatches([])) // suggestions are a help, never a blocker
    }, debounceMs)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [query, searching, debounceMs])

  function type(next: string) {
    onChange(next)
    setQuery(next)
    setOpen(true)
  }

  function pick(place: PlaceMatch) {
    onChange(place.label)
    setQuery('')
    setOpen(false)
    setActive(-1)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    const showing = open && shown.length > 0
    if (event.key === 'ArrowDown' && shown.length > 0) {
      event.preventDefault()
      setOpen(true)
      setActive((i) => (i + 1) % shown.length)
    } else if (event.key === 'ArrowUp' && showing) {
      event.preventDefault()
      setActive((i) => (i <= 0 ? shown.length - 1 : i - 1))
    } else if (event.key === 'Enter' && showing && active >= 0) {
      event.preventDefault()
      const place = shown[active]
      if (place) pick(place)
    } else if (event.key === 'Escape') {
      // Closes the list now, and keeps it closed if suggestions arrive a moment later.
      if (showing) event.preventDefault()
      setOpen(false)
    }
  }

  const expanded = open && shown.length > 0
  return (
    <div className="place-input">
      <label htmlFor={id}>{label}</label>
      <input
        ref={ref}
        id={id}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-activedescendant={expanded && active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        value={value}
        onChange={(event) => type(event.target.value)}
        onKeyDown={onKeyDown}
        onBlur={() => setOpen(false)}
        required
      />
      <div id={listId} role="listbox" aria-label={`${label} suggestions`} hidden={!expanded}>
        {shown.map((place, index) => (
          <div
            key={place.label}
            id={`${listId}-${index}`}
            role="option"
            tabIndex={-1}
            aria-selected={index === active}
            className={index === active ? 'active' : undefined}
            // mousedown, not click: it fires before the input's blur closes the list.
            onMouseDown={(event) => {
              event.preventDefault()
              pick(place)
            }}
          >
            <span className="place-name">{place.name}</span>
            <span className="place-state">{place.state}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
