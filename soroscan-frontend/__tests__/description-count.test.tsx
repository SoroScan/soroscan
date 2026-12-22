import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import "@testing-library/jest-dom"
import { ContractForm } from "../app/contracts/[id]/components/ContractForm"
import type { Contract } from "@/components/ingest/contract-types"

const mockContract: Contract = {
  id: "1",
  contractId: "CA1234567890",
  name: "Test Contract",
  description: "",
  tags: [],
  status: "active",
  eventCount: 0,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z",
}

describe("Description character count", () => {
  it("shows current/max character count and updates while typing", async () => {
    const user = userEvent.setup()
    render(
      <ContractForm
        contract={mockContract}
        onSave={async () => {}}
        onCancel={() => {}}
      />
    )

    const textarea = screen.getByPlaceholderText("Optional description...")
    expect(screen.getByText("0/256")).toBeInTheDocument()

    await user.type(textarea, "Hello")

    expect(screen.getByText("5/256")).toBeInTheDocument()
    expect(textarea).toHaveAttribute("maxLength", "256")
  })

  it("applies warning styling when the count is near limit", async () => {
    const user = userEvent.setup({ delay: null })
    render(
      <ContractForm
        contract={mockContract}
        onSave={async () => {}}
        onCancel={() => {}}
      />
    )

    const textarea = screen.getByPlaceholderText("Optional description...")
    const longText = "x".repeat(230)

    await user.click(textarea)
    await user.paste(longText)

    const counter = screen.getByText("230/256")
    expect(counter).toHaveClass("text-terminal-danger")
  })
})
