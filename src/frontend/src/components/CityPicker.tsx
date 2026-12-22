import { useEffect, useId, useState } from "react"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"
import type { City } from "@/lib/types"

type Props = {
  id?: string
  value: City | null
  onChange: (city: City | null) => void
  placeholder?: string
  className?: string
  state?: string // com o estado escolhido, só sugere as cidades dele e mostra só o nome
  disabled?: boolean
}

/** Campo de cidade com sugestões do IBGE. Só vale (onChange recebe a cidade) quando o texto é uma das sugestões. */
export function CityPicker({ id, value, onChange, placeholder = "Digite e escolha: São Paulo, SP", className, state, disabled }: Props) {
  const list = useId()
  const show = (city: City) => (state ? city.name : city.label)
  const [text, setText] = useState(value ? show(value) : "")
  const [options, setOptions] = useState<City[]>([])

  useEffect(() => {
    if (value) setText(state ? value.name : value.label)
  }, [value, state])

  useEffect(() => {
    const term = text.trim()
    if (term.length < 2 || (value && show(value) === text)) return
    let current = true
    const timer = setTimeout(() => {
      api.locations
        .cities(state ? `${term}, ${state}` : term)
        .then((found) => current && setOptions(found))
        .catch(() => current && setOptions([]))
    }, 250)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [text, value, state])

  function handleChange(next: string) {
    setText(next)
    onChange(options.find((o) => show(o).toLowerCase() === next.trim().toLowerCase()) ?? null)
  }

  return (
    <>
      <Input
        id={id}
        className={className}
        list={list}
        autoComplete="off"
        maxLength={140}
        placeholder={placeholder}
        disabled={disabled}
        value={text}
        aria-invalid={text.trim() !== "" && value === null}
        onChange={(e) => handleChange(e.target.value)}
      />
      <datalist id={list}>
        {options.map((o) => (
          <option key={o.id} value={show(o)} />
        ))}
      </datalist>
    </>
  )
}
