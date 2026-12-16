# Procura — End-to-End Workflows & Transaction State Machine

## 1. End-to-End Source-to-Pay Lifecycle

```mermaid
flowchart LR
    A["A. Employee Request"] --> B["B. ProcurementAgent Structure & Classify"]
    B --> C["C. Budget & Policy Check"]
    C --> D["D. SourcingAgent RFQ & Quotations"]
    D --> E["E. TCO Comparison"]
    E --> F["F. Human DoA Approval (SoD)"]
    F --> G["G. Purchase Order Issued"]
    G --> H["H. Human Goods Receipt (GRN)"]
    H --> I["I. InvoiceAgent Capture"]
    I --> J["J. Duplicate, Beneficiary & 3-Way Match"]
    J --> K["K. Trust Verification, Policy & Exposure Reservation"]
    K --> L["L. Signed Instruction -> Sandbox Payment Adapter"]
    L --> M["M. Status Inquiry, Settlement & GL Reconciliation"]
```

## 2. Deterministic 15-State Transaction Machine

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> VALIDATING
    CREATED --> CANCELLED
    VALIDATING --> PENDING_APPROVAL
    VALIDATING --> AUTHORISED
    VALIDATING --> REJECTED
    VALIDATING --> UNDER_INVESTIGATION
    PENDING_APPROVAL --> AUTHORISED
    PENDING_APPROVAL --> REJECTED
    PENDING_APPROVAL --> CANCELLED
    AUTHORISED --> RESERVED
    AUTHORISED --> FAILED
    AUTHORISED --> CANCELLED
    RESERVED --> READY_FOR_EXECUTION
    RESERVED --> UNDER_INVESTIGATION
    READY_FOR_EXECUTION --> SUBMITTED
    READY_FOR_EXECUTION --> FAILED
    SUBMITTED --> PROCESSING
    SUBMITTED --> SETTLED
    SUBMITTED --> FAILED
    SUBMITTED --> UNDER_INVESTIGATION
    PROCESSING --> SETTLED
    PROCESSING --> FAILED
    PROCESSING --> UNDER_INVESTIGATION
    UNDER_INVESTIGATION --> SETTLED
    UNDER_INVESTIGATION --> FAILED
    UNDER_INVESTIGATION --> REVERSED
    UNDER_INVESTIGATION --> CANCELLED
    SETTLED --> REVERSED
    SETTLED --> REFUNDED
```
