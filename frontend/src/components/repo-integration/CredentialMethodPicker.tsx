import type { GitCredentialMethod } from "@/api/settings-types"
import {
  connectionMethodLabel,
  patMethodLabel,
} from "@/components/settings/repo-integration/providers"
import { Button } from "@/components/ui/button"

type CredentialMethodPickerProps = {
  gitProvider: string
  credentialMethod: GitCredentialMethod
  availableMethods: GitCredentialMethod[]
  onChange: (method: GitCredentialMethod) => void
}

export function CredentialMethodPicker({
  gitProvider,
  credentialMethod,
  availableMethods,
  onChange,
}: CredentialMethodPickerProps) {
  if (availableMethods.length <= 1) {
    return null
  }

  return (
    <div className="flex flex-wrap gap-2">
      {availableMethods.includes("connection") ? (
        <Button
          type="button"
          size="sm"
          variant={credentialMethod === "connection" ? "default" : "outline"}
          onClick={() => onChange("connection")}
        >
          {connectionMethodLabel(gitProvider)}
        </Button>
      ) : null}
      {availableMethods.includes("pat") ? (
        <Button
          type="button"
          size="sm"
          variant={credentialMethod === "pat" ? "default" : "outline"}
          onClick={() => onChange("pat")}
        >
          {patMethodLabel(gitProvider)}
        </Button>
      ) : null}
    </div>
  )
}
