# Harness flow

This diagram shows the default approval-based workflow. The model can diagnose and propose a patch, but the controller and guarded tools decide what can run or change.

```mermaid
flowchart TD
    U[User starts triage] --> I[CLI validates repository root and configured check]
    I -->|Invalid input| E1[Report validation error and stop]
    I -->|Valid| S[Create run state and set step/retry budget]
    S --> C[Controller selects the configured check]
    C --> T[Guarded tool runs check with timeout and bounded output]
    T -->|Check passes| OK[Report success and run summary]
    T -->|Tool error or timeout| E2[Record error and report; stop]
    T -->|Check fails| B{Budget remains?}
    B -->|No| LIMIT[Report budget exhausted and failure summary]
    B -->|Yes| F[Summarize relevant failure output]
    F --> O[Send bounded context to local Ollama llama3.1]
    O -->|Unavailable, timeout, or invalid response| E3[Record model error and report; stop]
    O -->|Validated diagnosis and patch proposal| D[Validate patch paths and show exact diff]
    D -->|Invalid or out-of-repository change| REJECT[Reject proposal and explain why]
    D -->|Proposal is safe to review| A{User approves patch?}
    A -->|No| STOP[Record rejection and stop]
    A -->|Yes| APPLY[Apply approved patch]
    APPLY -->|Apply conflict or write error| E4[Report error without overwriting user changes]
    APPLY -->|Applied| INC[Increment attempt and update run state]
    INC --> C

    G[Guardrails: allowlisted checks, repository path boundary, output/time limits, no model-generated commands] -.-> I
    G -.-> T
    G -.-> D
    G -.-> APPLY
    M[Optional local memory: minimal run summaries and approved outcomes] -.-> S
    S -.-> R[Evaluation records outcome and guardrail results]
    OK --> R
    LIMIT --> R
    STOP --> R
    REJECT --> R
    E1 --> R
    E2 --> R
    E3 --> R
    E4 --> R
```

## Flow notes

- The controller chooses the check from configuration; the model never supplies a shell command.
- A failed check is sent to Ollama only as bounded, relevant context.
- The proposed diff is path-checked and shown to the user before any write.
- Approval is required for every patch. The same configured check is rerun after applying it.
- Errors, rejection, success, and budget exhaustion all terminate the run with a recorded outcome.
