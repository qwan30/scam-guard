import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import Ajv from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import canonicalize from "canonicalize";

const json = (path: string) => JSON.parse(readFileSync(path, "utf8"));
const hash = (value: object) => createHash("sha256").update(canonicalize(value)!).digest("hex");
const ajv = new Ajv({strictTypes: false});
addFormats(ajv);
for (const name of ["decision-envelope","consumer-decision","partner-decision","risk-advisory"]) {
    ajv.addSchema(json("contracts/model-schemas/"+name+".schema.json"),name);
}
ajv.addSchema(json(process.argv[2]),"problem-details");

type Control = {type:string; expires_at:string; challenge_id:string|null; reason_instance_ids:string[]; waivable_reason_ids:string[]};
type Reason = {source_ref:string|null; reason_instance_id:string};
type Row = Record<string,any>;
function fresh(envelope:Row, ctx:Row): boolean {
    const {decision_envelope_hash, ...e} = envelope;
    const facts = ctx.facts;
    if (!Number.isSafeInteger(facts.amount_minor) || facts.amount_minor <= 0 ||
        decision_envelope_hash !== hash(e) || e.intent_hash !== hash(facts) ||
        e.decision_id !== ctx.decision || e.supersedes !== ctx.prior ||
        ["tenant_id","intent_id","intent_version"].some(k => e[k] !== facts[k])) return false;
    if (e.action === null) return true;
    const risk = e.risk_assessment;
    const expiry = Date.parse(e.expires_at), now = Date.parse(ctx.now);
    const scope = e.review_scope;
    const grants:Control[] = e.required_controls.filter((c:Control) => c.type === "REVIEW_GRANT");
    if (Boolean(grants.length) !== Boolean(scope?.review_grant_id)) return false;
    if (scope && (Date.parse(scope.expires_at) < expiry || scope.intent_hash !== e.intent_hash ||
        scope.intent_version !== e.intent_version || !scope.reason_instance_ids.every((r:string) => ctx.reasons.includes(r)) ||
        (!grants.length && !["HOLD","DENY"].includes(e.action)) ||
        grants.some(c => !c.waivable_reason_ids.every(r => scope.reason_instance_ids.includes(r))))) return false;
    return Date.parse(e.evaluated_at) <= now && now < expiry && expiry <= Date.parse(ctx.deadline) &&
        e.policy_version === ctx.policy && canonicalize(e.authority_epochs) === canonicalize(ctx.epochs) &&
        canonicalize(e.reason_instance_ids) === canonicalize(ctx.reasons) &&
        (e.action !== "DENY" || ctx.deny_supported) &&
        (!e.fallback_rule_id || e.fallback_rule_id === ctx.fallback) &&
        (!e.review_scope || canonicalize(e.review_scope) === canonicalize(ctx.scope)) &&
        e.required_controls.every((c:Control) => Date.parse(c.expires_at) >= expiry &&
            (!c.challenge_id || c.challenge_id === ctx.challenge) &&
            c.reason_instance_ids.every(r => ctx.reasons.includes(r))) &&
        e.feature_snapshot_id === ctx.snapshot && e.model_version === ctx.model &&
        (!risk || risk.feature_snapshot_id === e.feature_snapshot_id &&
            risk.reason_instances.every((r:Reason) => r.source_ref === ctx.source && ctx.reasons.includes(r.reason_instance_id)));
}

const rows = json("contracts/fixtures/decision-vectors.json");
for (const {name,envelope,context,shape,accept} of rows.decisions) {
    const valid = ajv.validate("decision-envelope", envelope);
    assert.equal(valid,shape,name+" "+ajv.errorsText());
    assert.equal(valid && fresh(envelope,context),accept,name);
}
for (const {schema,payload,accept} of rows.projections)
    assert.equal(ajv.validate(schema,payload),accept,schema+" "+ajv.errorsText());

const results:Record<string,string> = {DONE:"REPLAY", EXPIRED:"IDEMPOTENCY_REPLAY_EXPIRED",
    IN_PROGRESS:"OPERATION_IN_PROGRESS"};
for (const {request,stored_hash,scope,stored_scope,status,expected} of rows.replays)
    assert.equal(status === "REVOKED" ? "RESOURCE_NOT_FOUND" :
        canonicalize(scope) !== canonicalize(stored_scope) ? "MISS" :
        hash(request) === stored_hash ? results[status] : "IDEMPOTENCY_CONFLICT",expected);
console.log("TypeScript / Ajv passed shared vectors");
