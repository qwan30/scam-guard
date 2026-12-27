BEGIN;
SELECT set_config('app.tenant_id',:'tenant',true),set_config('app.user_id',:'payer',true);
SELECT wallet_lock_plan(:'intent');
INSERT INTO users(tenant_id,id,external_subject,status)
VALUES (:'tenant',:'analyst',:'analyst','ACTIVE'),(:'tenant',:'reviewer',:'reviewer','ACTIVE');
INSERT INTO role_grants(tenant_id,id,user_id,role,scope,granted_at)
VALUES (:'tenant',gen_random_uuid(),:'analyst','ANALYST','CASES',now()),
       (:'tenant',gen_random_uuid(),:'reviewer','REVIEWER','CASES',now());
UPDATE review_requests r SET status='PROPOSED', proposed_by=:'analyst',version=r.version+1,
    proposal_decision=i.current_decision_id,assigned_reviewer=:'reviewer'
FROM transfer_intents i
WHERE (r.tenant_id,r.intent_id)=(i.tenant_id,i.id)
  AND r.tenant_id=:'tenant' AND r.intent_id=:'intent' AND r.status='OPEN' AND i.state='HELD';
UPDATE review_requests SET status='APPROVED', approved_by=:'reviewer',version=version+1
    WHERE tenant_id=:'tenant' AND intent_id=:'intent' AND status='PROPOSED';
INSERT INTO review_grants(tenant_id,id,request_id,intent_id,case_id,intent_version,intent_hash,
    case_revision,reason_instance_ids,dependency_versions,proposed_by,approved_by,expires_at,status,version)
SELECT r.tenant_id,:'grant',r.id,i.id,r.case_id,i.intent_version,i.intent_hash,r.case_revision,
       r.reason_instance_ids,r.dependency_versions,r.proposed_by,r.approved_by,
       least(now()+interval '120 seconds',i.expires_at,i.hold_deadline,r.expires_at),'ISSUED',1
FROM review_requests r JOIN transfer_intents i ON (r.tenant_id,r.intent_id)=(i.tenant_id,i.id)
WHERE r.tenant_id=:'tenant' AND r.intent_id=:'intent' AND r.status='APPROVED';
SELECT wallet_queue_review(:'tenant',:'intent',:'grant');
COMMIT;
