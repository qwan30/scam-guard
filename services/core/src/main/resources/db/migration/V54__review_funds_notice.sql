CREATE INDEX wallet_review_funds_notice
    ON wallet_results(tenant_id, principal_id, transfer_id, version)
    WHERE error_code='INSUFFICIENT_FUNDS_AFTER_REVIEW';
