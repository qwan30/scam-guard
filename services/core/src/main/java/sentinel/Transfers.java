package sentinel;

import com.fasterxml.jackson.databind.node.ObjectNode;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.Timestamp;
import java.util.Set;
import java.util.UUID;
import static sentinel.WalletTx.retry;
import static sentinel.WalletTx.sqlError;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.TransactionStatus;
import sentinel.Claims.Key;
import sentinel.Claims.Result;
import sentinel.IntentStore.Intent;

@Service
final class Transfers {
    private final WalletTx tx;
    private final Claims claims;
    private final IntentStore store;
    private final Decisions decisions;
    private final JdbcTemplate db;
    private final WalletHash hash;

    Transfers(WalletTx tx, Claims claims, IntentStore store, Decisions decisions, JdbcTemplate db, WalletHash hash) {
        this.tx = tx;
        this.claims = claims;
        this.store = store;
        this.decisions = decisions;
        this.db = db;
        this.hash = hash;
    }

    private record Evaluation(Key key, RiskInput input) {}
    private record Step(Result done, Evaluation pending) {
        static Step done(Result result) { return new Step(result,null); }
    }

    Reply run(Actor a, Command c) {
        Step step = retry(() -> tx.transact(a, status -> begin(a,c,status)));
        if (step.done != null) return claims.reply(step.done);
        Evaluation job = step.pending;
        RiskResult advice = decisions.evaluate(job.input);
        return claims.reply(retry(() -> tx.transact(a, status -> finish(a,c,job,advice,status))));
    }

    private Step begin(Actor a, Command c, TransactionStatus status) {
        var claim = claims.begin(a,c);
        if (claim.replay()!=null) {
            if (claim.replay().transfer()!=null && !"OPERATION_IN_PROGRESS".equals(claim.replay().error())
                    && !store.owns(a,claim.replay().transfer())) throw new Fault("RESOURCE_NOT_FOUND");
            return Step.done(claim.replay());
        }
        Key key = claim.key();
        UUID id = key.target();
        boolean create = c.target()==null;
        if (!create && !store.owns(a,id)) throw new Fault("RESOURCE_NOT_FOUND");
        UUID recipient = create ? IntentStore.parse(c.body().path("recipient_id").asText(),"INVALID_RECIPIENT") : null;
        tx.lock(id,recipient);
        Object savepoint = status.createSavepoint();
        try {
            boolean existing = store.owns(a,id);
            if (create && !existing) store.create(a,id,recipient,c);
            Intent intent = store.current(a,id);
            if (intent.expired() && !intent.terminal()) throw new Fault("RESOURCE_EXPIRED");
            if (create && !intent.state().equals("EVALUATING")) throw new Fault("STATE_CONFLICT");
            boolean evaluate = create || c.operation().equals("reevaluate");
            if (!create && !(evaluate && intent.state().equals("EVALUATING") && key.fence()>1
                    && c.version()+1==intent.revision())) {
                if (c.version()!=intent.revision()) throw new Fault("VERSION_CONFLICT");
                if (intent.terminal()) throw new Fault("STATE_CONFLICT");
                if (evaluate) {
                    if (!(intent.ready() || Set.of("CREATED","RETRY_REQUIRED").contains(intent.state())))
                        throw new Fault("STATE_CONFLICT");
                    store.move(a,intent,"EVALUATING",c.trace());
                }
            }
            if (evaluate) return new Step(null,new Evaluation(key,decisions.capture(a,id)));
            Result result = switch (c.operation()) {
                case "cancel" -> response(a,store.move(a,intent,"CANCELLED",c.trace()),200);
                case "confirm" -> confirm(a,c,intent);
                case "step-up", "warning-acknowledgements" -> completeControl(a,c,intent);
                default -> throw new Fault("MALFORMED_REQUEST");
            };
            return Step.done(claims.complete(a,key,result));
        } catch (Fault | DataAccessException failure) {
            return Step.done(recover(a,c,key,status,savepoint,failure));
        }
    }

    private Result finish(Actor a, Command c, Evaluation job, RiskResult advice, TransactionStatus status) {
        var key = job.key;
        claims.resume(a,key);
        tx.lock(key.target(),null);
        var intent = store.current(a,key.target());
        Object savepoint = status.createSavepoint();
        try {
            if (intent.expired() && !intent.terminal()) throw new Fault("RESOURCE_EXPIRED");
            if (!intent.state().equals("EVALUATING") || intent.revision()!=job.input.stateVersion())
                throw new Fault("STATE_CONFLICT");
            decisions.finish(a,job.input,advice,c.trace());
            store.audit(a,intent.id(),"risk.decision.v1",c.trace());
            Result result = c.target()==null
                    ? response(a,store.current(a,intent.id()),201)
                    : response(a,intent,202);
            return claims.complete(a,key,result);
        } catch (Fault | DataAccessException failure) {
            return recover(a,c,key,status,savepoint,failure);
        }
    }

    private Result recover(Actor a, Command c, Key key, TransactionStatus status, Object savepoint,
                           RuntimeException failure) {
        status.rollbackToSavepoint(savepoint);
        Fault fault = failure instanceof Fault f ? f : sqlError((DataAccessException)failure);
        String code = fault.code();
        if (!Set.of("VERSION_CONFLICT","STATE_CONFLICT","REEVALUATION_REQUIRED","RESOURCE_EXPIRED",
                "INVALID_AMOUNT","INVALID_RECIPIENT","CONTROL_INCOMPLETE","INSUFFICIENT_FUNDS",
                "INSUFFICIENT_FUNDS_AFTER_REVIEW").contains(code)) throw fault;
        long retryVersion = 0;
        UUID id = store.owns(a,key.target()) ? key.target() : null;
        if (id!=null) {
            Intent intent = store.current(a,id);
            if (!intent.terminal()) {
                if (code.equals("RESOURCE_EXPIRED") || intent.expired()) {
                    store.move(a,intent,"EXPIRED",c.trace());
                    code="RESOURCE_EXPIRED";
                } else if ((code.equals("REEVALUATION_REQUIRED") || code.equals("INSUFFICIENT_FUNDS_AFTER_REVIEW"))
                        && (intent.ready() || intent.state().equals("EVALUATING"))) {
                    retryVersion = store.move(a,intent,"RETRY_REQUIRED",c.trace()).revision();
                }
            }
        }
        return claims.complete(a,key,Result.error(id,code,retryVersion));
    }

    Reply status(Actor a, UUID id) {
        resumeDecision(a,id);
        return retry(() -> tx.read(a,() -> {
            tx.lock(id,null);
            Intent i = store.current(a,id);
            if (i.expired() && !i.terminal()) i = store.move(a,i,"EXPIRED",UUID.randomUUID().toString());
            else if (i.ready() && !i.fresh()) i = store.move(a,i,"RETRY_REQUIRED",UUID.randomUUID().toString());
            return claims.reply(response(a,i,200));
        }));
    }

    private void resumeDecision(Actor a, UUID id) {
        RiskInput pending = retry(() -> tx.read(a,() -> {
            if (!db.queryForObject("""
                select exists(select from transfer_intents i left join risk_decisions d
                     on (i.tenant_id,i.current_decision_id)=(d.tenant_id,d.id)
                 where i.tenant_id=? and i.principal_id=? and i.id=? and (
                    (i.state='EVALUATING' and d.action='HOLD') or
                    (i.state in ('HELD','RETRY_REQUIRED','EVALUATING') and i.current_decision_id is null and i.evidence_revision>0)))
                """, Boolean.class, a.tenant(), a.user(), id)) return null;
            tx.lock(id,null);
            Intent current = store.current(a,id);
            if (current.expired()) return null;
            if (current.decision()==null && current.state().equals("HELD")) {
                var input = decisions.capture(a,id);
                decisions.finish(a,input,RiskResult.HOLD,id.toString());
                store.audit(a,id,"risk.decision.v1",id.toString());
                return null;
            }
            if (current.decision()==null && current.state().equals("RETRY_REQUIRED")) {
                store.move(a,current,"EVALUATING",id.toString());
                return decisions.capture(a,id);
            }
            if (!current.state().equals("EVALUATING")) return null;
            if (current.decision()==null) return decisions.capture(a,id);
            if (!decisions.hasGrant(a,id)) {
                store.move(a,current,"RETRY_REQUIRED",id.toString());
                return null;
            }
            return decisions.capture(a,id);
        }));
        if (pending == null) return;
        RiskResult advice = decisions.evaluate(pending);
        retry(() -> tx.read(a,() -> {
            tx.lock(id,null);
            Intent intent = store.current(a,id);
            if (intent.revision()!=pending.stateVersion() || intent.expired()) return null;
            decisions.finish(a,pending,advice,id.toString());
            store.audit(a,id,"risk.decision.v1",id.toString());
            return null;
        }));
    }

    private Result response(Actor a, Intent intent, int status) {
        return new Result(intent.id(),status,intent.revision(),store.project(a,intent),null,intent.context(a),false);
    }

    private String verify(Actor a, Command c, Intent i) {
        if (!i.ready()) throw new Fault("STATE_CONFLICT");
        if (!i.fresh()) throw new Fault("REEVALUATION_REQUIRED");
        var body=c.body();
        if (!i.decision().toString().equals(body.path("decision_id").asText())
                || i.version()!=body.path("intent_version").longValue()) throw new Fault("VERSION_CONFLICT");
        String nonce = body.path("nonce").asText();
        if (!MessageDigest.isEqual(hash.sign(i.context(a)).getBytes(StandardCharsets.UTF_8),
                nonce.getBytes(StandardCharsets.UTF_8))) throw new Fault("CONTROL_INCOMPLETE");
        return WalletHash.digest(nonce);
    }

    private Result completeControl(Actor a, Command c, Intent i) {
        String nonce = verify(a,c,i);
        boolean stepUp = c.operation().equals("step-up");
        String control = stepUp ? "IDENTITY_CHALLENGE" : "WARN_ACK";
        if (i.completed() || !i.state().equals(stepUp ? "STEP_UP_PENDING" : "WARN_PENDING"))
            throw new Fault("STATE_CONFLICT");
        if (stepUp) {
            String proof = WalletHash.digest(c.body().path("response_ref").asText());
            if (!i.decision().toString().equals(c.body().path("challenge_id").asText()) || db.update("""
                update wallet_proofs set used_at=clock_timestamp()
                where tenant_id=? and proof_digest=? and decision_id=? and session_id=?
                  and used_at is null and expires_at>clock_timestamp()
                """,a.tenant(),proof,i.decision(),a.session())!=1) throw new Fault("CONTROL_INCOMPLETE");
        }
        UUID completion = UUID.randomUUID();
        int changed = db.update("""
            insert into interventions(tenant_id,id,decision_id,action,state,nonce_hash,due_at,completed_at,outcome,actor)
            select ?,?,?,?,'COMPLETED',?,?,clock_timestamp(),'SUCCESS',? where clock_timestamp()<?
            """,a.tenant(),completion,i.decision(),control,nonce,Timestamp.from(i.expiry()),a.user(),Timestamp.from(i.expiry()));
        if (changed!=1) throw new Fault("REEVALUATION_REQUIRED");
        Intent next = store.move(a,i,i.state(),c.trace());
        ObjectNode body = store.identity(next).put("completion_id",completion.toString())
            .put("expires_at",i.expiry().toString()).put("decision_id",i.decision().toString()).put("control",control);
        return new Result(i.id(),200,next.revision(),body,null,next.context(a),false);
    }

    private Result confirm(Actor a, Command c, Intent i) {
        String nonce = verify(a,c,i);
        String completions = c.body().has("completion_ids") ? c.body().get("completion_ids").toString() : "[]";
        db.queryForObject("select wallet_post(?,?,?,?,?,?::jsonb,?)",UUID.class,
            i.id(),i.decision(),i.version(),i.revision(),nonce,completions,c.trace());
        store.audit(a,i.id(),"payments.posted.v1",c.trace());
        return response(a,store.current(a,i.id()),200);
    }
}
