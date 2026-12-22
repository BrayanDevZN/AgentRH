import { useState } from "react"
import { XIcon } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import type { AssistantQuestion } from "@/lib/types"

/** Começo da mensagem que leva as respostas do cartão: na conversa ela aparece só como "Questionário enviado". */
export const ANSWERS_MARK = "[questionário respondido]"

/** As perguntas do assistente, uma por vez. No fim, vira o texto da próxima mensagem. */
export function QuestionCard({ questions, onSubmit, onClose }: { questions: AssistantQuestion[]; onSubmit: (message: string) => void; onClose: () => void }) {
  const [step, setStep] = useState(0)
  const [picked, setPicked] = useState<string[][]>(() => questions.map(() => []))
  const [typed, setTyped] = useState<string[]>(() => questions.map(() => ""))
  const question = questions[step]
  const last = step === questions.length - 1

  function toggle(option: string) {
    setPicked((all) =>
      all.map((chosen, i) => {
        if (i !== step) return chosen
        if (chosen.includes(option)) return chosen.filter((o) => o !== option)
        return question.type === "single" ? [option] : [...chosen, option]
      }),
    )
    // numa escolha única, o que foi digitado em "outra" deixa de valer
    if (question.type === "single") setTyped((all) => all.map((t, i) => (i === step ? "" : t)))
  }

  function type(value: string) {
    setTyped((all) => all.map((t, i) => (i === step ? value : t)))
    if (question.type === "single" && value) setPicked((all) => all.map((chosen, i) => (i === step ? [] : chosen)))
  }

  function next() {
    if (!last) return setStep(step + 1)
    const answers = questions.map((q, i) => {
      const answer = [...picked[i], typed[i].trim()].filter(Boolean).join(", ")
      return `${q.question}: ${answer || "(sem resposta)"}`
    })
    onSubmit([ANSWERS_MARK, ...answers].join("\n"))
  }

  return (
    <div role="group" aria-label="Perguntas do assistente" className="ml-9 flex max-w-md flex-col gap-3 rounded-xl border bg-background p-4">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          {questions.length > 1 && (
            <p className="text-xs text-muted-foreground">
              {step + 1} de {questions.length}
            </p>
          )}
          <p className="text-sm font-medium">{question.question}</p>
        </div>
        <Button type="button" variant="ghost" size="icon-sm" aria-label="Fechar perguntas" onClick={onClose}>
          <XIcon />
        </Button>
      </div>
      {question.options.map((option) => (
        <label
          key={`${step}-${option}`}
          className={cn("flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm hover:bg-muted", picked[step].includes(option) && "border-primary bg-muted")}
        >
          <input
            type={question.type === "single" ? "radio" : "checkbox"}
            checked={picked[step].includes(option)}
            onChange={() => toggle(option)}
            className="accent-primary"
          />
          {option}
        </label>
      ))}
      <Textarea
        key={step}
        rows={question.type === "text" ? 3 : 1}
        maxLength={400}
        placeholder={question.type === "text" ? "Escreva sua resposta" : "Outra resposta"}
        aria-label={question.question}
        value={typed[step]}
        onChange={(e) => type(e.target.value)}
        className="resize-none"
      />
      <div className="flex justify-end gap-2">
        {step > 0 && (
          <Button type="button" variant="outline" size="sm" onClick={() => setStep(step - 1)}>
            Voltar
          </Button>
        )}
        <Button type="button" size="sm" onClick={next}>
          {last ? "Enviar" : picked[step].length || typed[step].trim() ? "Próxima" : "Pular"}
        </Button>
      </div>
    </div>
  )
}
