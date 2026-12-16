package procura.authz

default allow = false
default outcome = "DENY"

outcome = "PERMIT" if {
    input.tenant_status == "active"
    input.agent.status == "active"
    input.mandate.status == "active"
    input.supplier.kyb_status == "verified"
    input.supplier.sanctions_status == "clear"
    input.beneficiary.verification_status == "verified"
    input.budget.sufficient == true
    input.invoice.three_way_matched == true
    input.approval.satisfied == true
    input.risk.outcome == "allow"
    input.transaction.amount <= input.mandate.max_per_transaction
}

outcome = "HOLD_FOR_INVESTIGATION" if {
    input.risk.outcome == "hold"
}

outcome = "REQUIRE_HUMAN_APPROVAL" if {
    input.approval.satisfied == false
}

outcome = "REQUIRE_ADDITIONAL_VERIFICATION" if {
    input.risk.outcome == "step_up"
}
