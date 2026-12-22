import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { CityPicker } from "@/components/CityPicker"
import { STATES, type City } from "@/lib/types"

export type PlaceFilter = { uf: string; city: City | null; neighborhood: string; street: string; zip: string }

export const EMPTY_PLACE: PlaceFilter = { uf: "", city: null, neighborhood: "", street: "", zip: "" }

export function placeActive(p: PlaceFilter): boolean {
  return Boolean(p.uf || p.city || p.neighborhood.trim() || p.street.trim() || p.zip.trim())
}

/** Texto sem acento e em minúsculas, para comparar bairro e rua. */
export function plain(text: string | undefined): string {
  return (text ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
}

/** Os campos do local, separados: estado, cidade, bairro, rua e CEP. `resetKey` remonta a cidade ao limpar. */
export function LocationFilters({ value, onChange, resetKey = 0 }: { value: PlaceFilter; onChange: (next: PlaceFilter) => void; resetKey?: number }) {
  const set = (patch: Partial<PlaceFilter>) => onChange({ ...value, ...patch })
  return (
    <div className="grid w-full gap-2 sm:grid-cols-6">
      <Select
        items={[{ value: "", label: "Estado" }, ...STATES.map((s) => ({ value: s, label: s }))]}
        value={value.uf}
        onValueChange={(uf) => set({ uf: uf ?? "", city: value.city && value.city.state !== uf ? null : value.city })}
      >
        <SelectTrigger className="w-full" aria-label="Filtrar por estado">
          <SelectValue placeholder="Estado" />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectItem value="">Todos os estados</SelectItem>
            {STATES.map((s) => (
              <SelectItem key={s} value={s}>{s}</SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
      <div className="sm:col-span-2">
        <CityPicker
          key={resetKey}
          state={value.uf || undefined}
          placeholder="Cidade"
          value={value.city}
          onChange={(city) => set({ city, uf: city ? city.state : value.uf })}
        />
      </div>
      <Input placeholder="Bairro" aria-label="Filtrar por bairro" value={value.neighborhood} onChange={(e) => set({ neighborhood: e.target.value })} />
      <Input placeholder="Rua" aria-label="Filtrar por rua" value={value.street} onChange={(e) => set({ street: e.target.value })} />
      <Input placeholder="CEP" aria-label="Filtrar por CEP" inputMode="numeric" maxLength={9} value={value.zip} onChange={(e) => set({ zip: e.target.value })} />
    </div>
  )
}
